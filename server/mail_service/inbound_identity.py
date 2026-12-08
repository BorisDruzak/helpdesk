from sqlalchemy import and_, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Ticket, UiUser
from mail_service.models import MailAddress, MailInboundContact, MailInboundContactMember, MailInboundTicket
from mail_service.queue import digest


async def lock_inbound_address(session: AsyncSession, email: str) -> None:
    """Serialise first contact insertion and mailbox proof for one normalized address."""
    key = int.from_bytes(bytes.fromhex(digest(f"mail-inbound-address:{email}"))[:8], "big", signed=True)
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": key})


async def claim_verified_mailbox(session: AsyncSession, email: str) -> str | None:
    """Set the first proven owner under the address lock and return a newly claimed login."""
    return await session.scalar(
        update(MailInboundContact)
        .where(
            MailInboundContact.email == email,
            MailInboundContact.owner_login.is_(None),
            MailInboundContact.state.in_(("pending", "mapped")),
            MailInboundContact.target_kind.is_distinct_from("organization"),
            MailAddress.email == MailInboundContact.email,
            MailAddress.confirmed_at.is_not(None),
            MailAddress.blocked.is_(False),
            UiUser.user_login == MailAddress.login,
            UiUser.is_active.is_(True),
            UiUser.password_login_enabled.is_(True),
            UiUser.actor_role == "user",
        )
        .values(owner_login=MailAddress.login, owner_created_at=UiUser.created_at)
        .returning(MailInboundContact.owner_login)
    )


def inbound_ticket_clause():
    return select(1).where(MailInboundTicket.ticket_id == Ticket.ticket_id).correlate(Ticket).exists()


def inbound_requester_access_clause(*, login: str, person_id: str | None):
    """Authorize mapped contact history through current mailbox proof or membership."""
    active_user = (UiUser.user_login == login, UiUser.is_active.is_(True), UiUser.actor_role == "user")
    proven_owner = (
        select(1)
        .select_from(MailAddress)
        .join(UiUser, UiUser.user_login == MailAddress.login)
        .where(
            *active_user,
            UiUser.password_login_enabled.is_(True),
            UiUser.created_at == MailInboundContact.owner_created_at,
            MailAddress.login == MailInboundContact.owner_login,
            MailAddress.email == MailInboundContact.email,
            MailAddress.confirmed_at.is_not(None),
            MailAddress.blocked.is_(False),
        )
        .correlate(MailInboundContact)
        .exists()
    )
    organization_member = (
        select(1)
        .select_from(MailInboundContactMember)
        .join(UiUser, UiUser.user_login == MailInboundContactMember.login)
        .where(*active_user, MailInboundContactMember.contact_id == MailInboundContact.id)
        .correlate(MailInboundContact)
        .exists()
    )
    personal_scope = MailInboundContact.target_kind == "external"
    if person_id is not None:
        personal_scope = or_(
            personal_scope,
            and_(MailInboundContact.target_kind == "person", MailInboundContact.person_id == person_id),
        )
    return (
        select(1)
        .select_from(MailInboundTicket)
        .join(MailInboundContact, MailInboundContact.id == MailInboundTicket.contact_id)
        .where(
            MailInboundTicket.ticket_id == Ticket.ticket_id,
            MailInboundContact.state == "mapped",
            or_(
                and_(personal_scope, proven_owner),
                and_(MailInboundContact.target_kind == "organization", organization_member),
            ),
        )
        .correlate(Ticket)
        .exists()
    )

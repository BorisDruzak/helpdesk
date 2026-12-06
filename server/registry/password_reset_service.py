from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, NamedTuple

from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    ConfirmedIdentityBinding, RegistryPerson, RegistryPersonIdentity, UiPasswordResetRequest, UiUser, UiUserAudit,
)
from app.repos.auth_tokens_repo import AuthTokensRepo
from app.repos.ui_users_repo import normalize_user_login
from auth.password_service import hash_password, validate_password_policy


class ResetTarget(NamedTuple):
    user: UiUser
    person_id: str | None
    verified: bool


def _trim(value: object, *, max_length: int) -> str | None:
    text = str(value or "").strip()
    return text[:max_length] if text else None


class PasswordResetRequestNotFound(ValueError):
    pass


class PasswordResetRequestService:
    def __init__(self, session: AsyncSession):
        self.session = session

    @staticmethod
    def serialize(row: UiPasswordResetRequest) -> dict[str, Any]:
        return {
            "request_id": row.request_id,
            "login": row.login,
            "status": row.status,
            "requested_at": row.requested_at.isoformat() if row.requested_at else None,
            "completed_at": row.completed_at.isoformat() if row.completed_at else None,
            "completed_by": row.completed_by,
            "resolution_note": row.resolution_note,
        }

    async def _resolve_targets(self, identifiers: set[str]) -> tuple[dict[str, ResetTarget], set[str]]:
        """Resolve exact logins first; treat contact email only as an admin routing hint."""
        if not identifiers:
            return {}, set()
        identity = RegistryPersonIdentity
        email_contacts: dict[str, set[str]] = defaultdict(set)
        emails = {identifier for identifier in identifiers if "@" in identifier}
        if emails:
            profile_email = func.lower(func.trim(RegistryPerson.email))
            profile_contacts = select(profile_email, RegistryPerson.person_id).where(profile_email.in_(emails))
            verified_contacts = select(identity.normalized_identifier, identity.person_id).where(
                identity.provider == "email", identity.verified.is_(True), identity.normalized_identifier.in_(emails),
            )
            for email, person_id in (await self.session.execute(profile_contacts.union(verified_contacts))).all():
                email_contacts[email].add(person_id)

        email_owners = {next(iter(owners)) for owners in email_contacts.values() if len(owners) == 1}
        login = func.lower(func.trim(UiUser.user_login))
        owner_login = func.lower(func.trim(identity.normalized_identifier))
        rows = (await self.session.execute(
            select(UiUser, identity, RegistryPerson.status, ConfirmedIdentityBinding.person_id)
            .outerjoin(identity, (identity.provider == "ui_login") & (owner_login == login))
            .outerjoin(RegistryPerson, RegistryPerson.person_id == identity.person_id)
            .outerjoin(ConfirmedIdentityBinding, ConfirmedIdentityBinding.user_login == UiUser.user_login)
            .where(or_(login.in_(identifiers), identity.person_id.in_(email_owners)))
        )).all()

        exact: dict[str, list[ResetTarget | None]] = defaultdict(list)
        linked: dict[str, list[ResetTarget | None]] = defaultdict(list)
        for user, alias, status, confirmed_owner in rows:
            key = normalize_user_login(user.user_login)
            owner = alias.person_id if alias else None
            conflict = alias and any((alias.metadata_json or {}).get(flag) for flag in ("collision_person_id", "merge_conflict"))
            eligible = user.is_active and user.password_login_enabled and not conflict and (
                owner is None or status in {"active", "self_reported"}
            ) and (confirmed_owner is None or confirmed_owner == owner)
            target = ResetTarget(user, owner, bool(alias and alias.verified))
            exact[key].append(target if eligible else None)
            if owner:
                # Count all linked logins so an email never silently picks one of several accounts.
                linked[owner].append(target if eligible and target.verified else None)

        targets: dict[str, ResetTarget] = {}
        for identifier in identifiers:
            candidates = exact.get(identifier)
            if candidates is None:
                owners = email_contacts.get(identifier, set())
                candidates = linked.get(next(iter(owners)), []) if len(owners) == 1 else []
            if len(candidates) == 1 and candidates[0] is not None:
                targets[identifier] = candidates[0]
        # Only an unrecognized email can be matched manually. Existing conflicting
        # contacts and existing, ineligible local logins must remain blocked.
        return targets, emails.difference(exact, email_contacts)

    async def create_request(
        self,
        *,
        login: str,
        client_ip: str | None = None,
        user_agent: str | None = None,
    ) -> dict[str, Any]:
        normalized_login = normalize_user_login(login)
        if not normalized_login:
            raise ValueError("login is required")

        existing = (
            await self.session.execute(
                select(UiPasswordResetRequest)
                .where(
                    func.lower(func.trim(UiPasswordResetRequest.login)) == normalized_login,
                    UiPasswordResetRequest.status == "pending",
                )
                .order_by(desc(UiPasswordResetRequest.requested_at))
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing is not None:
            return self.serialize(existing)

        row = UiPasswordResetRequest(
            login=normalized_login,
            status="pending",
            requested_ip=_trim(client_ip, max_length=120),
            user_agent=_trim(user_agent, max_length=500),
            metadata_json={},
        )
        self.session.add(row)
        await self.session.flush()
        return self.serialize(row)

    async def list_requests(
        self, *, status: str | None = None, limit: int = 100, person_id: str | None = None,
        user_login: str | None = None, request_id: str | None = None,
    ) -> list[dict[str, Any]]:
        stmt = select(UiPasswordResetRequest)
        normalized_status = str(status or "").strip()
        if normalized_status:
            stmt = stmt.where(UiPasswordResetRequest.status == normalized_status)
        identifier = func.lower(func.trim(UiPasswordResetRequest.login))
        if request_id:
            stmt = stmt.where(UiPasswordResetRequest.request_id == request_id)
        elif person_id:
            identity = RegistryPersonIdentity
            aliases = select(func.lower(func.trim(identity.normalized_identifier))).where(
                identity.person_id == person_id, or_(identity.provider == "ui_login",
                                                     (identity.provider == "email") & identity.verified.is_(True)),
            )
            profile_email = select(func.lower(func.trim(RegistryPerson.email))).where(RegistryPerson.person_id == person_id)
            stmt = stmt.where(identifier.in_(aliases.union(profile_email)))
        elif user_login:
            stmt = stmt.where(identifier == normalize_user_login(user_login))
        stmt = stmt.order_by(desc(UiPasswordResetRequest.requested_at)).limit(max(1, min(int(limit or 100), 500)))
        rows = (await self.session.execute(stmt)).scalars().all()
        targets, unmatched = await self._resolve_targets({normalize_user_login(row.login) for row in rows})
        items = []
        for row in rows:
            login = normalize_user_login(row.login)
            target = targets.get(login)
            user, owner = (target.user, target.person_id) if target else (None, None)
            if (person_id and owner != person_id) or (user_login and (owner is not None or user is None)):
                continue
            items.append({
                **self.serialize(row), "target_login": user.user_login if user else None, "person_id": owner,
                "manual_match_allowed": row.status == "pending" and login in unmatched,
            })
        return items

    async def _select_target(
        self, identifier: str, target_login: str | None, person_id: str | None, manual_match: bool,
    ) -> ResetTarget:
        if manual_match:
            if not target_login or not person_id:
                raise ValueError("Выберите профиль и учётную запись для заявки.")
            selected_login = normalize_user_login(target_login)
            targets, unmatched = await self._resolve_targets({identifier, selected_login})
            if identifier not in unmatched:
                raise ValueError("Заявка больше недоступна для ручного сопоставления. Обновите список.")
            target = targets.get(selected_login)
            if not target or not target.verified:
                raise ValueError("Выберите учётную запись с подтверждённой привязкой к профилю и локальным входом.")
        else:
            targets, _ = await self._resolve_targets({identifier})
            target = targets.get(identifier)
            if target is None:
                raise ValueError("Не удалось однозначно определить действующую учётную запись с локальным входом.")

        if target_login is not None and (target_login != target.user.user_login or person_id != target.person_id):
            raise ValueError("Учётная запись заявки изменилась. Обновите список и проверьте логин.")
        if person_id is not None and person_id != target.person_id:
            raise ValueError("Учётная запись заявки изменилась. Обновите список и проверьте логин.")
        return target

    async def complete_request(
        self,
        *,
        request_id: str,
        password: str,
        actor_id: str,
        reason: str | None = None,
        target_login: str | None = None,
        person_id: str | None = None,
        manual_match: bool = False,
    ) -> dict[str, Any]:
        row = await self.session.get(
            UiPasswordResetRequest, str(request_id or "").strip(), with_for_update=True, populate_existing=True,
        )
        if row is None:
            raise PasswordResetRequestNotFound("Заявка на смену пароля не найдена.")
        if row.status != "pending":
            raise ValueError("Заявка уже обработана. Обновите список.")

        identifier = normalize_user_login(row.login)
        target = await self._select_target(identifier, target_login, person_id, manual_match)
        user = await self.session.get(UiUser, target.user.user_login, with_for_update=True, populate_existing=True)
        if user is None or not user.is_active or not user.password_login_enabled:
            raise ValueError("Учётная запись с локальным входом недоступна.")
        if target != await self._select_target(identifier, target_login, person_id, manual_match):
            raise ValueError("Учётная запись заявки изменилась. Обновите список и проверьте логин.")
        validate_password_policy(password, login=user.user_login)
        note = _trim(str(reason or "").replace(password, "[REDACTED]"), max_length=500)
        if (manual_match or identifier != normalize_user_login(user.user_login)) and note is None:
            raise ValueError("Укажите причину и как вы подтвердили личность заявителя.")

        row.status = "completed"
        row.completed_at = datetime.now(timezone.utc)
        row.completed_by = str(actor_id or "").strip() or None
        row.resolution_note = note
        row.metadata_json = {
            **(row.metadata_json or {}), "target_login": user.user_login,
            "person_id": target.person_id, "manual_match": manual_match,
        }
        user.password_hash = hash_password(password)
        user.failed_attempts = 0
        user.locked_until = None
        await AuthTokensRepo(self.session).revoke_active_ui_tokens_for_user(user.user_login, commit=False)
        self.session.add(UiUserAudit(
            user_login=user.user_login, action="password_changed", actor_id=actor_id,
            details_json={"request_id": row.request_id, "reason": note, "manual_match": manual_match},
        ))
        await self.session.flush()
        return {**self.serialize(row), "target_login": user.user_login, "person_id": target.person_id}

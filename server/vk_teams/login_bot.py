"""Private chat replies for starting and confirming a Helpdesk login."""

from dataclasses import dataclass, field

from vk_teams.api import VkTeamsEvent, VkTeamsFile
from vk_teams.config import VkTeamsSettings
from vk_teams.identity import VkTeamsIdentityRepo
from vk_teams.login_links import chat_login_request, private_confirmation_link, private_handoff_link
from vk_teams.presentation import navigation_button


@dataclass(frozen=True, slots=True)
class VkReply:
    chat_id: str
    text: str = field(repr=False)
    keyboard: list[list[dict[str, str]]] | None = field(default=None, repr=False)
    files: tuple[VkTeamsFile, ...] = ()
    screen_link_id: str | None = field(default=None, repr=False)
    login_prompt: bool = False


def login_button() -> list[list[dict[str, str]]]:
    return [[{"text": "Войти в Helpdesk", "callbackData": "login", "style": "primary"}]] + navigation_button()


async def login_reply(event: VkTeamsEvent, repo: VkTeamsIdentityRepo, settings: VkTeamsSettings) -> VkReply | None:
    actor = event.actor
    if actor is None:
        return None
    request = chat_login_request(event)
    if request is None:
        if event.text and event.text.strip() == "/start":
            return VkReply(actor.chat_id, "Нажмите «Войти в Helpdesk», чтобы открыть свои обращения.", login_button())
        return None

    proof = await repo.issue_proof(actor, intent_id=request.intent_id)
    if proof is None:
        return VkReply(actor.chat_id, "Срок ссылки истёк или она уже использована. Начните вход снова.", login_button())
    build_link = private_handoff_link if settings.link_handoff_enabled else private_confirmation_link
    return VkReply(
        actor.chat_id,
        "Нажмите «Подтвердить в Helpdesk» и завершите вход. Ссылка и код действуют 5 минут.\n\n"
        "Если страница попросит одноразовый код, скопируйте эту строку целиком:\n"
        f"{proof.intent_id}.{proof.secret}",
        [[{"text": "Подтвердить в Helpdesk", "url": build_link(settings.origin, proof), "style": "primary"}]] + navigation_button(),
        login_prompt=True,
    )

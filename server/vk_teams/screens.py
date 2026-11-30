"""Persist and update one interactive bot message for each active account link."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.db.vk_teams_models import VkTeamsConversation
from vk_teams.api import VkTeamsApiError


async def get_chat_screen(session, link_id: str) -> VkTeamsConversation:
    await session.execute(insert(VkTeamsConversation).values(link_id=link_id).on_conflict_do_nothing())
    return await session.scalar(
        select(VkTeamsConversation).where(VkTeamsConversation.link_id == link_id).with_for_update(),
    )


async def update_chat_screen(api, chat_id: str, screen: VkTeamsConversation, text: str, *, keyboard=None) -> None:
    message_id = (screen.state or {}).get("screen_message_id")
    if isinstance(message_id, str) and message_id:
        try:
            await api.edit_text(chat_id, message_id, text, keyboard=keyboard)
        except VkTeamsApiError as error:
            if str(error) != "message_not_found":
                raise
        else:
            return
    message_id = await api.send_text(chat_id, text, keyboard=keyboard)
    if not isinstance(message_id, str) or not message_id:
        raise VkTeamsApiError("invalid_response")
    screen.state = {**(screen.state or {}), "screen_message_id": message_id}

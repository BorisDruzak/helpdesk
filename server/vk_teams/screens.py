"""Persist and update one interactive bot message for each active account link."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from loguru import logger

from app.db.vk_teams_models import VkTeamsConversation
from vk_teams.api import VkTeamsApiError


async def get_chat_screen(session, link_id: str) -> VkTeamsConversation:
    await session.execute(insert(VkTeamsConversation).values(link_id=link_id).on_conflict_do_nothing())
    return await session.scalar(
        select(VkTeamsConversation).where(VkTeamsConversation.link_id == link_id).with_for_update(),
    )


def adopt_chat_screen(screen: VkTeamsConversation, message_id: str) -> None:
    state = screen.state or {}
    previous = state.get("screen_message_id")
    retired = state.get("retired_screen_messages", [])
    if previous and previous != message_id:
        retired = [*retired, previous]
    screen.state = {**state, "screen_message_id": message_id, "retired_screen_messages": retired[-10:]}


async def _remove_retired_screens(api, chat_id, screen) -> None:
    retired = screen.state.get("retired_screen_messages", [])
    remaining = []
    for message_id in retired:
        try:
            await api.delete_message(chat_id, message_id)
        except VkTeamsApiError as error:
            if str(error) != "message_not_found":
                remaining.append(message_id)
                logger.warning("VK Teams previous screen removal failed: {}", str(error))
    if remaining != retired:
        screen.state = {**screen.state, "retired_screen_messages": remaining}


async def update_chat_screen(api, chat_id: str, screen: VkTeamsConversation, text: str, *, keyboard=None,
                             move_to_end: bool = False) -> None:
    message_id = (screen.state or {}).get("screen_message_id")
    if isinstance(message_id, str) and message_id and not move_to_end:
        try:
            await api.edit_text(chat_id, message_id, text, keyboard=keyboard)
        except VkTeamsApiError as error:
            if str(error) != "message_not_found":
                raise
        else:
            await _remove_retired_screens(api, chat_id, screen)
            return
    message_id = await api.send_text(chat_id, text, keyboard=keyboard)
    if not isinstance(message_id, str) or not message_id:
        raise VkTeamsApiError("invalid_response")
    adopt_chat_screen(screen, message_id)
    await _remove_retired_screens(api, chat_id, screen)

"""Delivery state scoped to the bot and the verified private chat."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.db.vk_teams_models import VkTeamsLoginChat
from vk_teams.api import VkTeamsApiError


async def lock_login_chat(session, bot_id, actor) -> VkTeamsLoginChat:
    key = {"bot_id": bot_id, "vk_user_id": actor.vk_user_id, "chat_id": actor.chat_id}
    await session.execute(insert(VkTeamsLoginChat).values(**key).on_conflict_do_nothing())
    return await session.scalar(select(VkTeamsLoginChat).filter_by(**key).with_for_update())


async def queue_login_menu(session, bot_id, actor, link_id) -> None:
    chat = await lock_login_chat(session, bot_id, actor)
    chat.menu_link_id = link_id
    chat.menu_due_at = datetime.now(timezone.utc)
    chat.menu_delivered = False


def finish_login_menu(chat: VkTeamsLoginChat) -> None:
    chat.menu_link_id = chat.menu_due_at = None
    chat.menu_delivered = False


async def update_login_prompt(api, chat: VkTeamsLoginChat, reply) -> None:
    if chat.menu_delivered:
        finish_login_menu(chat)
    if chat.prompt_message_id:
        try:
            await api.edit_text(chat.chat_id, chat.prompt_message_id, reply.text, keyboard=reply.keyboard)
        except VkTeamsApiError as exc:
            if str(exc) != "message_not_found":
                raise
        else:
            return
    message_id = await api.send_text(chat.chat_id, reply.text, keyboard=reply.keyboard)
    if not message_id:
        raise VkTeamsApiError("invalid_response")
    chat.prompt_message_id = message_id


async def clear_login_prompt(api, chat: VkTeamsLoginChat) -> None:
    if chat.prompt_message_id:
        try:
            await api.delete_message(chat.chat_id, chat.prompt_message_id)
        except VkTeamsApiError as exc:
            if str(exc) != "message_not_found":
                raise
    chat.prompt_message_id = None

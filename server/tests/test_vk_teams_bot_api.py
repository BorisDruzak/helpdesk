import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from vk_teams.api import API_BASE, VkTeamsApi, VkTeamsApiError, decode_event
from vk_teams.identity import PrivateChat


pytestmark = pytest.mark.no_db


def event(kind="newMessage", *, chat_type="private", user_id="101", chat_id="dm-1"):
    return {
        "eventId": 17,
        "type": kind,
        "payload": {
            "chat": {"chatId": chat_id, "type": chat_type},
            "from": {"userId": user_id},
            "text": "/start hl_" + "1" * 32,
            "callbackData": "login",
            "queryId": "callback-1",
        },
    }


def test_decode_event_uses_provider_sender_and_accepts_only_private_chat():
    parsed = decode_event(event(), bot_id="700")
    assert parsed.actor == PrivateChat("101", "dm-1")
    assert parsed.text == "/start hl_" + "1" * 32
    assert decode_event(event(chat_type="group"), bot_id="700").actor is None
    assert decode_event(event(user_id="700"), bot_id="700").actor is None
    assert decode_event(event(user_id=""), bot_id="700").actor is None
    callback = decode_event(event("callbackQuery"), bot_id="700")
    assert (callback.text, callback.callback_id, callback.callback_data) == (None, "callback-1", "login")


def test_cloud_callback_takes_private_chat_from_original_message():
    raw = event("callbackQuery")
    payload = raw["payload"]
    payload["message"] = {"chat": payload.pop("chat"), "from": {"userId": "700"}}

    parsed = decode_event(raw, bot_id="700")

    assert parsed.actor == PrivateChat("101", "dm-1")
    assert (parsed.callback_id, parsed.callback_data) == ("callback-1", "login")


def test_chat_scope_does_not_fall_back_on_malformed_or_conflicting_callback():
    raw = event("callbackQuery", chat_type="group")
    payload = raw["payload"]
    payload["message"] = {"chat": {"chatId": "dm-1", "type": "private"}}
    assert decode_event(raw, bot_id="700").actor is None

    payload["chat"] = {"chatId": "other-dm", "type": "private"}
    assert decode_event(raw, bot_id="700").actor is None

    payload.pop("chat")
    payload["message"]["chat"]["type"] = "group"
    assert decode_event(raw, bot_id="700").actor is None


async def test_api_checks_identity_without_redirecting_a_token_request():
    session = MagicMock()
    response = MagicMock(status=200)
    response.json = AsyncMock(return_value={"ok": True, "userId": "700"})
    session.get.return_value.__aenter__.return_value = response

    api = VkTeamsApi(session, "unit-test-token")
    await api.verify_bot("700")
    args, options = session.get.call_args
    assert args == (API_BASE + "/self/get",)
    assert options["allow_redirects"] is False
    assert options["params"] == {"token": "unit-test-token"}

    response.status = 302
    with pytest.raises(VkTeamsApiError, match="^http_302$") as error:
        await api.verify_bot("700")
    assert "unit-test-token" not in str(error.value)


async def test_edit_omits_empty_keyboard_to_clear_previous_buttons():
    session = MagicMock()
    response = MagicMock(status=200)
    response.json = AsyncMock(return_value={"ok": True})
    session.get.return_value.__aenter__.return_value = response
    api = VkTeamsApi(session, "unit-test-token")
    buttons = [[{"text": "Мои обращения", "callbackData": "tickets"}]]

    await api.edit_text("dm-1", "screen-1", "Меню", keyboard=buttons)
    assert json.loads(session.get.call_args.kwargs["params"]["inlineKeyboardMarkup"]) == buttons
    await api.edit_text("dm-1", "screen-1", "Введите название обращения")
    assert session.get.call_args.args == (API_BASE + "/messages/editText",)
    assert session.get.call_args.kwargs["params"] == {
        "token": "unit-test-token", "chatId": "dm-1", "msgId": "screen-1", "text": "Введите название обращения",
    }


async def test_file_download_only_uses_an_authorized_private_file_part(tmp_path):
    raw = event()
    raw["payload"]["parts"] = [
        {"type": "file", "payload": {"fileId": "fixture-file"}},
        {"type": "forward", "payload": {"fileId": "other-file"}},
    ]
    parsed = decode_event(raw, bot_id="700")
    assert parsed.files == ("fixture-file",)

    session = MagicMock()
    response = MagicMock(status=200)
    response.json = AsyncMock(return_value={"ok": True, "url": "https://unexpected.example/files/get/file"})
    session.get.return_value.__aenter__.return_value = response
    destination = tmp_path / "asset.bin"
    with pytest.raises(VkTeamsApiError, match="^invalid_file_url$"):
        await VkTeamsApi(session, "unit-test-token").download_file(parsed.files[0], destination, limit=5000)
    assert session.get.call_count == 1
    assert not destination.exists()

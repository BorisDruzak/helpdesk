from unittest.mock import AsyncMock
from urllib.parse import urlsplit

import pytest

from vk_teams.api import VkTeamsEvent
from vk_teams.config import VkTeamsSettings
from vk_teams.identity import LoginProof, PrivateChat
from vk_teams.login_bot import login_reply


pytestmark = pytest.mark.no_db


@pytest.mark.parametrize("handoff_enabled", [True, False])
async def test_login_reply_uses_the_same_private_proof_for_the_selected_handoff(handoff_enabled):
    settings = VkTeamsSettings("1011946761", "https://helpdesk.example.test", "fake-bot-token", link_handoff_enabled=handoff_enabled)
    proof = LoginProof("a" * 32, "Z" * 43)
    repo = AsyncMock()
    repo.issue_proof.return_value = proof
    actor = PrivateChat("user-1", "dm-1")
    event = VkTeamsEvent(1, actor, text="/start hl_" + proof.intent_id)

    reply = await login_reply(event, repo, settings)
    repo.issue_proof.assert_awaited_once_with(actor, intent_id=proof.intent_id)
    assert reply.chat_id == "dm-1"
    code = proof.intent_id + "." + proof.secret
    assert proof.secret not in repr(reply)
    button = reply.keyboard[0][0]
    target = urlsplit(button["url"])
    assert target.netloc == "helpdesk.example.test"
    if handoff_enabled:
        assert button["text"] == "Войти в Helpdesk" and "callbackData" not in button
        assert target.path == "/api/web/session/vk-teams/open"
        assert not target.fragment and target.query.endswith(proof.secret)
        assert code not in reply.text
    else:
        assert code in reply.text.splitlines()
        assert target.path == "/app/auth/vk-teams"
        assert not target.query and target.fragment.endswith(proof.secret)


async def test_start_shows_login_action_and_ignored_events_do_not_touch_identity():
    settings = VkTeamsSettings("1", "https://helpdesk.example.test", "fake")
    repo = AsyncMock()
    actor = PrivateChat("user-1", "dm-1")
    assert await login_reply(VkTeamsEvent(1, text="/login"), repo, settings) is None
    reply = await login_reply(VkTeamsEvent(2, actor, text="/start"), repo, settings)
    assert reply.keyboard[0][0]["callbackData"] == "login"
    repo.issue_proof.assert_not_awaited()

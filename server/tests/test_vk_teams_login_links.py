from urllib.parse import parse_qs, urlsplit

import pytest

from vk_teams.api import VkTeamsEvent
from vk_teams.identity import LoginProof, PrivateChat
from vk_teams.login_links import browser_link, chat_login_request, parse_login_fragment, private_confirmation_link


pytestmark = pytest.mark.no_db


def test_browser_and_private_links_keep_proof_off_the_http_request():
    proof = LoginProof("b" * 32, "X" * 43)
    browser = urlsplit(browser_link("1011946761", proof.intent_id))
    assert browser.hostname == "teams.vk.com"
    assert parse_qs(browser.query) == {"start": ["hl_" + proof.intent_id]}
    assert proof.secret not in browser.geturl()

    link = urlsplit(private_confirmation_link("https://staging.example.test", proof))
    assert link.query == ""
    assert link.path == "/app/auth/vk-teams"
    assert parse_login_fragment(link.fragment) == proof
    assert parse_login_fragment(link.fragment + "&proof=" + "Y" * 43) is None


def test_only_verified_private_chat_can_request_login():
    actor = PrivateChat("101", "403")
    request = chat_login_request(VkTeamsEvent(1, actor, text="/start hl_" + "a" * 32))
    assert request is not None and request.intent_id == "a" * 32
    assert chat_login_request(VkTeamsEvent(1, actor, text="/login")).intent_id is None
    assert chat_login_request(VkTeamsEvent(1, actor, callback_id="cb", callback_data="login")).intent_id is None
    assert chat_login_request(VkTeamsEvent(1, text="/login")) is None
    assert chat_login_request(VkTeamsEvent(1, actor, text="/start hl_wrong")) is None

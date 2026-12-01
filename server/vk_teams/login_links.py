"""Browser and chat links used by the VK Teams Helpdesk handoff."""

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

from vk_teams.api import VkTeamsEvent
from vk_teams.identity import LoginProof


_BOT_ID = re.compile(r"[0-9]{1,32}")
_INTENT_ID = re.compile(r"[0-9a-f]{32}")
_PROOF = re.compile(r"[A-Za-z0-9_-]{43}")
_START = re.compile(r"/start hl_([0-9a-f]{32})")
CONFIRM_PATH = "/app/auth/vk-teams"
HANDOFF_PATH = "/api/web/session/vk-teams/open"
VK_TEAMS_LOGIN_PATH = "/app/login?vk_teams=1"


@dataclass(frozen=True, slots=True)
class ChatLoginRequest:
    intent_id: str | None = None


def browser_link(bot_id: str, intent_id: str) -> str:
    if not _BOT_ID.fullmatch(bot_id) or not _INTENT_ID.fullmatch(intent_id):
        raise ValueError("invalid_vk_login_link")
    return "https://teams.vk.com/profile/" + bot_id + "?" + urlencode({"start": "hl_" + intent_id})


def private_confirmation_link(public_origin: str, proof: LoginProof) -> str:
    origin = urlsplit(public_origin)
    if (origin.scheme != "https" or not origin.hostname or origin.username is not None or
            origin.password is not None or origin.path not in ("", "/") or origin.query or origin.fragment):
        raise ValueError("invalid_helpdesk_public_origin")
    fragment = urlencode({"intent": proof.intent_id, "proof": proof.secret})
    return urlunsplit((origin.scheme, origin.netloc, CONFIRM_PATH, "", fragment))


def private_handoff_link(public_origin: str, proof: LoginProof) -> str:
    target = urlsplit(private_confirmation_link(public_origin, proof))
    return urlunsplit((target.scheme, target.netloc, HANDOFF_PATH, target.fragment, ""))


def parse_login_fragment(fragment: object) -> LoginProof | None:
    if not isinstance(fragment, str) or len(fragment) > 180:
        return None
    try:
        fields = parse_qs(fragment.removeprefix("#"), strict_parsing=True, max_num_fields=2)
    except ValueError:
        return None
    if set(fields) != {"intent", "proof"} or any(len(values) != 1 for values in fields.values()):
        return None
    intent_id = fields["intent"][0]
    proof = fields["proof"][0]
    if not _INTENT_ID.fullmatch(intent_id) or not _PROOF.fullmatch(proof):
        return None
    return LoginProof(intent_id, proof)


def chat_login_request(event: VkTeamsEvent) -> ChatLoginRequest | None:
    if event.actor is None:
        return None
    if event.callback_id is not None and event.callback_data == "login":
        return ChatLoginRequest()
    if event.text is None:
        return None
    text = event.text.strip()
    if text == "/login":
        return ChatLoginRequest()
    match = _START.fullmatch(text)
    return ChatLoginRequest(match[1]) if match else None

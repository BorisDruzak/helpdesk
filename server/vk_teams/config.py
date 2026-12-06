"""Opt-in configuration for the cloud VK Teams integration."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import web


@dataclass(frozen=True, slots=True)
class VkTeamsSettings:
    bot_id: str
    origin: str
    token: str = field(repr=False)
    link_handoff_enabled: bool = False


SETTINGS_KEY = web.AppKey("vk_teams_settings", VkTeamsSettings)


def is_enabled() -> bool:
    return os.getenv("HELPDESK_VK_TEAMS_ENABLED", "").strip().lower() in {"1", "true", "yes"}


def load_settings(public_base_url: str, *, secure_browser_session: bool) -> VkTeamsSettings | None:
    if not is_enabled():
        return None

    bot_id = os.getenv("HELPDESK_VK_TEAMS_BOT_ID", "").strip()
    if not bot_id.isascii() or not bot_id.isdecimal() or len(bot_id) > 32:
        raise ValueError("invalid_vk_teams_bot_id")
    origin = urlsplit(public_base_url)
    if (not secure_browser_session or origin.scheme != "https" or not origin.hostname or
            origin.username is not None or origin.password is not None or
            origin.path not in ("", "/") or origin.query or origin.fragment):
        raise ValueError("invalid_vk_teams_public_origin")

    token_file = Path(os.getenv("HELPDESK_VK_TEAMS_TOKEN_FILE", ""))
    if not token_file.is_absolute():
        raise ValueError("invalid_vk_teams_token_file")
    try:
        with token_file.open("r", encoding="ascii") as handle:
            token = handle.read(513).strip()
    except (OSError, UnicodeError):
        raise ValueError("vk_teams_token_unreadable") from None
    if not token or len(token) > 512 or not token.isprintable() or any(map(str.isspace, token)):
        raise ValueError("invalid_vk_teams_token")
    handoff = os.getenv("HELPDESK_VK_TEAMS_LINK_HANDOFF_ENABLED", "").strip().lower() in {"1", "true", "yes"}
    return VkTeamsSettings(bot_id, f"https://{origin.netloc}", token, link_handoff_enabled=handoff)

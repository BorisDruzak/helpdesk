"""Cloud VK Teams transport. Provider errors never include request URLs or bodies."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlsplit

from aiohttp import ClientError, ClientSession, ClientTimeout, FormData

from vk_teams.identity import PrivateChat


API_BASE = "https://myteam.mail.ru/bot/v1"
POLL_SECONDS = 25
FILE_HOSTS = {"ub.myteam.vmailru.net", "myteam.mail.ru"}


def chat_chunks(message: str, *, limit: int = 4000):
    start = 0
    size = 0
    for offset, char in enumerate(message):
        cost = len(quote(char, safe=""))
        if size + cost > limit:
            yield message[start:offset]
            start, size = offset, 0
        size += cost
    yield message[start:]


class VkTeamsApiError(Exception):
    """A safe, bounded error code for delivery and operator audit."""


@dataclass(frozen=True, slots=True)
class VkTeamsFile:
    path: Path
    name: str
    mime_type: str
    caption: str


@dataclass(frozen=True, slots=True)
class VkTeamsEvent:
    event_id: int
    actor: PrivateChat | None = None
    text: str | None = None
    callback_id: str | None = None
    callback_data: str | None = None
    files: tuple[str, ...] = ()


def _external_identifier(value: object) -> str | None:
    if isinstance(value, str) and 0 < len(value) <= 255 and value.isprintable() and not any(map(str.isspace, value)):
        return value
    return None


def decode_event(raw: dict, *, bot_id: str) -> VkTeamsEvent:
    """Preserve the cursor for ignored events without trusting any user-supplied identity."""
    value = raw.get("eventId") if isinstance(raw, dict) else None
    rendered = str(value)
    if not rendered.isascii() or not rendered.isdecimal() or not 1 <= len(rendered) <= 19:
        raise VkTeamsApiError("invalid_event_id")
    event_id = int(rendered)
    if not 0 < event_id <= 2**63 - 1:
        raise VkTeamsApiError("invalid_event_id")

    kind = raw.get("type")
    payload = raw.get("payload")
    if kind not in ("newMessage", "callbackQuery") or not isinstance(payload, dict):
        return VkTeamsEvent(event_id)
    chat = payload.get("chat")
    if kind == "callbackQuery" and isinstance(message := payload.get("message"), dict):
        message_chat = message.get("chat")
        if chat is None:
            chat = message_chat
        elif isinstance(chat, dict) and isinstance(message_chat, dict) and any(
            chat.get(key) != message_chat.get(key) for key in ("type", "chatId")
        ):
            return VkTeamsEvent(event_id)
    sender = payload.get("from")
    if not isinstance(chat, dict) or chat.get("type") != "private" or not isinstance(sender, dict):
        return VkTeamsEvent(event_id)
    user_id = _external_identifier(sender.get("userId"))
    chat_id = _external_identifier(chat.get("chatId"))
    if user_id is None or chat_id is None or user_id == bot_id or sender.get("isBot") is True:
        return VkTeamsEvent(event_id)

    actor = PrivateChat(user_id, chat_id)
    if kind == "newMessage":
        text = payload.get("text")
        parts = payload.get("parts")
        files = []
        if isinstance(parts, list):
            for part in parts[:32]:
                if isinstance(part, dict) and part.get("type") == "file" and isinstance(part.get("payload"), dict):
                    identifier = _external_identifier(part["payload"].get("fileId"))
                    if identifier is not None:
                        files.append(identifier)
        # A message without text still moves the bot screen after it.
        return VkTeamsEvent(event_id, actor, text=text if isinstance(text, str) else "", files=tuple(files))
    callback_data = payload.get("callbackData")
    return VkTeamsEvent(
        event_id, actor,
        callback_id=_external_identifier(payload.get("queryId")),
        callback_data=callback_data if isinstance(callback_data, str) else None,
    )


class VkTeamsApi:
    def __init__(self, session: ClientSession, token: str):
        self._session = session
        self._token = token

    async def verify_bot(self, bot_id: str) -> None:
        identity = await self._get("self/get")
        if str(identity.get("userId")) != bot_id:
            raise VkTeamsApiError("bot_id_mismatch")

    async def events(self, bot_id: str, last_event_id: int) -> list[VkTeamsEvent]:
        payload = await self._get(
            "events/get", wait=POLL_SECONDS + 10, pollTime=POLL_SECONDS, lastEventId=last_event_id,
        )
        events = payload.get("events")
        if not isinstance(events, list):
            raise VkTeamsApiError("invalid_events")
        return sorted((decode_event(event, bot_id=bot_id) for event in events), key=lambda event: event.event_id)

    async def send_text(self, chat_id: str, text: str, *, keyboard: list | None = None) -> str | None:
        params = {"chatId": chat_id, "text": text}
        if keyboard is not None:
            params["inlineKeyboardMarkup"] = json.dumps(keyboard, ensure_ascii=False, separators=(",", ":"))
        response = await self._get("messages/sendText", **params)
        return _external_identifier(response.get("msgId"))

    async def edit_text(self, chat_id: str, message_id: str, text: str, *, keyboard: list | None = None) -> None:
        params = {"chatId": chat_id, "msgId": message_id, "text": text}
        if keyboard:
            params["inlineKeyboardMarkup"] = json.dumps(keyboard, ensure_ascii=False, separators=(",", ":"))
        await self._get("messages/editText", **params)

    async def delete_message(self, chat_id: str, message_id: str) -> None:
        await self._get("messages/deleteMessages", chatId=chat_id, msgId=message_id)

    async def answer_callback(self, callback_id: str) -> None:
        await self._get("messages/answerCallbackQuery", queryId=callback_id, text="", showAlert="false")

    async def send_file(self, chat_id: str, attachment: VkTeamsFile, *, keyboard: list | None = None) -> None:
        try:
            source = attachment.path.open("rb")
        except OSError:
            raise VkTeamsApiError("file_not_available") from None
        with source:
            form = FormData()
            form.add_field("file", source, filename=attachment.name, content_type=attachment.mime_type)
            params = {"chatId": chat_id, "caption": attachment.caption}
            if keyboard:
                params["inlineKeyboardMarkup"] = json.dumps(keyboard, ensure_ascii=False, separators=(",", ":"))
            await self._get("messages/sendFile", wait=40, form=form, **params)

    async def download_file(self, file_id: str, path: Path, *, limit: int) -> tuple[str, int, str]:
        info = await self._get("files/getInfo", fileId=file_id)
        url = info.get("url")
        if not isinstance(url, str) or not url.isascii() or not url.isprintable() or len(url) > 8192:
            raise VkTeamsApiError("invalid_file_url")
        try:
            parsed = urlsplit(url)
            if (parsed.scheme != "https" or parsed.hostname not in FILE_HOSTS or parsed.port not in (None, 443)
                    or parsed.username is not None or parsed.password is not None or parsed.fragment
                    or not parsed.path.startswith("/files/get/")):
                raise ValueError
        except ValueError:
            raise VkTeamsApiError("invalid_file_url") from None
        size = 0
        digest = hashlib.sha256()
        try:
            async with self._session.get(url, allow_redirects=False, timeout=ClientTimeout(total=25, connect=8)) as response:
                if response.status != 200:
                    raise VkTeamsApiError("file_not_available")
                if response.content_length is not None and response.content_length > limit:
                    raise VkTeamsApiError("file_too_large")
                with path.open("xb") as output:
                    async for chunk in response.content.iter_chunked(65536):
                        size += len(chunk)
                        if size > limit:
                            raise VkTeamsApiError("file_too_large")
                        digest.update(chunk)
                        output.write(chunk)
        except (ClientError, TimeoutError, OSError):
            raise VkTeamsApiError("file_download_failed") from None
        return info.get("filename") or info.get("name") or "file", size, digest.hexdigest()

    async def _get(self, method: str, *, wait: int = 10, form: FormData | None = None, **params) -> dict:
        try:
            send = self._session.get if form is None else self._session.post
            async with send(
                API_BASE + "/" + method,
                params={"token": self._token, **params},
                timeout=ClientTimeout(total=wait, connect=8),
                allow_redirects=False,
                **({"data": form} if form is not None else {}),
            ) as response:
                if response.status != 200:
                    raise VkTeamsApiError(f"http_{response.status}")
                body = await response.json(content_type=None)
        except (ClientError, TimeoutError, OSError):
            raise VkTeamsApiError("network_error") from None
        except ValueError:
            raise VkTeamsApiError("invalid_response") from None
        if not isinstance(body, dict):
            raise VkTeamsApiError("invalid_response")
        if body.get("ok") is False:
            if method in {"messages/editText", "messages/deleteMessages"}:
                description = str(body.get("description") or "").strip().casefold().rstrip(".")
                if method == "messages/editText" and description in {"message is not modified", "message not modified"}:
                    return body
                if description in {"message not found", "message is not found", "message does not exist"}:
                    raise VkTeamsApiError("message_not_found")
            code = "invalid_token" if body.get("description") == "Invalid token" else "provider_rejected"
            raise VkTeamsApiError(code)
        if method != "events/get" and body.get("ok") is not True:
            raise VkTeamsApiError("invalid_response")
        return body

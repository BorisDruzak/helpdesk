from __future__ import annotations

import re
from typing import Any

from shared.redaction import REDACTED, redact_sensitive_payload

_ACCESS_CODE_FIELDS = {"access_code", "public_access_code", "ticket_access_code"}
_ACCESS_CODE_TEXT = re.compile(
    r"((?:ticket\s+)?(?:authorization|access)\s+code[^:\n]*:\s*|Код\s+авторизации[^:\n]*:\s*)"
    r"([A-Z0-9][A-Z0-9_-]{3,})",
    re.IGNORECASE,
)


def redact_observer_payload(payload: Any) -> Any:
    redacted = redact_sensitive_payload(payload, extra_markers=_ACCESS_CODE_FIELDS)
    return _redact_access_code_text(redacted)


def _redact_access_code_text(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _redact_access_code_text(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_redact_access_code_text(item) for item in value]
    if isinstance(value, str):
        return _ACCESS_CODE_TEXT.sub(lambda match: f"{match.group(1)}{REDACTED}", value)
    return value

"""Hashing and log-redaction helpers."""
from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets

REDACTED = "[REDACTED]"

_SENSITIVE_KEYS = ("password", "passwd", "pwd", "secret", "token", "captcha_answer", "code", "otp")
# key=value / "key": "value" style secrets in free text
_SECRET_PATTERNS = [
    re.compile(r'(?i)("?(?:%s)"?\s*[:=]\s*)("[^"]*"|\'[^\']*\'|[^\s,;&}]+)' % "|".join(_SENSITIVE_KEYS)),
]


def hash_password(password: str, iterations: int, salt: bytes | None = None) -> tuple[bytes, bytes]:
    salt = salt or secrets.token_bytes(16)
    return salt, hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)


def verify_password(password: str, salt: bytes, expected: bytes, iterations: int) -> bool:
    _, digest = hash_password(password, iterations, salt)
    return hmac.compare_digest(digest, expected)


def redact_text(text: str) -> str:
    """Mask anything that looks like `password=...` in a free-form string."""
    for pat in _SECRET_PATTERNS:
        text = pat.sub(lambda m: f"{m.group(1)}{REDACTED}", text)
    return text


def redact_mapping(data: dict) -> dict:
    """Return a copy of a (possibly nested) dict with secret-looking values masked."""
    out: dict = {}
    for k, v in data.items():
        if isinstance(k, str) and any(s in k.lower() for s in _SENSITIVE_KEYS):
            out[k] = REDACTED
        elif isinstance(v, dict):
            out[k] = redact_mapping(v)
        elif isinstance(v, str):
            out[k] = redact_text(v)
        else:
            out[k] = v
    return out


class RedactingFilter(logging.Filter):
    """Logging filter that scrubs secrets from every record before it is emitted."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            formatted = record.getMessage()
        except Exception:  # pragma: no cover - malformed record, leave it alone
            return True
        if redact_text(formatted) == formatted:
            return True
        if record.name.startswith("uvicorn.access") and isinstance(record.args, tuple):
            # uvicorn's access formatter unpacks record.args, so keep the tuple shape.
            record.args = tuple(redact_text(a) if isinstance(a, str) else a for a in record.args)
        else:
            record.msg, record.args = redact_text(formatted), None
        return True


def install_log_redaction() -> None:
    f = RedactingFilter()
    for name in ("", "uvicorn", "uvicorn.access", "uvicorn.error", "cyberauth"):
        logger = logging.getLogger(name)
        if not any(isinstance(x, RedactingFilter) for x in logger.filters):
            logger.addFilter(f)
        for h in logger.handlers:
            if not any(isinstance(x, RedactingFilter) for x in h.filters):
                h.addFilter(f)

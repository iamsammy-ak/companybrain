"""Session cookies and API tokens.

The session cookie is ``<base64url(json payload)>.<hex HMAC-SHA256>`` signed with a random secret that is generated
into the data folder on first run. The payload only names the account and the active company; role, department and
permissions are always read from the database, never from anything the client sends.

API tokens are shown once at creation and stored only as a SHA-256 hash.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any

SESSION_COOKIE = "cb_session"
SESSION_MAX_AGE = 7 * 24 * 3600
TOKEN_PREFIX = "cb_"


def load_secret(path: Path) -> bytes:
    """The signing secret of this data folder, created on first use (owner-only on POSIX)."""
    if path.is_file():
        data = path.read_bytes().strip()
        if len(data) >= 32:
            return data
    path.parent.mkdir(parents=True, exist_ok=True)
    secret = secrets.token_hex(32).encode("ascii")
    path.write_bytes(secret)
    if os.name == "posix":
        os.chmod(path, 0o600)
    return secret


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign_session(secret: bytes, account_id: str, company_id: str) -> str:
    payload = _b64(json.dumps({"a": account_id, "c": company_id, "t": int(time.time())},
                              separators=(",", ":")).encode("utf-8"))
    mac = hmac.new(secret, payload.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{payload}.{mac}"


def read_session(secret: bytes, cookie: str | None) -> dict[str, Any] | None:
    """The verified payload (``{"a": account, "c": company, "t": issued}``) or ``None``."""
    if not cookie or "." not in cookie:
        return None
    payload, _, mac = cookie.rpartition(".")
    expected = hmac.new(secret, payload.encode("ascii", "ignore"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, mac):
        return None
    try:
        data = json.loads(_unb64(payload))
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("a"), str) or not isinstance(data.get("c"), str):
        return None
    if time.time() - float(data.get("t", 0)) > SESSION_MAX_AGE:
        return None
    return data


def new_api_token() -> str:
    return TOKEN_PREFIX + secrets.token_urlsafe(30)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

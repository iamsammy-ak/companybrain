"""Request dependencies: the runtime and the caller.

The caller is derived from the signed session cookie only (account and active company), and the role, department
and permissions are read from the database on every request. Nothing the client sends can change who it is.
"""

from __future__ import annotations

from fastapi import Depends, Request

from ..access import Principal
from ..errors import Unauthenticated
from ..runtime import Brain
from ..security import SESSION_COOKIE, read_session


def get_brain(request: Request) -> Brain:
    return request.app.state.brain


def get_principal(request: Request, brain: Brain = Depends(get_brain)) -> Principal:
    session = read_session(brain.secret, request.cookies.get(SESSION_COOKIE))
    if session is None:
        raise Unauthenticated("Sign in to continue.")
    principal = brain.session_principal(session["a"], session["c"])
    if principal is None:
        raise Unauthenticated("Your session is no longer valid. Sign in again.")
    request.state.principal = principal
    return principal


def csv_list(value: str | None) -> list[str] | None:
    """``"a,b"`` -> ``["a", "b"]`` (``None`` for an empty parameter)."""
    if value is None:
        return None
    items = [part.strip() for part in value.split(",") if part.strip()]
    return items or None

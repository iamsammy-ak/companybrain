"""Domain errors raised by the service layer and turned into JSON responses by the API layer.

Every non-2xx response has the shape ``{"error": {"code": "...", "message": "..."}}``.
"""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base class: an error with an HTTP status, a stable code and a message that is safe to show."""

    status = 400
    code = "invalid_request"

    def __init__(self, message: str, *, code: str | None = None, extra: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code
        self.extra = extra or {}


class Unauthenticated(AppError):
    status = 401
    code = "unauthenticated"


class PermissionDenied(AppError):
    """The signed-in user's role does not allow the action. The API layer also writes it to the audit log."""

    status = 403
    code = "permission_denied"

    def __init__(self, message: str = "You do not have permission to do this.", *, action: str = "",
                 target: str = "") -> None:
        super().__init__(message)
        self.action = action
        self.target = target


class NotFound(AppError):
    status = 404
    code = "not_found"

    def __init__(self, what: str = "Record") -> None:
        super().__init__(f"{what} not found.")


class Conflict(AppError):
    status = 409
    code = "conflict"


class Invalid(AppError):
    status = 422
    code = "validation_error"


class TooLarge(AppError):
    status = 413
    code = "too_large"


class Unavailable(AppError):
    status = 503
    code = "unavailable"

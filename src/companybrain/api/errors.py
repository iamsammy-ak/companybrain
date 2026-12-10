"""API errors: every non-2xx JSON response is ``{"error": {"code": "...", "message": "..."}}``.

401 ``unauthenticated`` · 403 ``permission_denied`` (also written to the audit log) · 404 ``not_found`` ·
409 conflicts · 413 ``too_large`` · 422 ``validation_error``.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import audit
from ..errors import AppError, PermissionDenied
from ..llm.base import LLMError

log = logging.getLogger(__name__)
_HTTP_CODES = {400: "invalid_request", 401: "unauthenticated", 403: "permission_denied", 404: "not_found",
               405: "method_not_allowed", 409: "conflict", 413: "too_large", 422: "validation_error"}


def body(code: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, **extra}}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        if isinstance(exc, PermissionDenied):
            brain = getattr(request.app.state, "brain", None)
            principal = getattr(request.state, "principal", None)
            if brain is not None and principal is not None:
                try:
                    audit.record(brain.store, principal, exc.action or "permission.denied", outcome="denied",
                                 target_id=exc.target, detail={"path": request.url.path, "method": request.method,
                                                               "reason": exc.message})
                except Exception:  # an audit failure must not hide the original error
                    log.exception("could not write the audit entry for a denied request")
        return JSONResponse(body(exc.code, exc.message, **exc.extra), status_code=exc.status)

    @app.exception_handler(LLMError)
    async def _llm_error(_: Request, exc: LLMError) -> JSONResponse:
        status = 400 if exc.code == "llm_required" else 502
        return JSONResponse(body(exc.code, exc.message), status_code=status)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        parts = []
        for err in exc.errors()[:3]:
            loc = ".".join(str(x) for x in err.get("loc", ()) if x not in ("body", "query", "path"))
            parts.append(f"{loc}: {err.get('msg')}" if loc else str(err.get("msg")))
        return JSONResponse(body("validation_error", "; ".join(parts) or "Invalid request."), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _HTTP_CODES.get(exc.status_code, "error")
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        return JSONResponse(body(code, message), status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error", exc_info=exc)
        return JSONResponse(body("server_error", f"Unexpected server error ({type(exc).__name__})."),
                            status_code=500)

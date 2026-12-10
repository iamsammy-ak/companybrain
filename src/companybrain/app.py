"""FastAPI application factory.

One process serves the JSON API under ``/api`` and the built web app (single-page-app fallback) from ``web/``.

Server safety: bind to 127.0.0.1 by default, reject requests whose ``Host`` header is not a loopback name (blocks
DNS rebinding from web pages), no CORS headers at all (same origin only; development uses the Vite proxy), and a
cap on request bodies.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from . import __version__
from .api import admin, ask, auth, core, documents, external, graph, knowledge, sources
from .api.errors import body, install_error_handlers
from .config import Settings
from .llm.base import ChatModel
from .runtime import Brain

WEB_DIR = Path(__file__).parent / "web"
LOOPBACK_HOSTS = ["127.0.0.1", "localhost", "[::1]", "::1"]
MAX_FILES_PER_REQUEST = 20

NOT_BUILT = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>CompanyBrain</title></head>
<body><h1>CompanyBrain is running</h1>
<p>The API is up, but the web app has not been built into this installation.</p>
<p><a href="/docs">Open the API documentation</a></p></body></html>"""

DESCRIPTION = """Enterprise knowledge and intelligence platform: permission-aware document intelligence, cited
question answering, a knowledge graph and organisational memory.

Sign in with `POST /api/auth/login` (demo users from `GET /api/auth/users`); the session cookie authenticates every
other `/api` call. `/api/v1` is the token-authenticated API for other systems. Errors have the shape
`{"error": {"code": "...", "message": "..."}}`. The demo company NovaTech Solutions is fictional."""


def create_app(settings: Settings | None = None, *, chat_model: ChatModel | None = None,
               transport: httpx.BaseTransport | None = None, extra_hosts: list[str] | None = None,
               web_dir: Path | None = None, brain: Brain | None = None) -> FastAPI:
    """Build the app. ``chat_model`` and ``transport`` are test seams (a scripted model, an httpx mock)."""
    owns_brain = brain is None
    brain = brain or Brain(settings or Settings.from_env(), chat_model=chat_model, transport=transport)
    web = web_dir or WEB_DIR

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        if owns_brain:
            brain.close()

    app = FastAPI(title="CompanyBrain", version=__version__, description=DESCRIPTION, lifespan=lifespan,
                  docs_url="/docs", openapi_url="/openapi.json", redoc_url=None)
    app.state.brain = brain
    install_error_handlers(app)

    max_body = brain.settings.max_upload_bytes * MAX_FILES_PER_REQUEST + 1024 * 1024

    @app.middleware("http")
    async def limit_body(request: Request, call_next):  # type: ignore[no-untyped-def]
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > max_body:
            return JSONResponse(body("too_large", "The request is too large."), status_code=413)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOOPBACK_HOSTS + list(extra_hosts or []))

    for module in (auth, core, ask, graph, documents, knowledge, sources, admin, external):
        app.include_router(module.router)

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str) -> Response:
        if path == "api" or path.startswith("api/"):
            return JSONResponse(body("not_found", "No such API endpoint."), status_code=404)
        index = web / "index.html"
        if not index.is_file():
            return HTMLResponse(NOT_BUILT)
        root = web.resolve()
        candidate = (web / path).resolve() if path else index
        if path and candidate.is_file() and root in candidate.parents:
            cache = "public, max-age=31536000, immutable" if "/assets/" in candidate.as_posix() else "no-cache"
            return FileResponse(candidate, headers={"Cache-Control": cache})
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app

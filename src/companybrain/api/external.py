"""The versioned external API (``/api/v1``) for other systems. Authenticated by API token, not by session."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header

from ..runtime import Brain
from ..services import external
from . import schemas
from .deps import get_brain

router = APIRouter(tags=["external-api"])


class ExternalAnswer(schemas.Answer):
    on_behalf_of: dict[str, Any]


@router.get("/api/v1/health", response_model=schemas.ExternalHealth, summary="Health and engine labels")
def health(brain: Brain = Depends(get_brain)) -> dict[str, Any]:
    """No authentication. Says which retrieval and answer engines are active."""
    return external.health(brain)


@router.post("/api/v1/ask", response_model=ExternalAnswer,
             summary="Ask on behalf of a user (Authorization: Bearer <token>)")
def ask(payload: schemas.ExternalAsk, authorization: str | None = Header(None),
        brain: Brain = Depends(get_brain)) -> dict[str, Any]:
    """The answer uses the permissions of ``on_behalf_of`` (an e-mail). An unknown e-mail gets company-wide
    documents only. The response has the same shape as ``POST /api/ask`` plus ``on_behalf_of``."""
    return external.ask_on_behalf(brain, authorization, payload.question, payload.on_behalf_of)

"""Ask CompanyBrain: questions, suggestions and conversations."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from ..access import Principal
from ..answer import service
from ..runtime import Brain
from . import schemas
from .deps import get_brain, get_principal

router = APIRouter(tags=["ask"])


@router.post("/api/ask", response_model=schemas.Answer, summary="Ask a question and get a cited answer")
def ask(payload: schemas.AskRequest, brain: Brain = Depends(get_brain),
        principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    """Answers only from documents and records the caller may see. Abstains when the evidence is weak."""
    return service.ask(brain, principal, payload.question, payload.conversation_id)


@router.get("/api/ask/suggestions", response_model=schemas.Suggestions, summary="Suggested questions")
def suggestions(principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return {"questions": service.SUGGESTED_QUESTIONS}


@router.get("/api/conversations", response_model=list[schemas.ConversationSummary],
            summary="The caller's conversations")
def conversations(brain: Brain = Depends(get_brain),
                  principal: Principal = Depends(get_principal)) -> list[dict[str, Any]]:
    return service.list_conversations(brain, principal)


@router.get("/api/conversations/{conversation_id}", response_model=schemas.Conversation,
            summary="One conversation with its answers")
def conversation(conversation_id: str, brain: Brain = Depends(get_brain),
                 principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.get_conversation(brain, principal, conversation_id)


@router.delete("/api/conversations/{conversation_id}", response_model=schemas.Ok, summary="Delete a conversation")
def delete_conversation(conversation_id: str, brain: Brain = Depends(get_brain),
                        principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    service.delete_conversation(brain, principal, conversation_id)
    return {"ok": True}

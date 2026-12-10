"""The provider-neutral chat model interface, its error type and the shared HTTP plumbing.

Every provider is spoken to with plain ``httpx`` (no vendor SDKs). The model layer is optional: with no provider
configured the product answers with its deterministic engine and says so.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol, runtime_checkable

import httpx

from .. import USER_AGENT


class LLMError(Exception):
    """A model call failed. ``code`` is ``llm_required``, ``llm_error`` or ``provider_error``."""

    def __init__(self, code: str, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass(frozen=True)
class ChatTurn:
    role: Literal["user", "assistant"]
    content: str


@runtime_checkable
class ChatModel(Protocol):
    """A chat model that returns one complete answer."""

    provider: str
    model: str

    def complete(self, system: str, turns: Sequence[ChatTurn]) -> str:
        """The answer text; raises :class:`LLMError` on failure."""
        ...


def merge_turns(turns: Sequence[ChatTurn]) -> list[ChatTurn]:
    """Merge consecutive same-role turns and make the conversation start with a user turn."""
    merged: list[ChatTurn] = []
    for turn in turns:
        if merged and merged[-1].role == turn.role:
            merged[-1] = ChatTurn(turn.role, merged[-1].content + "\n\n" + turn.content)
        else:
            merged.append(turn)
    if merged and merged[0].role != "user":
        merged.insert(0, ChatTurn("user", "(conversation continues)"))
    return merged


class HttpFactory:
    """Creates httpx clients; tests inject a transport here so nothing touches the network."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self.transport = transport

    def client(self, timeout: float | httpx.Timeout = 60.0, *, follow_redirects: bool = False) -> httpx.Client:
        kwargs: dict[str, Any] = {"timeout": timeout, "headers": {"User-Agent": USER_AGENT},
                                  "follow_redirects": follow_redirects}
        if self.transport is not None:
            kwargs["transport"] = self.transport
        return httpx.Client(**kwargs)


def error_fields(payload: Any, fallback: str) -> tuple[str | None, str]:
    """``(code, message)`` from the error body shapes providers use."""
    if isinstance(payload, list) and payload:
        payload = payload[0]
    if isinstance(payload, dict):
        err = payload.get("error")
        if isinstance(err, dict):
            code = err.get("code") or err.get("type") or err.get("status")
            return (str(code) if code is not None else None), str(err.get("message") or fallback)
        if isinstance(err, str):
            return err, str(payload.get("error_description") or payload.get("message") or err)
        if "detail" in payload:
            detail = payload["detail"]
            return None, detail if isinstance(detail, str) else json.dumps(detail)
    return None, fallback


def provider_http_error(provider: str, response: httpx.Response) -> LLMError:
    try:
        payload = response.json()
    except ValueError:
        payload = None
    code, message = error_fields(payload, response.text.strip()[:300] or f"HTTP {response.status_code}")
    status = response.status_code
    if status in (401, 403):
        text = f"{provider} rejected the credentials (HTTP {status}): {message}"
    elif status == 429:
        text = f"{provider} rate limit or quota reached (HTTP 429): {message}"
    elif status == 404:
        text = f"{provider} could not find that model or endpoint (HTTP 404): {message}"
    else:
        text = f"{provider} returned HTTP {status}: {message}"
    if code:
        text += f" [{code}]"
    return LLMError("provider_error", text, status=status)


def network_error(provider: str, exc: Exception) -> LLMError:
    if isinstance(exc, httpx.TimeoutException):
        return LLMError("provider_error", f"{provider} did not respond in time.")
    return LLMError("provider_error", f"Could not reach {provider} ({type(exc).__name__}).")

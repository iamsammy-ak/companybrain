"""Chat model clients: OpenAI-compatible chat completions (OpenAI, OpenRouter, Ollama), Anthropic and Gemini."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from urllib.parse import quote

import httpx

from .base import ChatTurn, HttpFactory, LLMError, merge_turns, network_error, provider_http_error

OPENAI_BASE_URL = "https://api.openai.com/v1"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OLLAMA_BASE_URL = "http://127.0.0.1:11434/v1"
ANTHROPIC_BASE_URL = "https://api.anthropic.com/v1"
ANTHROPIC_VERSION = "2023-06-01"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
MAX_TOKENS = 2048
TIMEOUT = httpx.Timeout(120.0, connect=15.0)


def _post(http: HttpFactory, label: str, url: str, *, headers: dict[str, str], body: dict[str, Any],
          params: dict[str, str] | None = None) -> Any:
    try:
        with http.client(TIMEOUT) as client:
            response = client.post(url, json=body, headers=headers, params=params)
    except httpx.HTTPError as exc:
        raise network_error(label, exc) from exc
    if response.status_code >= 400:
        raise provider_http_error(label, response)
    try:
        return response.json()
    except ValueError as exc:
        raise LLMError("llm_error", f"{label} returned a response that is not JSON.") from exc


def _non_empty(label: str, text: str) -> str:
    text = text.strip()
    if not text:
        raise LLMError("llm_error", f"{label} returned an empty answer.")
    return text


class ChatCompletionsModel:
    """``POST {base}/chat/completions`` and read ``choices[0].message.content``."""

    def __init__(self, *, provider: str, label: str, model: str, base_url: str, http: HttpFactory,
                 api_key: str | None = None, extra_headers: dict[str, str] | None = None) -> None:
        self.provider = provider
        self.label = label
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._http = http
        self._api_key = api_key
        self._extra = extra_headers or {}

    def complete(self, system: str, turns: Sequence[ChatTurn]) -> str:
        headers = dict(self._extra)
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        messages = [{"role": "system", "content": system}] + [{"role": t.role, "content": t.content} for t in turns]
        payload = _post(self._http, self.label, f"{self.base_url}/chat/completions", headers=headers,
                        body={"model": self.model, "messages": messages, "temperature": 0})
        choices = payload.get("choices") or []
        content = (choices[0].get("message") or {}).get("content") if choices else ""
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        return _non_empty(self.label, content or "")


class AnthropicModel:
    """``POST /v1/messages`` and join the text blocks."""

    provider = "anthropic"

    def __init__(self, *, model: str, api_key: str, http: HttpFactory, base_url: str = ANTHROPIC_BASE_URL) -> None:
        self.model = model
        self._api_key = api_key
        self._http = http
        self.base_url = base_url.rstrip("/")

    def complete(self, system: str, turns: Sequence[ChatTurn]) -> str:
        messages = [{"role": t.role, "content": t.content} for t in merge_turns(turns)]
        payload = _post(self._http, "Anthropic", f"{self.base_url}/messages",
                        headers={"x-api-key": self._api_key, "anthropic-version": ANTHROPIC_VERSION},
                        body={"model": self.model, "max_tokens": MAX_TOKENS, "system": system,
                              "messages": messages, "temperature": 0})
        text = "".join(block.get("text", "") for block in payload.get("content") or []
                       if isinstance(block, dict) and block.get("type") == "text")
        return _non_empty("Anthropic", text)


class GeminiModel:
    """``POST /v1beta/models/{model}:generateContent`` and join the candidate's text parts."""

    provider = "gemini"

    def __init__(self, *, model: str, api_key: str, http: HttpFactory, base_url: str = GEMINI_BASE_URL) -> None:
        self.model = model[len("models/"):] if model.startswith("models/") else model
        self._api_key = api_key
        self._http = http
        self.base_url = base_url.rstrip("/")

    def complete(self, system: str, turns: Sequence[ChatTurn]) -> str:
        contents = [{"role": "model" if t.role == "assistant" else "user", "parts": [{"text": t.content}]}
                    for t in merge_turns(turns)]
        payload = _post(self._http, "Google Gemini",
                        f"{self.base_url}/models/{quote(self.model, safe='')}:generateContent",
                        headers={"x-goog-api-key": self._api_key},
                        body={"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
                              "generationConfig": {"temperature": 0}})
        block = (payload.get("promptFeedback") or {}).get("blockReason")
        if block:
            raise LLMError("llm_error", f"Google Gemini blocked the request ({block}).")
        text = ""
        for candidate in payload.get("candidates") or []:
            for part in (candidate.get("content") or {}).get("parts") or []:
                if part.get("text") and not part.get("thought"):
                    text += part["text"]
            break
        return _non_empty("Google Gemini", text)

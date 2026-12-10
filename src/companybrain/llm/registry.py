"""Provider catalogue and the credential file.

Keys come from Administration → AI model (stored in ``<home>/credentials.json``, owner-only where the platform
supports it) or from environment variables; a key saved in the app wins. The API never returns a key, only whether
one is configured and a masked tail. A model is *connected* when a provider and a model id are selected and the
provider has what it needs; otherwise the product runs on its deterministic engine.
"""

from __future__ import annotations

import copy
import json
import os
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .base import ChatModel, ChatTurn, HttpFactory, LLMError
from .providers import (
    ANTHROPIC_BASE_URL,
    GEMINI_BASE_URL,
    OLLAMA_BASE_URL,
    OPENAI_BASE_URL,
    OPENROUTER_BASE_URL,
    AnthropicModel,
    ChatCompletionsModel,
    GeminiModel,
)

PROVIDER_IDS = ("openai", "anthropic", "gemini", "openrouter", "ollama")
NO_MODEL_LABEL = "Deterministic engine: no language model connected"


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    needs_key: bool
    key_env: tuple[str, ...]
    default_base: str
    base_editable: bool


SPECS: dict[str, ProviderSpec] = {
    "openai": ProviderSpec("OpenAI", True, ("OPENAI_API_KEY",), OPENAI_BASE_URL, True),
    "anthropic": ProviderSpec("Anthropic", True, ("ANTHROPIC_API_KEY",), ANTHROPIC_BASE_URL, False),
    "gemini": ProviderSpec("Google Gemini", True, ("GEMINI_API_KEY", "GOOGLE_API_KEY"), GEMINI_BASE_URL, False),
    "openrouter": ProviderSpec("OpenRouter", True, ("OPENROUTER_API_KEY",), OPENROUTER_BASE_URL, False),
    "ollama": ProviderSpec("Ollama (local)", False, (), OLLAMA_BASE_URL, True),
}


def mask_key(key: str | None) -> str | None:
    """A masked tail that identifies a key without revealing it."""
    if not key:
        return None
    if len(key) >= 12:
        return f"…{key[-4:]}"
    return "…"


def write_private(path: Path, text: str) -> None:
    """Atomically write ``text`` to ``path`` with mode 0600 on POSIX."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    fd = os.open(tmp, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(text.encode("utf-8"))
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    if os.name == "posix":
        os.chmod(path, 0o600)


class ModelRegistry:
    """Resolves keys and base URLs, remembers the active model and builds :class:`ChatModel` instances."""

    def __init__(self, path: Path, http: HttpFactory) -> None:
        self.path = Path(path)
        self.http = http
        self._lock = threading.RLock()

    # ------------------------------------------------------------------ the credential file
    def _read(self) -> dict[str, Any]:
        with self._lock:
            if not self.path.is_file():
                return {"providers": {}, "active": None}
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except ValueError:
                return {"providers": {}, "active": None}
            data.setdefault("providers", {})
            data.setdefault("active", None)
            return data

    def _write(self, data: dict[str, Any]) -> None:
        with self._lock:
            write_private(self.path, json.dumps(data, indent=2))

    # ------------------------------------------------------------------ resolution
    def key(self, pid: str) -> tuple[str | None, str | None]:
        """``(api_key, "settings" | "env")`` or ``(None, None)``."""
        stored = self._read()["providers"].get(pid, {}).get("api_key")
        if stored:
            return stored, "settings"
        for env in SPECS[pid].key_env:
            value = os.environ.get(env, "").strip()
            if value:
                return value, "env"
        return None, None

    def base_url(self, pid: str) -> str:
        stored = self._read()["providers"].get(pid, {}).get("base_url")
        if stored:
            url = stored
        elif pid == "ollama" and os.environ.get("OLLAMA_HOST", "").strip():
            url = os.environ["OLLAMA_HOST"].strip()
            if "://" not in url:
                url = "http://" + url
        else:
            url = SPECS[pid].default_base
        url = url.rstrip("/")
        if pid == "ollama" and not url.endswith("/v1"):
            url += "/v1"
        return url

    def configured(self, pid: str) -> bool:
        if pid == "ollama":
            return bool(self._read()["providers"].get(pid, {}).get("base_url")
                        or os.environ.get("OLLAMA_HOST", "").strip())
        return self.key(pid)[0] is not None

    def active(self) -> dict[str, str] | None:
        """The selected ``{"provider", "model"}`` when its provider is usable, else ``None``."""
        chosen = self._read().get("active")
        if not chosen:
            env = os.environ.get("COMPANYBRAIN_MODEL", "").strip()
            if ":" in env:
                provider, model = env.split(":", 1)
                chosen = {"provider": provider.strip(), "model": model.strip()}
        if not chosen or chosen.get("provider") not in SPECS or not chosen.get("model"):
            return None
        if not self.configured(chosen["provider"]):
            return None
        return {"provider": chosen["provider"], "model": chosen["model"]}

    def info(self) -> dict[str, Any]:
        """What the settings page shows. Never contains a key."""
        active = self.active()
        providers = []
        for pid in PROVIDER_IDS:
            spec = SPECS[pid]
            key, source = self.key(pid) if spec.needs_key else (None, None)
            providers.append({"id": pid, "name": spec.name, "needs_key": spec.needs_key,
                              "configured": self.configured(pid), "key_hint": mask_key(key), "key_source": source,
                              "base_url": self.base_url(pid) if spec.base_editable else None,
                              "base_url_editable": spec.base_editable})
        label = NO_MODEL_LABEL
        if active:
            label = f"Model connected: {SPECS[active['provider']].name} · {active['model']}"
        return {"connected": active is not None, "provider": active["provider"] if active else None,
                "model": active["model"] if active else None, "label": label, "providers": providers}

    # ------------------------------------------------------------------ changes
    def save(self, provider: str, model: str, *, api_key: str | None = None, base_url: str | None = None) -> None:
        """Store the provider settings and make this model the active one. ``None`` leaves a field unchanged."""
        if provider not in SPECS:
            raise LLMError("llm_required", "Unknown provider.")
        if not model.strip():
            raise LLMError("llm_required", "Choose a model id.")
        data = self._read()
        entry = data["providers"].setdefault(provider, {})
        if api_key is not None and api_key.strip():
            entry["api_key"] = api_key.strip()
        if base_url is not None:
            if base_url.strip():
                entry["base_url"] = base_url.strip()
            else:
                entry.pop("base_url", None)
        data["active"] = {"provider": provider, "model": model.strip()}
        self._write(data)
        if not self.configured(provider):
            data["active"] = None
            self._write(data)
            raise LLMError("llm_required", f"{SPECS[provider].name} needs an API key before it can be used.")

    def disconnect(self, *, forget_keys: bool = False) -> None:
        data = self._read()
        data["active"] = None
        if forget_keys:
            data["providers"] = {}
        self._write(copy.deepcopy(data))

    # ------------------------------------------------------------------ models
    def build(self, provider: str, model: str) -> ChatModel:
        if provider == "ollama":
            return ChatCompletionsModel(provider="ollama", label="Ollama", model=model,
                                        base_url=self.base_url("ollama"), http=self.http)
        key, _ = self.key(provider)
        if not key:
            raise LLMError("llm_required", f"Add an API key for {SPECS[provider].name} first.")
        if provider == "anthropic":
            return AnthropicModel(model=model, api_key=key, http=self.http)
        if provider == "gemini":
            return GeminiModel(model=model, api_key=key, http=self.http)
        label = "OpenAI" if provider == "openai" else "OpenRouter"
        return ChatCompletionsModel(provider=provider, label=label, model=model, base_url=self.base_url(provider),
                                    http=self.http, api_key=key)

    def active_model(self) -> ChatModel | None:
        active = self.active()
        if not active:
            return None
        try:
            return self.build(active["provider"], active["model"])
        except LLMError:
            return None

    def test(self) -> dict[str, Any]:
        """Send a tiny prompt to the active model and report success and latency (never raises)."""
        started = time.perf_counter()
        model = self.active_model()
        if model is None:
            return {"ok": False, "message": "No model is connected.", "latency_ms": 0}
        try:
            reply = model.complete("You are a connection test. Reply with the single word OK.",
                                   [ChatTurn("user", "Reply with OK.")])
            return {"ok": True, "message": f"{model.model} replied: {reply[:60]}",
                    "latency_ms": int((time.perf_counter() - started) * 1000)}
        except LLMError as exc:
            return {"ok": False, "message": exc.message, "latency_ms": int((time.perf_counter() - started) * 1000)}

"""The optional language-model path, with a scripted model and mocked HTTP: nothing here touches the network."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import BaseModel

from companybrain.answer.citations import ABSTAIN
from companybrain.answer.generate import SYSTEM, build_prompt
from companybrain.answer.service import ask
from companybrain.llm.base import ChatTurn, HttpFactory, LLMError, merge_turns
from companybrain.llm.jsonout import complete_json, extract_json
from companybrain.llm.providers import AnthropicModel, ChatCompletionsModel, GeminiModel
from companybrain.llm.registry import ModelRegistry, mask_key
from companybrain.runtime import Brain

from .conftest import ADMIN, EMPLOYEE, client_for, leaks, upload, who

QUESTION = "What did management decide about the cloud migration?"


class ScriptedModel:
    """A chat model that answers from a function and records what it was sent."""

    provider = "scripted"
    model = "scripted-1"

    def __init__(self, reply: Callable[[str, Sequence[ChatTurn]], str] | str) -> None:
        self.reply = reply
        self.calls: list[tuple[str, list[ChatTurn]]] = []

    def complete(self, system: str, turns: Sequence[ChatTurn]) -> str:
        self.calls.append((system, list(turns)))
        return self.reply(system, turns) if callable(self.reply) else self.reply


def test_a_fully_cited_model_answer_is_used_and_labelled(make_brain: Callable[..., Brain]) -> None:
    model = ScriptedModel("Management chose a phased migration to Nordlicht Cloud in three waves [1]. "
                          "A big-bang cutover was rejected [1][2].")
    brain = make_brain(chat_model=model)
    answer = ask(brain, who(brain, EMPLOYEE), QUESTION, persist=False)
    assert answer["answer"] == ("Management chose a phased migration to Nordlicht Cloud in three waves [1]. "
                                "A big-bang cutover was rejected [1][2].")
    assert answer["engine"]["answer"] == "model"
    assert answer["engine"]["answer_label"] == "Model connected: scripted · scripted-1"
    assert answer["engine"]["model"] == {"connected": True, "provider": "scripted", "model": "scripted-1",
                                         "label": "Model connected: scripted · scripted-1"}
    assert [c["n"] for c in answer["citations"]] == [1, 2] and answer["trace"]["answer"]["engine"] == "model"
    assert answer["citations"][0]["document_id"] == "doc_management_meeting_cloud_migration"
    # The model saw the system rules and only evidence this user may open.
    system, turns = model.calls[0]
    assert system == SYSTEM and "ONLY the numbered evidence" in system and ABSTAIN in system
    prompt = turns[-1].content
    assert prompt.startswith("Evidence:\n\n[1] ") and prompt.endswith(f"Question: {QUESTION}")
    assert not leaks(prompt), "restricted text was sent to the model"
    assert brain.engine_status()["answer"] == "model"


@pytest.mark.parametrize("reply,reason", [
    ("Management chose a phased migration [1]. It will certainly save a lot of money.", "had no valid citation"),
    ("Management chose a phased migration to Nordlicht Cloud.", "had no valid citation"),
    ("The migration was approved [99].", "had no valid citation"),
    ("", "cited no evidence"),
])
def test_an_uncited_model_answer_is_replaced_by_the_extractive_one(make_brain: Callable[..., Brain], reply: str,
                                                                  reason: str) -> None:
    brain = make_brain(chat_model=ScriptedModel(reply))
    answer = ask(brain, who(brain, EMPLOYEE), QUESTION, persist=False)
    assert answer["engine"]["answer"] == "extractive"
    assert answer["engine"]["answer_label"] == "Extractive answer (the connected model's answer was not used)"
    assert "phased migration to Nordlicht Cloud" in answer["answer"] and "certainly save" not in answer["answer"]
    note = answer["trace"]["answer"]["model_note"]
    assert reason in note and note.endswith("The extractive answer is shown instead.")
    assert answer["trace"]["answer"]["dropped_sentences"] == 0 and answer["citations"]


def test_a_failing_model_call_falls_back_to_the_extractive_answer(make_brain: Callable[..., Brain]) -> None:
    def fail(_system: str, _turns: Sequence[ChatTurn]) -> str:
        raise LLMError("provider_error", "The provider returned HTTP 500: upstream error")

    brain = make_brain(chat_model=ScriptedModel(fail))
    answer = ask(brain, who(brain, EMPLOYEE), QUESTION, persist=False)
    assert answer["engine"]["answer"] == "extractive" and not answer["abstained"]
    assert "The model call failed: The provider returned HTTP 500" in answer["trace"]["answer"]["model_note"]
    assert "phased migration to Nordlicht Cloud" in answer["answer"]


def test_model_abstention_and_no_call_without_evidence(make_brain: Callable[..., Brain]) -> None:
    model = ScriptedModel(ABSTAIN)
    brain = make_brain(chat_model=model)
    answer = ask(brain, who(brain, EMPLOYEE), QUESTION, persist=False)
    assert answer["engine"]["answer"] == "extractive" and "phased migration" in answer["answer"]
    assert "found no answer in the evidence" in answer["trace"]["answer"]["model_note"]
    calls = len(model.calls)
    # With nothing retrieved for this user the model is never asked: it cannot answer from its own knowledge.
    refused = ask(brain, who(brain, EMPLOYEE), "What provision is proposed for the Alpine receivables?", persist=False)
    assert refused["abstained"] and refused["answer"] == ABSTAIN and len(model.calls) == calls
    nothing = ask(brain, who(brain, EMPLOYEE), "Who won the football world cup?", persist=False)
    assert nothing["abstained"] and len(model.calls) == calls


def test_previous_turns_are_sent_as_history(make_brain: Callable[..., Brain]) -> None:
    model = ScriptedModel("Late deliveries by Meridian Logistics caused the delay [1].")
    brain = make_brain(chat_model=model)
    principal = who(brain, EMPLOYEE)
    first = ask(brain, principal, "What is causing the delay of the Alpine Retail Rollout?")
    ask(brain, principal, "Have we faced this problem before?", first["conversation_id"])
    turns = model.calls[-1][1]
    assert [t.role for t in turns] == ["user", "assistant", "user"]
    assert turns[0].content == "What is causing the delay of the Alpine Retail Rollout?"
    assert turns[1].content.startswith("Late deliveries by Meridian Logistics")
    prompt = build_prompt("Q?", [{"n": 1, "title": "Old policy", "date": "2025-01-01", "superseded": True,
                                  "excerpt": "x" * 2000}], [])
    assert "[1] Old policy · 2025-01-01 · SUPERSEDED VERSION" in prompt[0].content and len(prompt[0].content) < 1100


def test_model_summary_and_decisions_for_uploaded_documents(make_brain: Callable[..., Brain]) -> None:
    text = ("# Parking Policy Update\n\nThe facilities team reviewed the car park after several complaints about "
            "missing spaces for visitors. It was decided that ten spaces next to the entrance are reserved for "
            "visitors from 1 April 2026. Employees keep their current badges and no fee is introduced.\n")

    def reply(system: str, _turns: Sequence[ChatTurn]) -> str:
        if system.startswith("You summarise business documents"):
            return "Here you go:\n```json\n" + json.dumps({
                "summary": "Ten visitor spaces are reserved next to the entrance from 1 April 2026.",
                "decisions": ["It was decided that ten spaces next to the entrance are reserved for visitors from "
                              "1 April 2026.", "The CEO decided to sell the car park."]}) + "\n```"
        return "Not relevant."

    brain = make_brain(chat_model=ScriptedModel(reply))
    client = client_for(brain, ADMIN)
    result = upload(client, "parking-policy-update.txt", text.encode("utf-8"))
    doc = client.get(f"/api/documents/{result['document_id']}").json()
    assert doc["summary"] == "Ten visitor spaces are reserved next to the entrance from 1 April 2026."
    assert doc["summary_engine"] == doc["methods"]["summary"] == "model:scripted/scripted-1"
    assert doc["methods"]["decisions"] == "model:scripted/scripted-1"
    quotes = [d["text"] for d in doc["decision_sentences"]]
    assert quotes == ["It was decided that ten spaces next to the entrance are reserved for visitors from "
                      "1 April 2026."], "a decision the document does not contain is dropped"
    # A model that fails leaves the deterministic summary in place.
    broken = make_brain(chat_model=ScriptedModel(lambda _s, _t: "no json here at all"))
    doc = client_for(broken, ADMIN)
    result = upload(doc, "parking-policy-update.txt", text.encode("utf-8"))
    fallback = doc.get(f"/api/documents/{result['document_id']}").json()
    assert fallback["status"] == "ready" and fallback["summary_engine"] == "extractive" and fallback["summary"]


# ---------------------------------------------------------------------------------------------- settings
def test_model_settings_never_return_a_key(make_brain: Callable[..., Brain]) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "OK"}}]})

    brain = make_brain(transport=httpx.MockTransport(handler))
    client = client_for(brain, ADMIN)
    initial = client.get("/api/settings/model").json()
    assert initial["connected"] is False and initial["label"] == "Deterministic engine: no language model connected"
    assert [p["id"] for p in initial["providers"]] == ["openai", "anthropic", "gemini", "openrouter", "ollama"]
    assert all(p["key_hint"] is None and not p["configured"] for p in initial["providers"])
    assert client.post("/api/settings/model/test").json() == {"ok": False, "message": "No model is connected.",
                                                              "latency_ms": 0}
    missing = client.put("/api/settings/model", json={"provider": "openai", "model": "gpt-test"})
    assert missing.status_code == 400 and missing.json()["error"]["code"] == "llm_required"
    assert client.put("/api/settings/model", json={"provider": "nope", "model": "x"}).status_code == 400

    key = "test-key-0123456789"
    saved = client.put("/api/settings/model", json={"provider": "openai", "model": "gpt-test", "api_key": key})
    assert saved.status_code == 200
    body = saved.json()
    assert body["connected"] and body["provider"] == "openai" and body["model"] == "gpt-test"
    assert body["label"] == "Model connected: OpenAI · gpt-test"
    openai = next(p for p in body["providers"] if p["id"] == "openai")
    assert openai["key_hint"] == "…6789" and openai["key_source"] == "settings" and openai["configured"]
    for path in ("/api/settings/model", "/api/system/status", "/api/auth/me", "/api/admin/audit"):
        assert key not in client.get(path).text, path
    stored = json.loads(brain.settings.credentials_path.read_text(encoding="utf-8"))
    assert stored["providers"]["openai"]["api_key"] == key, "the key lives in the data folder, outside the repo"
    assert key not in Path(brain.settings.db_path).read_bytes().decode("latin-1")

    test = client.post("/api/settings/model/test").json()
    assert test["ok"] is True and test["message"] == "gpt-test replied: OK"
    assert seen[0].url == "https://api.openai.com/v1/chat/completions"
    assert seen[0].headers["authorization"] == f"Bearer {key}"
    assert client.get("/api/system/status").json()["engine"]["answer"] == "model"
    employee = client_for(brain, EMPLOYEE)
    assert employee.get("/api/settings/model").status_code == 200 and key not in employee.get(
        "/api/settings/model").text
    assert employee.put("/api/settings/model", json={"provider": "openai", "model": "x"}).status_code == 403
    assert employee.post("/api/settings/model/test").status_code == 403
    assert employee.delete("/api/settings/model").status_code == 403

    off = client.delete("/api/settings/model").json()
    assert off["connected"] is False and next(p for p in off["providers"] if p["id"] == "openai")["configured"]
    gone = client.delete("/api/settings/model", params={"forget_keys": True}).json()
    assert not next(p for p in gone["providers"] if p["id"] == "openai")["configured"]
    assert "api_key" not in brain.settings.credentials_path.read_text(encoding="utf-8")
    actions = {e["action"] for e in client.get("/api/admin/audit", params={"action": "settings"}).json()["items"]}
    assert actions == {"settings.model_changed", "settings.model_tested", "settings.model_disconnected"}


def test_registry_reads_environment_keys_and_masks_them(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    registry = ModelRegistry(tmp_path / "credentials.json", HttpFactory())
    assert registry.active() is None and registry.active_model() is None
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-from-env-42")
    monkeypatch.setenv("COMPANYBRAIN_MODEL", "anthropic:some-model")
    assert registry.active() == {"provider": "anthropic", "model": "some-model"}
    info = registry.info()
    anthropic = next(p for p in info["providers"] if p["id"] == "anthropic")
    assert anthropic["key_hint"] == "…v-42" and anthropic["key_source"] == "env" and info["connected"]
    assert "test-key-from-env-42" not in json.dumps(info)
    assert isinstance(registry.active_model(), AnthropicModel)
    monkeypatch.setenv("OLLAMA_HOST", "localhost:11434")
    assert registry.base_url("ollama") == "http://localhost:11434/v1" and registry.configured("ollama")
    assert mask_key("short") == "…" and mask_key(None) is None
    (tmp_path / "credentials.json").write_text("{not json", encoding="utf-8")
    assert registry.info()["providers"][0]["configured"] is False


# ---------------------------------------------------------------------------------------------- providers
def provider(handler: Callable[[httpx.Request], httpx.Response]) -> tuple[HttpFactory, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return HttpFactory(httpx.MockTransport(record)), seen


TURNS = [ChatTurn("user", "First question"), ChatTurn("assistant", "First answer"), ChatTurn("user", "Second")]


def test_chat_completions_request_and_response() -> None:
    http, seen = provider(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": " Hello [1] "}}]}))
    model = ChatCompletionsModel(provider="openrouter", label="OpenRouter", model="vendor/model-x",
                                 base_url="https://openrouter.ai/api/v1/", http=http, api_key="test-key")
    assert model.complete("SYSTEM RULES", TURNS) == "Hello [1]"
    request = seen[0]
    assert request.method == "POST" and request.url == "https://openrouter.ai/api/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer test-key" and "companybrain" in request.headers["user-agent"]
    assert json.loads(request.content) == {"model": "vendor/model-x", "temperature": 0, "messages": [
        {"role": "system", "content": "SYSTEM RULES"}, {"role": "user", "content": "First question"},
        {"role": "assistant", "content": "First answer"}, {"role": "user", "content": "Second"}]}
    local, seen = provider(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]}))
    ChatCompletionsModel(provider="ollama", label="Ollama", model="llama", base_url="http://127.0.0.1:11434/v1",
                         http=local).complete("s", TURNS[:1])
    assert "authorization" not in seen[0].headers


def test_anthropic_request_and_response() -> None:
    http, seen = provider(lambda r: httpx.Response(200, json={"content": [
        {"type": "text", "text": "Part one. "}, {"type": "tool_use", "id": "x"},
        {"type": "text", "text": "Part two."}]}))
    model = AnthropicModel(model="model-a", api_key="test-key", http=http)
    assert model.complete("SYSTEM RULES", [ChatTurn("assistant", "Earlier answer"), *TURNS]) == "Part one. Part two."
    request = seen[0]
    assert request.url == "https://api.anthropic.com/v1/messages"
    assert request.headers["x-api-key"] == "test-key" and request.headers["anthropic-version"] == "2023-06-01"
    assert "authorization" not in request.headers
    body = json.loads(request.content)
    assert body["system"] == "SYSTEM RULES" and body["model"] == "model-a" and body["max_tokens"] == 2048
    assert [m["role"] for m in body["messages"]] == ["user", "assistant", "user", "assistant", "user"]
    assert body["messages"][0]["content"] == "(conversation continues)"


def test_gemini_request_and_response() -> None:
    http, seen = provider(lambda r: httpx.Response(200, json={"candidates": [{"content": {"parts": [
        {"text": "Answer "}, {"text": "text."}]}}]}))
    model = GeminiModel(model="models/gem-1", api_key="test-key", http=http)
    assert model.complete("SYSTEM RULES", TURNS) == "Answer text."
    request = seen[0]
    assert str(request.url) == "https://generativelanguage.googleapis.com/v1beta/models/gem-1:generateContent"
    assert request.headers["x-goog-api-key"] == "test-key" and "key=" not in str(request.url)
    body = json.loads(request.content)
    assert body["systemInstruction"] == {"parts": [{"text": "SYSTEM RULES"}]}
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]
    assert body["generationConfig"] == {"temperature": 0}


@pytest.mark.parametrize("status,payload,expected", [
    (401, {"error": {"message": "bad key", "type": "invalid_api_key"}}, "rejected the credentials (HTTP 401): bad key"),
    (429, {"error": {"message": "slow down"}}, "rate limit or quota reached"),
    (404, {"error": {"message": "no such model"}}, "could not find that model"),
    (500, {"detail": "boom"}, "returned HTTP 500: boom"),
])
def test_provider_errors_are_readable_and_never_contain_the_key(status: int, payload: Any, expected: str) -> None:
    http, _ = provider(lambda r: httpx.Response(status, json=payload))
    model = ChatCompletionsModel(provider="openai", label="OpenAI", model="m", base_url="https://api.openai.com/v1",
                                 http=http, api_key="test-key")
    with pytest.raises(LLMError) as caught:
        model.complete("s", TURNS[:1])
    assert caught.value.code == "provider_error" and expected in caught.value.message
    assert caught.value.status == status and "test-key" not in caught.value.message


def test_provider_network_and_empty_answers() -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    http, _ = provider(timeout)
    with pytest.raises(LLMError, match="did not respond in time"):
        AnthropicModel(model="m", api_key="test-key", http=http).complete("s", TURNS[:1])
    http, _ = provider(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "  "}}]}))
    with pytest.raises(LLMError):
        ChatCompletionsModel(provider="openai", label="OpenAI", model="m", base_url="https://api.openai.com/v1",
                             http=http, api_key="test-key").complete("s", TURNS[:1])
    http, _ = provider(lambda r: httpx.Response(200, text="<html>gateway</html>"))
    with pytest.raises(LLMError):
        GeminiModel(model="m", api_key="test-key", http=http).complete("s", TURNS[:1])
    assert [t.role for t in merge_turns([ChatTurn("user", "a"), ChatTurn("user", "b")])] == ["user"]


# ---------------------------------------------------------------------------------------------- structured output
class Notes(BaseModel):
    summary: str
    decisions: list[str] = []


def test_extract_json_from_prose_fences_and_strings() -> None:
    assert extract_json('Sure! ```json\n{"a": 1}\n``` done') == {"a": 1}
    assert extract_json('prefix {"text": "a } brace and a \\" quote", "n": [1, 2]} suffix') == {
        "text": 'a } brace and a " quote', "n": [1, 2]}
    assert extract_json("[1, 2, 3] trailing") == [1, 2, 3]
    with pytest.raises(ValueError):
        extract_json("no json at all")


def test_complete_json_repairs_once_then_gives_up() -> None:
    replies = iter(['{"summary": 5, "decisions": "none"}', '{"summary": "Fixed", "decisions": []}'])
    model = ScriptedModel(lambda _s, _t: next(replies))
    assert complete_json(model, "system", [ChatTurn("user", "doc")], Notes) == Notes(summary="Fixed")
    assert len(model.calls) == 2
    repair = model.calls[1][1]
    assert [t.role for t in repair] == ["user", "assistant", "user"] and "not valid JSON" in repair[-1].content
    stubborn = ScriptedModel("still not json")
    with pytest.raises(LLMError) as caught:
        complete_json(stubborn, "system", [ChatTurn("user", "doc")], Notes)
    assert caught.value.code == "llm_error" and len(stubborn.calls) == 2

"""The runtime: one object that wires the store, the file store, the pipeline worker, the search index and the
optional model layer, and that every service function receives.

The API layer never touches the database directly; routers call service functions with a :class:`Brain` and the
caller's :class:`~companybrain.access.Principal`, so permission checks cannot be bypassed by any caller.
"""

from __future__ import annotations

import logging
import threading
from datetime import date
from typing import Any

import httpx
from pydantic import BaseModel, Field

from . import __version__, audit
from .access import Principal, system_principal
from .config import Settings
from .llm.base import ChatModel, ChatTurn, HttpFactory, LLMError
from .llm.jsonout import complete_json
from .llm.registry import NO_MODEL_LABEL, SPECS, ModelRegistry
from .pipeline.classify import DOC_TYPES
from .pipeline.entities import Gazetteer, build_gazetteer
from .pipeline.worker import PipelineWorker
from .retrieval.embeddings import SemanticEngine, fastembed_installed
from .retrieval.index import IndexManager
from .security import load_secret
from .services import feed
from .store import FileStore, Store, Tx
from .timeutil import now_iso, parse_day

log = logging.getLogger("companybrain")

KEYWORD_LABEL = "Keyword retrieval (BM25 + metadata + knowledge-graph expansion)"
HYBRID_LABEL = "Hybrid retrieval (BM25 + local embeddings, {model})"
EXTRACTIVE_LABEL = "Extractive answer: no language model connected"


class _DocumentNotes(BaseModel):
    summary: str = Field(min_length=1)
    decisions: list[str] = Field(default_factory=list)


class Brain:
    def __init__(self, settings: Settings | None = None, *, chat_model: ChatModel | None = None,
                 transport: httpx.BaseTransport | None = None) -> None:
        self.settings = settings or Settings.from_env()
        self.settings.ensure_dirs()
        self.log = log
        self.store = Store(self.settings.db_path)
        self.files = FileStore(self.settings.files_dir)
        self.secret = load_secret(self.settings.secret_path)
        self.http = HttpFactory(transport)
        self.llm = ModelRegistry(self.settings.credentials_path, self.http)
        self.model_override = chat_model
        self.semantic = SemanticEngine(self.settings.retrieval, self.settings.embed_model)
        self.index = IndexManager(self.store, self.semantic)
        self.worker = PipelineWorker(self)
        self.quiet = False  # set while seeding: no notifications, insights refreshed once at the end
        self._gazetteers: dict[str, tuple[int, Gazetteer]] = {}
        self._lock = threading.Lock()
        if self.settings.seed_demo and self.store.scalar("SELECT COUNT(*) FROM companies") == 0:
            from .seed.seeder import seed_demo

            seed_demo(self)
        self.worker.start()

    def close(self) -> None:
        self.worker.stop()
        self.store.close()

    # ------------------------------------------------------------------ time
    def today(self) -> date:
        return self.settings.today or date.today()

    def reference_date(self) -> date:
        """The day the demo data is relative to (the day the data folder was first seeded)."""
        return parse_day(self.store.get_meta("reference_date")) or self.today()

    # ------------------------------------------------------------------ identity
    def demo_company_id(self) -> str | None:
        return self.store.scalar("SELECT id FROM companies WHERE is_demo = 1 ORDER BY created_at LIMIT 1")

    @staticmethod
    def _principal(row: dict[str, Any], via: str = "session") -> Principal:
        return Principal(user_id=row["id"], account_id=row["account_id"], company_id=row["company_id"],
                         name=row["name"], email=row["email"], role=row["role"], department=row["department"],
                         title=row["title"], is_executive=bool(row["is_executive"]), via=via)

    def principal_for(self, company_id: str, user_id: str, via: str = "session") -> Principal | None:
        row = self.store.one("SELECT * FROM employees WHERE company_id = ? AND id = ? AND active = 1",
                             (company_id, user_id))
        return self._principal(row, via) if row else None

    def principal_by_email(self, company_id: str, email: str, via: str = "api_token") -> Principal | None:
        row = self.store.one("SELECT * FROM employees WHERE company_id = ? AND lower(email) = ? AND active = 1",
                             (company_id, email.strip().lower()))
        return self._principal(row, via) if row else None

    def session_principal(self, account_id: str, company_id: str) -> Principal | None:
        """The caller in the active company: the employee row linked to the signed-in account."""
        row = self.store.one("SELECT * FROM employees WHERE company_id = ? AND account_id = ? AND active = 1",
                             (company_id, account_id))
        return self._principal(row) if row else None

    # ------------------------------------------------------------------ directory
    def gazetteer(self, company_id: str) -> Gazetteer:
        stamp = int(self.store.get_setting(company_id, "directory_version", 0) or 0)
        cached = self._gazetteers.get(company_id)
        if cached and cached[0] == stamp:
            return cached[1]
        gazetteer = build_gazetteer(self.store, company_id)
        self._gazetteers[company_id] = (stamp, gazetteer)
        return gazetteer

    def directory_changed(self, company_id: str) -> None:
        """Call after people, projects, suppliers or customers change: names are re-read for matching."""
        self.store.set_setting(company_id, "directory_version",
                               int(self.store.get_setting(company_id, "directory_version", 0) or 0) + 1)

    @staticmethod
    def store_setting(tx: Tx, company_id: str, key: str, default: Any = None) -> Any:
        import json

        raw = tx.scalar("SELECT value FROM settings WHERE company_id = ? AND key = ?", (company_id, key))
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except ValueError:
            return raw

    # ------------------------------------------------------------------ engines
    def model(self) -> ChatModel | None:
        """The connected chat model, or ``None`` (deterministic engine)."""
        return self.model_override or self.llm.active_model()

    def model_info(self) -> dict[str, Any]:
        model = self.model()
        if model is None:
            return {"connected": False, "provider": None, "model": None, "label": NO_MODEL_LABEL}
        name = SPECS[model.provider].name if model.provider in SPECS else model.provider
        return {"connected": True, "provider": model.provider, "model": model.model,
                "label": f"Model connected: {name} · {model.model}"}

    def engine_status(self) -> dict[str, Any]:
        """Which engines are really active (shown in the UI, in every answer and in ``/api/system/status``)."""
        hybrid = self.semantic.active
        model = self.model_info()
        return {
            "retrieval": "hybrid" if hybrid else "keyword",
            "retrieval_label": HYBRID_LABEL.format(model=self.semantic.model_name) if hybrid else KEYWORD_LABEL,
            "semantic": {"active": hybrid, "installed": fastembed_installed(), "model": self.semantic.model_name,
                         "reason": self.semantic.reason,
                         "how_to_enable": 'pip install "companybrain[semantic]"'},
            "answer": "model" if model["connected"] else "extractive",
            "answer_label": model["label"] if model["connected"] else EXTRACTIVE_LABEL,
            "model": model,
            "version": __version__,
        }

    def model_document_intelligence(self, doc: dict[str, Any], text: str) -> dict[str, Any] | None:
        """With a model connected: a grounded summary and the decision sentences, else ``None``.

        Decisions must be verbatim quotes; anything the text does not contain is dropped."""
        model = self.model()
        if model is None:
            return None
        system = ("You summarise business documents. Use only the document text. Reply with JSON: "
                  '{"summary": "<at most 80 words>", "decisions": ["<verbatim sentence that states a decision>"]}. '
                  "Copy decision sentences exactly from the text; use an empty list when there are none.")
        try:
            notes = complete_json(model, system, [ChatTurn("user", f"Title: {doc['title']}\n\n{text[:12000]}")],
                                  _DocumentNotes)
        except LLMError as exc:
            self.log.warning("model summary failed for %s: %s", doc["id"], exc.message)
            return None
        normalised = " ".join(text.split())
        decisions = []
        for quote in notes.decisions:
            quote = " ".join(quote.split())
            if quote and quote in normalised:
                position = text.find(quote)
                decisions.append({"text": quote, "start": position if position >= 0 else None,
                                  "end": position + len(quote) if position >= 0 else None})
        return {"summary": notes.summary.strip(), "decisions": decisions,
                "engine": f"model:{model.provider}/{model.model}"}

    # ------------------------------------------------------------------ pipeline hooks
    def after_document_ready(self, doc: dict[str, Any], job: dict[str, Any]) -> None:
        company_id = doc["company_id"]
        label = DOC_TYPES.get(doc["doc_type"], "Document")
        simulated = bool(doc.get("simulated"))
        if job["kind"] == "reindex":  # maintenance: nothing new to announce
            audit.record(self.store, system_principal(company_id), "document.reindexed", target_type="document",
                         target_id=doc["id"], detail={"passages": doc.get("n_chunks")}, via="system")
            return
        if job["kind"] == "reprocess":
            kind, title = "document.reprocessed", f"{label} reprocessed: {doc['title']}"
        elif doc.get("supersedes_id"):
            kind, title = "document.updated", f"{label} updated: {doc['title']} (version {doc['version']})"
        elif doc["doc_type"] == "meeting_transcript":
            kind, title = "meeting.processed", f"Meeting transcript processed: {doc['title']}"
        else:
            kind, title = "document.indexed", f"New {label.lower()} indexed: {doc['title']}"
        when = doc["created_at"] if self.quiet else now_iso()
        with self.store.tx() as tx:
            feed.add_activity(tx, company_id, kind, title, summary=(doc.get("summary") or "")[:240],
                              actor_id=doc.get("uploaded_by"), record_type="document", record_id=doc["id"],
                              document_id=doc["id"], department=doc.get("department") or "", simulated=simulated,
                              created_at=when)
            audit.record(tx, system_principal(company_id), "document.indexed", target_type="document",
                         target_id=doc["id"], detail={"title": doc["title"], "job": job["kind"],
                                                      "passages": doc.get("n_chunks")}, via="system")
            if not self.quiet and doc.get("uploaded_by"):
                feed.notify(tx, company_id, "processing_finished", f"Processing finished: {doc['title']}",
                            body=f"{doc.get('n_chunks') or 0} passages are now searchable.",
                            link=f"/documents/{doc['id']}", user_id=doc["uploaded_by"], document_id=doc["id"])
        if not self.quiet:
            self.refresh_insights(company_id)

    def after_document_duplicate(self, doc: dict[str, Any], job: dict[str, Any]) -> None:
        if self.quiet or not doc.get("uploaded_by"):
            return
        feed.notify(self.store, doc["company_id"], "duplicate", f"Duplicate not indexed: {doc['filename']}",
                    body="An identical file is already in the knowledge base.",
                    link=f"/documents/{doc.get('duplicate_of')}", user_id=doc["uploaded_by"],
                    document_id=doc.get("duplicate_of"))

    def after_document_failed(self, doc: dict[str, Any], job: dict[str, Any], stage: str, message: str) -> None:
        if self.quiet:
            return
        with self.store.tx() as tx:
            feed.add_activity(tx, doc["company_id"], "document.failed", f"Processing failed: {doc['title']}",
                              summary=message, actor_id=doc.get("uploaded_by"), record_type="document",
                              record_id=doc["id"], document_id=doc["id"], audience="admins")
            if doc.get("uploaded_by"):
                feed.notify(tx, doc["company_id"], "processing_failed", f"Processing failed: {doc['title']}",
                            body=f"Stage: {stage}. {message}", link=f"/documents/{doc['id']}",
                            user_id=doc["uploaded_by"], document_id=doc["id"])

    def refresh_insights(self, company_id: str) -> None:
        from .insights.service import refresh

        try:
            refresh(self, company_id)
        except Exception:  # detectors must never break ingestion
            self.log.exception("insight refresh failed")

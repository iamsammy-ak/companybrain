"""Shared fixtures.

Every test runs offline: provider keys are removed from the environment, the data folder is a temporary directory,
retrieval is the keyword engine and the pipeline runs inline (synchronously). The demo company is seeded once per
session into a template folder (every document goes through the real pipeline); tests that change data get their
own copy of it, read-only tests share one.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from hypothesis.configuration import set_hypothesis_home_dir

from companybrain.access import Principal
from companybrain.app import create_app
from companybrain.config import Settings
from companybrain.runtime import Brain

KEY_VARS = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENROUTER_API_KEY",
            "OLLAMA_HOST", "COMPANYBRAIN_MODEL", "COMPANYBRAIN_RETRIEVAL", "COMPANYBRAIN_TODAY")
BASE_URL = "http://127.0.0.1:8810"
TODAY = date(2026, 3, 18)
COMPANY = "novatech"
REPO = Path(__file__).resolve().parents[1]

ADMIN = "emp_marco_bellini"
CEO = "emp_elena_marchetti"
CFO = "emp_sofia_ricci"
HR_HEAD = "emp_hannah_vogel"
PROCUREMENT_HEAD = "emp_luca_ferraro"
SALES_HEAD = "emp_javier_morales"
ENG_MANAGER = "emp_alessandro_russo"
EMPLOYEE = "emp_tom_becker"
BUYER = "emp_stefan_novak"

#: Documents an Engineering employee (Tom Becker) must never see, with facts that only they contain.
RESTRICTED_FOR_EMPLOYEE = {
    "doc_helvetia_master_supply_agreement": "Master Supply Agreement - Helvetia Components AG",
    "doc_baltic_circuit_works_quotation": "Quotation Q-2291 - Baltic Circuit Works",
    "doc_supplier_onboarding_sheet": "Supplier Onboarding Sheet",
    "doc_meridian_logistics_framework_agreement": "Framework Agreement - Meridian Logistics S.r.l.",
    "doc_quarterly_budget_workbook": "Quarterly Budget Workbook",
    "doc_board_update_deck": "Board Update Deck",
    "doc_monthly_finance_review": "Monthly Finance Review - February 2026",
    "doc_payroll_summary_and_salary_review": "Payroll Summary and Salary Review",
    "doc_alpine_receivables_credit_risk_memo": "Alpine Retail Group Receivables and Credit Risk Memo",
}
RESTRICTED_FACTS = ["612,400", "EUR 46,000", "Net 45", "184,000", "MSA-2041", "FA-0932", "3.4% of base payroll",
                    "payment plan in three instalments"]

set_hypothesis_home_dir(tempfile.mkdtemp(prefix="companybrain-hypothesis-"))


@pytest.fixture(scope="session", autouse=True)
def _offline_session() -> Iterator[None]:
    """Remove model keys for the whole session (session fixtures seed before per-test fixtures run)."""
    patch = pytest.MonkeyPatch()
    for var in KEY_VARS:
        patch.delenv(var, raising=False)
    yield
    patch.undo()


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for var in KEY_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("COMPANYBRAIN_HOME", str(tmp_path / "unused-home"))
    monkeypatch.setenv("COMPANYBRAIN_RETRIEVAL", "keyword")


def settings_for(home: Path, **overrides: Any) -> Settings:
    values: dict[str, Any] = {"home": home, "retrieval": "keyword", "inline_pipeline": True, "today": TODAY}
    values.update(overrides)
    return Settings(**values)


@pytest.fixture(scope="session")
def template_home(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A data folder with the demo company seeded through the real pipeline (built once)."""
    home = tmp_path_factory.mktemp("template") / "home"
    brain = Brain(settings_for(home))
    brain.close()
    return home


@pytest.fixture(scope="session")
def shared_brain(template_home: Path, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Brain]:
    """One runtime for tests that only read (asking questions adds audit rows, nothing else)."""
    home = tmp_path_factory.mktemp("shared") / "home"
    shutil.copytree(template_home, home)
    brain = Brain(settings_for(home))
    yield brain
    brain.close()


@pytest.fixture(scope="session")
def shared_app(shared_brain: Brain) -> Any:
    return create_app(brain=shared_brain)


@pytest.fixture
def make_brain(template_home: Path, tmp_path: Path) -> Iterator[Callable[..., Brain]]:
    """Factory for an isolated runtime on a copy of the seeded folder: ``make_brain(chat_model=..., **settings)``."""
    made: list[Brain] = []

    def factory(*, chat_model: Any = None, transport: Any = None, **overrides: Any) -> Brain:
        home = tmp_path / f"home{len(made)}"
        shutil.copytree(template_home, home)
        brain = Brain(settings_for(home, **overrides), chat_model=chat_model, transport=transport)
        made.append(brain)
        return brain

    yield factory
    for brain in made:
        brain.close()


@pytest.fixture
def brain(make_brain: Callable[..., Brain]) -> Brain:
    return make_brain()


@pytest.fixture
def empty_brain(tmp_path: Path) -> Iterator[Brain]:
    """A runtime with no demo data (for parser and pipeline unit tests)."""
    brain = Brain(settings_for(tmp_path / "empty", seed_demo=False))
    yield brain
    brain.close()


_OPEN_CLIENTS: list[TestClient] = []


@pytest.fixture(autouse=True)
def _close_clients() -> Iterator[None]:
    yield
    while _OPEN_CLIENTS:
        _OPEN_CLIENTS.pop().__exit__(None, None, None)


def client_for(app_or_brain: Any, user_id: str | None = None) -> TestClient:
    """A test client (signed in as ``user_id``). It is entered once, so all its requests share one event-loop
    thread instead of starting one per request; the autouse fixture above closes it after the test."""
    app = app_or_brain if not isinstance(app_or_brain, Brain) else create_app(brain=app_or_brain)
    client = TestClient(app, base_url=BASE_URL)
    client.__enter__()
    _OPEN_CLIENTS.append(client)
    if user_id:
        response = client.post("/api/auth/login", json={"user_id": user_id})
        assert response.status_code == 200, response.text
    return client


@pytest.fixture
def client(brain: Brain) -> TestClient:
    """A signed-in administrator on an isolated runtime."""
    return client_for(brain, ADMIN)


def who(brain: Brain, user_id: str) -> Principal:
    principal = brain.principal_for(COMPANY, user_id)
    assert principal is not None, user_id
    return principal


def leaks(payload: Any) -> list[str]:
    """Restricted document ids, titles or facts found anywhere in ``payload`` (JSON-able or text)."""
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    found = [doc_id for doc_id in RESTRICTED_FOR_EMPLOYEE if doc_id in text]
    found += [title for title in RESTRICTED_FOR_EMPLOYEE.values() if title in text]
    found += [fact for fact in RESTRICTED_FACTS if fact in text]
    return found


def upload(client: TestClient, name: str, data: bytes, **form: Any) -> dict[str, Any]:
    response = client.post("/api/documents/upload", files=[("files", (name, data, "application/octet-stream"))],
                           data={k: str(v) for k, v in form.items()})
    assert response.status_code == 202, response.text
    return response.json()["results"][0]

"""The knowledge processing engine: formats, the eleven recorded stages, duplicates, versions, reprocess, delete
and re-index, error capture and the background worker."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from companybrain.answer.service import ask
from companybrain.documents.service import create_document
from companybrain.ingest import parsers
from companybrain.ingest.chunker import HARD_MAX_WORDS, OVERLAP_MAX_WORDS, chunk_text
from companybrain.ingest.clean import clean_pdf_pages
from companybrain.pipeline.stages import SKIP_EMBEDDING, STAGES, stated_version, version_key
from companybrain.runtime import Brain
from companybrain.seed import render

from .conftest import ADMIN, COMPANY, EMPLOYEE, client_for, settings_for, upload, who

MARKUP = """
# Travel Booking Guideline

- Date: 2 March 2026
- Owner: Sofia Ricci

## 1. Booking

Train travel is booked by Amélie Laurent through the travel desk in Zürich. Flights above EUR 400 need the
approval of the department manager – before booking.

## 2. Hotels

- Hotels in capital cities are booked up to EUR 210 per night.
- A corporate rate applies in Munich and Lisbon.

| City | Rate |
| Munich | EUR 150 |
| Lisbon | EUR 120 |
"""


def content(fmt: str) -> bytes:
    if fmt == "xlsx":
        return render.render("xlsx", [("Rates", [["City", "Rate EUR", "Booked by"],
                                                  ["Munich", 150, "Amélie Laurent"], ["Lisbon", 120, "Travel desk"]])])
    if fmt == "csv":
        return render.render("csv", [["City", "Rate EUR", "Booked by"], ["Munich", 150, "Amélie Laurent"],
                                     ["Lisbon", 120, "Travel desk"]])
    return render.render(fmt, MARKUP, "Travel Booking Guideline", "Sofia Ricci")


def document(brain: Brain, document_id: str) -> dict[str, Any]:
    row = brain.store.one("SELECT * FROM documents WHERE id = ?", (document_id,))
    assert row is not None
    return row


# ---------------------------------------------------------------------------------------------- formats
@pytest.mark.parametrize("fmt", ["pdf", "docx", "pptx", "xlsx", "csv", "txt", "md"])
def test_each_format_is_parsed_indexed_and_searchable(brain: Brain, client: TestClient, fmt: str) -> None:
    result = upload(client, f"travel-booking-guideline.{fmt}", content(fmt))
    assert result["accepted"] and result["status"] == "ready", result
    doc = document(brain, result["document_id"])
    text = brain.store.scalar("SELECT text FROM document_text WHERE document_id = ?", (doc["id"],))
    assert doc["n_chunks"] >= 1 and doc["n_chars"] == len(text)
    assert "Munich" in text and "Amélie Laurent" in text, "accented names must survive every parser"
    if fmt in ("xlsx", "csv"):
        assert "- City: Munich; Rate EUR: 150; Booked by: Amélie Laurent" in text
        assert doc["doc_type"] == "spreadsheet"
    else:
        assert "Zürich" in text and "EUR 210 per night" in text
        assert "City: Munich; Rate: EUR 150" in text or "| Munich | EUR 150 |" in text
    for chunk in brain.store.all("SELECT * FROM chunks WHERE document_id = ?", (doc["id"],)):
        assert text[chunk["char_start"]:chunk["char_end"]] == chunk["text"]
    people = {p["name"] for p in doc["people"]}
    assert "Amélie Laurent" in people
    hits = client.get("/api/search", params={"q": "Munich corporate rate" if fmt not in ("xlsx", "csv")
                                             else "Munich rate"}).json()
    assert any(item["id"] == doc["id"] for group in hits["groups"] for item in group["items"])


def test_pdf_text_keeps_sections_and_page_numbers(brain: Brain, client: TestClient) -> None:
    long_markup = MARKUP + "\n".join(f"\n## {n}. Section {n}\n\n" + ("Travel rules apply to every trip. " * 60)
                                     for n in range(3, 9))
    result = upload(client, "long-guideline.pdf", render.render("pdf", long_markup, "Long guideline"))
    doc = document(brain, result["document_id"])
    text = brain.store.scalar("SELECT text FROM document_text WHERE document_id = ?", (doc["id"],))
    assert doc["n_pages"] >= 3
    assert doc["title"] == "Travel Booking Guideline", "a PDF's title is its opening line, not its first section"
    assert "# 1. Booking" in text and "# 8. Section 8" in text, "numbered headings become section headings"
    assert "Page 2 of" not in text, "running page footers are removed by cleaning"
    pages = brain.store.all("SELECT * FROM document_pages WHERE document_id = ? ORDER BY page", (doc["id"],))
    assert [p["page"] for p in pages] == list(range(1, doc["n_pages"] + 1))
    chunks = brain.store.all("SELECT page, section FROM chunks WHERE document_id = ?", (doc["id"],))
    assert {c["page"] for c in chunks} >= {1, 2} and any("Section 5" in (c["section"] or "") for c in chunks)
    stage = client.get(f"/api/documents/{doc['id']}/processing").json()["stages"][3]
    assert stage["key"] == "cleaning" and stage["counts"]["removed"] > 0


def test_pdf_generation_is_deterministic() -> None:
    assert render.render("pdf", MARKUP, "T") == render.render("pdf", MARKUP, "T")
    assert render.render("pdf", MARKUP, "T").startswith(b"%PDF-1.4")


def test_repeated_headers_and_footers_are_dropped_from_pdf_pages() -> None:
    topics = ["budget", "travel", "hiring", "security"]
    pages = []
    for n, topic in enumerate(topics, start=1):
        body = "\n".join(f"Line {i} of the page about {topic} says something specific about {topic} rules."
                         for i in range(1, 9))
        pages.append(f"NovaTech Confidential\n{body}\nPage {n} of 4")
    cleaned = clean_pdf_pages(pages)
    assert all("NovaTech Confidential" not in page and "Page" not in page for page in cleaned)
    assert "page about hiring" in cleaned[2] and "page about hiring" not in cleaned[1]


# ---------------------------------------------------------------------------------------------- stages
def test_all_eleven_stages_are_recorded_with_status_duration_and_counts(brain: Brain, client: TestClient) -> None:
    result = upload(client, "travel-booking-guideline.docx", content("docx"))
    view = client.get(f"/api/documents/{result['document_id']}/processing").json()
    assert view["status"] == "done" and view["progress"] == 1.0 and view["kind"] == "ingest"
    assert [s["stage"] for s in view["stages"]] == list(range(1, 12))
    assert [s["key"] for s in view["stages"]] == [key for _, key, _, _ in STAGES]
    by_key = {s["key"]: s for s in view["stages"]}
    assert by_key["embedding"]["status"] == "skipped" and by_key["embedding"]["message"] == SKIP_EMBEDDING
    assert SKIP_EMBEDDING == "Skipped: semantic embeddings not enabled"
    for key, stage in by_key.items():
        if key != "embedding":
            assert stage["status"] == "done" and stage["duration_ms"] is not None and stage["message"], key
    assert by_key["chunking"]["counts"]["passages"] >= 1
    assert by_key["classification"]["counts"]["method"] == "rules"
    assert by_key["entities"]["counts"]["people"] >= 2
    assert by_key["indexing"]["counts"]["engine"] == "keyword"
    assert by_key["available"]["counts"] == {"searchable": True}
    jobs = client.get("/api/processing/jobs", params={"document_ids": result["document_id"]}).json()
    assert jobs[0]["filename"] == "travel-booking-guideline.docx" and jobs[0]["document_status"] == "ready"


def test_owner_type_department_and_dates_are_read_from_the_text(brain: Brain) -> None:
    employee = client_for(brain, EMPLOYEE)
    result = upload(employee, "travel-booking-guideline.docx", content("docx"))
    doc = employee.get(f"/api/documents/{result['document_id']}").json()
    assert doc["title"] == "Travel Booking Guideline" and doc["methods"]["title"] == "first heading"
    assert doc["owner"]["name"] == "Sofia Ricci" and doc["uploaded_by"]["name"] == "Tom Becker"
    assert doc["methods"]["owner"] == "rules: owner line in the text"
    assert doc["doc_date"] == "2026-03-02" and doc["department"] == "Finance"
    assert doc["methods"]["doc_type"] == "rules" and doc["summary_engine"] == "extractive"
    assert doc["keywords"] and doc["amounts"] and any(d["date"] == "2026-03-02" for d in doc["important_dates"])
    text = employee.get(f"/api/documents/{doc['id']}/text").json()["text"]
    assert all(sentence in text for sentence in doc["summary"].split(". ")[:1])


# ---------------------------------------------------------------------------------------------- duplicates
def test_identical_file_is_a_duplicate_and_is_not_indexed_again(brain: Brain, client: TestClient) -> None:
    first = upload(client, "travel-booking-guideline.pdf", content("pdf"))
    chunks = brain.store.scalar("SELECT COUNT(*) FROM chunks")
    second = upload(client, "copy-of-guideline.pdf", content("pdf"))
    assert second["status"] == "duplicate" and second["duplicate_of"] == first["document_id"]
    assert brain.store.scalar("SELECT COUNT(*) FROM chunks") == chunks
    row = document(brain, second["document_id"])
    assert row["duplicate_of"] == first["document_id"] and row["n_chunks"] == 0
    assert not brain.files.path(COMPANY, row["id"], row["ext"]).exists(), "the duplicate file is not kept"
    view = client.get(f"/api/documents/{second['document_id']}/processing").json()
    assert view["status"] == "duplicate" and "Duplicate of" in view["stages"][1]["message"]
    assert all(s["status"] == "skipped" for s in view["stages"][2:])
    listed = {d["id"] for d in client.get("/api/documents", params={"page_size": 200}).json()["items"]}
    assert first["document_id"] in listed and second["document_id"] not in listed
    assert client.get(f"/api/documents/{second['document_id']}").json()["duplicate_of_title"]


def test_duplicate_of_a_document_the_uploader_cannot_see_is_not_revealed(brain: Brain, client: TestClient) -> None:
    secret = upload(client, "board-notes.txt", b"# Board notes\n\nThe board discussed the sale of the Munich office "
                    b"in a closed session and agreed to keep it confidential for now.\n", visibility="restricted")
    employee = client_for(brain, EMPLOYEE)
    again = upload(employee, "found-on-printer.txt", b"# Board notes\n\nThe board discussed the sale of the Munich "
                   b"office in a closed session and agreed to keep it confidential for now.\n")
    assert again["status"] == "ready" and again["duplicate_of"] is None
    assert again["document_id"] != secret["document_id"]


# ---------------------------------------------------------------------------------------------- versions
def test_same_title_with_new_content_becomes_a_new_version(brain: Brain, client: TestClient) -> None:
    newer = render.render("docx", """
# Expense Policy v2

- Date: 10 March 2026
- Policy owner: Sofia Ricci

## Approval of expenses

Expenses above EUR 750 need the approval of the department manager before they are incurred. This version
supersedes the previous Expense Policy.
""", "Expense Policy v2")
    result = upload(client, "expense-policy-v2.docx", newer)
    new = client.get(f"/api/documents/{result['document_id']}").json()
    old = client.get("/api/documents/doc_expense_policy").json()
    assert new["version"] == 2 and new["supersedes_id"] == "doc_expense_policy" and new["is_current"]
    assert old["superseded_by"] == new["id"] and not old["is_current"] and old["superseded_by_title"] == new["title"]
    assert new["visibility"] == old["visibility"] and "inherited from version 1" in new["access"]["method"]
    assert [(v["version"], v["is_current"]) for v in new["versions"]] == [(2, True), (1, False)]
    assert "New version 2" in new["processing"]["stages"][1]["message"]
    answer = ask(brain, who(brain, EMPLOYEE), "Which expenses need the approval of the department manager?",
                 persist=False)
    assert "EUR 750" in answer["answer"] and answer["citations"][0]["document_id"] == new["id"]
    assert all(c["document_id"] != "doc_expense_policy" for c in answer["citations"])
    edges = brain.store.all("SELECT * FROM relations WHERE type = 'SUPERSEDES' AND source_id = ?",
                            (f"document:{new['id']}",))
    assert edges and edges[0]["target_id"] == "document:doc_expense_policy"
    assert "supersedes" in edges[0]["evidence_quote"]
    current = client.get("/api/documents", params={"current_only": True, "q": "Expense Policy"}).json()["items"]
    assert [d["id"] for d in current] == [new["id"]]


def test_version_key_and_stated_version() -> None:
    assert version_key("Remote Working Policy v2") == version_key("remote-working-policy-v1.docx")
    assert version_key("Expense Policy (2).pdf") == version_key("Expense Policy FINAL.pdf") == "expense policy"
    assert version_key("Monthly Finance Review - February 2026") != version_key("Monthly Finance Review - March 2026")
    assert version_key("Project Alpha Review") != version_key("Project Alpha Charter")
    assert stated_version("Policy v3", "policy.docx") == 3 and stated_version("Policy", "policy.docx") is None


# ---------------------------------------------------------------------------------------------- reprocess
def test_reprocess_reruns_from_extraction_and_keeps_curated_records(brain: Brain, client: TestClient) -> None:
    before = brain.store.all("SELECT id, title, rationale, origin FROM decisions WHERE document_id = ? ORDER BY id",
                             ("doc_management_meeting_cloud_migration",))
    done = brain.store.scalar("SELECT COUNT(*) FROM action_items WHERE document_id = ? AND status = 'done'",
                              ("doc_management_meeting_cloud_migration",))
    response = client.post("/api/documents/doc_management_meeting_cloud_migration/reprocess")
    assert response.status_code == 202
    view = client.get("/api/documents/doc_management_meeting_cloud_migration/processing").json()
    assert view["kind"] == "reprocess" and view["status"] == "done"
    assert [s["status"] for s in view["stages"][:2]] == ["skipped", "skipped"]
    assert view["stages"][2]["status"] == "done" and view["stages"][10]["status"] == "done"
    after = brain.store.all("SELECT id, title, rationale, origin FROM decisions WHERE document_id = ? ORDER BY id",
                            ("doc_management_meeting_cloud_migration",))
    assert after == before and after[0]["origin"] == "seed" and after[0]["rationale"]
    assert brain.store.scalar("SELECT COUNT(*) FROM action_items WHERE document_id = ? AND status = 'done'",
                              ("doc_management_meeting_cloud_migration",)) == done
    assert brain.store.scalar("SELECT COUNT(*) FROM meetings WHERE document_id = ?",
                              ("doc_management_meeting_cloud_migration",)) == 1
    answer = ask(brain, who(brain, EMPLOYEE), "What did management decide about the cloud migration?", persist=False)
    assert "phased migration to Nordlicht Cloud" in answer["answer"]
    actions = [a["action"] for a in client.get("/api/admin/audit", params={"action": "document"}).json()["items"]]
    assert "document.reprocess" in actions


# ---------------------------------------------------------------------------------------------- delete
def test_delete_removes_the_document_and_everything_derived_from_it(brain: Brain, client: TestClient) -> None:
    document_id = "doc_project_alpha_review"
    path = brain.files.path(COMPANY, document_id, ".txt")
    assert path.exists()
    question = "What was decided during the previous project review?"
    assert "Rev C" in ask(brain, who(brain, EMPLOYEE), question, persist=False)["answer"]
    response = client.delete(f"/api/documents/{document_id}")
    assert response.status_code == 200 and response.json() == {"deleted": True, "document_id": document_id,
                                                               "reindexed": True}
    assert client.get(f"/api/documents/{document_id}").status_code == 404 and not path.exists()
    store = brain.store
    for table in ("chunks", "document_text", "document_pages", "document_mentions", "meetings", "decisions",
                  "action_items", "processing_jobs"):
        assert store.scalar(f"SELECT COUNT(*) FROM {table} WHERE document_id = ?", (document_id,)) == 0, table
    assert store.scalar("SELECT COUNT(*) FROM relations WHERE evidence_document_id = ?", (document_id,)) == 0
    assert store.scalar("SELECT COUNT(*) FROM entities WHERE id IN (?, ?)",
                        (f"document:{document_id}", "meeting:mtg_project_alpha_review")) == 0
    # Edges that had other evidence survive: the project still has its lead, from the record and other documents.
    assert store.scalar("SELECT COUNT(*) FROM relations WHERE type = 'MANAGES' AND target_id = 'project:prj_alpha'")
    answer = ask(brain, who(brain, EMPLOYEE), question, persist=False)
    assert document_id not in {c["document_id"] for c in answer["citations"]} and "Rev C" not in answer["answer"]
    memory = store.one("SELECT document_ids FROM memories WHERE title LIKE 'Project Alpha review%'")
    assert memory is not None and document_id not in memory["document_ids"]
    audit = client.get("/api/admin/audit", params={"action": "document.delete"}).json()["items"]
    assert audit[0]["target_id"] == document_id and audit[0]["detail"]["passages_removed"] >= 1


def test_deleting_a_new_version_makes_the_previous_one_current_again(brain: Brain, client: TestClient) -> None:
    assert client.delete("/api/documents/doc_remote_working_policy_v2").status_code == 200
    old = client.get("/api/documents/doc_remote_working_policy_v1").json()
    assert old["is_current"] and old["superseded_by"] is None
    answer = ask(brain, who(brain, EMPLOYEE), "What is our current remote working policy?", persist=False)
    assert "2 remote days" in answer["answer"] and "Remote Working Policy v1" in answer["answer"]


def test_only_owner_department_managers_or_admin_can_delete(brain: Brain) -> None:
    employee = client_for(brain, EMPLOYEE)
    denied = employee.delete("/api/documents/doc_expense_policy")
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "permission_denied"
    assert employee.post("/api/documents/doc_expense_policy/reprocess").status_code == 403
    assert employee.put("/api/documents/doc_expense_policy/access", json={"visibility": "company"}).status_code == 403
    own = upload(employee, "notes.txt", b"# Team notes\n\nThe platform team meets every Tuesday in the Turin "
                 b"office to plan the week and review open incidents together.\n")
    assert employee.delete(f"/api/documents/{own['document_id']}").status_code == 200
    rows = brain.store.all("SELECT action, outcome FROM audit_log WHERE actor_id = ? AND outcome = 'denied'",
                           (EMPLOYEE,))
    assert {r["action"] for r in rows} >= {"document.delete", "document.reprocess", "document.access_changed"}


# ---------------------------------------------------------------------------------------------- errors
def test_processing_errors_are_captured_with_the_failing_stage(brain: Brain, client: TestClient) -> None:
    result = upload(client, "broken.pdf", b"%PDF-1.4\nthis is not really a pdf file at all\n%%EOF")
    assert result["accepted"] and result["status"] == "error"
    doc = client.get(f"/api/documents/{result['document_id']}").json()
    assert doc["status"] == "error" and doc["error_stage"] == "extraction" and "could not be opened" in doc["error"]
    stages = doc["processing"]["stages"]
    assert stages[2]["status"] == "error" and stages[2]["message"] == doc["error"]
    assert all(s["status"] == "pending" for s in stages[3:]) and doc["processing"]["current_stage"] == 3
    notes = client.get("/api/notifications").json()["items"]
    assert any(n["kind"] == "processing_failed" and "broken" in n["title"].lower() for n in notes)
    assert brain.store.scalar("SELECT COUNT(*) FROM chunks WHERE document_id = ?", (result["document_id"],)) == 0
    hits = client.get("/api/search", params={"q": "broken"}).json()
    assert all(item["id"] != result["document_id"] for g in hits["groups"] for item in g["items"])
    assert client.post(f"/api/documents/{result['document_id']}/reprocess").status_code == 202
    assert client.get(f"/api/documents/{result['document_id']}").json()["status"] == "error"


def test_bad_files_are_rejected_per_file_without_failing_the_others(brain: Brain, client: TestClient) -> None:
    response = client.post("/api/documents/upload", files=[
        ("files", ("notes.exe", b"MZ...", "application/octet-stream")),
        ("files", ("empty.txt", b"", "text/plain")),
        ("files", ("../../etc/passwd.txt", b"# Notes\n\nA perfectly ordinary note about the office move planned "
                                           b"for the spring and who is in charge of it.\n", "text/plain")),
    ])
    assert response.status_code == 202
    body = response.json()
    assert (body["accepted"], body["rejected"]) == (1, 2)
    reasons = {r["filename"]: r["error"] for r in body["results"] if not r["accepted"]}
    assert "not supported" in reasons["notes.exe"] and "empty" in reasons["empty.txt"]
    kept = next(r for r in body["results"] if r["accepted"])
    assert kept["filename"] == "passwd.txt" and kept["status"] == "ready", "only the base name is kept"
    stored = document(brain, kept["document_id"])
    assert brain.files.path(COMPANY, stored["id"], ".txt").parent == brain.settings.files_dir / COMPANY


def test_upload_size_cap(make_brain: Any) -> None:
    brain = make_brain(max_upload_mb=1)
    client = client_for(brain, ADMIN)
    response = client.post("/api/documents/upload", files=[
        ("files", ("big.txt", b"a" * (1024 * 1024 + 10), "text/plain"))])
    result = response.json()["results"][0]
    assert not result["accepted"] and "larger than the 1 MB limit" in result["error"]


def test_parser_errors_are_readable(tmp_path: Path) -> None:
    empty = tmp_path / "empty.csv"
    empty.write_bytes(b"\n\n")
    with pytest.raises(parsers.IngestError, match="empty"):
        parsers.parse_file(empty, ".csv")
    broken = tmp_path / "broken.docx"
    broken.write_bytes(b"not a zip")
    with pytest.raises(parsers.IngestError, match="Word document"):
        parsers.parse_file(broken, ".docx")
    with pytest.raises(parsers.IngestError, match="Unsupported"):
        parsers.extract(broken, ".exe")


# ---------------------------------------------------------------------------------------------- background worker
def test_background_worker_processes_and_resumes_persisted_jobs(tmp_path: Path) -> None:
    brain = Brain(settings_for(tmp_path / "bg", seed_demo=False, inline_pipeline=False))
    try:
        with brain.store.tx() as tx:
            tx.insert("companies", {"id": "acme", "name": "Acme", "created_at": "2026-01-01T00:00:00Z"})
        first = create_document(brain, "acme", data=content("txt"), filename="guideline.txt", uploaded_by=None)
        assert brain.worker.wait_idle(30)
        assert brain.store.scalar("SELECT status FROM documents WHERE id = ?", (first["id"],)) == "ready"
        # A job that was queued when the process stopped is picked up again on the next start.
        second = create_document(brain, "acme", data=content("csv"), filename="rates.csv", uploaded_by=None,
                                 submit=False)
        brain.store.update("processing_jobs", second["job_id"], {"status": "running"})
        assert brain.worker.resume() == 1 and brain.worker.wait_idle(30)
        assert brain.store.scalar("SELECT status FROM documents WHERE id = ?", (second["id"],)) == "ready"
    finally:
        brain.close()


# ---------------------------------------------------------------------------------------------- chunker
def test_seeded_chunks_are_in_the_documented_size_range(shared_brain: Brain) -> None:
    rows = shared_brain.store.all("SELECT n_tokens, text FROM chunks WHERE company_id = ?", (COMPANY,))
    assert len(rows) > 100
    words = [len(r["text"].split()) for r in rows]
    assert max(words) <= HARD_MAX_WORDS + OVERLAP_MAX_WORDS
    assert 120 <= sorted(r["n_tokens"] for r in rows)[len(rows) // 2] <= 300


@settings(max_examples=60, deadline=None)
@given(st.lists(st.one_of(
    st.text(alphabet="abcdefghij klmno.,;:!?\n", min_size=0, max_size=400),
    st.sampled_from(["# Heading one", "## 2. Second heading", "- a bullet point with several words in it",
                     "Sentence one is here. Sentence two follows it! And a third?", ""])),
    min_size=0, max_size=25))
def test_chunk_invariants(parts: list[str]) -> None:
    text = "\n\n".join(parts).strip()
    chunks = chunk_text(text)
    covered = [False] * len(text)
    previous_start = -1
    for i, chunk in enumerate(chunks):
        assert chunk.ord == i and text[chunk.start:chunk.end] == chunk.text and chunk.text.strip()
        assert chunk.start > previous_start, "chunks are in order"
        assert chunk.n_words <= HARD_MAX_WORDS + OVERLAP_MAX_WORDS
        previous_start = chunk.start
        for position in range(chunk.start, chunk.end):
            covered[position] = True
    assert all(covered[i] or text[i].isspace() for i in range(len(text))), "no text is lost between chunks"


def test_overlap_repeats_one_sentence_between_chunks_of_a_section() -> None:
    sentences = [f"Sentence number {n} explains one more rule of the travel policy in a few words." for n in range(60)]
    text = "# Rules\n\n" + "\n\n".join(" ".join(sentences[i:i + 6]) for i in range(0, 60, 6))
    chunks = chunk_text(text)
    assert len(chunks) >= 3
    for before, after in zip(chunks, chunks[1:], strict=False):
        assert after.start < before.end, "a chunk starts one sentence before the previous one ends"
        assert text[after.start:before.end].count("Sentence number") == 1
    assert len(chunk_text(text, overlap=False)) == len(chunks)

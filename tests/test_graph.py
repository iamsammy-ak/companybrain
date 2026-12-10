"""The knowledge graph: every node is a record, every edge references existing records, and every evidence excerpt
is found in the document it cites."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from companybrain.graph.build import ENTITY_TYPES, RELATION_TYPES
from companybrain.runtime import Brain

from .conftest import ADMIN, COMPANY, EMPLOYEE, client_for

TABLE_OF = {"employee": "employees", "department": "departments", "project": "projects", "supplier": "suppliers",
            "customer": "customers", "document": "documents", "meeting": "meetings", "contract": "contracts",
            "decision": "decisions", "process": "processes"}


def test_every_node_is_a_real_record(shared_brain: Brain) -> None:
    store = shared_brain.store
    nodes = store.all("SELECT * FROM entities WHERE company_id = ?", (COMPANY,))
    # 30 people + 6 + 10 + 10 + 14 + 40 documents + 10 + 2 + 15 + 7 (the specification asked for roughly 150).
    assert len(nodes) == 144, len(nodes)
    assert {n["type"] for n in nodes} == set(ENTITY_TYPES)
    for node in nodes:
        assert node["id"] == f"{node['type']}:{node['ref_id']}"
        row = store.one(f"SELECT * FROM {TABLE_OF[node['type']]} WHERE id = ? AND company_id = ?",
                        (node["ref_id"], COMPANY))
        assert row is not None, f"{node['id']} has no record behind it"
        assert node["name"] == (row.get("name") or row.get("title")), node["id"]
    # ... and every record of a graph type has its node.
    for kind, table in TABLE_OF.items():
        where = " AND status = 'ready'" if table == "documents" else ""
        expected = store.scalar(f"SELECT COUNT(*) FROM {table} WHERE company_id = ?{where}", (COMPANY,))
        assert sum(1 for n in nodes if n["type"] == kind) == expected, kind


def test_every_edge_references_existing_records_and_its_evidence_is_in_the_document(shared_brain: Brain) -> None:
    store = shared_brain.store
    node_ids = {n["id"] for n in store.all("SELECT id FROM entities WHERE company_id = ?", (COMPANY,))}
    edges = store.all("SELECT * FROM relations WHERE company_id = ?", (COMPANY,))
    texts = {r["document_id"]: r["text"] for r in store.all("SELECT document_id, text FROM document_text")}
    chunks = {c["id"]: c for c in store.all("SELECT id, document_id, char_start, char_end FROM chunks")}
    with_evidence = 0
    for edge in edges:
        assert edge["source_id"] in node_ids and edge["target_id"] in node_ids, edge
        assert edge["type"] in RELATION_TYPES and edge["origin"] in ("seed", "extracted", "user")
        if edge["evidence_document_id"] is None:
            assert edge["origin"] in ("seed", "user"), "an extracted edge must carry its evidence"
            continue
        with_evidence += 1
        text = texts[edge["evidence_document_id"]]
        assert text[edge["evidence_start"]:edge["evidence_end"]] == edge["evidence_quote"], edge["id"]
        assert edge["evidence_quote"].strip()
        chunk = chunks[edge["evidence_chunk_id"]]
        assert chunk["document_id"] == edge["evidence_document_id"]
        assert chunk["char_start"] <= edge["evidence_start"] < chunk["char_end"]
    distinct = {(e["source_id"], e["type"], e["target_id"]) for e in edges if e["evidence_document_id"]}
    assert with_evidence >= 400 and len(distinct) >= 400, (with_evidence, len(distinct))
    assert {e["type"] for e in edges} >= {"WORKS_IN", "MANAGES", "LEADS", "SPONSORS", "MEMBER_OF", "USES",
                                          "HAS_CONTRACT", "REFERENCES", "DISCUSSES", "DECIDED_IN", "AFFECTS",
                                          "AUTHORED", "ATTENDED", "OWNS", "SUPERSEDES", "SERVES", "ASSIGNED_TO",
                                          "MENTIONS"}


def test_canon_relationships_are_in_the_graph_with_evidence(shared_brain: Brain) -> None:
    store = shared_brain.store

    def evidence(source: str, rtype: str, target: str) -> list[str]:
        return [r["evidence_quote"] for r in store.all(
            "SELECT evidence_quote FROM relations WHERE source_id = ? AND type = ? AND target_id = ? AND "
            "evidence_document_id IS NOT NULL", (source, rtype, target))]

    lead = evidence("employee:emp_sara_lindholm", "MANAGES", "project:prj_european_expansion")
    assert any("Project lead: Sara Lindholm" in q for q in lead)
    assert any("sponsor" in q.lower() for q in evidence("employee:emp_javier_morales", "SPONSORS",
                                                        "project:prj_european_expansion"))
    assert any("Helvetia Components AG" in q for q in evidence("project:prj_alpha", "USES", "supplier:sup_helvetia"))
    assert evidence("project:prj_cloud_migration", "USES", "supplier:sup_nordlicht")
    assert evidence("project:prj_alpine_rollout", "SERVES", "customer:cus_alpine")
    assert any("(Finance" in q for q in evidence("employee:emp_matteo_greco", "WORKS_IN", "department:dep_finance"))
    assert evidence("supplier:sup_helvetia", "HAS_CONTRACT", "contract:ctr_helvetia_msa")
    assert any("Owner: Giulia Fontana" in q for q in evidence("employee:emp_giulia_fontana", "OWNS",
                                                       "contract:ctr_helvetia_msa"))
    assert any("supersedes Remote Working Policy v1" in q for q in evidence(
        "document:doc_remote_working_policy_v2", "SUPERSEDES", "document:doc_remote_working_policy_v1"))
    assert evidence("meeting:mtg_weekly_operations_review", "DISCUSSES", "supplier:sup_meridian")
    assert evidence("decision:dec_management_meeting_cloud_migration_1", "DECIDED_IN",
                    "meeting:mtg_management_meeting_cloud_migration")
    assert evidence("decision:dec_supplier_selection_sensor_pcb", "CONCERNS", "supplier:sup_baltic")
    assert evidence("employee:emp_stefan_novak", "AUTHORED", "document:doc_sap_procurement_lessons_learned")
    assert any("Attendees" in q for q in evidence("employee:emp_tom_becker", "ATTENDED",
                                                  "meeting:mtg_project_alpha_review"))
    assert store.scalar("SELECT COUNT(*) FROM relations WHERE source_id = ? AND type = 'ASSIGNED_TO'",
                        ("decision:dec_management_meeting_cloud_migration_2",)) == 0, "the laptop decision has no owner"


def test_graph_endpoint_payload_and_filters(shared_app: Any) -> None:
    admin = client_for(shared_app, ADMIN)
    full = admin.get("/api/graph", params={"limit": 1000}).json()
    ids = {n["id"] for n in full["nodes"]}
    assert full["stats"]["nodes"] == len(full["nodes"]) and full["stats"]["edges"] == len(full["edges"])
    assert 140 <= len(ids) <= 250 and full["stats"]["evidence_backed_edges"] >= 400 and not full["truncated"]
    assert all(e["source"] in ids and e["target"] in ids for e in full["edges"])
    assert len({e["id"] for e in full["edges"]}) == len(full["edges"]), "rows are merged per (source, type, target)"
    assert sum(t["count"] for t in full["stats"]["by_type"]) == len(ids)
    node = next(n for n in full["nodes"] if n["id"] == "employee:emp_tom_becker")
    assert node == {"id": "employee:emp_tom_becker", "type": "employee", "type_label": "Employee",
                    "ref_id": "emp_tom_becker", "label": "Tom Becker", "department": "Engineering",
                    "subtitle": "Software Engineer", "degree": node["degree"]} and node["degree"] > 0

    people = admin.get("/api/graph", params={"types": "employee,department"}).json()
    assert {n["type"] for n in people["nodes"]} == {"employee", "department"}
    assert {e["type"] for e in people["edges"]} <= {"WORKS_IN", "LEADS"}
    only = admin.get("/api/graph", params={"relations": "USES,SERVES"}).json()
    assert {e["type"] for e in only["edges"]} == {"USES", "SERVES"}

    focus = admin.get("/api/graph", params={"focus": "project:prj_alpha", "depth": 1}).json()
    assert focus["focus"] == "project:prj_alpha" and focus["depth"] == 1
    neighbours = {n["id"] for n in focus["nodes"]}
    assert {"employee:emp_emma_lindqvist", "supplier:sup_helvetia", "document:doc_project_alpha_charter"} <= neighbours
    assert len(neighbours) < len(ids)
    wider = admin.get("/api/graph", params={"focus": "project:prj_alpha", "depth": 2}).json()
    assert len(wider["nodes"]) > len(focus["nodes"])

    found = admin.get("/api/graph", params={"q": "helvetia"}).json()
    assert "supplier:sup_helvetia" in found["matches"] and "supplier:sup_helvetia" in {n["id"] for n in found["nodes"]}
    finance = admin.get("/api/graph", params={"department": "Finance"}).json()
    assert "department:dep_finance" in {n["id"] for n in finance["nodes"]}
    assert "employee:emp_sofia_ricci" in {n["id"] for n in finance["nodes"]}
    assert admin.get("/api/graph", params={"focus": "project:nope"}).status_code == 404
    hits = admin.get("/api/graph/search", params={"q": "alp"}).json()
    assert hits[0]["label"].lower().startswith("alp")
    assert {"id", "type", "type_label", "label", "ref_id"} == set(hits[0])


def test_node_detail_lists_related_records_and_evidence(shared_app: Any) -> None:
    admin = client_for(shared_app, ADMIN)
    detail = admin.get("/api/graph/nodes/supplier:sup_helvetia").json()
    assert detail["node"]["label"] == "Helvetia Components AG" and detail["record"]["country"] == "CH"
    related = detail["related"]
    assert {"projects", "documents", "people", "decisions", "meetings", "contracts"} <= set(related)
    assert "Project Alpha" in {p["label"] for p in related["projects"]}
    assert "Master Supply Agreement - Helvetia Components AG" in {d["label"] for d in related["documents"]}
    assert any(d["label"].startswith("Helvetia Components selected") for d in related["decisions"])
    assert related["contracts"][0]["id"] == "contract:ctr_helvetia_msa"
    uses = next(e for e in detail["edges"] if e["type"] == "USES")
    assert uses["direction"] == "in" and uses["other"]["id"] == "project:prj_alpha" and uses["origin"] == "seed"
    assert uses["evidence_count"] >= 1 and uses["evidence"][0]["quote"] and uses["evidence"][0]["url"].startswith(
        "/documents/")
    project = admin.get("/api/graph/nodes/project:prj_european_expansion").json()
    assert project["record"]["lead"]["name"] == "Sara Lindholm" and project["record"]["url"].startswith("/projects/")
    assert admin.get("/api/graph/nodes/project:missing").status_code == 404


def test_graph_is_filtered_by_permissions(shared_app: Any) -> None:
    admin = client_for(shared_app, ADMIN).get("/api/graph", params={"limit": 1000}).json()
    employee_client = client_for(shared_app, EMPLOYEE)
    employee = employee_client.get("/api/graph", params={"limit": 1000}).json()
    hidden = {n["id"] for n in admin["nodes"]} - {n["id"] for n in employee["nodes"]}
    assert {"document:doc_board_update_deck", "contract:ctr_helvetia_msa", "meeting:mtg_monthly_finance_review",
            "decision:dec_monthly_finance_review_1"} <= hidden
    assert all(node_id.split(":")[0] in ("document", "contract", "meeting", "decision") for node_id in hidden)
    visible = {n["id"] for n in employee["nodes"]}
    assert all(e["source"] in visible and e["target"] in visible for e in employee["edges"])
    detail = employee_client.get("/api/graph/nodes/supplier:sup_helvetia").json()
    assert detail["related"]["contracts"] == []
    assert all("Master Supply Agreement" not in d["label"] for d in detail["related"]["documents"])
    for edge in detail["edges"]:
        assert all(ev["document_id"] != "doc_helvetia_master_supply_agreement" for ev in edge["evidence"])


def test_graph_follows_document_changes(brain: Brain, client: TestClient) -> None:
    before = client.get("/api/graph", params={"limit": 1000}).json()["stats"]
    assert client.delete("/api/documents/doc_alpine_account_review").status_code == 200
    after = client.get("/api/graph", params={"limit": 1000}).json()
    ids = {n["id"] for n in after["nodes"]}
    assert "document:doc_alpine_account_review" not in ids and "meeting:mtg_alpine_account_review" not in ids
    assert "decision:dec_alpine_account_review_1" not in ids
    assert after["stats"]["nodes"] == before["nodes"] - 3 and after["stats"]["edges"] < before["edges"]
    assert brain.store.scalar("SELECT COUNT(*) FROM relations r WHERE NOT EXISTS (SELECT 1 FROM entities e WHERE "
                              "e.id = r.source_id) OR NOT EXISTS (SELECT 1 FROM entities e WHERE e.id = r.target_id)"
                              ) == 0, "no edge is left dangling"

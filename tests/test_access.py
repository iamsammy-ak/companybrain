"""The access model: ``can_view``, its SQL form, the demo roles and company scoping."""

from __future__ import annotations

from companybrain.access import (
    Principal,
    can_manage_document,
    can_view,
    external_principal,
    visible_clause,
)
from companybrain.runtime import Brain

from .conftest import (
    ADMIN,
    BUYER,
    CEO,
    CFO,
    COMPANY,
    EMPLOYEE,
    ENG_MANAGER,
    HR_HEAD,
    PROCUREMENT_HEAD,
    RESTRICTED_FOR_EMPLOYEE,
    who,
)


def person(role: str = "employee", department: str = "Engineering", user_id: str = "u1",
           executive: bool = False) -> Principal:
    return Principal(user_id=user_id, account_id=user_id, company_id="c1", name="Test", email="t@example.com",
                     role=role, department=department, is_executive=executive)


def doc(visibility: str, department: str = "Finance", owner: str = "owner", uploaded_by: str = "owner",
        company: str = "c1") -> dict[str, str]:
    return {"id": "d1", "company_id": company, "visibility": visibility, "department": department,
            "owner_id": owner, "uploaded_by": uploaded_by}


def test_company_documents_are_visible_to_every_employee_of_that_company() -> None:
    assert can_view(person(), doc("company"))
    assert not can_view(person(), doc("company", company="other"))


def test_department_documents_need_a_listed_department_or_an_executive() -> None:
    acl = [{"kind": "department", "value": "Finance"}]
    assert can_view(person(department="Finance"), doc("department"), acl)
    assert not can_view(person(department="Engineering"), doc("department"), acl)
    assert can_view(person(department="Sales", executive=True), doc("department"), acl)
    assert not can_view(person(department=""), doc("department"), [{"kind": "department", "value": ""}])


def test_restricted_documents_need_a_listed_user_or_role() -> None:
    assert not can_view(person(role="manager"), doc("restricted"))
    assert can_view(person(role="manager"), doc("restricted"), [{"kind": "role", "value": "manager"}])
    assert can_view(person(user_id="u7"), doc("restricted"), [{"kind": "user", "value": "u7"}])
    assert not can_view(person(executive=True, role="department_head"), doc("restricted"))


def test_confidential_documents_need_the_owning_department_head_or_a_listed_user() -> None:
    assert can_view(person(role="department_head", department="Finance"), doc("confidential"))
    assert not can_view(person(role="department_head", department="HR"), doc("confidential"))
    assert not can_view(person(role="manager", department="Finance"), doc("confidential"))
    assert not can_view(person(role="employee", department="Finance", executive=True), doc("confidential"))
    assert can_view(person(user_id="u9"), doc("confidential"), [{"kind": "user", "value": "u9"}])


def test_owner_uploader_and_administrator_always_see_the_document() -> None:
    assert can_view(person(user_id="owner"), doc("confidential"))
    assert can_view(person(user_id="up"), doc("restricted", uploaded_by="up"))
    assert can_view(person(role="administrator", department=""), doc("confidential"))
    assert not can_view(person(role="administrator"), doc("confidential", company="other"))


def test_external_caller_sees_company_wide_documents_only() -> None:
    caller = external_principal("c1", "someone@elsewhere.example")
    assert can_view(caller, doc("company"))
    for visibility in ("department", "restricted", "confidential"):
        assert not can_view(caller, doc(visibility), [{"kind": "department", "value": ""}])


def test_manage_rights() -> None:
    document = doc("department", department="Finance")
    assert can_manage_document(person(role="administrator"), document)
    assert can_manage_document(person(user_id="owner"), document)
    assert can_manage_document(person(role="department_head", department="Finance"), document)
    assert can_manage_document(person(role="manager", department="Finance"), document)
    assert not can_manage_document(person(role="manager", department="Finance"), doc("confidential"))
    assert not can_manage_document(person(role="employee", department="Finance"), document)


def test_sql_fragment_agrees_with_can_view_for_every_person_and_document(shared_brain: Brain) -> None:
    """The property the whole product relies on: the SQL filter and the Python rule never disagree."""
    store = shared_brain.store
    documents = store.all("SELECT * FROM documents WHERE company_id = ?", (COMPANY,))
    acls: dict[str, list[dict[str, str]]] = {}
    for entry in store.all("SELECT document_id, kind, value FROM document_acl WHERE company_id = ?", (COMPANY,)):
        acls.setdefault(entry["document_id"], []).append(entry)
    people = store.all("SELECT id FROM employees WHERE company_id = ?", (COMPANY,))
    assert len(people) == 30 and len(documents) >= 40
    callers = [who(shared_brain, p["id"]) for p in people] + [external_principal(COMPANY, "x@y.example")]
    for caller in callers:
        clause, params = visible_clause(caller, "d")
        by_sql = {r["id"] for r in store.all(f"SELECT d.id FROM documents d WHERE d.company_id = ? AND {clause}",
                                             (COMPANY, *params))}
        by_rule = {d["id"] for d in documents if can_view(caller, d, acls.get(d["id"], []))}
        assert by_sql == by_rule, caller.name


def test_demo_roles_see_what_the_canon_says(shared_brain: Brain) -> None:
    index = shared_brain.index

    def visible(user_id: str) -> set[str]:
        return set(index.visible_document_ids(who(shared_brain, user_id)))

    everything = visible(ADMIN)
    assert len(everything) >= 40
    employee = visible(EMPLOYEE)
    assert not (employee & set(RESTRICTED_FOR_EMPLOYEE)), "an employee sees a restricted document"
    assert len(employee) == len(everything) - len(RESTRICTED_FOR_EMPLOYEE)
    # Procurement staff see contracts; Finance sees contracts and its own material; HR confidential stays with HR.
    assert "doc_helvetia_master_supply_agreement" in visible(BUYER)
    assert "doc_payroll_summary_and_salary_review" not in visible(BUYER)
    assert "doc_payroll_summary_and_salary_review" in visible(HR_HEAD)
    assert "doc_alpine_receivables_credit_risk_memo" not in visible(HR_HEAD)
    finance = visible(CFO)
    assert {"doc_alpine_receivables_credit_risk_memo", "doc_board_update_deck", "doc_monthly_finance_review",
            "doc_helvetia_master_supply_agreement"} <= finance
    assert "doc_payroll_summary_and_salary_review" not in finance
    # The CEO is an executive: every department-level document, plus the memo that lists her by name.
    ceo = visible(CEO)
    assert {"doc_board_update_deck", "doc_helvetia_master_supply_agreement",
            "doc_alpine_receivables_credit_risk_memo"} <= ceo
    assert "doc_payroll_summary_and_salary_review" not in ceo
    # A manager who attended the finance review is on its access list; the board deck is not shared with him.
    manager = visible(ENG_MANAGER)
    assert "doc_monthly_finance_review" in manager and "doc_board_update_deck" not in manager
    assert "doc_helvetia_master_supply_agreement" in visible(PROCUREMENT_HEAD)


def test_scoped_index_contains_only_visible_documents(shared_brain: Brain) -> None:
    index = shared_brain.index.scope(who(shared_brain, EMPLOYEE))
    assert not (set(index.docs) & set(RESTRICTED_FOR_EMPLOYEE))
    assert {c["document_id"] for c in index.chunks} <= set(index.docs)
    # Term statistics come from visible passages only: a word that occurs only in the payroll summary is unknown.
    assert index.df.get("payroll", 0) < shared_brain.index.scope(who(shared_brain, HR_HEAD)).df.get("payroll", 0)


def test_every_business_table_is_company_scoped(shared_brain: Brain) -> None:
    from companybrain.store.schema import TABLES

    for table in TABLES:
        columns = [c["name"] for c in shared_brain.store.all(f"PRAGMA table_info({table})")]
        assert "company_id" in columns, table

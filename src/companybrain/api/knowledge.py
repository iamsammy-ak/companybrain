"""Knowledge records: Company Memory, People & Teams, Projects, the directory, Decisions & Meetings, Insights."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from ..access import Principal
from ..documents import service as documents
from ..insights import service as insights
from ..knowledge import meetings, memory, people, projects
from ..knowledge.view import Records
from ..runtime import Brain
from . import schemas
from .deps import csv_list, get_brain, get_principal
from .documents import read_uploads

router = APIRouter()


# ---------------------------------------------------------------------------------------------- memory
@router.get("/api/memories", response_model=schemas.MemoryList, tags=["memory"], summary="Company Memory records")
def list_memories(q: str | None = Query(None, max_length=200), category: str | None = None,
                  department: str | None = None, project_id: str | None = None, person_id: str | None = None,
                  archived: bool = False, brain: Brain = Depends(get_brain),
                  principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return memory.list_memories(brain, principal, q=q, category=category, department=department,
                                project_id=project_id, person_id=person_id, archived=archived)


@router.post("/api/memories", response_model=schemas.MemoryOut, status_code=201, tags=["memory"],
             summary="Add a memory")
def create_memory(payload: schemas.MemoryCreate, brain: Brain = Depends(get_brain),
                  principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return memory.create_memory(brain, principal, payload.model_dump(exclude_none=True))


@router.get("/api/memories/{memory_id}", response_model=schemas.MemoryOut, tags=["memory"], summary="One memory")
def get_memory(memory_id: str, brain: Brain = Depends(get_brain),
               principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return memory.get_memory(brain, principal, memory_id)


@router.patch("/api/memories/{memory_id}", response_model=schemas.MemoryOut, tags=["memory"],
              summary="Edit a memory (the change is kept in its history)")
def update_memory(memory_id: str, payload: schemas.MemoryUpdate, brain: Brain = Depends(get_brain),
                  principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return memory.update_memory(brain, principal, memory_id, payload.model_dump(exclude_unset=True))


@router.post("/api/memories/{memory_id}/archive", response_model=schemas.MemoryOut, tags=["memory"],
             summary="Archive a memory")
def archive_memory(memory_id: str, brain: Brain = Depends(get_brain),
                   principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return memory.set_archived(brain, principal, memory_id, True)


@router.post("/api/memories/{memory_id}/restore", response_model=schemas.MemoryOut, tags=["memory"],
             summary="Restore an archived memory")
def restore_memory(memory_id: str, brain: Brain = Depends(get_brain),
                   principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return memory.set_archived(brain, principal, memory_id, False)


@router.get("/api/memories/{memory_id}/history", response_model=list[schemas.MemoryHistoryEntry], tags=["memory"],
            summary="Edit history of a memory")
def memory_history(memory_id: str, brain: Brain = Depends(get_brain),
                   principal: Principal = Depends(get_principal)) -> list[dict[str, Any]]:
    return memory.history(brain, principal, memory_id)


# ---------------------------------------------------------------------------------------------- people
@router.get("/api/people", response_model=schemas.PeopleList, tags=["people"], summary="The company directory")
def list_people(q: str | None = Query(None, max_length=120), department: str | None = None,
                brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return people.list_people(brain, principal, q=q, department=department)


@router.get("/api/people/expertise", response_model=schemas.ExpertiseResults, tags=["people"],
            summary="Find people by documented expertise, with the evidence")
def expertise(q: str = Query(..., min_length=2, max_length=200), limit: int = Query(8, ge=1, le=20),
              brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    """Ranked only by professional, documented evidence the caller may see. Nothing personal is inferred."""
    results = people.expertise_search(brain, Records(brain, principal), q, limit=limit)
    return {"query": q, "results": results,
            "method": "Documented evidence only: project roles, authorship, meetings attended, decisions owned, "
                      "memory records and directory entries. No personal characteristics are inferred."}


@router.get("/api/people/{employee_id}", response_model=schemas.PersonProfile, tags=["people"],
            summary="A person's profile")
def person(employee_id: str, brain: Brain = Depends(get_brain),
           principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return people.profile(brain, principal, employee_id)


# ---------------------------------------------------------------------------------------------- projects, directory
@router.get("/api/projects", response_model=schemas.ProjectList, tags=["projects"], summary="Projects")
def list_projects(q: str | None = Query(None, max_length=120), department: str | None = None,
                  status: str | None = None, brain: Brain = Depends(get_brain),
                  principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return projects.list_projects(brain, principal, q=q, department=department, status=status)


@router.get("/api/projects/{project_id}", response_model=schemas.ProjectDetail, tags=["projects"],
            summary="A project with its documents, meetings, decisions and timeline")
def project(project_id: str, brain: Brain = Depends(get_brain),
            principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return projects.get_project(brain, principal, project_id)


@router.get("/api/suppliers", response_model=list[schemas.SupplierOut], tags=["directory"], summary="Suppliers")
def suppliers(brain: Brain = Depends(get_brain),
              principal: Principal = Depends(get_principal)) -> list[dict[str, Any]]:
    return projects.list_suppliers(brain, principal)


@router.get("/api/suppliers/{supplier_id}", response_model=schemas.SupplierOut, tags=["directory"],
            summary="One supplier")
def supplier(supplier_id: str, brain: Brain = Depends(get_brain),
             principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return projects.get_supplier(brain, principal, supplier_id)


@router.get("/api/customers", response_model=list[schemas.CustomerOut], tags=["directory"], summary="Customers")
def customers(brain: Brain = Depends(get_brain),
              principal: Principal = Depends(get_principal)) -> list[dict[str, Any]]:
    return projects.list_customers(brain, principal)


@router.get("/api/customers/{customer_id}", response_model=schemas.CustomerOut, tags=["directory"],
            summary="One customer")
def customer(customer_id: str, brain: Brain = Depends(get_brain),
             principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return projects.get_customer(brain, principal, customer_id)


@router.get("/api/contracts", response_model=list[schemas.ContractOut], tags=["directory"],
            summary="Contracts whose document the caller may see")
def contracts(brain: Brain = Depends(get_brain),
              principal: Principal = Depends(get_principal)) -> list[dict[str, Any]]:
    return projects.list_contracts(brain, principal)


@router.get("/api/processes", response_model=list[schemas.ProcessOut], tags=["directory"],
            summary="Business processes")
def processes(brain: Brain = Depends(get_brain),
              principal: Principal = Depends(get_principal)) -> list[dict[str, Any]]:
    return projects.list_processes(brain, principal)


# ---------------------------------------------------------------------------------------------- meetings
@router.get("/api/meetings", response_model=schemas.MeetingList, tags=["meetings"], summary="Meetings")
def list_meetings(q: str | None = Query(None, max_length=120), department: str | None = None,
                  meeting_type: str | None = None, project_id: str | None = None, date_from: str | None = None,
                  date_to: str | None = None, brain: Brain = Depends(get_brain),
                  principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return meetings.list_meetings(brain, principal, q=q, department=department, meeting_kind=meeting_type,
                                  project_id=project_id, date_from=date_from, date_to=date_to)


@router.post("/api/meetings/upload", response_model=schemas.UploadResponse, status_code=202, tags=["meetings"],
             summary="Upload meeting transcripts or notes (processed as meetings)")
def upload_transcripts(files: list[UploadFile] = File(...), visibility: str | None = Form(None),
                       departments: str | None = Form(None), brain: Brain = Depends(get_brain),
                       principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    """The pipeline extracts participants, topics, decisions, action items and risks from each file."""
    results = documents.upload_documents(
        brain, principal, read_uploads(files, brain.settings.max_upload_bytes), visibility=visibility or None,
        departments=csv_list(departments), as_meeting=True)
    accepted = sum(1 for r in results if r["accepted"])
    return {"results": results, "accepted": accepted, "rejected": len(results) - accepted}


@router.post("/api/meetings/text", response_model=schemas.UploadResponse, status_code=202, tags=["meetings"],
             summary="Paste meeting notes as text")
def paste_transcript(payload: schemas.TranscriptText, brain: Brain = Depends(get_brain),
                     principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    name = "-".join(payload.title.lower().split())[:60] or "meeting-notes"
    results = documents.upload_documents(
        brain, principal, [(f"{name}.txt", payload.text.encode("utf-8"))], visibility=payload.visibility,
        departments=payload.departments or None, as_meeting=True)
    accepted = sum(1 for r in results if r["accepted"])
    return {"results": results, "accepted": accepted, "rejected": len(results) - accepted}


@router.get("/api/meetings/{meeting_id}", response_model=schemas.MeetingReport, tags=["meetings"],
            summary="The structured meeting report")
def meeting(meeting_id: str, brain: Brain = Depends(get_brain),
            principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return meetings.get_meeting(brain, principal, meeting_id)


@router.patch("/api/meetings/{meeting_id}", response_model=schemas.MeetingReport, tags=["meetings"],
              summary="Correct a meeting's title, date or department")
def update_meeting(meeting_id: str, payload: schemas.MeetingUpdate, brain: Brain = Depends(get_brain),
                   principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return meetings.update_meeting(brain, principal, meeting_id, payload.model_dump(exclude_unset=True))


@router.get("/api/decisions", response_model=schemas.DecisionList, tags=["decisions"],
            summary="The decision timeline")
def list_decisions(q: str | None = Query(None, max_length=120), department: str | None = None,
                   project_id: str | None = None, owner_id: str | None = None, status: str | None = None,
                   has_owner: bool | None = None, date_from: str | None = None, date_to: str | None = None,
                   brain: Brain = Depends(get_brain),
                   principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return meetings.list_decisions(brain, principal, q=q, department=department, project_id=project_id,
                                   owner_id=owner_id, status=status, has_owner=has_owner, date_from=date_from,
                                   date_to=date_to)


@router.get("/api/decisions/{decision_id}", response_model=schemas.DecisionOut, tags=["decisions"],
            summary="One decision with its rationale, alternatives and source excerpt")
def decision(decision_id: str, brain: Brain = Depends(get_brain),
             principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return meetings.get_decision(brain, principal, decision_id)


@router.patch("/api/decisions/{decision_id}", response_model=schemas.DecisionOut, tags=["decisions"],
              summary="Correct a decision (owner, wording, status)")
def update_decision(decision_id: str, payload: schemas.DecisionUpdate, brain: Brain = Depends(get_brain),
                    principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return meetings.update_decision(brain, principal, decision_id, payload.model_dump(exclude_unset=True))


@router.get("/api/action-items", response_model=schemas.ActionItemList, tags=["decisions"],
            summary="Action items with owners and deadlines")
def action_items(status: str | None = None, owner_id: str | None = None, meeting_id: str | None = None,
                 project_id: str | None = None, overdue: bool | None = None, brain: Brain = Depends(get_brain),
                 principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return meetings.list_action_items(brain, principal, status=status, owner_id=owner_id, meeting_id=meeting_id,
                                      project_id=project_id, overdue=overdue)


@router.patch("/api/action-items/{action_id}", response_model=schemas.ActionItemOut, tags=["decisions"],
              summary="Correct an action item (owner, deadline, wording, status)")
def update_action_item(action_id: str, payload: schemas.ActionItemUpdate, brain: Brain = Depends(get_brain),
                       principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return meetings.update_action_item(brain, principal, action_id, payload.model_dump(exclude_unset=True))


# ---------------------------------------------------------------------------------------------- insights
@router.get("/api/insights", response_model=schemas.InsightList, tags=["insights"],
            summary="Proactive insights with their evidence")
def list_insights(status: str | None = None, type: str | None = None, include_dismissed: bool = False,
                  brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return insights.list_insights(brain, principal, status=status, insight_type=type,
                                  include_dismissed=include_dismissed)


@router.post("/api/insights/refresh", response_model=schemas.RefreshResult, tags=["insights"],
             summary="Run the detectors now")
def refresh_insights(brain: Brain = Depends(get_brain),
                     principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return insights.refresh(brain, principal.company_id)


@router.get("/api/insights/{insight_id}", response_model=schemas.InsightOut, tags=["insights"],
            summary="One insight")
def get_insight(insight_id: str, brain: Brain = Depends(get_brain),
                principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return insights.get_insight(brain, principal, insight_id)


@router.post("/api/insights/{insight_id}/dismiss", response_model=schemas.InsightOut, tags=["insights"],
             summary="Dismiss an insight (it stays dismissed while its evidence is unchanged)")
def dismiss_insight(insight_id: str, brain: Brain = Depends(get_brain),
                    principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return insights.set_status(brain, principal, insight_id, "dismissed")


@router.post("/api/insights/{insight_id}/investigate", response_model=schemas.InsightOut, tags=["insights"],
             summary="Mark an insight as being investigated (the UI opens Ask with its question)")
def investigate_insight(insight_id: str, brain: Brain = Depends(get_brain),
                        principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return insights.set_status(brain, principal, insight_id, "investigating")


@router.post("/api/insights/{insight_id}/reopen", response_model=schemas.InsightOut, tags=["insights"],
             summary="Reopen a dismissed insight")
def reopen_insight(insight_id: str, brain: Brain = Depends(get_brain),
                   principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return insights.set_status(brain, principal, insight_id, "open")

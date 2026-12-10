"""System status, option lists, Intelligence Home, the activity feed, notifications, global search and the
Knowledge Explorer."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from ..access import Principal
from ..runtime import Brain
from ..services import feed, home, identity, meta, search
from . import schemas
from .deps import csv_list, get_brain, get_principal

router = APIRouter()


@router.get("/api/system/status", response_model=schemas.SystemStatus, tags=["system"],
            summary="Which engines are active, pipeline state and what the caller can see")
def system_status(brain: Brain = Depends(get_brain),
                  principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return identity.system_status(brain, principal)


@router.get("/api/meta/options", response_model=schemas.MetaOptions, tags=["system"],
            summary="Option lists for filters and forms")
def meta_options(brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return meta.options(brain, principal)


@router.get("/api/home", response_model=schemas.Home, tags=["home"], summary="Intelligence Home")
def get_home(brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return home.home(brain, principal)


@router.get("/api/activity", response_model=list[schemas.ActivityOut], tags=["home"],
            summary="The activity feed (permission-filtered)")
def get_activity(limit: int = Query(50, ge=1, le=200), since: str | None = None,
                 brain: Brain = Depends(get_brain),
                 principal: Principal = Depends(get_principal)) -> list[dict[str, Any]]:
    return home.activity(brain, principal, limit=limit, since=since)


@router.get("/api/notifications", response_model=schemas.NotificationList, tags=["notifications"],
            summary="Notifications for the caller")
def notifications(unread_only: bool = False, limit: int = Query(30, ge=1, le=100),
                  brain: Brain = Depends(get_brain),
                  principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return feed.list_notifications(brain.store, principal, limit=limit, unread_only=unread_only)


@router.post("/api/notifications/read-all", response_model=schemas.MarkedRead, tags=["notifications"],
             summary="Mark every notification as read")
def read_all(brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return {"marked": feed.mark_read(brain.store, principal)}


@router.post("/api/notifications/{notification_id}/read", response_model=schemas.MarkedRead, tags=["notifications"],
             summary="Mark one notification as read")
def read_one(notification_id: str, brain: Brain = Depends(get_brain),
             principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return {"marked": feed.mark_read(brain.store, principal, notification_id)}


@router.get("/api/search", response_model=schemas.SearchResults, tags=["search"],
            summary="Global search: documents, people, projects, decisions, meetings, memories")
def global_search(q: str = Query("", max_length=200), per_group: int = Query(5, ge=1, le=20),
                  brain: Brain = Depends(get_brain),
                  principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return search.global_search(brain, principal, q, per_group=per_group)


@router.get("/api/explorer", response_model=schemas.ExplorerResults, tags=["search"],
            summary="Knowledge Explorer: faceted browse over every record type")
def explorer(q: str | None = Query(None, max_length=200), types: str | None = None, department: str | None = None,
             project_id: str | None = None, person_id: str | None = None, date_from: str | None = None,
             date_to: str | None = None, source: str | None = None, sort: str = "relevance",
             page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
             brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return search.explore(brain, principal, q=q, types=csv_list(types), department=department,
                          project_id=project_id, person_id=person_id, date_from=date_from, date_to=date_to,
                          source=source, sort=sort, page=page, page_size=page_size)

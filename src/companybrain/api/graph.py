"""Knowledge graph endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from ..access import Principal
from ..graph import service
from ..runtime import Brain
from . import schemas
from .deps import csv_list, get_brain, get_principal

router = APIRouter(tags=["graph"])


@router.get("/api/graph", response_model=schemas.GraphOut, summary="Nodes and edges for the graph canvas")
def graph(types: str | None = Query(None, description="Comma-separated entity types"),
          relations: str | None = Query(None, description="Comma-separated relation types"),
          department: str | None = None, q: str | None = Query(None, max_length=120),
          focus: str | None = Query(None, description="Node id to centre on, e.g. project:prj_alpha"),
          depth: int = Query(1, ge=1, le=3), limit: int = Query(400, ge=10, le=1000),
          brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    """Every node is a record the caller may see; every edge has visible ends and visible evidence."""
    return service.graph(brain, principal, types=csv_list(types), relation_types=csv_list(relations),
                         department=department, q=q, focus=focus, depth=depth, limit=limit)


@router.get("/api/graph/search", response_model=list[schemas.GraphSearchHit], summary="Find nodes by name")
def graph_search(q: str = Query("", max_length=120), limit: int = Query(15, ge=1, le=50),
                 brain: Brain = Depends(get_brain),
                 principal: Principal = Depends(get_principal)) -> list[dict[str, Any]]:
    return service.search_nodes(brain, principal, q, limit=limit)


@router.get("/api/graph/nodes/{node_id:path}", response_model=schemas.GraphNodeDetail,
            summary="One node: its record, neighbours and evidence")
def graph_node(node_id: str, brain: Brain = Depends(get_brain),
               principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.node_detail(brain, principal, node_id)

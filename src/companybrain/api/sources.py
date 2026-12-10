"""The data source hub: connector cards, simulators, sync, CSV import and REST pull."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from ..access import Principal
from ..connectors import csv_import, rest_pull, service
from ..errors import Invalid
from ..runtime import Brain
from . import schemas
from .deps import get_brain, get_principal

router = APIRouter(tags=["data-sources"])
MAX_CSV_BYTES = 5 * 1024 * 1024


def _read_csv(upload: UploadFile) -> bytes:
    data = upload.file.read(MAX_CSV_BYTES + 1)
    if len(data) > MAX_CSV_BYTES:
        raise Invalid("The CSV file is larger than 5 MB.")
    if not (upload.filename or "").lower().endswith(".csv"):
        raise Invalid("Upload a .csv file.")
    return data


@router.get("/api/data-sources", response_model=schemas.DataSourceList, summary="The eighteen data source cards")
def list_sources(brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    """``status`` is ``connected`` only after a real check succeeded; simulators are ``simulated``."""
    return service.list_sources(brain, principal)


@router.post("/api/data-sources/csv/preview", response_model=schemas.CsvPreview,
             summary="Read a CSV file and suggest a column mapping")
def csv_preview(file: UploadFile = File(...), target: str = Form(...),
                principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return csv_import.preview(_read_csv(file), target)


@router.post("/api/data-sources/csv/import", response_model=schemas.ImportResult,
             summary="Import suppliers, customers, projects or people from a CSV file")
def csv_run(file: UploadFile = File(...), target: str = Form(...), mapping: str | None = Form(None),
            brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    """``mapping`` is a JSON object ``{"field": "column"}``; omitted, the suggested mapping is used."""
    parsed: dict[str, str | None] | None = None
    if mapping:
        try:
            parsed = json.loads(mapping)
        except ValueError as exc:
            raise Invalid("The mapping must be a JSON object of field to column.") from exc
        if not isinstance(parsed, dict):
            raise Invalid("The mapping must be a JSON object of field to column.")
    return csv_import.import_csv(brain, principal, _read_csv(file), target, parsed)


@router.post("/api/data-sources/rest/pull", response_model=schemas.RestPullResult,
             summary="Pull a JSON endpoint into documents or records")
def rest_pull_now(payload: schemas.RestPullRequest, brain: Brain = Depends(get_brain),
                  principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    """A real HTTP GET (http/https only, timeout, size cap, no redirects), written to the audit log."""
    return rest_pull.pull(brain, principal, payload.url, target=payload.target, items_path=payload.items_path,
                          title_field=payload.title_field, text_field=payload.text_field, mapping=payload.mapping)


@router.get("/api/data-sources/{key}", response_model=schemas.DataSource, summary="One data source")
def get_source(key: str, brain: Brain = Depends(get_brain),
               principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.card(brain, principal, key)


@router.patch("/api/data-sources/{key}", response_model=schemas.DataSource,
              summary="Set sync frequency, data categories and the permission setting")
def update_source(key: str, payload: schemas.SourceSettings, brain: Brain = Depends(get_brain),
                  principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.update_settings(brain, principal, key, payload.model_dump(exclude_unset=True))


@router.post("/api/data-sources/{key}/connect", response_model=schemas.ConnectResult,
             summary="Try a real connection (stubs report what is missing)")
def connect_source(key: str, payload: schemas.ConnectRequest | None = None, brain: Brain = Depends(get_brain),
                   principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.connect(brain, principal, key, payload.model_dump() if payload else {})


@router.post("/api/data-sources/{key}/simulate", response_model=schemas.DataSource,
             summary="Enable the demo simulator of a connector")
def simulate_source(key: str, brain: Brain = Depends(get_brain),
                    principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.simulate(brain, principal, key)


@router.post("/api/data-sources/{key}/sync", response_model=schemas.SyncResult, status_code=202,
             summary="Sync now (simulated items go through the real pipeline)")
def sync_source(key: str, brain: Brain = Depends(get_brain),
                principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.sync(brain, principal, key)


@router.post("/api/data-sources/{key}/disconnect", response_model=schemas.RemoveDataResult,
             summary="Disconnect (optionally removing simulated data)")
def disconnect_source(key: str, remove_data: bool = Query(False), brain: Brain = Depends(get_brain),
                      principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.disconnect(brain, principal, key, remove_data=remove_data)


@router.delete("/api/data-sources/{key}/data", response_model=schemas.RemoveDataResult,
               summary="Remove everything the simulator ingested for this connector")
def remove_source_data(key: str, brain: Brain = Depends(get_brain),
                       principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.remove_simulated_data(brain, principal, key)


@router.get("/api/data-sources/{key}/runs", response_model=list[schemas.SyncRun], summary="Sync log")
def source_runs(key: str, limit: int = Query(20, ge=1, le=100), brain: Brain = Depends(get_brain),
                principal: Principal = Depends(get_principal)) -> list[dict[str, Any]]:
    return service.runs(brain, principal, key, limit=limit)

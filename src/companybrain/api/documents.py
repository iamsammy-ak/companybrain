"""Documents: upload with pipeline progress, list, detail, text, original file, in-document search, versions,
access, reprocess and delete."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse

from ..access import Principal
from ..documents import service
from ..errors import Invalid
from ..runtime import Brain
from . import schemas
from .deps import csv_list, get_brain, get_principal

router = APIRouter(tags=["documents"])
MAX_FILES = 20
_INLINE = {".pdf", ".txt", ".md", ".csv"}


def read_uploads(files: list[UploadFile], limit: int) -> list[tuple[str, bytes]]:
    """Read uploaded files with a hard size cap (one byte over the limit is enough to reject)."""
    if len(files) > MAX_FILES:
        raise Invalid(f"Upload at most {MAX_FILES} files at a time.")
    return [(upload.filename or "upload", upload.file.read(limit + 1)) for upload in files]


@router.get("/api/documents", response_model=schemas.DocumentList, summary="Documents the caller may see")
def list_documents(q: str | None = Query(None, max_length=200), doc_type: str | None = None,
                   department: str | None = None, status: str | None = None, source: str | None = None,
                   owner_id: str | None = None, project_id: str | None = None, visibility: str | None = None,
                   current_only: bool = False, include_duplicates: bool = False, sort: str = "updated",
                   page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200),
                   brain: Brain = Depends(get_brain),
                   principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.list_documents(brain, principal, q=q, doc_type=doc_type, department=department, status=status,
                                  source=source, owner_id=owner_id, project_id=project_id, visibility=visibility,
                                  current_only=current_only, include_duplicates=include_duplicates, sort=sort,
                                  page=page, page_size=page_size)


@router.post("/api/documents/upload", response_model=schemas.UploadResponse, status_code=202,
             summary="Upload one or more files (PDF, DOCX, XLSX, CSV, TXT, MD, PPTX)")
def upload(files: list[UploadFile] = File(...), visibility: str | None = Form(None),
           departments: str | None = Form(None), users: str | None = Form(None), roles: str | None = Form(None),
           department: str | None = Form(None), doc_type: str | None = Form(None), as_meeting: bool = Form(False),
           brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    """Each file gets its own result. Processing continues in the background: poll ``/api/processing/jobs``."""
    results = service.upload_documents(
        brain, principal, read_uploads(files, brain.settings.max_upload_bytes), visibility=visibility or None,
        departments=csv_list(departments), users=csv_list(users), roles=csv_list(roles),
        department=department or None, doc_type=doc_type or None, as_meeting=as_meeting)
    accepted = sum(1 for r in results if r["accepted"])
    return {"results": results, "accepted": accepted, "rejected": len(results) - accepted}


@router.get("/api/processing/jobs", response_model=list[schemas.JobView],
            summary="Pipeline progress for the caller's uploads (or the given documents)")
def processing_jobs(document_ids: str | None = Query(None, description="Comma-separated document ids"),
                    brain: Brain = Depends(get_brain),
                    principal: Principal = Depends(get_principal)) -> list[dict[str, Any]]:
    return service.active_jobs(brain, principal, csv_list(document_ids))


@router.get("/api/documents/{document_id}", response_model=schemas.DocumentDetail,
            summary="One document with its intelligence, versions, access and processing log")
def document(document_id: str, brain: Brain = Depends(get_brain),
             principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.detail(brain, principal, document_id)


@router.patch("/api/documents/{document_id}", response_model=schemas.DocumentDetail,
              summary="Correct the title, type, department or owner")
def update_document(document_id: str, payload: schemas.DocumentUpdate, brain: Brain = Depends(get_brain),
                    principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.update_metadata(brain, principal, document_id, payload.model_dump(exclude_unset=True))


@router.delete("/api/documents/{document_id}", response_model=schemas.DeleteResult,
               summary="Delete a document and everything derived only from it, then re-index")
def delete_document(document_id: str, brain: Brain = Depends(get_brain),
                    principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.delete(brain, principal, document_id)


@router.get("/api/documents/{document_id}/text", response_model=schemas.DocumentText,
            summary="Extracted text with page and passage ranges")
def document_text(document_id: str, brain: Brain = Depends(get_brain),
                  principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.text_view(brain, principal, document_id)


@router.get("/api/documents/{document_id}/search", response_model=schemas.DocumentSearch,
            summary="Search inside one document")
def document_search(document_id: str, q: str = Query("", max_length=200), brain: Brain = Depends(get_brain),
                    principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.search_in_document(brain, principal, document_id, q)


@router.get("/api/documents/{document_id}/processing", response_model=schemas.JobView | None,
            summary="The latest pipeline job with its eleven stages")
def document_processing(document_id: str, brain: Brain = Depends(get_brain),
                        principal: Principal = Depends(get_principal)) -> dict[str, Any] | None:
    service.get_visible(brain, principal, document_id)
    return service.processing_view(brain, document_id)


@router.get("/api/documents/{document_id}/versions", response_model=list[schemas.DocumentVersion],
            summary="All versions of this document the caller may see")
def document_versions(document_id: str, brain: Brain = Depends(get_brain),
                      principal: Principal = Depends(get_principal)) -> list[dict[str, Any]]:
    return service.versions_of(brain, principal, service.get_visible(brain, principal, document_id))


@router.get("/api/documents/{document_id}/file", summary="The original file (inline for PDF and text)",
            response_class=FileResponse)
def document_file(document_id: str, inline: bool = False, brain: Brain = Depends(get_brain),
                  principal: Principal = Depends(get_principal)) -> FileResponse:
    path, doc = service.file_for_download(brain, principal, document_id)
    disposition = "inline" if inline and doc["ext"] in _INLINE else "attachment"
    filename = doc["filename"]
    ascii_name = filename.encode("ascii", "ignore").decode("ascii") or f"document{doc['ext']}"
    headers = {"Content-Disposition": f"{disposition}; filename=\"{ascii_name}\"; "
                                      f"filename*=UTF-8''{quote(filename)}",
               "X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"}
    return FileResponse(path, media_type=doc["mime"], headers=headers)


@router.post("/api/documents/{document_id}/reprocess", response_model=schemas.JobView, status_code=202,
             summary="Run the pipeline again from text extraction")
def reprocess(document_id: str, brain: Brain = Depends(get_brain),
              principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.reprocess(brain, principal, document_id)


@router.put("/api/documents/{document_id}/access", response_model=schemas.DocumentDetail,
            summary="Change who may see the document")
def set_access(document_id: str, payload: schemas.AccessUpdate, brain: Brain = Depends(get_brain),
               principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return service.set_access(brain, principal, document_id, payload.visibility, payload.departments,
                              payload.users, payload.roles)

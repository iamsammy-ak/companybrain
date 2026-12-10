"""Administration: users and roles, access policies, API tokens, the AI model, the audit log and maintenance.

The Administrator check is made in the service layer; these routers only pass the caller through.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse

from ..access import Principal
from ..runtime import Brain
from ..services import admin
from . import schemas
from .deps import get_brain, get_principal

router = APIRouter(tags=["administration"])


@router.get("/api/admin/users", response_model=schemas.AdminUserList, summary="Users and roles")
def users(brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return admin.list_users(brain, principal)


@router.patch("/api/admin/users/{user_id}", response_model=schemas.AdminUser,
              summary="Change a user's role, department or sign-in")
def update_user(user_id: str, payload: schemas.AdminUserUpdate, brain: Brain = Depends(get_brain),
                principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return admin.update_user(brain, principal, user_id, payload.model_dump(exclude_unset=True))


@router.get("/api/admin/access-policies", response_model=schemas.AccessPolicies,
            summary="Visibility levels and default access by document type")
def access_policies(brain: Brain = Depends(get_brain),
                    principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return admin.access_policies(brain, principal)


@router.put("/api/admin/access-policies/{doc_type}", response_model=schemas.AccessPolicies,
            summary="Set the default access for a document type")
def set_access_policy(doc_type: str, payload: schemas.AccessPolicyUpdate, brain: Brain = Depends(get_brain),
                      principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return admin.set_access_policy(brain, principal, doc_type, payload.visibility, payload.departments)


@router.get("/api/admin/tokens", response_model=list[schemas.ApiToken], summary="API tokens (never the token)")
def tokens(brain: Brain = Depends(get_brain),
           principal: Principal = Depends(get_principal)) -> list[dict[str, Any]]:
    return admin.list_tokens(brain, principal)


@router.post("/api/admin/tokens", response_model=schemas.ApiTokenCreated, status_code=201,
             summary="Create an API token (shown once)")
def create_token(payload: schemas.ApiTokenCreate, brain: Brain = Depends(get_brain),
                 principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return admin.create_token(brain, principal, payload.name)


@router.delete("/api/admin/tokens/{token_id}", response_model=schemas.ApiToken, summary="Revoke an API token")
def revoke_token(token_id: str, brain: Brain = Depends(get_brain),
                 principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return admin.revoke_token(brain, principal, token_id)


@router.get("/api/admin/audit", response_model=schemas.AuditList, summary="The audit log")
def audit_log(action: str | None = None, actor_id: str | None = None, outcome: str | None = None,
              q: str | None = Query(None, max_length=120), date_from: str | None = None,
              date_to: str | None = None, page: int = Query(1, ge=1), limit: int = Query(100, ge=1, le=500),
              brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return admin.audit_log(brain, principal, action=action, actor_id=actor_id, outcome=outcome, q=q,
                           date_from=date_from, date_to=date_to, page=page, limit=limit)


@router.get("/api/admin/audit/export", response_class=PlainTextResponse, summary="The audit log as CSV")
def audit_export(action: str | None = None, actor_id: str | None = None, outcome: str | None = None,
                 q: str | None = Query(None, max_length=120), date_from: str | None = None,
                 date_to: str | None = None, brain: Brain = Depends(get_brain),
                 principal: Principal = Depends(get_principal)) -> PlainTextResponse:
    text = admin.audit_export(brain, principal, action=action, actor_id=actor_id, outcome=outcome, q=q,
                              date_from=date_from, date_to=date_to)
    return PlainTextResponse(text, media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=\"companybrain-audit.csv\""})


@router.get("/api/settings/model", response_model=schemas.ModelSettings,
            summary="AI model status (never returns a key)")
def model_settings(brain: Brain = Depends(get_brain),
                   principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return admin.model_settings(brain)


@router.put("/api/settings/model", response_model=schemas.ModelSettings, summary="Connect a language model")
def set_model(payload: schemas.ModelSettingsUpdate, brain: Brain = Depends(get_brain),
              principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return admin.set_model(brain, principal, payload.provider, payload.model, payload.api_key, payload.base_url)


@router.delete("/api/settings/model", response_model=schemas.ModelSettings, summary="Disconnect the model")
def disconnect_model(forget_keys: bool = False, brain: Brain = Depends(get_brain),
                     principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return admin.disconnect_model(brain, principal, forget_keys=forget_keys)


@router.post("/api/settings/model/test", response_model=schemas.ModelTest,
             summary="Send a one-line test prompt to the connected model")
def test_model(brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return admin.test_model(brain, principal)


@router.post("/api/admin/reindex", response_model=schemas.ReindexResult, status_code=202,
             summary="Re-index every document")
def reindex(brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return admin.reindex_all(brain, principal)


@router.post("/api/admin/reset-demo", response_model=schemas.ResetResult, summary="Rebuild the demo company")
def reset_demo(brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return admin.reset_demo(brain, principal)

"""Demo sign-in, the session and the company selector (thin: the rules live in ``services.identity``)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from ..access import Principal
from ..runtime import Brain
from ..security import SESSION_COOKIE, SESSION_MAX_AGE, read_session, sign_session
from ..services import companies, identity
from . import schemas
from .deps import get_brain, get_principal

router = APIRouter(tags=["auth"])


def _set_cookie(response: Response, brain: Brain, account_id: str, company_id: str) -> None:
    response.set_cookie(SESSION_COOKIE, sign_session(brain.secret, account_id, company_id), max_age=SESSION_MAX_AGE,
                        httponly=True, samesite="lax", path="/")


@router.get("/api/auth/users", response_model=list[schemas.DemoUser], summary="Demo users that can sign in")
def demo_users(brain: Brain = Depends(get_brain)) -> list[dict[str, Any]]:
    """No authentication. Lists the demo users of the demo company (there are no passwords)."""
    return identity.demo_users(brain)


@router.post("/api/auth/login", response_model=schemas.Me, summary="Sign in as a demo user")
def login(payload: schemas.LoginRequest, request: Request, response: Response,
          brain: Brain = Depends(get_brain)) -> dict[str, Any]:
    principal = identity.sign_in(brain, payload.user_id)
    request.state.principal = principal
    _set_cookie(response, brain, principal.account_id, principal.company_id)
    return identity.me(brain, principal)


@router.post("/api/auth/logout", response_model=schemas.Ok, summary="Sign out")
def logout(request: Request, response: Response, brain: Brain = Depends(get_brain)) -> dict[str, Any]:
    session = read_session(brain.secret, request.cookies.get(SESSION_COOKIE))
    identity.sign_out(brain, brain.session_principal(session["a"], session["c"]) if session else None)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/api/auth/me", response_model=schemas.Me, summary="The signed-in user, company and permissions")
def me(brain: Brain = Depends(get_brain), principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return identity.me(brain, principal)


@router.get("/api/companies", response_model=list[schemas.CompanyOut], summary="Companies of this account")
def list_companies(brain: Brain = Depends(get_brain),
                   principal: Principal = Depends(get_principal)) -> list[dict[str, Any]]:
    return companies.list_companies(brain, principal.account_id, principal.company_id)


@router.post("/api/companies", response_model=schemas.CompanyOut, status_code=201,
             summary="Create an empty company (you become its Administrator)")
def create_company(payload: schemas.CompanyCreate, brain: Brain = Depends(get_brain),
                   principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    return companies.create_company(brain, principal, payload.name)


@router.post("/api/companies/switch", response_model=schemas.Me, summary="Switch the active company")
def switch_company(payload: schemas.CompanySwitch, request: Request, response: Response,
                   brain: Brain = Depends(get_brain),
                   principal: Principal = Depends(get_principal)) -> dict[str, Any]:
    switched = identity.switch_company(brain, principal, payload.company_id)
    request.state.principal = switched
    _set_cookie(response, brain, switched.account_id, switched.company_id)
    return identity.me(brain, switched)

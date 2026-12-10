"""The external API used by other systems (EnterpriseOS calls ``POST /api/v1/ask``).

A caller authenticates with an API token and names the person it is asking for (``on_behalf_of``, an e-mail). The
answer is produced with *that person's* permissions: the same index scope, the same abstention, the same citations.
An e-mail that is not in the directory gets company-wide documents only. Every call is audited.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .. import __version__, audit
from ..access import external_principal
from ..answer.service import ask
from ..errors import Unauthenticated
from . import admin

if TYPE_CHECKING:
    from ..runtime import Brain


def health(brain: Brain) -> dict[str, Any]:
    engine = brain.engine_status()
    return {"status": "ok", "version": __version__,
            "engine": {"retrieval": engine["retrieval"], "retrieval_label": engine["retrieval_label"],
                       "answer": engine["answer"], "answer_label": engine["answer_label"]}}


def bearer(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        return ""
    return authorization[7:].strip()


def ask_on_behalf(brain: Brain, authorization: str | None, question: str, on_behalf_of: str) -> dict[str, Any]:
    token = admin.token_company(brain, bearer(authorization))
    if token is None:
        audit.record(brain.store, None, "api.ask", outcome="denied", via="api_token",
                     company_id=brain.demo_company_id() or "",
                     detail={"reason": "missing, unknown or revoked API token"})
        raise Unauthenticated("A valid API token is required (Authorization: Bearer <token>).")
    company_id = token["company_id"]
    email = (on_behalf_of or "").strip()
    principal = brain.principal_by_email(company_id, email) if email else None
    known = principal is not None
    if principal is None:
        principal = external_principal(company_id, email)
    audit.record(brain.store, principal, "api.ask", target_type="api_token", target_id=token["id"],
                 via="api_token", detail={"token": token["name"], "on_behalf_of": email[:200],
                                          "resolved_to_directory_user": known, "question": question[:300]})
    answer = ask(brain, principal, question, persist=False, channel="api_v1")
    answer["on_behalf_of"] = {"email": email, "known_user": known, "role": principal.role,
                              "scope": "this user's permissions" if known else "company-wide documents only"}
    return answer

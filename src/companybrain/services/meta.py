"""Option lists the web app needs for its filters and forms (labels live in one place: the backend)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..access import ROLE_LABELS, ROLES, VISIBILITIES, Principal
from ..config import ALLOWED_EXTENSIONS
from ..graph.service import RELATION_LABELS, TYPE_LABELS
from ..insights.service import TYPES as INSIGHT_TYPES
from ..knowledge.meetings import ACTION_STATUSES, DECISION_STATUSES, MEETING_TYPES
from ..knowledge.memory import CATEGORIES
from ..pipeline.classify import DOC_TYPES
from ..pipeline.stages import STAGES

if TYPE_CHECKING:
    from ..runtime import Brain

VISIBILITY_LABELS = {"company": "Company-wide", "department": "Department", "restricted": "Restricted",
                     "confidential": "Confidential"}


def _options(mapping: dict[str, str]) -> list[dict[str, str]]:
    return [{"value": value, "label": label} for value, label in mapping.items()]


def options(brain: Brain, principal: Principal) -> dict[str, Any]:
    departments = [d["name"] for d in brain.store.all(
        "SELECT name FROM departments WHERE company_id = ? ORDER BY name", (principal.company_id,))]
    return {
        "doc_types": _options(DOC_TYPES), "departments": departments,
        "visibilities": [{"value": v, "label": VISIBILITY_LABELS[v]} for v in VISIBILITIES],
        "roles": [{"value": r, "label": ROLE_LABELS[r]} for r in ROLES],
        "memory_categories": _options(CATEGORIES), "meeting_types": _options(MEETING_TYPES),
        "insight_types": _options(INSIGHT_TYPES), "entity_types": _options(TYPE_LABELS),
        "relation_types": _options(RELATION_LABELS), "decision_statuses": list(DECISION_STATUSES),
        "action_statuses": list(ACTION_STATUSES), "allowed_extensions": list(ALLOWED_EXTENSIONS),
        "max_upload_mb": brain.settings.max_upload_mb,
        "pipeline_stages": [{"stage": n, "key": key, "name": name, "description": description}
                            for n, key, name, description in STAGES],
    }

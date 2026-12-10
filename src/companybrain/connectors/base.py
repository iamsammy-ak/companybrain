"""The connector interface.

A connector knows how to *check* a connection to a source system and how to *fetch* items from it. This version
ships three real paths (file upload, CSV import and REST pull) and, for every other system in the integration hub, a
stub whose ``check`` reports exactly what is missing (an OAuth app registration, a database driver, credentials)
and therefore can never report a connection.

A real implementation subclasses :class:`Connector`, sets ``spec.kind = "real"`` and implements ``check`` and
``fetch``; the service, the sync log, the pipeline and the UI need no change. Separately from the real path, each
stubbed connector has a **demo simulator**: a few bundled sample items that are ingested through the real pipeline
and are labelled *Simulated* everywhere. A simulator never makes a connector "connected".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

CATEGORIES = {"documents": "Documents", "communication": "Communication", "business_systems": "Business systems",
              "data": "Data"}
STATUSES = {"not_connected": "Not connected", "simulated": "Simulated", "connected": "Connected",
            "built_in": "Built in", "error": "Error"}
FREQUENCIES = ("manual", "hourly", "daily", "weekly")
PERMISSION_MODES = {"company": "Company-wide", "department": "Department of each item",
                    "restricted": "Only the person who connected it and administrators"}


@dataclass(frozen=True)
class ConnectorSpec:
    key: str
    name: str
    category: str
    description: str
    lettermark: str
    colour: str
    data_categories: tuple[str, ...]
    kind: str  # "built_in" (works with no setup), "real" (a live check is implemented), "stub"
    auth: str = "none"  # "oauth", "credentials" or "none"
    requirements: tuple[str, ...] = ()
    production_path: str = ""


@dataclass
class CheckResult:
    ok: bool
    message: str
    missing: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class SourceItem:
    """One item fetched from a source, ready for the pipeline."""

    filename: str
    data: bytes
    title: str | None = None
    department: str | None = None


class Connector:
    """Base class: a stub. Real connectors override :meth:`check` and :meth:`fetch`."""

    def __init__(self, spec: ConnectorSpec) -> None:
        self.spec = spec

    def check(self, config: dict[str, Any]) -> CheckResult:
        return CheckResult(
            ok=False,
            message=f"A live connection to {self.spec.name} is not implemented in this version.",
            missing=list(self.spec.requirements))

    def fetch(self, config: dict[str, Any]) -> list[SourceItem]:
        raise NotImplementedError(f"{self.spec.name} has no live fetch in this version.")

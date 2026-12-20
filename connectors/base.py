"""The connector interface: the ONLY way agents, tools and the approval gate see an app.

An app has up to seven parts: logs, metrics, releases, source, database, health and actions. A connector says
which of them it supports (`parts`). Asking for a part it does not have raises NotAvailable, and the tool that
asked returns "not available" so the agent can say what it could not check.
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from connectors.spec import AppSpec

PARTS = ("logs", "metrics", "releases", "source", "database", "health", "actions")
# Which part each read-only tool needs.
TOOL_PART = {"search_logs": "logs", "query_metric": "metrics", "list_releases": "releases",
             "get_release_diff": "releases", "read_source": "source", "get_db_activity": "database",
             "get_service_health": "health"}


class NotAvailable(RuntimeError):
    def __init__(self, part: str) -> None:
        super().__init__(f"not available: this app has no {part} connector")
        self.part = part


@dataclass(frozen=True)
class ActionSpec:
    name: str
    risk: str                 # what it does to people or data, shown next to the Approve button
    undo: str                 # how it is reversed (or that it cannot be)
    reversible: bool


class Reading:
    """A recorded incident, read-only. A connector subclasses this and fills in the parts it supports."""

    def logs(self) -> list[dict[str, Any]]:                       # logs
        raise NotAvailable("logs")

    def metrics(self, name: str) -> dict[str, list[list[float]]]:  # metrics: label -> [[time, value], ...]
        raise NotAvailable("metrics")

    def releases(self) -> list[dict[str, Any]]:                   # releases (with the code change of each)
        raise NotAvailable("releases")

    def source_files(self, service: str) -> list[str]:            # source
        raise NotAvailable("source")

    def source(self, service: str, file: str) -> str:
        raise NotAvailable("source")

    def database(self) -> dict[str, Any]:                         # database: the shaped result of the tool
        raise NotAvailable("database")

    def health(self) -> dict[str, Any]:                           # health
        raise NotAvailable("health")


class Connector:
    """Everything the project needs from one app. Subclass it in connectors/<name>/."""

    parts: frozenset[str] = frozenset()
    actions: tuple[ActionSpec, ...] = ()

    def __init__(self, spec: AppSpec) -> None:
        self.spec = spec

    # ---- reading a recorded incident -------------------------------------------------------------
    def reading(self, folder: Path) -> Reading:
        raise NotImplementedError

    # ---- recording one from the running app ------------------------------------------------------
    def find_incident(self, incident_id: str | None) -> dict[str, Any]:
        raise NotAvailable("health")

    def capture(self, incident: dict[str, Any], folder: Path, start: float, end: float) -> None:
        """Write the files that `reading(folder)` reads."""
        raise NotAvailable("logs")

    # ---- actions ---------------------------------------------------------------------------------
    def action_problems(self, answer: dict[str, Any]) -> list[str]:
        """Checks on an answer that only this app can make (for example a target that must be a number)."""
        return []

    def parameters(self, answer: dict[str, Any], incident_id: str, world: Any) -> dict[str, Any]:
        """Turns an answer into exact parameters, checking each target. Raises ValueError if it cannot."""
        raise NotAvailable("actions")

    def world(self) -> Any:
        raise NotAvailable("actions")

    def unavailable(self) -> list[str]:
        return [p for p in PARTS if p not in self.parts]


class SourceFolder:
    """Safe access to the code copied into a snapshot: only names that are in the list can be opened,
    so no path can lead anywhere else."""

    def __init__(self, root: Path, services: tuple[str, ...], noun: str) -> None:
        self.root, self.services, self.noun = root, services, noun

    def files(self, service: str) -> list[str]:
        if service not in self.services:
            raise PermissionError(f"not a {self.noun}: {service}")
        base = self.root / service
        return sorted(p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file())

    def read(self, service: str, file: str) -> str:
        if file not in self.files(service):
            raise PermissionError(f"not a source file of a {self.noun}: {service}/{file}")
        return (self.root / service / file).read_text(encoding="utf-8", errors="replace")

"""Records everything an investigator may look at, so it can be read again later, unchanged.

The same data feeds live investigations and saved ones: a live investigation simply records first.
What is recorded, and how it is read back, belongs to the app's connector (connectors/<app>/).
"""
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import connectors
from connectors import App, Reading
from tools.project import ROOT

SNAPSHOTS = ROOT / "snapshots"


def iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec="milliseconds")


def epoch(text: str) -> float:
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).timestamp()


def find_incident(incident_id: str | None, app: App | None = None) -> dict[str, Any]:
    return (app or connectors.active()).connector.find_incident(incident_id)


def capture(incident_id: str | None = None, name: str | None = None, app: App | None = None) -> Path:
    """Write snapshots/<incident id>/ from the running app."""
    app = app or connectors.active()
    return record(find_incident(incident_id, app), name, app)


def record(incident: dict[str, Any], name: str | None = None, app: App | None = None) -> Path:
    """Write the snapshot of an incident that may or may not come from the monitor."""
    app = app or connectors.active()
    target = SNAPSHOTS / (name or incident["id"])
    if target.exists():
        return target
    end = datetime.now(timezone.utc).timestamp()
    start = epoch(incident["started_at"]) - app.spec.history_seconds
    temporary = SNAPSHOTS / f".{target.name}"
    shutil.rmtree(temporary, ignore_errors=True)
    temporary.mkdir(parents=True)
    (temporary / "incident.json").write_text(json.dumps(
        {k: incident[k] for k in ("id", "started_at", "alerted_at", "symptoms")}
        | {"captured_at": iso(end), "app": app.name}), encoding="utf-8")
    app.connector.capture(incident, temporary, start, end)
    temporary.replace(target)
    return target


class Snapshot:
    """Read-only view of one recorded incident, through the connector of the app it came from."""

    def __init__(self, folder: Path, app: App | None = None) -> None:
        self.folder = folder.resolve()
        if not (self.folder / "incident.json").exists():
            raise ValueError(f"no snapshot in {folder.name}")
        self.incident: dict[str, Any] = json.loads((self.folder / "incident.json").read_text(encoding="utf-8"))
        # A snapshot made before apps existed has no "app" and is the default app's.
        self.app = app or connectors.load(self.incident.get("app"))
        self.reading: Reading = self.app.connector.reading(self.folder)

    @property
    def logs(self) -> list[dict[str, Any]]:
        return self.reading.logs()

    @property
    def releases(self) -> list[dict[str, Any]]:
        return self.reading.releases()


def load(incident_id: str) -> Snapshot:
    if not incident_id.replace("-", "").isalnum():
        raise ValueError(f"not an incident id: {incident_id!r}")
    return Snapshot(SNAPSHOTS / incident_id)

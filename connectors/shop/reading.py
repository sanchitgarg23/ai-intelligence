"""Reads back a recorded shop incident: the files that capture.py wrote."""
import json
from collections import Counter
from pathlib import Path
from typing import Any

from connectors.base import Reading, SourceFolder
from connectors.spec import AppSpec


class ShopReading(Reading):
    def __init__(self, folder: Path, spec: AppSpec) -> None:
        self.folder = folder
        self._metrics = self._load("metrics.json")
        self._releases = self._load("releases.json")
        self._database = self._load("db_activity.json")
        self._health = self._load("health.json")
        with (folder / "logs.jsonl").open(encoding="utf-8") as handle:
            self._logs = [json.loads(line) for line in handle]
        self._source = SourceFolder(folder / "source", spec.source_services, spec.service_noun)

    def _load(self, name: str) -> Any:
        return json.loads((self.folder / name).read_text(encoding="utf-8"))

    def logs(self) -> list[dict[str, Any]]:
        return self._logs

    def metrics(self, name: str) -> dict[str, list[list[float]]]:
        return self._metrics.get(name, {})

    def releases(self) -> list[dict[str, Any]]:
        return self._releases

    def source_files(self, service: str) -> list[str]:
        return self._source.files(service)

    def source(self, service: str, file: str) -> str:
        return self._source.read(service, file)

    def database(self) -> dict[str, Any]:
        sessions = self._database["sessions"]
        interesting = [s for s in sessions if s["state"] != "idle" or s["blocked_by"]]
        return {"sessions_total": len(sessions),
                "by_state": Counter(s["state"] or "none" for s in sessions),
                "waiting_for_a_lock": sum(s["wait_event_type"] == "Lock" for s in sessions),
                "active_or_blocked": interesting[:12], "table_locks": self._database["table_locks"]}

    def health(self) -> dict[str, Any]:
        return self._health

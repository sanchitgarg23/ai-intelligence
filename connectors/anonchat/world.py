"""The running copy, as the approval gate and the Live view see it."""
import json
import math
from typing import Any

from connectors.anonchat import capture, releases
from connectors.anonchat.paths import compose, lab_dir
from connectors.spec import AppSpec


class World:
    def __init__(self, spec: AppSpec, enabled: tuple[str, ...]) -> None:
        self.spec, self.enabled = spec, enabled

    def incidents(self) -> list[dict[str, Any]]:
        folder = lab_dir(self.spec) / self.spec.locations["incidents"]
        found = [json.loads(p.read_text(encoding="utf-8")) for p in folder.glob("inc-*.json")]
        return sorted(found, key=lambda i: i["alerted_at"], reverse=True)

    def open_incident(self) -> str | None:
        return next((i["id"] for i in self.incidents() if i["status"] == "open"), None)

    def numbers(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        try:
            for number in self.spec.health:
                rows = capture.prometheus(self.spec, "query", {"query": number["query"]})
                value = float(rows[0]["value"][1]) if rows else math.nan
                out[number["key"]] = None if math.isnan(value) else value
        except (OSError, ValueError):
            return {}
        return out

    def running_release(self, service: str) -> str:
        return releases.running(self.spec, service)

    def release_service(self, release_id: str) -> str | None:
        return next((r["service"] for r in releases.all_releases(self.spec) if r["release_id"] == release_id), None)

    def earlier_release(self, service: str) -> str:
        return releases.earlier(self.spec, service)["release_id"]

    def _allowed(self, action: str) -> None:
        if action not in self.enabled:
            raise ValueError(f"{action} is suggest-only here: it has not been shown to work and be reversible")

    def execute(self, action: str, params: dict[str, Any]) -> None:
        self._allowed(action)
        if action == "rollback_release":
            releases.put_back(self.spec, params["service"], params["back_to"])
        else:
            compose(self.spec, "restart", params["service"])

    def reverse(self, action: str, params: dict[str, Any]) -> None:
        self._allowed(action)
        if action != "rollback_release":
            raise ValueError(f"{action} cannot be reversed")
        releases.put_back(self.spec, params["service"], params["undo_release"])

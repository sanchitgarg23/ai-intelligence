"""The connector for the second app. It has no database part: its only store is redis, which the database
tool (sessions, locks, transactions) does not describe. Agents are told to say they could not check it."""
from pathlib import Path
from typing import Any

from connectors.anonchat import capture, releases
from connectors.anonchat.world import World
from connectors.base import PARTS, ActionSpec, Reading
from connectors.base import Connector as BaseConnector

ACTIONS = (
    ActionSpec("rollback_release", "The service restarts; users who are waiting or chatting are disconnected.",
               "Put the newer release back (the Reverse button).", True),
    ActionSpec("restart_service", "Users are disconnected. Restarting the data store also forgets bans and blocks.",
               "A restart cannot be reversed.", False),
)
# Read-only by default: an action is listed here only after tests/anonchat shows it works and can be undone.
# A restart cannot be undone, so it stays suggest-only.
ENABLED: tuple[str, ...] = ("rollback_release",)


class Connector(BaseConnector):
    parts = frozenset(PARTS) - {"database"}
    actions = ACTIONS

    def reading(self, folder: Path) -> Reading:
        from connectors.anonchat.reading import AnonchatReading
        return AnonchatReading(folder, self.spec)

    def find_incident(self, incident_id: str | None) -> dict[str, Any]:
        for incident in self.world().incidents():
            if incident["id"] == incident_id or (incident_id is None and incident["status"] == "open"):
                return incident
        raise ValueError(f"{self.spec.title} has no incident {incident_id or 'that is open'}")

    def capture(self, incident: dict[str, Any], folder: Path, start: float, end: float) -> None:
        from investigation.snapshot import iso
        capture.capture(self.spec, folder, start, end, iso(start).replace("+00:00", "Z"))

    def parameters(self, answer: dict[str, Any], incident_id: str, world: Any) -> dict[str, Any]:
        action = answer["proposed_action"]
        target = str(answer.get("action_target") or "").strip()
        service = answer.get("affected_service", "")
        if action == "rollback_release":
            owner = world.release_service(target) if target.startswith("rel-") else None
            name = owner or (target if target in releases.FOLDERS else service)
            if name not in releases.FOLDERS:
                raise ValueError(f"there is no service to roll back ({target or service})")
            running = world.running_release(name)
            if owner and target != running:
                raise ValueError(f"{target} is not the release {name} is running now ({running})")
            return {"service": name, "undo_release": running, "back_to": world.earlier_release(name)}
        if action == "restart_service":
            name = target or service
            if name not in self.spec.components:
                raise ValueError(f"{name!r} is not a service that can be restarted")
            return {"service": name}
        raise ValueError("there is nothing to run" if action == "none" else f"unknown action {action!r}")

    def world(self) -> World:
        return World(self.spec, ENABLED)

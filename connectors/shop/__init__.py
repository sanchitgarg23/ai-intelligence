"""The shop connector: the first app. It supports all seven parts."""
from pathlib import Path
from typing import Any

from connectors.base import PARTS, ActionSpec
from connectors.base import Connector as BaseConnector
from connectors.base import Reading
from connectors.shop import capture, proposals
from connectors.shop.reading import ShopReading
from connectors.spec import AppSpec
from tools import stack

# What each repair does to people or data, and how to undo it.
ACTIONS = (
    ActionSpec("rollback_release", "The service restarts and loses whatever the newer code added.",
               "Put the newer release back (the Reverse button).", True),
    ActionSpec("restart_service", "The service is unavailable for a few seconds.",
               "A restart cannot be reversed.", False),
    ActionSpec("enable_rate_limit", "Some customers get 'too many requests' and must try again.",
               "Remove the limit (the Reverse button).", True),
    ActionSpec("end_db_session", "Whatever that session had not saved is thrown away.",
               "This cannot be reversed.", False),
    ActionSpec("switch_payment_provider", "Payments go through the other company.",
               "Switch back (the Reverse button).", True),
    ActionSpec("quarantine_record", "The product disappears from the shop until it is repaired.",
               "Release the product (the Reverse button).", True),
)


class Connector(BaseConnector):
    parts = frozenset(PARTS)
    actions = ACTIONS

    def __init__(self, spec: AppSpec) -> None:
        super().__init__(spec)

    def reading(self, folder: Path) -> Reading:
        return ShopReading(folder, self.spec)

    def find_incident(self, incident_id: str | None) -> dict[str, Any]:
        incidents = stack.status()["incidents"]
        for incident in incidents:
            if incident["id"] == incident_id or (incident_id is None and incident["status"] == "open"):
                return incident
        raise ValueError(f"the running shop has no incident {incident_id or 'that is open'}")

    def capture(self, incident: dict[str, Any], folder: Path, start: float, end: float) -> None:
        capture.capture(self.spec, folder, start, end)

    def action_problems(self, answer: dict[str, Any]) -> list[str]:
        if answer.get("proposed_action") == "quarantine_record" \
                and not str(answer.get("action_target") or "").isdigit():
            return ["quarantine_record needs action_target: the product id (a number)"]
        return []

    def parameters(self, answer: dict[str, Any], incident_id: str, world: Any) -> dict[str, Any]:
        return proposals.parameters(answer, incident_id, world)

    def world(self) -> Any:
        from connectors.shop.world import Shop
        return Shop()

"""The running shop, as the gate sees it."""
import json
from typing import Any

from connectors.shop import actions
from investigation import snapshot
from tools import stack


class Shop:
    def open_incident(self) -> str | None:
        return next((i["id"] for i in stack.status()["incidents"] if i["status"] == "open"), None)

    def numbers(self) -> dict[str, Any]:
        try:
            return stack.status()["numbers"] or {}
        except (OSError, ValueError):
            return {}

    def running_release(self, service: str) -> str:
        return stack.LOG.of_service(service)[-1]["release_id"]

    def release_service(self, release_id: str) -> str | None:
        return next((r["service"] for r in stack.LOG.all() if r["release_id"] == release_id), None)

    def earlier_release(self, service: str) -> str:
        return stack.LOG.rollback_target(service)["release_id"]

    def stuck_sessions(self) -> list[int]:
        found = stack.psql("SELECT pid FROM pg_stat_activity WHERE state = 'idle in transaction' "
                           "AND xact_start < now() - interval '10 seconds' ORDER BY pid")
        return [int(line) for line in found.split()]

    def product_exists(self, product_id: int) -> bool:
        return stack.psql(f"SELECT count(*) FROM products WHERE id = {int(product_id)}") == "1"

    def payment_provider(self) -> str:
        path = stack.DATA / "state" / "controls.json"
        controls = json.loads(path.read_text()) if path.exists() else {}
        return controls.get("payment_provider", "primary")

    def normal_rate(self, incident_id: str) -> float:
        recorded = snapshot.load(incident_id)
        began = snapshot.epoch(recorded.incident["started_at"])
        points = recorded.reading.metrics("checkouts_per_second").get("all", [])
        before = [v for t, v in points if began - 180 <= t <= began - 30]
        if not before:
            raise ValueError("there is no record of the normal traffic")
        return sum(before) / len(before)

    def execute(self, action: str, params: dict[str, Any]) -> None:
        if action == "rollback_release":
            actions.rollback_release(params["service"])
        elif action == "switch_payment_provider":
            actions.switch_payment_provider(params["provider"])
        else:
            getattr(actions, action)(**params)

    def reverse(self, action: str, params: dict[str, Any]) -> None:
        if action == "rollback_release":
            actions.restore_release(params["service"], params["undo_release"])
        elif action == "enable_rate_limit":
            actions.remove_rate_limit()
        elif action == "switch_payment_provider":
            actions.switch_payment_provider(params["from_provider"])
        elif action == "quarantine_record":
            actions.release_record(params["product_id"])
        else:
            raise ValueError(f"{action} cannot be reversed")

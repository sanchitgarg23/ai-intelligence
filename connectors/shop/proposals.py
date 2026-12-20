"""Turns the AI's words into exact action parameters, checking that each target exists."""
from typing import Any

from tools.releases import SERVICES


def parameters(answer: dict[str, Any], incident_id: str, world: Any) -> dict[str, Any]:
    action = answer["proposed_action"]
    target = str(answer.get("action_target") or "").strip()
    service = answer.get("affected_service", "")
    if action == "rollback_release":
        release_service = world.release_service(target) if target.startswith("rel-") else None
        name = release_service or (target if target in SERVICES else service)
        if name not in SERVICES:
            raise ValueError(f"there is no shop service to roll back ({target or service})")
        running = world.running_release(name)
        if release_service and target != running:
            raise ValueError(f"{target} is not the release {name} is running now ({running})")
        return {"service": name, "undo_release": running, "back_to": world.earlier_release(name)}
    if action == "restart_service":
        name = target or service
        if name not in (*SERVICES, "redis"):
            raise ValueError(f"{name!r} is not a service that can be restarted")
        return {"service": name}
    if action == "enable_rate_limit":
        # Code chooses the limit: three times the normal traffic measured before the trouble.
        return {"per_second": max(1, round(3 * world.normal_rate(incident_id)))}
    if action == "end_db_session":
        if not (pids := world.stuck_sessions()):
            raise ValueError("no database session is holding a transaction open")
        return {"pids": pids}
    if action == "switch_payment_provider":
        current = world.payment_provider()
        return {"provider": "backup" if current == "primary" else "primary", "from_provider": current}
    if action == "quarantine_record":
        if not target.isdigit() or not world.product_exists(int(target)):
            raise ValueError(f"there is no product {target!r}")
        return {"product_id": int(target)}
    raise ValueError("there is nothing to run" if action == "none" else f"unknown action {action!r}")

"""The repair actions of the shop. People run them only through recovery/gate.py, after approval."""
from typing import Any

from tools import deploy as deploy_tool
from tools import stack

RESTARTABLE = ("shop", "inventory", "payments", "redis")


def _change_controls(**changes: Any) -> None:
    path = stack.DATA / "state" / "controls.json"
    current = stack.json.loads(path.read_text()) if path.exists() else {}
    stack.write_json(path, current | changes)


def rollback_release(service: str) -> None:
    deploy_tool.rollback(stack.REPO, stack.LOG, service, lambda name: stack.restart(name, quiet=True))


def restore_release(service: str, release_id: str) -> None:
    """Put a release that was rolled back into service again."""
    deploy_tool.rollback(stack.REPO, stack.LOG, service, lambda name: stack.restart(name, quiet=True), release_id)


def restart_service(service: str) -> None:
    if service not in RESTARTABLE:
        raise ValueError(f"cannot restart {service!r}; choose one of {', '.join(RESTARTABLE)}")
    stack.restart(service, quiet=True)


def enable_rate_limit(per_second: float) -> None:
    if per_second <= 0:
        raise ValueError("the rate limit must be above zero")
    _change_controls(rate_limit_per_second=per_second)


def switch_payment_provider(provider: str) -> None:
    if provider not in ("primary", "backup"):
        raise ValueError(f"unknown provider {provider!r}")
    _change_controls(payment_provider=provider)


def remove_rate_limit() -> None:
    _change_controls(rate_limit_per_second=None)


def end_db_session(pids: list[int] | None = None) -> None:
    """End sessions that hold a transaction open while doing nothing (only `pids`, if given)."""
    if pids is not None:
        for pid in pids:
            stack.psql(f"SELECT pg_terminate_backend({int(pid)})")
        return
    stack.psql("SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
               "WHERE state = 'idle in transaction' AND xact_start < now() - interval '10 seconds'")


def quarantine_record(product_id: int) -> None:
    stack.psql(f"UPDATE products SET quarantined = TRUE WHERE id = {int(product_id)}")


def release_record(product_id: int) -> None:
    stack.psql(f"UPDATE products SET quarantined = FALSE WHERE id = {int(product_id)}")

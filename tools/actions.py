"""The repair actions of the shop. Phase 5 will put human approval in front of them."""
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


def end_db_session() -> None:
    """End sessions that hold a transaction open while doing nothing."""
    stack.psql("SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
               "WHERE state = 'idle in transaction' AND xact_start < now() - interval '10 seconds'")


def quarantine_record(product_id: int) -> None:
    stack.psql(f"UPDATE products SET quarantined = TRUE WHERE id = {int(product_id)}")

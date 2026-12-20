"""The ten faults. Each really breaks the running shop; none writes fake logs or numbers.

Keep this folder away from the agents: it contains the answers.
"""
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from lab import patches
from tools import deploy as deploy_tool
from tools import stack

Params = dict[str, Any]


@dataclass(frozen=True)
class Fault:
    id: str
    cause: str                      # the true answer, in words
    affected_service: str
    fix_action: str                 # a name in connectors/shop/actions.py
    release: patches.Patch | None = None
    inject: Callable[[Params], None] | None = None
    draw: Callable[[random.Random], Params] = lambda rng: {}

    @property
    def from_release(self) -> bool:
        return self.release is not None

    def start(self, params: Params) -> str | None:
        """Break the shop. Returns the release id if the fault came with a release."""
        if self.release:
            self.release.apply(stack.REPO)
            [made] = deploy_tool.deploy(stack.REPO, stack.LOG, self.release.message,
                                        lambda s: stack.restart(s, quiet=True), self.release.service)
            return made["release_id"]
        assert self.inject
        self.inject(params)
        return None

    def fix_parameters(self, params: Params) -> Params:
        if self.from_release:
            assert self.release
            return {"service": self.release.service}
        return {
            "enable_rate_limit": {"per_second": 20},
            "restart_service": {"service": "redis"},
            "end_db_session": {},
            "switch_payment_provider": {"provider": "backup"},
            "quarantine_record": {"product_id": params.get("product_id")},
        }[self.fix_action]


def _set_conditions(component: str, **changes: Any) -> None:
    path = stack.RUNTIME / f"{component}.json"
    current = stack.json.loads(path.read_text()) if path.exists() else {}
    stack.write_json(path, current | changes)


def _traffic_spike(params: Params) -> None:
    _set_conditions("loadgen", rps=params["rps"])


def _stop_cache(params: Params) -> None:
    stack.compose("stop", "--timeout", "1", "redis", quiet=True)


def _open_transaction(params: Params) -> None:
    # Someone edits stock by hand, never commits, and leaves the session open.
    script = "(echo 'BEGIN; UPDATE stock SET quantity = quantity;'; sleep 3600) | psql -U shop -d shop"
    stack.compose("exec", "-d", "postgres", "sh", "-c", script, quiet=True)


def _sick_provider(params: Params) -> None:
    _set_conditions("provider-primary", latency_seconds=params["latency_seconds"], error_rate=params["error_rate"])


def _bad_record(params: Params) -> None:
    stack.psql(f"UPDATE stock SET packaging = '{{\"units_per_pack\": ' WHERE product_id = {int(params['product_id'])}")


FAULTS: dict[str, Fault] = {f.id: f for f in (
    Fault("F01", "The payments release keeps database connections and never returns them to the pool",
          "payments", "rollback_release", release=patches.KEEP_CONNECTIONS),
    Fault("F02", "The shop release runs one slow rating query per product on every request",
          "shop", "rollback_release", release=patches.QUERY_PER_PRODUCT),
    Fault("F03", "The payments release sets the provider timeout far too low",
          "payments", "rollback_release", release=patches.SHORT_TIMEOUT),
    Fault("F04", "The shop release points to a wrong address for inventory",
          "shop", "rollback_release", release=patches.WRONG_ADDRESS),
    Fault("F05", "The inventory release keeps every request in memory until the service is killed",
          "inventory", "rollback_release", release=patches.GROWING_MEMORY),
    Fault("F06", "A real traffic spike of about ten times normal overloads stock reservation",
          "inventory", "enable_rate_limit", inject=_traffic_spike,
          draw=lambda rng: {"rps": round(rng.uniform(48, 55), 1)}),
    Fault("F07", "Redis is down, so the shop reads the slow product list from the database every time",
          "redis", "restart_service", inject=_stop_cache),
    Fault("F08", "A forgotten open database transaction holds locks on the stock table",
          "inventory", "end_db_session", inject=_open_transaction),
    Fault("F09", "The primary payment provider is slow and returns errors",
          "provider-primary", "switch_payment_provider", inject=_sick_provider,
          draw=lambda rng: {"latency_seconds": [1.5, 3.5], "error_rate": round(rng.uniform(0.35, 0.5), 2)}),
    Fault("F10", "One product has a damaged stock record, so reservations that include it fail",
          "inventory", "quarantine_record", inject=_bad_record,
          draw=lambda rng: {"product_id": rng.choice([1, 2, 3])}),
)}

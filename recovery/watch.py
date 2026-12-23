"""Only these rules decide "recovered": real numbers, never an AI."""
import time
from collections.abc import Callable
from typing import Any

import connectors
from connectors import AppSpec

_DEFAULT = connectors.load()           # the default app's limits, also quoted in the generated documents
_LIMITS = {n["key"]: n.get("recovered", {}) for n in _DEFAULT.spec.health}
MIN_SUCCESS = _LIMITS["success"]["above"]
MAX_P95_SECONDS = _LIMITS["p95"]["below"]
HOLD_SECONDS = float(_DEFAULT.spec.recovery["hold_seconds"])
TIMEOUT_SECONDS = float(_DEFAULT.spec.recovery["timeout_seconds"])


def ruled(spec: AppSpec | None = None) -> list[dict[str, Any]]:
    """The health numbers that decide recovery, from the app's app.yaml."""
    return [n for n in (spec or connectors.active().spec).health if n.get("recovered")]


def is_good(numbers: dict[str, Any], spec: AppSpec | None = None) -> bool:
    for number in ruled(spec):
        value = numbers.get(number["key"])
        for side, limit in number["recovered"].items():
            if value is None or not (value > limit if side == "above" else value < limit):
                return False
    return bool(ruled(spec))


def watch(read: Callable[[], dict[str, Any]], clock: Callable[[], float] = time.time,
          sleep: Callable[[float], None] = time.sleep, update: Callable[[dict[str, Any]], None] = lambda _: None,
          hold: float | None = None, timeout: float | None = None) -> dict[str, Any]:
    """Recovery must begin within `timeout` and then last `hold` seconds."""
    spec = connectors.active().spec
    hold = float(spec.recovery["hold_seconds"]) if hold is None else hold
    timeout = float(spec.recovery["timeout_seconds"]) if timeout is None else timeout
    started, good_since = clock(), None
    accepted = limited = 0.0
    last = started
    while True:
        numbers, now = read(), clock()
        accepted += max(0.0, (numbers.get("traffic") or 0) - (numbers.get("limited") or 0)) * (now - last)
        limited += (numbers.get("limited") or 0) * (now - last)
        last = now
        good_since = (good_since if good_since is not None else now) if is_good(numbers, spec) else None
        report = {"seconds": round(now - started), **{n["key"]: numbers.get(n["key"]) for n in ruled(spec)},
                  "good_for": round(now - good_since) if good_since is not None else 0,
                  "accepted": round(accepted), "limited": round(limited)}
        update(report)
        if good_since is not None and now - good_since >= hold:
            return report | {"recovered": True}
        if now - started >= timeout and (good_since is None or good_since - started > timeout - hold):
            return report | {"recovered": False}
        sleep(2)

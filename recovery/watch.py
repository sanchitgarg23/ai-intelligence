"""Only these rules decide "recovered": real numbers, never an AI."""
import time
from collections.abc import Callable
from typing import Any

MIN_SUCCESS = 0.99
MAX_P95_SECONDS = 2.0      # the alert limit
HOLD_SECONDS = 60.0        # healthy without a break for this long
TIMEOUT_SECONDS = 180.0


def is_good(numbers: dict[str, Any]) -> bool:
    success, p95 = numbers.get("success"), numbers.get("p95")
    return success is not None and p95 is not None and success > MIN_SUCCESS and p95 < MAX_P95_SECONDS


def watch(read: Callable[[], dict[str, Any]], clock: Callable[[], float] = time.time,
          sleep: Callable[[float], None] = time.sleep, update: Callable[[dict[str, Any]], None] = lambda _: None,
          hold: float = HOLD_SECONDS, timeout: float = TIMEOUT_SECONDS) -> dict[str, Any]:
    """Recovery must begin within `timeout` and then last `hold` seconds."""
    started, good_since = clock(), None
    accepted = limited = 0.0
    last = started
    while True:
        numbers, now = read(), clock()
        accepted += max(0.0, (numbers.get("traffic") or 0) - (numbers.get("limited") or 0)) * (now - last)
        limited += (numbers.get("limited") or 0) * (now - last)
        last = now
        good_since = (good_since if good_since is not None else now) if is_good(numbers) else None
        report = {"seconds": round(now - started), "success": numbers.get("success"), "p95": numbers.get("p95"),
                  "good_for": round(now - good_since) if good_since is not None else 0,
                  "accepted": round(accepted), "limited": round(limited)}
        update(report)
        if good_since is not None and now - good_since >= hold:
            return report | {"recovered": True}
        if now - started >= timeout and (good_since is None or good_since - started > timeout - hold):
            return report | {"recovered": False}
        sleep(2)

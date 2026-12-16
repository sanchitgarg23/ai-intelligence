"""Reads the shop's real numbers to see whether it is healthy, broken or recovered."""
import time
import urllib.error
from typing import Any

from tools import stack


def numbers() -> dict[str, Any]:
    try:
        return stack.status()["numbers"] or {}
    except (urllib.error.URLError, OSError, ValueError):
        return {}


def is_healthy(n: dict[str, Any]) -> bool:
    return n.get("success") is not None and n.get("p95") is not None and n["success"] >= 0.99 and n["p95"] < 2.0


def wait_healthy_for(seconds: float, timeout: float) -> bool:
    """True once the shop has been healthy without a break for `seconds`."""
    deadline, since = time.time() + timeout, None
    while time.time() < deadline:
        if is_healthy(numbers()):
            since = since or time.time()
            if time.time() - since >= seconds:
                return True
        else:
            since = None
        time.sleep(2)
    return False


def open_incident() -> dict[str, Any] | None:
    try:
        incidents = stack.status()["incidents"]
    except (urllib.error.URLError, OSError, ValueError):
        return None
    return next((i for i in incidents if i["status"] == "open"), None)


def wait_for_incident(timeout: float) -> dict[str, Any] | None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if found := open_incident():
            return found
        time.sleep(2)
    return None

"""Decides when to open an incident. Plain rules, no AI.

The incident text states only the symptom (what is wrong), never a cause.
"""
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

MIN_SUCCESS = 0.90
MAX_P95_SECONDS = 2.0
HOLD_SECONDS = 30.0   # must stay bad this long before we alert
CLEAR_SECONDS = 30.0  # must stay good this long before we close

Incident = dict[str, Any]


def symptoms(success: float | None, p95: float | None) -> list[str]:
    found = []
    if success is not None and success < MIN_SUCCESS:
        found.append(f"Checkout success rate is {success:.1%} (limit {MIN_SUCCESS:.0%})")
    if p95 is not None and p95 > MAX_P95_SECONDS:
        found.append(f"95th percentile checkout time is {p95:.1f}s (limit {MAX_P95_SECONDS:.0f}s)")
    return found


def iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec="seconds")


@dataclass
class Alerter:
    open_incident: Incident | None = None
    bad_since: float | None = field(default=None, init=False)
    good_since: float | None = field(default=None, init=False)

    def observe(self, now: float, success: float | None, p95: float | None) -> Incident | None:
        """Feed one measurement. Returns the incident if it was just opened or resolved."""
        if success is None and p95 is None:  # no data is neither good nor bad
            self.bad_since = self.good_since = None
            return None
        found = symptoms(success, p95)
        if found:
            self.good_since = None
            if self.bad_since is None:
                self.bad_since = now
            if self.open_incident is None and now - self.bad_since >= HOLD_SECONDS:
                self.open_incident = {
                    "id": f"inc-{secrets.token_hex(4)}",
                    "status": "open",
                    "started_at": iso(self.bad_since),
                    "alerted_at": iso(now),
                    "resolved_at": None,
                    "symptoms": found,
                }
                return self.open_incident
            return None
        self.bad_since = None
        if self.open_incident is None:
            return None
        if self.good_since is None:
            self.good_since = now
        if now - self.good_since >= CLEAR_SECONDS:
            closed = self.open_incident | {"status": "resolved", "resolved_at": iso(now)}
            self.open_incident = None
            self.good_since = None
            return closed
        return None

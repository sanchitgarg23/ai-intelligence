"""Decides when to open an incident. Plain rules, no AI.

The incident text states only the symptom (what is wrong), never a cause.
"""
import os
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

Incident = dict[str, Any]


def load_rules(path: Path | None = None) -> dict[str, Any]:
    """The health numbers and limits of the app, from its app.yaml (HEALTH_FILE inside the container)."""
    default = Path(__file__).resolve().parents[2] / "apps" / "shop" / "app.yaml"
    return yaml.safe_load((path or Path(os.environ.get("HEALTH_FILE") or default)).read_text(encoding="utf-8"))


def show(format: str, value: float, limit: bool = False) -> str:
    if format == "percent":
        return f"{value:.0%}" if limit else f"{value:.1%}"
    if format == "seconds":
        return f"{value:g}s" if limit else f"{value:.1f}s"
    return f"{value:g}/s" if limit else f"{value:.1f}/s"


def symptoms(values: dict[str, float | None], health: list[dict[str, Any]]) -> list[str]:
    found = []
    for number in health:
        value, rule = values.get(number["key"]), number.get("alert") or {}
        for side, limit in rule.items():
            if value is not None and (value < limit if side == "below" else value > limit):
                found.append(number["symptom"].format(value=show(number["format"], value),
                                                      limit=show(number["format"], limit, True)))
    return found


def iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec="seconds")


@dataclass
class Alerter:
    open_incident: Incident | None = None
    rules: dict[str, Any] = field(default_factory=load_rules)
    bad_since: float | None = field(default=None, init=False)
    good_since: float | None = field(default=None, init=False)

    def observe(self, now: float, *ordered: float | None, **named: float | None) -> Incident | None:
        """Feed one measurement: the app's alerting numbers, in app.yaml order or by key.
        Returns the incident if it was just opened or resolved."""
        watched = [n for n in self.rules["health"] if n.get("alert")]
        values = dict(zip((n["key"] for n in watched), ordered)) | named
        if all(values.get(n["key"]) is None for n in watched):  # no data is neither good nor bad
            self.bad_since = self.good_since = None
            return None
        found = symptoms(values, watched)
        if found:
            self.good_since = None
            if self.bad_since is None:
                self.bad_since = now
            if self.open_incident is None and now - self.bad_since >= self.rules["alert"]["hold_seconds"]:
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
        if now - self.good_since >= self.rules["alert"]["clear_seconds"]:
            closed = self.open_incident | {"status": "resolved", "resolved_at": iso(now)}
            self.open_incident = None
            self.good_since = None
            return closed
        return None

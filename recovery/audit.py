"""An append-only record of who proposed, approved and ran what.

Each line carries the fingerprint of the line before it, so editing or deleting a line shows up.
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _fingerprint(entry: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest()


class Audit:
    def __init__(self, path: Path) -> None:
        self.path = path

    def entries(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def add(self, event: str, incident: str, who: str, **details: Any) -> None:
        previous = self.entries()
        entry = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event,
                 "incident": incident, "who": who, **details,
                 "previous": previous[-1]["fingerprint"] if previous else ""}
        entry["fingerprint"] = _fingerprint(entry)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")

    def intact(self) -> bool:
        previous = ""
        for entry in self.entries():
            rest = {k: v for k, v in entry.items() if k != "fingerprint"}
            if entry.get("previous") != previous or entry.get("fingerprint") != _fingerprint(rest):
                return False
            previous = entry["fingerprint"]
        return True

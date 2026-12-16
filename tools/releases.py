"""The release history: what was deployed, when, and what changed."""
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SERVICES = ("inventory", "payments", "shop")

Release = dict[str, Any]


class ReleaseLog:
    """releases.jsonl keeps the history; state/release-<service> tells a service what it is running."""

    def __init__(self, data_dir: Path) -> None:
        self.file = data_dir / "releases.jsonl"
        self.state = data_dir / "state"

    def all(self) -> list[Release]:
        if not self.file.exists():
            return []
        return [json.loads(line) for line in self.file.read_text(encoding="utf-8").splitlines() if line.strip()]

    def clear(self) -> None:
        self.file.unlink(missing_ok=True)

    def record(self, service: str, message: str, commit: str, diff: str, kind: str,
               content_of: str | None = None) -> Release:
        release_id = f"rel-{len(self.all()) + 1:04d}"
        release: Release = {
            "release_id": release_id,
            "service": service,
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "message": message,
            "commit": commit,
            "kind": kind,
            # which release's code is now running (differs from release_id after a rollback)
            "content_of": content_of or release_id,
            "diff": diff,
        }
        self.state.mkdir(parents=True, exist_ok=True)
        with self.file.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(release) + "\n")
        (self.state / f"release-{service}").write_text(release_id, encoding="utf-8")
        return release

    def of_service(self, service: str) -> list[Release]:
        return [r for r in self.all() if r["service"] == service]

    def rollback_target(self, service: str, to: str | None = None) -> Release:
        """The release to go back to: `to`, or the one before the code that is running now."""
        history = self.of_service(service)
        if not history:
            raise ValueError(f"{service} has no releases")
        if to:
            for release in history:
                if release["release_id"] == to:
                    return release
            raise ValueError(f"{to} is not a release of {service}")
        running = history[-1]["content_of"]
        deploys = [r for r in history if r["kind"] == "deploy"]
        position = next(i for i, r in enumerate(deploys) if r["release_id"] == running)
        if position == 0:
            raise ValueError(f"{service} is already on its first release")
        return deploys[position - 1]

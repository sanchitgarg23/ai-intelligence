"""Releases of the copy: a git commit, a restart of the service, and one line in the release log.

The service code is mounted into its container, so a release or a rollback needs no image build and no network."""
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from connectors.anonchat.paths import compose, lab_dir, run
from connectors.spec import AppSpec

FOLDERS = {"chat-server": "server", "face-check": "server/gender-service"}
FILES = {"chat-server": ("index.js", "telemetry.js", "package.json"),
         "face-check": ("main.py", "telemetry.py", "requirements.txt")}


def log_file(spec: AppSpec) -> Path:
    return lab_dir(spec) / spec.locations["releases"]


def all_releases(spec: AppSpec) -> list[dict[str, Any]]:
    path = log_file(spec)
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x] if path.exists() else []


def of_service(spec: AppSpec, service: str) -> list[dict[str, Any]]:
    return [r for r in all_releases(spec) if r["service"] == service]


def paths(service: str) -> list[str]:
    return [f"{FOLDERS[service]}/{name}" for name in FILES[service]]


def record(spec: AppSpec, service: str, message: str, kind: str, diff: str) -> dict[str, Any]:
    entry = {"release_id": f"rel-{len(all_releases(spec)) + 1:04d}", "service": service,
             "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "kind": kind,
             "message": message, "diff": diff, "commit": run(spec, "git", "rev-parse", "HEAD")}
    log_file(spec).parent.mkdir(parents=True, exist_ok=True)
    with log_file(spec).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")
    return entry


def commit(spec: AppSpec, service: str, message: str, kind: str = "deploy") -> dict[str, Any]:
    """Release whatever is changed in the service's files now."""
    run(spec, "git", "add", "--", *paths(service))
    diff = run(spec, "git", "diff", "--cached", "--", *paths(service))
    run(spec, "git", "-c", "user.name=release", "-c", "user.email=release@localhost", "commit", "-q", "-m", message)
    compose(spec, "restart", service)
    return record(spec, service, message, kind, diff)


def running(spec: AppSpec, service: str) -> str:
    return of_service(spec, service)[-1]["release_id"]


def earlier(spec: AppSpec, service: str) -> dict[str, Any]:
    """The newest release of the service whose code differs from what runs now."""
    history = of_service(spec, service)
    now = history[-1]
    for release in reversed(history[:-1]):
        if run(spec, "git", "diff", release["commit"], now["commit"], "--", *paths(service)):
            return release
    raise ValueError(f"there is no earlier release of {service}")


def put_back(spec: AppSpec, service: str, release_id: str) -> dict[str, Any]:
    target = next((r for r in of_service(spec, service) if r["release_id"] == release_id), None)
    if target is None:
        raise ValueError(f"{release_id} is not a release of {service}")
    run(spec, "git", "checkout", target["commit"], "--", *paths(service))
    return commit(spec, service, f"Roll back to {release_id}", "rollback")

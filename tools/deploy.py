"""Deploy and roll back: commit in shop-repo, record the release, restart only that service."""
from collections.abc import Callable
from pathlib import Path

from tools.releases import SERVICES, Release, ReleaseLog
from tools.shoprepo import git

Restart = Callable[[str], None]


def changed_services(repo: Path) -> list[str]:
    status = git(repo, "status", "--porcelain", "--untracked-files=all")
    paths = [line[3:].split(" -> ")[-1].strip('"') for line in status.splitlines()]
    outside = sorted(p for p in paths if p.split("/")[0] not in SERVICES)
    if outside:
        raise ValueError(f"these changes are not inside a service folder: {', '.join(outside)}")
    return sorted({p.split("/")[0] for p in paths})


def commit_and_record(repo: Path, log: ReleaseLog, service: str, message: str, kind: str,
                      content_of: str | None = None) -> Release:
    git(repo, "add", "-A", "--", service)
    diff = git(repo, "diff", "--cached", "--", service)
    git(repo, "commit", "--quiet", "-m", message, "--", service)
    commit = git(repo, "rev-parse", "HEAD").strip()
    return log.record(service, message, commit, diff, kind, content_of)


def deploy(repo: Path, log: ReleaseLog, message: str, restart: Restart,
           service: str | None = None) -> list[Release]:
    changed = changed_services(repo)
    if service:
        changed = [s for s in changed if s == service]
    if not changed:
        raise ValueError("nothing to deploy: no changes in shop-repo" + (f"/{service}" if service else ""))
    releases = []
    for name in changed:
        releases.append(commit_and_record(repo, log, name, message, "deploy"))
        restart(name)
    return releases


def rollback(repo: Path, log: ReleaseLog, service: str, restart: Restart, to: str | None = None) -> Release:
    if service not in SERVICES:
        raise ValueError(f"unknown service {service!r}; choose one of {', '.join(SERVICES)}")
    if git(repo, "status", "--porcelain", "--", service).strip():
        raise ValueError(f"shop-repo/{service} has uncommitted changes; deploy or discard them first")
    target = log.rollback_target(service, to)
    # Make the folder exactly as it was then (including removing files added since).
    git(repo, "rm", "--quiet", "-r", "--", service)
    git(repo, "checkout", target["commit"], "--", service)
    if not git(repo, "status", "--porcelain", "--", service).strip():
        raise ValueError(f"{service} already runs the same code as {target['release_id']}")
    release = commit_and_record(repo, log, service, f"Roll back {service} to {target['release_id']}",
                                "rollback", content_of=target["content_of"])
    restart(service)
    return release

"""Builds shop-repo/, the separate Git repository that holds the shop's releasable code."""
import os
import shutil
import stat
import subprocess
from collections.abc import Callable
from pathlib import Path

from tools.releases import SERVICES, ReleaseLog

# Fixed author and date, so a rebuilt repository is identical every time (same commit hashes).
TEMPLATE_DATE = "2026-01-05T09:00:00+00:00"


def git(repo: Path, *args: str, date: str | None = None) -> str:
    env = os.environ.copy()
    if date:
        env |= {"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
    command = ["git", "-c", "user.name=Shop Dev", "-c", "user.email=dev@shop.example",
               "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false",
               "-c", f"core.hooksPath={os.devnull}", *args]
    done = subprocess.run(command, cwd=repo, env=env, capture_output=True, text=True, encoding="utf-8")
    if done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {done.stderr.strip() or done.stdout.strip()}")
    return done.stdout


def remove_tree(path: Path) -> None:
    def make_writable(function: Callable[[str], None], name: str, _: object) -> None:
        os.chmod(name, stat.S_IWRITE)  # Git marks its files read-only, which blocks Windows
        function(name)

    if path.exists():
        shutil.rmtree(path, onexc=make_writable)


def rebuild(template: Path, repo: Path, log: ReleaseLog) -> None:
    """Replace shop-repo with a clean copy of the template: one first release per service."""
    remove_tree(repo)
    shutil.copytree(template, repo, ignore=shutil.ignore_patterns("__pycache__"))
    git(repo, "init", "--quiet", "--initial-branch=main")
    log.clear()
    for service in SERVICES:
        git(repo, "add", "--", service)
        git(repo, "commit", "--quiet", "-m", f"Initial version of {service} service", date=TEMPLATE_DATE)
        log.record(service, f"Initial version of {service} service", git(repo, "rev-parse", "HEAD").strip(),
                   diff="", kind="deploy")

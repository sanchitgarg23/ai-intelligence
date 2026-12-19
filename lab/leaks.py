"""Searches everything an investigator can see for words that would give an answer away."""
import json
import re
import urllib.request
from collections.abc import Iterable
from pathlib import Path

from lab.faults import FAULTS
from tools import stack
from tools.shoprepo import git

GIVEAWAY = re.compile(r"\bF(0[1-9]|10)\b|(?i:\b(fault\w*|inject\w*|chaos|sabotag\w*|lab|broken|corrupt\w*|leak\w*|spike)\b)")
SKIP_FOLDERS = {"lab", ".git", ".venv", "data", "shop-repo", "__pycache__", ".pytest_cache", "tests", "snapshots", "runs", "site"}


def scan(name: str, text: str) -> list[str]:
    found = [f"{name}: {m.group(0)!r}" for m in GIVEAWAY.finditer(text)]
    return found + [f"{name}: contains the answer of a fault" for f in FAULTS.values() if f.cause in text]


def scan_files(folder: Path, name: str) -> list[str]:
    problems = []
    for path in folder.rglob("*"):
        if path.is_file() and ".git" not in path.parts:
            problems += scan(f"{name}/{path.relative_to(folder)}", path.read_text(encoding="utf-8", errors="replace"))
    return problems


def project_files(root: Path) -> Iterable[Path]:
    for path in root.rglob("*"):
        if path.is_file() and not SKIP_FOLDERS & set(path.relative_to(root).parts) and path.name != ".env":
            yield path


def scan_project(root: Path = stack.ROOT) -> list[str]:
    """The committed project outside lab/ must not name any fault or its cause."""
    problems = []
    for path in project_files(root):
        text = path.read_text(encoding="utf-8", errors="replace")
        problems += [f"{path.name}: names a fault or its cause" for f in FAULTS.values()
                     if f.cause in text or re.search(rf"\b{f.id}\b", text)]
    return problems


def scan_running_shop() -> list[str]:
    """Logs, releases, incidents, shop code and history, container names and metric names."""
    problems = scan_files(stack.DATA, "data") + scan_files(stack.REPO, "shop-repo")
    problems += scan("shop-repo history", git(stack.REPO, "log", "--format=%an %s %b"))
    problems += scan("container names", stack.compose("ps", "--all", "--format", "{{.Name}}", quiet=True))
    url = f"http://localhost:{stack.env_value('PROMETHEUS_PORT', '9090')}/api/v1/label/__name__/values"
    with urllib.request.urlopen(url, timeout=5) as response:
        problems += scan("metric names", " ".join(json.load(response)["data"]))
    return problems

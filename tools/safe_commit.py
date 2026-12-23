"""Commit (and optionally push) only if every unit test, the leak test and the secret scan pass in this run."""
import subprocess
import sys
from collections.abc import Callable

from tools.project import ROOT

Runner = Callable[..., subprocess.CompletedProcess[str]]


def commit(message: str, push: bool = False, run: Runner = subprocess.run) -> int:
    def go(*command: str) -> int:
        return run(list(command), cwd=ROOT, text=True).returncode

    tests = [sys.executable, "-m", "pytest", "tests/unit", "-q"]  # includes the test that searches for answer leaks
    if go(*tests):
        print("STOPPED: a test failed, so nothing was committed or pushed.")
        return 1
    if go(sys.executable, "run.py", "scan-secrets"):
        print("STOPPED: the secret scan failed, so nothing was committed or pushed.")
        return 1
    if go("git", "add", "-A") or go("git", "commit", "-q", "-m", message):
        print("The commit did not happen.")
        return 1
    if push and go("git", "push", "origin", "HEAD"):
        print("The commit is made but the push failed.")
        return 1
    print("Committed" + (" and pushed." if push else ". Nothing was pushed."))
    return 0

"""The commit command stops when a test fails and never reaches git."""
import subprocess

from tools import safe_commit


def fake(failing: str) -> tuple[list[list[str]], safe_commit.Runner]:
    calls: list[list[str]] = []

    def run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        return subprocess.CompletedProcess(command, 1 if failing in " ".join(command) else 0)
    return calls, run


def test_a_failed_test_stops_before_any_git_command() -> None:
    calls, run = fake("pytest")
    assert safe_commit.commit("m", True, run) == 1
    assert not any(c[0] == "git" for c in calls)


def test_a_failed_secret_scan_stops_before_any_git_command() -> None:
    calls, run = fake("scan-secrets")
    assert safe_commit.commit("m", True, run) == 1
    assert not any(c[0] == "git" for c in calls)


def test_everything_passing_commits_and_pushes_when_asked() -> None:
    calls, run = fake("never")
    assert safe_commit.commit("m", True, run) == 0
    assert [c[1] for c in calls if c[0] == "git"] == ["add", "commit", "push"]

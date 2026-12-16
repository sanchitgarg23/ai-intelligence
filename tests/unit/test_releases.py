from pathlib import Path

import pytest

from conftest import ROOT
from tools import deploy, shoprepo
from tools.releases import ReleaseLog


@pytest.fixture
def project(tmp_path: Path) -> tuple[Path, ReleaseLog, list[str]]:
    log = ReleaseLog(tmp_path / "data")
    shoprepo.rebuild(ROOT / "shop-template", tmp_path / "shop-repo", log)
    return tmp_path / "shop-repo", log, []


def settings(repo: Path) -> Path:
    return repo / "payments" / "settings.py"


def change_timeout(repo: Path, value: str) -> None:
    text = settings(repo).read_text()
    lines = [f"PROVIDER_TIMEOUT_SECONDS = {value}" if line.startswith("PROVIDER_TIMEOUT") else line
             for line in text.splitlines()]
    settings(repo).write_text("\n".join(lines) + "\n")


def test_rebuild_is_the_same_every_time(tmp_path: Path) -> None:
    commits = []
    for name in ("a", "b"):
        log = ReleaseLog(tmp_path / name / "data")
        shoprepo.rebuild(ROOT / "shop-template", tmp_path / name / "repo", log)
        commits.append([r["commit"] for r in log.all()])
    assert commits[0] == commits[1] and len(commits[0]) == 3


def test_deploy_restarts_only_the_changed_service(project) -> None:
    repo, log, restarted = project
    change_timeout(repo, "1.5")
    [release] = deploy.deploy(repo, log, "Tune provider timeout", restarted.append)
    assert restarted == ["payments"]
    assert release["service"] == "payments" and "+PROVIDER_TIMEOUT_SECONDS = 1.5" in release["diff"]
    assert (log.state / "release-payments").read_text() == release["release_id"]


def test_deploy_without_changes_is_refused(project) -> None:
    repo, log, restarted = project
    with pytest.raises(ValueError, match="nothing to deploy"):
        deploy.deploy(repo, log, "empty", restarted.append)
    assert restarted == []


def test_rollback_restores_the_earlier_code_and_removes_added_files(project) -> None:
    repo, log, restarted = project
    original = settings(repo).read_text()
    change_timeout(repo, "1.5")
    (repo / "payments" / "extra.py").write_text("x = 1\n")
    deploy.deploy(repo, log, "Tune provider timeout", restarted.append)
    release = deploy.rollback(repo, log, "payments", restarted.append)
    assert settings(repo).read_text() == original
    assert not (repo / "payments" / "extra.py").exists()
    assert release["kind"] == "rollback" and restarted == ["payments", "payments"]


def test_a_second_rollback_goes_further_back_not_forward(project) -> None:
    repo, log, restarted = project
    for value in ("1.5", "1.2"):
        change_timeout(repo, value)
        deploy.deploy(repo, log, f"timeout {value}", restarted.append)
    deploy.rollback(repo, log, "payments", restarted.append)
    assert "= 1.5" in settings(repo).read_text()
    deploy.rollback(repo, log, "payments", restarted.append)
    assert "= 2.0" in settings(repo).read_text()
    with pytest.raises(ValueError, match="first release"):
        deploy.rollback(repo, log, "payments", restarted.append)


def test_rollback_keeps_uncommitted_work_safe(project) -> None:
    repo, log, restarted = project
    change_timeout(repo, "1.5")
    with pytest.raises(ValueError, match="uncommitted"):
        deploy.rollback(repo, log, "payments", restarted.append)
    assert "= 1.5" in settings(repo).read_text()

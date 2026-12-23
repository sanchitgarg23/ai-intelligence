"""The second app is described by its app.yaml and connector only. No Docker or running copy is needed."""
from pathlib import Path

import pytest

import connectors
from connectors.anonchat import capture
from investigation import answer as answers
from investigation import prompts
from monitor.alerts import Alerter
from recovery import watch
from tools import connect_app, inspect_app

ROOT = Path(__file__).resolve().parents[2]


def app() -> connectors.App:
    return connectors.load("anonchat")


def test_it_has_no_database_part_and_agents_are_told_to_say_so() -> None:
    assert answers.unchecked_parts(app()) == ["database"]
    for text in (prompts.single(app()), prompts.team(app())):
        assert "database" in text and "chat-server" in text and "inventory" not in text


def test_its_health_limits_come_from_its_yaml() -> None:
    spec = app().spec
    assert watch.is_good({"success": 0.995, "p95": 1.7}, spec)
    assert not watch.is_good({"success": 0.995, "p95": 1.9}, spec)
    alerter = Alerter(rules={"health": spec.health, "alert": spec.alert})
    alerter.observe(0, success=None, p95=None, traffic=0.0)
    incident = alerter.observe(30, success=None, p95=None, traffic=0.0)
    assert incident and incident["symptoms"] == ["Joins per second is 0.0/s (limit 0.5/s)"]


def test_actions_are_suggest_only_until_a_test_has_shown_they_work() -> None:
    world = app().connector.world()
    world.enabled = ()
    with pytest.raises(ValueError, match="suggest-only"):
        world.execute("restart_service", {"service": "redis"})


def test_long_files_are_cut_into_sections_that_lose_nothing() -> None:
    text = "".join(f"line {n} of the file\n" for n in range(1, 900))
    parts = capture.sections(text)
    assert len(parts) > 3 and "".join(p[2] for p in parts) == text
    assert parts[0][0] == 1 and parts[-1][1] == 899


def test_connect_and_inspect_read_without_running_anything(tmp_path: Path) -> None:
    for name in ("shop", "anonchat"):
        assert connect_app.problems(connectors.load(name).spec) == []
    with pytest.raises(ValueError, match="no such file"):
        connect_app.connect(str(tmp_path / "app.yaml"))
    (tmp_path / "server.js").write_text("require('express')().listen(1); console.log(1)")
    (tmp_path / "package.json").write_text('{"dependencies": {"redis": "1"}}')
    (tmp_path / ".env").write_text("SECRET=sk-openai")
    found = {item: (state, detail) for item, state, detail in inspect_app.inspect(str(tmp_path))}
    assert found["metrics"][0] == "can be added" and found["database"][1] == "Redis"
    assert found["outside services"][1] == "none seen"   # .env is never opened


def test_a_recording_that_names_the_answer_is_refused(tmp_path: Path) -> None:
    from lab.anonchat import evaluate
    from lab.anonchat.faults import FAULTS
    spec = connectors.load("anonchat").spec
    (tmp_path / "source").mkdir()
    (tmp_path / "logs.jsonl").write_text('{"message": "join finished"}\n', encoding="utf-8")
    assert evaluate.giveaways(tmp_path, spec) == []
    (tmp_path / "releases.json").write_text(FAULTS["N1"].cause + " (injected)", encoding="utf-8")
    assert len(evaluate.giveaways(tmp_path, spec)) == 2

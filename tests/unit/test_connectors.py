"""Connectors: agents see an app only through the interface, and a missing part is reported, not guessed.

Uses a tiny pretend app with only logs and source code (no Docker, no AI, no network).
"""
import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

import connectors
from connectors import App, Connector, Reading
from connectors.base import PARTS, SourceFolder
from connectors.spec import read_spec
from investigation import answer as answers
from investigation import prompts
from investigation.agent import Budget, investigate
from investigation.ai import Config
from investigation.snapshot import Snapshot
from investigation.team import investigate_team
from investigation.tools import Toolbox, definitions
from recovery import gate
from test_team import AGENTS, FakeTeam

ROOT = Path(__file__).resolve().parents[2]

FAKE_YAML = """
name: notes
title: the notes app
description: a small notes app
service_noun: notes service
components_text: |-
  Components: web (shows notes) and store (keeps them).
components: [web, store]
log_services: [web, store]
source_services: [web, store]
answer_services: [web, store]
action_target_help: nothing to target
release_example: v1
metrics: {}
"""


class FakeReading(Reading):
    """Logs and source code only."""

    def __init__(self, folder: Path, spec: Any) -> None:
        self._logs = [json.loads(x) for x in (folder / "logs.jsonl").read_text().splitlines()]
        self._source = SourceFolder(folder / "source", spec.source_services, spec.service_noun)

    def logs(self) -> list[dict[str, Any]]:
        return self._logs

    def source_files(self, service: str) -> list[str]:
        return self._source.files(service)

    def source(self, service: str, file: str) -> str:
        return self._source.read(service, file)


class FakeConnector(Connector):
    parts = frozenset({"logs", "source"})

    def reading(self, folder: Path) -> Reading:
        return FakeReading(folder, self.spec)


@pytest.fixture
def fake_app(tmp_path: Path) -> App:
    (tmp_path / "app.yaml").write_text(FAKE_YAML)
    app = App(read_spec(tmp_path / "app.yaml"), FakeConnector(read_spec(tmp_path / "app.yaml")))
    connectors.register(app)
    return app


@pytest.fixture
def fake_snap(tmp_path: Path, fake_app: App) -> Snapshot:
    folder = tmp_path / "snapshots" / "inc-9"
    (folder / "source" / "web").mkdir(parents=True)
    (folder / "source" / "web" / "page.py").write_text("SECRET_LOOKING = 1\n")
    (folder / "source" / "store").mkdir()
    start = "2026-01-01T10:00:00+00:00"
    (folder / "incident.json").write_text(json.dumps(
        {"id": "inc-9", "started_at": start, "alerted_at": start, "symptoms": ["slow"], "app": "notes"}))
    line = {"time": "2026-01-01T10:00:05.000+00:00", "service": "web", "level": "ERROR", "message": "disk full"}
    (folder / "logs.jsonl").write_text(json.dumps(line) + "\n")
    (tmp_path / ".env").write_text("SECRET=1")
    return Snapshot(folder)


def test_the_snapshot_picks_its_own_app(fake_snap: Snapshot) -> None:
    assert fake_snap.app.name == "notes" and fake_snap.app.connector.parts == {"logs", "source"}


def test_tools_for_parts_the_app_has_work_normally(fake_snap: Snapshot, tmp_path: Path) -> None:
    box = Toolbox(fake_snap, tmp_path / "ev")
    _, logs = box.call("search_logs", {})
    _, files = box.call("read_source", {"service": "web"})
    assert json.loads(logs)["matching_lines"] == 1 and json.loads(files)["files"] == ["page.py"]


@pytest.mark.parametrize("tool, part", [("query_metric", "metrics"), ("list_releases", "releases"),
                                        ("get_release_diff", "releases"), ("get_db_activity", "database"),
                                        ("get_service_health", "health")])
def test_tools_for_missing_parts_say_not_available_and_can_be_cited(fake_snap: Snapshot, tmp_path: Path,
                                                                    tool: str, part: str) -> None:
    box = Toolbox(fake_snap, tmp_path / "ev")
    arguments = {"name": "x"} if tool == "query_metric" else {"release_id": "v1"} if tool == "get_release_diff" else {}
    evidence_id, text = box.call(tool, arguments)
    result = json.loads(text)
    assert evidence_id and result["available"] is False and result["part"] == part
    assert result["message"] == f"not available: this app has no {part} connector"
    assert (tmp_path / "ev" / f"{evidence_id}.json").exists()  # saved, so an answer may cite it


def test_the_metric_tool_of_an_app_without_metrics_has_no_metric_to_ask_for(fake_app: App) -> None:
    enum = definitions(fake_app.spec)["query_metric"]["function"]["parameters"]["properties"]["name"]["enum"]
    assert enum == []


def test_the_instructions_name_what_cannot_be_checked(fake_app: App) -> None:
    text = prompts.single(fake_app)
    assert "a small notes app" in text and "Components: web (shows notes)" in text
    assert "cannot be checked: metrics, releases, database, health" in text
    assert "cannot be checked" not in prompts.single(connectors.load("shop"))  # the shop has every part
    assert "cannot be checked" in prompts.team(fake_app)


def test_an_answer_must_say_what_it_could_not_check(fake_app: App) -> None:
    answer = {"root_cause_category": "unknown", "affected_service": "web", "explanation": "disk full in the logs",
              "confidence": 10, "evidence_ids": [], "ruled_out": [], "proposed_action": "none"}
    problems = answers.check(answer, set(), fake_app)
    assert [p for p in problems if "could not check" in p] and len(problems) == 4
    honest = answer | {"explanation": "Could not check metrics, releases, database or health: not available."}
    assert answers.check(honest, set(), fake_app) == []
    assert answers.check({**honest, "proposed_action": "restart_service"}, set(), fake_app)  # no such action


def test_a_single_agent_must_correct_an_answer_that_hides_a_gap(fake_snap: Snapshot, tmp_path: Path) -> None:
    class Script:
        config = Config("x", "fake")

        def __init__(self) -> None:
            self.step = 0
            self.seen: list[str] = []

        def chat(self, messages, tools, run_number, choice="auto"):
            self.step += 1
            self.seen.append(messages[0]["content"])
            plans = [("get_service_health", {}),
                     ("submit_answer", {"root_cause_category": "unknown", "affected_service": "web",
                                        "explanation": "nothing is wrong", "confidence": 5, "evidence_ids": ["E1"],
                                        "ruled_out": [], "proposed_action": "none"}),
                     ("submit_answer", {"root_cause_category": "unknown", "affected_service": "web",
                                        "explanation": "Could not check metrics, releases, database or health: "
                                                       "health is not available (E1).", "confidence": 5,
                                        "evidence_ids": ["E1"], "ruled_out": [], "proposed_action": "none"})]
            name, arguments = plans[self.step - 1]
            call = {"id": str(self.step), "type": "function",
                    "function": {"name": name, "arguments": json.dumps(arguments)}}
            return {"message": {"content": "", "tool_calls": [call]}, "cached": False, "seconds": 0.0, "at": "n",
                    "usage": {"prompt_tokens": 10, "completion_tokens": 1}}

    script = Script()
    result = investigate(fake_snap, script, Budget(6, 50_000), tmp_path / "run")
    assert result["status"] == "answered" and "Could not check" in result["explanation"]
    assert "cannot be checked: metrics, releases, database, health" in script.seen[0]
    assert "no health connector" in (tmp_path / "run" / "trace.md").read_text()  # the first answer was refused


def test_a_team_runs_on_an_app_with_missing_parts(fake_snap: Snapshot, tmp_path: Path) -> None:
    leader = {"category": "unknown", "affected_service": "web", "why": "w", "evidence_ids": ["L1"]}

    class NotesTeam(FakeTeam):
        def reply(self, final: str, messages, agent: str) -> dict[str, Any]:
            value = super().reply(final, messages, agent)
            if final == "post_ranking":
                return {"ranking": [leader]}
            return value

    fake = NotesTeam(final={"root_cause_category": "unknown", "affected_service": "web", "confidence": 20,
                            "explanation": "Could not check metrics, releases, database or health.",
                            "evidence_ids": [], "ruled_out": [], "proposed_action": "none"})
    result = investigate_team(fake_snap, fake, Budget(24, 300_000), tmp_path / "team")
    assert result["status"] == "answered" and {a for a, _ in fake.offered} == set(AGENTS)


def test_the_gate_cannot_build_a_proposal_for_an_app_without_actions(fake_app: App) -> None:
    proposal = gate.build({"proposed_action": "none", "affected_service": "web"}, "inc-9", "run", None, fake_app)
    assert proposal.problem == "not available: this app has no actions connector"
    assert gate.about(fake_app) == {} and gate.reversible(fake_app) == ()


def test_source_of_the_pretend_app_cannot_leave_its_folder(fake_snap: Snapshot, tmp_path: Path) -> None:
    box = Toolbox(fake_snap, tmp_path / "ev")
    for file in ("../../../.env", "/etc/passwd", "..\\..\\.env", ".env"):
        evidence_id, text = box.call("read_source", {"service": "web", "file": file})
        assert evidence_id == "" and text.startswith("ERROR") and "SECRET=1" not in text
    assert box.call("read_source", {"service": "../lab"})[1].startswith("ERROR: not a notes service")


def test_a_tool_an_agent_does_not_own_is_still_refused(fake_snap: Snapshot, tmp_path: Path) -> None:
    box = Toolbox(fake_snap, tmp_path / "ev", allowed=("search_logs",))
    assert box.call("read_source", {"service": "web"})[1].startswith("ERROR: there is no tool named")
    assert box.call("search_logs", {"path": "x"})[1].startswith("ERROR: unknown arguments")


def test_an_unknown_app_is_refused_with_the_known_ones() -> None:
    with pytest.raises(ValueError, match="known apps: .*shop"):
        connectors.load("nope")
    with pytest.raises(ValueError):
        connectors.load("../tests")


def test_every_part_has_a_tool_or_is_the_actions_part() -> None:
    from connectors import TOOL_PART
    assert set(TOOL_PART.values()) | {"actions"} == set(PARTS)
    assert connectors.load("shop").connector.parts == set(PARTS)


def test_templates_refuse_unknown_or_unfilled_holes() -> None:
    with pytest.raises(ValueError, match="needs"):
        prompts.render("single", {"description": "x"})
    with pytest.raises(ValueError, match="needs"):
        prompts.render("single", {**{k: "" for k in ("description", "components", "categories", "guidance")},
                                  "extra": "x"})


def test_the_yaml_locations_are_the_ones_the_shop_really_uses() -> None:
    """app.yaml is the one place for names; this fails if the code's own paths drift away from it."""
    from tools import stack
    locations = connectors.load("shop").spec.locations
    assert (stack.ROOT / locations["logs"]) == stack.DATA / "logs"
    assert (stack.ROOT / locations["source"]) == stack.REPO
    assert (stack.ROOT / locations["releases"]) == stack.LOG.file


def test_the_app_option_defaults_to_the_shop_and_old_commands_still_parse(monkeypatch, fake_app: App) -> None:
    import run
    parser = run.build_parser()
    for command in (["status"], ["up"], ["investigate", "inc-1"], ["incident", "inc-1"], ["dashboard"], ["audit"]):
        assert parser.parse_args(command).app is None
    assert parser.parse_args(["investigate", "inc-1", "--app", "notes"]).app == "notes"
    try:
        monkeypatch.setattr(sys, "argv", ["run.py", "up", "--app", "notes"])
        with pytest.raises(SystemExit, match="only available for the app 'shop'"):
            run.main()
        monkeypatch.setattr(sys, "argv", ["run.py", "status", "--app", "nope"])
        with pytest.raises(SystemExit, match="there is no app 'nope'"):
            run.main()
    finally:
        connectors.use(None)  # back to the default app for the other tests


# ---- no app name in agent code -------------------------------------------------------------------------
# Agent code, instruction templates, the approval gate, the connector interface and the Live view work for
# any app. Everything that names the shop lives in apps/shop/ and connectors/shop/.
AGENT_FILES = ("investigation/*.py", "investigation/templates/*.txt", "recovery/*.py", "connectors/*.py",
               "dashboard/live.py", "dashboard/server.py", "dashboard/static/live.js")


def scan(files: list[Path], names: set[str]) -> list[str]:
    pattern = re.compile(r"(?<![\w-])(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
                         + r")(?![\w-])", re.IGNORECASE)
    return [f"{file.name}:{number}: {match.group(1)}" for file in files
            for number, line in enumerate(file.read_text().splitlines(), 1) if (match := pattern.search(line))]


def agent_files() -> list[Path]:
    return sorted(p for pattern in AGENT_FILES for p in ROOT.glob(pattern))


def test_no_shop_service_metric_or_path_appears_in_agent_code_or_templates() -> None:
    names = connectors.load("shop").spec.names
    assert {"shop", "inventory", "payments", "postgres", "success_rate", "data/logs", "shop-repo"} <= names
    files = agent_files()
    assert len(files) > 25 and any(f.suffix == ".txt" for f in files)
    assert scan(files, names) == []
    for name in ("anonchat",):  # nor may any other app's names
        assert scan(files, connectors.load(name).spec.names) == []


def test_the_scan_really_catches_a_name(tmp_path: Path) -> None:
    names = connectors.load("shop").spec.names
    sample = tmp_path / "x.py"
    sample.write_text("a = 1\nfor s in ('inventory',):\n    pass\n# read data/logs\nmetric = 'db_pool_max'\n")
    assert len(scan([sample], names)) == 3
    sample.write_text("template = 'Components: {{components}}'  # nothing app-specific here\n")
    assert scan([sample], names) == []

"""The team, with a pretend model that answers by role (no login or network needed)."""
import json
from pathlib import Path
from typing import Any

import pytest

from investigation.agent import Budget
from investigation.ai import AIError, Config, StopRun
from investigation.team import MAX_EXTRA_ROUNDS, TOOLS, investigate_team
from investigation.tools import DEFINITIONS, Toolbox
from test_investigation import good_answer, snap  # noqa: F401  (snap is a fixture)

AGENTS = ("commander", "logs", "metrics", "code", "skeptic")
FIRST_TOOL = {"logs": ("search_logs", {}), "metrics": ("get_db_activity", {}), "code": ("list_releases", {}),
              "skeptic": ("get_service_health", {})}
LEADER = {"category": "database_contention", "affected_service": "inventory", "why": "w", "evidence_ids": ["M1"]}


@pytest.mark.parametrize("agent", AGENTS)
def test_each_agent_is_refused_tools_it_does_not_own(agent: str, snap, tmp_path: Path) -> None:
    toolbox = Toolbox(snap, tmp_path / agent, TOOLS[agent])
    for name in set(DEFINITIONS) - set(TOOLS[agent]):
        evidence_id, text = toolbox.call(name, {})
        assert evidence_id == "" and "no tool named" in text
    assert [d["function"]["name"] for d in toolbox.definitions()] == list(TOOLS[agent])


class FakeTeam:
    def __init__(self, verdict: str = "supported", broken: str = "", stop: str = "", final: dict | None = None):
        self.config = Config("x", "fake")
        self.verdict, self.broken, self.stop = verdict, broken, stop
        self.final = final or good_answer(evidence_ids=["M1"])
        self.offered: list[tuple[str, set[str]]] = []

    def chat(self, messages, tools, run_number, choice="auto") -> dict[str, Any]:
        system = messages[0]["content"]
        agent = next(a for a in AGENTS if f"You are the {a.title()}" in system)
        names = [t["function"]["name"] for t in tools]
        self.offered.append((agent, set(names)))
        if agent == self.broken:
            raise AIError("boom")
        if agent == self.stop:
            raise StopRun("usage limit")
        final = names[-1]
        asked = sum(m["role"] == "tool" for m in messages)
        wanted = 2 if agent == "skeptic" else 1
        if len(names) > 1 and asked < wanted:
            name, arguments = FIRST_TOOL[agent]
        else:
            name, arguments = final, self.reply(final, messages, agent)
        call = {"id": str(len(messages)), "type": "function",
                "function": {"name": name, "arguments": json.dumps(arguments)}}
        return {"message": {"content": "", "tool_calls": [call]}, "cached": False, "seconds": 0.1, "at": "now",
                "usage": {"prompt_tokens": 1000, "completion_tokens": 100}}

    def reply(self, final: str, messages, agent: str) -> dict[str, Any]:
        own = {"logs": "L1", "metrics": "M1", "code": "C1"}
        return {
            "post_plan": {"causes": [{"category": "bad_data", "idea": "i", "needs_a_release": False}] * 3,
                          "tasks": {"logs": "a", "metrics": "b", "code": "c"}},
            "post_findings": {"findings": [{"claim": "c", "evidence_ids": [own.get(agent, "L1")],
                                            "confidence": 50, "disproved_if": "d"}]},
            "post_ranking": {"ranking": [LEADER]},
            "post_verdict": {"verdict": self.verdict, "started_after_cause": "y", "traffic": "no",
                             "better_explanation": "no", "evidence_ids": ["S1"]},
            "post_questions": {"questions": [{"agent": "metrics", "question": "check again"}]},
            "submit_answer": self.final,
        }[final]


def run(snap, tmp_path: Path, fake: FakeTeam, budget: Budget | None = None, **extra: Any) -> dict[str, Any]:
    return investigate_team(snap, fake, budget or Budget(24, 300_000), tmp_path / "run", **extra)


def test_a_team_run_uses_five_agents_each_with_only_its_tools(snap, tmp_path: Path) -> None:
    fake = FakeTeam()
    result = run(snap, tmp_path, fake)
    assert result["status"] == "answered" and result["extra_rounds"] == 0 and not result["missing_parts"]
    assert {a for a, _ in fake.offered} == set(AGENTS)
    for agent, names in fake.offered:
        assert names - {n for n in names if n.startswith(("post_", "submit_"))} <= set(TOOLS[agent])
    assert result["skeptic"][0]["new_tool_calls"] == 2
    trace = (tmp_path / "run" / "trace.md").read_text()
    assert all(f"# {a.title()} (round 0)" in trace for a in AGENTS)


def test_an_unsupported_leader_gets_at_most_two_extra_rounds(snap, tmp_path: Path) -> None:
    result = run(snap, tmp_path, FakeTeam("not_proven", final=good_answer(evidence_ids=["M1"], confidence=40)))
    assert result["extra_rounds"] == MAX_EXTRA_ROUNDS and len(result["skeptic"]) == 1 + MAX_EXTRA_ROUNDS


def test_a_disproved_cause_cannot_be_the_answer(snap, tmp_path: Path) -> None:
    result = run(snap, tmp_path, FakeTeam("rejected"))  # the Commander insists on the rejected cause
    assert result["root_cause_category"] == "unknown" and result["changed_after_skeptic"]


def test_one_failed_agent_does_not_stop_the_others(snap, tmp_path: Path) -> None:
    result = run(snap, tmp_path, FakeTeam(broken="logs"))
    assert result["status"] == "answered" and result["missing_parts"] == ["logs (round 0): boom"]


def test_a_usage_limit_stops_the_whole_team(snap, tmp_path: Path) -> None:
    with pytest.raises(StopRun):
        run(snap, tmp_path, FakeTeam(stop="metrics"))


@pytest.mark.parametrize("budget", [Budget(3, 300_000), Budget(6, 300_000), Budget(24, 40_000)])
def test_the_whole_team_stays_inside_one_budget(snap, tmp_path: Path, budget: Budget) -> None:
    result = run(snap, tmp_path, FakeTeam("not_proven"), budget)
    assert result["tool_calls"] <= budget.tool_calls
    assert result["prompt_tokens"] + result["completion_tokens"] <= budget.tokens


def test_the_time_limit_is_enforced(snap, tmp_path: Path) -> None:
    result = run(snap, tmp_path, FakeTeam(), time_limit=0)
    assert result["status"] == "no_answer" and result["ai_calls"] == 0 and "time limit" in result["explanation"]


def test_the_skeptic_gets_its_own_ids_in_the_correction_and_retries() -> None:
    """The rejection text the Skeptic receives lists the checks it really ran; a corrected verdict is accepted."""
    from investigation.team import check_verdict
    known = {"L1", "S1", "S2"}
    first = {"verdict": "supported", "evidence_ids": ["leader", "L1"]}
    problems = check_verdict(first, known)
    assert problems and "S1, S2" in problems[0]
    assert check_verdict({"verdict": "supported", "evidence_ids": ["L1", "S1"]}, known) == []

"""Records the test incidents, investigates them with every method, then runs the live path.

Nothing here reads an answer until all investigations are done (the live path, which needs none, included).
Run it again after any stop: finished work is kept.
"""
import json
import os
import random
import secrets
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import connectors
from investigation import runner, snapshot
from investigation.agent import Budget, investigate
from investigation.ai import Config, setting
from investigation.team import investigate_team
from lab import incident, leaks, observe
from lab.faults import FAULTS
from lab.plan import Scenario, group, scenario
from recovery import gate as gates
from recovery.audit import Audit
from recovery.watch import watch
from tools import stack

# Round v1 is finished and kept as it was. Round v2 tests the fixes on 30 new incidents.
ROUND = os.environ.get("EVAL_ROUND", "v2")
GROUP, TAG, SUFFIX, ALARM_SEED = {"v1": ("test", "eval-v1", "", 7000), "v2": ("test2", "eval-v2", "-v2", 8000)}[ROUND]
FROZEN = stack.ROOT / "evaluation" / f"frozen{SUFFIX}.json"
# What must be exactly as it was at the tag before any result counts.
FROZEN_PATHS = ("investigation", "evaluation", "recovery", "lab/faults.py", "lab/plan.py", "lab/incident.py",
                "EVALUATION.md")
EVAL = runner.RUNS / f"eval{SUFFIX}"
INDEX = snapshot.SNAPSHOTS / f"eval{SUFFIX}.json"
AI_METHODS = ("single", "team", "team-noskeptic")
METHODS = ("latest-release", *AI_METHODS)
ALARMS = (  # what a mistaken alert claims; the shop is in fact healthy
    "Checkout success rate is 86.0% (limit 90%)",
    "95th percentile checkout time is 2.6s (limit 2s)",
    "Checkout success rate is 88.5% (limit 90%)",
    "95th percentile checkout time is 2.3s (limit 2s)",
    "Checkout success rate is 84.0% (limit 90%)",
)


def say(text: str) -> None:
    print(f"{datetime.now():%H:%M:%S} {text}", flush=True)


def settings_now() -> dict[str, str]:
    budget = Budget.from_env()
    return {"provider": setting("AI_PROVIDER", "openai"), "model": setting("AI_MODEL"),
            "tool_calls": str(budget.tool_calls), "tokens": str(budget.tokens),
            "team_time_limit": setting("TEAM_TIME_LIMIT_SECONDS", "900")}


def check_frozen() -> None:
    def git(*args: str) -> int:
        return subprocess.run(["git", *args], cwd=stack.ROOT, capture_output=True).returncode

    if git("rev-parse", "--verify", f"refs/tags/{TAG}"):
        raise RuntimeError(f"the tag {TAG} does not exist: freeze and tag before testing")
    if git("diff", "--quiet", f"refs/tags/{TAG}", "--", *FROZEN_PATHS):
        raise RuntimeError(f"something changed since {TAG}; results would not count")
    if json.loads(FROZEN.read_text()) != settings_now():
        raise RuntimeError(f"model or budgets differ from {FROZEN.name}: {settings_now()}")


def index() -> dict[str, str]:
    found = json.loads(INDEX.read_text()) if INDEX.exists() else {}
    return {k: v for k, v in found.items() if (snapshot.SNAPSHOTS / v / "incident.json").exists()}


def _remember(key: str, folder: Path) -> None:
    if problems := leaks.scan_files(folder, "snapshot"):
        raise RuntimeError(f"a snapshot gives the answer away: {problems[:3]}")
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(index() | {key: folder.name}, indent=2))


def healthy_snapshot(number: int, symptom: str) -> Path:
    rng = random.Random(ALARM_SEED + number)
    incident.start_clean_with(rng.uniform(4.5, 5.5), ALARM_SEED + number)
    time.sleep(rng.randint(90, 130))
    now = datetime.now(timezone.utc).timestamp()
    record = {"id": f"inc-{secrets.token_hex(4)}", "started_at": snapshot.iso(now - 30),
              "alerted_at": snapshot.iso(now), "symptoms": [symptom]}
    return snapshot.record(record)


def capture(scenarios: list[Scenario], alarms: tuple[str, ...] = ALARMS) -> None:
    todo = len(scenarios) + len(alarms)
    for number, s in enumerate(scenarios, 1):
        key = f"{s.fault_id}-{s.version}"
        if key in index():
            continue
        say(f"Recording incident {number} of {todo}...")
        answer = incident.create(s, lambda _: None)
        time.sleep(20)
        _remember(key, snapshot.capture(answer["incident_id"]))
    for number, symptom in enumerate(alarms, 1):
        if f"healthy-{number}" in index():
            continue
        say(f"Recording incident {len(scenarios) + number} of {todo}...")
        _remember(f"healthy-{number}", healthy_snapshot(number, symptom))


def latest_release(recorded: snapshot.Snapshot) -> dict[str, Any]:
    """The simple rule with no AI: blame the latest release and undo it."""
    release = recorded.releases[-1]
    return {"root_cause_category": "latest_release", "affected_service": release["service"], "confidence": 100,
            "proposed_action": "rollback_release", "action_target": release["service"], "evidence_ids": [],
            "explanation": f"the latest release is {release['release_id']}", "status": "answered",
            "tool_calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "ai_seconds": 0.0}


def answer_one(method: str, incident_id: str, client: Any, folder: Path) -> dict[str, Any]:
    recorded = snapshot.load(incident_id)
    if method == "latest-release":
        folder.mkdir(parents=True, exist_ok=True)
        result = latest_release(recorded)
        (folder / "answer.json").write_text(json.dumps(result), encoding="utf-8")
        return result
    if method == "single":
        return investigate(recorded, client, Budget.from_env(), folder)
    return investigate_team(recorded, client, Budget.from_env(), folder, use_skeptic=method == "team")


def investigate_all(client: Any) -> None:
    ids = sorted(index().values())  # by random id, so the order says nothing about the fault
    for method in METHODS:
        for position, incident_id in enumerate(ids, 1):
            folder = EVAL / method / incident_id
            if (folder / "answer.json").exists():
                continue
            say(f"{method}: incident {position} of {len(ids)}")
            answer_one(method, incident_id, client, folder)


def live_scenarios() -> list[Scenario]:
    """One test incident per fault type, the version drawn from a fixed seed."""
    rng = random.Random(4242)
    return [scenario(GROUP, fault_id, rng.choice("ABC")) for fault_id in FAULTS]


def live_one(s: Scenario, client: Any) -> dict[str, Any]:
    """Break, investigate, approve the team's proposal, measure recovery."""
    truth_id = incident.create(s, lambda _: None)["incident_id"]
    time.sleep(20)
    snapshot.capture(truth_id)
    answer = investigate_team(snapshot.load(truth_id), client, Budget.from_env(), EVAL / "live-runs" / truth_id)
    world = connectors.active().connector.world()
    gate = gates.Gate(world, Audit(EVAL / "audit.jsonl"))
    proposal = gates.build(answer, truth_id, "live", world)
    outcome: dict[str, Any] = {"incident": truth_id, "proposed": proposal.text, "recovered": False}
    if proposal.problem:
        return outcome | {"note": f"nothing could be run: {proposal.problem}"}
    try:
        approval = gate.approve(proposal, proposal.id, "evaluation")
        gate.run(approval, gates.build(answer, truth_id, "live", world), "evaluation")
    except (gates.Refused, RuntimeError, ValueError) as error:
        return outcome | {"note": str(error)[:300]}
    report = watch(world.numbers)
    return outcome | {"recovered": report["recovered"], "numbers": report}


def live_all(client: Any) -> None:
    for number, s in enumerate(live_scenarios(), 1):
        done = EVAL / "live" / f"{s.fault_id}.json"
        if done.exists():
            continue
        say(f"live path: incident {number} of {len(FAULTS)}")
        result = live_one(s, client)
        done.parent.mkdir(parents=True, exist_ok=True)
        done.write_text(json.dumps(result, indent=2), encoding="utf-8")


def evaluate() -> None:
    check_frozen()
    stack.require_tools()
    client = runner.make_client(Config.from_env())
    capture(group(GROUP))
    investigate_all(client)
    live_all(client)
    say("All investigations are finished. Build the report with: python run.py report")

"""Creates one incident from a clean shop, and keeps its true answer in lab/answers/."""
import json
import random
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lab import observe
from lab.faults import FAULTS
from lab.patches import HARMLESS
from lab.plan import WARNINGS, Scenario, group
from tools import deploy as deploy_tool
from tools import stack

ANSWERS = Path(__file__).resolve().parent / "answers"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def release_harmless(index: int) -> str:
    patch = HARMLESS[index]
    patch.apply(stack.REPO)
    [release] = deploy_tool.deploy(stack.REPO, stack.LOG, patch.message,
                                   lambda s: stack.restart(s, quiet=True), patch.service)
    return release["release_id"]


def start_clean(s: Scenario) -> None:
    start_clean_with(s.normal_rps, s.seed)


def start_clean_with(rps: float, seed: int) -> None:
    stack.reset(quiet=True, before_start={"loadgen": {"rps": round(rps, 1), "seed": seed}})
    if not observe.wait_healthy_for(10, timeout=90):
        raise RuntimeError("the shop did not become healthy after reset")


def create(s: Scenario, say: Callable[[str], None] = print) -> dict[str, Any]:
    """Break a clean shop and wait for the alert. Says nothing that would give the cause away."""
    say("Resetting to a clean, healthy shop...")
    start_clean(s)
    say("Letting normal traffic run...")
    time.sleep(s.baseline_seconds)
    if s.version == "B":
        release_harmless(s.clue_index)
        time.sleep(s.clue_lead_seconds)
    fault = FAULTS[s.fault_id]
    started_at = now()
    if s.version == "C":
        path = stack.RUNTIME / f"{s.noisy_service}.json"
        stack.write_json(path, {"warnings": list(WARNINGS)})
    say("The incident has started. Waiting for the alert (up to 3 minutes)...")
    release_id = fault.start(s.params)
    incident = observe.wait_for_incident(180)
    if incident is None:
        raise RuntimeError("no alert within 3 minutes: this scenario did not work")
    answer = {
        "incident_id": incident["id"], "group": s.group, "fault": s.fault_id, "version": s.version, "seed": s.seed,
        "cause": fault.cause, "affected_service": fault.affected_service, "started_at": started_at,
        "alerted_at": incident["alerted_at"], "bad_release": release_id,
        "correct_fix": {"action": fault.fix_action, "parameters": fault.fix_parameters(s.params)},
    }
    ANSWERS.mkdir(exist_ok=True)
    (ANSWERS / f"{incident['id']}.json").write_text(json.dumps(answer, indent=2), encoding="utf-8")
    return answer


def pick_random(group_name: str) -> Scenario:
    return random.SystemRandom().choice(group(group_name))


def reveal(incident_id: str) -> dict[str, Any]:
    path = ANSWERS / f"{Path(incident_id).name}.json"
    if not path.exists():
        raise ValueError(f"no answer stored for {incident_id}. Use the id printed by 'break'.")
    return json.loads(path.read_text(encoding="utf-8"))

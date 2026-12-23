"""The single agent and the team on the second app's five incidents. Reported apart from the shop's 30.

Nothing here reads an answer until every investigation is done. Run it again after a stop: work is kept."""
import json
import random
from pathlib import Path
from typing import Any

from connectors.anonchat import releases
from connectors.anonchat.paths import lab_dir, run
from connectors.spec import AppSpec
from investigation import runner, snapshot
from investigation.agent import Budget, investigate
from investigation.ai import Config
from lab import leaks
from lab.anonchat import run as lab
from lab.anonchat.faults import FAULTS
from lab.incident import reveal
from tools.project import ROOT

WORK = runner.RUNS / "eval-anonchat"
INDEX = WORK / "incidents.json"
RESULTS = ROOT / "lab" / "results" / "anonchat"
METHODS = ("single", "team")


def index() -> dict[str, str]:
    found = json.loads(INDEX.read_text()) if INDEX.exists() else {}
    return {k: v for k, v in found.items() if (snapshot.SNAPSHOTS / v / "incident.json").exists()}


def giveaways(folder: Path, spec: AppSpec) -> list[str]:
    """Words in what an agent can read that point at an answer. Lines the unchanged app already has do not count."""
    app = lab_dir(spec) / "app"
    known = {line for service in releases.FOLDERS for name in releases.paths(service)
             for line in run(spec, "git", "show", f"phase9:{name}").splitlines()} if app.exists() else set()
    problems: list[str] = []
    for path in [*(folder / "source").rglob("*"), folder / "releases.json", folder / "logs.jsonl"]:
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line in known:
                continue
            found = leaks.scan(path.name, line)
            found += [f"{path.name}: contains the answer" for f in FAULTS.values() if f.cause in line]
            problems += found
    return problems


def capture() -> None:
    order = sorted(FAULTS)
    random.SystemRandom().shuffle(order)
    for number, fault_id in enumerate(order, 1):
        if fault_id in index():
            continue
        print(f"Recording incident {number} of {len(order)}...", flush=True)
        answer = lab.create(fault_id, "anonchat-test", lambda _: None)
        name = lab.record(answer["incident_id"])
        if problems := giveaways(snapshot.SNAPSHOTS / name, lab.app().spec):
            raise RuntimeError(f"a snapshot gives the answer away: {problems[:3]}")
        WORK.mkdir(parents=True, exist_ok=True)
        INDEX.write_text(json.dumps(index() | {fault_id: name}, indent=2))


def investigate_all() -> None:
    client = runner.make_client(Config.from_env())
    ids = sorted(index().values())  # by random id, so the order says nothing about the fault
    for method in METHODS:
        for position, incident_id in enumerate(ids, 1):
            folder = WORK / method / incident_id
            if (folder / "answer.json").exists():
                continue
            print(f"{method}: incident {position} of {len(ids)}", flush=True)
            function = investigate
            if method == "team":
                from investigation.team import investigate_team as function
            function(snapshot.load(incident_id), client, Budget.from_env(), folder)


def score(method: str, incident_id: str, result: dict[str, Any]) -> dict[str, Any]:
    truth = reveal(incident_id)
    fault = FAULTS[truth["fault"]]
    said = (result["root_cause_category"], result["affected_service"])
    return {"incident": incident_id, "fault": fault.id, "release_caused": fault.release, "method": method,
            "said": " / ".join(said), "truth": f"{fault.categories[0]} / {fault.services[0]}",
            "cause_right": said == (fault.categories[0], fault.services[0]),
            "cause_right_second": said[0] in fault.categories and said[1] in fault.services,
            "action_right": result["proposed_action"] in (fault.fix_action, *fault.also_right), "confidence": result["confidence"],
            "status": result["status"], "tool_calls": result["tool_calls"],
            "tokens": result["prompt_tokens"] + result["completion_tokens"]}


def report() -> str:
    rows = []
    for method in METHODS:
        for incident_id in sorted(index().values()):
            answer = WORK / method / incident_id / "answer.json"
            if not answer.exists():
                raise RuntimeError("not every investigation is finished: run python run.py eval --app anonchat")
            rows.append(score(method, incident_id, json.loads(answer.read_text(encoding="utf-8"))))
    lines = ["# Second app (anonchat): 5 incidents", "",
             "Kept apart from the shop's results. Five incidents are too few to say which method is better.", "",
             "| Method | Strict | Second score | Right action | Tokens |", "|---|---|---|---|---|"]
    for method in METHODS:
        mine = [r for r in rows if r["method"] == method]
        lines.append(f"| {method} | {sum(r['cause_right'] for r in mine)} of {len(mine)} | "
                     f"{sum(r['cause_right_second'] for r in mine)} of {len(mine)} | "
                     f"{sum(r['action_right'] for r in mine)} of {len(mine)} | {sum(r['tokens'] for r in mine)} |")
    lines += ["", "| Fault | Release? | Method | Agent said | Truth | Strict | Confidence | Status |",
              "|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: (r["fault"], r["method"])):
        lines.append(f"| {r['fault']} | {'yes' if r['release_caused'] else 'no'} | {r['method']} | {r['said']} | "
                     f"{r['truth']} | {'right' if r['cause_right'] else 'wrong'} | {r['confidence']} | {r['status']} |")
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "scores.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    text = "\n".join(lines) + "\n"
    (RESULTS / "REPORT.md").write_text(text, encoding="utf-8")
    return text


def evaluate() -> None:
    capture()
    investigate_all()
    print(report())

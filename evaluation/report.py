"""Builds lab/results/REPORT.md from the saved runs. The only part of the evaluation that reads answers."""
import json
from collections.abc import Callable
from typing import Any

from evaluation import run
from evaluation.score import score, wilson
from investigation import snapshot
from lab.incident import reveal
from lab.plan import VERSIONS, group
from lab.score import ACCEPTED
from tools import stack

OUT = stack.ROOT / "lab" / "results" / ("v2" if run.ROUND == "v2" else "")
NAMES = {"latest-release": "Blame the latest release (no AI)", "single": "Single agent", "team": "Team of five",
         "team-noskeptic": "Team without the Skeptic"}


def collect() -> list[dict[str, Any]]:
    """One row per method and incident. Refuses to read answers while anything is unfinished."""
    ids = run.index()
    expected = len(group(run.GROUP)) + len(run.ALARMS)
    missing = [f"{m}/{i}" for m in run.METHODS for i in ids.values()
               if not (run.EVAL / m / i / "answer.json").exists()]
    if len(ids) < expected or missing:
        raise ValueError(f"not finished: {expected - len(ids)} incidents to record, {len(missing)} answers to make. "
                         "Run: python run.py eval --resume")
    rows = []
    for key, incident_id in sorted(ids.items()):
        healthy = key.startswith("healthy")
        truth = None
        if not healthy:
            truth = reveal(incident_id)
            truth["category"] = next(iter(ACCEPTED[truth["fault"]][0]))
        releases = snapshot.load(incident_id).releases
        for method in run.METHODS:
            answer = json.loads((run.EVAL / method / incident_id / "answer.json").read_text(encoding="utf-8"))
            rows.append({
                "method": method, "incident": incident_id, "healthy": healthy,
                "fault": None if healthy else truth["fault"], "version": None if healthy else truth["version"],
                "said": f"{answer['root_cause_category']} / {answer['affected_service']}",
                "truth": "no_fault / none" if healthy else f"{truth['category']} / {truth['affected_service']}",
                "confidence": answer["confidence"], "action": answer["proposed_action"],
                "tokens": answer["prompt_tokens"] + answer["completion_tokens"],
                "tool_calls": answer["tool_calls"], "seconds": answer["ai_seconds"],
                "cost": answer.get("cost", 0.0), "status": answer["status"],
            } | score(answer, truth, releases, method))
    return rows


def _count(rows: list[dict[str, Any]], key: str) -> str:
    return f"{sum(r[key] for r in rows)} of {len(rows)}"


def _average(rows: list[dict[str, Any]], key: str) -> float:
    return sum(r[key] for r in rows) / len(rows) if rows else 0.0


def _with_interval(rows: list[dict[str, Any]]) -> str:
    low, high = wilson(sum(r["cause_right"] for r in rows), len(rows))
    return f"{_count(rows, 'cause_right')} ({low:.0%} to {high:.0%})"


def headline(rows: list[dict[str, Any]]) -> str:
    right = {m: sum(r["cause_right"] for r in rows if r["method"] == m and not r["healthy"]) for m in run.METHODS}
    total = sum(1 for r in rows if r["method"] == "team" and not r["healthy"])
    team, single = right["team"], right["single"]
    if team > single:
        verdict = f"The team named the correct cause more often than the single agent ({team} against {single}"
    else:
        verdict = ("**The team was not better than the single agent.** It named the correct cause "
                   f"{'as often as' if team == single else 'less often than'} one agent alone ({team} against {single}")
    return (f"{verdict}, of {total} test incidents, with the same model and budget). The simple rule got "
            f"{right['latest-release']} and the team without the Skeptic {right['team-noskeptic']}. "
            "Each method ran once per incident.")


def _table(title: str, head: list[str], lines: list[list[Any]]) -> list[str]:
    return [f"\n## {title}\n", "| " + " | ".join(head) + " |", "|" + "---|" * len(head),
            *("| " + " | ".join(str(c) for c in line) + " |" for line in lines)]


def render(rows: list[dict[str, Any]], live: list[dict[str, Any]], notes: dict[str, str]) -> str:
    def pick(method: str, keep: Callable[[dict[str, Any]], bool] = lambda r: True) -> list[dict[str, Any]]:
        return [r for r in rows if r["method"] == method and not r["healthy"] and keep(r)]

    out = ["# Evaluation report\n", headline(rows)]
    out += _table("Results", ["Method", "Correct cause (95% Wilson)", "Second score", "Correct action",
                              "Wrong accusation", "Unknown"],
                  [[NAMES[m], _with_interval(pick(m)), _count(pick(m), "cause_right_second"),
                    _count(pick(m), "action_right"),
                    _count(pick(m), "wrong_accusation"), _count(pick(m), "unknown")] for m in run.METHODS])
    faults = sorted({r["fault"] for r in rows if r["fault"]})
    out += _table("Correct cause by fault type", ["Fault", "Truth", *(NAMES[m] for m in run.METHODS)],
                  [[f, pick("single", lambda r: r["fault"] == f)[0]["truth"],
                    *(_count(pick(m, lambda r: r["fault"] == f), "cause_right") for m in run.METHODS)]
                   for f in faults])
    out += _table("Correct cause by version (A plain, B false clue, C noise)",
                  ["Version", *(NAMES[m] for m in run.METHODS)],
                  [[v, *(_count(pick(m, lambda r: r["version"] == v), "cause_right") for m in run.METHODS)]
                   for v in VERSIONS])
    out += _table("Average per incident", ["Method", "Tokens", "Tool calls", "AI seconds", "Billed cost"],
                  [[NAMES[m], f"{_average(pick(m), 'tokens'):.0f}", f"{_average(pick(m), 'tool_calls'):.1f}",
                    f"{_average(pick(m), 'seconds'):.0f}", f"{_average(pick(m), 'cost'):.4f}"]
                   for m in run.METHODS])
    alarms = {m: [r for r in rows if r["method"] == m and r["healthy"]] for m in run.METHODS}
    out += _table("False alarms (healthy shop)", ["Method", "Said no fault, no action", "Proposed no action",
                                                   "Confident wrong accusation"],
                  [[NAMES[m], _count(alarms[m], "cause_right"), _count(alarms[m], "action_right"),
                    _count(alarms[m], "wrong_accusation")] for m in run.METHODS])
    recovered = sum(r["recovered"] for r in live)
    out += _table(f"Live path: {recovered} of {len(live)} recovered after approving the team's proposal",
                  ["Fault", "Incident", "Proposed", "Recovered", "Note"],
                  [[r["fault"], r["incident"], r["proposed"], "yes" if r["recovered"] else "NO",
                    r.get("note", "")] for r in live])
    out += _table("Every incident", ["Incident", "Fault", "Ver", "Method", "Said", "Conf", "Cause", "Action"],
                  [[r["incident"], r["fault"] or "healthy", r["version"] or "-", r["method"], r["said"],
                    r["confidence"], "right" if r["cause_right"] else "wrong",
                    "right" if r["action_right"] else "wrong"] for r in rows])
    out.append("\n## Failures, explained from their traces\n")
    wrong = [r for r in rows if r["method"] in ("team", "single") and not r["cause_right"]]
    for r in wrong:
        note = notes.get(f"{r['method']}/{r['incident']}")
        if note:
            out.append(f"- **{r['method']} on {r['incident']}** (truth: {r['truth']}; said: {r['said']}). {note} "
                       f"Trace: `runs/eval{run.SUFFIX}/{r['method']}/{r['incident']}/trace.md`")
    explained = sum(f"{r['method']}/{r['incident']}" in notes for r in wrong)
    out.append(f"\n{len(wrong)} wrong answers by the single agent and the team; {explained} explained above.")
    return "\n".join(out) + "\n"


def build() -> str:
    rows = collect()
    live = [{"fault": path.stem} | json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((run.EVAL / "live").glob("*.json"))]
    notes_file = OUT / "failure-notes.json"
    notes = json.loads(notes_file.read_text(encoding="utf-8")) if notes_file.exists() else {}
    OUT.mkdir(parents=True, exist_ok=True)
    text = render(rows, live, notes)
    (OUT / "REPORT.md").write_text(text, encoding="utf-8")
    (OUT / "scores.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return text

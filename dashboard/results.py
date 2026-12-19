"""The Results view: every number is calculated from the saved score files in lab/results/, none is typed."""
import json
import re
import statistics
from pathlib import Path
from typing import Any

from dashboard import readme
from evaluation.score import wilson
from tools import stack

RESULTS = stack.ROOT / "lab" / "results"
ROUNDS = {"round1": ("Round 1", RESULTS), "round2": ("Round 2 (final)", RESULTS / "v2")}
LIVE_ROW = re.compile(r"^\| (F\d+) \| (\S+) \| (.*?) \| (yes|NO) \| (.*?) \|$")


def rows_of(folder: Path) -> list[dict[str, Any]]:
    return json.loads((folder / "scores.json").read_text(encoding="utf-8"))


def live_path(folder: Path) -> list[dict[str, Any]]:
    """The live-repair table from the saved report."""
    found = []
    for line in (folder / "REPORT.md").read_text(encoding="utf-8").splitlines():
        if match := LIVE_ROW.match(line):
            fault, incident, proposed, recovered, note = match.groups()
            found.append({"fault": fault, "incident": incident, "proposed": proposed,
                          "recovered": recovered == "yes", "note": note})
    return found


def method_summary(rows: list[dict[str, Any]], method: str) -> dict[str, Any]:
    tests = [r for r in rows if r["method"] == method and not r["healthy"]]
    every = [r for r in rows if r["method"] == method]
    strict, second = sum(r["cause_right"] for r in tests), sum(r["cause_right_second"] for r in tests)
    low, high = wilson(strict, len(tests))
    low2, high2 = wilson(second, len(tests))
    seconds = [r["seconds"] for r in every]
    return {
        "method": method, "name": readme.NAMES[method], "n": len(tests),
        "strict": strict, "strict_low": round(low, 3), "strict_high": round(high, 3),
        "second": second, "second_low": round(low2, 3), "second_high": round(high2, 3),
        "action_right": sum(r["action_right"] for r in tests), "wrong_accusation": sum(r["wrong_accusation"] for r in tests),
        "unknown": sum(r["unknown"] for r in tests),
        "tokens": round(sum(r["tokens"] for r in every) / len(every)),
        "tool_calls": round(sum(r["tool_calls"] for r in every) / len(every), 1),
        "ai_seconds_mean": round(sum(seconds) / len(seconds)), "ai_seconds_median": round(statistics.median(seconds)),
    }


def grouped(rows: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    tests = [r for r in rows if not r["healthy"]]
    out = []
    for value in sorted({r[key] for r in tests}):
        mine = [r for r in tests if r[key] == value]
        out.append({"value": value, "truth": next(r["truth"] for r in mine) if key == "fault" else "",
                    "n": len({r["incident"] for r in mine}),
                    "strict": {m: sum(r["cause_right"] for r in mine if r["method"] == m) for m in readme.NAMES},
                    "second": {m: sum(r["cause_right_second"] for r in mine if r["method"] == m) for m in readme.NAMES}})
    return out


def false_alarms(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for method, name in readme.NAMES.items():
        mine = [r for r in rows if r["method"] == method and r["healthy"]]
        said = [r["said"].split(" / ")[0] for r in mine]
        out.append({"method": method, "name": name, "n": len(mine), "no_fault": said.count("no_fault"),
                    "unknown": said.count("unknown"), "accused": sum(r["wrong_accusation"] for r in mine),
                    "acted": sum(r["action"] != "none" for r in mine)})
    return out


def incident_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    keep = ("incident", "healthy", "fault", "version", "method", "said", "truth", "confidence", "action", "tokens",
            "tool_calls", "seconds", "status", "cause_right", "cause_right_second", "action_right", "wrong_accusation")
    return [{k: r[k] for k in keep} for r in rows]


def notes_of(folder: Path) -> dict[str, str]:
    path = folder / "failure-notes.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def build() -> dict[str, Any]:
    rounds, all_rows = {}, {}
    for key, (label, folder) in ROUNDS.items():
        rows = rows_of(folder)
        all_rows[label] = rows
        rounds[key] = {"label": label, "methods": [method_summary(rows, m) for m in readme.NAMES],
                       "by_fault": grouped(rows, "fault"), "by_version": grouped(rows, "version"),
                       "false_alarms": false_alarms(rows), "incidents": incident_rows(rows),
                       "notes": notes_of(folder), "live": live_path(folder),
                       "report": f"lab/results/{'v2/' if folder != RESULTS else ''}REPORT.md"}
    return {"headline": readme.headline(all_rows).replace("**", ""), "rounds": rounds,
            "methods": {m: n for m, n in readme.NAMES.items()}}

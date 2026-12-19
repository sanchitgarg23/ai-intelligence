"""INTERVIEW.md is written from docs/interview.template.md. Every number in it is read from lab/results/."""
import json
import re
from pathlib import Path
from typing import Any

from dashboard import results
from lab.faults import FAULTS
from recovery import gate, watch
from evaluation.score import wilson
from tools import stack

TEMPLATE = stack.ROOT / "docs" / "interview.template.md"
TARGET = stack.ROOT / "INTERVIEW.md"
HOLE = re.compile(r"\{\{(\w+)\}\}")
FROZEN = {"round1": "frozen.json", "round2": "frozen-v2.json"}


def mine(rows: list[dict[str, Any]], method: str, healthy: bool = False) -> list[dict[str, Any]]:
    return [r for r in rows if r["method"] == method and r["healthy"] == healthy]


def values() -> dict[str, str]:
    rows = {key: results.rows_of(folder) for key, (_, folder) in results.ROUNDS.items()}
    out: dict[str, str] = {}
    for key, tag in (("round1", "r1"), ("round2", "r2")):
        r = rows[key]
        for method, short in (("single", "single"), ("team", "team"), ("team-noskeptic", "noskeptic"), ("latest-release", "latest")):
            tests = mine(r, method)
            out[f"{tag}_{short}"] = str(sum(x["cause_right"] for x in tests))
            out[f"{tag}_{short}_second"] = str(sum(x["cause_right_second"] for x in tests))
            out[f"{tag}_{short}_unknown"] = str(sum(x["unknown"] for x in tests))
        out[f"{tag}_n"] = str(len(mine(r, "team")))
        low, high = wilson(int(out[f"{tag}_team"]), len(mine(r, "team")))
        out[f"{tag}_team_interval"] = f"{low:.0%} to {high:.0%}"
        out[f"{tag}_team_width"] = f"{round((high - low) * 100)}"
        out[f"{tag}_single_nofault"] = str(sum(x["said"].startswith("no_fault") for x in mine(r, "single", True)))
        out[f"{tag}_team_nofault"] = str(sum(x["said"].startswith("no_fault") for x in mine(r, "team", True)))
        out[f"{tag}_alarms"] = str(len(mine(r, "team", True)))
        out[f"{tag}_latest_accused"] = str(sum(x["wrong_accusation"] for x in mine(r, "latest-release", True)))
        out[f"{tag}_odd_single"] = str(sum(not x["cause_right"] and x["cause_right_second"] for x in mine(r, "single")))
        every = lambda m: [x["tokens"] for x in r if x["method"] == m]  # noqa: E731
        out[f"{tag}_ratio"] = f"{(sum(every('team')) / len(every('team'))) / (sum(every('single')) / len(every('single'))):.1f}"
        limit = int(json.loads((stack.ROOT / "evaluation" / FROZEN[key]).read_text())["tool_calls"])
        out[f"{tag}_team_limit_hits"] = str(sum(x["tool_calls"] >= limit for x in r if x["method"] == "team"))
        out[f"{tag}_limit"] = str(limit)
        out[f"{tag}_incidents"] = str(len({x["incident"] for x in r if x["method"] == "team"}))
        out[f"{tag}_live"] = str(sum(item["recovered"] for item in results.live_path(results.ROUNDS[key][1])))
        out[f"{tag}_live_n"] = str(len(results.live_path(results.ROUNDS[key][1])))
    both = lambda m: sum(x["cause_right"] for k in rows for x in mine(rows[k], m))  # noqa: E731
    out["pooled_single"], out["pooled_team"] = str(both("single")), str(both("team"))
    out["pooled_n"] = str(sum(len(mine(rows[k], "team")) for k in rows))
    out["actions"], out["approval_minutes"] = str(len(gate.ABOUT)), str(gate.APPROVAL_SECONDS // 60)
    out["hold_seconds"], out["success_percent"] = str(int(watch.HOLD_SECONDS)), str(int(watch.MIN_SUCCESS * 100))
    out["p95_seconds"], out["fault_types"] = str(int(watch.MAX_P95_SECONDS)), str(len(FAULTS))
    out["tests_per_cell"] = str(len({x["incident"] for x in mine(rows["round2"], "team") if x["fault"] == mine(rows["round2"], "team")[0]["fault"]}))
    return out


def render(text: str | None = None) -> str:
    text = TEMPLATE.read_text(encoding="utf-8") if text is None else text
    found = values()
    missing = sorted(set(HOLE.findall(text)) - set(found))
    if missing:
        raise ValueError(f"the template asks for numbers that do not exist: {missing}")
    return HOLE.sub(lambda m: found[m.group(1)], text)


def write() -> str:
    text = render()
    TARGET.write_text(text, encoding="utf-8")
    return text

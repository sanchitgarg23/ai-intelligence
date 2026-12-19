"""Turns the readable record of one investigation (trace.md and evidence/) into data a page can play back."""
import json
import re
from pathlib import Path
from typing import Any

SECTION = re.compile(r"\n(?=# (?:Commander|Code|Logs|Metrics|Skeptic) \(round \d+\))")
HEAD = re.compile(r"# (\w+) \(round (\d+)\)")
BLOCK = re.compile(r"\n(?=## AI answer \d+ |### \S+: |## Submitted answer|## Result:)")
ANSWER = re.compile(r"## AI answer (\d+)\s+\((\S+?)(?:, from cache)?\)")
TOOL = re.compile(r"### (\S+): (\w+) (\{.*\})\n```\n(.*?)\n?```", re.S)
SUBMIT = re.compile(r"## Submitted answer\n```json\n(.*?)\n```\n?(.*)", re.S)
ASKS = re.compile(r"- asks for `(\w+)`")
INVESTIGATORS = ("Code", "Logs", "Metrics")
TEXT_LIMIT, NOTE_LIMIT, EVIDENCE_LIMIT = 900, 500, 1400


def clip(text: str, limit: int) -> str:
    text = str(text).strip()
    return text if len(text) <= limit else text[:limit].rstrip() + " ... (shortened)"


def shorten(value: Any) -> Any:
    """Long strings are cut so a recording stays small; the structure is kept."""
    if isinstance(value, str):
        return clip(value, TEXT_LIMIT)
    if isinstance(value, list):
        return [shorten(v) for v in value]
    if isinstance(value, dict):
        return {k: shorten(v) for k, v in value.items()}
    return value


def kind_of(agent: str, value: dict[str, Any]) -> str:
    for key, kind in (("causes", "plan"), ("findings", "findings"), ("ranking", "rank"), ("questions", "questions"),
                      ("verdict", "challenge"), ("root_cause_category", "final")):
        if key in value:
            return kind
    return "submit"


def parse_section(text: str) -> list[dict[str, Any]]:
    head = HEAD.match(text)
    if not head:
        return []
    agent, round_number = head.group(1), int(head.group(2))
    events, note, when = [], "", ""
    for block in BLOCK.split(text):
        if answer := ANSWER.match(block):
            when = answer.group(2)
            body = block.split("\n", 2)[2] if block.count("\n") >= 2 else ""
            lines = [ln for ln in body.splitlines() if not ASKS.match(ln) and not ln.startswith(("Model used:", "- asks"))]
            note = clip("\n".join(lines), NOTE_LIMIT)
        elif tool := TOOL.match(block):
            events.append({"agent": agent.lower(), "round": round_number, "time": when, "kind": "check",
                           "evidence_id": tool.group(1), "tool": tool.group(2),
                           "arguments": json.loads(tool.group(3)), "note": note})
            note = ""
        elif submitted := SUBMIT.match(block):
            try:
                value = json.loads(submitted.group(1))
            except json.JSONDecodeError:
                continue  # a block that is still being written
            verdict = submitted.group(2).strip()
            events.append({"agent": agent.lower(), "round": round_number, "time": when,
                           "kind": kind_of(agent, value), "value": shorten(value), "note": note,
                           "accepted": verdict.startswith("Accepted"),
                           "problem": "" if verdict.startswith("Accepted") else clip(verdict, 300)})
            note = ""
    return events


def parse_trace(text: str) -> list[dict[str, Any]]:
    """Events in the order they happened. The three investigators work at the same time, so their events
    are merged by the time of the AI answer that caused them."""
    sections = [parse_section(s) for s in SECTION.split(text)[1:]]
    events: list[dict[str, Any]] = []
    group: list[dict[str, Any]] = []
    for events_of_section in sections:
        if not events_of_section:
            continue
        parallel = events_of_section[0]["agent"].title() in INVESTIGATORS
        if parallel:
            group += events_of_section
            continue
        events += sorted(group, key=lambda e: e["time"])  # sorted() is stable: ties keep file order
        group = []
        events += events_of_section
    events += sorted(group, key=lambda e: e["time"])
    for number, event in enumerate(events, 1):
        event["step"] = number
    return events


def read_evidence(folder: Path) -> dict[str, dict[str, Any]]:
    found = {}
    for path in sorted((folder / "evidence").glob("*.json")):
        item = json.loads(path.read_text(encoding="utf-8"))
        found[item["id"]] = {"tool": item["tool"], "arguments": item["arguments"],
                             "result": clip(item["result"], EVIDENCE_LIMIT)}
    return found


def build(folder: Path, scored: dict[str, Any] | None = None) -> dict[str, Any]:
    """One recording from a finished run folder. `scored` is the saved score row, shown after the playback."""
    answer = json.loads((folder / "answer.json").read_text(encoding="utf-8"))
    events = parse_trace((folder / "trace.md").read_text(encoding="utf-8"))
    final = {k: answer[k] for k in ("root_cause_category", "affected_service", "confidence", "explanation",
                                    "evidence_ids", "proposed_action") if k in answer}
    times = [e["time"] for e in events if e["time"]]
    return {
        "id": folder.name, "incident": answer["incident_id"], "method": answer.get("mode", "single"),
        "model": answer["model"], "started": min(times) if times else "", "events": events,
        "evidence": read_evidence(folder), "answer": shorten(final), "skeptic": answer.get("skeptic", []),
        "first_leader": answer.get("first_leader"), "changed_after_skeptic": answer.get("changed_after_skeptic"),
        "stats": {k: answer[k] for k in ("tool_calls", "ai_calls", "prompt_tokens", "completion_tokens",
                                         "ai_seconds") if k in answer},
        "scored": scored or {},
    }

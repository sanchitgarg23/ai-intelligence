"""Proves that the code behaves the same before and after a refactor, on every saved snapshot.

    python tools/compare_connectors.py record <folder>   (run from the root of ANY checkout of this project)
    python tools/compare_connectors.py compare <folder A> <folder B>

`record` writes one file per saved snapshot. It only uses what both versions of the code offer
(snapshot.load, Toolbox, investigate, investigate_team, the answer and gate texts), so the same script
runs on the tag `before-connectors` and on the new code. It never calls an AI: a pretend model asks for
every tool in turn and records every message and tool list the real agents would have sent.
"""
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path.cwd()
sys.path[:0] = [str(ROOT), str(ROOT / "platform")]

from investigation import answer as answers  # noqa: E402
from investigation import snapshot as snapshots  # noqa: E402
from investigation.agent import Budget, investigate  # noqa: E402
from investigation.ai import Config  # noqa: E402
from investigation.team import investigate_team  # noqa: E402
from investigation.tools import DEFINITIONS, Toolbox  # noqa: E402
from recovery import gate  # noqa: E402

AGENTS = ("commander", "logs", "metrics", "code", "skeptic")
LEVELS = ("INFO", "WARNING", "ERROR")


def read(folder: Path, name: str, default: Any) -> Any:
    path = folder / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def calls_for(folder: Path) -> list[tuple[str, dict[str, Any]]]:
    """A fixed list of tool calls, built from the raw files of the snapshot (not from the code under test)."""
    logs = [json.loads(x) for x in (folder / "logs.jsonl").read_text(encoding="utf-8").splitlines()]
    metrics, releases = read(folder, "metrics.json", {}), read(folder, "releases.json", [])
    services = sorted({line["service"] for line in logs})
    labels = sorted({label for series in metrics.values() for label in series})
    calls: list[tuple[str, dict[str, Any]]] = [("search_logs", {})]
    calls += [("search_logs", {"service": s}) for s in services]
    calls += [("search_logs", {"level": level}) for level in LEVELS]
    calls += [("search_logs", {"text": word}) for word in ("timeout", "error", "release", "ZZZ-none")]
    calls += [("search_logs", {"service": s, "level": "ERROR", "text": "fail"}) for s in services[:3]]
    for name in sorted(metrics):
        calls.append(("query_metric", {"name": name}))
        calls += [("query_metric", {"name": name, "service": label}) for label in labels]
    calls += [("query_metric", {"name": "not_a_metric"}), ("query_metric", {"name": "success_rate",
                                                                            "service": "nowhere"})]
    calls += [("list_releases", {})] + [("get_release_diff", {"release_id": r["release_id"]}) for r in releases]
    calls.append(("get_release_diff", {"release_id": "rel-9999"}))
    source = folder / "source"
    for service in sorted(p.name for p in source.iterdir()) if source.exists() else []:
        calls.append(("read_source", {"service": service}))
        for file in sorted(p for p in (source / service).rglob("*") if p.is_file()):
            calls.append(("read_source", {"service": service, "file": file.relative_to(source / service).as_posix()}))
    calls += [("read_source", {"service": "shop", "file": "../../.env"}), ("read_source", {"service": "../lab"}),
              ("read_source", {"service": "nowhere"}), ("get_db_activity", {}), ("get_service_health", {}),
              ("no_such_tool", {}), ("search_logs", {"path": "lab/"})]
    return calls


class Recorder:
    """A pretend model. It asks for each tool once, then gives up with 'unknown'. It records everything sent."""

    def __init__(self) -> None:
        self.config = Config("x", "fake")
        self.sent: list[dict[str, Any]] = []

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], run_number: int,
             choice: Any = "auto") -> dict[str, Any]:
        self.sent.append({"messages": messages, "tools": tools, "choice": choice})
        names = [t["function"]["name"] for t in tools]
        final = names[-1]
        asked = sum(m["role"] == "tool" for m in messages)
        agent = next((a for a in AGENTS if f"You are the {a.title()}" in messages[0]["content"]), "single")
        order = [n for n in names if not n.startswith(("post_", "submit_"))]
        if order and asked < min(len(order), 4) and choice == "auto":
            name, arguments = order[asked], {}
        else:
            name, arguments = final, self.reply(final, agent, messages)
        call = {"id": str(len(messages)), "type": "function",
                "function": {"name": name, "arguments": json.dumps(arguments)}}
        return {"message": {"content": "", "tool_calls": [call]}, "cached": False, "seconds": 0.0, "at": "now",
                "usage": {"prompt_tokens": 100, "completion_tokens": 10}}

    def reply(self, final: str, agent: str, messages: list[dict[str, Any]]) -> dict[str, Any]:
        own = {"logs": "L1", "metrics": "M1", "code": "C1"}.get(agent, "L1")
        unknown = {"root_cause_category": "unknown", "affected_service": "none", "explanation": "x",
                   "confidence": 0, "evidence_ids": [], "ruled_out": [], "proposed_action": "none"}
        return {
            "post_plan": {"causes": [{"category": "bad_data", "idea": "i", "needs_a_release": False}] * 3,
                          "tasks": {"logs": "a", "metrics": "b", "code": "c"}},
            "post_findings": {"findings": [{"claim": "c", "evidence_ids": [own], "confidence": 50,
                                            "disproved_if": "d"}]},
            "post_ranking": {"ranking": [{"category": "unknown", "affected_service": "none", "why": "w",
                                          "evidence_ids": [own]}]},
            "post_verdict": {"verdict": "not_proven", "started_after_cause": "y", "traffic": "no",
                             "better_explanation": "no", "evidence_ids": []},
            "post_questions": {"questions": [{"agent": "metrics", "question": "again"}]},
            "submit_answer": unknown,
        }[final]


def stable(result: dict[str, Any]) -> dict[str, Any]:
    keep = ("status", "root_cause_category", "affected_service", "confidence", "proposed_action", "tool_calls",
            "ai_calls", "explanation", "extra_rounds", "missing_parts")
    return {k: result.get(k) for k in keep}


def by_agent(sent: list[dict[str, Any]]) -> dict[str, list[Any]]:
    grouped: dict[str, list[Any]] = {}
    for item in sent:
        agent = next((a for a in AGENTS if f"You are the {a.title()}" in item["messages"][0]["content"]), "single")
        grouped.setdefault(agent, []).append(item)
    return grouped


def one(folder: Path, work: Path) -> dict[str, Any]:
    snap = snapshots.load(folder.name)
    toolbox = Toolbox(snap, work / "tools")
    out: dict[str, Any] = {"definitions": toolbox.definitions(), "tool_calls": []}
    for name, arguments in calls_for(folder):
        out["tool_calls"].append({"call": [name, arguments], "result": list(toolbox.call(name, arguments))})
    single = Recorder()
    out["single"] = {"result": stable(investigate(snap, single, Budget(12, 60_000), work / "single")),
                     "sent": single.sent}
    team = Recorder()
    out["team"] = {"result": stable(investigate_team(snap, team, Budget(24, 300_000), work / "team")),
                   "sent": by_agent(team.sent)}
    return out


def fixed() -> dict[str, Any]:
    """Texts that do not depend on a snapshot."""
    bad = {"root_cause_category": "nope", "affected_service": "nowhere", "proposed_action": "delete_everything",
           "confidence": 130, "evidence_ids": ["E9"], "ruled_out": "x", "explanation": ""}
    return {"submit": answers.SUBMIT, "categories": answers.CATEGORIES, "guidance": answers.GUIDANCE,
            "services": list(answers.SERVICES), "actions": list(answers.ACTIONS),
            "tool_names": sorted(DEFINITIONS), "bad_answer_problems": answers.check(bad, {"E1"}),
            "quarantine_problem": answers.check({**bad, "proposed_action": "quarantine_record"}, {"E1"}),
            "about": {k: list(v) for k, v in gate.ABOUT.items()}, "reversible": list(gate.REVERSIBLE),
            "gate_text": gate.Proposal("inc", "rollback_release", {"b": 1, "a": "x"}, "run").text}


def record(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    folders = sorted(p for p in snapshots.SNAPSHOTS.iterdir() if p.is_dir() and not p.name.startswith("."))
    (target / "_fixed.json").write_text(json.dumps(fixed(), indent=1, sort_keys=True, default=str))
    done = failed = 0
    for folder in folders:
        with tempfile.TemporaryDirectory() as work:
            try:
                data: Any = one(folder, Path(work))
                done += 1
            except Exception as error:  # a broken old snapshot must fail the same way in both versions
                data, failed = {"error": f"{type(error).__name__}: {error}"[:300]}, failed + 1
        (target / f"{folder.name}.json").write_text(json.dumps(data, indent=1, sort_keys=True, default=str))
    print(f"recorded {done} snapshots ({failed} could not be read) into {target}")


def compare(first: Path, second: Path) -> int:
    names = sorted({p.name for p in first.glob("*.json")} | {p.name for p in second.glob("*.json")})
    different, digest = [], hashlib.sha256()
    for name in names:
        a, b = first / name, second / name
        text_a = a.read_bytes() if a.exists() else b"(missing)"
        text_b = b.read_bytes() if b.exists() else b"(missing)"
        digest.update(text_a)
        if text_a != text_b:
            different.append(name)
    print(f"compared {len(names)} files; checksum of the old record: {digest.hexdigest()[:16]}")
    if different:
        print(f"DIFFERENT in {len(different)} files: {', '.join(different[:10])}")
        return 1
    print("IDENTICAL: every tool output, tool list, answer schema and filled-in instruction matches.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "record":
        record(Path(sys.argv[2]))
    elif len(sys.argv) == 4 and sys.argv[1] == "compare":
        sys.exit(compare(Path(sys.argv[2]), Path(sys.argv[3])))
    else:
        sys.exit(__doc__)

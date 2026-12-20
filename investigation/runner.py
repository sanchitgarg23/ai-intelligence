"""Command-level helpers: run ids, running one investigation, reading a trace."""
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import connectors
from investigation import snapshot
from investigation.agent import Budget, investigate
from investigation.ai import AIClient, Config
from investigation.claude_code import ClaudeCodeClient
from tools import stack

RUNS = stack.ROOT / "runs"


def run_id(incident_id: str, mode: str, number: int) -> str:
    return f"{incident_id}-{mode}-{number}"


def make_client(config: Config) -> AIClient:
    return (ClaudeCodeClient if config.provider == "claude_code" else AIClient)(config, RUNS)


def run(incident_id: str, mode: str = "single", number: int = 1) -> tuple[str, dict[str, Any]]:
    client = make_client(Config.from_env())
    if not (snapshot.SNAPSHOTS / incident_id / "incident.json").exists():
        print(f"Recording a snapshot of the running {connectors.active().name} first...", flush=True)
        snapshot.capture(incident_id)
    identifier = run_id(incident_id, mode, number)
    method = investigate
    if mode == "team":
        from investigation.team import investigate_team as method  # needs langgraph (in .venv)
    result = method(snapshot.load(incident_id), client, Budget.from_env(), RUNS / identifier, number)
    return identifier, result


def trace_file(identifier: str) -> Path:
    path = RUNS / Path(identifier).name / "trace.md"
    if not path.exists():
        raise ValueError(f"no trace for {identifier}. Run ids look like inc-1234abcd-single-1.")
    return path


def usage_summary() -> str:
    """Adds up every saved AI answer from the claude_code provider."""
    calls = tokens_in = tokens_out = 0
    price = 0.0
    latest: dict[str, Any] = {}
    for file in sorted((RUNS / "cache").glob("*.json"), key=lambda p: p.stat().st_mtime):
        answer = json.loads(file.read_text(encoding="utf-8"))
        if facts := answer.get("claude_code"):
            calls += 1
            tokens_in += answer["usage"]["prompt_tokens"]
            tokens_out += answer["usage"]["completion_tokens"]
            price += facts["api_equivalent_usd"]
            latest = facts.get("rate_limit") or latest
    text = (f"Calls through Claude Code: {calls}\nTokens in: {tokens_in}\nTokens out: {tokens_out}\n"
            f"API-equivalent price (your plan is not billed this): ${price:.4f}")
    if latest:
        reset = latest.get("resetsAt")
        when = datetime.fromtimestamp(reset).strftime("%H:%M") if reset else "unknown"
        text += (f"\nPlan limit window: {latest.get('rateLimitType')}, status {latest.get('status')}, "
                 f"resets at {when}, using extra usage: {latest.get('isUsingOverage')}")
    return text


def compare(incident_id: str) -> str:
    """The newest single and team answers side by side. It never shows the true answer."""
    found = {}
    for mode in ("single", "team"):
        files = sorted(RUNS.glob(f"{Path(incident_id).name}-{mode}-*/answer.json"), key=lambda f: f.stat().st_mtime)
        if not files:
            raise ValueError(f"no {mode} answer yet. Run: python run.py investigate {incident_id} --mode {mode}")
        found[mode] = json.loads(files[-1].read_text(encoding="utf-8"))
    rows = [("", "single agent", "team")]
    for title, key in (("run", "run_number"), ("cause", "root_cause_category"), ("service", "affected_service"),
                       ("action", "proposed_action"), ("target", "action_target"), ("confidence", "confidence"),
                       ("tool calls", "tool_calls"), ("AI calls", "ai_calls"), ("status", "status")):
        rows.append((title, str(found["single"].get(key, "-")), str(found["team"].get(key, "-"))))
    rows.append(("tokens", *(str(found[m]["prompt_tokens"] + found[m]["completion_tokens"]) for m in found)))
    text = "\n".join(f"{a:<11} {b:<32} {c}" for a, b, c in rows)
    for mode, value in found.items():
        text += f"\n\n{mode} explanation:\n{value['explanation']}"
    return text

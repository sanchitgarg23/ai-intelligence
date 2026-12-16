"""Uses your Claude Code login as the model, through `claude -p`, with everything else switched off.

Our code stays in control: the model only answers with JSON naming the next tool or the final answer.
It has no file, shell or web tools, so it cannot look anything up by itself. Every call checks what the
called program reports about itself and stops if anything more is available.
"""
import json
import os
import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from investigation.ai import AIClient, AIError, StopRun, setting

# The only tool allowed: the one claude uses to hand back the JSON that --json-schema asks for.
ONLY_TOOL = "StructuredOutput"
# Variables the program needs. Everything else, including any API key, is left out.
KEEP = ("HOME", "USER", "LOGNAME", "PATH", "SHELL", "LANG", "LC_ALL", "TMPDIR", "TEMP", "TMP", "SYSTEMROOT",
        "USERPROFILE", "APPDATA", "LOCALAPPDATA", "COMSPEC", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY",
        "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN")
TIMEOUT_SECONDS = 300


class UsageLimitReached(StopRun):
    pass


def clean_environment(source: Mapping[str, str] | None = None) -> dict[str, str]:
    source = os.environ if source is None else source
    env = {name: source[name] for name in KEEP if name in source}
    return env | {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}


def find_binary() -> str:
    if chosen := setting("CLAUDE_BIN"):
        return chosen
    if found := shutil.which("claude"):
        return found
    local = Path.home() / ".local" / "bin" / "claude"
    if local.exists():
        return str(local)
    # The copy that comes inside the Claude desktop app on macOS.
    support = Path.home() / "Library" / "Application Support" / "Claude"
    bundled = sorted(support.glob("claude-code*/*/claude.app/Contents/MacOS/claude"),
                     key=lambda p: p.stat().st_mtime)
    if bundled:
        return str(bundled[-1])
    raise AIError("The claude program was not found. Install Claude Code, or set CLAUDE_BIN in .env.")


def command(binary: str, model: str, system: str, schema: dict[str, Any]) -> list[str]:
    # No --fallback-model: the model never changes. No --bare: it would ignore the plan login.
    return [binary, "-p", "--model", model, "--output-format", "json", "--verbose",
            "--json-schema", json.dumps(schema), "--system-prompt", system,
            "--tools", "", "--strict-mcp-config", "--safe-mode", "--restricted", "--setting-sources", "",
            "--disable-slash-commands", "--no-session-persistence", "--permission-mode", "dontAsk",
            "--permission-prompts", "none", "--no-chrome"]


def run_claude(binary: str, model: str, system: str, prompt: str, schema: dict[str, Any]) -> list[dict[str, Any]]:
    """One call from a new empty folder outside the project. Returns the events claude reports."""
    with tempfile.TemporaryDirectory(prefix="ai-call-") as folder:
        try:
            done = subprocess.run(command(binary, model, system, schema), input=prompt, cwd=folder,
                                  env=clean_environment(), capture_output=True, text=True,
                                  encoding="utf-8", timeout=TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            raise AIError(f"claude did not answer within {TIMEOUT_SECONDS}s. Run the same command again.") from None
    try:
        events = json.loads(done.stdout)
    except ValueError:
        raise AIError(f"claude gave no JSON: {(done.stderr or done.stdout)[-400:]}") from None
    return events if isinstance(events, list) else [events]


def check_locked_down(events: list[dict[str, Any]], own_actions: tuple[str, ...] = ()) -> dict[str, Any]:
    """Fail closed: stop unless claude reports exactly the sealed setup we asked for."""
    start = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), None)
    if start is None:
        raise StopRun("Stopping: claude did not report its setup, so the lock-down cannot be checked")
    problems = []
    if extra := [t for t in start.get("tools", []) if t != ONLY_TOOL]:
        problems.append(f"it has tools: {', '.join(extra)}")
    if start.get("mcp_servers"):
        problems.append("it has MCP servers")
    if start.get("skills") or start.get("slash_commands"):
        problems.append("it has skills or commands")
    if start.get("apiKeySource") != "none":
        problems.append("it would use an API key instead of your plan")
    used = [block.get("name") for e in events if e.get("type") == "assistant"
            for block in e.get("message", {}).get("content", []) if block.get("type") == "tool_use"]
    # Asking for one of OUR actions as if it were a built-in tool does nothing (init showed none exist).
    # Any other name would mean something we did not expect, so we stop.
    if bad := [name for name in used if name != ONLY_TOOL and name not in own_actions]:
        problems.append(f"it tried to use: {', '.join(bad)}")
    if problems:
        raise StopRun("Stopping: the model is not sealed off; " + "; ".join(problems))
    return start


def read_reply(events: list[dict[str, Any]], model: str,
               own_actions: tuple[str, ...] = ()) -> tuple[dict[str, Any], dict[str, int], dict[str, Any]]:
    """Returns (the JSON the model gave, token usage, facts about the call)."""
    start = check_locked_down(events, own_actions)
    result = next((e for e in events if e.get("type") == "result"), {})
    limit = next((e.get("rate_limit_info") for e in reversed(events) if e.get("type") == "rate_limit_event"), None)
    text = str(result.get("result", ""))
    if result.get("is_error") and ("Not logged in" in text or "/login" in text):
        raise StopRun("claude is not signed in. Run: python run.py claude-login")
    rejected = bool(limit) and limit.get("status") == "rejected"
    if rejected or (result.get("is_error") and (result.get("api_error_status") == 429 or "limit" in text.lower())):
        reset = (limit or {}).get("resetsAt")
        when = f" It resets at {datetime.fromtimestamp(reset):%H:%M on %d %b}." if reset else ""
        raise UsageLimitReached(f"Your Claude usage limit is reached.{when} Progress is saved; "
                                "run the same command again afterwards.")
    if result.get("is_error") or not isinstance(result.get("structured_output"), dict):
        raise AIError(f"claude returned no answer: {text[:300] or result.get('subtype')}")
    models = sorted(result.get("modelUsage", {}))
    if any(not name.startswith(model) for name in models):
        raise StopRun(f"Stopping: another model was used ({', '.join(models)}), not {model}")
    used = result.get("usage", {})
    usage = {"prompt_tokens": sum(used.get(k) or 0 for k in
                                  ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
             "completion_tokens": used.get("output_tokens") or 0}
    facts = {"models": models or [model], "tools": start.get("tools", []), "mcp_servers": start.get("mcp_servers", []),
             "api_key_source": start.get("apiKeySource"), "api_equivalent_usd": result.get("total_cost_usd") or 0.0,
             "rate_limit": limit}
    return result["structured_output"], usage, facts


def schema_for(tools: list[dict[str, Any]], forced: str | None) -> dict[str, Any]:
    """The reply must name one tool (with its arguments) or give the final answer."""
    functions = {t["function"]["name"]: t["function"] for t in tools}
    names = [forced] if forced else list(functions)
    properties: dict[str, Any] = {"action": {"type": "string", "enum": names},
                                  "note": {"type": "string", "description": "one short sentence on why"}}
    if "submit_answer" in names:
        properties["answer"] = functions["submit_answer"]["parameters"]
    if names != ["submit_answer"]:
        properties["arguments"] = {"type": "object", "description": "arguments of the chosen tool"}
    required = ["action", "answer"] if names == ["submit_answer"] else ["action"]
    if forced and forced != "submit_answer":  # one possible reply: say exactly what shape it must have
        properties["arguments"] = functions[forced]["parameters"]
        required.append("arguments")
    return {"type": "object", "properties": properties, "required": required}


def render(messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> tuple[str, str]:
    """claude -p has no memory between calls, so each call gets the whole investigation so far."""
    system = messages[0]["content"] + (
        "\n\nYou have exactly one function: StructuredOutput. The actions below are NOT functions you can "
        "call. To use one, call StructuredOutput once, with the action's name in `action` and its "
        "`arguments`; the program runs it and shows you the result next time. Ask for one action per reply.")
    if any(t["function"]["name"] == "submit_answer" for t in tools):
        system += " To finish, use action \"submit_answer\" and fill in `answer`."
    listed = "\n".join(f"- {f['name']}: {f['description']} Arguments: {json.dumps(f['parameters']['properties'])}"
                       for f in (t["function"] for t in tools) if f["name"] != "submit_answer")
    if listed:
        system += "\n\nActions you can ask for:\n" + listed
    parts = []
    for message in messages[1:]:
        if message["role"] == "assistant":
            for call in message.get("tool_calls") or []:
                parts.append(f"YOU ASKED: {call['function']['name']} {call['function']['arguments']}")
        elif message["role"] == "tool":
            parts.append(f"RESULT:\n{message['content']}")
        else:
            parts.append(message["content"])
    return system, "\n\n".join(parts) + "\n\nWhat do you do next?"


class ClaudeCodeClient(AIClient):
    """The same cache, limits and cost counting as AIClient; only the way of asking differs."""

    def _request(self, payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, int], dict[str, Any]]:
        self.limit.wait_for_slot()
        choice = payload["tool_choice"]
        forced = choice["function"]["name"] if isinstance(choice, dict) else None
        system, prompt = render(payload["messages"], payload["tools"])
        events = run_claude(find_binary(), self.config.model, system, prompt,
                            schema_for(payload["tools"], forced))
        own = tuple(t["function"]["name"] for t in payload["tools"])
        reply, usage, facts = read_reply(events, self.config.model, own)
        name = str(reply.get("action", ""))
        arguments = reply.get("answer" if name == "submit_answer" else "arguments") or {}
        call = {"id": f"call-{len(payload['messages'])}", "type": "function",
                "function": {"name": name, "arguments": json.dumps(arguments)}}
        return ({"role": "assistant", "content": reply.get("note", ""), "tool_calls": [call]}, usage,
                {"claude_code": facts})

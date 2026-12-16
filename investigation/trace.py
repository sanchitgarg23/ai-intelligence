"""A readable record of one investigation, written as it happens."""
import json
from pathlib import Path
from typing import Any


class Trace:
    def __init__(self, folder: Path, incident_id: str, model: str) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / "trace.md"
        # A resumed run replays saved answers, so the trace is simply written again from the start.
        self.path.write_text(f"# Investigation of {incident_id}\n\nModel: {model}\n", encoding="utf-8")

    def add(self, text: str) -> None:
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(text + "\n")

    def ai(self, number: int, reply: dict[str, Any], message: dict[str, Any]) -> None:
        usage = reply["usage"]
        self.add(f"\n## AI answer {number}  ({reply['at']}{', from cache' if reply['cached'] else ''})\n"
                 f"{usage['prompt_tokens']} tokens in, {usage['completion_tokens']} out, {reply['seconds']}s\n")
        if facts := reply.get("claude_code"):
            self.add(f"Model used: {', '.join(facts['models'])}. Tools it had: {', '.join(facts['tools']) or 'none'}. "
                     f"MCP servers: {len(facts['mcp_servers'])}. API key: {facts['api_key_source']}. "
                     f"API-equivalent price (not billed): ${facts['api_equivalent_usd']:.4f}\n")
        if message.get("content"):
            self.add(message["content"])
        for call in message.get("tool_calls") or []:
            self.add(f"- asks for `{call['function']['name']}` {call['function'].get('arguments', '')}")

    def tool(self, name: str, arguments: dict[str, Any], evidence_id: str, output: str) -> None:
        self.add(f"\n### {evidence_id or 'refused'}: {name} {json.dumps(arguments)}\n```\n{output}\n```")

    def submitted(self, arguments: Any, problems: list[str]) -> None:
        self.add(f"\n## Submitted answer\n```json\n{json.dumps(arguments, indent=2)}\n```")
        self.add("Accepted by the checks." if not problems else "REJECTED: " + "; ".join(problems))

    def end(self, report: dict[str, Any]) -> None:
        self.add(f"\n## Result: {report['status']}\n{report['tool_calls']} tool calls, {report['ai_calls']} AI calls, "
                 f"{report['prompt_tokens'] + report['completion_tokens']} tokens, cost {report['cost']}, "
                 f"{report['ai_seconds']}s of AI time")

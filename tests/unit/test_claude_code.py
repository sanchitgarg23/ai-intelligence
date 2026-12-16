"""The claude_code provider, with made-up output of the claude program (no login needed)."""
from pathlib import Path

import pytest

from investigation import claude_code
from investigation.agent import Budget, investigate
from investigation.ai import Config
from test_investigation import good_answer, snap  # noqa: F401  (snap is a fixture)

MODEL = "claude-haiku-5-5"


def events(reply: dict | None, tools=("StructuredOutput",), mcp=(), key="none", limit="allowed",
           model=MODEL, **result) -> list[dict]:
    return [
        {"type": "system", "subtype": "init", "tools": list(tools), "mcp_servers": list(mcp), "apiKeySource": key},
        {"type": "rate_limit_event", "rate_limit_info": {"status": limit, "resetsAt": 1800000000}},
        {"type": "result", "is_error": False, "structured_output": reply, "modelUsage": {model: {}},
         "usage": {"input_tokens": 100, "cache_read_input_tokens": 50, "output_tokens": 10}} | result,
    ]


def test_no_api_key_reaches_the_process() -> None:
    env = claude_code.clean_environment({"HOME": "/h", "PATH": "/p", "ANTHROPIC_API_KEY": "sk",
                                         "ANTHROPIC_AUTH_TOKEN": "t", "ANTHROPIC_BASE_URL": "u",
                                         "AWS_BEARER_TOKEN_BEDROCK": "b", "CLAUDECODE": "1"})
    assert set(env) == {"HOME", "PATH", "CLAUDE_CODE_DISABLE_AUTO_MEMORY"}


def test_the_command_switches_everything_off() -> None:
    cmd = claude_code.command("claude", MODEL, "s", {})
    assert cmd[cmd.index("--tools") + 1] == "" and cmd[cmd.index("--setting-sources") + 1] == ""
    assert {"--strict-mcp-config", "--safe-mode", "--restricted"} <= set(cmd)
    assert not {"--bare", "--fallback-model", "--dangerously-skip-permissions", "--add-dir"} & set(cmd)


@pytest.mark.parametrize("change", [{"tools": ("StructuredOutput", "Read")}, {"mcp": ({"name": "x"},)},
                                    {"key": "ANTHROPIC_API_KEY"}, {"model": "claude-opus-5-5"}])
def test_anything_more_than_the_sealed_setup_stops_the_run(change: dict) -> None:
    with pytest.raises(claude_code.AIError, match="Stopping"):
        claude_code.read_reply(events({"action": "x"}, **change), MODEL)


def test_asking_for_our_own_action_as_a_tool_is_harmless_but_anything_else_stops() -> None:
    def tried(name: str) -> list[dict]:
        extra = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name}]}}
        return [events({"action": "x"})[0], extra, *events({"action": "x"})[1:]]

    claude_code.read_reply(tried("search_logs"), MODEL, ("search_logs",))
    with pytest.raises(claude_code.AIError, match="tried to use: Read"):
        claude_code.read_reply(tried("Read"), MODEL, ("search_logs",))


def test_usage_limit_stops_with_the_reset_time() -> None:
    with pytest.raises(claude_code.UsageLimitReached, match="resets at"):
        claude_code.read_reply(events(None, limit="rejected", is_error=True), MODEL)


def test_an_investigation_runs_and_resumes_after_a_usage_limit(snap, tmp_path: Path, monkeypatch) -> None:
    script = [events({"action": "search_logs", "arguments": {}}), events(None, limit="rejected", is_error=True),
              events({"action": "submit_answer", "answer": good_answer()})]
    prompts = []

    def fake(binary, model, system, prompt, schema) -> list[dict]:
        prompts.append(prompt)
        return script.pop(0)

    monkeypatch.setattr(claude_code, "run_claude", fake)
    monkeypatch.setattr(claude_code, "find_binary", lambda: "claude")
    client = claude_code.ClaudeCodeClient(Config("claude_code", MODEL, provider="claude_code"), tmp_path)
    with pytest.raises(claude_code.UsageLimitReached):
        investigate(snap, client, Budget(3, 100_000), tmp_path / "run")
    result = investigate(snap, client, Budget(3, 100_000), tmp_path / "run")
    assert result["status"] == "answered" and result["cached_ai_calls"] == 1 and result["prompt_tokens"] == 300
    assert len(prompts) == 3 and '<data evidence_id="E1">' in prompts[-1]

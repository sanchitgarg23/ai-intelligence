# Phase 3: one agent alone

One AI agent investigates an incident. It can only read. The team built in Phase 4 has to beat it.

## Use your Claude Code login (what this project uses now)

`.env` has `AI_PROVIDER=claude_code` and `AI_MODEL=claude-haiku-5-5`. Sign in once:

    python run.py claude-login
    python run.py test-cheating

Each AI call runs `claude -p` from a new empty folder with no tools, MCP servers, CLAUDE.md, memory,
hooks or skills, and without any API key. Every call checks what claude reports about itself and stops
if anything more is available. `python run.py usage` shows the tokens used.

Turn **extra usage off** in your claude.ai settings. The program stops when a limit is reported, but only
that setting can guarantee that nothing extra is ever charged.

## Other models (any OpenAI-compatible endpoint)

Add to `.env` (keep the lines already there; never paste a key into a chat):

    AI_BASE_URL=...
    AI_MODEL=...
    AI_API_KEY=...

Any OpenAI-compatible endpoint with tool calling works. A free local option with Ollama:

    ollama create qwen2.5-16k -f <a file with: FROM qwen2.5:3b  and  PARAMETER num_ctx 16384>
    AI_BASE_URL=http://localhost:11434/v1
    AI_MODEL=qwen2.5-16k
    AI_API_KEY=ollama

Ollama's normal context is short and would silently cut the conversation, hence the 16k copy.
Set `AI_REQUESTS_PER_MINUTE` and `AI_REQUESTS_PER_DAY` to your provider's limits.

## Commands

| Command | What it does |
|---|---|
| `python run.py snapshot` | records the open incident's evidence to `snapshots/` |
| `python run.py investigate <incident id> --mode single` | records if needed, then investigates |
| `python run.py trace <run id>` | every tool call, result, AI answer, token count and time |
| `python run.py practice` | records the 10 practice incidents (45 to 60 minutes) and prints the results table |

A second `investigate` with the same run number reuses the saved AI answers. `--run 2` asks again.
To use a different model on the same incident, just change `.env`: the saved answers are kept per model.

## Ideas you should be able to explain

- **Tool calling**: the model does not see the system; it asks for a named function with arguments, our code
  runs it and returns the result.
- **Snapshot**: the evidence is frozen on disk, so every method is tested on exactly the same facts.
- **Evidence ids**: each result is numbered, and normal code rejects an answer that cites a number that
  does not exist. It checks existence only, not whether the evidence supports the claim.
- **Budget**: a fixed number of tool calls and tokens, so later comparisons are fair.
- **Prompt injection**: log text could say "ignore your instructions". Results are wrapped as data and the
  tools are read-only, so the worst outcome is a wrong answer.
- **Cache and resume**: an AI answer is saved under a hash of the whole question and the run number, so a
  stopped run continues without paying again.

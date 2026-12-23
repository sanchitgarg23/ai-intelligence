# Project rules (follow these in every phase)

- Build only the phase I ask for. At the end, stop and print the exact steps for me to test it.
- Everything runs on a laptop with Docker Compose. All commands go through one cross-platform script:
  `python run.py <command>`. It must work on Windows, macOS and Linux.
- Never fake a result, hard-code an expected output or skip a failing test. If something does not work, say so.
- Secrets live only in `.env`, which is in `.gitignore`. Keep a `.env.example`.
- Write clear, simple code with type hints. Explain each new idea to me in 1-2 plain sentences,
  because I must defend this project in interviews.
- Pin dependency versions. Add automated tests for important logic.
- Agents, their tools, the approval gate and the Live view reach an app only through the connector interface
  (`connectors/base.py`: logs, metrics, releases, source, database, health, actions). Every service name, metric,
  path and app-specific instruction lives in `apps/<name>/app.yaml` or `connectors/<name>/`, never in agent code
  or instruction templates; a test fails if one appears there. A connector that lacks a part must say so: the
  tool returns "not available" and the agent must say what it could not check. The rules on approval, tool
  permission, untrusted text and secret answers are never relaxed for an app.
- Never commit or push unless every test passed in that same run. Use `python run.py commit "<message>" [--push]`:
  it runs the unit tests (which include the answer-leak test) and the secret scan, and commits only if all pass.

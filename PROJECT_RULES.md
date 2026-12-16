# Project rules (follow these in every phase)

- Build only the phase I ask for. At the end, stop and print the exact steps for me to test it.
- Everything runs on a laptop with Docker Compose. All commands go through one cross-platform script:
  `python run.py <command>`. It must work on Windows, macOS and Linux.
- Never fake a result, hard-code an expected output or skip a failing test. If something does not work, say so.
- Secrets live only in `.env`, which is in `.gitignore`. Keep a `.env.example`.
- Write clear, simple code with type hints. Explain each new idea to me in 1-2 plain sentences,
  because I must defend this project in interviews.
- Pin dependency versions. Add automated tests for important logic.

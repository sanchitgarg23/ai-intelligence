"""`python run.py inspect <path>`: what a folder offers an investigation. It only reads; it runs nothing."""
import json
import os
import re
import subprocess
from pathlib import Path

SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__", ".next", "dist", "build", "target", "data"}
LANGUAGES = {".py": "Python", ".js": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript", ".go": "Go",
             ".java": "Java", ".rb": "Ruby", ".rs": "Rust", ".php": "PHP", ".cs": "C#", ".swift": "Swift"}
RUNNERS = ("docker-compose.yml", "docker-compose.yaml", "compose.yaml", "Dockerfile", "package.json",
           "requirements.txt", "pyproject.toml", "go.mod", "Makefile", "Procfile")
READY, ADD, MISSING = "ready", "can be added", "missing"


def files(root: Path) -> list[Path]:
    found = []
    for folder, folders, names in os.walk(root):
        folders[:] = [f for f in folders if f not in SKIP]
        found += [Path(folder) / n for n in names if not n.startswith(".env")]  # secrets are never opened
    return found


def text_of(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.stat().st_size < 1_000_000 else ""


def has(pattern: str, texts: list[str]) -> bool:
    return any(re.search(pattern, t, re.IGNORECASE) for t in texts)


def git_commits(root: Path) -> int:
    done = subprocess.run(["git", "rev-list", "--count", "HEAD"], cwd=root, capture_output=True, text=True,
                          env=os.environ | {"GIT_OPTIONAL_LOCKS": "0"})
    return int(done.stdout) if done.returncode == 0 else 0


def inspect(folder: str) -> list[tuple[str, str, str]]:
    """(item, ready / can be added / missing, what was found). These are clues from the files, not proof."""
    root = Path(folder).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"not a folder: {folder}")
    all_files = files(root)
    code = [p for p in all_files if p.suffix in LANGUAGES]
    texts = [text_of(p) for p in code]
    setup = [p for p in all_files if p.name in RUNNERS]
    setup_texts = [text_of(p) for p in setup]
    counts: dict[str, int] = {}
    for p in code:
        counts[LANGUAGES[p.suffix]] = counts.get(LANGUAGES[p.suffix], 0) + 1
    databases = [n for n, p in (("PostgreSQL", r"postgres|\bpg\b|asyncpg|psycopg"), ("MySQL", r"mysql"),
                                ("MongoDB", r"mongo"), ("Redis", r"redis"), ("SQLite", r"sqlite"))
                 if has(p, setup_texts)]
    structured = has(r"\b(pino|winston|structlog|zap\.|logrus|JsonFormatter|json\.dumps\(.*level)", texts + setup_texts)
    metrics = has(r"prometheus|opentelemetry|prom-client|statsd", texts + setup_texts)
    server = has(r"\.listen\(|uvicorn|flask|fastapi|express|http\.createServer|ListenAndServe", texts + setup_texts)
    commits = git_commits(root)
    outside = [n for n, p in (("paid AI", r"openai|anthropic|replicate|api-inference\.huggingface|generativelanguage"),
                              ("email or SMS", r"twilio|sendgrid|nodemailer|smtplib|mailgun|resend\("),
                              ("payments", r"stripe|razorpay|paypal")) if has(p, texts)]
    return [
        ("language", READY if counts else MISSING, ", ".join(f"{k} ({v} files)" for k, v in counts.items()) or "none"),
        ("how it runs", READY if setup else MISSING,
         ", ".join(sorted({p.relative_to(root).as_posix() for p in setup})[:8]) or "no run or build file"),
        ("server", READY if server else MISSING, "listens for requests" if server else "no server found"),
        ("database", READY if databases else MISSING, ", ".join(databases) or "none found"),
        ("structured logs", READY if structured else ADD, "found" if structured else "plain printing only"),
        ("metrics", READY if metrics else ADD, "found" if metrics else "none found"),
        ("git history", READY if commits > 1 else ADD, f"{commits} commits"),
        ("outside services", READY if not outside else ADD,
         "none seen" if not outside else "uses " + ", ".join(outside) + ": fake them on the copy"),
    ]


def report(folder: str) -> str:
    rows = inspect(folder)
    lines = [f"{item:<17} {state:<13} {detail}" for item, state, detail in rows]
    return "\n".join(lines) + "\n\nRead only: nothing in the folder was changed or run. These are clues from the files."


if __name__ == "__main__":
    import sys
    print(json.dumps(inspect(sys.argv[1])))

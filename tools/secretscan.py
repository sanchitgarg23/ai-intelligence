"""Looks through the whole git history (every branch and tag, every line ever added) for secrets."""
import re
import subprocess
from pathlib import Path

PATTERNS = {
    "Anthropic key": r"sk-ant-[A-Za-z0-9_\-]{20,}",
    "OpenAI-style key": r"\bsk-[A-Za-z0-9]{32,}",
    "Groq key": r"\bgsk_[A-Za-z0-9]{20,}",
    "GitHub token": r"\bgh[pousr]_[A-Za-z0-9]{30,}",
    "AWS access key": r"\bAKIA[0-9A-Z]{16}\b",
    "Slack token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    "Private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "Assigned secret": r"""(?i)\b(?:api[_-]?key|secret|token|passw(?:or)?d)\b\s*[:=]\s*['"][^'"\s]{12,}['"]""",
}
NEVER_COMMITTED = (r"(^|/)\.env$", r"\.pem$", r"(^|/)id_rsa", r"^lab/answers/", r"^runs/", r"^snapshots/", r"^data/")
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD", re.I)


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", check=True).stdout


def redact(text: str) -> str:
    return text[:4] + "***" if len(text) > 8 else "***"


def env_secrets(root: Path) -> dict[str, str]:
    """Values in the local .env that look secret. Only their names are ever printed."""
    path = root / ".env"
    found = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            value = value.strip().strip("'\"")
            if SECRET_NAME.search(name) and len(value) >= 8 and not line.startswith("#"):
                found[name.strip()] = value
    return found


def scan(root: Path) -> tuple[int, list[str]]:
    """(number of commits looked at, problems found). An empty list of problems means the history is clean."""
    problems: list[str] = []
    commits = git(root, "rev-list", "--all").split()
    if not commits:
        return 0, ["there is no commit to scan"]
    names = git(root, "log", "--all", "--name-only", "--format=").splitlines()
    for pattern in NEVER_COMMITTED:
        hit = sorted({n for n in names if re.search(pattern, n)})
        if hit:
            problems.append(f"a file that must never be committed is in the history: {hit[:3]}")
    patch = git(root, "log", "--all", "-p", "--no-color", "--format=commit %H")
    commit, path = "", ""
    local = env_secrets(root)
    for line in patch.splitlines():
        if line.startswith("commit "):
            commit = line[7:15]
        elif line.startswith("+++ "):
            path = line[6:]
        elif line.startswith("+") and not line.startswith("+++"):
            for name, pattern in PATTERNS.items():
                if match := re.search(pattern, line):
                    problems.append(f"{name} in {path} (commit {commit}): {redact(match.group(0))}")
            for variable, value in local.items():
                if value in line:
                    problems.append(f"the value of {variable} from your .env is in {path} (commit {commit})")
    return len(commits), sorted(set(problems))

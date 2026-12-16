"""Starting, stopping and resetting the Docker stack. Used by run.py and by the lab."""
import json
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

from tools import shoprepo
from tools.releases import ReleaseLog

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REPO = ROOT / "shop-repo"
TEMPLATE = ROOT / "shop-template"
RUNTIME = ROOT / "lab" / "runtime"
LOG = ReleaseLog(DATA)


def env_value(name: str, default: str) -> str:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == name:
                return value.strip() or default
    return default


def compose(*args: str, check: bool = True, quiet: bool = False, stdin: str | None = None) -> str:
    """Run docker compose. With quiet=True nothing is printed and the output is returned."""
    done = subprocess.run(["docker", "compose", *args], cwd=ROOT, text=True, input=stdin,
                          encoding="utf-8", errors="replace", capture_output=quiet)
    if check and done.returncode != 0:
        detail = (done.stderr or "").strip()[-800:]
        raise RuntimeError(f"docker compose {' '.join(args[:3])} failed (see above) {detail}")
    return done.stdout or ""


def require_tools() -> None:
    for tool in ("git", "docker"):
        if not shutil.which(tool):
            sys.exit(f"{tool} is not installed or not on the PATH.")
    if subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        sys.exit("Docker is not running. Start Docker Desktop, wait until it is ready, and try again.")


def prepare() -> None:
    """Create whatever a fresh clone does not have yet."""
    env = ROOT / ".env"
    if not env.exists():
        text = (ROOT / ".env.example").read_text(encoding="utf-8")
        env.write_text(text.replace("POSTGRES_PASSWORD=change-me", f"POSTGRES_PASSWORD={secrets.token_hex(16)}"),
                       encoding="utf-8")
        print("Created .env with a random database password.")
    for folder in (DATA / "logs", DATA / "state", DATA / "incidents", RUNTIME):
        folder.mkdir(parents=True, exist_ok=True)
    if not (REPO / ".git").exists() or not LOG.all():
        shoprepo.rebuild(TEMPLATE, REPO, LOG)


def up(quiet: bool = False) -> None:
    prepare()
    try:
        compose("up", "--detach", "--build", "--wait", "--remove-orphans", quiet=quiet)
    except RuntimeError as error:
        raise RuntimeError(f"{error}\nStartup failed. See: python run.py logs. After an update, or if an older "
                           "copy of this project ran here, run: python run.py reset") from error


def down(volumes: bool = False, quiet: bool = False) -> None:
    prepare()
    extra = ["--volumes"] if volumes else []
    compose("down", *extra, "--remove-orphans", "--timeout", "3", quiet=quiet)


def reset(quiet: bool = False, before_start: dict[str, dict[str, Any]] | None = None) -> None:
    """Back to the same clean state: empty database, template code, no logs or incidents."""
    down(volumes=True, quiet=quiet)
    for folder in (DATA, RUNTIME):
        shutil.rmtree(folder, ignore_errors=True)
        if folder.exists() and any(p.is_file() for p in folder.rglob("*")):
            sys.exit(f"Could not delete old files in {folder}. Delete that folder by hand and try again.")
    shoprepo.remove_tree(REPO)
    prepare()
    for component, settings in (before_start or {}).items():
        write_json(RUNTIME / f"{component}.json", settings)
    up(quiet=quiet)


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value), encoding="utf-8")
    temporary.replace(path)  # readers never see half a file


def wait_healthy(service: str, seconds: int = 40) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        found = compose("ps", "--all", "--format", "json", service, quiet=True)
        rows = [json.loads(line) for line in found.splitlines() if line.startswith("{")]
        if rows and rows[0].get("Health") == "healthy":
            return True
        if rows and rows[0].get("State") == "running" and not rows[0].get("Health"):
            return True  # a service without a health check
        if rows and rows[0].get("State") == "exited":
            return False
        time.sleep(1)
    return False


def restart(service: str, quiet: bool = False) -> None:
    if not quiet:
        print(f"Restarting {service} only...")
    compose("restart", "--timeout", "3", service, quiet=quiet)
    healthy = wait_healthy(service)
    if not quiet:
        print(f"{service} is running." if healthy
              else f"WARNING: {service} did not become healthy. See: python run.py logs --service {service}")


def psql(sql: str) -> str:
    return compose("exec", "-T", "postgres", "psql", "-U", "shop", "-d", "shop", "-v", "ON_ERROR_STOP=1",
                   "-tA", "-c", sql, quiet=True).strip()


def status() -> dict[str, Any]:
    url = f"http://localhost:{env_value('STATUS_PORT', '8080')}/api/status"
    with urllib.request.urlopen(url, timeout=3) as response:
        return json.load(response)

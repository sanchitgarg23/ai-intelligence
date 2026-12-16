#!/usr/bin/env python3
"""The one command line for the project: python run.py <command>"""
import argparse
import json
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import venv
from pathlib import Path

if sys.version_info < (3, 12):
    sys.exit("Python 3.12 or newer is needed.")

from tools import deploy as deploy_tool
from tools import logview, shoprepo
from tools.releases import SERVICES, ReleaseLog

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
REPO = ROOT / "shop-repo"
TEMPLATE = ROOT / "shop-template"
LOG = ReleaseLog(DATA)


def env_value(name: str, default: str) -> str:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            key, _, value = line.partition("=")
            if key.strip() == name:
                return value.strip() or default
    return default


def compose(*args: str, check: bool = True) -> int:
    code = subprocess.run(["docker", "compose", *args], cwd=ROOT).returncode
    if check and code != 0:
        sys.exit(f"docker compose {' '.join(args)} failed (see above)")
    return code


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
    for folder in ("logs", "state", "incidents"):
        (DATA / folder).mkdir(parents=True, exist_ok=True)
    if not (REPO / ".git").exists() or not LOG.all():
        shoprepo.rebuild(TEMPLATE, REPO, LOG)
        print("Built shop-repo from the clean template.")


def wait_healthy(service: str, seconds: int = 40) -> bool:
    deadline = time.time() + seconds
    while time.time() < deadline:
        found = subprocess.run(["docker", "compose", "ps", "--all", "--format", "json", service],
                               cwd=ROOT, capture_output=True, text=True)
        rows = [json.loads(line) for line in found.stdout.splitlines() if line.startswith("{")]
        if rows and rows[0].get("Health") == "healthy":
            return True
        if rows and rows[0].get("State") == "exited":
            return False
        time.sleep(1)
    return False


def restart(service: str) -> None:
    print(f"Restarting {service} only...")
    compose("restart", "--timeout", "3", service)
    if wait_healthy(service):
        print(f"{service} is running.")
    else:
        print(f"WARNING: {service} did not become healthy. See: python run.py logs --service {service}")


def cmd_up(_: argparse.Namespace) -> None:
    require_tools()
    prepare()
    if compose("up", "--detach", "--build", "--wait", "--remove-orphans", check=False) != 0:
        sys.exit("Startup failed. See: python run.py logs. If an older copy of this project ran on this "
                 "computer, its database has another password: python run.py reset fixes that.")
    print(f"\nShop is up.\n  Status page: http://localhost:{env_value('STATUS_PORT', '8080')}"
          f"\n  Shop API:    http://localhost:{env_value('SHOP_PORT', '8000')}/products"
          f"\n  Prometheus:  http://localhost:{env_value('PROMETHEUS_PORT', '9090')}"
          "\nNumbers appear on the status page after about 15 seconds.")


def cmd_down(_: argparse.Namespace) -> None:
    require_tools()
    prepare()
    compose("down", "--remove-orphans")


def cmd_reset(args: argparse.Namespace) -> None:
    """Back to the same clean state: empty database, template code, no logs or incidents."""
    require_tools()
    prepare()
    compose("down", "--volumes", "--remove-orphans", "--timeout", "3")
    shutil.rmtree(DATA, ignore_errors=True)
    if DATA.exists() and any(p.is_file() for p in DATA.rglob("*")):
        sys.exit(f"Could not delete old files in {DATA}. Delete that folder by hand and run reset again.")
    shoprepo.remove_tree(REPO)
    cmd_up(args)


def cmd_status(_: argparse.Namespace) -> None:
    require_tools()
    prepare()
    compose("ps", "--all", "--format", "table {{.Service}}\t{{.State}}\t{{.Status}}")
    url = f"http://localhost:{env_value('STATUS_PORT', '8080')}/api/status"
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            data = json.load(response)
    except (urllib.error.URLError, OSError):
        print("\nThe status page is not reachable. Is the shop up? (python run.py up)")
        return
    numbers = data["numbers"] or {}
    success, p95, traffic = numbers.get("success"), numbers.get("p95"), numbers.get("traffic")
    print("\nCheckout success:", "no data" if success is None else f"{success:.2%}")
    print("Response time p95:", "no data" if p95 is None else f"{p95:.3f}s")
    print("Traffic:", "no data" if traffic is None else f"{traffic:.1f} checkouts/s")
    open_incidents = [i for i in data["incidents"] if i["status"] == "open"]
    for incident in open_incidents:
        print(f"ALERT {incident['id']}: {'; '.join(incident['symptoms'])}")
    if not open_incidents:
        print("No open alert.")
    print("\nLatest releases:")
    for release in data["releases"][:5]:
        print(f"  {release['release_id']}  {release['service']:<10} {release['time']}  {release['message']}")


def cmd_deploy(args: argparse.Namespace) -> None:
    require_tools()
    prepare()
    for release in deploy_tool.deploy(REPO, LOG, args.message, restart, args.service):
        print(f"Released {release['release_id']} ({release['service']}): {release['message']}")


def cmd_rollback(args: argparse.Namespace) -> None:
    require_tools()
    prepare()
    release = deploy_tool.rollback(REPO, LOG, args.service, restart, args.to)
    print(f"Released {release['release_id']}: {release['message']}")


def cmd_logs(args: argparse.Namespace) -> None:
    logview.show(DATA / "logs", args.request, args.service, args.lines, args.follow)


def cmd_test(args: argparse.Namespace) -> None:
    """Run the tests in a private virtual environment, so nothing is installed system-wide."""
    environment = ROOT / ".venv"
    python = environment / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not python.exists():
        print("Creating .venv for tests...")
        venv.create(environment, with_pip=True)
    subprocess.run([str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                    "-r", str(ROOT / "requirements-dev.txt")], check=True)
    folder = "tests/live" if args.live else "tests/unit"
    sys.exit(subprocess.run([str(python), "-m", "pytest", folder, "-q"], cwd=ROOT).returncode)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python run.py", description="AI Incident Team")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, function, text in (("up", cmd_up, "start everything"), ("down", cmd_down, "stop everything"),
                                 ("reset", cmd_reset, "return to a clean, healthy state"),
                                 ("status", cmd_status, "show health, alerts and releases")):
        commands.add_parser(name, help=text).set_defaults(run=function)
    deploy = commands.add_parser("deploy", help="release the changes made in shop-repo")
    deploy.add_argument("service", nargs="?", choices=SERVICES)
    deploy.add_argument("-m", "--message", required=True)
    deploy.set_defaults(run=cmd_deploy)
    rollback = commands.add_parser("rollback", help="put a service back on an earlier release")
    rollback.add_argument("service", choices=SERVICES)
    rollback.add_argument("--to", help="release id, e.g. rel-0002 (default: the previous one)")
    rollback.set_defaults(run=cmd_rollback)
    logs = commands.add_parser("logs", help="show the JSON logs")
    logs.add_argument("--request", help="only lines of this request id, from all services")
    logs.add_argument("--service")
    logs.add_argument("-n", "--lines", type=int, default=30)
    logs.add_argument("-f", "--follow", action="store_true")
    logs.set_defaults(run=cmd_logs)
    test = commands.add_parser("test", help="run automated tests")
    test.add_argument("--live", action="store_true", help="tests that need the running shop")
    test.set_defaults(run=cmd_test)
    args = parser.parse_args()
    try:
        args.run(args)
    except (ValueError, RuntimeError) as error:
        sys.exit(f"Error: {error}")
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()

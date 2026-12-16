#!/usr/bin/env python3
"""The one command line for the project: python run.py <command>"""
import argparse
import json
import subprocess
import sys
import urllib.error
import venv

if sys.version_info < (3, 12):
    sys.exit("Python 3.12 or newer is needed.")

from lab import incident
from tools import deploy as deploy_tool
from tools import logview, stack
from tools.releases import SERVICES
from tools.stack import DATA, LOG, REPO, ROOT, env_value


def show_addresses() -> None:
    print(f"\nShop is up.\n  Status page: http://localhost:{env_value('STATUS_PORT', '8080')}"
          f"\n  Shop API:    http://localhost:{env_value('SHOP_PORT', '8000')}/products"
          f"\n  Prometheus:  http://localhost:{env_value('PROMETHEUS_PORT', '9090')}"
          "\nNumbers appear on the status page after about 15 seconds.")


def cmd_up(_: argparse.Namespace) -> None:
    stack.require_tools()
    stack.up()
    show_addresses()


def cmd_down(_: argparse.Namespace) -> None:
    stack.require_tools()
    stack.down()


def cmd_reset(_: argparse.Namespace) -> None:
    stack.require_tools()
    stack.reset()
    show_addresses()


def cmd_status(_: argparse.Namespace) -> None:
    stack.require_tools()
    stack.prepare()
    stack.compose("ps", "--all", "--format", "table {{.Service}}\t{{.State}}\t{{.Status}}")
    try:
        data = stack.status()
    except (urllib.error.URLError, OSError):
        print("\nThe status page is not reachable. Is the shop up? (python run.py up)")
        return
    numbers = data["numbers"] or {}
    success, p95, traffic = numbers.get("success"), numbers.get("p95"), numbers.get("traffic")
    print("\nCheckout success:", "no data" if success is None else f"{success:.2%}")
    print("Response time p95:", "no data" if p95 is None else f"{p95:.3f}s")
    print("Traffic:", "no data" if traffic is None else f"{traffic:.1f} checkouts/s")
    open_incidents = [i for i in data["incidents"] if i["status"] == "open"]
    for found in open_incidents:
        print(f"ALERT {found['id']}: {'; '.join(found['symptoms'])}")
    if not open_incidents:
        print("No open alert.")
    print("\nLatest releases:")
    for release in data["releases"][:5]:
        print(f"  {release['release_id']}  {release['service']:<10} {release['time']}  {release['message']}")


def cmd_deploy(args: argparse.Namespace) -> None:
    stack.require_tools()
    stack.prepare()
    for release in deploy_tool.deploy(REPO, LOG, args.message, stack.restart, args.service):
        print(f"Released {release['release_id']} ({release['service']}): {release['message']}")


def cmd_rollback(args: argparse.Namespace) -> None:
    stack.require_tools()
    stack.prepare()
    release = deploy_tool.rollback(REPO, LOG, args.service, stack.restart, args.to)
    print(f"Released {release['release_id']}: {release['message']}")


def cmd_logs(args: argparse.Namespace) -> None:
    logview.show(DATA / "logs", args.request, args.service, args.lines, args.follow)


def cmd_break(args: argparse.Namespace) -> None:
    stack.require_tools()
    if args.random:
        chosen = incident.pick_random(args.group)
    elif args.fault and args.version:
        from lab.plan import scenario
        chosen = scenario(args.group, args.fault, args.version)
    else:
        sys.exit("Use either --random, or --fault together with --version.")
    print("This takes 3 to 6 minutes.")
    answer = incident.create(chosen, lambda text: print(text, flush=True))
    print(f"\nALERT. Incident id: {answer['incident_id']}"
          f"\nInvestigate with the status page, 'python run.py logs' and shop-repo."
          f"\nThen check your guess: python run.py reveal {answer['incident_id']}")


def cmd_reveal(args: argparse.Namespace) -> None:
    print(json.dumps(incident.reveal(args.incident_id), indent=2))


def test_python() -> str:
    """A private virtual environment for tests, so nothing is installed system-wide."""
    environment = ROOT / ".venv"
    python = environment / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not python.exists():
        print("Creating .venv for tests...", flush=True)
        venv.create(environment, with_pip=True)
    subprocess.run([str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                    "-r", str(ROOT / "requirements-dev.txt")], check=True)
    return str(python)


def cmd_test(args: argparse.Namespace) -> None:
    folder = "tests/live" if args.live else "tests/unit"
    sys.exit(subprocess.run([test_python(), "-m", "pytest", folder, "-q"], cwd=ROOT).returncode)


def cmd_check_faults(args: argparse.Namespace) -> None:
    stack.require_tools()
    command = [test_python(), "-m", "pytest", "tests/faults", "-v", "-s", "--tb=short"]
    if args.only:
        command += ["-k", " or ".join(args.only)]
    sys.exit(subprocess.run(command, cwd=ROOT).returncode)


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
    breaker = commands.add_parser("break", help="create an incident whose cause is hidden")
    breaker.add_argument("--group", choices=("practice", "test"), default="practice")
    breaker.add_argument("--random", action="store_true")
    breaker.add_argument("--fault", help="fault id")
    breaker.add_argument("--version", choices=("A", "B", "C"))
    breaker.set_defaults(run=cmd_break)
    reveal = commands.add_parser("reveal", help="show the true answer of an incident")
    reveal.add_argument("incident_id")
    reveal.set_defaults(run=cmd_reveal)
    check = commands.add_parser("check-faults", help="prove that all faults work (30 to 45 minutes)")
    check.add_argument("--only", nargs="+", help="only these fault ids")
    check.set_defaults(run=cmd_check_faults)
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

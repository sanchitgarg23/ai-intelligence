#!/usr/bin/env python3
"""The one command line for the project: python run.py <command>"""
import argparse
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path
import urllib.error
import venv

if sys.version_info < (3, 12):
    sys.exit("Python 3.12 or newer is needed.")

import connectors
from investigation import claude_code, runner, snapshot
from investigation.ai import AIError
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


def cmd_snapshot(args: argparse.Namespace) -> None:
    stack.require_tools()
    folder = snapshot.capture(args.incident_id)
    print(f"Saved snapshot of {folder.name} in snapshots/{folder.name}/")


def cmd_investigate(args: argparse.Namespace) -> None:
    answer_file = incident.ANSWERS / f"{args.incident_id}.json"
    if answer_file.exists() and json.loads(answer_file.read_text())["group"] != "practice":
        sys.exit("That is a test incident. It stays closed until the final evaluation.")
    if args.mode == "team":
        use_venv()
    identifier, result = runner.run(args.incident_id, args.mode, args.run_number)
    print(json.dumps(result, indent=2))
    print(f"\nRead the full record: python run.py trace {identifier}")


def use_venv() -> None:
    """The team needs LangGraph, which is installed in .venv: run the same command again in there."""
    if Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
        sys.exit(subprocess.run([test_python(), str(ROOT / "run.py"), *sys.argv[1:]], cwd=ROOT).returncode)


def cmd_compare(args: argparse.Namespace) -> None:
    print(runner.compare(args.incident_id))


def cmd_incident(args: argparse.Namespace) -> None:
    stack.require_tools()
    use_venv()
    answer_file = incident.ANSWERS / f"{args.incident_id}.json"
    if answer_file.exists() and json.loads(answer_file.read_text())["group"] != "practice":
        sys.exit("That is a test incident. It stays closed until the final evaluation.")
    from recovery import app
    app.serve(args.incident_id, args.mode, not args.no_browser)


def cmd_audit(_: argparse.Namespace) -> None:
    from recovery.audit import Audit
    audit = Audit(ROOT / "runs" / "audit.jsonl")
    for entry in audit.entries():
        print(f"{entry['time']}  {entry['incident']}  {entry['event']:<9} by {entry['who']}: "
              f"{entry.get('action', '')}  {entry.get('result', '')}")
    print("The record is intact." if audit.intact() else "WARNING: the record was edited or damaged.")


def cmd_check_recovery(args: argparse.Namespace) -> None:
    stack.require_tools()
    command = [test_python(), "-m", "pytest", "tests/recovery", "-v", "-s", "--tb=short"]
    if args.only:
        command += ["-k", " or ".join(args.only)]
    sys.exit(subprocess.run(command, cwd=ROOT).returncode)


def cmd_eval(args: argparse.Namespace) -> None:
    os.environ["EVAL_ROUND"] = args.round
    use_venv()
    from evaluation import run as evaluation
    evaluation.evaluate()


def cmd_report(args: argparse.Namespace) -> None:
    os.environ["EVAL_ROUND"] = args.round
    use_venv()
    from evaluation import report
    print(report.build().split("## Every incident")[0])


def cmd_readme(args: argparse.Namespace) -> None:
    from dashboard import readme
    readme.write()
    print("README.md results paragraph rebuilt from lab/results/.")


def cmd_dashboard(args: argparse.Namespace) -> None:
    import webbrowser
    use_venv()
    if args.incident_id:
        answer_file = incident.ANSWERS / f"{args.incident_id}.json"
        if answer_file.exists() and json.loads(answer_file.read_text())["group"] != "practice":
            sys.exit("That is a test incident. It stays closed until the final evaluation.")
    from dashboard import server
    from dashboard.live import Live
    live = Live(args.incident_id, args.mode)
    httpd, _ = server.make_server(live, args.port)
    address = f"http://127.0.0.1:{httpd.server_port}/"
    print(f"Dashboard: {address}\nReplay and Results work without Docker. Nothing runs on the shop until you click "
          "Approve. Press Ctrl+C to close it.")
    if args.incident_id:
        live.start()
    if not args.no_browser:
        webbrowser.open(address)
    httpd.serve_forever()


def cmd_record(args: argparse.Namespace) -> None:
    from dashboard import site
    print(f"Saved {site.record(args.incident_id, args.round)}")


def cmd_build_site(args: argparse.Namespace) -> None:
    from dashboard import site
    out = site.build_site(Path(args.out).resolve() if args.out else site.DEFAULT_OUT)
    problems = site.check_site(out)
    if problems:
        sys.exit("The static site is NOT safe to publish:\n  " + "\n  ".join(problems))
    print(f"Built {out}. Open index.html in a browser (it works offline), or upload the folder to free static hosting.")


def cmd_interview(_: argparse.Namespace) -> None:
    from dashboard import interview
    interview.write()
    print("INTERVIEW.md rebuilt from docs/interview.template.md and lab/results/.")


def cmd_scan_secrets(_: argparse.Namespace) -> None:
    from tools import secretscan
    commits, problems = secretscan.scan(ROOT)
    print(f"Looked at every line added in {commits} commits (all branches and tags).")
    if problems:
        sys.exit("SECRETS FOUND (values are hidden):\n  " + "\n  ".join(problems))
    print("No secret found: no key pattern, no .env or answer file, and no value from your .env.")


def cmd_commit(args: argparse.Namespace) -> None:
    from tools import safe_commit
    sys.exit(safe_commit.commit(args.message, args.push))


def cmd_inspect(args: argparse.Namespace) -> None:
    from tools import inspect_app
    print(inspect_app.report(args.path))


def cmd_connect(args: argparse.Namespace) -> None:
    from tools import connect_app
    print(connect_app.connect(args.app_yaml))


def cmd_trace(args: argparse.Namespace) -> None:
    print(runner.trace_file(args.run_id).read_text(encoding="utf-8"))


def cmd_practice(args: argparse.Namespace) -> None:
    from lab import practice
    if len(practice.recorded()) < 10:
        stack.require_tools()
        practice.capture_all()
    if not args.record_only:
        if args.mode == "team":
            use_venv()
        print("\n" + practice.investigate_all(args.run_number, args.mode))


def cmd_claude_login(_: argparse.Namespace) -> None:
    """Sign the claude program in with your own plan. Opens your browser."""
    binary = claude_code.find_binary()
    subprocess.run([binary, "auth", "login", "--claudeai"], env=claude_code.clean_environment())


def cmd_test_cheating(_: argparse.Namespace) -> None:
    sys.exit(subprocess.run([test_python(), "-m", "pytest", "tests/cheat", "-v", "-s", "--tb=short"],
                            cwd=ROOT).returncode)


def cmd_usage(_: argparse.Namespace) -> None:
    print(runner.usage_summary())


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


def build_parser() -> argparse.ArgumentParser:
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
    snap = commands.add_parser("snapshot", help="record the evidence of an incident")
    snap.add_argument("incident_id", nargs="?", help="default: the open incident")
    snap.set_defaults(run=cmd_snapshot)
    look = commands.add_parser("investigate", help="let the AI agent find the cause (reads only)")
    look.add_argument("incident_id")
    look.add_argument("--mode", choices=("single", "team"), default="single")
    look.add_argument("--run", type=int, default=1, dest="run_number", help="a new number asks the AI again")
    look.set_defaults(run=cmd_investigate)
    trace = commands.add_parser("trace", help="show what the agent did")
    trace.add_argument("run_id")
    trace.set_defaults(run=cmd_trace)
    practice = commands.add_parser("practice", help="all 10 practice incidents and a table of results")
    practice.add_argument("--record-only", action="store_true", help="only record the incidents (needs no AI)")
    practice.add_argument("--run", type=int, default=1, dest="run_number")
    practice.add_argument("--mode", choices=("single", "team"), default="single")
    practice.set_defaults(run=cmd_practice)
    both = commands.add_parser("compare", help="single agent and team answers side by side")
    both.add_argument("incident_id")
    both.set_defaults(run=cmd_compare)
    desk = commands.add_parser("incident", help="open the approval page of an incident")
    desk.add_argument("incident_id")
    desk.add_argument("--mode", choices=("team", "single"), default="team")
    desk.add_argument("--no-browser", action="store_true")
    desk.set_defaults(run=cmd_incident)
    commands.add_parser("audit", help="who proposed, approved and ran what").set_defaults(run=cmd_audit)
    recheck = commands.add_parser("check-recovery", help="approve the right fix for every fault (about 1 hour)")
    recheck.add_argument("--only", nargs="+")
    recheck.set_defaults(run=cmd_check_recovery)
    final = commands.add_parser("eval", help="the final evaluation on the 30 test incidents (many hours)")
    final.add_argument("--resume", action="store_true", help="continue after a stop (finished work is always kept)")
    final.add_argument("--round", choices=("v1", "v2"), default="v2", help="v1 is finished; v2 uses new incidents")
    final.set_defaults(run=cmd_eval)
    rebuild = commands.add_parser("report", help="rebuild the report from saved runs")
    rebuild.add_argument("--round", choices=("v1", "v2"), default="v2")
    rebuild.set_defaults(run=cmd_report)
    commands.add_parser("readme", help="rewrite the results paragraph of README.md from lab/results/").set_defaults(run=cmd_readme)
    board = commands.add_parser("dashboard", help="Live, Replay and Results in one page (Live needs the shop)")
    board.add_argument("incident_id", nargs="?", help="start investigating this practice incident at once")
    board.add_argument("--mode", choices=("team", "single"), default="team")
    board.add_argument("--port", type=int, default=int(env_value("DASHBOARD_PORT", "8091")))
    board.add_argument("--no-browser", action="store_true")
    board.set_defaults(run=cmd_dashboard)
    saved = commands.add_parser("record", help="save a finished team investigation as a Replay recording")
    saved.add_argument("incident_id")
    saved.add_argument("--round", choices=("round1", "round2"), default="round2")
    saved.set_defaults(run=cmd_record)
    static = commands.add_parser("build-site", help="build the static site (Replay and Results) for free hosting")
    static.add_argument("--out", help="folder to build into (default: site/)")
    static.set_defaults(run=cmd_build_site)
    commands.add_parser("interview", help="rewrite INTERVIEW.md from its template and lab/results/").set_defaults(run=cmd_interview)
    commands.add_parser("scan-secrets", help="search the whole git history for keys and secrets").set_defaults(run=cmd_scan_secrets)
    commands.add_parser("claude-login", help="sign claude in with your plan").set_defaults(run=cmd_claude_login)
    commands.add_parser("test-cheating", help="prove the model cannot read the answers").set_defaults(run=cmd_test_cheating)
    commands.add_parser("usage", help="tokens used by saved AI answers").set_defaults(run=cmd_usage)
    test = commands.add_parser("test", help="run automated tests")
    test.add_argument("--live", action="store_true", help="tests that need the running shop")
    test.set_defaults(run=cmd_test)
    save = commands.add_parser("commit", help="commit only if all unit tests, the leak test and the secret scan pass")
    save.add_argument("message")
    save.add_argument("--push", action="store_true", help="push the current branch after the commit")
    save.set_defaults(run=cmd_commit)
    look_at = commands.add_parser("inspect", help="what a folder offers an investigation (reads only)")
    look_at.add_argument("path")
    look_at.set_defaults(run=cmd_inspect)
    join = commands.add_parser("connect", help="check an app's app.yaml and connector (reads only)")
    join.add_argument("app_yaml")
    join.set_defaults(run=cmd_connect)
    for sub in commands.choices.values():
        sub.add_argument("--app", default=None, metavar="NAME",
                         help=f"which app to work on (default: {connectors.default_name()})")
    return parser


# These are built for the default app. A second app supplies its own versions in lab/<name>/cli.py.
DEFAULT_APP_ONLY = ("up", "down", "reset", "status", "deploy", "rollback", "logs", "break", "reveal",
                    "check-faults", "practice", "check-recovery", "eval", "report", "record")


def lifecycle_of(name: str) -> dict:
    """A second app's own start, break and evaluation commands, if lab/<name>/cli.py exists."""
    if not (ROOT / "lab" / name / "cli.py").exists():
        return {}
    module = importlib.import_module(f"lab.{name}.cli")
    return {"commands": module.COMMANDS, "team": module.NEEDS_TEAM}


def main() -> None:
    args = build_parser().parse_args()
    try:
        app = connectors.use(args.app)
        lifecycle = lifecycle_of(app.name) if app.name != connectors.default_name() else {}
        if args.command in lifecycle.get("commands", {}):
            if args.command in lifecycle["team"]:
                use_venv()
            lifecycle["commands"][args.command](args)
            return
        if args.command in DEFAULT_APP_ONLY and app.name != connectors.default_name():
            raise ValueError(f"'{args.command}' is only available for the app {connectors.default_name()!r}: "
                             f"{app.name!r} has no code for it.")
        args.run(args)
    except (ValueError, RuntimeError, AIError) as error:
        sys.exit(f"Error: {error}")
    except KeyboardInterrupt:
        print("\nStopped. Run the same command again to continue.")
        sys.exit(130)


if __name__ == "__main__":
    main()

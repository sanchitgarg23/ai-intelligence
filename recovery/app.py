"""Puts the pieces together for `python run.py incident <id>`."""
import json
import webbrowser
from typing import Any

import connectors
from investigation import runner, snapshot
from investigation.agent import Budget, investigate
from investigation.ai import Config
from recovery import web
from recovery.audit import Audit
from recovery.desk import Desk
from recovery.gate import Gate
from tools import stack

AUDIT = runner.RUNS / "audit.jsonl"   # kept when the app is reset


def next_number(incident_id: str, mode: str) -> int:
    """The first run without an answer, so a stopped run continues and reuses its saved AI calls."""
    number = 1
    while (runner.RUNS / runner.run_id(incident_id, mode, number) / "answer.json").exists():
        number += 1
    return number


def latest(incident_id: str, mode: str) -> tuple[str, dict[str, Any]] | None:
    files = sorted(runner.RUNS.glob(f"{incident_id}-{mode}-*/answer.json"), key=lambda f: f.stat().st_mtime)
    if not files:
        return None
    return files[-1].parent.name, json.loads(files[-1].read_text(encoding="utf-8"))


def run_investigation(incident_id: str, mode: str, note: str = "", after_action: bool = False,
                      ) -> tuple[str, dict[str, Any]]:
    number = next_number(incident_id, mode)
    name = incident_id
    if after_action:  # new evidence: record the app as it is now, beside the first record
        name = f"{incident_id}-after{number}"
        snapshot.capture(incident_id, name)
    elif not (snapshot.SNAPSHOTS / incident_id / "incident.json").exists():
        snapshot.capture(incident_id)
    identifier = runner.run_id(incident_id, mode, number)
    method = investigate
    if mode == "team":
        from investigation.team import investigate_team as method
    answer = method(snapshot.load(name), runner.make_client(Config.from_env()), Budget.from_env(),
                    runner.RUNS / identifier, number, feedback=note)
    return identifier, answer


def serve(incident_id: str, mode: str, open_browser: bool = True) -> None:
    snapshot.find_incident(incident_id)  # the app must know this incident
    world = connectors.active().connector.world()
    found = latest(incident_id, mode)
    if not found:
        print(f"No {mode} answer yet: the agents are investigating (this takes a few minutes)...", flush=True)
        found = run_investigation(incident_id, mode)
    elif not (snapshot.SNAPSHOTS / incident_id / "incident.json").exists():
        snapshot.capture(incident_id)
    desk = Desk(incident_id, *found, world, Gate(world, Audit(AUDIT)),
                lambda note, after: run_investigation(incident_id, mode, note, after))
    server, _ = web.make_server(desk, runner.RUNS, int(stack.env_value("INCIDENT_PORT", "8090")))
    address = f"http://127.0.0.1:{server.server_port}/"
    print(f"Incident page: {address}\nNothing runs until you click Approve. Press Ctrl+C to close the page.")
    if open_browser:
        webbrowser.open(address)
    server.serve_forever()

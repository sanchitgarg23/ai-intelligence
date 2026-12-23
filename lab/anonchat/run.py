"""Starts, cleans and breaks the copy of the second app, and keeps each true answer in lab/answers/."""
import json
import random
import shutil
import sys
import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

import connectors
from connectors import App
from connectors.anonchat import releases
from connectors.anonchat.paths import compose, lab_dir, run
from investigation import snapshot
from lab.anonchat.faults import FAULTS, harmless_release
from lab.incident import ANSWERS
from recovery import watch as watching
from tools.project import ROOT

sys.path.append(str(ROOT / "platform"))
from monitor.alerts import Alerter  # noqa: E402  (the same alert rules as the shop's monitor)


def app() -> App:
    return connectors.load("anonchat")


def initial_releases() -> None:
    spec = app().spec
    if not releases.all_releases(spec):
        for service in releases.FOLDERS:
            releases.record(spec, service, "Initial version", "deploy", "")


def up() -> None:
    initial_releases()
    compose(app().spec, "up", "-d", "--wait")


def down() -> None:
    compose(app().spec, "down", "--volumes")


def reset() -> None:
    """A clean copy: the instrumented code of branch phase9, no releases, incidents, logs or stored data."""
    spec = app().spec
    branch = run(spec, "git", "branch", "--show-current")
    if branch != "lab-run" and run(spec, "git", "status", "--porcelain"):
        raise RuntimeError("the copy has changes that are not committed; commit them on phase9 first")
    down()
    run(spec, "git", "checkout", "-q", "-f", "-B", "lab-run", "phase9")
    data = lab_dir(spec) / "data"
    shutil.rmtree(data, ignore_errors=True)
    for log in (lab_dir(spec) / "app" / spec.locations["logs"]).glob("*.jsonl"):
        log.write_text("", encoding="utf-8")
    up()


def wait_healthy(seconds: float = 10, timeout: float = 90) -> None:
    world, deadline, since = app().connector.world(), time.time() + timeout, None
    while time.time() < deadline:
        since = (since or time.time()) if watching.is_good(world.numbers(), app().spec) else None
        if since and time.time() - since >= seconds:
            return
        time.sleep(2)
    raise RuntimeError("the app did not become healthy")


def wait_for_incident(timeout: float = 180) -> dict[str, Any]:
    spec, world = app().spec, app().connector.world()
    alerter = Alerter(rules={"health": spec.health, "alert": spec.alert})
    deadline = time.time() + timeout
    while time.time() < deadline:
        if found := alerter.observe(time.time(), **world.numbers()):
            folder = lab_dir(spec) / spec.locations["incidents"]
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{found['id']}.json").write_text(json.dumps(found, indent=2), encoding="utf-8")
            return found
        time.sleep(2)
    raise RuntimeError("no alert: this fault did not work")


def create(fault_id: str, group: str, say: Callable[[str], None] = print) -> dict[str, Any]:
    """Break a clean copy and wait for the alert. Says nothing that would give the cause away."""
    fault = FAULTS[fault_id]
    say("Resetting to a clean, healthy copy...")
    reset()
    wait_healthy()
    say("Letting normal traffic run...")
    time.sleep(random.Random(int(fault_id[1:])).randint(90, 130))
    if fault.harmless_release_first:
        harmless_release(app().spec)
        time.sleep(60)
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    say("The incident has started. Waiting for the alert (up to 3 minutes)...")
    before = len(releases.all_releases(app().spec))
    fault.start(app().spec)
    incident = wait_for_incident()
    made = releases.all_releases(app().spec)[before:]
    answer = {"incident_id": incident["id"], "group": group, "app": "anonchat", "fault": fault.id,
              "release_caused": fault.release, "cause": fault.cause, "affected_service": fault.services[0],
              "started_at": started, "alerted_at": incident["alerted_at"], "symptoms": incident["symptoms"],
              "bad_release": made[-1]["release_id"] if made else None, "correct_fix": {"action": fault.fix_action}}
    ANSWERS.mkdir(exist_ok=True)
    (ANSWERS / f"{incident['id']}.json").write_text(json.dumps(answer, indent=2), encoding="utf-8")
    return answer


def record(incident_id: str) -> str:
    time.sleep(20)
    return snapshot.capture(incident_id, app=app()).name

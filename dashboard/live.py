"""The state behind the Live view: the app's numbers, the investigation as it is written, and the approval desk."""
import json
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

import connectors
from dashboard import recording
from investigation import runner, snapshot
from lab import incident
from recovery import app
from recovery import watch as watching
from recovery import gate as gates
from recovery.audit import Audit
from recovery.desk import Desk
from recovery.gate import Gate
from recovery.web import needs


def health_view(numbers: dict[str, Any]) -> dict[str, Any]:
    """The app's health numbers with their labels and limits, so the page hard-codes none of them."""
    spec = connectors.active().spec
    items = [{"label": n["label"], "format": n["format"], "value": numbers.get(n["key"])} for n in spec.health]
    lines = [{"label": n["label"], "format": n["format"], "needs": needs(n),
              "limit": next(iter(n["recovered"].values()))} for n in watching.ruled(spec)]
    return {"reachable": bool(numbers), "good": watching.is_good(numbers, spec), "items": items, "lines": lines,
            "rules": " and ".join(f"{line['label']} {line['needs']}" for line in lines),
            "hold_seconds": spec.recovery["hold_seconds"]}


def is_test_incident(incident_id: str) -> bool:
    """Same rule as `python run.py incident`: only practice incidents may be investigated by hand."""
    path = incident.ANSWERS / f"{incident_id}.json"
    return path.exists() and json.loads(path.read_text(encoding="utf-8"))["group"] != "practice"


class Live:
    def __init__(self, incident_id: str | None, mode: str = "team", world: Any = None) -> None:
        self.wanted, self.mode = incident_id, mode
        self.world = world or connectors.active().connector.world()
        self.series: deque[list[float | None]] = deque(maxlen=400)
        self.desk: Desk | None = None
        self.run_id = ""
        self.phase, self.message = "", ""
        self.lock = threading.Lock()
        self.cache: tuple[float, list[dict[str, Any]], dict[str, Any]] = (0.0, [], {})
        threading.Thread(target=self._sample, daemon=True).start()

    # ---- the app ----------------------------------------------------------------------------------
    def _sample(self) -> None:
        while True:
            numbers = self.world.numbers()
            self.series.append([time.time(), *(numbers.get(n["key"]) for n in watching.ruled())])
            time.sleep(3)

    def incident_id(self) -> str | None:
        try:
            return self.wanted or self.world.open_incident()
        except (OSError, ValueError):  # the app is not running
            return None

    # ---- starting ----------------------------------------------------------------------------------
    def start(self) -> None:
        """Investigate the incident, then put it on the desk. Only a click on the page calls this."""
        with self.lock:
            incident_id = self.incident_id()
            if not incident_id:
                raise gates.Refused("there is no open incident")
            if is_test_incident(incident_id):
                raise gates.Refused("that is a test incident; it stays closed until the final evaluation")
            if self.phase == "investigating" or self.desk:
                raise gates.Refused("the investigation has already started")
            self.phase, self.message = "investigating", ""
        threading.Thread(target=self._investigate, args=(incident_id,), daemon=True).start()

    def _investigate(self, incident_id: str) -> None:
        try:
            snapshot.find_incident(incident_id)
            found = app.latest(incident_id, self.mode)
            if not found:
                self.run_id = runner.run_id(incident_id, self.mode, app.next_number(incident_id, self.mode))
                found = app.run_investigation(incident_id, self.mode)
            elif not (snapshot.SNAPSHOTS / incident_id / "incident.json").exists():
                snapshot.capture(incident_id)
            self.desk = Desk(incident_id, *found, self.world, Gate(self.world, Audit(app.AUDIT)),
                             lambda note, after: app.run_investigation(incident_id, self.mode, note, after))
            self.phase = ""
        except Exception as error:  # shown on the page; nothing is run on the app
            self.phase, self.message = "stopped", str(error)[:500]

    # ---- reading -----------------------------------------------------------------------------------
    def _events(self) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        run_id = self.desk.run_id if self.desk else self.run_id
        folder = runner.RUNS / run_id if run_id else None
        trace = folder / "trace.md" if folder else None
        if not trace or not trace.exists():
            return [], {}
        stamp = trace.stat().st_mtime
        if self.cache[0] != stamp or not self.cache[1]:
            assert folder is not None
            self.cache = (stamp, recording.parse_trace(trace.read_text(encoding="utf-8")),
                          recording.read_evidence(folder))
        return self.cache[1], self.cache[2]

    def state(self) -> dict[str, Any]:
        numbers = self.world.numbers()
        health = health_view(numbers)
        spec = connectors.active().spec
        about = {"name": spec.name, "title": spec.title, "start": spec.hints.get("start", ""),
                 "break": spec.hints.get("break", "")}
        incident_id = self.incident_id()
        out: dict[str, Any] = {"app": about, "health": health, "series": list(self.series), "incident": None, "events": [],
                               "evidence": {}, "answer": None, "proposal": None, "reverse": None, "progress": {}}
        if not incident_id:
            return out
        desk = self.desk
        phase = desk.phase if desk else (self.phase or "not started")
        message = desk.message if desk else self.message
        out["incident"] = {"id": incident_id, "phase": phase, "message": message,
                           "can_start": desk is None and self.phase != "investigating"}
        out["events"], out["evidence"] = self._events()
        if desk:
            out["answer"] = {k: desk.answer.get(k) for k in ("root_cause_category", "affected_service", "confidence",
                                                             "explanation", "evidence_ids")}
            out["progress"] = dict(desk.progress)
            proposal = desk.proposal
            risk, undo = gates.ABOUT.get(proposal.action, ("", ""))
            out["proposal"] = {"id": proposal.id, "text": proposal.text, "problem": proposal.problem,
                               "risk": risk, "undo": undo}
            if offer := desk.reverse_offer():
                out["reverse"] = {"id": offer.id, "text": offer.text}
        return out

    # ---- your decision -----------------------------------------------------------------------------
    def approve(self, proposal_id: str) -> None:
        if not self.desk:
            raise gates.Refused("there is nothing to approve yet")
        self.desk.approve(proposal_id)

    def reject(self, proposal_id: str, reason: str) -> None:
        if not self.desk:
            raise gates.Refused("there is nothing to reject yet")
        self.desk.reject(proposal_id, reason)


def runs_folder() -> Path:
    return runner.RUNS

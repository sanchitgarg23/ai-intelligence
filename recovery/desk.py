"""One incident on your desk: the answer, the proposal, your decision and what happened next."""
import getpass
import json
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import connectors
from recovery import gate as gates
from recovery import watch as watching

# investigate(reason, after_action) -> (run id, answer)
Investigate = Callable[[str, bool], tuple[str, dict[str, Any]]]
BUSY = ("running", "watching", "investigating")


class Desk:
    def __init__(self, incident_id: str, run_id: str, answer: dict[str, Any], world: Any, gate: gates.Gate,
                 investigate: Investigate, watch: Callable[..., dict[str, Any]] = watching.watch,
                 who: str = "") -> None:
        self.incident_id, self.run_id, self.answer = incident_id, run_id, answer
        self.world, self.gate, self.investigate, self.watch = world, gate, investigate, watch
        self.who = who or getpass.getuser()
        self.phase, self.message = "waiting for you", ""
        self.progress: dict[str, Any] = {}
        self.done: gates.Proposal | None = None   # the action that ran, so it can be reversed
        self.looked_again = False
        self.lock = threading.Lock()
        self.worker: threading.Thread | None = None
        self.proposal = self._propose()

    def _propose(self) -> gates.Proposal:
        proposal = gates.build(self.answer, self.incident_id, self.run_id, self.world)
        self.gate.audit.add("proposed", self.incident_id, f"AI agents ({self.answer.get('model', '?')})",
                            action=proposal.text, result=proposal.problem)
        return proposal

    def _start(self, job: Callable[[], None], phase: str) -> None:
        self.phase = phase

        def guarded() -> None:
            try:
                job()
            except Exception as error:  # shown on the page; nothing further is run
                self.phase, self.message = "stopped", str(error)[:500]

        self.worker = threading.Thread(target=guarded, daemon=True)
        self.worker.start()

    def _current(self, shown: gates.Proposal) -> gates.Proposal:
        """The same proposal rebuilt from the app as it is now, so a change is noticed."""
        if shown.reversing:
            return shown
        return gates.build(self.answer, self.incident_id, self.run_id, self.world)

    def reverse_offer(self) -> gates.Proposal | None:
        if self.done and self.phase == "not recovered" and self.done.action in gates.REVERSIBLE:
            return replace(self.done, reversing=True)
        return None

    def approve(self, shown_id: str) -> None:
        with self.lock:
            if self.phase in BUSY:
                raise gates.Refused("something is already running")
            offer = self.reverse_offer()
            reversing = offer is not None and shown_id == offer.id
            if not reversing and self.phase != "waiting for you":
                raise gates.Refused("there is nothing waiting for approval")
            shown = offer if reversing else self.proposal
            approval = self.gate.approve(self._current(shown), shown_id, self.who)
            self._start(lambda: self._run(approval, shown), "running")

    def _run(self, approval: str, shown: gates.Proposal) -> None:
        self.gate.run(approval, self._current(shown), self.who)
        if shown.reversing:
            self.done, self.phase, self.message = None, "reversed", f"Reversed: {shown.text}"
            return
        self.done, self.phase = shown, "watching"
        report = self.watch(self.world.numbers, update=self.progress.update)
        self.progress.update(report)
        outcome = "recovered" if report["recovered"] else "not recovered"
        self.gate.audit.add("result", self.incident_id, "monitoring rules", action=shown.text, result=outcome,
                            numbers=report)
        self.phase = outcome
        if not report["recovered"]:
            self.message = f"NOT RECOVERED after {report['seconds']}s: {shown.text} did not fix it."
            if not self.looked_again:
                self._look_again(f"A person approved {shown.text}. It ran, and {connectors.active().spec.title} did NOT recover.", True)

    def reject(self, shown_id: str, reason: str) -> None:
        with self.lock:
            if self.phase != "waiting for you":
                raise gates.Refused("there is nothing waiting for a decision")
            if shown_id != self.proposal.id:
                raise gates.Refused("the proposal changed since you saw it; look again")
            if len(reason.strip()) < 3:
                raise gates.Refused("please give a short reason")
            self.gate.audit.add("rejected", self.incident_id, self.who, action=self.proposal.text,
                                result=reason.strip()[:300])
            if self.looked_again:
                self.phase, self.message = "rejected", "Rejected. The team has already looked again once."
                return
            note = f"A person rejected the proposal {self.proposal.text}. Their reason: {reason.strip()[:300]}"
            self._start(lambda: self._look_again(note, False), "investigating")

    def _look_again(self, note: str, after_action: bool) -> None:
        offer_message = self.message
        self.looked_again, phase_before = True, self.phase
        self.phase = "investigating"
        self.run_id, self.answer = self.investigate(note, after_action)
        self.proposal = self._propose()
        if phase_before == "not recovered" and self.proposal.problem:
            self.phase, self.message = "not recovered", offer_message  # keep the Reverse button
        else:
            self.phase = "waiting for you"
            self.message = f"{offer_message} The agents looked again; check the new proposal.".strip()


def evidence(run_folder: Path, answer: dict[str, Any]) -> list[dict[str, Any]]:
    found = []
    for name in answer.get("evidence_ids", [])[:8]:
        path = run_folder / "evidence" / f"{Path(name).name}.json"
        if path.exists():
            found.append(json.loads(path.read_text(encoding="utf-8")))
    return found

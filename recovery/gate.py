"""The only way to run an action: a proposal that normal code built, approved by a person.

An approval is for one exact action with its exact parameters, works once, and expires after 10 minutes.
"""
import hashlib
import json
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import connectors
from connectors import App
from recovery.audit import Audit

APPROVAL_SECONDS = 600



def about(app: App | None = None) -> dict[str, tuple[str, str]]:
    """action -> (risk, how to reverse it), from the app's connector."""
    return {a.name: (a.risk, a.undo) for a in (app or connectors.active()).connector.actions}


def reversible(app: App | None = None) -> tuple[str, ...]:
    return tuple(a.name for a in (app or connectors.active()).connector.actions if a.reversible)


def __getattr__(name: str) -> Any:
    if name == "ABOUT":
        return about()
    if name == "REVERSIBLE":
        return reversible()
    raise AttributeError(name)


class Refused(RuntimeError):
    pass


class World(Protocol):
    """What the gate may ask about, and do to, the running app."""

    def open_incident(self) -> str | None: ...
    def execute(self, action: str, params: dict[str, Any]) -> None: ...
    def reverse(self, action: str, params: dict[str, Any]) -> None: ...


@dataclass(frozen=True)
class Proposal:
    incident_id: str
    action: str
    params: dict[str, Any] = field(default_factory=dict)
    run_id: str = ""
    problem: str = ""        # why it cannot run; empty means it can
    reversing: bool = False

    @property
    def id(self) -> str:
        identity = [self.incident_id, self.action, self.params, self.run_id, self.reversing]
        return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:20]

    @property
    def text(self) -> str:
        inside = ", ".join(f"{k}={v}" for k, v in sorted(self.params.items()))
        return f"{'REVERSE ' if self.reversing else ''}{self.action}({inside})"


def build(answer: dict[str, Any], incident_id: str, run_id: str, world: World, app: App | None = None) -> Proposal:
    """Only the app's connector knows how to turn the AI's words into exact, checked parameters."""
    action = str(answer.get("proposed_action", "none"))
    try:
        params = (app or connectors.active()).connector.parameters(answer, incident_id, world)
        return Proposal(incident_id, action, params, run_id)
    except (ValueError, KeyError, RuntimeError) as error:
        return Proposal(incident_id, action, {}, run_id, problem=str(error))


class Gate:
    def __init__(self, world: World, audit: Audit, clock: Callable[[], float] = time.time,
                 app: App | None = None) -> None:
        self.world, self.audit, self.clock = world, audit, clock
        self.app = app or connectors.active()
        self._approvals: dict[str, tuple[str, float]] = {}  # in memory: a restart voids all approvals

    def _refuse(self, proposal: Proposal, who: str, why: str) -> Refused:
        self.audit.add("refused", proposal.incident_id, who, action=proposal.text, result=why)
        return Refused(why)

    def approve(self, proposal: Proposal, shown_id: str, who: str) -> str:
        """`shown_id` is what the person saw. If the proposal changed meanwhile, ask again."""
        if shown_id != proposal.id:
            raise self._refuse(proposal, who, "the proposal changed since you saw it; look again")
        if proposal.problem:
            raise self._refuse(proposal, who, f"it cannot run: {proposal.problem}")
        approval = secrets.token_hex(16)
        self._approvals[approval] = (proposal.id, self.clock() + APPROVAL_SECONDS)
        self.audit.add("approved", proposal.incident_id, who, action=proposal.text)
        return approval

    def run(self, approval: str, proposal: Proposal, who: str) -> None:
        """`proposal` must be rebuilt from the app as it is now."""
        found = self._approvals.pop(approval, None)  # removed first: one use, even if the action fails
        if found is None:
            raise self._refuse(proposal, who, "there is no unused approval for this")
        approved_id, expires = found
        if self.clock() > expires:
            raise self._refuse(proposal, who, "the approval expired")
        if approved_id != proposal.id or proposal.problem:
            raise self._refuse(proposal, who, "the action or its parameters changed; approve it again")
        if self.world.open_incident() != proposal.incident_id:
            raise self._refuse(proposal, who, f"this incident is not open in the running {self.app.name}")
        try:
            (self.world.reverse if proposal.reversing else self.world.execute)(proposal.action, proposal.params)
        except Exception as error:
            self.audit.add("failed", proposal.incident_id, who, action=proposal.text, result=str(error)[:300])
            raise
        self.audit.add("executed", proposal.incident_id, who, action=proposal.text)

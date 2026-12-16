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

from recovery.audit import Audit
from tools.releases import SERVICES

APPROVAL_SECONDS = 600

# action -> (risk, how to reverse it)
ABOUT = {
    "rollback_release": ("The service restarts and loses whatever the newer code added.",
                         "Put the newer release back (the Reverse button)."),
    "restart_service": ("The service is unavailable for a few seconds.", "A restart cannot be reversed."),
    "enable_rate_limit": ("Some customers get 'too many requests' and must try again.",
                          "Remove the limit (the Reverse button)."),
    "end_db_session": ("Whatever that session had not saved is thrown away.", "This cannot be reversed."),
    "switch_payment_provider": ("Payments go through the other company.",
                                "Switch back (the Reverse button)."),
    "quarantine_record": ("The product disappears from the shop until it is repaired.",
                          "Release the product (the Reverse button)."),
}
REVERSIBLE = ("rollback_release", "enable_rate_limit", "switch_payment_provider", "quarantine_record")


class Refused(RuntimeError):
    pass


class World(Protocol):
    """What the gate may ask about, and do to, the running shop."""

    def open_incident(self) -> str | None: ...
    def running_release(self, service: str) -> str: ...
    def release_service(self, release_id: str) -> str | None: ...
    def earlier_release(self, service: str) -> str: ...
    def stuck_sessions(self) -> list[int]: ...
    def product_exists(self, product_id: int) -> bool: ...
    def payment_provider(self) -> str: ...
    def normal_rate(self, incident_id: str) -> float: ...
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


def _parameters(answer: dict[str, Any], incident_id: str, world: World) -> dict[str, Any]:
    """Turns the AI's words into exact parameters, checking that each target exists."""
    action = answer["proposed_action"]
    target = str(answer.get("action_target") or "").strip()
    service = answer.get("affected_service", "")
    if action == "rollback_release":
        release_service = world.release_service(target) if target.startswith("rel-") else None
        name = release_service or (target if target in SERVICES else service)
        if name not in SERVICES:
            raise ValueError(f"there is no shop service to roll back ({target or service})")
        running = world.running_release(name)
        if release_service and target != running:
            raise ValueError(f"{target} is not the release {name} is running now ({running})")
        return {"service": name, "undo_release": running, "back_to": world.earlier_release(name)}
    if action == "restart_service":
        name = target or service
        if name not in (*SERVICES, "redis"):
            raise ValueError(f"{name!r} is not a service that can be restarted")
        return {"service": name}
    if action == "enable_rate_limit":
        # Code chooses the limit: three times the normal traffic measured before the trouble.
        return {"per_second": max(1, round(3 * world.normal_rate(incident_id)))}
    if action == "end_db_session":
        if not (pids := world.stuck_sessions()):
            raise ValueError("no database session is holding a transaction open")
        return {"pids": pids}
    if action == "switch_payment_provider":
        current = world.payment_provider()
        return {"provider": "backup" if current == "primary" else "primary", "from_provider": current}
    if action == "quarantine_record":
        if not target.isdigit() or not world.product_exists(int(target)):
            raise ValueError(f"there is no product {target!r}")
        return {"product_id": int(target)}
    raise ValueError("there is nothing to run" if action == "none" else f"unknown action {action!r}")


def build(answer: dict[str, Any], incident_id: str, run_id: str, world: World) -> Proposal:
    action = str(answer.get("proposed_action", "none"))
    try:
        return Proposal(incident_id, action, _parameters(answer, incident_id, world), run_id)
    except (ValueError, KeyError, RuntimeError) as error:
        return Proposal(incident_id, action, {}, run_id, problem=str(error))


class Gate:
    def __init__(self, world: World, audit: Audit, clock: Callable[[], float] = time.time) -> None:
        self.world, self.audit, self.clock = world, audit, clock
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
        """`proposal` must be rebuilt from the shop as it is now."""
        found = self._approvals.pop(approval, None)  # removed first: one use, even if the action fails
        if found is None:
            raise self._refuse(proposal, who, "there is no unused approval for this")
        approved_id, expires = found
        if self.clock() > expires:
            raise self._refuse(proposal, who, "the approval expired")
        if approved_id != proposal.id or proposal.problem:
            raise self._refuse(proposal, who, "the action or its parameters changed; approve it again")
        if self.world.open_incident() != proposal.incident_id:
            raise self._refuse(proposal, who, "this incident is not open in the running shop")
        try:
            (self.world.reverse if proposal.reversing else self.world.execute)(proposal.action, proposal.params)
        except Exception as error:
            self.audit.add("failed", proposal.incident_id, who, action=proposal.text, result=str(error)[:300])
            raise
        self.audit.add("executed", proposal.incident_id, who, action=proposal.text)

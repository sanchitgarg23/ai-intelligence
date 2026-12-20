"""Live: for every fault, approving the right action must lead to a measured recovery.

Uses the lab's answers to choose the action, then goes through the same gate and rules as the page.
Run with: python run.py check-recovery
"""
import time
from datetime import datetime

import pytest

from investigation import snapshot
from lab import incident
from lab.faults import FAULTS
from lab.plan import scenario
from recovery import gate as gates
from recovery.audit import Audit
from recovery.watch import watch
from connectors.shop.world import Shop
from tools import stack


def say(text: str) -> None:
    print(f"{datetime.now():%H:%M:%S} {text}", flush=True)


@pytest.mark.parametrize("fault_id", list(FAULTS))
def test_approving_the_right_action_recovers_the_shop(fault_id: str) -> None:
    truth = incident.create(scenario("practice", fault_id, "A"), lambda _: None)
    time.sleep(20)
    snapshot.capture(truth["incident_id"])
    fix = truth["correct_fix"]
    answer = {"proposed_action": fix["action"], "affected_service": fix["parameters"].get("service", "none"),
              "action_target": str(fix["parameters"].get("product_id", ""))}
    world, audit = Shop(), Audit(stack.ROOT / "runs" / "check-recovery-audit.jsonl")
    gate = gates.Gate(world, audit)
    proposal = gates.build(answer, truth["incident_id"], "check", world)
    assert not proposal.problem, proposal.problem
    say(f"  alert raised; approving {proposal.text}")
    gate.run(gate.approve(proposal, proposal.id, "automated check"),
             gates.build(answer, truth["incident_id"], "check", world), "automated check")
    report = watch(world.numbers)
    say(f"  {'RECOVERED' if report['recovered'] else 'NOT RECOVERED'} {report}")
    assert report["recovered"], report

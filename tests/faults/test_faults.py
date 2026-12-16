"""Live test of all faults. Run with: python run.py check-faults (takes a long time)."""
from datetime import datetime

import pytest

from lab import check, incident
from lab.faults import FAULTS
from lab.plan import scenario


def say(text: str) -> None:
    print(f"{datetime.now():%H:%M:%S} {text}", flush=True)


@pytest.mark.parametrize("fault_id", list(FAULTS))
def test_fault_breaks_can_be_fixed_and_resets(fault_id: str) -> None:
    check.check_fault(fault_id, say)


def test_reset_is_clean_after_the_last_fault() -> None:
    incident.start_clean(scenario("practice", next(iter(FAULTS)), "A"))
    check.check_clean()

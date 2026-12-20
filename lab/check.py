"""Proves one fault: it raises the alert, rollback helps only when it should, the fix works, reset cleans."""
from collections.abc import Callable

from lab import incident, leaks, observe
from lab.faults import FAULTS
from lab.plan import scenario
from connectors.shop import actions
from tools import stack


def check_clean() -> None:
    """What a reset shop must look like."""
    releases = stack.LOG.all()
    assert len(releases) == 3, f"reset left {len(releases)} releases instead of 3"
    assert observe.open_incident() is None, "reset left an open incident"
    assert not (stack.DATA / "state" / "controls.json").exists(), "reset left operator settings"
    assert stack.psql("SELECT count(*) FROM pg_stat_activity WHERE state = 'idle in transaction' "
                      "AND xact_start < now() - interval '5 seconds'") == "0", "a transaction is still open"
    assert stack.psql("SELECT count(*) FROM products WHERE quarantined") == "0", "a product is still quarantined"
    assert stack.compose("exec", "-T", "redis", "redis-cli", "ping", quiet=True).strip() == "PONG"


def check_fault(fault_id: str, say: Callable[[str], None] = print) -> None:
    fault = FAULTS[fault_id]
    s = scenario("practice", fault_id, "A")
    incident.start_clean(s)
    check_clean()

    if not fault.from_release:  # give rollback something to undo, so we can show it does not help
        incident.release_harmless(s.clue_index)
        assert observe.wait_healthy_for(10, timeout=60), "the harmless release was not harmless"
    say("  healthy; breaking it")
    release_id = fault.start(s.params)
    found = observe.wait_for_incident(180)
    assert found, "the alert did not fire within 3 minutes"
    say(f"  alert: {found['symptoms'][0]}")
    assert not (problems := leaks.scan_running_shop()), f"answer leaked: {problems[:5]}"

    if not fault.from_release:
        latest = stack.LOG.all()[-1]["service"]
        actions.rollback_release(latest)
        assert not observe.wait_healthy_for(30, timeout=60), "rolling back the latest release fixed it"
        say(f"  rolling back {latest} did not fix it (correct)")
    else:
        assert release_id == stack.LOG.all()[-1]["release_id"]

    getattr(actions, fault.fix_action)(**fault.fix_parameters(s.params))
    assert observe.wait_healthy_for(30, timeout=180), f"not recovered after {fault.fix_action}"
    say(f"  recovered after {fault.fix_action}")

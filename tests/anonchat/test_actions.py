"""The second app's rollback, on the running copy: it must repair a bad release and be reversible.

Needs Docker and the copy. It resets the copy, so it runs only when asked: ANONCHAT_LIVE=1."""
import os
import time

import pytest

from connectors.anonchat import releases
from connectors.anonchat.world import World
from lab.anonchat import run as lab
from lab.anonchat.faults import edit

pytestmark = pytest.mark.skipif(os.environ.get("ANONCHAT_LIVE") != "1", reason="set ANONCHAT_LIVE=1 to run")


def wait_bad(world: World, timeout: float = 90) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        success = world.numbers().get("success")
        if success is not None and success < 0.5:
            return
        time.sleep(2)
    raise AssertionError("the bad release did not show in match success")


def test_rollback_repairs_and_can_be_reversed() -> None:
    lab.reset()
    lab.wait_healthy(seconds=20, timeout=120)
    spec = lab.app().spec
    world = World(spec, ("rollback_release",))
    edit(spec, "server/index.js", "candidates.push({ u, raw: queueData[i], common });", "")
    bad = releases.commit(spec, "chat-server", "Test release: nobody is ever a candidate")
    wait_bad(world)

    params = lab.app().connector.parameters(
        {"proposed_action": "rollback_release", "action_target": bad["release_id"],
         "affected_service": "chat-server"}, "inc-test", world)
    world.execute("rollback_release", params)
    lab.wait_healthy(seconds=30, timeout=180)

    world.reverse("rollback_release", params)
    wait_bad(world)
    lab.reset()


def test_restart_stays_suggest_only() -> None:
    world = lab.app().connector.world()
    with pytest.raises(ValueError, match="suggest-only"):
        world.execute("restart_service", {"service": "redis"})

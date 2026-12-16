import compileall
import json
from pathlib import Path

from conftest import ROOT
from lab import leaks
from lab.faults import FAULTS
from lab.patches import HARMLESS
from lab.plan import group
from shoplib.limit import TokenBucket
from loadgen.scenario import next_checkout
from tools import shoprepo
from tools.releases import ReleaseLog


def test_practice_has_10_incidents_and_test_has_30_with_other_seeds() -> None:
    practice, test = group("practice"), group("test")
    assert len(practice) == 10 and len({s.fault_id for s in practice}) == 10
    assert len(test) == 30 and len({(s.fault_id, s.version) for s in test}) == 30
    assert not {s.seed for s in practice} & {s.seed for s in test}
    assert group("test") == test  # same seeds, same incidents


def test_every_change_applies_to_the_template_and_still_compiles(tmp_path: Path) -> None:
    released = [f.release for f in FAULTS.values() if f.release]
    for number, patch in enumerate([*released, *HARMLESS]):
        repo = tmp_path / str(number)
        shoprepo.rebuild(ROOT / "shop-template", repo, ReleaseLog(tmp_path / f"data{number}"))
        patch.apply(repo)
        assert compileall.compile_dir(repo / patch.service, quiet=2)


def test_a_harmless_change_never_blocks_a_harmful_one(tmp_path: Path) -> None:
    for number, harmless in enumerate(HARMLESS):
        for fault in (f for f in FAULTS.values() if f.release):
            repo = tmp_path / f"{number}-{fault.id}"
            shoprepo.rebuild(ROOT / "shop-template", repo, ReleaseLog(tmp_path / f"d{number}-{fault.id}"))
            harmless.apply(repo)
            fault.release.apply(repo)


def test_release_messages_and_changes_give_nothing_away() -> None:
    for patch in [*(f.release for f in FAULTS.values() if f.release), *HARMLESS]:
        text = patch.message + " ".join(new for _, new in patch.edits)
        assert leaks.scan(patch.message, text) == []


def test_nothing_outside_the_lab_names_a_fault() -> None:
    assert leaks.scan_project() == []


def test_the_leak_search_does_catch_a_leak() -> None:
    assert leaks.scan("x", "introduce fault") and leaks.scan("x", "F03 release")
    assert leaks.scan("x", json.dumps({"request_id": "f03abc9910"})) == []


def test_rate_limit_allows_only_the_chosen_rate() -> None:
    now = [0.0]
    bucket = TokenBucket(clock=lambda: now[0])
    assert sum(bucket.allow(20) for _ in range(50)) == 20
    now[0] = 0.5
    assert sum(bucket.allow(20) for _ in range(50)) == 10
    assert bucket.allow(None)


def test_customers_stop_buying_a_product_that_is_no_longer_listed() -> None:
    import random
    rng, listed = random.Random(1), set(range(2, 21))
    bought = {item["product_id"] for _ in range(200) for item in next_checkout(rng, listed)["items"]}
    assert 1 not in bought

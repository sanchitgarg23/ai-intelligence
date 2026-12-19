"""A small end-to-end check with pretend AI answers, so CI needs no key, no login and no Docker."""
from pathlib import Path

from dashboard import recording, site
from evaluation.score import score
from recovery import gate
from test_team import FakeTeam, run, snap  # noqa: F401  (snap is a fixture)

TRUTH = {"fault": "F00", "category": "bad_data", "affected_service": "inventory", "bad_release": "",
         "correct_fix": {"action": "quarantine_record", "parameters": {"product_id": 2}}}


def test_investigate_record_score_and_publish_with_a_pretend_model(snap, tmp_path: Path) -> None:
    answer = run(snap, tmp_path, FakeTeam())                                  # the team investigates
    assert answer["status"] == "answered" and answer["root_cause_category"]
    played = recording.build(tmp_path / "run")                                # a recording can be made from it
    assert {"plan", "check", "findings", "rank", "challenge", "final"} <= {e["kind"] for e in played["events"]}
    assert set(played["evidence"]) >= {e["evidence_id"] for e in played["events"] if e["kind"] == "check"}
    marked = score(answer, TRUTH, [], "team")                                 # plain code scores it
    assert {"cause_right", "action_right", "unknown", "wrong_accusation"} <= set(marked)
    assert "quarantine_record" in gate.ABOUT                                  # the fixed list of actions is there
    out = site.build_site(tmp_path / "site")                                  # and the static site is safe to publish
    assert site.check_site(out) == []

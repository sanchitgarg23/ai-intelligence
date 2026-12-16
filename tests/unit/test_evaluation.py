"""The scoring rules, and that answers stay unread until every investigation is finished."""
import pytest

from evaluation import report, run
from evaluation.score import score, wilson

TRUTH = {"category": "resource_leak", "affected_service": "payments", "bad_release": "rel-0004",
         "correct_fix": {"action": "rollback_release", "parameters": {"service": "payments"}}}
RELEASES = [{"release_id": "rel-0004", "service": "payments"}]


def said(**changes) -> dict:
    return {"root_cause_category": "resource_leak", "affected_service": "payments", "confidence": 90,
            "proposed_action": "rollback_release"} | changes


def test_both_category_and_service_must_be_right() -> None:
    assert score(said(), TRUTH, RELEASES, "single")["cause_right"]
    for wrong in (said(affected_service="shop"), said(root_cause_category="code_bug")):
        result = score(wrong, TRUTH, RELEASES, "single")
        assert not result["cause_right"] and result["wrong_accusation"]


def test_unknown_is_never_right_and_never_an_accusation() -> None:
    result = score(said(root_cause_category="unknown", proposed_action="none"), TRUTH, RELEASES, "team")
    assert result == {"cause_right": False, "action_right": False, "unknown": True, "wrong_accusation": False}


def test_the_action_needs_the_right_target() -> None:
    assert score(said(action_target="rel-0004"), TRUTH, RELEASES, "team")["action_right"]
    assert not score(said(action_target="shop"), TRUTH, RELEASES, "team")["action_right"]


def test_the_simple_rule_is_counted_when_a_release_really_was_the_cause() -> None:
    rule = said(root_cause_category="latest_release")
    assert score(rule, TRUTH, RELEASES, "latest-release")["cause_right"]
    assert not score(rule, TRUTH | {"bad_release": None}, RELEASES, "latest-release")["cause_right"]


def test_a_false_alarm_is_right_only_with_no_fault_and_no_action() -> None:
    calm = said(root_cause_category="no_fault", affected_service="none", proposed_action="none")
    assert score(calm, None, [], "team")["cause_right"]
    assert not score(said(), None, [], "team")["cause_right"]


def test_wilson_interval() -> None:
    low, high = wilson(27, 30)
    assert round(low, 3) == 0.744 and round(high, 3) == 0.965


def test_no_answer_is_read_while_work_is_unfinished(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(run, "index", lambda: {"one": "inc-1"})
    monkeypatch.setattr(run, "EVAL", tmp_path)
    monkeypatch.setattr(report, "reveal", lambda _: pytest.fail("an answer was read"))
    with pytest.raises(ValueError, match="not finished"):
        report.collect()


def test_the_report_says_so_when_the_team_is_not_better() -> None:
    rows = [{"method": m, "healthy": False, "cause_right": m != "team"} for m in run.METHODS]
    assert "not better than the single agent" in report.headline(rows)

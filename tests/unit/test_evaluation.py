"""The scoring rules, and that answers stay unread until every investigation is finished."""
import pytest

from evaluation import report, run
from evaluation.score import score, wilson

TRUTH = {"fault": "F01", "category": "resource_leak", "affected_service": "payments", "bad_release": "rel-0004",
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
    assert result == {"cause_right": False, "cause_right_second": False, "action_right": False, "unknown": True,
                      "wrong_accusation": False}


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


def test_a_skeptic_verdict_with_a_made_up_id_is_kept_without_it() -> None:
    from investigation.team import check_verdict
    value = {"verdict": "supported", "evidence_ids": ["leader", "S1"]}
    assert check_verdict(value, {"S1", "L1"}) == []
    assert value["evidence_ids"] == ["S1"]


def test_a_verdict_must_still_cite_a_check_the_skeptic_ran_and_is_told_which() -> None:
    from investigation.team import check_verdict
    known = {"L1", "M2", "S1", "S2", "S10"}
    problems = check_verdict({"verdict": "supported", "evidence_ids": ["L1", "M2"]}, known)
    assert len(problems) == 1 and "Your own evidence ids are: S1, S2, S10" in problems[0]
    assert check_verdict({"verdict": "rejected", "evidence_ids": ["leader"]}, known)  # made-up only: still refused
    assert check_verdict({"verdict": "supported", "evidence_ids": ["L1", "S2"]}, known) == []
    assert check_verdict({"verdict": "not_proven", "evidence_ids": []}, known) == []


def test_a_stop_in_the_middle_is_resumed_without_repeating_finished_work(tmp_path, monkeypatch) -> None:
    from investigation.ai import StopRun
    monkeypatch.setattr(run, "EVAL", tmp_path)
    monkeypatch.setattr(run, "index", lambda: {"a": "inc-1", "b": "inc-2", "c": "inc-3"})
    done: list[tuple[str, str]] = []
    stop_at = {"inc-3": True}

    def fake(method, incident_id, client, folder):
        if method == "single" and stop_at.get(incident_id):
            raise StopRun("usage limit")
        folder.mkdir(parents=True)
        (folder / "answer.json").write_text("{}")
        done.append((method, incident_id))

    monkeypatch.setattr(run, "answer_one", fake)
    with pytest.raises(StopRun):
        run.investigate_all(None)
    first = list(done)
    stop_at.clear()
    run.investigate_all(None)
    assert all(item not in done[len(first):] for item in first)
    assert len(done) == len(run.METHODS) * 3


def test_the_second_score_accepts_only_the_two_named_services() -> None:
    spike = {"fault": "F06", "category": "capacity_overload", "affected_service": "inventory", "bad_release": None,
             "correct_fix": {"action": "enable_rate_limit", "parameters": {}}}
    answer = said(root_cause_category="capacity_overload", affected_service="shop")
    result = score(answer, spike, [], "team")
    assert not result["cause_right"] and result["cause_right_second"]
    leak = score(said(root_cause_category="code_bug"), TRUTH, RELEASES, "team")
    assert not leak["cause_right"] and not leak["cause_right_second"]


def test_readme_numbers_come_from_the_saved_scores(tmp_path) -> None:
    import json
    from evaluation import readme
    rows = lambda right, tokens: [  # noqa: E731
        {"method": m, "healthy": False, "cause_right": i < right[m], "cause_right_second": i < right[m],
         "tokens": tokens[m], "truth": "x / y", "said": "x / y", "action": "none", "wrong_accusation": False}
        for m in readme.NAMES for i in range(30)]
    right = {"latest-release": 15, "single": 26, "team": 26, "team-noskeptic": 20}
    tok = {"latest-release": 0, "single": 100, "team": 440, "team-noskeptic": 200}
    rounds = {"Round 1": rows(right, tok), "Round 2 (final)": rows(right, tok)}
    text = readme.headline(rounds)
    assert "26 against 26 of 30" in text and "4.4 times the tokens" in text and "not better" in text
    rounds["Round 2 (final)"] = rows(right | {"team": 28}, tok)
    assert "more often than the single agent (28 against 26" in readme.headline(rounds)

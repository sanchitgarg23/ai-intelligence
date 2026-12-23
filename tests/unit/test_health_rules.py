"""The health numbers and limits live in app.yaml; the shop's stay exactly what they were."""
import connectors
from monitor.alerts import Alerter, load_rules
from recovery import watch
from recovery.web import needs


def shop_health() -> dict:
    return {n["key"]: n for n in connectors.load("shop").spec.health}


def test_the_shop_still_uses_checkout_success_p95_and_traffic() -> None:
    health = shop_health()
    assert list(health) == ["success", "p95", "traffic"]
    assert [n["label"] for n in health.values()] == ["Checkout success", "Response time p95", "Checkouts per second"]
    assert 'checkouts_total{outcome="success"}' in health["success"]["query"]
    assert "checkout_duration_seconds_bucket" in health["p95"]["query"]
    assert health["traffic"]["query"] == "sum(rate(checkouts_total[15s]))"


def test_the_shop_recovery_limits_are_99_percent_and_2_seconds_for_60_seconds() -> None:
    assert (watch.MIN_SUCCESS, watch.MAX_P95_SECONDS, watch.HOLD_SECONDS, watch.TIMEOUT_SECONDS) == (0.99, 2.0, 60, 180)
    health = shop_health()
    assert needs(health["success"]) == "above 99%" and needs(health["p95"]) == "under 2s"
    spec = connectors.load("shop").spec
    assert watch.is_good({"success": 0.991, "p95": 1.99}, spec)
    for numbers in ({"success": 0.99, "p95": 1.0}, {"success": 1.0, "p95": 2.0}, {"success": None, "p95": 1.0}):
        assert not watch.is_good(numbers, spec)


def test_the_shop_alert_limits_and_words_are_unchanged() -> None:
    alerter = Alerter(rules=load_rules())
    alerter.observe(0, 0.5, 3.04)
    incident = alerter.observe(30, 0.5, 3.04)
    assert incident and incident["symptoms"] == ["Checkout success rate is 50.0% (limit 90%)",
                                                 "95th percentile checkout time is 3.0s (limit 2s)"]
    assert Alerter().observe(0, success=0.9, p95=2.0) is None  # exactly on a limit is not trouble

from monitor.alerts import Alerter


def test_healthy_numbers_never_alert() -> None:
    alerter = Alerter()
    assert all(alerter.observe(t, 0.999, 0.2) is None for t in range(0, 600, 2))


def test_alerts_only_after_30_seconds_of_trouble() -> None:
    alerter = Alerter()
    assert all(alerter.observe(t, 0.5, 0.2) is None for t in range(0, 30, 2))
    incident = alerter.observe(30, 0.5, 0.2)
    assert incident is not None and incident["status"] == "open"
    assert alerter.observe(32, 0.5, 0.2) is None  # no second incident while one is open


def test_a_short_blip_restarts_the_timer() -> None:
    alerter = Alerter()
    for t in range(0, 20, 2):
        assert alerter.observe(t, 0.2, 0.2) is None
    alerter.observe(20, 1.0, 0.2)
    assert alerter.observe(32, 0.2, 0.2) is None
    assert alerter.observe(60, 0.2, 0.2) is None
    assert alerter.observe(62, 0.2, 0.2) is not None


def test_slow_responses_alert_and_name_only_the_symptom() -> None:
    alerter = Alerter()
    alerter.observe(0, 1.0, 3.0)
    incident = alerter.observe(30, 1.0, 3.0)
    assert incident is not None
    assert incident["symptoms"] == ["95th percentile checkout time is 3.0s (limit 2s)"]


def test_resolves_after_30_good_seconds() -> None:
    alerter = Alerter()
    alerter.observe(0, 0.0, None)
    opened = alerter.observe(30, 0.0, None)
    assert alerter.observe(40, 1.0, 0.2) is None
    closed = alerter.observe(70, 1.0, 0.2)
    assert opened and closed and closed["id"] == opened["id"] and closed["status"] == "resolved"


def test_missing_data_is_not_trouble() -> None:
    alerter = Alerter()
    assert all(alerter.observe(t, None, None) is None for t in range(0, 100, 2))

"""Needs the shop to be running: python run.py up, then python run.py test --live"""
import json
import time
import urllib.request
import uuid

from conftest import ROOT
from run import env_value
from tools import logview


def test_one_request_id_reaches_every_service() -> None:
    request_id = uuid.uuid4().hex
    body = json.dumps({"customer": "Live test", "items": [{"product_id": 1, "quantity": 1}]}).encode()
    request = urllib.request.Request(f"http://localhost:{env_value('SHOP_PORT', '8000')}/checkout", data=body,
                                     headers={"Content-Type": "application/json", "X-Request-ID": request_id})
    with urllib.request.urlopen(request, timeout=10) as response:
        assert json.load(response)["status"] == "paid"
    time.sleep(1)
    lines = logview.matching(logview.read_lines(ROOT / "data" / "logs"), request_id, None)
    assert {"shop", "inventory", "payments", "provider-primary"} <= {line["service"] for line in lines}
    assert all(line["release_id"] for line in lines)


def test_prometheus_has_every_required_metric() -> None:
    url = f"http://localhost:{env_value('PROMETHEUS_PORT', '9090')}/api/v1/label/__name__/values"
    with urllib.request.urlopen(url, timeout=5) as response:
        names = set(json.load(response)["data"])
    wanted = {"http_requests_total", "http_request_duration_seconds_bucket", "db_pool_in_use", "db_pool_max",
              "db_lock_waits", "redis_up", "stock_failures_total", "payment_failures_total",
              "process_cpu_seconds_total", "process_resident_memory_bytes", "checkouts_total"}
    assert wanted <= names, f"missing: {wanted - names}"

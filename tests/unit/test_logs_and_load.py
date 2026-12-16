import json
import logging
import random

from loadgen.scenario import next_checkout
from shoplib.logs import JsonFormatter, request_id_var
from tools import logview


def test_a_log_line_has_all_required_fields() -> None:
    record = logging.LogRecord("x", logging.INFO, "f", 1, "stock reserved", None, None)
    token = request_id_var.set("abc")
    try:
        line = json.loads(JsonFormatter("inventory", "rel-0001").format(record))
    finally:
        request_id_var.reset(token)
    assert line["service"] == "inventory" and line["request_id"] == "abc" and line["release_id"] == "rel-0001"
    assert {"time", "level", "message"} <= line.keys()


def test_same_seed_gives_the_same_customers() -> None:
    first = [next_checkout(random.Random(7)) for _ in range(3)]
    again = [next_checkout(random.Random(7)) for _ in range(3)]
    assert first == again
    a, b = random.Random(7), random.Random(8)
    assert [next_checkout(a) for _ in range(5)] != [next_checkout(b) for _ in range(5)]


def test_log_view_follows_one_request_across_files(tmp_path) -> None:
    for service, moment in (("shop", "1"), ("payments", "2")):
        (tmp_path / f"{service}.jsonl").write_text(
            json.dumps({"time": moment, "service": service, "request_id": "abc"}) + "\nnot json\n")
    found = logview.matching(logview.read_lines(tmp_path), "abc", None)
    assert [line["service"] for line in found] == ["shop", "payments"]

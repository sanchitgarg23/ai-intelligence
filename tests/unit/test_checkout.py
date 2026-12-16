import asyncio
import logging
from typing import Any

from conftest import load_service_module

checkout = load_service_module("shop", "checkout")
charge = load_service_module("payments", "charge")
stock = load_service_module("inventory", "stock")
LOG = logging.getLogger("test")


class FakeDownstream:
    def __init__(self, codes: dict[str, int]) -> None:
        self.codes, self.calls = codes, []

    async def post(self, service: str, path: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        self.calls.append(path)
        return self.codes.get(path, 200), {}


class FakeStore:
    def __init__(self) -> None:
        self.saved: list[str] = []

    async def save(self, *args: Any) -> None:
        self.saved.append(args[-1])


def run_checkout(codes: dict[str, int], product_id: int = 1) -> tuple[Any, FakeDownstream, FakeStore]:
    downstream, orders = FakeDownstream(codes), FakeStore()
    result = asyncio.run(checkout.process_checkout(
        "o1", "Asha", [{"product_id": product_id, "quantity": 2}], {1: 500}, downstream, orders, LOG))
    return result, downstream, orders


def test_stock_is_reserved_before_charging() -> None:
    result, downstream, orders = run_checkout({})
    assert result.status_code == 200
    assert downstream.calls == ["/reserve", "/charge"]
    assert orders.saved == ["paid"]


def test_failed_payment_gives_the_stock_back() -> None:
    result, downstream, orders = run_checkout({"/charge": 503})
    assert result.status_code == 502
    assert downstream.calls == ["/reserve", "/charge", "/release"]
    assert orders.saved == ["payment_failed"]


def test_no_charge_without_stock() -> None:
    result, downstream, orders = run_checkout({"/reserve": 409})
    assert result.status_code == 409
    assert downstream.calls == ["/reserve"]


def test_unknown_product_calls_nothing() -> None:
    result, downstream, _ = run_checkout({}, product_id=99)
    assert result.status_code == 404 and downstream.calls == []


class Provider:
    def __init__(self, answer: str | Exception) -> None:
        self.answer = answer

    async def charge(self, order_id: str, amount_cents: int) -> str:
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def test_every_payment_attempt_is_saved() -> None:
    for answer, code, saved in (("approved", 200, "approved"), ("declined", 402, "declined"),
                                (TimeoutError(), 502, "error")):
        store = FakeStore()
        outcome = asyncio.run(charge.take_payment("o1", 100, Provider(answer), store, LOG))
        assert (outcome.status_code, store.saved) == (code, [saved])


def test_stock_rows_are_locked_in_a_fixed_order() -> None:
    items = [{"product_id": 7, "quantity": 1}, {"product_id": 2, "quantity": 2}, {"product_id": 7, "quantity": 3}]
    assert stock.merge_items(items) == [(2, 2), (7, 4)]

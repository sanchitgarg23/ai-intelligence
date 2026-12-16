"""The checkout steps: reserve stock, then charge, and undo the reservation if charging fails."""
import logging
from dataclasses import dataclass
from typing import Any, Protocol

from shoplib.logs import event


class Downstream(Protocol):
    async def post(self, service: str, path: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]: ...


class OrderStore(Protocol):
    async def save(self, order_id: str, customer: str, total_cents: int, status: str) -> None: ...


@dataclass
class Result:
    status_code: int
    status: str
    order_id: str


async def process_checkout(order_id: str, customer: str, items: list[dict[str, int]],
                           prices: dict[int, int], downstream: Downstream, orders: OrderStore,
                           logger: logging.Logger) -> Result:
    unknown = [item["product_id"] for item in items if item["product_id"] not in prices]
    if unknown:
        event(logger, logging.WARNING, "unknown product", order_id=order_id, product_ids=unknown)
        return Result(404, "unknown product", order_id)
    total = sum(prices[item["product_id"]] * item["quantity"] for item in items)
    event(logger, logging.INFO, "checkout started", order_id=order_id, total_cents=total)

    code, _ = await downstream.post("inventory", "/reserve", {"order_id": order_id, "items": items})
    if code != 200:
        event(logger, logging.ERROR, "stock reservation failed", order_id=order_id, status=code)
        await orders.save(order_id, customer, total, "stock_failed")
        return Result(409 if code == 409 else 502, "stock reservation failed", order_id)

    code, _ = await downstream.post("payments", "/charge", {"order_id": order_id, "amount_cents": total})
    if code != 200:
        event(logger, logging.ERROR, "payment failed", order_id=order_id, status=code)
        await downstream.post("inventory", "/release", {"order_id": order_id})
        await orders.save(order_id, customer, total, "payment_failed")
        return Result(402 if code == 402 else 502, "payment failed", order_id)

    await orders.save(order_id, customer, total, "paid")
    event(logger, logging.INFO, "order confirmed", order_id=order_id)
    return Result(200, "paid", order_id)

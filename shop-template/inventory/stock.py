"""Reserving and releasing stock. Each function runs inside one database transaction."""
import json
from typing import Any


class OutOfStock(Exception):
    def __init__(self, product_id: int) -> None:
        super().__init__(f"not enough stock for product {product_id}")
        self.product_id = product_id


def merge_items(items: list[dict[str, int]]) -> list[tuple[int, int]]:
    """Add up repeated products and sort them.

    Locking rows in the same order in every transaction prevents deadlocks
    (two transactions each waiting for the other).
    """
    totals: dict[int, int] = {}
    for item in items:
        totals[item["product_id"]] = totals.get(item["product_id"], 0) + item["quantity"]
    return sorted(totals.items())


def units_per_pack(product_id: int, packaging: str) -> int:
    """How many units one pack holds; needed to tell the warehouse what to pick."""
    try:
        return int(json.loads(packaging)["units_per_pack"])
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError(f"cannot read packaging data of product {product_id}") from error


async def reserve(conn: Any, order_id: str, items: list[dict[str, int]]) -> None:
    merged = merge_items(items)
    await conn.fetchval("SELECT allocate_warehouse()")
    async with conn.transaction():  # all products are reserved, or none
        for product_id, quantity in merged:
            packaging = await conn.fetchval("SELECT packaging FROM stock WHERE product_id = $1", product_id)
            units_per_pack(product_id, packaging)
            updated = await conn.fetchval(
                "UPDATE stock SET quantity = quantity - $2 "
                "WHERE product_id = $1 AND quantity >= $2 RETURNING product_id",
                product_id, quantity)
            if updated is None:
                raise OutOfStock(product_id)
        await conn.execute("INSERT INTO reservations (order_id, items) VALUES ($1, $2::jsonb)",
                           order_id, json.dumps(merged))


async def release(conn: Any, order_id: str) -> bool:
    async with conn.transaction():
        items = await conn.fetchval(
            "UPDATE reservations SET released = TRUE WHERE order_id = $1 AND NOT released RETURNING items",
            order_id)
        if items is None:
            return False
        for product_id, quantity in json.loads(items):
            await conn.execute("UPDATE stock SET quantity = quantity + $2 WHERE product_id = $1",
                               product_id, quantity)
        return True

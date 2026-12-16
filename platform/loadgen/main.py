"""Sends steady checkouts and measures what the customer sees.

Success is measured here, from outside the shop, so it is still measured when the shop is dead.
"""
import asyncio
import logging
import os
import random
import time
import uuid

import httpx
from prometheus_client import Counter, Histogram, start_http_server

from loadgen.scenario import next_checkout, next_delay
from shoplib.controls import environment_settings

logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s")
CHECKOUTS = Counter("checkouts_total", "Checkouts as seen by the customer", ["outcome"])
DURATION = Histogram("checkout_duration_seconds", "Checkout time as seen by the customer",
                     buckets=(0.05, 0.1, 0.25, 0.5, 0.75, 1, 1.5, 2, 2.5, 3, 4, 5, 7.5, 10))
MAX_WAITING = 400


async def one_checkout(client: httpx.AsyncClient, order: dict) -> None:
    start = time.perf_counter()
    try:
        response = await client.post("/checkout", json=order, headers={"X-Request-ID": uuid.uuid4().hex})
        outcome = {200: "success", 429: "limited"}.get(response.status_code, "failure")
    except httpx.HTTPError:
        outcome = "failure"
    CHECKOUTS.labels(outcome).inc()
    if outcome != "limited":
        DURATION.observe(time.perf_counter() - start)


async def watch_products(client: httpx.AsyncClient, available: set[int]) -> None:
    """Look at the product list now and then, like a customer browsing."""
    while True:
        try:
            response = await client.get("/products", timeout=5)
            response.raise_for_status()
            listed = {product["id"] for product in response.json()}
            available.clear()
            available.update(listed)
        except (httpx.HTTPError, ValueError, KeyError):
            pass  # keep the last list we saw
        await asyncio.sleep(2)


async def main() -> None:
    conditions = environment_settings("loadgen")
    rng = random.Random(int(conditions.get("seed", os.environ.get("LOAD_SEED", "42"))))
    normal_rate = float(os.environ.get("LOAD_RPS", "5"))
    for outcome in ("success", "failure", "limited"):
        CHECKOUTS.labels(outcome)  # show every series from the start, at zero
    start_http_server(8000)
    waiting: set[asyncio.Task] = set()
    available: set[int] = set()
    limits = httpx.Limits(max_connections=500, max_keepalive_connections=100)
    async with httpx.AsyncClient(base_url="http://shop:8000", timeout=10, limits=limits) as client:
        browser = asyncio.create_task(watch_products(client, available))
        while not browser.done():
            per_second = float(environment_settings("loadgen").get("rps", normal_rate))
            await asyncio.sleep(next_delay(rng, per_second))
            if len(waiting) >= MAX_WAITING:
                CHECKOUTS.labels("failure").inc()
                continue
            # Do not wait for the answer: real customers keep arriving when the shop is slow.
            task = asyncio.create_task(one_checkout(client, next_checkout(rng, available)))
            waiting.add(task)
            task.add_done_callback(waiting.discard)


if __name__ == "__main__":
    asyncio.run(main())

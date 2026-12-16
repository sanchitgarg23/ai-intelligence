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

logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s")
CHECKOUTS = Counter("checkouts_total", "Checkouts as seen by the customer", ["outcome"])
DURATION = Histogram("checkout_duration_seconds", "Checkout time as seen by the customer",
                     buckets=(0.05, 0.1, 0.25, 0.5, 0.75, 1, 1.5, 2, 2.5, 3, 4, 5, 7.5, 10))
MAX_WAITING = 200


async def one_checkout(client: httpx.AsyncClient, order: dict) -> None:
    start = time.perf_counter()
    try:
        response = await client.post("/checkout", json=order, headers={"X-Request-ID": uuid.uuid4().hex})
        outcome = "success" if response.status_code == 200 else "failure"
    except httpx.HTTPError:
        outcome = "failure"
    CHECKOUTS.labels(outcome).inc()
    DURATION.observe(time.perf_counter() - start)


async def main() -> None:
    rng = random.Random(int(os.environ.get("LOAD_SEED", "42")))
    per_second = float(os.environ.get("LOAD_RPS", "5"))
    for outcome in ("success", "failure"):
        CHECKOUTS.labels(outcome)  # show both series from the start, at zero
    start_http_server(8000)
    waiting: set[asyncio.Task] = set()
    async with httpx.AsyncClient(base_url="http://shop:8000", timeout=10) as client:
        while True:
            await asyncio.sleep(next_delay(rng, per_second))
            if len(waiting) >= MAX_WAITING:
                CHECKOUTS.labels("failure").inc()
                continue
            # Do not wait for the answer: real customers keep arriving when the shop is slow.
            task = asyncio.create_task(one_checkout(client, next_checkout(rng)))
            waiting.add(task)
            task.add_done_callback(waiting.discard)


if __name__ == "__main__":
    asyncio.run(main())

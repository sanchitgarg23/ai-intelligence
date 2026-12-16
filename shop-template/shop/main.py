"""Shop: lists products and takes checkout requests."""
import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
import redis.asyncio as redis
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Gauge
from pydantic import BaseModel, Field

import catalog
import checkout
import settings
from shoplib.controls import operator_settings
from shoplib.db import create_pool
from shoplib.limit import TokenBucket
from shoplib.logs import event, request_id_var, setup_logging
from shoplib.web import client_limits, instrument, outgoing_headers

logger = setup_logging("shop")
REDIS_UP = Gauge("redis_up", "1 if Redis answers, 0 if not")
LIMITED = Counter("requests_limited_total", "Checkouts turned away by the rate limit")
rate_limit = TokenBucket()


class Downstream:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client
        self.urls = {"inventory": settings.INVENTORY_URL, "payments": settings.PAYMENTS_URL}

    async def post(self, service: str, path: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        try:
            response = await self.client.post(self.urls[service] + path, json=body, headers=outgoing_headers())
            return response.status_code, response.json()
        except (httpx.HTTPError, ValueError) as error:
            event(logger, logging.ERROR, f"call to {service} failed", reason=type(error).__name__)
            return 503, {}


class Orders:
    def __init__(self, pool: Any) -> None:
        self.pool = pool

    async def save(self, order_id: str, customer: str, total_cents: int, status: str) -> None:
        async with self.pool.acquire(timeout=3) as conn:
            await conn.execute(
                "INSERT INTO orders (id, customer, total_cents, status, request_id) VALUES ($1, $2, $3, $4, $5)",
                order_id, customer, total_cents, status, request_id_var.get())


async def watch_redis(cache: redis.Redis) -> None:
    while True:
        try:
            await asyncio.wait_for(cache.ping(), 1.0)
            REDIS_UP.set(1)
        except Exception:
            REDIS_UP.set(0)
        await asyncio.sleep(2)


async def keep_cache_fresh(cache: redis.Redis, pool: Any) -> None:
    while True:
        try:
            await catalog.refresh(cache, pool, settings.PRODUCT_CACHE_TTL_SECONDS, logger)
        except Exception as error:
            event(logger, logging.WARNING, "could not refresh product list", reason=type(error).__name__)
        await asyncio.sleep(settings.PRODUCT_REFRESH_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.pool = await create_pool()
    app.state.cache = redis.from_url("redis://redis:6379", socket_timeout=0.3, socket_connect_timeout=0.3)
    app.state.client = httpx.AsyncClient(timeout=settings.DOWNSTREAM_TIMEOUT_SECONDS, limits=client_limits())
    tasks = [asyncio.create_task(watch_redis(app.state.cache)),
             asyncio.create_task(keep_cache_fresh(app.state.cache, app.state.pool))]
    event(logger, logging.INFO, "service started")
    yield
    for task in tasks:
        task.cancel()
    await app.state.client.aclose()
    await app.state.cache.aclose()
    await app.state.pool.close()


app = FastAPI(title="shop", lifespan=lifespan)
instrument(app, logger)


class Item(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=10)


class CheckoutRequest(BaseModel):
    customer: str = Field(min_length=1, max_length=100)
    items: list[Item] = Field(min_length=1, max_length=10)


@app.get("/products")
async def products() -> list[dict[str, Any]]:
    return await catalog.list_products(app.state.cache, app.state.pool, settings.PRODUCT_CACHE_TTL_SECONDS, logger)


@app.post("/checkout")
async def do_checkout(request: CheckoutRequest) -> JSONResponse:
    if not rate_limit.allow(operator_settings().get("rate_limit_per_second")):
        LIMITED.inc()
        return JSONResponse({"status": "too many requests"}, status_code=429)
    prices = {product["id"]: product["price_cents"] for product in await products()}
    result = await checkout.process_checkout(
        uuid.uuid4().hex, request.customer, [item.model_dump() for item in request.items],
        prices, Downstream(app.state.client), Orders(app.state.pool), logger)
    return JSONResponse({"order_id": result.order_id, "status": result.status}, status_code=result.status_code)

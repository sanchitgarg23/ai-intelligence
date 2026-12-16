"""Payments: charges through a mock payment provider and saves the payment."""
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from prometheus_client import Counter
from pydantic import BaseModel, Field

import charge
import settings
from shoplib.controls import operator_settings
from shoplib.db import ACQUIRE_TIMEOUT_SECONDS, create_pool
from shoplib.logs import event, setup_logging
from shoplib.web import client_limits, instrument, outgoing_headers

logger = setup_logging("payments")
FAILURES = Counter("payment_failures_total", "Payments that failed", ["reason"])
for reason in ("declined", "provider_error"):
    FAILURES.labels(reason)  # visible in Prometheus as 0 before the first failure


class HttpProvider:
    def __init__(self, client: httpx.AsyncClient, url: str) -> None:
        self.client = client
        self.url = url

    async def charge(self, order_id: str, amount_cents: int) -> str:
        response = await self.client.post(f"{self.url}/charge", headers=outgoing_headers(),
                                          json={"order_id": order_id, "amount_cents": amount_cents})
        response.raise_for_status()
        return response.json()["status"]


class Payments:
    def __init__(self, pool: Any, provider: str) -> None:
        self.pool = pool
        self.provider = provider

    async def save(self, order_id: str, amount_cents: int, status: str) -> None:
        async with self.pool.acquire(timeout=ACQUIRE_TIMEOUT_SECONDS) as conn:
            await conn.execute(
                "INSERT INTO payments (order_id, amount_cents, status, provider) VALUES ($1, $2, $3, $4)",
                order_id, amount_cents, status, self.provider)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.pool = await create_pool()
    app.state.client = httpx.AsyncClient(timeout=settings.PROVIDER_TIMEOUT_SECONDS, limits=client_limits())
    event(logger, logging.INFO, "service started")
    yield
    await app.state.client.aclose()
    await app.state.pool.close()


app = FastAPI(title="payments", lifespan=lifespan)
instrument(app, logger)


class ChargeRequest(BaseModel):
    order_id: str
    amount_cents: int = Field(gt=0)


@app.post("/charge")
async def do_charge(request: ChargeRequest) -> JSONResponse:
    urls = {"primary": settings.PRIMARY_PROVIDER_URL, "backup": settings.BACKUP_PROVIDER_URL}
    name = operator_settings().get("payment_provider", settings.ACTIVE_PROVIDER)
    outcome = await charge.take_payment(
        request.order_id, request.amount_cents,
        HttpProvider(app.state.client, urls[name]), Payments(app.state.pool, name), logger)
    if outcome.failure_reason:
        FAILURES.labels(outcome.failure_reason).inc()
    return JSONResponse({"status": outcome.status}, status_code=outcome.status_code)

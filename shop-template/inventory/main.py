"""Inventory: checks and reserves stock."""
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from prometheus_client import Counter
from pydantic import BaseModel, Field

import settings
import stock
from shoplib.db import ACQUIRE_TIMEOUT_SECONDS, create_pool
from shoplib.logs import event, setup_logging
from shoplib.web import instrument

logger = setup_logging("inventory")
FAILURES = Counter("stock_failures_total", "Stock reservations that failed", ["reason"])
for reason in ("out_of_stock", "error"):
    FAILURES.labels(reason)  # visible in Prometheus as 0 before the first failure


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.pool = await create_pool()
    event(logger, logging.INFO, "service started")
    yield
    await app.state.pool.close()


app = FastAPI(title="inventory", lifespan=lifespan)
instrument(app, logger)


class Item(BaseModel):
    product_id: int
    quantity: int = Field(ge=1)


class ReserveRequest(BaseModel):
    order_id: str
    items: list[Item] = Field(min_length=1)


class ReleaseRequest(BaseModel):
    order_id: str


@app.post("/reserve")
async def reserve(request: ReserveRequest) -> JSONResponse:
    try:
        async with app.state.pool.acquire(timeout=ACQUIRE_TIMEOUT_SECONDS) as conn:
            await conn.execute(f"SET statement_timeout = '{settings.LOCK_WAIT_LIMIT_SECONDS}s'")
            await stock.reserve(conn, request.order_id, [item.model_dump() for item in request.items])
    except stock.OutOfStock as error:
        FAILURES.labels("out_of_stock").inc()
        event(logger, logging.WARNING, str(error), order_id=request.order_id)
        return JSONResponse({"error": "out of stock"}, status_code=409)
    except Exception as error:
        FAILURES.labels("error").inc()
        event(logger, logging.ERROR, str(error) or type(error).__name__, order_id=request.order_id)
        raise
    event(logger, logging.INFO, "stock reserved", order_id=request.order_id)
    return JSONResponse({"status": "reserved"})


@app.post("/release")
async def release(request: ReleaseRequest) -> dict[str, bool]:
    async with app.state.pool.acquire(timeout=ACQUIRE_TIMEOUT_SECONDS) as conn:
        released = await stock.release(conn, request.order_id)
    event(logger, logging.INFO, "stock released" if released else "nothing to release", order_id=request.order_id)
    return {"released": released}

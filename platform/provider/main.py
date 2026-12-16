"""A pretend payment company. The same code runs twice: as primary and as backup."""
import asyncio
import logging
import os
import random
import uuid

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from shoplib.controls import environment_settings
from shoplib.logs import event, setup_logging
from shoplib.web import instrument

NAME = os.environ.get("SERVICE_NAME", "provider")
logger = setup_logging(NAME)
app = FastAPI(title="mock payment provider")
instrument(app, logger)


class ChargeRequest(BaseModel):
    order_id: str
    amount_cents: int


@app.post("/charge")
async def charge(request: ChargeRequest) -> dict[str, str]:
    conditions = environment_settings(NAME)
    low, high = conditions.get("latency_seconds", (0.02, 0.08))  # a realistic network delay
    await asyncio.sleep(random.uniform(low, high))
    if random.random() < conditions.get("error_rate", 0.0):
        event(logger, logging.ERROR, "charge could not be processed", order_id=request.order_id)
        raise HTTPException(status_code=503, detail="temporarily unavailable")
    event(logger, logging.INFO, "charge accepted", order_id=request.order_id)
    return {"status": "approved", "transaction_id": uuid.uuid4().hex}

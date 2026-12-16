"""A pretend payment company. The same code runs twice: as primary and as backup."""
import asyncio
import logging
import os
import random
import uuid

from fastapi import FastAPI
from pydantic import BaseModel

from shoplib.logs import event, setup_logging
from shoplib.web import instrument

logger = setup_logging(os.environ.get("SERVICE_NAME", "provider"))
app = FastAPI(title="mock payment provider")
instrument(app, logger)


class ChargeRequest(BaseModel):
    order_id: str
    amount_cents: int


@app.post("/charge")
async def charge(request: ChargeRequest) -> dict[str, str]:
    await asyncio.sleep(random.uniform(0.02, 0.08))  # a realistic network delay
    event(logger, logging.INFO, "charge accepted", order_id=request.order_id)
    return {"status": "approved", "transaction_id": uuid.uuid4().hex}

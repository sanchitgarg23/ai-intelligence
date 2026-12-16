"""Charge through the payment provider, then record the result."""
import logging
from dataclasses import dataclass
from typing import Any, Protocol

from shoplib.logs import event


class Provider(Protocol):
    async def charge(self, order_id: str, amount_cents: int) -> str:
        """Return "approved" or "declined"; raise if the provider cannot be used."""
        ...


class PaymentStore(Protocol):
    async def save(self, order_id: str, amount_cents: int, status: str) -> None: ...


@dataclass
class Outcome:
    status_code: int
    status: str
    failure_reason: str | None = None


async def take_payment(order_id: str, amount_cents: int, provider: Provider, store: PaymentStore,
                       logger: logging.Logger) -> Outcome:
    try:
        answer = await provider.charge(order_id, amount_cents)
    except Exception as error:
        event(logger, logging.ERROR, "payment provider call failed", order_id=order_id, reason=type(error).__name__)
        await store.save(order_id, amount_cents, "error")
        return Outcome(502, "error", "provider_error")
    await store.save(order_id, amount_cents, answer)
    if answer != "approved":
        event(logger, logging.WARNING, "payment declined", order_id=order_id)
        return Outcome(402, answer, "declined")
    event(logger, logging.INFO, "payment approved", order_id=order_id)
    return Outcome(200, answer)

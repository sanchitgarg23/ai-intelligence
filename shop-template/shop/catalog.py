"""Product list: read from the Redis cache, or from the database if the cache cannot help."""
import json
import logging
from typing import Any

from shoplib.logs import event

CACHE_KEY = "products"

Product = dict[str, Any]


async def list_products(cache: Any, pool: Any, ttl: int, logger: logging.Logger) -> list[Product]:
    try:
        cached = await cache.get(CACHE_KEY)
        if cached:
            return json.loads(cached)
    except Exception as error:
        event(logger, logging.WARNING, "cache unavailable, reading from database", reason=type(error).__name__)
        cache = None
    async with pool.acquire(timeout=3) as conn:
        rows = await conn.fetch("SELECT id, name, price_cents FROM products ORDER BY id")
    products = [dict(row) for row in rows]
    if cache is not None:
        try:
            await cache.set(CACHE_KEY, json.dumps(products), ex=ttl)
        except Exception as error:
            event(logger, logging.WARNING, "could not fill cache", reason=type(error).__name__)
    return products

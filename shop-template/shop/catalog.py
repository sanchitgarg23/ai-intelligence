"""Product list: kept in the Redis cache, or read from the database if the cache cannot help.

Working out the ratings is expensive, so a background task refreshes the cache before it expires
and customers do not have to wait for it.
"""
import json
import logging
from typing import Any

from shoplib.logs import event

CACHE_KEY = "products"
QUERY = ("SELECT p.id, p.name, p.price_cents, r.rating FROM products p "
         "JOIN all_product_ratings() r ON r.product_id = p.id WHERE NOT p.quarantined ORDER BY p.id")

Product = dict[str, Any]


async def read_from_database(pool: Any) -> list[Product]:
    async with pool.acquire(timeout=3) as conn:
        rows = await conn.fetch(QUERY)
    return [dict(row) for row in rows]


async def refresh(cache: Any, pool: Any, ttl: int, logger: logging.Logger) -> list[Product]:
    products = await read_from_database(pool)
    try:
        await cache.set(CACHE_KEY, json.dumps(products), ex=ttl)
    except Exception as error:
        event(logger, logging.WARNING, "could not fill cache", reason=type(error).__name__)
    return products


async def cached_products(cache: Any, pool: Any, ttl: int, logger: logging.Logger) -> list[Product]:
    try:
        cached = await cache.get(CACHE_KEY)
    except Exception as error:
        event(logger, logging.WARNING, "cache unavailable, reading from database", reason=type(error).__name__)
        return await read_from_database(pool)
    return json.loads(cached) if cached else await refresh(cache, pool, ttl, logger)


async def list_products(cache: Any, pool: Any, ttl: int, logger: logging.Logger) -> list[Product]:
    return await cached_products(cache, pool, ttl, logger)

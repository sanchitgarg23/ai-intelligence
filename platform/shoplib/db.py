"""A small connection pool, with its use visible in the metrics.

A pool is a fixed set of open database connections that requests borrow and give back.
Keeping it small means a mistake (not giving one back) shows up quickly.
"""
import os

import asyncpg
from prometheus_client import Gauge

POOL_MAX = 5
ACQUIRE_TIMEOUT_SECONDS = 3.0

POOL_IN_USE = Gauge("db_pool_in_use", "Database connections currently borrowed")
POOL_SIZE_LIMIT = Gauge("db_pool_max", "Largest number of connections this service may open")


async def create_pool() -> asyncpg.Pool:
    pool = await asyncpg.create_pool(os.environ["DATABASE_URL"], min_size=1, max_size=POOL_MAX,
                                     command_timeout=10)
    POOL_IN_USE.set_function(lambda: pool.get_size() - pool.get_idle_size())
    POOL_SIZE_LIMIT.set(POOL_MAX)
    return pool

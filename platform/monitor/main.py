"""Status page, database metrics and the alert loop."""
import asyncio
import json
import logging
import math
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import asyncpg
import httpx
from fastapi import FastAPI, Response
from fastapi.responses import FileResponse
from prometheus_client import CONTENT_TYPE_LATEST, Gauge, generate_latest

from monitor.alerts import Alerter

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("monitor")

PROMETHEUS = "http://prometheus:9090"
DATA = Path(os.environ.get("DATA_DIR", "/data"))
INCIDENTS = DATA / "incidents"
STATIC = Path(__file__).parent / "static"

DB_CONNECTIONS = Gauge("db_connections", "Connections open on the database server")
DB_LOCK_WAITS = Gauge("db_lock_waits", "Database sessions waiting for a lock")

# A short window reacts fast and forgets a brief restart quickly.
WINDOW = "15s"
QUERIES = {
    # Requests turned away by a rate limit are reported separately, not as failures.
    "success": f'sum(rate(checkouts_total{{outcome="success"}}[{WINDOW}])) / '
               f'sum(rate(checkouts_total{{outcome=~"success|failure"}}[{WINDOW}]))',
    "limited": f'sum(rate(checkouts_total{{outcome="limited"}}[{WINDOW}]))',
    "p95": f"histogram_quantile(0.95, sum by (le) (rate(checkout_duration_seconds_bucket[{WINDOW}])))",
    "traffic": f"sum(rate(checkouts_total[{WINDOW}]))",
}


async def prom_query(client: httpx.AsyncClient, query: str) -> list[tuple[dict[str, str], float]]:
    response = await client.get(f"{PROMETHEUS}/api/v1/query", params={"query": query})
    response.raise_for_status()
    results = response.json()["data"]["result"]
    return [(r["metric"], float(r["value"][1])) for r in results if not math.isnan(float(r["value"][1]))]


async def read_numbers(client: httpx.AsyncClient) -> dict[str, Any]:
    numbers: dict[str, Any] = {}
    for name, query in QUERIES.items():
        rows = await prom_query(client, query)
        numbers[name] = rows[0][1] if rows else None
    in_use = {m["service"]: v for m, v in await prom_query(client, f"max_over_time(db_pool_in_use[{WINDOW}])")}
    limits = {m["service"]: v for m, v in await prom_query(client, "db_pool_max")}
    up = {m["service"]: v for m, v in await prom_query(client, "up")}
    numbers["pools"] = {s: {"in_use": in_use.get(s, 0), "max": limits[s]} for s in sorted(limits)}
    numbers["down"] = sorted(s for s, v in up.items() if v == 0)
    for name in ("db_connections", "db_lock_waits"):
        rows = await prom_query(client, name)
        numbers[name] = rows[0][1] if rows else None
    return numbers


def read_releases(limit: int = 8) -> list[dict[str, Any]]:
    try:
        lines = (DATA / "releases.jsonl").read_text().splitlines()
    except OSError:
        return []
    releases = [json.loads(line) for line in lines if line.strip()]
    return [{k: v for k, v in r.items() if k != "diff"} for r in reversed(releases[-limit:])]


def read_incidents() -> list[dict[str, Any]]:
    incidents = [json.loads(p.read_text()) for p in INCIDENTS.glob("inc-*.json")]
    return sorted(incidents, key=lambda i: i["alerted_at"], reverse=True)


def save_incident(incident: dict[str, Any]) -> None:
    INCIDENTS.mkdir(parents=True, exist_ok=True)
    temporary = INCIDENTS / f".{incident['id']}.tmp"
    temporary.write_text(json.dumps(incident, indent=2))
    temporary.replace(INCIDENTS / f"{incident['id']}.json")  # readers never see half a file


async def measure_loop(app: FastAPI) -> None:
    alerter = Alerter(open_incident=next((i for i in read_incidents() if i["status"] == "open"), None))
    async with httpx.AsyncClient(timeout=3) as client:
        while True:
            try:
                numbers = await read_numbers(client)
                changed = alerter.observe(time.time(), numbers["success"], numbers["p95"])
                if changed:
                    save_incident(changed)
                    logger.info("incident %s %s: %s", changed["id"], changed["status"], changed["symptoms"])
                app.state.history.append({k: numbers[k] for k in ("success", "p95", "traffic")} | {"time": time.time()})
                del app.state.history[:-150]
                app.state.numbers = numbers
                app.state.measured_at = time.time()
            except Exception as error:
                logger.warning("could not measure: %s", error)
            await asyncio.sleep(2)


async def database_loop() -> None:
    conn: asyncpg.Connection | None = None
    while True:
        try:
            if conn is None or conn.is_closed():
                conn = await asyncpg.connect(os.environ["DATABASE_URL"], timeout=3)
            row = await conn.fetchrow(
                "SELECT count(*) AS total, count(*) FILTER (WHERE wait_event_type = 'Lock') AS waiting "
                "FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid()",
                timeout=3)
            DB_CONNECTIONS.set(row["total"])
            DB_LOCK_WAITS.set(row["waiting"])
        except Exception as error:
            logger.warning("database check failed: %s", error)
            conn = None
        await asyncio.sleep(2)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.history = []
    app.state.numbers = None
    app.state.measured_at = None
    tasks = [asyncio.create_task(measure_loop(app)), asyncio.create_task(database_loop())]
    yield
    for task in tasks:
        task.cancel()


app = FastAPI(title="monitor", lifespan=lifespan)


@app.get("/")
async def page() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/metrics")
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/status")
async def status() -> dict[str, Any]:
    fresh = app.state.measured_at is not None and time.time() - app.state.measured_at < 10
    return {
        "numbers": app.state.numbers if fresh else None,
        "history": app.state.history,
        "releases": read_releases(),
        "incidents": read_incidents()[:5],
    }

"""What every service shares: request ids, request logs, metrics and /health."""
import logging
import time
import uuid
from collections.abc import Awaitable, Callable

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from shoplib.logs import event, request_id_var

REQUEST_ID_HEADER = "X-Request-ID"

# A counter only goes up; Prometheus turns it into "per second". A histogram counts how many
# requests were faster than each limit, which is how percentiles such as p95 are computed.
REQUESTS = Counter("http_requests_total", "Requests handled", ["route", "status"])
LATENCY = Histogram("http_request_duration_seconds", "Response time", ["route"],
                    buckets=(0.025, 0.05, 0.1, 0.25, 0.5, 0.75, 1, 1.5, 2, 2.5, 3, 5, 10))


def client_limits() -> httpx.Limits:
    """No queue for outgoing connections: every call has its own timeout anyway.

    With a fixed limit, httpcore can lose a slot for good when a request times out while queuing,
    and after an overload the service would stay stuck until restarted.
    """
    return httpx.Limits(max_connections=None, max_keepalive_connections=20)


def outgoing_headers() -> dict[str, str]:
    """Pass the request id on, so one checkout can be followed through all services."""
    request_id = request_id_var.get()
    return {REQUEST_ID_HEADER: request_id} if request_id else {}


def instrument(app: FastAPI, logger: logging.Logger) -> None:
    @app.middleware("http")
    async def observe(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if request.url.path in ("/health", "/metrics"):
            return await call_next(request)
        request_id = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex
        token = request_id_var.set(request_id)
        start = time.perf_counter()
        try:
            try:
                response = await call_next(request)
            except Exception as error:
                logger.exception("unhandled error: %s", type(error).__name__)
                response = JSONResponse({"error": "internal error"}, status_code=500)
            duration = time.perf_counter() - start
            matched = request.scope.get("route")
            route = getattr(matched, "path", "unmatched")
            REQUESTS.labels(route, str(response.status_code)).inc()
            LATENCY.labels(route).observe(duration)
            level = logging.ERROR if response.status_code >= 500 else logging.INFO
            event(logger, level, "request completed", method=request.method, path=request.url.path,
                  status=response.status_code, duration_ms=round(duration * 1000, 1))
            response.headers[REQUEST_ID_HEADER] = request_id
            return response
        finally:
            request_id_var.reset(token)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics")
    async def metrics() -> Response:
        # CPU and memory (process_cpu_seconds_total, process_resident_memory_bytes)
        # are included automatically by prometheus_client on Linux.
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

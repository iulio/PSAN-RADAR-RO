"""Structured request logging, Prometheus metrics, and health probes."""

from __future__ import annotations

import time
import uuid

import structlog
from fastapi import APIRouter, Request, Response
from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest
from starlette.middleware.base import BaseHTTPMiddleware

from services import geospatial as store

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(20),
    cache_logger_on_first_use=True,
)
logger = structlog.get_logger(__name__)
registry = CollectorRegistry()
requests_total = Counter(
    "psan_http_requests_total", "HTTP requests", ["method", "path", "status"], registry=registry
)
request_duration = Histogram(
    "psan_http_request_duration_seconds", "HTTP request duration", ["method", "path"], registry=registry
)
router = APIRouter(tags=["Observability"])


class ObservabilityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id, path=request.url.path)
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            elapsed = time.perf_counter() - started
            route = request.scope.get("route")
            path = getattr(route, "path", request.url.path)
            requests_total.labels(request.method, path, str(status)).inc()
            request_duration.labels(request.method, path).observe(elapsed)
            logger.info("http_request", method=request.method, status=status, duration_seconds=round(elapsed, 6))


@router.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(generate_latest(registry), media_type="text/plain; version=0.0.4; charset=utf-8")


@router.get("/api/v1/health/live", tags=["Health"])
def liveness() -> dict:
    return {"status": "ok"}


@router.get("/api/v1/health/ready", tags=["Health"])
def readiness() -> dict:
    ready = store.gdf is not None and len(store._siruta_index) == len(store.gdf)
    if not ready:
        return Response(
            content='{"status":"not_ready","detail":"Geospatial store is not loaded"}',
            status_code=503,
            media_type="application/json",
        )
    return {"status": "ok", "total_records": len(store.gdf)}

"""PSAN Radar application composition root."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from grant_narrative_agent import draft_grant_narrative
from database import init_command_center_db
from field_surveys import register_geojson_update_callback, router as field_surveys_router
from knowhow_registry import knowhow_router
from materials_marketplace import router as marketplace_router
from observability import ObservabilityMiddleware, router as observability_router
from projects_pipeline import funding_router, projects_router
from routers.analytics import router as analytics_router
from routers.funding import router as funding_opportunities_router
from routers.interventions import router as interventions_router
from routers.radar import router as radar_router
from routers.tiles import router as tiles_router
from app.routers.geo_national import router as geo_national_router
from security import JWTAuthMiddleware, configure_cors
from services.geospatial import (
    get_data_quality_metadata,
    get_siruta_index,
    get_uat_entry_or_404,
    reload_geospatial_store,
)
from telemetry_engine import initialize_telemetry_database, router as telemetry_router
from volunteer_dispatch import router as volunteers_router


def create_app() -> FastAPI:
    app = FastAPI(
        title="PSAN Radar API",
        description=(
            "Mission-critical GIS decision-support, deterministic engineering sizing, "
            "permitting compliance, volunteer dispatch, and EU grant preparation platform "
            "for Engineers Without Borders Romania (Ingineri Fără Frontiere)."
        ),
        version="2.0.0",
    )
    configure_cors(app)
    app.add_middleware(JWTAuthMiddleware)
    app.add_middleware(ObservabilityMiddleware)
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        return response

    @app.exception_handler(HTTPException)
    async def rfc7807_http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        titles = {
            400: "Bad Request",
            404: "Resource Not Found",
            401: "Unauthorized",
            403: "Forbidden",
            409: "Conflict",
            422: "Unprocessable Entity",
            500: "Internal Server Error",
            503: "Service Unavailable",
        }
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "type": f"https://psan-radar.ewb.ro/problems/http-{exc.status_code}",
                "title": titles.get(exc.status_code, "HTTP Error"),
                "status": exc.status_code,
                "detail": exc.detail,
                "instance": str(request.url.path),
            },
            headers=exc.headers,
            media_type="application/problem+json",
        )

    for router in (
        observability_router,
        radar_router,
        tiles_router,
        analytics_router,
        interventions_router,
        funding_opportunities_router,
        field_surveys_router,
        telemetry_router,
        volunteers_router,
        marketplace_router,
        projects_router,
        funding_router,
        knowhow_router,
        geo_national_router,
    ):
        app.include_router(router)
    return app


@asynccontextmanager
async def lifespan(app: FastAPI):
    await initialize_telemetry_database()
    yield


app = create_app()
app.router.lifespan_context = lifespan
register_geojson_update_callback(reload_geospatial_store)


def __getattr__(name: str):
    """Keep legacy cache imports working after the router decomposition."""
    from services import geospatial

    if name in {
        "gdf",
        "_cached_geojson_dict",
        "_cached_geothermal_geojson",
        "_cached_data_quality",
        "_cached_county_summaries",
        "_siruta_index",
    }:
        return getattr(geospatial, name)
    raise AttributeError(name)

try:
    reload_geospatial_store()
except Exception as exc:
    print(f"Warning: Failed to load GeoJSON at startup: {exc}")

try:
    init_command_center_db()
except Exception as exc:
    print(f"Warning: Failed to initialize command center DB at startup: {exc}")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)

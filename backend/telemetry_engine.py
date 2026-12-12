"""
PSAN Radar — Phase 10: Real-Time IoT Telemetry & WebSocket Alert Engine
=======================================================================

Provides real-time monitoring of deployed off-grid PV/BESS kits, constructed
wetlands, and solar EduPod hubs across vulnerable Romanian UATs.
Broadcasts instant WebSocket alerts when:
  - Battery State of Charge (SoC) drops below 20% LiFePO4 safety reserve
  - Battery/inverter enclosure temperature exceeds 45.0 °C
  - Constructed wetland hydraulic water level exceeds 85.0 cm (overflow risk)
"""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    select,
)
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/telemetry", tags=["IoT Telemetry & Alerts"])

CRITICAL_SOC_THRESHOLD = 20.0      # % LiFePO4 minimum safe reserve
HIGH_TEMP_THRESHOLD_C = 45.0       # °C thermal runaway warning threshold
WETLAND_OVERFLOW_CM = 85.0         # cm HSSF gravel bed surcharge limit
CO2_FACTOR_KG_PER_KWH = 0.265      # kg CO2 avoided per kWh (Romanian grid factor)


# =============================================================================
# PYDANTIC SCHEMAS (Pydantic v2)
# =============================================================================

class SolarTelemetryPacket(BaseModel):
    asset_id: str = Field(..., min_length=1, description="Unique identifier of the deployed solar/BESS node")
    siruta: int = Field(..., ge=1000, le=999999, description="Romanian SIRUTA code of the host UAT")
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="ISO 8601 packet timestamp",
    )
    battery_soc_percent: float = Field(..., ge=0.0, le=100.0, description="Battery State of Charge (%)")
    pv_power_watts: float = Field(0.0, ge=0.0, description="Instantaneous PV generation (W)")
    load_power_watts: float = Field(0.0, ge=0.0, description="Instantaneous household/community load (W)")
    temperature_celsius: float = Field(22.0, ge=-40.0, le=85.0, description="Battery enclosure temperature (°C)")


class WaterTelemetryPacket(BaseModel):
    asset_id: str = Field(..., min_length=1, description="Unique identifier of the constructed wetland node")
    siruta: int = Field(..., ge=1000, le=999999, description="Romanian SIRUTA code of the host UAT")
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="ISO 8601 packet timestamp",
    )
    influent_flow_m3_day: float = Field(5.0, ge=0.0, description="Daily hydraulic flow rate (m³/day)")
    water_level_cm: float = Field(52.0, ge=0.0, le=150.0, description="Sub-surface bed water level (cm)")
    effluent_bod5_mg_l: float = Field(18.0, ge=0.0, description="Effluent BOD5 concentration (mg/L, NTPA-001 <= 25)")
    water_temperature_celsius: float = Field(11.5, ge=-10.0, le=45.0, description="Wetland water temperature (°C)")


class TelemetryIngestPayload(BaseModel):
    asset_id: str = Field(..., min_length=1, description="Unique identifier of the deployed telemetry node")
    siruta: int = Field(..., ge=1000, le=999999, description="Romanian SIRUTA code of the host UAT")
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="ISO 8601 packet timestamp",
    )
    battery_soc_percent: float = Field(80.0, ge=0.0, le=100.0, description="Battery State of Charge (%)")
    pv_power_watts: float = Field(0.0, ge=0.0, description="Instantaneous PV generation (W)")
    load_power_watts: float = Field(0.0, ge=0.0, description="Instantaneous household/community load (W)")
    temperature_celsius: float = Field(22.0, ge=-40.0, le=85.0, description="Battery enclosure temperature (°C)")
    water_level_cm: Optional[float] = Field(None, ge=0.0, le=150.0, description="Optional wetland water level (cm)")
    influent_flow_m3_day: Optional[float] = Field(None, ge=0.0, description="Optional wetland daily treated flow (m³/day)")


class TelemetryAssetStatus(BaseModel):
    asset_id: str
    siruta: int
    uat_name: str
    county: str
    asset_type: str
    battery_soc_percent: float
    pv_power_watts: float
    load_power_watts: float
    temperature_celsius: float
    cumulative_kwh: float
    co2_avoided_kg: float
    treated_water_m3: float = 0.0
    status: str  # NOMINAL | WARNING | CRITICAL
    last_seen: str


class TelemetryAlert(BaseModel):
    type: str = "alert"
    alert_type: str = "critical_battery"
    severity: str = "CRITICAL"
    asset_id: str
    siruta: int
    battery_soc_percent: float
    pv_power_watts: float
    load_power_watts: float
    temperature_celsius: float
    message: str
    timestamp: str


class TelemetrySummaryResponse(BaseModel):
    active_assets_count: int
    total_kwh_generated: float
    co2_avoided_kg: float
    total_treated_water_m3: float
    critical_alerts_count: int
    active_alerts: List[TelemetryAlert]
    assets: List[TelemetryAssetStatus]
    timestamp: str


class PersistedTelemetryAlert(TelemetryAlert):
    """Durable alert representation used by the new replay/state endpoints."""

    id: str
    value: Optional[float] = None
    acknowledged: bool = False
    acknowledged_at: Optional[str] = None
    resolved: bool = False
    resolved_at: Optional[str] = None
    status: str = "ACTIVE"


class TelemetryReplayResponse(BaseModel):
    readings: List[Dict[str, Any]]
    alerts: List[PersistedTelemetryAlert]
    timestamp: str


# =============================================================================
# ASYNC PERSISTENCE (lazy so importing this module never requires an event loop)
# =============================================================================

_DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "telemetry.db"
_DEFAULT_DATABASE_URL = f"sqlite+aiosqlite:///{_DEFAULT_DB_PATH.as_posix()}"
_metadata = MetaData()

telemetry_assets = Table(
    "telemetry_assets",
    _metadata,
    Column("asset_id", String(128), primary_key=True),
    Column("siruta", Integer, nullable=False, index=True),
    Column("uat_name", String(255), nullable=False),
    Column("county", String(128), nullable=False),
    Column("asset_type", String(128), nullable=False),
    Column("battery_soc_percent", Float, nullable=False),
    Column("pv_power_watts", Float, nullable=False),
    Column("load_power_watts", Float, nullable=False),
    Column("temperature_celsius", Float, nullable=False),
    Column("cumulative_kwh", Float, nullable=False),
    Column("co2_avoided_kg", Float, nullable=False),
    Column("treated_water_m3", Float, nullable=False),
    Column("status", String(16), nullable=False),
    Column("last_seen", String(64), nullable=False),
)

telemetry_readings = Table(
    "telemetry_readings",
    _metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("asset_id", String(128), nullable=False, index=True),
    Column("siruta", Integer, nullable=False, index=True),
    Column("timestamp", String(64), nullable=False),
    Column("timestamp_utc", DateTime(timezone=True), nullable=False, index=True),
    Column("battery_soc_percent", Float, nullable=False),
    Column("pv_power_watts", Float, nullable=False),
    Column("load_power_watts", Float, nullable=False),
    Column("temperature_celsius", Float, nullable=False),
    Column("water_level_cm", Float, nullable=True),
    Column("influent_flow_m3_day", Float, nullable=True),
    Column("cumulative_kwh", Float, nullable=False),
    Column("co2_avoided_kg", Float, nullable=False),
    Column("treated_water_m3", Float, nullable=False),
    Column("status", String(16), nullable=False),
)

telemetry_alerts = Table(
    "telemetry_alerts",
    _metadata,
    Column("id", String(36), primary_key=True),
    Column("asset_id", String(128), nullable=False, index=True),
    Column("siruta", Integer, nullable=False, index=True),
    Column("alert_type", String(64), nullable=False),
    Column("severity", String(16), nullable=False),
    Column("battery_soc_percent", Float, nullable=False),
    Column("pv_power_watts", Float, nullable=False),
    Column("load_power_watts", Float, nullable=False),
    Column("temperature_celsius", Float, nullable=False),
    Column("value", Float, nullable=True),
    Column("message", Text, nullable=False),
    Column("timestamp", String(64), nullable=False),
    Column("timestamp_utc", DateTime(timezone=True), nullable=False, index=True),
    Column("acknowledged", Boolean, nullable=False, default=False),
    Column("acknowledged_at", String(64), nullable=True),
    Column("resolved", Boolean, nullable=False, default=False),
    Column("resolved_at", String(64), nullable=True),
)

_engine: Optional[AsyncEngine] = None
_engine_url: Optional[str] = None
_schema_initialized = False
_state_restored = False


def _database_url() -> str:
    configured = os.getenv("DATABASE_URL", _DEFAULT_DATABASE_URL).strip()
    if configured.startswith("sqlite:///"):
        return configured.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
    if configured.startswith("sqlite://"):
        return configured.replace("sqlite://", "sqlite+aiosqlite://", 1)
    if configured.startswith("postgresql://"):
        return configured.replace("postgresql://", "postgresql+asyncpg://", 1)
    if configured.startswith("postgres://"):
        return configured.replace("postgres://", "postgresql+asyncpg://", 1)
    return configured


def _get_engine() -> AsyncEngine:
    global _engine, _engine_url, _schema_initialized, _state_restored
    url = _database_url()
    if _engine is not None and _engine_url == url:
        return _engine
    # NullPool prevents a connection created by TestClient's portal loop from
    # being reused by a later ASGITransport request on another event loop.
    _engine = create_async_engine(url, poolclass=NullPool, pool_pre_ping=True)
    _engine_url = url
    _schema_initialized = False
    _state_restored = False
    return _engine


def _timestamp_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


async def initialize_telemetry_database() -> bool:
    """Initialize on startup or first use; return False instead of stopping ingestion."""
    global _schema_initialized
    try:
        engine = _get_engine()
        if _schema_initialized:
            return True
        url = make_url(_database_url())
        if url.get_backend_name() == "sqlite" and url.database not in (None, "", ":memory:"):
            Path(url.database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        async with engine.begin() as connection:
            await connection.run_sync(_metadata.create_all)
            for asset in INITIAL_ASSETS.values():
                result = await connection.execute(
                    select(telemetry_assets.c.asset_id).where(
                        telemetry_assets.c.asset_id == asset["asset_id"]
                    )
                )
                if result.first() is None:
                    await connection.execute(telemetry_assets.insert().values(**asset))
        _schema_initialized = True
        return True
    except Exception as exc:
        logger.error("Telemetry database unavailable during initialization: %s", exc, exc_info=True)
        return False


async def _load_persisted_state() -> None:
    """Best-effort state restoration for ASGITransport, which skips lifespan events."""
    global _state_restored
    if not await initialize_telemetry_database() or _state_restored:
        return
    try:
        assert _engine is not None
        async with _engine.connect() as connection:
            asset_rows = (await connection.execute(select(telemetry_assets))).mappings().all()
            alert_rows = (
                await connection.execute(
                    select(telemetry_alerts).order_by(telemetry_alerts.c.timestamp_utc, telemetry_alerts.c.id)
                )
            ).mappings().all()
        for row in asset_rows:
            _assets_store[row["asset_id"]] = {
                key: row[key] for key in TelemetryAssetStatus.model_fields
            }
        memory_alerts = dict(_alert_records)
        _alert_records.clear()
        for row in alert_rows:
            _alert_records[row["id"]] = _alert_from_row(row)
        for alert_id, alert in memory_alerts.items():
            _alert_records.setdefault(alert_id, alert)
        _alerts_history[:] = sorted(
            _alert_records.values(), key=lambda alert: (_timestamp_utc(alert.timestamp), alert.id)
        )
        _state_restored = True
    except Exception as exc:
        logger.error("Telemetry database state restoration failed: %s", exc, exc_info=True)


async def _persist_packet(
    payload: TelemetryIngestPayload,
    asset: Dict[str, Any],
    alert: Optional[PersistedTelemetryAlert],
) -> bool:
    if not await initialize_telemetry_database():
        return False
    try:
        assert _engine is not None
        timestamp_utc = _timestamp_utc(payload.timestamp)
        reading = {
            **payload.model_dump(),
            "cumulative_kwh": asset["cumulative_kwh"],
            "co2_avoided_kg": asset["co2_avoided_kg"],
            "treated_water_m3": asset["treated_water_m3"],
            "status": asset["status"],
            "timestamp_utc": timestamp_utc,
        }
        async with _engine.begin() as connection:
            result = await connection.execute(
                telemetry_assets.update()
                .where(telemetry_assets.c.asset_id == asset["asset_id"])
                .values(**asset)
            )
            if result.rowcount == 0:
                await connection.execute(telemetry_assets.insert().values(**asset))
            await connection.execute(telemetry_readings.insert().values(**reading))
            if alert is not None:
                await connection.execute(
                    telemetry_alerts.insert().values(
                        **_alert_database_values(alert, timestamp_utc)
                    )
                )
        return True
    except Exception as exc:
        logger.error(
            "Telemetry packet for asset %s was accepted in memory but could not be persisted: %s",
            payload.asset_id,
            exc,
            exc_info=True,
        )
        return False


def _alert_from_row(row: Dict[str, Any]) -> PersistedTelemetryAlert:
    values = dict(row)
    values.pop("timestamp_utc", None)
    values["type"] = "alert"
    values["status"] = (
        "RESOLVED" if values["resolved"] else "ACKNOWLEDGED" if values["acknowledged"] else "ACTIVE"
    )
    return PersistedTelemetryAlert(**values)


def _alert_database_values(alert: PersistedTelemetryAlert, timestamp_utc: datetime) -> Dict[str, Any]:
    values = alert.model_dump(exclude={"type", "status"})
    values["timestamp_utc"] = timestamp_utc
    return values


async def _set_alert_state(alert_id: str, action: str) -> PersistedTelemetryAlert:
    """Update durable alert state, with an in-memory fallback during DB outages."""
    now = _now_iso()
    alert = _alert_records.get(alert_id)
    if alert is None and await initialize_telemetry_database():
        try:
            assert _engine is not None
            async with _engine.connect() as connection:
                row = (
                    await connection.execute(
                        select(telemetry_alerts).where(telemetry_alerts.c.id == alert_id)
                    )
                ).mappings().first()
            if row is not None:
                alert = _alert_from_row(row)
                _alert_records[alert_id] = alert
        except Exception as exc:
            logger.error("Telemetry alert lookup failed for %s: %s", alert_id, exc, exc_info=True)
    if alert is None:
        raise HTTPException(status_code=404, detail=f"Telemetry alert {alert_id} was not found")

    changes: Dict[str, Any]
    if action == "acknowledge":
        changes = {"acknowledged": True, "acknowledged_at": now}
    else:
        changes = {"resolved": True, "resolved_at": now}
    updated = alert.model_copy(update={**changes, "status": action.upper() if action == "acknowledge" else "RESOLVED"})
    # ACKNOWLEDGED is clearer than ACKNOWLEDGE in API responses.
    if action == "acknowledge":
        updated = updated.model_copy(update={"status": "ACKNOWLEDGED"})

    persisted = False
    if await initialize_telemetry_database():
        try:
            assert _engine is not None
            async with _engine.begin() as connection:
                await connection.execute(
                    telemetry_alerts.update().where(telemetry_alerts.c.id == alert_id).values(**changes)
                )
            persisted = True
        except Exception as exc:
            logger.error("Could not persist alert %s state change: %s", alert_id, exc, exc_info=True)
    if not persisted:
        logger.warning("Alert %s state changed in memory only because the database is unavailable", alert_id)
    _alert_records[alert_id] = updated
    _alerts_history[:] = [updated if item.id == alert_id else item for item in _alerts_history]
    return updated


@router.on_event("startup")
async def _telemetry_startup() -> None:
    await _load_persisted_state()


# =============================================================================
# IN-MEMORY STATE & WEBSOCKET CONNECTION MANAGER
# =============================================================================

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


INITIAL_ASSETS: Dict[str, Dict[str, Any]] = {
    "ewb-pv-240009-01": {
        "asset_id": "ewb-pv-240009-01",
        "siruta": 240009,
        "uat_name": "Comuna Ceatalchioi",
        "county": "Tulcea",
        "asset_type": "OFFGRID_PV_BESS_5KWP",
        "battery_soc_percent": 84.5,
        "pv_power_watts": 3420.0,
        "load_power_watts": 910.0,
        "temperature_celsius": 24.2,
        "cumulative_kwh": 4820.5,
        "co2_avoided_kg": round(4820.5 * CO2_FACTOR_KG_PER_KWH, 2),
        "treated_water_m3": 0.0,
        "status": "NOMINAL",
        "last_seen": _now_iso(),
    },
    "ewb-pv-210003-01": {
        "asset_id": "ewb-pv-210003-01",
        "siruta": 210003,
        "uat_name": "Comuna Pungești",
        "county": "Vaslui",
        "asset_type": "EDUPOD_SOLAR_HUB",
        "battery_soc_percent": 78.0,
        "pv_power_watts": 2890.0,
        "load_power_watts": 1150.0,
        "temperature_celsius": 23.1,
        "cumulative_kwh": 3610.0,
        "co2_avoided_kg": round(3610.0 * CO2_FACTOR_KG_PER_KWH, 2),
        "treated_water_m3": 0.0,
        "status": "NOMINAL",
        "last_seen": _now_iso(),
    },
    "ewb-pv-200001-01": {
        "asset_id": "ewb-pv-200001-01",
        "siruta": 200001,
        "uat_name": "Comuna Chiojdeni",
        "county": "Vrancea",
        "asset_type": "OFFGRID_PV_BESS_3KWP",
        "battery_soc_percent": 91.2,
        "pv_power_watts": 2150.0,
        "load_power_watts": 640.0,
        "temperature_celsius": 21.8,
        "cumulative_kwh": 2945.8,
        "co2_avoided_kg": round(2945.8 * CO2_FACTOR_KG_PER_KWH, 2),
        "treated_water_m3": 0.0,
        "status": "NOMINAL",
        "last_seen": _now_iso(),
    },
    "ewb-cw-210004-01": {
        "asset_id": "ewb-cw-210004-01",
        "siruta": 210004,
        "uat_name": "Comuna Băcești",
        "county": "Vaslui",
        "asset_type": "HSSF_CONSTRUCTED_WETLAND_50PE",
        "battery_soc_percent": 88.0,
        "pv_power_watts": 650.0,
        "load_power_watts": 180.0,
        "temperature_celsius": 19.5,
        "cumulative_kwh": 1223.7,
        "co2_avoided_kg": round(1223.7 * CO2_FACTOR_KG_PER_KWH, 2),
        "treated_water_m3": 1840.5,
        "status": "NOMINAL",
        "last_seen": _now_iso(),
    },
}

_assets_store: Dict[str, Dict[str, Any]] = {k: dict(v) for k, v in INITIAL_ASSETS.items()}
_alerts_history: List[PersistedTelemetryAlert] = []
_alert_records: Dict[str, PersistedTelemetryAlert] = {}


class TelemetryConnectionManager:
    """Manages active WebSocket subscribers for real-time telemetry alerts."""

    def __init__(self) -> None:
        self.active_connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        self.active_connections.discard(websocket)

    async def broadcast_json(self, payload: Dict[str, Any]) -> None:
        stale: List[WebSocket] = []
        for connection in list(self.active_connections):
            try:
                await connection.send_json(payload)
            except Exception:
                stale.append(connection)
        for conn in stale:
            self.disconnect(conn)


manager = TelemetryConnectionManager()


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.get("/assets", response_model=List[TelemetryAssetStatus])
async def list_telemetry_assets(siruta: Optional[int] = None) -> List[TelemetryAssetStatus]:
    """Return all monitored IoT telemetry assets, optionally filtered by SIRUTA."""
    await _load_persisted_state()
    assets = list(_assets_store.values())
    if siruta is not None:
        assets = [a for a in assets if a["siruta"] == siruta]
    return [TelemetryAssetStatus(**a) for a in assets]


@router.get("/summary", response_model=TelemetrySummaryResponse)
async def get_telemetry_summary() -> TelemetrySummaryResponse:
    """Return live aggregated energy, CO2 avoidance (0.265 kg CO2/kWh), and treated water metrics."""
    await _load_persisted_state()
    assets = [TelemetryAssetStatus(**a) for a in _assets_store.values()]
    total_kwh = round(sum(a.cumulative_kwh for a in assets), 2)
    total_co2 = round(total_kwh * CO2_FACTOR_KG_PER_KWH, 2)
    total_water = round(sum(a.treated_water_m3 for a in assets), 2)
    critical_alerts = [
        alert for alert in _alerts_history
        if alert.severity == "CRITICAL" and not alert.resolved
    ][-10:]
    return TelemetrySummaryResponse(
        active_assets_count=len(assets),
        total_kwh_generated=total_kwh,
        co2_avoided_kg=total_co2,
        total_treated_water_m3=total_water,
        critical_alerts_count=len(critical_alerts),
        active_alerts=critical_alerts,
        assets=assets,
        timestamp=_now_iso(),
    )


@router.post("/ingest", status_code=status.HTTP_200_OK)
async def ingest_telemetry_packet(payload: TelemetryIngestPayload) -> Dict[str, Any]:
    """
    Ingest a real-time IoT telemetry packet from an off-grid solar/BESS or wetland node.
    Evaluates deterministic alert rules:
      1. battery_soc_percent < 20.0% -> critical_battery
      2. temperature_celsius > 45.0°C -> high_temperature
      3. water_level_cm > 85.0 cm -> wetland_overflow
    """
    await _load_persisted_state()
    existing = _assets_store.get(payload.asset_id)
    incremental_kwh = round((payload.pv_power_watts / 1000.0) * 0.25, 3)
    prev_kwh = existing["cumulative_kwh"] if existing else 1250.0
    new_kwh = round(prev_kwh + incremental_kwh, 2)
    new_co2 = round(new_kwh * CO2_FACTOR_KG_PER_KWH, 2)
    prev_water = existing.get("treated_water_m3", 0.0) if existing else 0.0
    inc_water = round((payload.influent_flow_m3_day or 0.0) / 96.0, 3)
    new_water = round(prev_water + inc_water, 2)

    is_low_soc = payload.battery_soc_percent < CRITICAL_SOC_THRESHOLD
    is_high_temp = payload.temperature_celsius > HIGH_TEMP_THRESHOLD_C
    is_overflow = payload.water_level_cm is not None and payload.water_level_cm > WETLAND_OVERFLOW_CM

    if is_low_soc or is_high_temp or is_overflow:
        node_status = "CRITICAL"
    elif payload.battery_soc_percent < 35.0:
        node_status = "WARNING"
    else:
        node_status = "NOMINAL"

    asset_record = {
        "asset_id": payload.asset_id,
        "siruta": payload.siruta,
        "uat_name": existing["uat_name"] if existing else f"UAT {payload.siruta}",
        "county": existing["county"] if existing else "România",
        "asset_type": existing["asset_type"] if existing else "OFFGRID_PV_BESS_KIT",
        "battery_soc_percent": payload.battery_soc_percent,
        "pv_power_watts": payload.pv_power_watts,
        "load_power_watts": payload.load_power_watts,
        "temperature_celsius": payload.temperature_celsius,
        "cumulative_kwh": new_kwh,
        "co2_avoided_kg": new_co2,
        "treated_water_m3": new_water,
        "status": node_status,
        "last_seen": payload.timestamp,
    }
    _assets_store[payload.asset_id] = asset_record

    alert_emitted: Optional[Dict[str, Any]] = None
    if is_low_soc or is_high_temp or is_overflow:
        if is_low_soc:
            alert_type = "critical_battery"
            msg = (
                f"CRITICAL BATTERY ALERT: Node {payload.asset_id} (SIRUTA {payload.siruta}) "
                f"SoC dropped to {payload.battery_soc_percent:.1f}% (< {CRITICAL_SOC_THRESHOLD:.0f}% LiFePO4 reserve)."
            )
        elif is_high_temp:
            alert_type = "high_temperature"
            msg = (
                f"CRITICAL THERMAL ALERT: Node {payload.asset_id} (SIRUTA {payload.siruta}) "
                f"enclosure temperature reached {payload.temperature_celsius:.1f}°C (> {HIGH_TEMP_THRESHOLD_C:.0f}°C)."
            )
        else:
            alert_type = "wetland_overflow"
            msg = (
                f"CRITICAL WETLAND OVERFLOW ALERT: Node {payload.asset_id} (SIRUTA {payload.siruta}) "
                f"bed level reached {payload.water_level_cm:.1f} cm (> {WETLAND_OVERFLOW_CM:.0f} cm)."
            )

        alert = PersistedTelemetryAlert(
            id=str(uuid4()),
            type="alert",
            alert_type=alert_type,
            severity="CRITICAL",
            asset_id=payload.asset_id,
            siruta=payload.siruta,
            battery_soc_percent=payload.battery_soc_percent,
            pv_power_watts=payload.pv_power_watts,
            load_power_watts=payload.load_power_watts,
            temperature_celsius=payload.temperature_celsius,
            value=(
                payload.battery_soc_percent if is_low_soc
                else payload.temperature_celsius if is_high_temp
                else payload.water_level_cm
            ),
            message=msg,
            timestamp=payload.timestamp,
        )
        _alerts_history.append(alert)
        _alert_records[alert.id] = alert
        await _persist_packet(payload, asset_record, alert)
        # Keep the original WebSocket and ingest response schema unchanged.
        alert_emitted = TelemetryAlert(**alert.model_dump()).model_dump()
        await manager.broadcast_json(alert_emitted)
    else:
        await _persist_packet(payload, asset_record, None)
        await manager.broadcast_json({
            "type": "telemetry_update",
            "asset": asset_record,
            "timestamp": payload.timestamp,
        })

    return {
        "status": "ingested",
        "asset": asset_record,
        "alert_triggered": alert_emitted is not None,
        "alert": alert_emitted,
    }


@router.get("/replay", response_model=TelemetryReplayResponse)
async def replay_telemetry(
    since: Optional[str] = Query(default=None, description="Replay records at or after this ISO 8601 timestamp"),
    asset_id: Optional[str] = None,
    siruta: Optional[int] = None,
    limit: int = Query(default=100, ge=1, le=1000),
) -> TelemetryReplayResponse:
    """Replay durable readings and alerts after a WebSocket reconnection."""
    if not await initialize_telemetry_database():
        raise HTTPException(status_code=503, detail="Telemetry persistence is temporarily unavailable")
    try:
        since_utc = _timestamp_utc(since) if since else None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="since must be a valid ISO 8601 timestamp") from exc

    reading_query = select(telemetry_readings)
    alert_query = select(telemetry_alerts)
    if since_utc is not None:
        reading_query = reading_query.where(telemetry_readings.c.timestamp_utc >= since_utc)
        alert_query = alert_query.where(telemetry_alerts.c.timestamp_utc >= since_utc)
    if asset_id is not None:
        reading_query = reading_query.where(telemetry_readings.c.asset_id == asset_id)
        alert_query = alert_query.where(telemetry_alerts.c.asset_id == asset_id)
    if siruta is not None:
        reading_query = reading_query.where(telemetry_readings.c.siruta == siruta)
        alert_query = alert_query.where(telemetry_alerts.c.siruta == siruta)
    reading_query = reading_query.order_by(
        telemetry_readings.c.timestamp_utc, telemetry_readings.c.id
    ).limit(limit)
    alert_query = alert_query.order_by(
        telemetry_alerts.c.timestamp_utc, telemetry_alerts.c.id
    ).limit(limit)
    try:
        assert _engine is not None
        async with _engine.connect() as connection:
            reading_rows = (await connection.execute(reading_query)).mappings().all()
            alert_rows = (await connection.execute(alert_query)).mappings().all()
    except Exception as exc:
        logger.error("Telemetry replay query failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=503, detail="Telemetry persistence is temporarily unavailable") from exc

    readings = []
    for row in reading_rows:
        reading = dict(row)
        reading.pop("timestamp_utc", None)
        readings.append(reading)
    return TelemetryReplayResponse(
        readings=readings,
        alerts=[_alert_from_row(row) for row in alert_rows],
        timestamp=_now_iso(),
    )


@router.post("/alerts/{alert_id}/acknowledge", response_model=PersistedTelemetryAlert)
async def acknowledge_telemetry_alert(alert_id: str) -> PersistedTelemetryAlert:
    """Acknowledge an alert without removing it from the active alert summary."""
    return await _set_alert_state(alert_id, "acknowledge")


@router.post("/alerts/{alert_id}/resolve", response_model=PersistedTelemetryAlert)
async def resolve_telemetry_alert(alert_id: str) -> PersistedTelemetryAlert:
    """Resolve an alert and remove it from the active alert summary."""
    return await _set_alert_state(alert_id, "resolve")


@router.post("/clear-alerts", status_code=status.HTTP_200_OK)
async def clear_telemetry_alerts() -> Dict[str, Any]:
    """Resolve active alerts and restore demo nodes to nominal SoC."""
    await _load_persisted_state()
    now = _now_iso()
    for alert_id, alert in list(_alert_records.items()):
        if not alert.resolved:
            updated = alert.model_copy(
                update={"resolved": True, "resolved_at": now, "status": "RESOLVED"}
            )
            _alert_records[alert_id] = updated
    _alerts_history[:] = [_alert_records[alert.id] for alert in _alerts_history]
    for asset in _assets_store.values():
        if asset["battery_soc_percent"] < CRITICAL_SOC_THRESHOLD:
            asset["battery_soc_percent"] = 82.0
            asset["status"] = "NOMINAL"
    if await initialize_telemetry_database():
        try:
            assert _engine is not None
            async with _engine.begin() as connection:
                await connection.execute(
                    telemetry_alerts.update()
                    .where(telemetry_alerts.c.resolved.is_(False))
                    .values(resolved=True, resolved_at=now)
                )
                for asset in _assets_store.values():
                    await connection.execute(
                        telemetry_assets.update()
                        .where(telemetry_assets.c.asset_id == asset["asset_id"])
                        .values(
                            battery_soc_percent=asset["battery_soc_percent"],
                            status=asset["status"],
                        )
                    )
        except Exception as exc:
            logger.error("Could not persist clear-alerts operation: %s", exc, exc_info=True)
    return {"status": "cleared", "active_alerts": 0}


@router.websocket("/ws")
async def telemetry_websocket_endpoint(websocket: WebSocket) -> None:
    """Real-time WebSocket stream for telemetry updates and critical alerts."""
    await manager.connect(websocket)
    try:
        while True:
            msg = await websocket.receive_text()
            if msg.strip().lower() == "ping":
                await websocket.send_json({"type": "pong", "timestamp": _now_iso()})
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)

"""Redis-backed response cache with an explicit in-memory development fallback."""

from __future__ import annotations

import json
import os
import time
from typing import Any

import redis.asyncio as redis
import structlog

logger = structlog.get_logger(__name__)
_MEMORY: dict[str, tuple[float, Any]] = {}
_redis: redis.Redis | None = None
_redis_available = True


def _client() -> redis.Redis | None:
    global _redis
    url = os.getenv("REDIS_URL")
    if not url:
        return None
    if _redis is None:
        _redis = redis.from_url(url, decode_responses=True, socket_timeout=0.5)
    return _redis


async def get_json(key: str) -> Any | None:
    client = _client()
    if client is not None and _redis_available:
        try:
            value = await client.get(key)
            return json.loads(value) if value is not None else None
        except Exception as exc:
            globals()["_redis_available"] = False
            logger.warning("cache_read_fallback", error=str(exc))
    item = _MEMORY.get(key)
    if item is None or item[0] <= time.monotonic():
        _MEMORY.pop(key, None)
        return None
    return item[1]


async def set_json(key: str, value: Any, ttl_seconds: int = 300) -> None:
    client = _client()
    if client is not None and _redis_available:
        try:
            await client.set(key, json.dumps(value, ensure_ascii=False), ex=ttl_seconds)
            return
        except Exception as exc:
            globals()["_redis_available"] = False
            logger.warning("cache_write_fallback", error=str(exc))
    _MEMORY[key] = (time.monotonic() + ttl_seconds, value)


async def invalidate(prefix: str) -> None:
    for key in [key for key in _MEMORY if key.startswith(prefix)]:
        _MEMORY.pop(key, None)
    client = _client()
    if client is None:
        return
    try:
        async for key in client.scan_iter(match=f"{prefix}*"):
            await client.delete(key)
        globals()["_redis_available"] = True
    except Exception as exc:
        globals()["_redis_available"] = False
        logger.warning("cache_invalidate_fallback", error=str(exc))


async def invalidate_assessment(siruta: int | None = None) -> None:
    await invalidate("psan:counties:")
    await invalidate("psan:bom:")
    if siruta is not None:
        await invalidate(f"psan:dossier:{siruta}:")

"""Environment-driven CORS and JWT authorization for state-changing routes."""

from __future__ import annotations

import os
from enum import IntEnum

import jwt
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


class Role(IntEnum):
    VIEWER = 1
    FIELD_ENGINEER = 2
    ADMIN = 3


def cors_origins() -> list[str]:
    return [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
        if origin.strip()
    ]


def configure_cors(app: FastAPI) -> None:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )


def auth_enabled() -> bool:
    return os.getenv("AUTH_REQUIRED", "true").lower() in {"1", "true", "yes"}


def problem(request: Request, status: int, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={
            "type": f"https://psan-radar.ewb.ro/problems/http-{status}",
            "title": {401: "Unauthorized", 403: "Forbidden", 503: "Service Unavailable"}.get(status, "HTTP Error"),
            "status": status,
            "detail": detail,
            "instance": request.url.path,
        },
        headers={"WWW-Authenticate": "Bearer"} if status == 401 else None,
    )


class JWTAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method in {"GET", "HEAD", "OPTIONS"} or not auth_enabled():
            return await call_next(request)
        secret = os.getenv("JWT_SECRET", "")
        if not secret:
            return problem(request, 503, "JWT_SECRET is not configured; write access is disabled.")
        authorization = request.headers.get("Authorization", "")
        if not authorization.startswith("Bearer "):
            return problem(request, 401, "A bearer token is required for write operations.")
        try:
            claims = jwt.decode(
                authorization.removeprefix("Bearer ").strip(),
                secret,
                algorithms=["HS256"],
                issuer=os.getenv("JWT_ISSUER", "psan-radar"),
                audience=os.getenv("JWT_AUDIENCE", "psan-radar-api"),
                options={"require": ["exp", "sub", "role"]},
            )
            role = Role[claims["role"]]
            if role < Role.FIELD_ENGINEER:
                return problem(request, 403, "FIELD_ENGINEER or ADMIN role is required.")
            request.state.user = {"sub": claims["sub"], "role": role.name}
        except (jwt.PyJWTError, KeyError, ValueError):
            return problem(request, 401, "The bearer token is invalid or expired.")
        return await call_next(request)

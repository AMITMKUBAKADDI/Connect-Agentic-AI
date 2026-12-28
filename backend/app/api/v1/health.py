"""Health and readiness endpoints (unauthenticated for Render wake/probes)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.session import get_engine

router = APIRouter(tags=["Health"])


@router.get("/health")
async def liveness(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    """Lightweight liveness check — zero DB call so Render wakes rapidly."""
    return {
        "status": "ok",
        "service": settings.app_name,
        "env": settings.app_env,
        "db_configured": settings.is_db_configured,
        "auth_configured": settings.is_auth_configured,
    }


@router.get("/health/ready")
async def readiness(settings: Annotated[Settings, Depends(get_settings)]) -> JSONResponse:
    """Check database connectivity readiness."""
    if not settings.is_db_configured:
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "reason": "DATABASE_URL is not configured."},
        )
    try:
        engine = get_engine()
        async with AsyncSession(engine) as session:
            await session.execute(text("SELECT 1"))
        return JSONResponse(status_code=200, content={"status": "ready", "database": "connected"})
    except Exception as exc:  # noqa: BLE001
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "database": "unreachable", "detail": str(exc)},
        )

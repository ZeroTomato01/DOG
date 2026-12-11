from datetime import datetime, timezone

from fastapi import APIRouter, Request

from app.core.config import get_settings
from app.services.registry import registry

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    """Liveness check: the backend process is up."""
    return {"status": "ok"}


@router.get("/status")
async def status(request: Request) -> dict:
    """Overall system status for the frontend.

    Vision comes from the live service registry; the robot service is a
    placeholder until it exists.
    """
    settings = get_settings()
    db = getattr(request.app.state, "db", None)
    return {
        "application": settings.app_name,
        "version": settings.version,
        "time": datetime.now(timezone.utc).isoformat(),
        "services": {
            "robot": {"state": "offline"},
            "vision": registry.summary("vision"),
            "database": {"state": "ok" if db and await db.ping() else "error"},
        },
    }

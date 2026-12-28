import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Response
from sqlalchemy import text

from app.api.deps import SettingsDep
from app.core.db import get_sessionmaker
from app.providers.factory import is_configured

router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)


@router.get("/health")
async def health(response: Response, settings: SettingsDep) -> dict[str, Any]:
    try:
        async with asyncio.timeout(3), get_sessionmaker()() as session:
            await session.execute(text("SELECT 1"))
        database = True
    except Exception:
        logger.exception("health_check_failed")
        database = False
        response.status_code = 503
    return {
        "status": "ok" if database else "unavailable",
        "database": database,
        "ai_provider": settings.ai_provider,
        "ai_configured": is_configured(settings),
    }

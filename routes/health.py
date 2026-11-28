from datetime import datetime
from typing import Dict, Any
from fastapi import APIRouter
from config import get_settings

settings = get_settings()
router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/", response_model=Dict[str, Any])
async def health_check():
    return {
        "status": "healthy",
        "version": getattr(settings, "APP_VERSION", "1.0.0"),
        "timestamp": datetime.utcnow().isoformat(),
        "service": getattr(settings, "APP_NAME", "Rental Agreement Red-Flag Scanner"),
    }


@router.get("/detailed", response_model=Dict[str, Any])
async def detailed_health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "services": {
            "api": "connected",
        },
    }
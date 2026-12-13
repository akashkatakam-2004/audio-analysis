from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..ai.pipeline import run_pending
from ..db import get_db, SessionLocal
from ..deps import admin_or_manager, current_user
from ..models import User
from ..config import get_settings

router = APIRouter(prefix="/admin", tags=["admin"])
settings = get_settings()


@router.get("/config")
def config(user: User = Depends(current_user)):
    return {
        "ai_provider": settings.ai_provider,
        "ai_model": settings.ai_model,
        "gateway_configured": bool(settings.model_gateway_url),
        "gateway_mode": settings.model_gateway_mode,
        "pipeline_interval_hours": settings.pipeline_interval_hours,
        "retention_days": settings.retention_days,
        "fcm_configured": bool(settings.fcm_server_key),
    }


@router.post("/pipeline/run")
def run_now(
    limit: int = 20,
    db: Session = Depends(get_db),
    _: User = Depends(admin_or_manager),
):
    """Run the batch manually instead of waiting for the 3-hour job."""
    return run_pending(db, limit=limit)

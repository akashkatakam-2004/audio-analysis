from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import Call, Parent, Report, User
from ..schemas import DashboardOut
from ..serializers import call_out

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardOut)
def summary(db: Session = Depends(get_db), user: User = Depends(current_user)):
    now = datetime.now(timezone.utc)
    day_start = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)

    conds = []
    parent_conds = []
    if user.role == "counselor":
        conds.append(Call.counselor_id == user.id)
        parent_conds.append(Parent.counselor_id == user.id)

    calls_today = db.scalar(
        select(func.count(Call.id)).where(*conds, Call.started_at >= day_start)
    ) or 0
    pending = db.scalar(
        select(func.count(Call.id)).where(
            *conds, Call.status.in_(["requested", "dialing", "uploaded", "processing"])
        )
    ) or 0
    avg = db.scalar(
        select(func.avg(Report.score))
        .join(Call, Call.id == Report.call_id)
        .where(*conds, Report.created_at >= now - timedelta(days=30))
    )
    total_parents = db.scalar(select(func.count(Parent.id)).where(*parent_conds)) or 0

    status_rows = db.execute(
        select(Call.status, func.count(Call.id)).where(*conds).group_by(Call.status)
    ).all()
    recent = db.scalars(
        select(Call).where(*conds).order_by(Call.started_at.desc()).limit(8)
    ).all()

    return {
        "calls_today": calls_today,
        "pending_reports": pending,
        "avg_score": round(float(avg), 1) if avg is not None else None,
        "total_parents": total_parents,
        "calls_by_status": {status: count for status, count in status_rows},
        "recent_calls": [call_out(c) for c in recent],
    }

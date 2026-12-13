from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import admin_or_manager, current_user
from ..models import Call, Report, User, now
from ..schemas import ReportOut, ReviewIn

router = APIRouter(prefix="/reports", tags=["reports"])


def _get_report(db: Session, user: User, report_id: str) -> Report:
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")
    call = db.get(Call, report.call_id)
    if user.role == "counselor" and (call is None or call.counselor_id != user.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This report belongs to another counselor")
    return report


@router.get("", response_model=list[ReportOut])
def list_reports(
    limit: int = 100,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    query = (
        select(Report)
        .join(Call, Call.id == Report.call_id)
        .order_by(Report.created_at.desc())
        .limit(min(limit, 500))
    )
    if user.role == "counselor":
        query = query.where(Call.counselor_id == user.id)
    return db.scalars(query).all()


@router.get("/{report_id}", response_model=ReportOut)
def get_report(report_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _get_report(db, user, report_id)


@router.post("/{report_id}/review", response_model=ReportOut)
def review_report(
    report_id: str,
    body: ReviewIn,
    db: Session = Depends(get_db),
    user: User = Depends(admin_or_manager),
):
    report = _get_report(db, user, report_id)
    if body.results is not None:
        report.results = body.results
    if body.summary is not None:
        report.summary = body.summary
    report.reviewed_by = user.id
    report.reviewed_at = now()
    db.commit()
    db.refresh(report)
    return report

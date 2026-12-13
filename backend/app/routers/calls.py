from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import admin_or_manager, current_user
from ..models import Call, ChecklistItem, Parent, Report, Transcript, User, now
from ..schemas import CallCreate, CallDetailOut, CallOut, CallUpdate, ChecklistItemOut
from ..serializers import call_out
from ..services.notify import send_call_request
from ..ai.pipeline import process_call

router = APIRouter(prefix="/calls", tags=["calls"])
settings = get_settings()


def _get_call(db: Session, user: User, call_id: str) -> Call:
    call = db.get(Call, call_id)
    if call is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Call not found")
    if user.role == "counselor" and call.counselor_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This call belongs to another counselor")
    return call


def _scope(query, user: User):
    if user.role == "counselor":
        return query.where(Call.counselor_id == user.id)
    return query


@router.post("", response_model=CallOut, status_code=201)
def create_call(
    body: CallCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    parent = db.get(Parent, body.parent_id)
    if parent is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Parent not found")

    if user.role == "counselor":
        if parent.counselor_id and parent.counselor_id != user.id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Parent is assigned to another counselor")
        counselor = user
    else:
        counselor = db.get(User, parent.counselor_id) if parent.counselor_id else None
        if counselor is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "Assign this parent to a counselor first"
            )

    call = Call(
        parent_id=parent.id,
        counselor_id=counselor.id,
        started_at=now(),
        status="requested" if body.source == "web" else "dialing",
        source=body.source,
    )
    db.add(call)
    db.commit()
    db.refresh(call)

    if body.source == "web":
        send_call_request(counselor.fcm_token, call.id, parent.name, parent.phone)
    return call_out(call)


@router.get("", response_model=list[CallOut])
def list_calls(
    status_filter: str | None = None,
    parent_id: str | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    query = _scope(select(Call).order_by(Call.started_at.desc()), user)
    if status_filter:
        query = query.where(Call.status == status_filter)
    if parent_id:
        query = query.where(Call.parent_id == parent_id)
    return [call_out(c) for c in db.scalars(query.limit(min(limit, 500))).all()]


@router.get("/{call_id}", response_model=CallDetailOut)
def get_call(call_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    call = _get_call(db, user, call_id)
    transcript = db.scalar(select(Transcript).where(Transcript.call_id == call.id))
    report = db.scalar(select(Report).where(Report.call_id == call.id))
    return {
        "call": call_out(call),
        "transcript": {"segments": transcript.segments} if transcript else None,
        "report": report,
    }


@router.patch("/{call_id}", response_model=CallOut)
def update_call(
    call_id: str,
    body: CallUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    call = _get_call(db, user, call_id)
    if call.status == "done" and body.status and body.status != "done":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A completed call cannot change status")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(call, key, value)
    db.commit()
    db.refresh(call)
    return call_out(call)


@router.post("/{call_id}/audio", response_model=CallOut)
async def upload_audio(
    call_id: str,
    file: UploadFile = File(...),
    duration_seconds: int = Form(0),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    call = _get_call(db, user, call_id)
    storage = Path(settings.storage_dir) / "calls"
    storage.mkdir(parents=True, exist_ok=True)

    suffix = Path(file.filename or "audio.m4a").suffix or ".m4a"
    name = f"{call_id}-{uuid.uuid4().hex[:6]}{suffix}"
    destination = storage / name
    with destination.open("wb") as out:
        while chunk := await file.read(1024 * 1024):
            out.write(chunk)

    if destination.stat().st_size == 0:
        destination.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Uploaded file is empty")

    call.audio_path = f"calls/{name}"
    call.duration_seconds = duration_seconds or call.duration_seconds
    call.status = "uploaded"
    call.error = None
    db.commit()
    db.refresh(call)
    return call_out(call)


@router.get("/{call_id}/audio")
def get_audio(call_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    call = _get_call(db, user, call_id)
    if not call.audio_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No audio for this call")
    path = Path(settings.storage_dir) / call.audio_path
    if not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Audio file was removed")
    return FileResponse(path, filename=path.name)


@router.post("/{call_id}/retry", response_model=CallOut)
def retry_call(call_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    call = _get_call(db, user, call_id)
    if call.status != "failed":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only failed calls can be retried")
    call.status = "uploaded" if call.audio_path else "recording_missing"
    call.error = None
    db.commit()
    db.refresh(call)
    return call_out(call)


@router.post("/{call_id}/process", response_model=CallOut)
def process_call_now(
    call_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(admin_or_manager),
):
    """Process one uploaded call immediately instead of waiting for the batch."""
    call = _get_call(db, user, call_id)
    if not call.audio_path:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Upload audio before processing")
    if call.status not in ("uploaded", "failed"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only uploaded or failed calls can be processed")
    process_call(db, call)
    db.refresh(call)
    return call_out(call)


@router.get("/meta/checklist", response_model=list[ChecklistItemOut], include_in_schema=False)
def checklist_for_calls(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return db.scalars(
        select(ChecklistItem).where(ChecklistItem.active.is_(True)).order_by(ChecklistItem.order_index)
    ).all()

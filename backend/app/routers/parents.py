import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import Parent, User
from ..schemas import ParentCreate, ParentOut, ParentUpdate
from ..serializers import parent_out

router = APIRouter(prefix="/parents", tags=["parents"])


def _scoped(db: Session, user: User):
    query = select(Parent).order_by(Parent.name)
    if user.role == "counselor":
        query = query.where(Parent.counselor_id == user.id)
    return query


def _get_parent(db: Session, user: User, parent_id: str) -> Parent:
    parent = db.get(Parent, parent_id)
    if parent is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Parent not found")
    if user.role == "counselor" and parent.counselor_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This parent is assigned to another counselor")
    return parent


@router.get("", response_model=list[ParentOut])
def list_parents(
    search: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    query = _scoped(db, user)
    if search:
        like = f"%{search.strip()}%"
        query = query.where(
            or_(Parent.name.ilike(like), Parent.phone.ilike(like), Parent.student_name.ilike(like))
        )
    return [parent_out(p) for p in db.scalars(query).all()]


@router.post("", response_model=ParentOut, status_code=201)
def create_parent(
    body: ParentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    counselor_id = body.counselor_id if user.role in ("admin", "manager") else user.id
    parent = Parent(
        name=body.name.strip(),
        phone=body.phone.strip(),
        student_name=(body.student_name or "").strip() or None,
        notes=body.notes,
        counselor_id=counselor_id,
    )
    db.add(parent)
    db.commit()
    db.refresh(parent)
    return parent_out(parent)


@router.patch("/{parent_id}", response_model=ParentOut)
def update_parent(
    parent_id: str,
    body: ParentUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    parent = _get_parent(db, user, parent_id)
    data = body.model_dump(exclude_unset=True)
    if user.role == "counselor":
        data.pop("counselor_id", None)
    for key, value in data.items():
        setattr(parent, key, value)
    db.commit()
    db.refresh(parent)
    return parent_out(parent)


@router.delete("/{parent_id}", status_code=204)
def delete_parent(
    parent_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    from ..models import Call

    parent = _get_parent(db, user, parent_id)
    if db.scalar(select(Call.id).where(Call.parent_id == parent.id).limit(1)):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This parent has calls. Keep the history instead of deleting the parent.",
        )
    db.delete(parent)
    db.commit()


@router.post("/import", response_model=dict)
async def import_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """CSV headers: name,phone,student_name (optional counselor_email)."""
    raw = (await file.read()).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(raw))
    needed = {"name", "phone"}
    if not reader.fieldnames or not needed.issubset({f.strip().lower() for f in reader.fieldnames}):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "CSV needs at least name,phone columns")

    created, skipped = 0, 0
    for row in reader:
        row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        if not row.get("name") or not row.get("phone"):
            skipped += 1
            continue
        counselor_id = user.id
        if user.role in ("admin", "manager") and row.get("counselor_email"):
            counselor = db.scalar(select(User).where(User.email == row["counselor_email"].lower()))
            if counselor:
                counselor_id = counselor.id
        db.add(
            Parent(
                name=row["name"],
                phone=row["phone"],
                student_name=row.get("student_name") or None,
                counselor_id=counselor_id,
            )
        )
        created += 1
    db.commit()
    return {"created": created, "skipped": skipped}

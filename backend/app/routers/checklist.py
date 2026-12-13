from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import admin_only, current_user
from ..models import ChecklistItem, User
from ..schemas import ChecklistItemCreate, ChecklistItemOut, ChecklistItemUpdate

router = APIRouter(prefix="/checklist", tags=["checklist"])


@router.get("", response_model=list[ChecklistItemOut])
def list_items(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return db.scalars(
        select(ChecklistItem).order_by(ChecklistItem.order_index, ChecklistItem.created_at)
    ).all()


@router.post("", response_model=ChecklistItemOut, status_code=201)
def create_item(
    body: ChecklistItemCreate,
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
):
    item = ChecklistItem(**body.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{item_id}", response_model=ChecklistItemOut)
def update_item(
    item_id: str,
    body: ChecklistItemUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
):
    item = db.get(ChecklistItem, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Checklist item not found")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=204)
def delete_item(
    item_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(admin_only),
):
    item = db.get(ChecklistItem, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Checklist item not found")
    db.delete(item)
    db.commit()

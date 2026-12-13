from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import User
from ..schemas import LoginIn, TokenOut, UserOut
from ..security import create_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    identifier = body.identifier.strip()
    user = db.scalar(
        select(User).where(
            or_(User.email == identifier.lower(), User.phone == identifier)
        )
    )
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email/phone or password")
    if not user.active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is disabled")
    return {
        "access_token": create_token(user.id, user.role),
        "token_type": "bearer",
        "user": user,
    }


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user

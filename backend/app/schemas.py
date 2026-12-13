from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Role = Literal["admin", "manager", "counselor"]
CallStatus = Literal[
    "requested", "dialing", "uploaded", "processing", "done", "failed", "recording_missing"
]


# ---------- auth ----------
class LoginIn(BaseModel):
    identifier: str = Field(description="Email or phone")
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


# ---------- users ----------
class UserBase(BaseModel):
    name: str
    email: EmailStr | None = None
    phone: str | None = None
    role: Role = "counselor"
    active: bool = True


class UserCreate(UserBase):
    password: str = Field(min_length=6)


class UserUpdate(BaseModel):
    name: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    role: Role | None = None
    active: bool | None = None
    password: str | None = Field(default=None, min_length=6)


class UserOut(UserBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime


# ---------- parents ----------
class ParentBase(BaseModel):
    name: str
    phone: str
    student_name: str | None = None
    counselor_id: str | None = None
    notes: str | None = None


class ParentCreate(ParentBase):
    pass


class ParentUpdate(BaseModel):
    name: str | None = None
    phone: str | None = None
    student_name: str | None = None
    counselor_id: str | None = None
    notes: str | None = None


class ParentOut(ParentBase):
    model_config = ConfigDict(from_attributes=True)
    id: str
    created_at: datetime
    counselor_name: str | None = None


# ---------- checklist ----------
class ChecklistItemBase(BaseModel):
    text: str
    weight: int = 1
    active: bool = True
    order_index: int = 0


class ChecklistItemCreate(ChecklistItemBase):
    pass


class ChecklistItemUpdate(BaseModel):
    text: str | None = None
    weight: int | None = None
    active: bool | None = None
    order_index: int | None = None


class ChecklistItemOut(ChecklistItemBase):
    model_config = ConfigDict(from_attributes=True)
    id: str


# ---------- calls ----------
class CallCreate(BaseModel):
    parent_id: str
    source: Literal["app", "web"] = "app"


class CallUpdate(BaseModel):
    status: CallStatus | None = None
    duration_seconds: int | None = None


class CallOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    parent_id: str
    counselor_id: str
    started_at: datetime
    duration_seconds: int
    audio_path: str | None
    status: str
    source: str
    error: str | None
    parent_name: str | None = None
    parent_phone: str | None = None
    student_name: str | None = None
    counselor_name: str | None = None
    report_score: float | None = None


# ---------- reports ----------
class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    call_id: str
    score: float
    counselor_label: str | None
    results: list
    summary: str | None
    reviewed_by: str | None
    reviewed_at: datetime | None
    created_at: datetime

    # Checklist coverage
    checklist_coverage_json: str | None = None
    missed_points_json: str | None = None

    # Parent analysis
    parent_likes_json: str | None = None
    parent_doubts_json: str | None = None
    parent_objections_json: str | None = None
    parent_buying_signals_json: str | None = None

    # Counselor performance
    counselor_weak_points_json: str | None = None
    counselor_improvements_json: str | None = None

    # Sales & next steps
    sales_increase_points_json: str | None = None
    next_best_action_json: str | None = None

    # Scores 1-5
    opening_score: float | None = None
    opening_reason: str | None = None
    needs_discovery_score: float | None = None
    needs_discovery_reason: str | None = None
    product_explanation_score: float | None = None
    product_explanation_reason: str | None = None
    objection_handling_score: float | None = None
    objection_handling_reason: str | None = None
    closing_score: float | None = None
    closing_reason: str | None = None
    tone_and_empathy_score: float | None = None
    tone_and_empathy_reason: str | None = None

    # Transcript segments from Gemini
    transcript_segments: str | None = None


class ReviewIn(BaseModel):
    results: list | None = None
    summary: str | None = None


class CallDetailOut(BaseModel):
    call: CallOut
    transcript: dict | None = None
    report: ReportOut | None = None
class DashboardOut(BaseModel):
    calls_today: int
    pending_reports: int
    avg_score: float | None
    total_parents: int
    calls_by_status: dict[str, int]
    recent_calls: list[CallOut]


TokenOut.model_rebuild()

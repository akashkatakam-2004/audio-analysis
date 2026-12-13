import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def uid() -> str:
    return uuid.uuid4().hex[:12]


def now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    role: Mapped[str] = mapped_column(String(20), default="counselor")  # admin | manager | counselor
    password_hash: Mapped[str] = mapped_column(String(300))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    fcm_token: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    parents: Mapped[list["Parent"]] = relationship(back_populates="counselor")


class Parent(Base):
    __tablename__ = "parents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(20), index=True)
    student_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    counselor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    counselor: Mapped[User | None] = relationship(back_populates="parents")


class ChecklistItem(Base):
    __tablename__ = "checklist_items"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    text: Mapped[str] = mapped_column(Text)
    weight: Mapped[int] = mapped_column(Integer, default=1)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Call(Base):
    __tablename__ = "calls"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    parent_id: Mapped[str] = mapped_column(ForeignKey("parents.id"), index=True)
    counselor_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    audio_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    # requested | dialing | uploaded | processing | done | failed | recording_missing
    status: Mapped[str] = mapped_column(String(30), default="requested", index=True)
    source: Mapped[str] = mapped_column(String(20), default="app")  # app | web
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    parent: Mapped[Parent] = relationship()
    counselor: Mapped[User] = relationship()
    transcript: Mapped["Transcript | None"] = relationship(back_populates="call", uselist=False)
    report: Mapped["Report | None"] = relationship(back_populates="call", uselist=False)


class Transcript(Base):
    __tablename__ = "transcripts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    call_id: Mapped[str] = mapped_column(ForeignKey("calls.id"), unique=True)
    segments: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    call: Mapped[Call] = relationship(back_populates="transcript")


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    call_id: Mapped[str] = mapped_column(ForeignKey("calls.id"), unique=True)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    counselor_label: Mapped[str | None] = mapped_column(String(20), nullable=True)
    results: Mapped[list] = mapped_column(JSON, default=list)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    counselor_said_json: Mapped[str] = mapped_column(JSON, nullable=True)
    checklist_coverage_json: Mapped[str] = mapped_column(JSON, nullable=True)
    missed_points_json: Mapped[str] = mapped_column(JSON, nullable=True)
    parent_likes_json: Mapped[str] = mapped_column(JSON, nullable=True)
    parent_doubts_json: Mapped[str] = mapped_column(JSON, nullable=True)
    parent_objections_json: Mapped[str] = mapped_column(JSON, nullable=True)
    parent_buying_signals_json: Mapped[str] = mapped_column(JSON, nullable=True)
    counselor_weak_points_json: Mapped[str] = mapped_column(JSON, nullable=True)
    counselor_improvements_json: Mapped[str] = mapped_column(JSON, nullable=True)
    sales_increase_points_json: Mapped[str] = mapped_column(JSON, nullable=True)
    next_best_action_json: Mapped[str] = mapped_column(JSON, nullable=True)
    transcript_segments: Mapped[str] = mapped_column(JSON, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

    # Scores 1-5
    opening_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    opening_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    needs_discovery_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    needs_discovery_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    product_explanation_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    product_explanation_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    objection_handling_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    objection_handling_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    closing_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    closing_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    tone_and_empathy_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    tone_and_empathy_reason: Mapped[str | None] = mapped_column(String, nullable=True)

    call: Mapped[Call] = relationship(back_populates="report")

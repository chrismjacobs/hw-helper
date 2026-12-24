"""Homework Quest tables (focusMode.MD §5). Prefixed quest_ to keep them apart from the writing app.

A quest belongs to a student (the existing profile), so it can use that student's 生字 sets.
The append-only quest_events log is the source of truth; see replay.py.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db
from ..models import JSONType, new_token, utcnow


class QuestProfile(db.Model):
    """Per-student buddy, mechanic settings (merged over replay.DEFAULTS) and display link."""
    __tablename__ = "quest_profiles"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), primary_key=True)
    buddy_name: Mapped[str] = mapped_column(String(30), default="Pip")
    buddy_color: Mapped[str] = mapped_column(String(7), default="#4DA3FF")
    settings: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    display_token: Mapped[str] = mapped_column(String(64), unique=True, default=new_token)
    # Golden rings banked from finished sessions (a running session starts from this; see replay.py).
    rings: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Bubble Blaster shop: helpers bought with rings and not used yet, item -> purchase id (one of
    # each at most; kept until used, across tests). See api/shop.py.
    shop_items: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class QuestTaskTemplate(db.Model):
    __tablename__ = "quest_task_templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("adults.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    icon: Mapped[str] = mapped_column(String(16), default="star")
    # 'time': levels are chunks of time. 'vocab': levels are groups of characters from a 生字 set.
    kind: Mapped[str] = mapped_column(String(8), default="time")
    default_levels: Mapped[int] = mapped_column(Integer, default=2)
    default_minutes_per_level: Mapped[int] = mapped_column(Integer, default=10)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)


class QuestSession(db.Model):
    __tablename__ = "quest_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    local_date: Mapped[date] = mapped_column(Date)
    # setup | active | ended (materialised from the events, for queries only)
    status: Mapped[str] = mapped_column(String(12), default="setup")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    rings_start: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # balance at creation
    rings_end: Mapped[Optional[int]] = mapped_column(Integer)  # balance banked when it ended

    tasks: Mapped[list["QuestSessionTask"]] = relationship(cascade="all, delete-orphan",
                                                           order_by="QuestSessionTask.position")
    events: Mapped[list["QuestEvent"]] = relationship(cascade="all, delete-orphan",
                                                      order_by="QuestEvent.id")


class QuestSessionTask(db.Model):
    __tablename__ = "quest_session_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("quest_sessions.id", ondelete="CASCADE"), index=True)
    template_id: Mapped[Optional[int]] = mapped_column(ForeignKey("quest_task_templates.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(60))   # snapshot of the template
    icon: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(8), default="time")
    position: Mapped[int] = mapped_column(Integer, default=0)
    levels: Mapped[int] = mapped_column(Integer, default=1)
    minutes_per_level: Mapped[int] = mapped_column(Integer, default=10)
    set_id: Mapped[Optional[int]] = mapped_column(ForeignKey("sets.id", ondelete="SET NULL"))
    # vocab tasks: one list per level, e.g. [["國", "赤", "定"], ["前", "後"]]. null stands for a
    # character when no set was picked (the display draws a dot).
    level_chars: Mapped[Optional[list[list[str]]]] = mapped_column(JSONType)


class QuestRingUse(db.Model):
    """Rings a parent took off the total in exchange for something (the "Use rings" button)."""
    __tablename__ = "quest_ring_uses"
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(String(80))
    session_id: Mapped[Optional[int]] = mapped_column(ForeignKey("quest_sessions.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class QuestEvent(db.Model):
    __tablename__ = "quest_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("quest_sessions.id", ondelete="CASCADE"), index=True)
    ts_ms: Mapped[int] = mapped_column(BigInteger)  # server time
    type: Mapped[str] = mapped_column(String(24))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    source: Mapped[str] = mapped_column(String(8), default="remote")  # remote | display | system

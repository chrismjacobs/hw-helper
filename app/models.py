"""Database models. See CLAUDE.md §4 for the design notes."""
from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .extensions import db

JSONType = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def new_join_code() -> str:
    # Short, unambiguous, easy for a child to type: 6 chars, no 0/O/1/I.
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(6))


class Adult(db.Model):
    __tablename__ = "adults"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="parent")  # parent | teacher
    parent_pin_hash: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    groups: Mapped[list["Group"]] = relationship(back_populates="owner", cascade="all, delete-orphan")


class Group(db.Model):
    __tablename__ = "groups"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("adults.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    join_code: Mapped[str] = mapped_column(String(12), unique=True, default=new_join_code)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    owner: Mapped[Adult] = relationship(back_populates="groups")
    students: Mapped[list["Student"]] = relationship(back_populates="group", cascade="all, delete-orphan",
                                                     order_by="Student.id")


class Student(db.Model):
    __tablename__ = "students"
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    nickname: Mapped[str] = mapped_column(String(60))
    avatar: Mapped[str] = mapped_column(String(16), default="🐼")
    pin_hash: Mapped[Optional[str]] = mapped_column(String(255))
    login_token: Mapped[str] = mapped_column(String(64), unique=True, default=new_token)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    group: Mapped[Group] = relationship(back_populates="students")
    settings_row: Mapped[Optional["StudentSettings"]] = relationship(cascade="all, delete-orphan",
                                                                     uselist=False)


class StudentSettings(db.Model):
    __tablename__ = "student_settings"
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), primary_key=True)
    settings: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class VocabSet(db.Model):
    __tablename__ = "sets"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("adults.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    unit: Mapped[Optional[int]] = mapped_column(Integer)
    shared: Mapped[bool] = mapped_column(Boolean, default=False)
    # 'zh': 生字 set (items are single characters, each with words).
    # 'en': English spelling set (items are English words in `char`, `meaning` holds a Chinese gloss,
    # no words, no zhuyin). 'ja': Japanese (items are a kanji, kanji word or kana word in `char`, its
    # kana reading in `zhuyin`, a gloss in `meaning`, no words). Fixed when the set is created.
    lang: Mapped[str] = mapped_column(String(2), default="zh", server_default="zh")
    # The lesson's text (課文), optional: {title, author, paragraphs: [{text, zhuyin: [one per char]}]}.
    # English sets: {title, author, paragraphs: [{text}]}. Japanese: the same, with furigana written
    # into the text as 漢字{よみ}.
    # Kept in the database only, never in the repo: textbook stories are the publisher's copyright.
    reading: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONType)
    # Recorded read-aloud clips (ElevenLabs), made by `flask audio`: {spoken text: clip id}, the MP3
    # at /api/audio/<id>.mp3. Texts not listed use the device voice. See app/audio.py.
    audio: Mapped[Optional[dict[str, str]]] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    items: Mapped[list["SetItem"]] = relationship(back_populates="set", cascade="all, delete-orphan",
                                                  order_by="SetItem.sort")


class SetItem(db.Model):
    __tablename__ = "set_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    set_id: Mapped[int] = mapped_column(ForeignKey("sets.id", ondelete="CASCADE"), index=True)
    char: Mapped[str] = mapped_column(String(32))  # one hanzi, or the spelling word in an 'en' set
    zhuyin: Mapped[str] = mapped_column(String(32), default="")
    meaning: Mapped[str] = mapped_column(String(200), default="")
    sort: Mapped[int] = mapped_column(Integer, default=0)

    set: Mapped[VocabSet] = relationship(back_populates="items")
    words: Mapped[list["ItemWord"]] = relationship(back_populates="item", cascade="all, delete-orphan",
                                                   order_by="ItemWord.sort")


class ItemWord(db.Model):
    __tablename__ = "item_words"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("set_items.id", ondelete="CASCADE"), index=True)
    word: Mapped[str] = mapped_column(String(8))
    zhuyin: Mapped[list[str]] = mapped_column(JSONType, default=list)  # one string per character
    meaning: Mapped[str] = mapped_column(String(200), default="")
    sort: Mapped[int] = mapped_column(Integer, default=0)

    item: Mapped[SetItem] = relationship(back_populates="words")


class Deck(db.Model):
    __tablename__ = "decks"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("adults.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    test_date: Mapped[Optional[Any]] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    deck_sets: Mapped[list["DeckSet"]] = relationship(cascade="all, delete-orphan", order_by="DeckSet.sort")
    assignments: Mapped[list["DeckAssignment"]] = relationship(cascade="all, delete-orphan")


class DeckSet(db.Model):
    __tablename__ = "deck_sets"
    deck_id: Mapped[int] = mapped_column(ForeignKey("decks.id", ondelete="CASCADE"), primary_key=True)
    set_id: Mapped[int] = mapped_column(ForeignKey("sets.id", ondelete="CASCADE"), primary_key=True)
    sort: Mapped[int] = mapped_column(Integer, default=0)

    set: Mapped[VocabSet] = relationship()


class DeckAssignment(db.Model):
    __tablename__ = "deck_assignments"
    deck_id: Mapped[int] = mapped_column(ForeignKey("decks.id", ondelete="CASCADE"), primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CharOverride(db.Model):
    """Taiwan-standard stroke fixes. `data` is a full hanzi-writer JSON (or NULL for notice-only)."""
    __tablename__ = "char_overrides"
    char: Mapped[str] = mapped_column(String(1), primary_key=True)
    data: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONType)
    note: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Scan(db.Model):
    __tablename__ = "scans"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("adults.id", ondelete="CASCADE"), index=True)
    s3_key: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(16), default="uploaded")  # uploaded|extracting|ready|error
    extracted: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Attempt(db.Model):
    __tablename__ = "attempts"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)  # generated on the client
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    # item | word | para (target_id = set_id * 100 + paragraph index) | story (target_id = set_id)
    target_type: Mapped[str] = mapped_column(String(8))
    target_id: Mapped[int] = mapped_column(Integer)
    mode: Mapped[str] = mapped_column(String(8))  # watch | trace | write | order | gap | spell (English)
    mistakes: Mapped[int] = mapped_column(Integer, default=0)
    stars: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    settings_snapshot: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONType)
    client_created_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (db.Index("ix_attempts_target", "student_id", "target_type", "target_id"),)

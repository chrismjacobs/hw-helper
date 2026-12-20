import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")  # never overrides variables already set in the environment


def _db_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    # DATABASE_URL=sqlite selects the local dev database explicitly. (An "empty" value is not
    # reliable: PowerShell's $env:X = "" deletes the variable, so .env's Neon URL would load.)
    if not url or url.lower() == "sqlite":
        return f"sqlite:///{ROOT / 'instance' / 'dev.sqlite'}"
    # Use the psycopg 3 driver for Postgres URLs.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or "dev-only-change-me"
    SQLALCHEMY_DATABASE_URI = _db_url()
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = bool(os.environ.get("RENDER"))  # Render sets RENDER=true
    PERMANENT_SESSION_LIFETIME = timedelta(days=365)
    MAX_CONTENT_LENGTH = 15 * 1024 * 1024  # scan uploads

    FRONTEND_DIST = Path(os.environ.get("FRONTEND_DIST", ROOT / "frontend" / "dist"))
    STROKE_DATA_DIR = Path(os.environ.get("STROKE_DATA_DIR",
                                          ROOT / "frontend" / "node_modules" / "hanzi-writer-data"))
    # Japanese kanji + kana (AnimCJK), built by scripts/build_strokes_ja.py.
    STROKE_DATA_DIR_JA = Path(os.environ.get("STROKE_DATA_DIR_JA", ROOT / "data" / "strokes-ja"))

    S3_BUCKET = os.environ.get("S3_BUCKET") or os.environ.get("AWS_S3_BUCKET")
    S3_REGION = os.environ.get("AWS_S3_REGION") or os.environ.get("AWS_REGION")
    ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-opus-5-5")
    # Meaning fallback for words not in CC-CEDICT (only used when OPENAI_API_KEY is set).
    OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    INVITE_CODE = os.environ.get("INVITE_CODE")
    # The master account (full admin: sets, decks, scans, stroke fixes). Unset: the first adult created.
    MASTER_EMAIL = (os.environ.get("MASTER_EMAIL") or "").strip().lower() or None
    APP_TZ = os.environ.get("APP_TZ", "Asia/Taipei")  # Homework Quest: which day a session belongs to
    SOCKETIO_CORS_ORIGINS = [o.strip() for o in os.environ.get("SOCKETIO_CORS_ORIGINS", "").split(",")
                             if o.strip()] or None  # adult self-registration only when set

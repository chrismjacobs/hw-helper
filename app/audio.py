"""Recorded read-aloud clips, made with ElevenLabs text-to-speech (`flask audio make`).

The iPad's built-in voices sound poor for Japanese and English, so the texts the app reads aloud are
recorded ahead of time. Which texts: frontend/src/lib/clips.js (run through scripts/audio_texts.mjs,
so the list matches exactly what the screens speak). Each clip is an MP3 named by a hash of its
language, voice, model and text: unchanged text is never paid for twice, and a file never changes,
so the iPad can keep it for good. Clips are stored in S3 under audio/ (or instance/audio/ when no
bucket is set, for local work) and served by GET /api/audio/<id>.mp3; sets.audio maps each spoken
text to its clip id. Anything without a clip still uses the device voice.

Stories are the publisher's copyright, like the text in the database: clips live in the private
bucket and are never committed.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

from flask import Blueprint, Response, abort, current_app, request

from .config import ROOT

bp = Blueprint("audio", __name__)

API = "https://api.elevenlabs.io/v1"
DEFAULT_MODEL = "eleven_multilingual_v2"  # handles English, Mandarin and Japanese
OUTPUT_FORMAT = "mp3_44100_64"  # speech: small files, plenty of quality
ID_RE = re.compile(r"^[0-9a-f]{24}$")


def voice_for(lang: str) -> str | None:
    """ElevenLabs voice id for a language, from ELEVENLABS_VOICE_EN / _ZH / _JA."""
    return os.environ.get(f"ELEVENLABS_VOICE_{lang.upper()}") or None


def model_name() -> str:
    return os.environ.get("ELEVENLABS_MODEL") or DEFAULT_MODEL


def clip_id(lang: str, text: str, voice: str, model: str) -> str:
    return hashlib.sha256(f"{lang}\n{voice}\n{model}\n{text}".encode()).hexdigest()[:24]


# --- storage -------------------------------------------------------------------------------------

def _s3():
    import boto3
    return boto3.client("s3", region_name=current_app.config.get("S3_REGION"))


def _local_dir() -> Path:
    return Path(current_app.instance_path) / "audio"


def _key(cid: str) -> str:
    return f"audio/{cid}.mp3"


def clip_exists(cid: str) -> bool:
    bucket = current_app.config.get("S3_BUCKET")
    if not bucket:
        return (_local_dir() / f"{cid}.mp3").is_file()
    from botocore.exceptions import ClientError
    try:
        _s3().head_object(Bucket=bucket, Key=_key(cid))
        return True
    except ClientError:
        return False


def store_clip(cid: str, data: bytes) -> None:
    bucket = current_app.config.get("S3_BUCKET")
    if not bucket:
        _local_dir().mkdir(parents=True, exist_ok=True)
        (_local_dir() / f"{cid}.mp3").write_bytes(data)
        return
    _s3().put_object(Bucket=bucket, Key=_key(cid), Body=data, ContentType="audio/mpeg")


def load_clip(cid: str) -> bytes | None:
    bucket = current_app.config.get("S3_BUCKET")
    if not bucket:
        p = _local_dir() / f"{cid}.mp3"
        return p.read_bytes() if p.is_file() else None
    from botocore.exceptions import ClientError
    try:
        return _s3().get_object(Bucket=bucket, Key=_key(cid))["Body"].read()
    except ClientError:
        return None


@bp.get("/audio/<cid>.mp3")
def get_clip(cid: str):
    """Public on purpose (ids are unguessable hashes), so the service worker can cache it plainly."""
    if not ID_RE.match(cid):
        abort(404)
    data = load_clip(cid)
    if data is None:
        abort(404)
    resp = Response(data, mimetype="audio/mpeg")
    resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    # Safari fetches audio in byte ranges.
    return resp.make_conditional(request, accept_ranges=True, complete_length=len(data))


# --- ElevenLabs ----------------------------------------------------------------------------------

def _api_key() -> str:
    key = (os.environ.get("ELEVENLABS_API_KEY") or os.environ.get("ELEVENLABS_KEY") or "").strip()
    if not key:
        raise RuntimeError("Set ELEVENLABS_API_KEY (in .env) first.")
    return key


def _call(url: str, payload: dict | None = None) -> bytes:
    req = urllib.request.Request(url, data=json.dumps(payload).encode() if payload is not None else None,
                                 headers={"xi-api-key": _api_key(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"ElevenLabs {e.code}: {e.read().decode(errors='replace')[:300]}") from None


# Textbooks sometimes print a sound in zhuyin letters (a lamb's ㄇㄧㄝ) instead of a character. The
# voice would read the letter names, so it is sent a character with that sound. The clip stays keyed
# by the text as displayed.
SPOKEN = {"ㄇㄧㄝ": "咩"}


def spoken(text: str) -> str:
    for written, said in SPOKEN.items():
        text = text.replace(written, said)
    return text


def synthesize(text: str, voice: str, model: str) -> bytes:
    return _call(f"{API}/text-to-speech/{voice}?output_format={OUTPUT_FORMAT}",
                 {"text": spoken(text), "model_id": model})


def list_voices() -> list[dict]:
    return json.loads(_call(f"{API}/voices")).get("voices", [])


# --- what to record ------------------------------------------------------------------------------

def texts_for(sets: list[dict]) -> dict[int, list[dict]]:
    """{set id: [{text, kind}]} for set_out() dicts, from the frontend's own clipTexts()."""
    script = ROOT / "scripts" / "audio_texts.mjs"
    out = subprocess.run(["node", str(script)], input=json.dumps(sets, ensure_ascii=False),
                         capture_output=True, text=True, encoding="utf-8", check=False)
    if out.returncode:
        raise RuntimeError(f"audio_texts.mjs failed: {out.stderr.strip()[:500]}")
    return {int(k): v for k, v in json.loads(out.stdout).items()}

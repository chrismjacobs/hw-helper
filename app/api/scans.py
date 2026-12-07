"""Worksheet scans: upload → S3 → Claude vision extraction → human review in the app (CLAUDE.md §8).

The extraction is only ever a *draft*: the review screen shows it in the normal set editor and
nothing is saved as a set until an adult confirms it.
"""
from __future__ import annotations

import base64
import json
import threading
import uuid

from flask import Blueprint, abort, current_app, jsonify, request

from ..extensions import db
from ..models import Scan
from ..security import adult_required, current_adult
from ..zhuyin import normalise
from .util import get_or_404

bp = Blueprint("scans", __name__)

MEDIA_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # the browser downsizes photos before upload

EXTRACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "unit": {"type": "string", "description": "Unit/lesson number as written, or empty"},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "char": {"type": "string"},
                    "zhuyin": {"type": "string"},
                    "meaning": {"type": "string"},
                    "uncertain": {"type": "boolean"},
                    "words": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "word": {"type": "string"},
                                "zhuyin": {"type": "array", "items": {"type": "string"}},
                                "meaning": {"type": "string"},
                                "uncertain": {"type": "boolean"},
                                "note": {"type": "string"},
                            },
                            "required": ["word", "zhuyin", "meaning", "uncertain", "note"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["char", "zhuyin", "meaning", "uncertain", "words"],
                "additionalProperties": False,
            },
        },
        "notes": {"type": "string"},
    },
    "required": ["title", "unit", "items", "notes"],
    "additionalProperties": False,
}

PROMPT = """This is a photo of a Taiwanese primary-school Chinese worksheet (生字 / 造詞 practice).
Extract each main character (生字) and the words (詞語, 2–4 characters) written for it.

- Use Traditional Chinese characters only.
- Give zhuyin (注音) for each main character, and for each word one zhuyin string per character. \
Write the neutral tone dot before the syllable (e.g. ˙ㄗ). First tone has no mark.
- Give a short English meaning for each character and word, suitable for a child.
- A child wrote some of this. If a word is partly written in zhuyin instead of characters, \
infer the most likely word, set "uncertain": true and explain in "note" (e.g. "written as ㄈㄚˇ則").
- Set "uncertain": true whenever handwriting is ambiguous. Never invent extra items that are not on the page.
- "title": the unit or lesson title if visible, else a short description. "unit": the unit number if visible, else "".
- "notes": anything an adult should double-check."""


def scan_out(s: Scan) -> dict:
    return {"id": s.id, "status": s.status, "extracted": s.extracted,
            "created_at": s.created_at.isoformat() if s.created_at else None}


def _s3_put(key: str, data: bytes, media_type: str) -> bool:
    cfg = current_app.config
    if not cfg.get("S3_BUCKET"):
        return False
    import boto3

    boto3.client("s3", region_name=cfg.get("S3_REGION")).put_object(
        Bucket=cfg["S3_BUCKET"], Key=key, Body=data, ContentType=media_type)
    return True


def _clean(extracted: dict) -> dict:
    for item in extracted.get("items", []):
        item["zhuyin"] = normalise(item.get("zhuyin", ""))
        for w in item.get("words", []):
            w["zhuyin"] = [normalise(z) for z in w.get("zhuyin", [])]
    return extracted


def _extract(app, scan_id: int, data: bytes, media_type: str) -> None:
    import anthropic

    with app.app_context():
        scan = db.session.get(Scan, scan_id)
        try:
            client = anthropic.Anthropic()
            response = client.beta.messages.create(
                model=app.config["ANTHROPIC_MODEL"],
                max_tokens=16000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                output_config={"effort": "high",
                               "format": {"type": "json_schema", "schema": EXTRACTION_SCHEMA}},
                messages=[{"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": media_type,
                                                 "data": base64.standard_b64encode(data).decode()}},
                    {"type": "text", "text": PROMPT},
                ]}],
            )
            if response.stop_reason == "refusal":
                raise RuntimeError("The model declined to read this image.")
            if response.stop_reason == "max_tokens":
                raise RuntimeError("The worksheet was too long to read in one go.")
            text = next(b.text for b in response.content if b.type == "text")
            scan.extracted = _clean(json.loads(text))
            scan.status = "ready"
        except anthropic.AuthenticationError:
            scan.status, scan.extracted = "error", {"error": "ANTHROPIC_API_KEY is missing or invalid."}
        except anthropic.RateLimitError:
            scan.status, scan.extracted = "error", {"error": "Rate limited by the Claude API. Try again soon."}
        except anthropic.APIStatusError as e:
            scan.status, scan.extracted = "error", {"error": f"Claude API error {e.status_code}."}
        except anthropic.APIConnectionError:
            scan.status, scan.extracted = "error", {"error": "Could not reach the Claude API."}
        except Exception as e:  # noqa: BLE001 — record any failure on the scan for the review screen
            app.logger.exception("scan extraction failed")
            scan.status, scan.extracted = "error", {"error": str(e)[:300]}
        db.session.commit()


@bp.post("/scans")
@adult_required
def upload_scan():
    f = request.files.get("file")
    if not f:
        abort(400, "Attach an image as 'file'.")
    media_type = (f.mimetype or "").lower()
    if media_type not in MEDIA_TYPES:
        abort(400, "Upload a JPEG, PNG, WebP or GIF image.")
    data = f.read()
    if not data or len(data) > MAX_IMAGE_BYTES:
        abort(400, "Image must be under 5 MB.")

    owner = current_adult()
    key = f"scans/{owner.id}/{uuid.uuid4().hex}.{MEDIA_TYPES[media_type]}"
    try:
        stored = _s3_put(key, data, media_type)
    except Exception:  # noqa: BLE001
        current_app.logger.exception("S3 upload failed")
        abort(502, "Could not store the image (S3).")
    scan = Scan(owner_id=owner.id, s3_key=key if stored else "", status="extracting")
    db.session.add(scan)
    db.session.commit()

    app = current_app._get_current_object()
    threading.Thread(target=_extract, args=(app, scan.id, data, media_type), daemon=True).start()
    return jsonify(scan=scan_out(scan)), 202


@bp.get("/scans/<int:scan_id>")
@adult_required
def get_scan(scan_id):
    s = get_or_404(Scan, scan_id)
    if s.owner_id != current_adult().id:
        abort(404)
    return jsonify(scan=scan_out(s))

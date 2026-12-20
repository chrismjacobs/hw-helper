"""Sets, items, words, decks, deck assignment, Taiwan stroke-order notices, zhuyin suggestions."""
from __future__ import annotations

from datetime import date

from flask import Blueprint, abort, jsonify, request
from sqlalchemy import or_

from ..content_io import apply_set, create_set, item_out, set_out, word_out, _clean_item, _clean_word
from ..extensions import db
from ..meanings import MeaningUnavailable, suggest_meaning
from ..models import CharOverride, Deck, DeckAssignment, DeckSet, Group, ItemWord, SetItem, VocabSet, utcnow
from ..security import adult_required, current_adult, master_required
from ..strokes import is_hanzi, standard_stroke_data, stroke_data, stroke_data_ja
from ..zhuyin import suggest
from .util import body, get_or_404, text

bp = Blueprint("content", __name__)


# --- sets ---------------------------------------------------------------------------------------

def visible_set(sid: int) -> VocabSet:
    s = get_or_404(VocabSet, sid)
    if s.owner_id != current_adult().id and not s.shared:
        abort(404)
    return s


def own_set(sid: int) -> VocabSet:
    s = get_or_404(VocabSet, sid)
    if s.owner_id != current_adult().id:
        abort(403 if s.shared else 404, "Only the owner can edit this set.")
    return s


def touch(s: VocabSet) -> None:
    s.updated_at = utcnow()  # bundle ETags change when a set changes


@bp.get("/sets")
@adult_required
def list_sets():
    me = current_adult().id
    sets = (VocabSet.query.filter(or_(VocabSet.owner_id == me, VocabSet.shared.is_(True)))
            .order_by(VocabSet.unit.is_(None), VocabSet.unit, VocabSet.id).all())
    return jsonify(sets=[set_out(s, full=False) for s in sets])


@bp.post("/sets")
@adult_required
def new_set():
    vs = create_set(current_adult().id, body())
    db.session.commit()
    return jsonify(set=set_out(vs)), 201


@bp.get("/sets/<int:sid>")
@adult_required
def get_set(sid):
    return jsonify(set=set_out(visible_set(sid)))


@bp.put("/sets/<int:sid>")
@adult_required
def put_set(sid):
    vs = own_set(sid)
    apply_set(vs, body())
    touch(vs)
    db.session.commit()
    return jsonify(set=set_out(vs))


@bp.delete("/sets/<int:sid>")
@adult_required
def delete_set(sid):
    db.session.delete(own_set(sid))
    db.session.commit()
    return jsonify(ok=True)


@bp.post("/sets/<int:sid>/items")
@adult_required
def add_item(sid):
    vs = own_set(sid)
    clean = _clean_item(body(), vs.lang)
    item = SetItem(char=clean["char"], zhuyin=clean["zhuyin"], meaning=clean["meaning"], sort=len(vs.items))
    item.words = [ItemWord(word=w["word"], zhuyin=w["zhuyin"], meaning=w["meaning"], sort=n)
                  for n, w in enumerate(clean["words"])]
    vs.items.append(item)
    touch(vs)
    db.session.commit()
    return jsonify(item=item_out(item)), 201


def own_item(iid: int) -> SetItem:
    item = get_or_404(SetItem, iid)
    own_set(item.set_id)
    return item


@bp.patch("/items/<int:iid>")
@adult_required
def patch_item(iid):
    item = own_item(iid)
    data = body()
    if "zhuyin" in data:
        item.zhuyin = text(data, "zhuyin", 32)
    if "meaning" in data:
        item.meaning = text(data, "meaning", 200)
    touch(item.set)
    db.session.commit()
    return jsonify(item=item_out(item))


@bp.delete("/items/<int:iid>")
@adult_required
def delete_item(iid):
    item = own_item(iid)
    touch(item.set)
    db.session.delete(item)
    db.session.commit()
    return jsonify(ok=True)


@bp.post("/items/<int:iid>/words")
@adult_required
def add_word(iid):
    item = own_item(iid)
    if item.set.lang in ("en", "ja"):
        abort(400, "Only 生字 sets have 詞語 under each character.")
    clean = _clean_word(body())
    w = ItemWord(word=clean["word"], zhuyin=clean["zhuyin"], meaning=clean["meaning"], sort=len(item.words))
    item.words.append(w)
    touch(item.set)
    db.session.commit()
    return jsonify(word=word_out(w)), 201


@bp.delete("/words/<int:wid>")
@adult_required
def delete_word(wid):
    w = get_or_404(ItemWord, wid)
    item = own_item(w.item_id)
    touch(item.set)
    db.session.delete(w)
    db.session.commit()
    return jsonify(ok=True)


# --- decks --------------------------------------------------------------------------------------

def own_deck(did: int) -> Deck:
    d = get_or_404(Deck, did)
    if d.owner_id != current_adult().id:
        abort(404)
    return d


def deck_out(d: Deck, full: bool = False) -> dict:
    out = {"id": d.id, "title": d.title, "test_date": d.test_date.isoformat() if d.test_date else None,
           "set_ids": [ds.set_id for ds in d.deck_sets],
           "group_ids": [a.group_id for a in d.assignments]}
    if full:
        out["sets"] = [set_out(ds.set) for ds in d.deck_sets]
    return out


def _apply_deck(d: Deck, data: dict) -> None:
    if "title" in data:
        d.title = text(data, "title", 200, required=True)
    if "test_date" in data:
        td = data.get("test_date")
        try:
            d.test_date = date.fromisoformat(td) if td else None
        except (TypeError, ValueError):
            abort(400, "test_date must be YYYY-MM-DD.")
    if "set_ids" in data:
        ids = data["set_ids"]
        if not isinstance(ids, list):
            abort(400, "set_ids must be a list.")
        for sid in ids:
            visible_set(sid)
        d.deck_sets = [DeckSet(set_id=sid, sort=n) for n, sid in enumerate(dict.fromkeys(ids))]


@bp.get("/decks")
@adult_required
def list_decks():
    ds = Deck.query.filter_by(owner_id=current_adult().id).order_by(Deck.id).all()
    return jsonify(decks=[deck_out(d) for d in ds])


@bp.post("/decks")
@adult_required
def create_deck():
    d = Deck(owner_id=current_adult().id, title="")
    db.session.add(d)
    _apply_deck(d, {"title": "", **body()})
    db.session.commit()
    return jsonify(deck=deck_out(d)), 201


@bp.get("/decks/<int:did>")
@adult_required
def get_deck(did):
    return jsonify(deck=deck_out(own_deck(did), full=True))


@bp.put("/decks/<int:did>")
@adult_required
def put_deck(did):
    d = own_deck(did)
    _apply_deck(d, body())
    db.session.commit()
    return jsonify(deck=deck_out(d))


@bp.delete("/decks/<int:did>")
@adult_required
def delete_deck(did):
    db.session.delete(own_deck(did))
    db.session.commit()
    return jsonify(ok=True)


@bp.post("/decks/<int:did>/assign")
@adult_required
def assign_deck(did):
    d = own_deck(did)
    data = body()
    g = get_or_404(Group, data.get("group_id"))
    if g.owner_id != current_adult().id:
        abort(404)
    existing = next((a for a in d.assignments if a.group_id == g.id), None)
    if data.get("unassign"):
        if existing:
            d.assignments.remove(existing)
    elif not existing:
        d.assignments.append(DeckAssignment(group_id=g.id))
    db.session.commit()
    return jsonify(deck=deck_out(d))


# --- Taiwan stroke-order notices / overrides ----------------------------------------------------

def override_out(o: CharOverride, with_data: bool = False) -> dict:
    d = {"char": o.char, "note": o.note, "has_data": bool(o.data),
         "updated_at": o.updated_at.isoformat() if o.updated_at else None}
    if with_data:
        d["strokes"] = o.data["strokes"] if o.data else None  # to draw the changed shape in the list
    return d


def valid_stroke_data(sd) -> bool:
    """hanzi-writer JSON: 1–64 strokes, each an SVG path string with a median of [x, y] points."""
    if not (isinstance(sd, dict) and isinstance(sd.get("strokes"), list) and isinstance(sd.get("medians"), list)):
        return False
    strokes, medians = sd["strokes"], sd["medians"]
    if not 1 <= len(strokes) <= 64 or len(strokes) != len(medians):
        return False
    num = (int, float)
    return (all(isinstance(s, str) and 0 < len(s) <= 40_000 for s in strokes)
            and all(isinstance(m, list) and 1 <= len(m) <= 200
                    and all(isinstance(p, list) and len(p) == 2 and all(isinstance(v, num) and not isinstance(v, bool)
                                                                       for v in p) for p in m)
                    for m in medians))


@bp.get("/char-overrides")
@adult_required
def list_overrides():
    return jsonify(overrides=[override_out(o, with_data=True)
                              for o in CharOverride.query.order_by(CharOverride.char).all()])


@bp.put("/char-overrides/<char>")
@master_required
def put_override(char):
    if not is_hanzi(char):
        abort(400, "Not a Chinese character.")
    data = body()
    o = db.session.get(CharOverride, char) or CharOverride(char=char)
    o.note = text(data, "note", 500)
    if "data" in data:
        sd = data["data"]
        if sd is not None and not valid_stroke_data(sd):
            abort(400, "Override data must be hanzi-writer JSON with matching strokes and medians.")
        o.data = sd
    db.session.add(o)
    db.session.commit()
    return jsonify(override=override_out(o))


@bp.delete("/char-overrides/<char>")
@master_required
def delete_override(char):
    o = get_or_404(CharOverride, char)
    db.session.delete(o)
    db.session.commit()
    return jsonify(ok=True)


@bp.get("/strokes/<char>")
def strokes(char):
    """Stroke JSON for one character (overrides first). Public: same data as the open-source package.
    ?lang=ja gives Japanese kanji/kana stroke data instead; ?standard=1 the package data, ignoring
    any override (the stroke editor starts from it)."""
    if request.args.get("lang") == "ja":
        data = stroke_data_ja(char)
    elif request.args.get("standard"):
        data = standard_stroke_data(char)
    else:
        data = stroke_data(char)
    if data is None:
        abort(404, "No stroke data for that character.")
    resp = jsonify(data)
    # Short cache: a stroke fix saved in the editor should show up the same day.
    resp.headers["Cache-Control"] = "public, max-age=600"
    return resp


# --- zhuyin ---------------------------------------------------------------------------------------

@bp.post("/zhuyin")
@adult_required
def zhuyin():
    t = text(body(), "text", 600, required=True)  # up to a whole 課文 paragraph
    return jsonify(chars=suggest(t))


@bp.post("/meaning")
@adult_required
def meaning():
    """Suggest an English meaning for a character, or a word (with its main char): CC-CEDICT, then AI."""
    data = body()
    t = text(data, "text", 8, required=True)
    char = text(data, "char", 2)
    zy = data.get("zhuyin") or ""
    zy = " ".join(str(z) for z in zy) if isinstance(zy, list) else str(zy)
    if not all(is_hanzi(c) for c in t) or (char and not is_hanzi(char)):
        abort(400, "Enter Chinese characters only.")
    try:
        return jsonify(suggest_meaning(t, char, zy[:80].strip()))
    except MeaningUnavailable as e:
        abort(503, str(e))

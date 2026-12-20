"""End-to-end API tests against an in-memory SQLite database (run: python -m pytest)."""
import json
import os
import shutil
import uuid

os.environ["DATABASE_URL"] = "sqlite://"  # before the app (and .env) is loaded

import pytest  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

from app import create_app  # noqa: E402
from app.config import ROOT, Config  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import Adult  # noqa: E402


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    INVITE_CODE = "letmein"


@pytest.fixture()
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        db.session.add(Adult(email="mum@example.com", password_hash=generate_password_hash("password123")))
        db.session.commit()
    yield app


@pytest.fixture()
def adult(app):
    c = app.test_client()
    r = c.post("/api/auth/login", json={"email": "mum@example.com", "password": "password123"})
    assert r.status_code == 200
    return c


def seed_sets(client):
    data = json.loads((ROOT / "seed" / "sets.json").read_text(encoding="utf-8"))
    ids = []
    for s in data["sets"]:
        r = client.post("/api/sets", json=s)
        assert r.status_code == 201, r.json
        ids.append(r.json["set"]["id"])
    return ids


def test_login_required(app):
    c = app.test_client()
    assert c.get("/api/groups").status_code == 401
    assert c.post("/api/auth/login", json={"email": "mum@example.com", "password": "nope"}).status_code == 401


def test_full_flow(app, adult):
    set_ids = seed_sets(adult)
    s = adult.get(f"/api/sets/{set_ids[0]}").json["set"]
    assert [i["char"] for i in s["items"]][:3] == ["國", "赤", "定"]
    assert s["items"][7]["words"][0]["zhuyin"] == ["ㄊㄢˇ", "˙ㄗ"]

    g = adult.post("/api/groups", json={"name": "家"}).json["group"]
    st = adult.post(f"/api/groups/{g['id']}/students", json={"nickname": "小寶"}).json["student"]
    deck = adult.post("/api/decks", json={"title": "月考", "test_date": "2026-12-20", "set_ids": set_ids}).json["deck"]
    assert adult.post(f"/api/decks/{deck['id']}/assign", json={"group_id": g["id"]}).json["deck"]["group_ids"] == [g["id"]]
    adult.put("/api/auth/parent-pin", json={"pin": "2468"})
    adult.put("/api/char-overrides/隨", json={"note": "阝 3 strokes in Taiwan"})

    # Student signs in with the QR link.
    kid = app.test_client()
    r = kid.get(st["login_path"])
    assert r.status_code == 302 and r.headers["Location"].endswith("/")
    assert kid.get("/api/me").json["student"]["nickname"] == "小寶"

    b = kid.get("/api/bundle")
    assert b.status_code == 200
    bundle = b.json
    n_seed = len(json.loads((ROOT / "seed" / "sets.json").read_text(encoding="utf-8"))["sets"])
    assert len(bundle["sets"]) == n_seed and bundle["decks"][0]["title"] == "月考"
    assert bundle["strokes"]["國"]["strokes"], "stroke data must be self-hosted from hanzi-writer-data"
    assert all(bundle["strokes"].values()), [c for c, v in bundle["strokes"].items() if not v]
    assert bundle["notices"]["隨"].startswith("阝")
    assert bundle["settings"]["strictness"] == "normal"
    assert kid.get("/api/bundle", headers={"If-None-Match": b.headers["ETag"]}).status_code == 304

    item_id = bundle["sets"][0]["items"][0]["id"]
    a1 = {"id": str(uuid.uuid4()), "target_type": "item", "target_id": item_id, "mode": "write",
          "mistakes": 1, "stars": 3, "duration_ms": 5000, "client_created_at": "2026-12-07T10:00:00Z"}
    a2 = {**a1, "id": str(uuid.uuid4()), "mode": "trace", "stars": 1}
    r = kid.post("/api/attempts/batch", json={"attempts": [a1, a2, {"id": "bad"}]})
    assert sorted(r.json["accepted"]) == sorted([a1["id"], a2["id"]])
    assert r.json["best"][f"item:{item_id}"] == {"write": 3, "trace": 1}
    # Idempotent: re-sending the same outbox stores nothing new.
    kid.post("/api/attempts/batch", json={"attempts": [a1, a2]})
    prog = adult.get(f"/api/progress?student_id={st['id']}").json
    entry = next(e for e in prog["entries"] if e["type"] == "item" and e["id"] == item_id)
    assert entry["attempts"] == 2 and entry["best_write"] == 3
    assert prog["entries"][0]["best_write"] == 0  # weakest first
    assert kid.get(f"/api/progress?student_id={st['id']}").status_code == 401

    # Bundle changes (ETag) after a set edit.
    s["items"][0]["meaning"] = "country"
    assert adult.put(f"/api/sets/{s['id']}", json={"items": s["items"]}).json["set"]["items"][0]["id"] == item_id
    assert kid.get("/api/bundle", headers={"If-None-Match": b.headers["ETag"]}).status_code == 200

    # On-device settings need the parent PIN.
    assert kid.put("/api/student/settings", json={"parent_pin": "0000", "settings": {}}).status_code == 403
    assert bundle["settings"]["handedness"] == "right"
    r = kid.put("/api/student/settings", json={"parent_pin": "2468", "settings": {"strictness": "test", "handedness": "left", "colors": {"stroke": "#123456", "paper": "javascript:"}}})
    assert r.json["settings"]["strictness"] == "test" and r.json["settings"]["colors"]["stroke"] == "#123456"
    assert r.json["settings"]["handedness"] == "left"
    r = kid.put("/api/student/settings", json={"parent_pin": "2468", "settings": {"handedness": "both"}})
    assert r.json["settings"]["handedness"] == "left"  # invalid value ignored
    assert r.json["settings"]["test_only"] is False
    r = kid.put("/api/student/settings", json={"parent_pin": "2468", "settings": {"test_only": True}})
    assert r.json["settings"]["test_only"] is True
    r = kid.put("/api/student/settings", json={"parent_pin": "2468", "settings": {"test_only": "yes"}})
    assert r.json["settings"]["test_only"] is True  # non-bool ignored
    assert r.json["settings"]["word_strictness"] == "char"  # default: good characters are kept
    r = kid.put("/api/student/settings", json={"parent_pin": "2468", "settings": {"word_strictness": "word"}})
    assert r.json["settings"]["word_strictness"] == "word"
    r = kid.put("/api/student/settings", json={"parent_pin": "2468", "settings": {"word_strictness": "loose"}})
    assert r.json["settings"]["word_strictness"] == "word"  # invalid value ignored

    # The set list gives the other characters of the 詞語 too (the strokes page shows them).
    listed = next(x for x in adult.get("/api/sets").json["sets"] if x["id"] == s["id"])
    main = set(listed["chars"])
    word_chars = {c for i in s["items"] for w in i["words"] for c in w["word"]} - main
    assert listed["word_chars"] and set(listed["word_chars"]) == word_chars

    # Redrawn strokes (the stroke editor): saved as an override, served first, standard still reachable.
    std = adult.get("/api/strokes/國?standard=1").json
    drawn = {"strokes": std["strokes"][:-1] + ["M 100 100 L 200 100 L 200 140 Z"],
             "medians": std["medians"][:-1] + [[[100, 120], [200, 120]]]}
    assert adult.put("/api/char-overrides/國", json={"note": "", "data": drawn}).status_code == 200
    assert adult.get("/api/strokes/國").json["strokes"][-1] == "M 100 100 L 200 100 L 200 140 Z"
    assert adult.get("/api/strokes/國?standard=1").json == std
    assert kid.get("/api/bundle").json["strokes"]["國"]["medians"][-1] == [[100, 120], [200, 120]]
    for bad in ({"strokes": ["M 0 0 Z"], "medians": []}, {"strokes": [], "medians": []},
                {"strokes": ["M 0 0 Z"], "medians": [[["a", 1]]]}, {"strokes": [1], "medians": [[[0, 0]]]}):
        assert adult.put("/api/char-overrides/國", json={"data": bad}).status_code == 400
    assert r.json["settings"]["colors"]["accent"] == "#2f7d5a"
    r = kid.put("/api/student/settings", json={"parent_pin": "2468", "settings": {"colors": {"accent": "#1f6fb2"}}})
    assert r.json["settings"]["colors"]["accent"] == "#1f6fb2"
    assert r.json["settings"]["colors"]["stroke"] == "#123456"  # other colours kept
    assert r.json["settings"]["colors"]["paper"] == "#fffdf6"


def test_reading(app, adult):
    """課文: saved with a set, zhuyin filled/realigned, in the bundle, scored per paragraph."""
    items = [{"char": "熱", "zhuyin": "ㄖㄜˋ", "words": [{"word": "又熱又燙"}]}]
    reading = {"title": "測試", "author": "某人", "paragraphs": [
        {"text": "夏天，地面又熱又燙，\n大家只好不停的跳！"},  # whitespace/newlines dropped
        {"text": "毯子", "zhuyin": ["ㄊㄢˇ", "x", "extra"]},  # misaligned → re-suggested
        {"text": "  "},  # empty → dropped
    ]}
    vs = adult.post("/api/sets", json={"title": "課", "items": items, "reading": reading}).json["set"]
    r = vs["reading"]
    assert [p["text"] for p in r["paragraphs"]] == ["夏天，地面又熱又燙，大家只好不停的跳！", "毯子"]
    p0 = r["paragraphs"][0]
    assert len(p0["zhuyin"]) == len(p0["text"]) and p0["zhuyin"][2] == "" and p0["zhuyin"][6] == "ㄖㄜˋ"
    assert r["paragraphs"][1]["zhuyin"] == ["ㄊㄢˇ", "˙ㄗ"]
    # A hand correction survives saving.
    p0["zhuyin"][0] = "ㄒㄧㄚˇ"
    r = adult.put(f"/api/sets/{vs['id']}", json={"reading": r}).json["set"]["reading"]
    assert r["paragraphs"][0]["zhuyin"][0] == "ㄒㄧㄚˇ"
    assert adult.get("/api/sets").json["sets"][0]["has_reading"] is True
    assert adult.post("/api/sets", json={"title": "x", "reading": {"paragraphs": [{"text": "長" * 601}]}}).status_code == 400

    g = adult.post("/api/groups", json={"name": "家"}).json["group"]
    st = adult.post(f"/api/groups/{g['id']}/students", json={"nickname": "小寶"}).json["student"]
    deck = adult.post("/api/decks", json={"title": "d", "set_ids": [vs["id"]]}).json["deck"]
    adult.post(f"/api/decks/{deck['id']}/assign", json={"group_id": g["id"]})
    kid = app.test_client()
    kid.get(st["login_path"])
    assert kid.get("/api/bundle").json["sets"][0]["reading"]["title"] == "測試"

    a = {"id": str(uuid.uuid4()), "target_type": "para", "target_id": vs["id"] * 100 + 0, "mode": "gap",
         "mistakes": 0, "stars": 3, "duration_ms": 1000}
    b = {**a, "id": str(uuid.uuid4()), "target_type": "story", "target_id": vs["id"], "mode": "order", "stars": 2}
    assert len(kid.post("/api/attempts/batch", json={"attempts": [a, b]}).json["accepted"]) == 2
    prog = adult.get(f"/api/progress?student_id={st['id']}").json
    rd = prog["readings"][0]
    assert rd["sections"] == 2 and rd["paragraphs"][0]["gap"] == 3 and rd["paragraphs"][1]["order"] is None
    assert all(e["type"] in ("item", "word") for e in prog["entries"])

    # Removing the reading.
    assert adult.put(f"/api/sets/{vs['id']}", json={"reading": None}).json["set"]["reading"] is None


def test_english_set(app, adult):
    """English sets: words as items, Chinese meanings, a story without zhuyin, spell attempts."""
    payload = {"lang": "en", "title": "Unit 9", "unit": 9,
               "items": [{"char": " barefoot ", "meaning": "赤腳"}, {"char": "don’t"}, {"char": "follow-me"}],
               "reading": {"title": "The King", "paragraphs": [
                   {"text": "In the  Barefoot\nKingdom,   everyone goes barefoot."}, {"text": "  "}]}}
    vs = adult.post("/api/sets", json=payload).json["set"]
    assert vs["lang"] == "en"
    assert [i["char"] for i in vs["items"]] == ["barefoot", "don't", "follow-me"]
    assert vs["items"][0]["meaning"] == "赤腳" and vs["items"][0]["zhuyin"] == "" and vs["items"][0]["words"] == []
    assert vs["reading"]["paragraphs"] == [{"text": "In the Barefoot Kingdom, everyone goes barefoot."}]
    assert adult.get("/api/sets").json["sets"][0]["chars"] == "barefoot, don't, follow-me"
    # Not words: rejected. Chinese sets still refuse English.
    assert adult.post("/api/sets", json={"lang": "en", "items": [{"char": "two words"}]}).status_code == 400
    assert adult.post("/api/sets", json={"lang": "en", "items": [{"char": "國"}]}).status_code == 400
    assert adult.post("/api/sets", json={"items": [{"char": "cat"}]}).status_code == 400
    assert adult.post("/api/sets", json={"lang": "fr"}).status_code == 400
    # lang cannot be changed afterwards; words cannot be added to English items.
    assert adult.put(f"/api/sets/{vs['id']}", json={"lang": "zh"}).json["set"]["lang"] == "en"
    assert adult.post(f"/api/items/{vs['items'][0]['id']}/words", json={"word": "赤腳"}).status_code == 400
    item = adult.post(f"/api/sets/{vs['id']}/items", json={"char": "warm", "meaning": "暖和"})
    assert item.status_code == 201 and item.json["item"]["char"] == "warm"

    g = adult.post("/api/groups", json={"name": "家"}).json["group"]
    st = adult.post(f"/api/groups/{g['id']}/students", json={"nickname": "小寶"}).json["student"]
    deck = adult.post("/api/decks", json={"title": "English", "set_ids": [vs["id"]]}).json["deck"]
    adult.post(f"/api/decks/{deck['id']}/assign", json={"group_id": g["id"]})
    adult.put(f"/api/students/{st['id']}/settings", json={"spelling": {"case": "count", "feedback": "end", "spare": 9}})
    kid = app.test_client()
    kid.get(st["login_path"])
    b = kid.get("/api/bundle").json
    assert b["sets"][0]["lang"] == "en" and b["strokes"] == {}
    assert b["settings"]["spelling"] == {"case": "count", "feedback": "end", "spare": 0, "voice": "en-GB",
                                         "show_meaning": True}

    a = {"id": str(uuid.uuid4()), "target_type": "item", "target_id": vs["items"][0]["id"], "mode": "spell",
         "mistakes": 1, "stars": 2, "duration_ms": 1000}
    assert len(kid.post("/api/attempts/batch", json={"attempts": [a]}).json["accepted"]) == 1
    prog = adult.get(f"/api/progress?student_id={st['id']}").json
    e = next(x for x in prog["entries"] if x["label"] == "barefoot")
    assert e["best_write"] == 2 and e["zhuyin"] == "赤腳" and e["avg_write_mistakes"] == 1


def test_japanese_set(app, adult, tmp_path):
    """Japanese sets: kanji / kana words with a kana reading, a story with 漢字{よみ}, own stroke data."""
    payload = {"lang": "ja", "title": "はだしの王さま",
               "items": [{"char": "王", "zhuyin": "おう", "meaning": "king"}, {"char": "馬車", "zhuyin": "ば しゃ"},
                         {"char": "はだし", "meaning": "赤腳"}],
               "reading": {"title": "はだしの 王{おう}さま", "paragraphs": [
                   {"text": "むかし、　ある 国{くに}に\nはだしの 王{おう}さまが いました。"}, {"text": " "}]}}
    vs = adult.post("/api/sets", json=payload).json["set"]
    assert vs["lang"] == "ja"
    assert [(i["char"], i["zhuyin"]) for i in vs["items"]] == [("王", "おう"), ("馬車", "ばしゃ"), ("はだし", "")]
    assert vs["reading"]["paragraphs"] == [{"text": "むかし、 ある 国{くに}に はだしの 王{おう}さまが いました。"}]
    assert adult.get("/api/sets").json["sets"][0]["chars"] == "王、馬車、はだし"
    bad = [
        {"items": [{"char": "王"}]},                        # kanji without a reading
        {"items": [{"char": "王", "zhuyin": "ㄨㄤˊ"}]},      # reading not kana
        {"items": [{"char": "cat"}]},                       # not Japanese
        {"reading": {"paragraphs": [{"text": "王{おう さま"}]}},     # unclosed brace
        {"reading": {"paragraphs": [{"text": "さま{おう}"}]}},      # reading not after kanji
        {"reading": {"paragraphs": [{"text": "王{king}さま"}]}},    # reading not kana
    ]
    for b in bad:
        assert adult.post("/api/sets", json={"lang": "ja", **b}).status_code == 400, b
    assert adult.post(f"/api/items/{vs['items'][0]['id']}/words", json={"word": "國王"}).status_code == 400

    (tmp_path / "王.json").write_text(json.dumps({"strokes": ["M1Z"] * 4, "medians": [[[0, 0], [1, 1]]] * 4, "tw": "order"}),
                                     encoding="utf-8")
    app.config["STROKE_DATA_DIR_JA"] = tmp_path
    g = adult.post("/api/groups", json={"name": "家"}).json["group"]
    st = adult.post(f"/api/groups/{g['id']}/students", json={"nickname": "小寶"}).json["student"]
    deck = adult.post("/api/decks", json={"title": "日本語", "set_ids": [vs["id"]]}).json["deck"]
    adult.post(f"/api/decks/{deck['id']}/assign", json={"group_id": g["id"]})
    kid = app.test_client()
    kid.get(st["login_path"])
    b = kid.get("/api/bundle").json
    assert b["strokes"] == {}  # never the Chinese data for Japanese sets
    assert b["strokes_ja"]["王"]["tw"] == "order"
    assert set(b["strokes_ja"]) == set("王馬車はだし") and b["strokes_ja"]["は"] is None

    a = {"id": str(uuid.uuid4()), "target_type": "item", "target_id": vs["items"][0]["id"], "mode": "read",
         "mistakes": 0, "stars": 3, "duration_ms": 0}
    assert len(kid.post("/api/attempts/batch", json={"attempts": [a]}).json["accepted"]) == 1
    assert kid.get("/api/bundle").json["best"][f"item:{vs['items'][0]['id']}"] == {"read": 3}
    prog = adult.get(f"/api/progress?student_id={st['id']}").json
    assert next(x for x in prog["entries"] if x["label"] == "王")["zhuyin"] == "おう"
    assert prog["readings"] == []


def test_stroke_adjust(app):
    """`flask strokes adjust`: rotates a stroke about its start, saves an override the bundle uses."""
    from app.stroke_adjust import rotate_strokes
    base = {"strokes": ["M 0 0 L 100 0 Q 100 10 0 10 Z"], "medians": [[[0, 5], [100, 5]]]}
    down = rotate_strokes(base, {1: -30})
    assert down["medians"][0][0] == [0, 5] and down["medians"][0][1] == [87, -45]  # start stays, end drops
    assert down["strokes"][0].startswith("M -2 1 L 84 -49") and base["medians"][0][1] == [100, 5]
    with pytest.raises(ValueError):
        rotate_strokes(base, {2: 10})

    run = app.test_cli_runner()
    r = run.invoke(args=["strokes", "adjust", "腳", "--rotate", "3:-30", "--rotate", "4:30"])
    assert r.exit_code == 0, r.output
    with app.app_context():
        from app.strokes import _load_file, stroke_data
        std = _load_file(str(app.config["STROKE_DATA_DIR"]), "腳")
        got = stroke_data("腳")
        assert got["medians"][2][0] == std["medians"][2][0] and got["medians"][2][-1][1] < std["medians"][2][-1][1]
        assert got["medians"][3][-1][1] > std["medians"][3][-1][1] and got["strokes"][0] == std["strokes"][0]
    assert run.invoke(args=["strokes", "reset", "腳"]).exit_code == 0
    with app.app_context():
        assert stroke_data("腳") == std


@pytest.mark.skipif(not shutil.which("node"), reason="needs node (scripts/audio_texts.mjs)")
def test_audio_clips(app, adult, tmp_path, monkeypatch):
    """`flask audio make`: records each spoken text once, maps it in sets.audio, serves it in ranges."""
    from app import audio
    ja = adult.post("/api/sets", json={
        "lang": "ja", "title": "王さま", "items": [{"char": "王", "zhuyin": "おう"}, {"char": "はだし"}],
        "reading": {"paragraphs": [{"text": "はだしの 王{おう}さまが いました。"}]}}).json["set"]
    en = adult.post("/api/sets", json={
        "lang": "en", "title": "King", "items": [{"char": "king"}],
        "reading": {"paragraphs": [{"text": "The king’s feet. The King!"}]}}).json["set"]
    zh = adult.post("/api/sets", json={"title": "生字", "items": [{"char": "王", "zhuyin": "ㄨㄤˊ"}]}).json["set"]
    app.config["S3_BUCKET"] = None
    monkeypatch.setattr(audio, "_local_dir", lambda: tmp_path)
    for lang in ("EN", "JA", "ZH"):
        monkeypatch.setenv(f"ELEVENLABS_VOICE_{lang}", "v1")
    calls = []
    monkeypatch.setattr(audio, "synthesize", lambda text, voice, model: calls.append(text) or b"ID3" + text.encode())

    run = app.test_cli_runner()
    r = run.invoke(args=["audio", "make", "--all"])
    assert r.exit_code == 0, r.output
    with app.app_context():
        from app.models import VocabSet
        got = {s.id: s.audio for s in db.session.scalars(db.select(VocabSet))}
    # Japanese: kana readings, the paragraph in kana, each tappable phrase (not punctuation); a
    # particle is said with the word before it (はだしの, never の alone).
    assert set(got[ja["id"]]) == {"おう", "はだし", "はだしの おうさまが いました。", "はだしの", "さまが", "いました"}
    # English: the word, the paragraph, each story word once, lower-case.
    assert set(got[en["id"]]) == {"king", "The king's feet. The King!", "the", "king's", "feet"}
    assert got[zh["id"]] == {}  # no story: nothing to record
    assert len(calls) == len(set(calls)) == len(got[ja["id"]]) + len(got[en["id"]])

    # A second run records nothing new.
    calls.clear()
    assert run.invoke(args=["audio", "make", "--all"]).exit_code == 0 and calls == []

    cid = got[en["id"]]["king"]
    c = app.test_client()
    resp = c.get(f"/api/audio/{cid}.mp3")
    assert resp.status_code == 200 and resp.data == b"ID3king" and "immutable" in resp.headers["Cache-Control"]
    part = c.get(f"/api/audio/{cid}.mp3", headers={"Range": "bytes=0-2"})
    assert part.status_code == 206 and part.data == b"ID3"
    assert c.get("/api/audio/nothere.mp3").status_code == 404
    assert adult.get(f"/api/sets/{en['id']}").json["set"]["audio"]["king"] == cid


def test_seed_set_l9():
    """The 第九課 set: 18 生字, each with words that contain it."""
    data = json.loads((ROOT / "seed" / "sets.json").read_text(encoding="utf-8"))
    l9 = next(s for s in data["sets"] if s["title"] == "第九課 赤腳國王")
    assert len(l9["items"]) == 18
    for it in l9["items"]:
        assert it["words"], it["char"]
        for w in it["words"]:
            assert it["char"] in w["word"] and len(w["zhuyin"]) == len(w["word"]), w


def test_picture_pin_login(app, adult):
    g = adult.post("/api/groups", json={"name": "Class 3A"}).json["group"]
    st = adult.post(f"/api/groups/{g['id']}/students", json={"nickname": "Panda"}).json["student"]
    adult.patch(f"/api/students/{st['id']}", json={"pin": [1, 2, 3, 4]})
    kid = app.test_client()
    lst = kid.get(f"/api/auth/join/{g['join_code'].lower()}").json
    assert lst["students"][0]["has_pin"] is True
    assert kid.post("/api/auth/student/pin", json={"join_code": g["join_code"], "student_id": st["id"], "pin": [4, 3, 2, 1]}).status_code == 401
    assert kid.post("/api/auth/student/pin", json={"join_code": g["join_code"], "student_id": st["id"], "pin": [1, 2, 3, 4]}).status_code == 200
    assert kid.get("/api/me").json["student"]["id"] == st["id"]


def test_child_mode_and_back(app, adult):
    g = adult.post("/api/groups", json={"name": "Home"}).json["group"]
    st = adult.post(f"/api/groups/{g['id']}/students", json={"nickname": "Panda"}).json["student"]
    # No parent PIN yet: refuse, or the parent could not get back.
    assert adult.post("/api/auth/child-mode", json={"student_id": st["id"]}).status_code == 400
    adult.put("/api/auth/parent-pin", json={"pin": "1234"})
    assert adult.post("/api/auth/child-mode", json={"student_id": st["id"]}).status_code == 200
    me = adult.get("/api/me").json
    assert me["student"]["id"] == st["id"] and me["adult"]["is_master"] is True
    assert adult.get("/api/bundle").status_code == 200
    assert adult.post("/api/auth/parent-mode", json={"pin": "9999"}).status_code == 403
    assert adult.post("/api/auth/parent-mode", json={"pin": "1234"}).status_code == 200
    me = adult.get("/api/me").json
    assert me["student"] is None and me["adult"] is not None
    # Another adult cannot put someone else's child on their session, and is not the master.
    other = app.test_client()
    other.post("/api/auth/register", json={"email": "t@example.com", "password": "password123", "invite_code": "letmein"})
    other.put("/api/auth/parent-pin", json={"pin": "1111"})
    assert other.post("/api/auth/child-mode", json={"student_id": st["id"]}).status_code == 404
    assert other.get("/api/me").json["adult"]["is_master"] is False
    assert other.put("/api/char-overrides/國", json={"note": "x"}).status_code == 403


def test_master_email_setting(app):
    app.config["MASTER_EMAIL"] = "t@example.com"
    c = app.test_client()
    c.post("/api/auth/register", json={"email": "t@example.com", "password": "password123", "invite_code": "letmein"})
    assert c.get("/api/me").json["adult"]["is_master"] is True


def test_other_adults_cannot_touch(app, adult):
    set_ids = seed_sets(adult)
    other = app.test_client()
    other.post("/api/auth/register", json={"email": "t@example.com", "password": "password123", "invite_code": "letmein"})
    assert other.get(f"/api/sets/{set_ids[0]}").status_code == 404
    assert other.put(f"/api/sets/{set_ids[0]}", json={"title": "x"}).status_code == 404
    assert other.post("/api/auth/register", json={"email": "x@example.com", "password": "password123", "invite_code": "wrong"}).status_code == 403


def test_zhuyin_and_validation(adult):
    r = adult.post("/api/zhuyin", json={"text": "毯子"}).json
    assert [c["zhuyin"] for c in r["chars"]] == ["ㄊㄢˇ", "˙ㄗ"]
    assert adult.post("/api/sets", json={"title": "bad", "items": [{"char": "a"}]}).status_code == 400
    r = adult.post("/api/sets", json={"title": "auto", "items": [{"char": "國", "words": [{"word": "國家"}]}]})
    assert r.json["set"]["items"][0]["zhuyin"] == "ㄍㄨㄛˊ"
    assert r.json["set"]["items"][0]["words"][0]["zhuyin"] == ["ㄍㄨㄛˊ", "ㄐㄧㄚ"]


def test_meaning_suggestions(adult, monkeypatch):
    from app import meanings

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    r = adult.post("/api/meaning", json={"text": "國"}).json
    assert r["source"] == "cedict" and r["meaning"].startswith("country")
    # Polyphones: the reading picks the entry.
    zhao = adult.post("/api/meaning", json={"text": "著", "zhuyin": "ㄓㄠˊ"}).json["meaning"]
    zhu = adult.post("/api/meaning", json={"text": "著", "zhuyin": "ㄓㄨˋ"}).json["meaning"]
    assert zhao != zhu
    assert adult.post("/api/meaning", json={"text": "毯子", "char": "毯", "zhuyin": ["ㄊㄢˇ", "˙ㄗ"]}).json["meaning"] == "blanket"
    # Not in the dictionary and no key: empty, no error.
    assert adult.post("/api/meaning", json={"text": "暖酒", "char": "暖"}).json == {"meaning": "", "source": None}
    # With a key the AI fallback is used (stubbed here).
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(meanings, "_ai", lambda text, char, zy: "warm wine")
    assert adult.post("/api/meaning", json={"text": "暖酒", "char": "暖"}).json == {"meaning": "warm wine", "source": "ai"}

    def broken(*a):
        raise meanings.MeaningUnavailable("OPENAI_API_KEY is invalid.")
    monkeypatch.setattr(meanings, "_ai", broken)
    r = adult.post("/api/meaning", json={"text": "於今", "char": "於"})
    assert r.status_code == 503 and "invalid" in r.json["message"]
    assert adult.post("/api/meaning", json={"text": "abc"}).status_code == 400


def test_frontend_served(app):
    c = app.test_client()
    r = c.get("/practice/1")
    assert r.status_code in (200, 503)
    assert c.get("/api/nope").status_code == 404


def test_japanese_strokes(app, tmp_path):
    """?lang=ja serves AnimCJK data from STROKE_DATA_DIR_JA and never falls back to the Chinese data."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_strokes_ja", ROOT / "scripts" / "build_strokes_ja.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)

    # A self-crossing stroke split into two outline pieces (same median tail) is joined back.
    raw = {"strokes": ["M1Z", "M2Z", "M3Z"],
           "medians": [[[0, 0], [9, 9]], [[5, 5], [1, 1], [2, 2]], [[-50, 5], [1, 1], [2, 2]]]}
    m = b.merge_pieces(raw)
    assert m["strokes"] == ["M1Z", "M2Z M3Z"] and len(m["medians"]) == 2
    # Stroke order: 王 in Japan has the vertical second.
    h1, h2, v, h3 = [[288, 662], [751, 707]], [[319, 395], [715, 429]], [[477, 647], [509, 147]], [[117, 118], [940, 127]]
    tw = {"medians": [h1, h2, v, h3]}
    assert b.compare_tw({"medians": [h1, v, h2, h3]}, tw) == "order"
    assert b.compare_tw({"medians": [h1, h2, v, h3]}, tw) == "same"
    assert b.compare_tw({"medians": [h1, h2, v]}, tw) == "count"
    assert b.compare_tw({"medians": [h1]}, None) == "new"

    (tmp_path / "王.json").write_text(json.dumps({"strokes": ["M1Z"], "medians": [[[0, 0], [1, 1]]], "tw": "order"}),
                                     encoding="utf-8")
    (tmp_path / "あ.json").write_text(json.dumps({"strokes": ["M1Z"], "medians": [[[0, 0], [1, 1]]]}), encoding="utf-8")
    app.config["STROKE_DATA_DIR_JA"] = tmp_path
    c = app.test_client()
    assert c.get("/api/strokes/王?lang=ja").get_json()["tw"] == "order"
    assert c.get("/api/strokes/あ?lang=ja").status_code == 200
    assert c.get("/api/strokes/石?lang=ja").status_code == 404  # no fallback to Chinese data
    assert c.get("/api/strokes/a?lang=ja").status_code == 404

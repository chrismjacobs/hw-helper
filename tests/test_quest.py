"""Homework Quest: replay vectors (shared with the JS tests), API flow and Socket.IO push."""
import json
from pathlib import Path

import pytest

from app.extensions import socketio
from app.quest import replay
from app.quest.api import split_levels

from test_api import adult, app, seed_sets  # noqa: F401  (fixtures)

VECTORS = json.loads((Path(__file__).parent / "quest_vectors.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("vec", VECTORS["vectors"], ids=lambda v: v["name"])
def test_replay_vectors(vec):
    settings = VECTORS["settings"]
    s1 = replay.replay(vec["events"], vec["tasks"], settings, vec["t1"])
    exp1 = vec["snapshot_t1"]
    assert s1["mode"] == exp1["mode"]
    for k in ("fog", "earned"):
        assert s1[k] == pytest.approx(exp1[k]), k
    for k in ("focus_s", "drift_s"):
        assert s1["stats"][k] == pytest.approx(exp1[k]), k
    assert s1["rates"] == pytest.approx(exp1["rates"])
    if "current_task_id" in exp1:
        assert s1["current_task_id"] == exp1["current_task_id"]
        assert {str(t["id"]): t["levels_done"] for t in s1["tasks"]} == exp1["levels_done"]
    if "rings" in exp1:
        assert s1["rings"] == exp1["rings"] and s1["full_s"] == pytest.approx(exp1["full_s"])
    if "celebrate_rings" in exp1:
        assert s1["celebrate"]["rings"] == exp1["celebrate_rings"]

    s2 = replay.replay(vec["events"], vec["tasks"], settings, vec["t2"])
    exp2 = vec["expect_t2"]
    for k in ("fog", "earned", "shown"):
        assert s2[k] == pytest.approx(exp2[k]), k
    for k in ("focus_s", "drift_s"):
        assert s2["stats"][k] == pytest.approx(exp2[k]), k
    if "rings" in exp2:
        assert s2["rings"] == exp2["rings"]


def test_rings_never_below_zero_and_back_on_task_stops_the_loss():
    tasks = [{"id": 1, "levels": 2, "minutes_per_level": 1}]
    s = {"fog_in_per_s": 0.1, "fog_out_per_s": 0.3}  # full after 10 s off task
    ev = [{"id": 1, "ts_ms": 0, "type": "session_started", "payload": {}, "source": "remote"},
          {"id": 2, "ts_ms": 0, "type": "mode_set", "payload": {"to": "off"}, "source": "remote"}]
    assert replay.replay(ev, tasks, s, 10_000, rings_start=3)["rings"] == 3  # just full
    assert replay.replay(ev, tasks, s, 29_999, rings_start=3)["rings"] == 2  # 19.999 s full: 1 lost
    assert replay.replay(ev, tasks, s, 1_000_000, rings_start=3)["rings"] == 0  # never below 0
    # Back on task at 25 s (1 lost); off again at 26 s: the fog is no longer full, so it starts over.
    ev += [{"id": 3, "ts_ms": 25_000, "type": "mode_set", "payload": {"to": "on"}, "source": "remote"},
           {"id": 4, "ts_ms": 26_000, "type": "mode_set", "payload": {"to": "off"}, "source": "remote"}]
    st = replay.replay(ev, tasks, s, 26_000 + 3_000 + 9_000, rings_start=3)  # refills by 29 s, full 9 s
    assert st["rings"] == 2 and st["full_s"] == pytest.approx(9)
    # A level passed after its clock ran out earns nothing; undo takes the rings back.
    ev2 = [ev[0], {"id": 5, "ts_ms": 90_000, "type": "level_done", "payload": {}, "source": "remote"}]
    assert replay.replay(ev2, tasks, {}, 91_000, rings_start=4)["rings"] == 4
    ev3 = [ev[0], {"id": 5, "ts_ms": 30_000, "type": "level_done", "payload": {}, "source": "remote"}]
    assert replay.replay(ev3, tasks, {}, 31_000, rings_start=4)["rings"] == 19
    ev3.append({"id": 6, "ts_ms": 32_000, "type": "undo", "payload": {"target_event_id": 5}, "source": "remote"})
    assert replay.replay(ev3, tasks, {}, 33_000, rings_start=4)["rings"] == 4


def test_fill_never_passes_cap_and_done_levels_never_drain():
    tasks = [{"id": 1, "levels": 3, "minutes_per_level": 1}]
    ev = [{"id": 1, "ts_ms": 0, "type": "session_started", "payload": {}, "source": "remote"},
          {"id": 2, "ts_ms": 10_000, "type": "level_done", "payload": {}, "source": "remote"},
          {"id": 3, "ts_ms": 20_000, "type": "mode_set", "payload": {"to": "off"}, "source": "remote"}]
    s = replay.replay(ev, tasks, {}, 10_000_000)
    assert s["fog"] == 1 and s["earned"] == pytest.approx(10 / 60)
    assert s["tasks"][0]["levels_done"] == 1  # the finished level is still finished under full fog
    s = replay.replay(ev[:2], tasks, {}, 10_000_000)
    assert s["earned"] == pytest.approx(0.9)


def test_undo_walks_backwards():
    tasks = [{"id": 1, "levels": 1, "minutes_per_level": 5}]
    ev = [{"id": 1, "ts_ms": 0, "type": "session_started", "payload": {}, "source": "remote"},
          {"id": 2, "ts_ms": 1, "type": "mode_set", "payload": {"to": "off"}, "source": "remote"},
          {"id": 3, "ts_ms": 2, "type": "mode_set", "payload": {"to": "on"}, "source": "remote"}]
    assert replay.undo_target(ev) == 3
    ev.append({"id": 4, "ts_ms": 3, "type": "undo", "payload": {"target_event_id": 3}, "source": "remote"})
    assert replay.undo_target(ev) == 2
    assert replay.replay(ev, tasks, {}, 5)["mode"] == "off"



def test_pause_stops_the_level_clock_and_resumes_into_the_previous_mode():
    tasks = [{"id": 1, "levels": 3, "minutes_per_level": 1}]
    ev = [{"id": 1, "ts_ms": 0, "type": "session_started", "payload": {}, "source": "remote"},
          {"id": 2, "ts_ms": 5_000, "type": "mode_set", "payload": {"to": "off"}, "source": "remote"},
          {"id": 3, "ts_ms": 20_000, "type": "mode_set", "payload": {"to": "paused"}, "source": "remote"}]
    s = replay.replay(ev, tasks, {}, 500_000)
    assert s["mode"] == "paused" and s["resume_to"] == "off"
    assert s["level_clock"]["stopped_ms"] == 20_000  # the clock reads 20 s used, however long the break
    # Passing the level during the break: rings for the time left when the break began (40 s -> 20).
    done = ev + [{"id": 4, "ts_ms": 300_000, "type": "level_done", "payload": {}, "source": "remote"}]
    s = replay.replay(done, tasks, {}, 301_000)
    assert s["rings"] == 20 and s["tasks"][0]["time_s"] == pytest.approx(20)
    # The next level's clock starts when the break ends (resume at 400 s, level passed 30 s later).
    done += [{"id": 5, "ts_ms": 400_000, "type": "mode_set", "payload": {"to": "on"}, "source": "remote"},
             {"id": 6, "ts_ms": 430_000, "type": "level_done", "payload": {}, "source": "remote"}]
    s = replay.replay(done, tasks, {}, 431_000)
    assert s["rings"] == 20 + 15 and s["mode"] == "on" and s["level_clock"]["stopped_ms"] is None
    # Resume after a 100 s break: 20 s were used before it, so passing 10 s later leaves 30 s -> 15 rings.
    res = ev + [{"id": 4, "ts_ms": 120_000, "type": "mode_set", "payload": {"to": "off"}, "source": "remote"},
                {"id": 5, "ts_ms": 130_000, "type": "level_done", "payload": {}, "source": "remote"}]
    s = replay.replay(res, tasks, {}, 131_000)
    assert s["rings"] == 15 and s["stats"]["drift_s"] == pytest.approx(15 + 11)  # not the break
    # Undo takes the pause back.
    und = ev + [{"id": 4, "ts_ms": 21_000, "type": "undo", "payload": {"target_event_id": 3}, "source": "remote"}]
    assert replay.replay(und, tasks, {}, 22_000)["mode"] == "off"

def test_split_levels():
    assert [len(g) for g in split_levels(list("abcdefghij"), 4)] == [3, 3, 2, 2]
    assert split_levels(list("ab"), 4) == [["a"], ["b"]]


def _student(adult):
    g = adult.post("/api/groups", json={"name": "家"}).json["group"]
    return adult.post(f"/api/groups/{g['id']}/students", json={"nickname": "小寶"}).json["student"]


def test_quest_flow(app, adult):
    set_ids = seed_sets(adult)
    st = _student(adult)
    d = adult.get(f"/api/quest/students/{st['id']}").json
    assert d["snapshot"]["status"] == "idle" and d["profile"]["buddy"]["name"] == "Pip"
    tpl = {t["name"]: t for t in d["templates"]}
    vocab_set = next(s for s in d["sets"] if s["id"] == set_ids[0])

    # The display link works without a login; a wrong token doesn't.
    kiosk = app.test_client()
    path = d["profile"]["display_path"].replace("/quest/display/", "/api/quest/display/")
    assert kiosk.get(path).json["snapshot"]["status"] == "idle"
    assert kiosk.get("/api/quest/display/nope").status_code == 404

    r = adult.post(f"/api/quest/students/{st['id']}/sessions", json={"tasks": [
        {"template_id": tpl["Chinese vocab"]["id"], "levels": 4, "minutes_per_level": 8, "set_id": vocab_set["id"]},
        {"template_id": tpl["Math worksheet"]["id"], "levels": 2, "minutes_per_level": 12},
    ]})
    assert r.status_code == 201, r.json
    snap = r.json["snapshot"]
    assert snap["status"] == "setup"
    chars = snap["tasks"][0]["level_chars"]
    assert len(chars) == 4 and sum(chars, []) == vocab_set["chars"]

    act = lambda t, p=None: adult.post(f"/api/quest/students/{st['id']}/actions", json={"type": t, "payload": p or {}})  # noqa: E731
    assert act("mode_set", {"to": "off"}).status_code == 409  # not started yet
    assert act("session_started").json["snapshot"]["mode"] == "on"
    assert act("mode_set", {"to": "off"}).json["snapshot"]["mode"] == "off"
    s = act("level_done").json["snapshot"]
    assert s["tasks"][0]["levels_done"] == 1 and s["celebrate"]["kind"] == "level"
    s = act("undo").json["snapshot"]
    assert s["tasks"][0]["levels_done"] == 0
    s = act("undo").json["snapshot"]
    assert s["mode"] == "on"
    assert act("task_skipped").json["snapshot"]["current_task_id"] == snap["tasks"][1]["id"]
    assert act("session_ended").json["snapshot"]["status"] == "idle"  # nothing running any more

    # Another adult can't see or drive this student.
    other = app.test_client()
    other.post("/api/auth/register", json={"invite_code": "letmein", "email": "x@example.com", "password": "password123"})
    assert other.get(f"/api/quest/students/{st['id']}").status_code == 404


def test_rings_are_banked_between_sessions(app, adult):
    st = _student(adult)
    tpl = next(t for t in adult.get(f"/api/quest/students/{st['id']}").json["templates"] if t["kind"] == "vocab")
    make = lambda: adult.post(f"/api/quest/students/{st['id']}/sessions", json={"tasks": [  # noqa: E731
        {"template_id": tpl["id"], "levels": 3, "minutes_per_level": 2, "count": 3}]})
    act = lambda t: adult.post(f"/api/quest/students/{st['id']}/actions", json={"type": t, "payload": {}})  # noqa: E731

    assert make().json["snapshot"]["rings"] == 0
    act("session_started")
    s = act("level_done").json["snapshot"]  # straight away: ~120 s left -> ~60 rings
    assert 58 <= s["celebrate"]["rings"] <= 60 and s["rings"] == s["celebrate"]["rings"]
    assert s["level_clock"]["secs"] == 120 and s["level_clock"]["ring_secs"] == 2
    won = s["rings"]
    assert act("session_ended").json["snapshot"]["rings"] == won  # idle: the banked total
    assert adult.get(f"/api/quest/students/{st['id']}").json["profile"]["rings"] == won
    # The next session starts from the bank; replacing a running one banks it too.
    assert make().json["snapshot"]["rings"] == won
    act("session_started")
    won2 = act("level_done").json["snapshot"]["rings"]
    assert won2 > won
    assert make().json["snapshot"]["rings"] == won2


def test_fog_speed_setting(app, adult):
    st = _student(adult)
    url = f"/api/quest/students/{st['id']}/settings"
    p = adult.put(url, json={"fog_full_minutes": 2}).json["profile"]
    assert p["settings"]["fog_in_per_s"] == pytest.approx(1 / 120)
    assert p["settings"]["fog_out_per_s"] == pytest.approx(3 / 120)
    assert adult.get(f"/api/quest/students/{st['id']}").json["snapshot"]["rates"]["fog_in"] == pytest.approx(1 / 120)
    assert adult.put(url, json={"fog_full_minutes": 0}).status_code == 400


def test_vocab_task_by_count(app, adult):
    set_ids = seed_sets(adult)
    st = _student(adult)
    tpl = next(t for t in adult.get(f"/api/quest/students/{st['id']}").json["templates"] if t["kind"] == "vocab")

    def make(levels=4, **extra):
        return adult.post(f"/api/quest/students/{st['id']}/sessions", json={"tasks": [
            {"template_id": tpl["id"], "levels": levels, "minutes_per_level": 5, **extra}]})

    assert make().status_code == 400  # neither a number nor a set
    # Just a number: placeholders (dots on the display), 13 in 4 levels -> 4, 3, 3, 3.
    chars = make(count=13).json["snapshot"]["tasks"][0]["level_chars"]
    assert [len(g) for g in chars] == [4, 3, 3, 3] and sum(chars, []) == [None] * 13
    # A set and a smaller number: the set's first characters.
    chars = make(count=5, set_id=set_ids[0]).json["snapshot"]["tasks"][0]["level_chars"]
    assert sum(chars, []) == ["國", "赤", "定", "涼", "宮"]
    assert make(count=0).status_code == 400
    # One character per level, up to 20 levels.
    assert make(levels=13, count=13).json["snapshot"]["tasks"][0]["levels"] == 13
    assert make(levels=21, count=21).status_code == 400


def test_named_tasks(app, adult):
    set_ids = seed_sets(adult)
    st = _student(adult)
    url = f"/api/quest/students/{st['id']}/sessions"
    assert adult.post(url, json={"tasks": [{"name": "  ", "levels": 2, "minutes_per_level": 2}]}).status_code == 400
    r = adult.post(url, json={"tasks": [
        {"name": "L2 生字", "icon": "pen", "levels": 3, "minutes_per_level": 2, "set_id": set_ids[0]},
        {"name": "Math p.34", "levels": 2, "minutes_per_level": 10},
        {"name": "Reading", "icon": "nope", "levels": 1, "minutes_per_level": 5},
    ]})
    assert r.status_code == 201, r.json
    t = r.json["snapshot"]["tasks"]
    assert [x["name"] for x in t] == ["L2 生字", "Math p.34", "Reading"]
    assert t[0]["level_chars"] == [["國"], ["赤"], ["定"]]  # one character per level
    assert t[1]["level_chars"] is None and t[1]["levels"] == 2
    assert t[2]["icon"] in ("pen", "book", "math", "list", "star")  # unknown icon -> a default


def test_ring_log_and_using_rings(app, adult):
    st = _student(adult)
    base = f"/api/quest/students/{st['id']}"
    act = lambda t: adult.post(f"{base}/actions", json={"type": t, "payload": {}})  # noqa: E731
    adult.post(f"{base}/sessions", json={"tasks": [{"name": "生字", "levels": 3, "minutes_per_level": 2}]})
    act("session_started")
    act("level_done")
    act("level_done")
    log = adult.get(f"{base}/rings").json
    row = log["entries"][0]
    assert row["kind"] == "task" and row["name"] == "生字" and row["levels"] == 2 and row["live"]
    assert row["avg_level_s"] < 5 and row["rings"] == log["total"] >= 116
    total = log["total"]

    # Using rings during a session: the balance drops at once, and a "use" row appears.
    assert adult.post(f"{base}/rings/use", json={"amount": total + 1, "note": "too many"}).status_code == 409
    assert adult.post(f"{base}/rings/use", json={"amount": 10, "note": ""}).status_code == 400
    log = adult.post(f"{base}/rings/use", json={"amount": 30, "note": "15 min iPad"}).json
    assert log["total"] == total - 30
    assert log["entries"][0] == {**log["entries"][0], "kind": "use", "note": "15 min iPad", "rings": -30}
    assert adult.get(base).json["snapshot"]["rings"] == total - 30

    # After the session: banked; no fog row (none lost); using rings then comes off the bank.
    act("session_ended")
    log = adult.post(f"{base}/rings/use", json={"amount": 6, "note": "sticker"}).json
    assert log["total"] == total - 36 == adult.get(base).json["profile"]["rings"]
    assert not [e for e in log["entries"] if e["kind"] == "fog"]
    task_rows = [e for e in log["entries"] if e["kind"] == "task"]
    assert len(task_rows) == 1 and not task_rows[0]["live"]


def test_bubble_blaster_shop(app, adult):
    st = _student(adult)
    base = f"/api/quest/students/{st['id']}"
    kid = app.test_client()
    kid.get(st["login_path"])
    s = kid.get("/api/shop").json
    assert s == {"rings": 0, "items": {"bomb": None, "shield": None, "time": None},
                 "prices": {"bomb": 50, "shield": 60, "time": 80}}
    assert kid.post("/api/shop/buy", json={"item": "bomb"}).status_code == 409  # no rings yet
    assert kid.post("/api/shop/buy", json={"item": "rocket"}).status_code == 400

    # Earn rings in a quest session (~60 per quick level), then end it so they are banked.
    adult.post(f"{base}/sessions", json={"tasks": [{"name": "生字", "levels": 3, "minutes_per_level": 2}]})
    for t in ("session_started", "level_done", "level_done", "session_ended"):
        adult.post(f"{base}/actions", json={"type": t, "payload": {}})
    total = kid.get("/api/shop").json["rings"]
    assert total >= 116

    s = kid.post("/api/shop/buy", json={"item": "bomb"}).json
    assert s["rings"] == total - 50 and s["items"]["bomb"]
    assert kid.post("/api/shop/buy", json={"item": "bomb"}).status_code == 409  # one of each
    assert kid.post("/api/shop/buy", json={"item": "shield"}).json["rings"] == total - 110
    assert kid.post("/api/shop/buy", json={"item": "time"}).status_code == 409  # not enough left
    log = adult.get(f"{base}/rings").json
    assert [e["note"] for e in log["entries"] if e["kind"] == "use"][:2] == [
        "Bubble Blaster: 🛡 force field", "Bubble Blaster: 💣 bomb"]

    # Using: only the held purchase is cleared, so a stale or repeated "used" is harmless.
    bomb = s["items"]["bomb"]
    assert kid.post("/api/shop/use", json={"item": "bomb", "id": "old"}).json["items"]["bomb"] == bomb
    assert kid.post("/api/shop/use", json={"item": "bomb", "id": bomb}).json["items"]["bomb"] is None
    assert kid.post("/api/shop/use", json={"item": "bomb", "id": bomb}).status_code == 200

    # Parents set the prices.
    adult.put(f"/api/students/{st['id']}/settings", json={"reward_game": {"prices": {"time": 5, "bomb": 0}}})
    assert kid.get("/api/shop").json["prices"] == {"bomb": 50, "shield": 60, "time": 5}
    assert app.test_client().get("/api/shop").status_code == 401


def test_socket_push(app, adult):
    st = _student(adult)
    d = adult.get(f"/api/quest/students/{st['id']}").json
    token = d["profile"]["display_path"].rsplit("/", 1)[1]
    tpl = next(t for t in d["templates"] if t["kind"] == "time")

    display = socketio.test_client(app, auth={"display_token": token})
    remote = socketio.test_client(app, flask_test_client=adult, auth={"student_id": st["id"]})
    stranger = socketio.test_client(app, auth={"student_id": st["id"]})
    assert display.is_connected() and remote.is_connected() and not stranger.is_connected()
    assert display.get_received()[-1]["name"] == "snapshot"
    remote.get_received()

    adult.post(f"/api/quest/students/{st['id']}/sessions",
               json={"tasks": [{"template_id": tpl["id"], "levels": 2, "minutes_per_level": 5}]})
    adult.post(f"/api/quest/students/{st['id']}/actions", json={"type": "session_started"})
    got_d = [m["args"][0] for m in display.get_received() if m["name"] == "snapshot"]
    got_r = [m["args"][0] for m in remote.get_received() if m["name"] == "snapshot"]
    assert got_d[-1]["mode"] == "on" and got_r[-1]["mode"] == "on"
    assert got_d[-1]["tasks"] == got_r[-1]["tasks"]
    display.disconnect()
    remote.disconnect()

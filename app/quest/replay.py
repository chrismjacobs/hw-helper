"""Pure replay: (events, tasks, settings, now_ms) -> snapshot core. The single source of game logic.

Mechanics (focusMode.MD §4.1), all rates from settings:
- fog (0-1): rises at fog_in_per_s while off task, falls at fog_out_per_s while on task.
- earned fill of the current level (0-1): rises at 1 / (minutes_per_level * 60) per second while on
  task, capped at fill_cap. Only a level_done completes a level. Finished levels are never drained.
- shown fill = earned * (1 - drain_strength * fog).
- golden rings: passing a level turns the time left on that level's clock (minutes_per_level from
  when the level began) into rings, one per ring_secs. While the fog is full, one ring is lost every
  ring_loss_s seconds (counted from when it became full); never below 0. The balance carries over
  between sessions (rings_start, from quest_profiles.rings).
- paused (a break): nothing moves. Fog, fill, rings and focus/drift stats stand still, and the level
  clock stops too (on resume its start moves forward by the length of the break). Resume returns to
  the mode that was running before the pause.

Every value is piecewise linear within a mode, so the snapshot carries the values at server_now_ms
plus the rates, and clients extrapolate exactly with the same advance() (frontend/src/quest/extrapolate.js).
Undone events are skipped, so undo restores the state as if the action had never happened.
"""
from __future__ import annotations

import math
from typing import Any

DEFAULTS: dict[str, Any] = {
    "fog_in_per_s": 1 / 120,    # full fog after 2 minutes of drift (one vocab level)
    "fog_out_per_s": 1 / 40,    # clears 3x faster
    "drain_strength": 0.6,
    "fill_cap": 0.9,
    "ring_secs": 2,             # a ring for every 2 s left on the level clock
    "ring_loss_s": 10,          # full fog: a ring lost every 10 s
}

EPS = 1e-9  # so 10.000000001 s of full fog and 9.999999999 s count the same in Python and JS


def rings_lost(full_before: float, full_after: float, every: float) -> int:
    if every <= 0:
        return 0
    return math.floor(full_after / every + EPS) - math.floor(full_before / every + EPS)

# Parent actions the Undo button can take back (most recent first).
UNDOABLE = {"mode_set", "level_done", "task_skipped"}


def merged_settings(settings: dict | None) -> dict:
    out = dict(DEFAULTS)
    for k, v in (settings or {}).items():
        if k in DEFAULTS and isinstance(v, (int, float)) and not isinstance(v, bool):
            out[k] = float(v)
    return out


def advance(v: dict, mode: str, rates: dict, dt: float) -> None:
    """Move fog/earned/stats/rings forward dt seconds within one mode. Mirrors extrapolate.js advance().
    v["full_s"]: how long the fog has been full without a break (0 when it isn't full)."""
    if dt <= 0:
        return
    if mode == "on":
        v["focus_s"] += dt
        v["fog"] = max(0.0, v["fog"] - rates["fog_out"] * dt)
        if v["fog"] < 1:
            v["full_s"] = 0.0
        if rates["fill_per_s"] > 0:
            v["earned"] = max(v["earned"], min(rates["fill_cap"], v["earned"] + rates["fill_per_s"] * dt))
    elif mode == "off":
        v["drift_s"] += dt
        f0 = v["fog"]
        v["fog"] = min(1.0, f0 + rates["fog_in"] * dt)
        if f0 >= 1:
            full_before, full_after = v["full_s"], v["full_s"] + dt
        elif rates["fog_in"] > 0 and (1 - f0) / rates["fog_in"] < dt:
            full_before, full_after = 0.0, dt - (1 - f0) / rates["fog_in"]
        else:
            return
        v["rings"] = max(0, v["rings"] - rings_lost(full_before, full_after, rates["ring_loss_s"]))
        v["full_s"] = full_after


def shown(earned: float, fog: float, drain: float) -> float:
    return earned * (1 - drain * fog)


def undone_ids(events: list[dict]) -> set[int]:
    return {e["payload"].get("target_event_id") for e in events if e["type"] == "undo"}


def undo_target(events: list[dict]) -> int | None:
    """The most recent parent action that hasn't been undone (repeated undo walks backwards)."""
    skip = undone_ids(events)
    for e in reversed(events):
        if e["type"] in UNDOABLE and e.get("source") == "remote" and e["id"] not in skip:
            return e["id"]
    return None


def replay(events: list[dict], tasks: list[dict], settings: dict | None, now_ms: int,
           rings_start: int = 0) -> dict:
    """events: [{id, ts_ms, type, payload, source}] in order. tasks: [{id, levels, minutes_per_level, ...}].
    rings_start: the ring balance when the session was created."""
    s = merged_settings(settings)
    skip = undone_ids(events)
    # time_s: wall time of the levels passed (for the log's average per level); rings: won on this task.
    ts = [dict(t, state="waiting", levels_done=0, time_s=0.0, rings=0) for t in tasks]
    status, mode, cur = "setup", "idle", None
    v = {"fog": 0.0, "earned": 0.0, "focus_s": 0.0, "drift_s": 0.0, "rings": int(rings_start), "full_s": 0.0}
    t_prev: int | None = None
    mode_since = None
    celebrate = None
    level_start: int | None = None  # when the current level's clock started
    paused_from = None  # while paused: the mode to resume into
    used = 0  # rings exchanged during the session

    def rates() -> dict:
        mpl = ts[cur]["minutes_per_level"] if cur is not None else 0
        return {"fog_in": s["fog_in_per_s"], "fog_out": s["fog_out_per_s"], "fill_cap": s["fill_cap"],
                "drain": s["drain_strength"], "fill_per_s": 1 / (mpl * 60) if mpl and mpl > 0 else 0.0,
                "ring_loss_s": s["ring_loss_s"]}

    def clock_ms(at_ms: int) -> int:
        """The level clock's reading time: while paused it stopped when the pause began (or when the
        level began, if it was passed during the pause)."""
        if mode == "paused" and level_start is not None:
            return max(level_start, mode_since)
        return at_ms

    def level_rings(at_ms: int) -> int:
        """Rings for passing the current level at at_ms: the time left on its clock, one per ring_secs."""
        if cur is None or level_start is None or s["ring_secs"] <= 0:
            return 0
        left = ts[cur]["minutes_per_level"] * 60 - (clock_ms(at_ms) - level_start) / 1000
        return math.floor(max(0.0, left) / s["ring_secs"] + EPS)

    def next_task(start: int) -> int | None:
        for i in range(start, len(ts)):
            if ts[i]["state"] == "waiting":
                ts[i]["state"] = "current"
                return i
        return None

    for e in events:
        if e["type"] == "undo" or e["id"] in skip:
            continue
        if t_prev is not None:
            advance(v, mode, rates(), (e["ts_ms"] - t_prev) / 1000)
        t_prev = e["ts_ms"]
        typ, p = e["type"], e.get("payload") or {}

        if typ == "session_started" and status == "setup":
            status, mode, mode_since = "active", "on", e["ts_ms"]
            level_start = e["ts_ms"]
            cur = next_task(0)
            if cur is None:
                mode = "done"
        elif typ == "mode_set" and status == "active" and mode in ("on", "off", "paused"):
            to = p.get("to")
            if to == "paused" and mode != "paused":
                paused_from, mode, mode_since = mode, "paused", e["ts_ms"]
            elif to in ("on", "off") and mode == "paused":
                if level_start is not None:  # the level clock skips the break
                    level_start += e["ts_ms"] - clock_ms(e["ts_ms"])
                paused_from, mode, mode_since = None, to, e["ts_ms"]
            elif to in ("on", "off") and to != mode:
                mode, mode_since = to, e["ts_ms"]
        elif typ in ("level_done", "task_skipped") and status == "active" and cur is not None:
            t = ts[cur]
            v["earned"] = 0.0
            gained = level_rings(e["ts_ms"]) if typ == "level_done" else 0
            v["rings"] += gained
            if typ == "level_done":
                t["levels_done"] += 1
                t["rings"] += gained
                if level_start is not None:
                    t["time_s"] += (clock_ms(e["ts_ms"]) - level_start) / 1000
            level_start = e["ts_ms"]  # the next level's clock starts now
            if typ == "level_done":
                finished = t["levels_done"] >= t["levels"]
                kind = "task" if finished else "level"
            else:
                finished, kind = True, None
            if finished:
                t["state"] = "done" if typ == "level_done" else "skipped"
                cur = next_task(cur + 1)
                if cur is None:
                    mode, mode_since, paused_from = "done", e["ts_ms"], None
                    kind = "session" if kind else None
            if kind:
                celebrate = {"kind": kind, "event_id": e["id"], "ts_ms": e["ts_ms"], "task_id": t["id"],
                             "level": t["levels_done"], "rings": gained}
        elif typ == "rings_used":  # the parent exchanged rings for a reward during the session
            amount = p.get("amount")
            if isinstance(amount, int) and amount > 0:
                v["rings"] = max(0, v["rings"] - amount)
                used += amount
        elif typ == "session_ended" and status != "ended":
            status, mode, mode_since, paused_from = "ended", "ended", e["ts_ms"], None

    if t_prev is not None:
        advance(v, mode, rates(), (now_ms - t_prev) / 1000)

    r = rates()
    return {
        "status": status,
        "mode": mode,
        "mode_since_ms": mode_since,
        "resume_to": paused_from,  # while paused: the mode Resume goes back to
        "server_now_ms": now_ms,
        "fog": v["fog"],
        "earned": v["earned"],
        "shown": shown(v["earned"], v["fog"], r["drain"]),
        "rates": r,
        "tasks": ts,
        "current_task_id": ts[cur]["id"] if cur is not None else None,
        "celebrate": celebrate,
        "stats": {"focus_s": v["focus_s"], "drift_s": v["drift_s"]},
        "can_undo": status == "active" and undo_target(events) is not None,
        "rings": v["rings"],
        "rings_used": used,
        "full_s": v["full_s"],
        # The current level's clock: rings for passing it now = floor(time left / ring_secs).
        # stopped_ms: while paused, the moment the clock stopped (clients read it there, not at now).
        "level_clock": ({"started_ms": level_start, "secs": ts[cur]["minutes_per_level"] * 60,
                         "ring_secs": s["ring_secs"],
                         "stopped_ms": clock_ms(now_ms) if mode == "paused" else None}
                        if status == "active" and cur is not None and mode in ("on", "off", "paused") else None),
    }

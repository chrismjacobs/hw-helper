"""Pure replay: (events, tasks, settings, now_ms) -> snapshot core. The single source of game logic.

Mechanics (focusMode.MD §4.1), all rates from settings:
- fog (0-1): rises at fog_in_per_s while off task, falls at fog_out_per_s while on task.
- earned fill of the current level (0-1): rises at 1 / (minutes_per_level * 60) per second while on
  task, capped at fill_cap. Only a level_done completes a level. Finished levels are never drained.
- shown fill = earned * (1 - drain_strength * fog).

Every value is piecewise linear within a mode, so the snapshot carries the values at server_now_ms
plus the rates, and clients extrapolate exactly with the same advance() (frontend/src/quest/extrapolate.js).
Undone events are skipped, so undo restores the state as if the action had never happened.
"""
from __future__ import annotations

from typing import Any

DEFAULTS: dict[str, Any] = {
    "fog_in_per_s": 1 / 600,    # full fog after ~10 minutes of drift
    "fog_out_per_s": 1 / 200,   # clears 3x faster
    "drain_strength": 0.6,
    "fill_cap": 0.9,
}

# Parent actions the Undo button can take back (most recent first).
UNDOABLE = {"mode_set", "level_done", "task_skipped"}


def merged_settings(settings: dict | None) -> dict:
    out = dict(DEFAULTS)
    for k, v in (settings or {}).items():
        if k in DEFAULTS and isinstance(v, (int, float)) and not isinstance(v, bool):
            out[k] = float(v)
    return out


def advance(v: dict, mode: str, rates: dict, dt: float) -> None:
    """Move fog/earned/stats forward dt seconds within one mode. Mirrors extrapolate.js advance()."""
    if dt <= 0:
        return
    if mode == "on":
        v["focus_s"] += dt
        v["fog"] = max(0.0, v["fog"] - rates["fog_out"] * dt)
        if rates["fill_per_s"] > 0:
            v["earned"] = max(v["earned"], min(rates["fill_cap"], v["earned"] + rates["fill_per_s"] * dt))
    elif mode == "off":
        v["drift_s"] += dt
        v["fog"] = min(1.0, v["fog"] + rates["fog_in"] * dt)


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


def replay(events: list[dict], tasks: list[dict], settings: dict | None, now_ms: int) -> dict:
    """events: [{id, ts_ms, type, payload, source}] in order. tasks: [{id, levels, minutes_per_level, ...}]."""
    s = merged_settings(settings)
    skip = undone_ids(events)
    ts = [dict(t, state="waiting", levels_done=0) for t in tasks]
    status, mode, cur = "setup", "idle", None
    v = {"fog": 0.0, "earned": 0.0, "focus_s": 0.0, "drift_s": 0.0}
    t_prev: int | None = None
    mode_since = None
    celebrate = None

    def rates() -> dict:
        mpl = ts[cur]["minutes_per_level"] if cur is not None else 0
        return {"fog_in": s["fog_in_per_s"], "fog_out": s["fog_out_per_s"], "fill_cap": s["fill_cap"],
                "drain": s["drain_strength"], "fill_per_s": 1 / (mpl * 60) if mpl and mpl > 0 else 0.0}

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
            cur = next_task(0)
            if cur is None:
                mode = "done"
        elif typ == "mode_set" and status == "active" and mode in ("on", "off"):
            to = p.get("to")
            if to in ("on", "off") and to != mode:
                mode, mode_since = to, e["ts_ms"]
        elif typ in ("level_done", "task_skipped") and status == "active" and cur is not None:
            t = ts[cur]
            v["earned"] = 0.0
            if typ == "level_done":
                t["levels_done"] += 1
                finished = t["levels_done"] >= t["levels"]
                kind = "task" if finished else "level"
            else:
                finished, kind = True, None
            if finished:
                t["state"] = "done" if typ == "level_done" else "skipped"
                cur = next_task(cur + 1)
                if cur is None:
                    mode, mode_since = "done", e["ts_ms"]
                    kind = "session" if kind else None
            if kind:
                celebrate = {"kind": kind, "event_id": e["id"], "ts_ms": e["ts_ms"], "task_id": t["id"],
                             "level": t["levels_done"]}
        elif typ == "session_ended" and status != "ended":
            status, mode, mode_since = "ended", "ended", e["ts_ms"]

    if t_prev is not None:
        advance(v, mode, rates(), (now_ms - t_prev) / 1000)

    r = rates()
    return {
        "status": status,
        "mode": mode,
        "mode_since_ms": mode_since,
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
    }

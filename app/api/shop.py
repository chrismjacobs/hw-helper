"""Bubble Blaster shop (student): spend Homework Quest rings on game helpers.

Bought on the 測驗 Test start screen, at most one of each held. An item is kept until it is used in
a reward round (so an unused one carries over to the next test). Using one is sent by the device,
possibly later from its offline queue: `id` names the purchase, so a late or repeated "used" can
never clear a newer purchase of the same item.
"""
from __future__ import annotations

import uuid

from flask import Blueprint, abort, jsonify

from ..extensions import db
from ..quest import service
from ..security import current_student, student_required
from .groups import settings_of
from .util import body

bp = Blueprint("shop", __name__)

ITEMS = {"bomb": "💣 bomb", "shield": "🛡 force field", "time": "⏱ +30 seconds"}


def _state(student) -> dict:
    prof = service.profile_for(student)
    held = prof.shop_items or {}
    return {"rings": service.ring_balance(student),
            "items": {k: held.get(k) for k in ITEMS},
            "prices": settings_of(student)["reward_game"]["prices"]}


def _item(data: dict) -> str:
    item = data.get("item")
    if item not in ITEMS:
        abort(400, "Unknown item.")
    return item


@bp.get("/shop")
@student_required
def shop():
    """{rings, items: {bomb: purchase id | null, ...}, prices}."""
    return jsonify(_state(current_student()))


@bp.post("/shop/buy")
@student_required
def buy():
    """{item}: pay its price in rings; 409 if already held or not enough rings."""
    st = current_student()
    item = _item(body())
    prof = service.profile_for(st)
    if (prof.shop_items or {}).get(item):
        abort(409, "You already have one. 你已經有了！")
    price = settings_of(st)["reward_game"]["prices"][item]
    try:
        service.use_rings(st, price, f"Bubble Blaster: {ITEMS[item]}")
    except ValueError:
        abort(409, "Not enough rings yet. 金環還不夠！")
    prof = service.profile_for(st)
    prof.shop_items = {**(prof.shop_items or {}), item: str(uuid.uuid4())}
    db.session.commit()
    return jsonify(_state(st))


@bp.post("/shop/use")
@student_required
def use():
    """{item, id}: the item was used in a game. Clears it only if `id` is the purchase held."""
    st = current_student()
    data = body()
    item = _item(data)
    prof = service.profile_for(st)
    held = dict(prof.shop_items or {})
    if held.get(item) and held[item] == data.get("id"):
        held.pop(item)
        prof.shop_items = held
        db.session.commit()
    return jsonify(_state(st))

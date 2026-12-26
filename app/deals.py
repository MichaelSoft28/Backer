"""Wishlist prices: remember what something cost, note a drop, and add up what waiting saved."""
import datetime as dt
import json
import os

from . import db


def _now():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


WATCH_FILE = os.path.join(db.DATA_DIR, "watchlist.json")


def write_watch_file():
    items = db.q("SELECT id, name, link, price, target, price_now, price_low, price_checked FROM wishlist WHERE status='waiting' ORDER BY id")
    try:
        os.makedirs(db.DATA_DIR, exist_ok=True)
        with open(WATCH_FILE, "w", encoding="utf-8") as f:
            json.dump({"items": items}, f, indent=2)
    except OSError:
        pass


def record_price(body):
    """You (or a script of yours) report a current price for a wishlist item."""
    price = float(body.get("price") or 0)
    if price <= 0:
        raise ValueError("Send a price above 0.")
    w = None
    if body.get("id"):
        w = db.q1("SELECT * FROM wishlist WHERE id=?", (body["id"],))
    if not w and body.get("link"):
        w = db.q1("SELECT * FROM wishlist WHERE link=? AND link != ''", (body["link"].strip(),))
    if not w and body.get("name"):
        w = db.q1("SELECT * FROM wishlist WHERE UPPER(name)=?", (body["name"].strip().upper(),))
    if not w:
        raise ValueError("No wishlist item matches that id, link or name.")
    hist = []
    try:
        hist = json.loads(w["history"] or "[]")
    except ValueError:
        pass
    stamp = _now()
    hist.append([stamp[:10], round(price, 2)])
    hist = hist[-90:]
    low = min(price, w["price_low"] or price, w["price"])
    db.run("UPDATE wishlist SET price_now=?, price_low=?, price_checked=?, history=? WHERE id=?",
           (round(price, 2), round(low, 2), stamp, json.dumps(hist), w["id"]))
    write_watch_file()
    hit = bool(w["target"] and price <= w["target"])
    return {"ok": True, "id": w["id"], "name": w["name"], "target_hit": hit, "drop": round(w["price"] - price, 2)}


def deal_stats():
    rows = db.q("SELECT * FROM wishlist")
    saved_waiting = sum(max(0, w["price"] - w["paid"]) for w in rows if w["status"] == "bought" and w["paid"])
    skipped = sum(w["price"] for w in rows if w["status"] == "skipped")
    return {"saved_by_waiting": round(saved_waiting, 2), "skipped": round(skipped, 2),
            "total": round(saved_waiting + skipped, 2)}



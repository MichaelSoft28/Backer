"""Job offer simulator: what a job would really pay you per hour after taxes, gas and drive time,
and what it does to your month, your safe salary and the price of things in hours."""
import math

from . import db, income, watch, plan

PAY_TYPES = ("hourly", "salary", "per_shift")


def _f(key, default):
    try:
        return float(db.setting(key, str(default)) or default)
    except ValueError:
        return float(default)


def evaluate(o):
    tk = _f("takehome_pct", 88) / 100.0
    gas = _f("gas_price", 4.79)
    mpg = max(_f("mpg", 28), 1)
    hours = max(float(o.get("hours_week") or 0), 0)
    days = float(o.get("shifts_week") or 0) or (math.ceil(hours / 8.0) if hours else 0)
    rate = float(o.get("rate") or 0)
    if o.get("pay_type") == "salary":
        gross = rate / 52.0
    elif o.get("pay_type") == "per_shift":
        gross = rate * days
    else:
        gross = rate * hours
    gas_week = float(o.get("commute_miles") or 0) * 2 * days / mpg * gas
    drive_hours = float(o.get("commute_minutes") or 0) * 2 * days / 60.0
    net = gross * tk - gas_week
    real = net / (hours + drive_hours) if hours + drive_hours > 0 else 0
    monthly = net * 52 / 12.0
    steady = o.get("pay_type") in ("hourly", "salary")
    return {"gross_week": round(gross, 2), "takehome_week": round(gross * tk, 2), "gas_week": round(gas_week, 2),
            "drive_hours_week": round(drive_hours, 1), "net_week": round(net, 2), "monthly": round(monthly, 2),
            "yearly": round(net * 52, 2), "real_hourly": round(real, 2), "days_week": days,
            "safe_salary": int(monthly * (0.9 if steady else 0.6) // 10 * 10), "steady": steady}


def offers():
    stab = income.stability()
    w = watch.wage()
    goals = [g for g in plan.goals()["goals"] if not g["done_at"]]
    wish = [x for x in plan.wishlist()["items"] if x["status"] == "waiting"]
    sample = wish[0] if wish else None
    now = {"name": "What you make now", "monthly": stab["avg"], "real_hourly": w["rate"], "safe_salary": stab["salary"],
           "steady_label": stab.get("label")}
    out = []
    for o in db.q("SELECT * FROM offers ORDER BY id"):
        o = dict(o)
        e = evaluate(o)
        o.update(e)
        o["vs_now"] = round(e["monthly"] - (stab["avg"] or 0), 2)
        o["goals"] = [{"name": g["name"], "left": round(g["target"] - g["saved"], 2),
                       "months": round((g["target"] - g["saved"]) / (e["monthly"] * 0.2), 1) if e["monthly"] > 0 else None}
                      for g in goals[:2]]
        if sample and e["real_hourly"] > 0:
            price = sample.get("price_now") or sample["price"]
            o["sample"] = {"name": sample["name"], "price": price, "hours": round(price / e["real_hourly"], 1)}
        out.append(o)
    return {"offers": out, "now": now, "settings": {"gas_price": _f("gas_price", 4.79), "mpg": _f("mpg", 28),
                                                    "takehome_pct": _f("takehome_pct", 88)}}


def save(body):
    name = (body.get("name") or "").strip()
    if not name:
        raise ValueError("Name the job (like \"Warehouse overnight\").")
    pt = body.get("pay_type") if body.get("pay_type") in PAY_TYPES else "hourly"
    vals = (name, pt, float(body.get("rate") or 0), float(body.get("hours_week") or 0), float(body.get("shifts_week") or 0),
            float(body.get("commute_miles") or 0), float(body.get("commute_minutes") or 0), (body.get("note") or "").strip())
    if body.get("id"):
        db.run("UPDATE offers SET name=?, pay_type=?, rate=?, hours_week=?, shifts_week=?, commute_miles=?, commute_minutes=?, "
               "note=? WHERE id=?", vals + (body["id"],))
    else:
        db.run("INSERT INTO offers(name, pay_type, rate, hours_week, shifts_week, commute_miles, commute_minutes, note) "
               "VALUES (?,?,?,?,?,?,?,?)", vals)
    for k in ("gas_price", "mpg", "takehome_pct"):
        if body.get(k) not in (None, ""):
            db.set_setting(k, str(float(body[k])))
    return {"ok": True}


def delete(oid):
    db.run("DELETE FROM offers WHERE id=?", (oid,))
    return {"ok": True}


def take(oid):
    """You got the job: turn the offer into an income source."""
    o = db.q1("SELECT * FROM offers WHERE id=?", (oid,))
    if not o:
        raise ValueError("That offer is gone.")
    e = evaluate(o)
    sched = "per_shift" if o["pay_type"] == "per_shift" else "biweekly"
    per = e["takehome_week"] / max(e["days_week"], 1) if sched == "per_shift" else e["takehome_week"] * 2
    hrs = o["hours_week"] / max(e["days_week"], 1) if sched == "per_shift" else o["hours_week"] * 2
    income.save_source({"name": o["name"], "kind": "job", "schedule": sched, "amount": round(per, 2), "hours": round(hrs, 1)})
    return {"ok": True}

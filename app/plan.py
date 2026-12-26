"""Planning features: game-day income, cash-flow forecast, budgets, goals, wishlist, credit card payoff."""
import calendar
import datetime as dt
import json
import math

from . import db, insights, income, secure

BILL_CATEGORIES = ("Housing", "Subscriptions", "Bills & Utilities", "Phone & Internet")


def now():
    return dt.datetime.now()


def _month_key(d):
    return d.strftime("%Y-%m")


def _add_months(ym, n):
    y, m = map(int, ym.split("-"))
    m += n
    while m > 12:
        m, y = m - 12, y + 1
    while m < 1:
        m, y = m + 12, y - 1
    return "%04d-%02d" % (y, m)


def _month_bounds(ym):
    y, m = map(int, ym.split("-"))
    return dt.date(y, m, 1), dt.date(y, m, calendar.monthrange(y, m)[1])


# ---------------- game-day income ----------------

def pay_per_shift():
    override = db.setting("pay_per_shift", "").strip()
    if override:
        try:
            return float(override)
        except ValueError:
            pass
    return insights.income_report()["avg_paycheck"]


def games():
    return income.shifts()


def expected_paychecks(start, end):
    """Every paycheck Backer expects: scheduled jobs + shifts you plan to work."""
    return [dict(p, game=p.get("label") or p["source"]) for p in income.expected_paychecks(start, end)]


# ---------------- cash-flow forecast ----------------

def daily_burn(days=60):
    """Average day-to-day spending, not counting bills (those are scheduled separately)."""
    t = insights.today()
    kinds = insights.kind_map()
    keys, matches = insights.scheduled()
    rows = db.q("SELECT category, amount, payee, description FROM transactions WHERE date > ? AND date <= ? AND amount < 0",
                ((t - dt.timedelta(days=days)).isoformat(), t.isoformat()))
    spent = sum(-r["amount"] for r in rows if kinds.get(r["category"], "expense") == "expense" and r["category"] not in BILL_CATEGORIES
                and not insights.is_scheduled(r["payee"], r["description"], keys, matches))
    first = db.q1("SELECT MIN(date) AS d FROM transactions")
    span = days
    if first and first["d"]:
        span = max(7, min(days, (t - dt.date.fromisoformat(first["d"])).days))
    return round(spent / span, 2)


def forecast(days=45, burn_override=None):
    t = insights.today()
    accts = insights.accounts()
    start_cash = insights.cash_total(accts)
    end = t + dt.timedelta(days=days)
    burn = daily_burn() if burn_override is None else float(burn_override)
    bills = [b for b in insights.bills_calendar(t, end) + insights.likely_bills(t, end) if b["status"] != "paid"]
    pay = expected_paychecks(t, end)
    payoff = payoff_settings()
    credit_pay = []
    if payoff.get("monthly_payment") and payoff.get("payment_day"):
        d = t
        while d <= end:
            if d.day == int(payoff["payment_day"]) and d > t:
                credit_pay.append({"date": d.isoformat(), "amount": float(payoff["monthly_payment"])})
            d += dt.timedelta(days=1)
    events_by_day = {}
    for b in bills:
        events_by_day.setdefault(b["due"], []).append({"type": "bill", "name": b["name"], "amount": -b["amount"]})
    for p in pay:
        events_by_day.setdefault(p["date"], []).append({"type": "pay", "name": "Paycheck: %s" % (p.get("label") or p["source"]), "amount": p["amount"]})
    for c in credit_pay:
        events_by_day.setdefault(c["date"], []).append({"type": "credit", "name": "PayPal Credit payment", "amount": -c["amount"]})
    cushion = float(db.setting("cushion", "0") or 0)
    bal = start_cash
    points = [{"date": t.isoformat(), "balance": round(bal, 2), "events": []}]
    low = (bal, t.isoformat())
    d = t + dt.timedelta(days=1)
    while d <= end:
        ev = events_by_day.get(d.isoformat(), [])
        bal += sum(e["amount"] for e in ev) - burn
        points.append({"date": d.isoformat(), "balance": round(bal, 2), "events": ev})
        if bal < low[0]:
            low = (bal, d.isoformat())
        d += dt.timedelta(days=1)
    first_negative = next((p["date"] for p in points if p["balance"] < 0), None)
    first_under_cushion = next((p["date"] for p in points if p["balance"] < cushion), None)
    return {"points": points, "start": round(start_cash, 2), "end": round(bal, 2), "burn": burn,
            "low": round(low[0], 2), "low_date": low[1], "first_negative": first_negative,
            "first_under_cushion": first_under_cushion, "cushion": cushion,
            "paychecks": pay, "bills": bills, "per_shift": round(pay_per_shift(), 2)}


# ---------------- budgets (with rollover) ----------------

def _spent_in(category, ym):
    s, e = _month_bounds(ym)
    row = db.q1("SELECT COALESCE(SUM(amount),0) AS t FROM transactions WHERE category=? AND date BETWEEN ? AND ?",
                (category, s.isoformat(), e.isoformat()))
    return -row["t"]


def budgets():
    t = insights.today()
    cur = _month_key(t)
    days_in = calendar.monthrange(t.year, t.month)[1]
    colors = {r["name"]: r["color"] for r in db.q("SELECT name, color FROM categories")}
    out = []
    for b in db.q("SELECT * FROM budgets ORDER BY category"):
        carry = 0.0
        ym = b["start_month"]
        history = []
        while ym < cur:
            spent = _spent_in(b["category"], ym)
            avail = b["amount"] + carry
            history.append({"month": ym, "available": round(avail, 2), "spent": round(spent, 2)})
            carry = avail - spent
            ym = _add_months(ym, 1)
        available = b["amount"] + carry
        spent = _spent_in(b["category"], cur)
        left = available - spent
        expected_by_now = available * t.day / days_in
        projected = spent / t.day * days_in if t.day else spent
        if left < 0:
            status = "over"
        elif spent > expected_by_now * 1.1 and projected > available:
            status = "pace"
        else:
            status = "ok"
        out.append({"category": b["category"], "amount": b["amount"], "carry": round(carry, 2),
                    "available": round(available, 2), "spent": round(spent, 2), "left": round(left, 2),
                    "projected": round(projected, 2), "status": status, "pct": round(spent / available * 100, 1) if available > 0 else 100,
                    "color": colors.get(b["category"], "#8a8f98"), "start_month": b["start_month"],
                    "per_day_left": round(max(left, 0) / (days_in - t.day + 1), 2), "history": history[-6:]})
    total_budget = sum(b["available"] for b in out)
    total_spent = sum(b["spent"] for b in out)
    return {"budgets": out, "total_available": round(total_budget, 2), "total_spent": round(total_spent, 2),
            "suggestions": budget_suggestions([b["category"] for b in out])}


def budget_suggestions(existing):
    """Suggest a budget for each category from the last 3 full months."""
    t = insights.today()
    cur = _month_key(t)
    months = [_add_months(cur, -i) for i in (1, 2, 3)]
    kinds = insights.kind_map()
    totals = {}
    for ym in months:
        s, e = _month_bounds(ym)
        for c in insights.spending_by_category(s, e):
            totals[c["category"]] = totals.get(c["category"], 0) + c["spent"]
    out = []
    for cat, tot in totals.items():
        if cat in existing or kinds.get(cat) != "expense" or cat == "Uncategorized":
            continue
        avg = tot / 3.0
        if avg < 5:
            continue
        out.append({"category": cat, "avg": round(avg, 2), "suggested": int(math.ceil(avg / 10.0) * 10)})
    out.sort(key=lambda x: -x["avg"])
    return out


def save_budget(category, amount):
    if not category:
        raise ValueError("Pick a category.")
    amount = float(amount or 0)
    if amount <= 0:
        db.run("DELETE FROM budgets WHERE category=?", (category,))
        return
    existing = db.q1("SELECT start_month FROM budgets WHERE category=?", (category,))
    start = existing["start_month"] if existing else _month_key(insights.today())
    db.run("INSERT INTO budgets(category, amount, start_month) VALUES (?,?,?) ON CONFLICT(category) DO UPDATE SET amount=excluded.amount",
           (category, amount, start))


# ---------------- goals ----------------

def expected_paychecks_until(date):
    """Paydays Backer can see coming, plus your usual pace for income it can't schedule."""
    t = insights.today()
    known = len(income.expected_paychecks(t, date))
    irregular = db.q("SELECT * FROM income_sources WHERE active=1 AND schedule='irregular'")
    no_sources = not db.q1("SELECT id FROM income_sources WHERE active=1")
    extra = 0
    if irregular or no_sources:
        inc = insights.income_report()
        per_month = inc["paychecks_6mo"] / max(1, len(insights.full_months(6)))
        extra = int(round(per_month * max((date - t).days / 30.4, 0)))
    n = known + extra
    basis = "your scheduled paydays" if known and not extra else "your usual pace" if not known else "scheduled paydays + your usual pace"
    return max(n, 0), basis


def goals():
    t = insights.today()
    out = []
    for g in db.q("SELECT * FROM goals ORDER BY done_at != '', target_date = '', target_date, id"):
        g = dict(g)
        remaining = max(g["target"] - g["saved"], 0)
        g["remaining"] = round(remaining, 2)
        g["pct"] = round(min(g["saved"] / g["target"] * 100, 100), 1) if g["target"] else 0
        if g["target_date"] and remaining > 0:
            td = dt.date.fromisoformat(g["target_date"])
            days = (td - t).days
            g["days_left"] = days
            n, basis = expected_paychecks_until(td)
            g["paychecks_left"] = n
            g["per_paycheck"] = round(remaining / n, 2) if n else None
            g["per_week"] = round(remaining / max(days / 7.0, 1), 2) if days > 0 else round(remaining, 2)
            g["basis"] = basis
            g["late"] = days < 0
        out.append(g)
    return {"goals": out, "reserved": round(sum(g["saved"] for g in out if not g["done_at"] and g["held"] != "elsewhere"), 2)}


def save_goal(body):
    name = (body.get("name") or "").strip()
    target = float(body.get("target") or 0)
    if not name or target <= 0:
        raise ValueError("A goal needs a name and an amount.")
    vals = (name, body.get("emoji") or "🎯", target, float(body.get("saved") or 0), body.get("target_date") or "",
            "elsewhere" if body.get("held") == "elsewhere" else "cash")
    if body.get("id"):
        db.run("UPDATE goals SET name=?, emoji=?, target=?, saved=?, target_date=?, held=? WHERE id=?", vals + (body["id"],))
    else:
        db.run("INSERT INTO goals(name, emoji, target, saved, target_date, held) VALUES (?,?,?,?,?,?)", vals)


def add_to_goal(goal_id, amount):
    g = db.q1("SELECT * FROM goals WHERE id=?", (goal_id,))
    if not g:
        raise ValueError("Goal not found.")
    saved = max(g["saved"] + float(amount or 0), 0)
    done = insights.today().isoformat() if saved >= g["target"] and not g["done_at"] else (g["done_at"] if saved >= g["target"] else "")
    db.run("UPDATE goals SET saved=?, done_at=? WHERE id=?", (round(saved, 2), done, goal_id))
    return {"saved": saved, "done": bool(done) and not g["done_at"]}


# ---------------- cool-off wishlist ----------------

def wishlist():
    hours = float(db.setting("cooloff_hours", "48") or 48)
    n = now()
    safe = insights.safe_to_spend()["safe"]
    out = []
    for w in db.q("SELECT * FROM wishlist ORDER BY status='waiting' DESC, added_at DESC"):
        w = dict(w)
        added = dt.datetime.strptime(w["added_at"], "%Y-%m-%d %H:%M:%S")
        ready_at = added + dt.timedelta(hours=hours)
        w["ready"] = n >= ready_at
        w["ready_at"] = ready_at.strftime("%Y-%m-%d %H:%M")
        w["hours_left"] = max(0, round((ready_at - n).total_seconds() / 3600.0, 1))
        w["safe_after"] = round(safe - (w.get("price_now") or w["price"]), 2)
        out.append(w)
    skipped = sum(w["price"] for w in out if w["status"] == "skipped")
    return {"items": out, "skipped_total": round(skipped, 2), "cooloff_hours": hours, "safe": safe}


def add_wish(body):
    name = (body.get("name") or "").strip()
    price = float(body.get("price") or 0)
    if not name or price <= 0:
        raise ValueError("Add what it is and how much it costs.")
    db.run("INSERT INTO wishlist(name, price, link, added_at, target) VALUES (?,?,?,?,?)",
           (name, price, secure.safe_link(body.get("link")), now().strftime("%Y-%m-%d %H:%M:%S"), float(body.get("target") or 0)))
    from . import deals
    deals.write_watch_file()


def decide_wish(wid, status, paid=None):
    if status not in ("bought", "skipped", "waiting"):
        raise ValueError("Bad status")
    db.run("UPDATE wishlist SET status=?, decided_at=? WHERE id=?",
           (status, now().strftime("%Y-%m-%d %H:%M:%S") if status != "waiting" else "", wid))
    if status == "bought":
        w = db.q1("SELECT price, price_now FROM wishlist WHERE id=?", (wid,))
        p = float(paid) if paid not in (None, "") else (w["price_now"] or w["price"]) if w else 0
        db.run("UPDATE wishlist SET paid=? WHERE id=?", (p, wid))
    from . import deals
    deals.write_watch_file()


# ---------------- PayPal Credit payoff ----------------

def payoff_settings():
    try:
        return json.loads(db.setting("payoff", "") or "{}")
    except ValueError:
        return {}


def credit_balance():
    rows = db.q("SELECT name, balance FROM accounts WHERE kind='credit' AND hidden=0")
    pp = [r for r in rows if "PAYPAL" in r["name"].upper() or "CREDIT" in r["name"].upper()] or rows
    return round(sum(-r["balance"] for r in pp if r["balance"] < 0), 2)


def _simulate(balance, apr, payment, promo_balance=0.0, promo_months=0, months_cap=600, promo_age=0):
    """Month-by-month payoff. The promo part is 0% until the promo ends, but this is *deferred* interest: if any of it is
    left on that day, all the interest since the purchase is charged at once. promo_age is how many months ago the
    purchase was made; earlier months are counted at today's promo balance, so the estimate leans low.
    Payments go to the promo part fast enough to clear it in time when they can, and the rest to the part with interest."""
    r = apr / 100.0 / 12
    reg = max(balance - promo_balance, 0)
    promo = min(promo_balance, balance)
    month = 0
    interest_total = 0.0
    schedule = []
    deferred = promo * r * max(promo_age, 0)
    back_interest = 0.0
    while (reg > 0.005 or promo > 0.005) and month < months_cap:
        month += 1
        if promo > 0 and month > promo_months:
            # promo expired with money left on it: the interest it was hiding lands all at once
            back_interest = deferred
            interest_total += deferred
            reg += promo + deferred
            promo = 0
        deferred += promo * r
        interest = reg * r
        interest_total += interest
        reg += interest
        pay = min(payment, reg + promo)
        if pay <= interest and promo <= 0 and reg > 0:
            return {"months": None, "interest": None, "schedule": schedule, "never": True, "back_interest": round(back_interest, 2)}
        # pay the promo just fast enough to clear it before it expires, the rest to the expensive part
        if promo > 0:
            need = promo / max(promo_months - month + 1, 1)
            to_promo = min(promo, max(need, pay - reg))
            to_promo = min(to_promo, pay)
            promo -= to_promo
            reg -= (pay - to_promo)
        else:
            reg -= pay
        reg = max(reg, 0)
        schedule.append({"month": month, "balance": round(reg + promo, 2), "interest": round(interest, 2)})
    return {"months": month, "interest": round(interest_total, 2), "schedule": schedule, "never": False, "back_interest": round(back_interest, 2)}


def payoff_plan(overrides=None):
    s = payoff_settings()
    if overrides:
        s.update({k: v for k, v in overrides.items() if v not in (None, "")})
    balance = float(s.get("balance_override") or 0) or credit_balance()
    apr = float(s.get("apr") or 29.99)
    payment = float(s.get("monthly_payment") or 0)
    min_payment = float(s.get("min_payment") or 0) or max(round(balance * 0.03, 2), 25.0 if balance > 25 else balance)
    promo_balance = float(s.get("promo_balance") or 0)
    promo_end = s.get("promo_end") or ""
    t = insights.today()
    promo_months = promo_age = 0
    promo_start = s.get("promo_start") or ""
    if promo_start:
        ps = dt.date.fromisoformat(promo_start)
        promo_age = max((t.year - ps.year) * 12 + t.month - ps.month, 0)
    if promo_end and promo_balance > 0:
        pe = dt.date.fromisoformat(promo_end)
        promo_months = max((pe.year - t.year) * 12 + pe.month - t.month, 0)
    out = {"balance": balance, "apr": apr, "monthly_payment": payment, "min_payment": min_payment,
           "promo_balance": promo_balance, "promo_end": promo_end, "promo_months": promo_months, "promo_start": promo_start,
           "payment_day": s.get("payment_day") or "", "settings": s}
    if balance <= 0:
        out["empty"] = True
        return out
    if promo_balance > 0 and promo_months > 0:
        out["promo_needed_per_month"] = round(promo_balance / promo_months, 2)
    plans = {}
    plans["minimum"] = _simulate(balance, apr, min_payment, promo_balance, promo_months, promo_age=promo_age)
    if payment:
        plans["yours"] = _simulate(balance, apr, payment, promo_balance, promo_months, promo_age=promo_age)
    for months in (3, 6, 12):
        # payment that clears it in N months (binary search)
        lo, hi = 1.0, balance * 1.5 + 50
        for _ in range(40):
            mid = (lo + hi) / 2
            sim = _simulate(balance, apr, mid, promo_balance, promo_months, months_cap=months, promo_age=promo_age)
            if sim["months"] is not None and sim["months"] <= months and sim["schedule"] and sim["schedule"][-1]["balance"] <= 0.005:
                hi = mid
            else:
                lo = mid
        pay = math.ceil(hi * 100) / 100.0
        if pay < min_payment:
            continue  # the card wouldn't accept less than its minimum
        sim = _simulate(balance, apr, pay, promo_balance, promo_months, promo_age=promo_age)
        plans["in_%d" % months] = dict(sim, payment=pay)
    for k, p in plans.items():
        p.pop("schedule", None) if k != "yours" else None
        if p.get("months"):
            p["payoff_date"] = _add_months(_month_key(t), p["months"])
    if "yours" in plans and plans["minimum"].get("interest") is not None and plans["yours"].get("interest") is not None:
        out["interest_saved"] = round(plans["minimum"]["interest"] - plans["yours"]["interest"], 2)
    if promo_balance > 0 and promo_months and payment and payment < out.get("promo_needed_per_month", 0):
        out["promo_warning"] = True
    out["plans"] = plans
    return out


def save_payoff(body):
    keep = ("apr", "monthly_payment", "min_payment", "promo_balance", "promo_start", "promo_end", "payment_day", "balance_override")
    s = {k: body.get(k, "") for k in keep}
    db.set_setting("payoff", json.dumps(s))



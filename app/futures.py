"""Backer v6: Futures. Plays the next 90 days thousands of times using your real spending days, so you see odds
instead of one guess. The browser runs the same math live while you drag purchases around (web/app9.js);
this copy answers "can I afford it" questions for the talk bar and the Claude connector."""
import datetime as dt
import random
from collections import defaultdict

from . import db, income, insights, plan

DAYS = 90
HISTORY = 180


def _sources(t, end):
    """Income Backer can count on. Irregular sources with no set payday are played as random arrivals."""
    fixed, loose = [], []
    for s in db.q("SELECT * FROM income_sources WHERE active=1"):
        past = income.deposits(s, (t - dt.timedelta(days=HISTORY)).isoformat())
        amts = [round(x["amount"], 2) for x in past]
        days = income.paydays(s, t + dt.timedelta(days=1), end)
        avg = sum(amts) / len(amts) if amts else 0
        # how far past checks strayed from their own average, as multipliers
        swing = [round(a / avg, 3) for a in amts] if len(amts) >= 3 and avg else [1.0]
        for p in days:
            fixed.append({"day": (dt.date.fromisoformat(p["date"]) - t).days, "date": p["date"], "amount": p["amount"],
                          "name": p.get("label") or s["name"], "swing": swing})
        if not days and s["schedule"] == "irregular" and len(past) >= 2:
            first, last = dt.date.fromisoformat(past[-1]["date"]), dt.date.fromisoformat(past[0]["date"])
            gap = (last - first).days / (len(past) - 1)
            # quiet for much longer than usual = it probably ended; don't promise money from it
            if gap > 0 and (t - last).days <= max(21, gap * 2.5):
                loose.append({"name": s["name"], "chance": round(min(1.0, 1 / gap), 4), "amounts": amts})
    return fixed, loose


def inputs(days=DAYS):
    t = insights.today()
    end = t + dt.timedelta(days=days)
    cash = insights.cash_total()
    kinds = insights.kind_map()
    first = db.q1("SELECT MIN(date) AS d FROM transactions")
    since = t - dt.timedelta(days=HISTORY)
    if first and first["d"]:
        since = max(since, dt.date.fromisoformat(first["d"]))
    keys, matches = insights.scheduled()
    by_day = defaultdict(float)
    for r in db.q("SELECT date, amount, category, payee, description FROM transactions "
                  "WHERE date >= ? AND date < ? AND amount < 0", (since.isoformat(), t.isoformat())):
        if kinds.get(r["category"], "expense") != "expense" or r["category"] in plan.BILL_CATEGORIES:
            continue
        if insights.is_scheduled(r["payee"], r["description"], keys, matches):
            continue  # bills are scheduled on their own days
        by_day[r["date"]] += -r["amount"]
    pools = [[] for _ in range(7)]  # Monday..Sunday: what you really spent on past Mondays, Tuesdays...
    d = since
    while d < t:
        pools[d.weekday()].append(round(by_day.get(d.isoformat(), 0.0), 2))
        d += dt.timedelta(days=1)
    n_days = sum(len(p) for p in pools)
    pools = [p or [0.0] for p in pools]
    fixed, loose = _sources(t, end)
    bills = [{"day": max(1, (dt.date.fromisoformat(b["due"]) - t).days), "date": b["due"], "name": b["name"], "amount": b["amount"]}
             for b in insights.bills_calendar(t, end) + insights.likely_bills(t, end) if b["status"] != "paid"]
    pay = plan.payoff_settings()
    if pay.get("monthly_payment") and pay.get("payment_day"):
        for i in range(1, days + 1):
            if (t + dt.timedelta(days=i)).day == int(pay["payment_day"]):
                bills.append({"day": i, "date": (t + dt.timedelta(days=i)).isoformat(), "name": "Credit payment",
                              "amount": float(pay["monthly_payment"])})
    spent = sum(by_day.values())
    return {"start": t.isoformat(), "days": days, "cash": cash, "cushion": float(db.setting("cushion", "0") or 0),
            "weekday0": t.weekday(), "pools": pools, "history_days": n_days,
            "per_day": round(spent / n_days, 2) if n_days else 0,
            "bills": bills, "pay": fixed, "loose": loose}


def _half_day(hits, runs):
    run = 0
    for i, n in enumerate(hits):
        run += n
        if run * 2 >= runs:
            return i
    return None


def simulate(inp=None, buys=(), extra_pay=(), runs=1500, seed=7):
    """buys: [{"day": n, "amount": x}] one-time money out. extra_pay: same shape, money in."""
    inp = inp or inputs()
    n, rnd = inp["days"], random.Random(seed)
    flat = [0.0] * (n + 1)
    for b in inp["bills"]:
        if b["day"] <= n:
            flat[b["day"]] -= b["amount"]
    for b in buys:
        flat[min(n, max(0, int(b["day"])))] -= b["amount"]
    for p in extra_pay:
        if p["day"] <= n:
            flat[max(0, int(p["day"]))] += p["amount"]
    low_n = cush_n = 0
    ends, lows, cush_day = [], [], [0] * (n + 1)
    mids = [[] for _ in range(n + 1)]
    for _ in range(runs):
        bal = inp["cash"] + flat[0]
        low = bal
        hit = 0 if bal < inp["cushion"] else None
        mids[0].append(bal)
        extra = [0.0] * (n + 1)
        for p in inp["pay"]:
            if p["day"] <= n:
                extra[p["day"]] += p["amount"] * rnd.choice(p["swing"])
        for i in range(1, n + 1):
            bal += flat[i] + extra[i] - rnd.choice(inp["pools"][(inp["weekday0"] + i) % 7])
            for s in inp["loose"]:
                if rnd.random() < s["chance"]:
                    bal += rnd.choice(s["amounts"])
            mids[i].append(bal)
            if bal < low:
                low = bal
            if hit is None and bal < inp["cushion"]:
                hit = i
        low_n += low < 0
        if hit is not None:
            cush_n += 1
            cush_day[hit] += 1
        ends.append(bal)
        lows.append(low)
    pick = lambda xs, q: round(sorted(xs)[int(q * (len(xs) - 1))], 2)  # noqa: E731
    return {"runs": runs, "under_zero": round(low_n / runs, 4), "under_cushion": round(cush_n / runs, 4),
            "end": {"low": pick(ends, .1), "mid": pick(ends, .5), "high": pick(ends, .9)},
            "low_mid": pick(lows, .5),
            # the day half of the futures have dipped under your cushion (None = most never do)
            "lasts": _half_day(cush_day, runs),
            "mid_by_day": [pick(m, .5) for m in mids]}


def what_if(amount, day=0, name=""):
    """Before/after odds for one purchase, on the same set of simulated futures."""
    amount = abs(float(amount))
    inp = inputs()
    day = max(0, min(inp["days"], int(day)))
    a, b = simulate(inp), simulate(inp, [{"day": day, "amount": amount}])
    when = (dt.date.fromisoformat(inp["start"]) + dt.timedelta(days=day)).isoformat()
    return {"name": name, "amount": amount, "date": when, "cash": inp["cash"], "cushion": inp["cushion"], "days": inp["days"],
            "before": {k: a[k] for k in ("under_zero", "under_cushion", "end", "lasts")},
            "after": {k: b[k] for k in ("under_zero", "under_cushion", "end", "lasts")},
            "counts_on_income": bool(inp["pay"] or inp["loose"])}

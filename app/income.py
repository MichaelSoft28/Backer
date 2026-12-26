"""Income that works for any job: salaried, hourly, weekly, every-other-week, per shift, or irregular."""
import calendar
import datetime as dt
import statistics
from collections import defaultdict

from . import db, insights, categorize

SCHEDULES = ("weekly", "biweekly", "semimonthly", "monthly", "per_shift", "irregular")


def today():
    return insights.today()


def _like(text):
    return "%" + (text or "").upper().strip() + "%"


def deposits(src, since=None):
    if not (src.get("match") or "").strip():
        return []
    sql = ("SELECT id, date, amount, description, payee FROM transactions WHERE amount > 0 AND category != 'Transfer' "
           "AND (UPPER(description) LIKE ? OR UPPER(payee) LIKE ?)")
    params = [_like(src["match"]), _like(src["match"])]
    if since:
        sql += " AND date >= ?"
        params.append(since)
    return db.q(sql + " ORDER BY date DESC", params)


def per_check(src):
    if src.get("amount"):
        return float(src["amount"])
    d = deposits(src, (today() - dt.timedelta(days=180)).isoformat())
    return round(sum(x["amount"] for x in d) / len(d), 2) if d else 0.0


def _anchor(src):
    """A known payday to count weekly/biweekly schedules from."""
    a = (src.get("anchor_date") or "").strip()
    if len(a) == 10:
        try:
            return dt.date.fromisoformat(a)
        except ValueError:
            pass
    last = deposits(src)
    return dt.date.fromisoformat(last[0]["date"]) if last else None


def paydays(src, start, end):
    """Expected paydays for one source between start and end (inclusive)."""
    out = []
    sch = src["schedule"]
    amt = per_check(src)
    if sch in ("weekly", "biweekly"):
        a = _anchor(src)
        if not a:
            return []
        step = 7 if sch == "weekly" else 14
        d = a
        while d < start:
            d += dt.timedelta(days=step)
        while d > start + dt.timedelta(days=step):
            d -= dt.timedelta(days=step)
        while d <= end:
            if d >= start:
                out.append(d)
            d += dt.timedelta(days=step)
    elif sch in ("semimonthly", "monthly"):
        try:
            day = int((src.get("anchor_date") or "")[-2:]) if src.get("anchor_date") else 0
        except ValueError:
            day = 0
        if sch == "monthly" and not day:
            a = _anchor(src)
            day = a.day if a else 1
        y, m = start.year, start.month
        while dt.date(y, m, 1) <= end:
            last = calendar.monthrange(y, m)[1]
            days = [15, last] if sch == "semimonthly" else [min(day, last)]
            for dd in days:
                d = dt.date(y, m, dd)
                if d.weekday() == 5:
                    d -= dt.timedelta(days=1)   # paid Friday when payday lands on a weekend
                elif d.weekday() == 6:
                    d -= dt.timedelta(days=2)
                if start <= d <= end:
                    out.append(d)
            m += 1
            if m > 12:
                m, y = 1, y + 1
    elif sch == "per_shift":
        lag = int(src.get("pay_lag_days") or 7)
        for s in shifts(src["id"]):
            if not s["plan"] or s["paid"]:
                continue
            d = dt.date.fromisoformat(s["date"]) + dt.timedelta(days=lag)
            if start <= d <= end:
                out.append((d, s["opponent"]))
    res = []
    for d in out:
        label = None
        if isinstance(d, tuple):
            d, label = d
        # skip a scheduled payday that already arrived (deposit within 3 days)
        if sch not in ("per_shift",) and d <= today() + dt.timedelta(days=1):
            got = [x for x in deposits(src, (d - dt.timedelta(days=3)).isoformat()) if x["date"] <= (d + dt.timedelta(days=3)).isoformat()]
            if got:
                continue
        res.append({"date": d.isoformat(), "amount": round(amt, 2), "source": src["name"], "source_id": src["id"],
                    "label": label})
    return res


def expected_paychecks(start, end):
    out = []
    for s in db.q("SELECT * FROM income_sources WHERE active=1"):
        out.extend(paydays(s, start, end))
    out.sort(key=lambda x: x["date"])
    return out


def shifts(source_id=None):
    """Planned shifts/events (used by per-shift jobs). 'paid' = a matching deposit showed up after it."""
    t = today()
    srcs = {s["id"]: s for s in db.q("SELECT * FROM income_sources")}
    rows = db.q("SELECT * FROM games" + (" WHERE source_id=?" if source_id else "") + " ORDER BY date",
                (source_id,) if source_id else ())
    out = []
    for g in rows:
        g = dict(g)
        src = srcs.get(g.get("source_id")) or {}
        lag = int(src.get("pay_lag_days") or 7)
        gd = dt.date.fromisoformat(g["date"])
        g["paid"] = None
        if gd <= t and src:
            for p in deposits(src, g["date"]):
                pd = dt.date.fromisoformat(p["date"])
                if 1 <= (pd - gd).days <= max(lag * 2, 14):
                    g["paid"] = p
                    break
        g["past"] = gd < t
        g["expected_pay_date"] = (gd + dt.timedelta(days=lag)).isoformat()
        g["source_name"] = src.get("name", "")
        g["per_shift"] = per_check(src) if src else 0
        out.append(g)
    return out


def sources():
    t = today()
    out = []
    for s in db.q("SELECT * FROM income_sources ORDER BY active DESC, id"):
        s = dict(s)
        d6 = deposits(s, (t - dt.timedelta(days=183)).isoformat())
        d12 = deposits(s, (t - dt.timedelta(days=365)).isoformat())
        s["checks_6mo"] = len(d6)
        s["avg_check"] = round(sum(x["amount"] for x in d6) / len(d6), 2) if d6 else 0
        s["total_12mo"] = round(sum(x["amount"] for x in d12), 2)
        allp = deposits(s)
        s["last_paid"] = allp[0] if allp else None
        s["per_check"] = per_check(s)
        nxt = paydays(s, t, t + dt.timedelta(days=60)) if s["active"] else []
        s["next"] = nxt[:3]
        if s["schedule"] == "per_shift":
            sh = [x for x in shifts(s["id"]) if not x["past"]]
            s["upcoming_shifts"] = len(sh)
            s["planned_shifts"] = sum(1 for x in sh if x["plan"])
        out.append(s)
    return out


def _sched_from_gaps(gaps):
    if not gaps:
        return "irregular"
    med = statistics.median(gaps)
    spread = (max(gaps) - min(gaps)) if len(gaps) > 1 else 0
    if 6 <= med <= 8 and spread <= 3:
        return "weekly"
    if 13 <= med <= 15 and spread <= 4:
        return "biweekly"
    if 14 <= med <= 17 and spread <= 8:
        return "semimonthly"
    if 27 <= med <= 33 and spread <= 6:
        return "monthly"
    return "irregular"


def detect():
    """Look at deposits and suggest income sources you haven't set up yet."""
    t = today()
    kinds = insights.kind_map()
    rows = db.q("SELECT date, amount, payee, description, category FROM transactions WHERE amount > 0 AND date >= ? "
                "ORDER BY date", ((t - dt.timedelta(days=200)).isoformat(),))
    existing = [s["match"].upper() for s in db.q("SELECT match FROM income_sources") if s["match"]]
    groups = defaultdict(list)
    for r in rows:
        if kinds.get(r["category"]) not in ("income",) or r["category"] == "Refunds":
            continue
        blob = ("%s %s" % (r["payee"], r["description"])).upper()
        if any(e in blob for e in existing):
            continue
        groups[categorize.merchant_key(r["payee"], r["description"])].append(r)
    out = []
    for key, txs in groups.items():
        if len(txs) < 2 or not key:
            continue
        dates = [dt.date.fromisoformat(x["date"]) for x in txs]
        gaps = [(b - a).days for a, b in zip(dates, dates[1:]) if (b - a).days > 0]
        amts = [x["amount"] for x in txs]
        sched = _sched_from_gaps(gaps)
        out.append({"name": key.title(), "match": key.split(" ")[0] if len(key.split(" ")[0]) > 3 else key,
                    "schedule": sched, "avg": round(sum(amts) / len(amts), 2), "count": len(txs),
                    "last": txs[-1]["date"], "anchor_date": txs[-1]["date"] if sched in ("weekly", "biweekly") else "",
                    "steady": max(amts) <= min(amts) * 1.25})
    out.sort(key=lambda x: -x["count"])
    return out[:6]


def stability():
    """How steady your income is, and a safe 'salary' to budget with (pay-yourself-a-salary method)."""
    months = [insights.income_between(a, b) for a, b in reversed(insights.full_months(6))]
    if not months:
        return {"months": [], "avg": 0, "score": None, "salary": 0, "zero_months": 0, "label": "Needs one full month"}
    avg = sum(months) / len(months)
    if avg <= 0:
        return {"months": months, "avg": 0, "score": None, "salary": 0, "zero_months": len(months), "label": "No income yet"}
    sd = statistics.pstdev(months)
    cv = sd / avg
    score = int(max(0, min(100, round(100 - cv * 100))))
    low = sorted(months)[1 if len(months) > 3 else 0]  # second-lowest month: a realistic bad month
    salary = max(0.0, avg * 0.9 if score >= 80 else min(avg * 0.6, max(low, avg * 0.5)))
    salary = int(salary // 10 * 10)
    label = "Very steady" if score >= 80 else "Fairly steady" if score >= 60 else "Up and down" if score >= 35 else "Very unpredictable"
    return {"months": [round(x, 2) for x in months], "count": len(months), "avg": round(avg, 2), "score": score, "label": label,
            "salary": salary, "low": round(min(months), 2), "high": round(max(months), 2),
            "zero_months": sum(1 for x in months if x <= 0)}


def save_source(body):
    name = (body.get("name") or "").strip()
    if not name:
        raise ValueError("Give this income a name (like the job).")
    sched = body.get("schedule") if body.get("schedule") in SCHEDULES else "irregular"
    vals = (name, body.get("kind") or "job", sched, float(body.get("amount") or 0), (body.get("anchor_date") or "").strip(),
            (body.get("match") or "").strip().upper(), int(body.get("pay_lag_days") or 7), 0 if body.get("active") is False else 1,
            max(0.0, float(body.get("hours") or 0)))
    if body.get("id"):
        db.run("UPDATE income_sources SET name=?, kind=?, schedule=?, amount=?, anchor_date=?, match=?, pay_lag_days=?, active=?, hours=? "
               "WHERE id=?", vals + (body["id"],))
        sid = body["id"]
    else:
        sid = db.run("INSERT INTO income_sources(name, kind, schedule, amount, anchor_date, match, pay_lag_days, active, hours) "
                     "VALUES (?,?,?,?,?,?,?,?,?)", vals).lastrowid
    match = vals[5]
    if match:
        # deposits from this source count as paychecks from now on
        if not db.q1("SELECT id FROM rules WHERE UPPER(pattern)=? AND created_by='user'", (match,)):
            db.run("INSERT INTO rules(pattern, category, created_by) VALUES (?, 'Paycheck', 'user')", (match,))
            categorize.invalidate()
        db.run("UPDATE transactions SET category='Paycheck' WHERE amount > 0 AND category_locked=0 AND category != 'Transfer' "
               "AND (UPPER(description) LIKE ? OR UPPER(payee) LIKE ?)", (_like(match), _like(match)))
    return {"ok": True, "id": sid}


def report():
    base = insights.income_report()
    base["sources"] = sources()
    base["suggestions"] = detect()
    base["stability"] = stability()
    t = today()
    base["upcoming"] = expected_paychecks(t, t + dt.timedelta(days=45))
    return base

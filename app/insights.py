"""Numbers for the dashboard: safe-to-spend, bills, subscriptions, income, net worth, heatmap."""
import calendar
import datetime as dt
from collections import defaultdict

from . import db, categorize


def today():
    return dt.date.today()


def _d(s):
    return dt.datetime.strptime(s, "%Y-%m-%d").date()


def kind_map():
    return {r["name"]: r["kind"] for r in db.q("SELECT name, kind FROM categories")}


# ---------- bills ----------

def _clamp_day(year, month, day):
    return dt.date(year, month, min(max(day, 1), calendar.monthrange(year, month)[1]))


def bill_occurrences(bill, start, end):
    """All due dates for a bill between start and end (inclusive)."""
    out = []
    cad = bill["cadence"]
    if cad == "weekly":
        # due_day = weekday 0..6 (Mon..Sun)
        d = start + dt.timedelta(days=(bill["due_day"] - start.weekday()) % 7)
        while d <= end:
            out.append(d)
            d += dt.timedelta(days=7)
        return out
    y, m = start.year, start.month
    while True:
        if cad == "monthly" or (cad == "yearly" and m == bill["due_month"]):
            d = _clamp_day(y, m, bill["due_day"])
            if start <= d <= end:
                out.append(d)
        m += 1
        if m > 12:
            m, y = 1, y + 1
        if dt.date(y, m, 1) > end:
            break
    return out


def _bill_payment(bill, due):
    """Find the transaction that paid this bill near its due date."""
    pattern = (bill["match"] or bill["name"]).strip()
    if not pattern:
        return None
    lo = (due - dt.timedelta(days=7)).isoformat()
    hi = (due + dt.timedelta(days=6)).isoformat()
    rows = db.q("SELECT id, date, amount, description, payee FROM transactions "
                "WHERE amount < 0 AND date BETWEEN ? AND ? AND (UPPER(description) LIKE ? OR UPPER(payee) LIKE ?) "
                "ORDER BY date", (lo, hi, "%" + pattern.upper() + "%", "%" + pattern.upper() + "%"))
    return rows[0] if rows else None


def resolve_due_day(bill):
    """due_day 0 = 'figure it out from the bank history'."""
    if bill["due_day"]:
        return bill
    pattern = (bill["match"] or bill["name"]).strip().upper()
    row = db.q1("SELECT date FROM transactions WHERE amount < 0 AND (UPPER(description) LIKE ? OR UPPER(payee) LIKE ?) "
                "ORDER BY date DESC LIMIT 1", ("%" + pattern + "%", "%" + pattern + "%"))
    b = dict(bill)
    b["due_day"] = int(row["date"][8:10]) if row else 1
    b["due_month"] = int(row["date"][5:7]) if row else (bill.get("due_month") or 1)
    b["guessed"] = True
    return b


def bills_calendar(start, end):
    items = []
    for b in db.q("SELECT * FROM bills WHERE active=1"):
        b = resolve_due_day(b)
        for due in bill_occurrences(b, start, end):
            pay = _bill_payment(b, due)
            if pay:
                status = "paid"
            elif due < today():
                status = "late"
            elif (due - today()).days <= 3:
                status = "soon"
            else:
                status = "upcoming"
            items.append({"bill_id": b["id"], "name": b["name"], "amount": b["amount"], "due": due.isoformat(),
                          "status": status, "paid_amount": abs(pay["amount"]) if pay else None,
                          "price_change": bool(pay and abs(abs(pay["amount"]) - b["amount"]) > 0.01)})
    items.sort(key=lambda x: x["due"])
    return items


def likely_bills(start, end):
    """Monthly charges you haven't added as bills but Backer can see coming, like rent. Counting them keeps Safe to spend honest."""
    out = []
    for s in detect_subscriptions(rent_too=True):
        if s["tracked"] or s["stopped"] or s["cadence"] != "monthly":
            continue
        last = _d(s["last_date"])
        y, m = (last.year, last.month + 1) if last.month < 12 else (last.year + 1, 1)
        while dt.date(y, m, 1) <= end:
            due = max(_clamp_day(y, m, last.day), start)
            y, m = (y, m + 1) if m < 12 else (y + 1, 1)
            if due > end:
                break
            out.append({"bill_id": 0, "name": s["merchant"], "amount": s["amount"], "due": due.isoformat(), "likely": True,
                            "status": "soon" if (due - today()).days <= 3 else "upcoming", "paid_amount": None, "price_change": False})
    return out


def is_scheduled(payee, description, keys, matches):
    """Is this charge already counted on its own due date? Then it isn't everyday spending."""
    blob = ("%s %s" % (payee or "", description or "")).upper()
    return any(m in blob for m in matches) or categorize.merchant_key(payee, description).title() in keys


def scheduled():
    matches = [(b["match"] or b["name"]).strip().upper() for b in db.q("SELECT name, match FROM bills WHERE active=1")]
    t = today()
    return {b["name"] for b in likely_bills(t, t + dt.timedelta(days=45))}, [m for m in matches if m]


# ---------- balances / safe to spend ----------

def accounts():
    return db.q("SELECT * FROM accounts WHERE hidden=0 ORDER BY kind, name")


def spendable(a):
    """What you can really spend from an account: the bank's own "available" figure when it's lower than the balance.
    A higher one usually means an overdraft line, which isn't your money."""
    avail = a.get("available")
    return a["balance"] if avail is None else min(a["balance"], avail)


def cash_total(accts=None):
    return round(sum(spendable(a) for a in (accounts() if accts is None else accts) if a["kind"] == "cash"), 2)


def next_money(t):
    """How long today's cash has to last: until the next payday Backer expects, or 30 days when it can't see one."""
    from . import income
    pay = [p for p in income.expected_paychecks(t + dt.timedelta(days=1), t + dt.timedelta(days=45)) if p["amount"] > 0]
    if pay:
        d = _d(pay[0]["date"])
        return max((d - t).days, 1), d.isoformat()
    return 30, ""


def safe_to_spend():
    accts = accounts()
    cash = cash_total(accts)
    credit_owed = sum(-a["balance"] for a in accts if a["kind"] == "credit" and a["balance"] < 0)
    t = today()
    upcoming = [b for b in bills_calendar(t, t + dt.timedelta(days=30)) if b["status"] != "paid"]
    upcoming = sorted(upcoming + likely_bills(t, t + dt.timedelta(days=30)), key=lambda b: b["due"])
    bills_total = sum(b["amount"] for b in upcoming)
    reserve_credit = db.setting("reserve_credit", "1") == "1"
    cushion = float(db.setting("cushion", "0") or 0)
    reserve_goals = db.setting("reserve_goals", "1") == "1"
    goals_saved = db.q1("SELECT COALESCE(SUM(saved),0) AS s FROM goals WHERE done_at='' AND held!='elsewhere'")["s"] if reserve_goals else 0
    safe = cash - bills_total - (credit_owed if reserve_credit else 0) - cushion - goals_saved
    days_left, payday = next_money(t)
    return {"safe": round(safe, 2), "cash": round(cash, 2), "bills": round(bills_total, 2),
            "credit_owed": round(credit_owed, 2), "reserve_credit": reserve_credit, "cushion": cushion, "goals": round(goals_saved, 2),
            "per_day": round(max(safe, 0) / days_left, 2), "days_left": days_left, "payday": payday, "upcoming": upcoming[:6]}


# ---------- spending ----------

def spending_by_category(start, end):
    kinds = kind_map()
    rows = db.q("SELECT category, SUM(amount) AS total, COUNT(*) AS n FROM transactions "
                "WHERE date BETWEEN ? AND ? GROUP BY category", (start.isoformat(), end.isoformat()))
    colors = {r["name"]: r["color"] for r in db.q("SELECT name, color FROM categories")}
    out = []
    for r in rows:
        if kinds.get(r["category"], "expense") != "expense":
            continue
        spent = -r["total"]
        if spent <= 0.004:
            continue
        out.append({"category": r["category"], "spent": round(spent, 2), "count": r["n"],
                    "color": colors.get(r["category"], "#8a8f98")})
    out.sort(key=lambda x: -x["spent"])
    return out


def month_summary():
    t = today()
    start = t.replace(day=1)
    prev_end = start - dt.timedelta(days=1)
    prev_start = prev_end.replace(day=1)
    # last month up to the same day, for a fair "pace" comparison
    prev_same = _clamp_day(prev_start.year, prev_start.month, t.day)
    this = spending_by_category(start, t)
    prev_pace = spending_by_category(prev_start, prev_same)
    prev_full = spending_by_category(prev_start, prev_end)
    income = income_between(start, t)
    return {"spent": round(sum(c["spent"] for c in this), 2),
            "prev_same_point": round(sum(c["spent"] for c in prev_pace), 2),
            "prev_full": round(sum(c["spent"] for c in prev_full), 2),
            "income": round(income, 2), "categories": this,
            "month_name": t.strftime("%B"), "prev_name": prev_start.strftime("%B")}


def income_between(start, end):
    kinds = kind_map()
    rows = db.q("SELECT category, SUM(amount) AS total FROM transactions WHERE date BETWEEN ? AND ? AND amount > 0 "
                "GROUP BY category", (start.isoformat(), end.isoformat()))
    return sum(r["total"] for r in rows if kinds.get(r["category"]) == "income" and r["category"] != "Refunds")


def daily_spending(days=91):
    kinds = kind_map()
    t = today()
    start = t - dt.timedelta(days=days - 1)
    rows = db.q("SELECT date, category, SUM(amount) AS total FROM transactions WHERE date BETWEEN ? AND ? "
                "GROUP BY date, category", (start.isoformat(), t.isoformat()))
    by_day = defaultdict(float)
    for r in rows:
        if kinds.get(r["category"], "expense") == "expense":
            by_day[r["date"]] += -r["total"]
    out = []
    d = start
    while d <= t:
        out.append({"date": d.isoformat(), "spent": round(max(by_day.get(d.isoformat(), 0), 0), 2)})
        d += dt.timedelta(days=1)
    return out


def top_merchants(start, end, limit=6):
    kinds = kind_map()
    rows = db.q("SELECT payee, description, amount, category FROM transactions WHERE date BETWEEN ? AND ? AND amount < 0",
                (start.isoformat(), end.isoformat()))
    agg = defaultdict(lambda: [0.0, 0])
    for r in rows:
        if kinds.get(r["category"], "expense") != "expense":
            continue
        k = categorize.merchant_key(r["payee"], r["description"]).title()
        agg[k][0] += -r["amount"]
        agg[k][1] += 1
    out = [{"merchant": k, "spent": round(v[0], 2), "count": v[1]} for k, v in agg.items()]
    out.sort(key=lambda x: -x["spent"])
    return out[:limit]


# ---------- income (irregular paychecks) ----------

def income_report():
    t = today()
    pays = db.q("SELECT date, amount, description, payee FROM transactions WHERE category='Paycheck' AND amount > 0 "
                "ORDER BY date DESC")
    months = []
    y, m = t.year, t.month
    for _ in range(12):
        s = dt.date(y, m, 1)
        e = dt.date(y, m, calendar.monthrange(y, m)[1])
        paid = sum(p["amount"] for p in pays if s.isoformat() <= p["date"] <= e.isoformat())
        n = sum(1 for p in pays if s.isoformat() <= p["date"] <= e.isoformat())
        spent = sum(c["spent"] for c in spending_by_category(s, e))
        months.append({"month": s.strftime("%b %Y"), "key": s.isoformat()[:7], "income": round(paid, 2),
                       "paychecks": n, "spent": round(spent, 2)})
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    months.reverse()
    recent = [p for p in pays if p["date"] >= (t - dt.timedelta(days=180)).isoformat()]
    avg_check = sum(p["amount"] for p in recent) / len(recent) if recent else 0
    last = pays[0] if pays else None
    active_months = [x for x in months[-6:] if x["income"] > 0]
    done = {a.isoformat()[:7] for a, _ in full_months(6)} or {months[-1]["key"]}
    whole = [x for x in months if x["key"] in done]
    avg_month = sum(x["income"] for x in whole) / len(whole)
    avg_spend = sum(x["spent"] for x in whole) / len(whole)
    return {"months": months, "avg_paycheck": round(avg_check, 2), "avg_month_6": round(avg_month, 2),
            "avg_spend_5": round(avg_spend, 2),
            "paychecks_6mo": len(recent), "active_months_6": len(active_months),
            "last_paycheck": last, "days_since_last": (t - _d(last["date"])).days if last else None,
            "recent": pays[:10]}


def full_months(limit=6):
    """(first, last) day of each finished month your data really covers, newest first. Months before it starts aren't $0."""
    row = db.q1("SELECT MIN(date) AS d FROM transactions")
    out = []
    if not row or not row["d"]:
        return out
    first = _d(row["d"])
    end = today().replace(day=1) - dt.timedelta(days=1)
    while len(out) < limit:
        start = end.replace(day=1)
        if first > start + dt.timedelta(days=6):  # data starting in the first week still counts as the whole month
            break
        out.append((start, end))
        end = start - dt.timedelta(days=1)
    return out


# ---------- net worth over time ----------

def net_worth_change(since):
    row = db.q1("SELECT COALESCE(SUM(t.amount),0) AS s FROM transactions t JOIN accounts a ON a.id=t.account_id WHERE a.hidden=0 AND t.date >= ?", (since.isoformat(),))
    return round(row["s"], 2)


def net_worth_history(days=180):
    accts = db.q("SELECT id, balance FROM accounts WHERE hidden=0")
    if not accts:
        return []
    ids = [a["id"] for a in accts]
    current = sum(a["balance"] for a in accts)
    t = today()
    start = t - dt.timedelta(days=days)
    marks = "?" * len(ids)
    rows = db.q("SELECT date, SUM(amount) AS total FROM transactions WHERE date > ? AND account_id IN (%s) GROUP BY date"
                % ",".join(marks), [start.isoformat()] + ids)
    by_day = {r["date"]: r["total"] for r in rows}
    out = []
    value = current
    d = t
    while d >= start:
        if d.weekday() == 6 or d == t:  # weekly points + today
            out.append({"date": d.isoformat(), "value": round(value, 2)})
        value -= by_day.get(d.isoformat(), 0)
        d -= dt.timedelta(days=1)
    out.reverse()
    return out


# ---------- subscription hunter ----------

NOT_SUBS = ("Housing", "Groceries", "Food & Drink", "Gas")

def detect_subscriptions(rent_too=False):
    t = today()
    since = (t - dt.timedelta(days=200)).isoformat()
    kinds = kind_map()
    rows = db.q("SELECT date, amount, payee, description, category FROM transactions WHERE amount < 0 AND date >= ? "
                "ORDER BY date", (since,))
    groups = defaultdict(list)
    for r in rows:
        if kinds.get(r["category"], "expense") != "expense" or r["category"] in NOT_SUBS and not (rent_too and r["category"] == "Housing"):
            continue
        groups[categorize.merchant_key(r["payee"], r["description"])].append(r)
    bills = db.q("SELECT name, match, amount FROM bills WHERE active=1")
    found = []
    for key, txs in groups.items():
        if len(txs) < 2:
            continue
        amts = [-x["amount"] for x in txs]
        dates = [_d(x["date"]) for x in txs]
        gaps = [(b - a).days for a, b in zip(dates, dates[1:])]
        monthly = [g for g in gaps if 25 <= g <= 35]
        yearly = [g for g in gaps if 355 <= g <= 375]
        weekly = [g for g in gaps if 6 <= g <= 8]
        cadence = None
        if monthly and len(monthly) >= max(1, len(gaps) - 1):
            cadence = "monthly"
        elif weekly and len(weekly) >= max(2, len(gaps) - 1):
            cadence = "weekly"
        elif yearly:
            cadence = "yearly"
        if not cadence:
            continue
        last, prev = amts[-1], amts[-2]
        if max(amts) > min(amts) * 1.6:  # amounts all over the place -> not a subscription
            continue
        blob = " ".join(("%s %s" % (x["payee"], x["description"])).upper() for x in txs[-3:])
        tracked = any((b["match"] or b["name"]).upper() in blob for b in bills)
        stale = (t - dates[-1]).days > (40 if cadence == "monthly" else 10 if cadence == "weekly" else 380)
        found.append({"merchant": key.title(), "category": txs[-1]["category"], "match": key.split(" ")[0], "cadence": cadence,
                      "amount": round(last, 2), "previous": round(prev, 2),
                      "price_change": round(last - prev, 2) if abs(last - prev) > 0.01 else 0,
                      "last_date": dates[-1].isoformat(), "count": len(txs), "tracked": tracked,
                      "stopped": stale, "yearly_cost": round(last * (12 if cadence == "monthly" else 52 if cadence == "weekly" else 1), 2)})
    found.sort(key=lambda x: (x["tracked"], -x["yearly_cost"]))
    return found

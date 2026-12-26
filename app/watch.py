"""Things that look at your spending and tell you something useful: odd charges, this week's spending money,
this month against last month, prices in hours of work, the week ahead, and a weekly recap."""
import calendar
import datetime as dt
import re
import statistics
from collections import defaultdict

from . import db, insights, categorize, income

# Fixed costs don't count as "spending money" (they're planned)
FIXED = {"Housing", "Bills & Utilities", "Subscriptions", "Phone & Internet", "Fees & Interest", "School"}


def today():
    return insights.today()


def _key(r):
    return categorize.merchant_key(r.get("payee"), r.get("description"))


_NOISE = re.compile(r"\b(POS|PURCHASE|ACH|DEBIT|CARD|RECURRING|CHECKCARD|ONLINE|PAYMT|PMT|STORE|SQ|TST|SP|DD|PP)\b|#\S*|\*|"
                    r"\S*\d\S*|\.COM\b")


def pretty(r):
    """A readable merchant name: 'IN N OUT BURGER 210' -> 'In N Out Burger'."""
    text = (r.get("payee") or r.get("description") or "").upper()
    text = _NOISE.sub(" ", text)
    words = [w for w in re.split(r"[\s,]+", text) if w and w not in ("CA", "USA", "INC", "LLC", "US")][:4]
    return " ".join(words).title() or _key(r).title()


def _expense_rows(since, flexible=False):
    kinds = insights.kind_map()
    rows = db.q("SELECT t.*, a.name AS account_name, a.org AS account_org FROM transactions t LEFT JOIN accounts a "
                "ON a.id=t.account_id WHERE t.amount < 0 AND t.date >= ? ORDER BY t.date, t.created_at", (since,))
    out = []
    for r in rows:
        if kinds.get(r["category"], "expense") != "expense":
            continue
        if flexible and r["category"] in FIXED:
            continue
        out.append(r)
    return out


# ---------------- hours of work ----------------

def wage():
    """Your take-home pay per hour of work, so prices can be shown in hours."""
    o = (db.setting("hourly_override") or "").strip()
    if o:
        try:
            if float(o) > 0:
                return {"rate": round(float(o), 2), "how": "You set this in Settings."}
        except ValueError:
            pass
    srcs = [s for s in db.q("SELECT * FROM income_sources WHERE active=1") if (s.get("hours") or 0) > 0]
    pay = hours = 0.0
    names = []
    for s in srcs:
        pc = income.per_check(s)
        if pc > 0:
            pay += pc
            hours += s["hours"]
            names.append(s["name"])
    if hours > 0:
        return {"rate": round(pay / hours, 2),
                "how": "From %s: what lands in your account per paycheck, divided by the hours it took." % ", ".join(names)}
    return {"rate": 0, "how": "Add how many hours each paycheck takes in Income (or set an hourly amount in Settings)."}


# ---------------- cash stack ----------------

def cash_stack():
    t = today()
    week_start = t - dt.timedelta(days=t.weekday())
    s = insights.safe_to_spend()
    o = (db.setting("cash_week") or "").strip()
    if o:
        allowance = float(o)
        how = "You set this in Settings."
    else:
        # a week's share of what's safe, spread over at least two weeks so month-end doesn't look like a windfall
        allowance = max(0.0, min(s["safe"], s["safe"] * 7 / max(s["days_left"], 14)))
        allowance = float(int(allowance // 5 * 5))
        how = "One week of your Safe to spend."
    spent_rows = _expense_rows(week_start.isoformat(), flexible=True)
    spent = round(sum(-r["amount"] for r in spent_rows), 2)
    left = round(allowance - spent, 2)
    return {"allowance": allowance, "spent": spent, "left": left, "how": how, "week_start": week_start.isoformat(),
            "days_left": 7 - t.weekday(),
            "purchases": [{"date": r["date"], "name": r["payee"] or r["description"], "amount": -r["amount"]}
                          for r in reversed(spent_rows)][:12]}


# ---------------- weird-charge radar ----------------

REASON = {
    "tiny": "Tiny charge from a place you've never used. Card thieves test stolen cards with small charges first.",
    "dupe": "Same place, same amount, within 3 days. Could be a double charge.",
    "new": "First time Backer has seen this merchant.",
    "spike": "Way more than you usually pay here.",
    "raise": "A repeating charge went up.",
    "fee": "A bank or card fee. These can often be waived if you ask.",
}
SEVERITY = {"tiny": 3, "dupe": 3, "spike": 2, "raise": 2, "fee": 2, "new": 1}
FEE_WORDS = ("FOREIGN TRANSACTION", "INTERNATIONAL", "OVERDRAFT", "LATE FEE", "NSF", "SERVICE FEE", "RETURNED ITEM", "INTEREST CHARGE")


def radar(include_reviewed=False):
    t = today()
    since = (t - dt.timedelta(days=45)).isoformat()
    rows = _expense_rows((t - dt.timedelta(days=400)).isoformat())
    reviewed = {r["key"]: r["status"] for r in db.q("SELECT key, status FROM radar")}
    seen = defaultdict(list)
    subs = {s["match"].upper(): s for s in insights.detect_subscriptions()}
    alerts = []
    for r in rows:
        k = _key(r)
        prev = seen[k]
        amt = -r["amount"]
        if r["date"] >= since:
            kinds = []
            blob = ("%s %s" % (r["payee"], r["description"])).upper()
            if any(w in blob for w in FEE_WORDS):
                kinds.append("fee")
            if amt < 2.0 and not prev:
                kinds.append("tiny")
            dup = [p for p in prev if abs(p["amount"] - r["amount"]) < 0.005 and
                   0 <= (dt.date.fromisoformat(r["date"]) - dt.date.fromisoformat(p["date"])).days <= 3]
            if dup and k.split(" ")[0] not in subs and r["category"] not in FIXED:
                kinds.append("dupe")
            if not prev and amt >= 2.0 and not str(r["id"]).startswith("man:") and r["date"] >= (t - dt.timedelta(days=14)).isoformat():
                kinds.append("new")
            if len(prev) >= 3:
                med = statistics.median([-p["amount"] for p in prev])
                if amt > med * 3 and amt - med > 25:
                    kinds.append("spike")
            sub = subs.get(k.split(" ")[0])
            if sub and sub["price_change"] > 0 and r["date"] == sub["last_date"]:
                kinds.append("raise")
            if "fee" in kinds:
                kinds = ["fee"]
            kinds.sort(key=lambda x: -SEVERITY[x])
            for kind in kinds[:1]:
                key = "%s:%s" % (kind, r["id"])
                st = reviewed.get(key)
                if st == "ok" and not include_reviewed:
                    continue
                alerts.append({"key": key, "kind": kind, "severity": SEVERITY[kind], "reason": REASON[kind],
                               "status": st or "new", "tx": r, "merchant": pretty(r), "amount": round(amt, 2),
                               "usual": round(statistics.median([-p["amount"] for p in prev]), 2) if prev else None,
                               "previous": sub["previous"] if kind == "raise" and sub else None,
                               "draft": dispute_draft(r, kind)})
        prev.append(r)
    alerts.sort(key=lambda a: a["tx"]["date"], reverse=True)
    alerts.sort(key=lambda a: (a["status"] != "new", -a["severity"]))
    return {"alerts": alerts, "new": sum(1 for a in alerts if a["status"] == "new" and a["severity"] >= 2 and a["kind"] != "raise"),
            "watching": len(rows)}


def mark_radar(key, status):
    if status not in ("ok", "dispute", "new"):
        raise ValueError("Bad status")
    if status == "new":
        db.run("DELETE FROM radar WHERE key=?", (key,))
    else:
        db.run("INSERT INTO radar(key, status) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET status=excluded.status, "
               "updated_at=CURRENT_TIMESTAMP", (key, status))
    return {"ok": True}


def dispute_draft(r, kind):
    name = db.setting("your_name", "") or "[your name]"
    acct = r.get("account_name") or "my"
    amt = "$%.2f" % -r["amount"]
    when = dt.date.fromisoformat(r["date"]).strftime("%B %d, %Y").replace(" 0", " ")
    what = r.get("description") or r.get("payee") or ""
    if kind == "fee":
        return ("Hi,\n\nI was charged a %s fee on %s (\"%s\"). I've been a customer in good standing and I'd like to ask "
                "you to waive it as a courtesy. Could you reverse it?\n\nThanks,\n%s" % (amt, when, what, name))
    reason = {
        "tiny": "I don't recognize this charge and didn't authorize it. I'm worried my card details were stolen, so please also "
                "block this card and send a new one.",
        "dupe": "I was charged twice for the same purchase. I only made one purchase, so please refund the duplicate.",
        "spike": "This amount is much higher than what I agreed to pay. Please review it and refund the difference.",
        "raise": "This recurring charge went up without notice I agreed to. Please refund the difference or cancel the service.",
        "new": "I don't recognize this charge and didn't authorize it.",
    }[kind]
    return ("Hi,\n\nI'm disputing a charge on my %s account.\n\n  Date: %s\n  Shown as: %s\n  Amount: %s\n\n%s\n\n"
            "Please let me know if you need anything else from me.\n\nThanks,\n%s" % (acct, when, what, amt, reason, name))


# ---------------- ghost race ----------------

def _daily_spend(start, end):
    kinds = insights.kind_map()
    rows = db.q("SELECT date, category, SUM(amount) AS total FROM transactions WHERE amount < 0 AND date BETWEEN ? AND ? "
                "GROUP BY date, category", (start.isoformat(), end.isoformat()))
    by = defaultdict(float)
    for r in rows:
        if kinds.get(r["category"], "expense") == "expense":
            by[r["date"]] += -r["total"]
    return by


def _cumulative(year, month, upto=None):
    days = calendar.monthrange(year, month)[1]
    st = dt.date(year, month, 1)
    by = _daily_spend(st, dt.date(year, month, days))
    out, run = [], 0.0
    for d in range(1, (upto or days) + 1):
        run += by.get(dt.date(year, month, d).isoformat(), 0)
        out.append(round(run, 2))
    return out


def ghost():
    t = today()
    you = _cumulative(t.year, t.month, t.day)
    p = t.replace(day=1) - dt.timedelta(days=1)
    last = _cumulative(p.year, p.month)
    # personal best: cheapest of the last 6 full months
    best, best_name = None, ""
    y, m = p.year, p.month
    for _ in range(6):
        c = _cumulative(y, m)
        if c and c[-1] > 0 and (best is None or c[-1] < best[-1]):
            best, best_name = c, dt.date(y, m, 1).strftime("%B")
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    day = t.day
    g_now = last[min(day, len(last)) - 1] if last else 0
    you_now = you[-1] if you else 0
    return {"day": day, "days_in_month": calendar.monthrange(t.year, t.month)[1], "you": you, "ghost": last,
            "ghost_name": p.strftime("%B"), "best": best or [], "best_name": best_name,
            "lead": round(g_now - you_now, 2), "you_now": you_now, "ghost_now": g_now,
            "ghost_final": last[-1] if last else 0}


# ---------------- money weather ----------------

ICON = {"sunny": "☀️", "partly": "⛅", "cloudy": "☁️", "rain": "🌧️", "storm": "⛈️"}


def weather():
    from . import plan
    t = today()
    s = insights.safe_to_spend()
    flex = _expense_rows((t - dt.timedelta(days=30)).isoformat(), flexible=True)
    avg = sum(-r["amount"] for r in flex) / 30.0
    try:
        f = plan.forecast(14)
    except Exception:
        f = None
    end = t + dt.timedelta(days=6)
    bills = [b for b in insights.bills_calendar(t, end) + insights.likely_bills(t, end) if b["status"] != "paid"]
    pays = income.expected_paychecks(t, end)
    days = []
    for i in range(7):
        d = t + dt.timedelta(days=i)
        di = d.isoformat()
        b = [x for x in bills if x["due"] == di]
        p = [x for x in pays if x["date"] == di]
        bal = None
        if f:
            pt = next((x for x in f["points"] if x["date"] == di), None)
            bal = pt["balance"] if pt else None
        btotal = sum(x["amount"] for x in b)
        if bal is not None and bal < 0:
            cond = "storm"
        elif b and btotal > max(s["per_day"] * 3, 30):
            cond = "storm"
        elif b:
            cond = "rain"
        elif p:
            cond = "sunny"
        elif bal is not None and f and bal < (f.get("cushion") or 0):
            cond = "cloudy"
        else:
            cond = "partly" if s["per_day"] < avg * 0.8 else "sunny"
        days.append({"date": di, "day": "Today" if i == 0 else d.strftime("%a"), "cond": cond, "icon": ICON[cond],
                     "bills": [{"name": x["name"], "amount": x["amount"]} for x in b],
                     "pay": [{"name": x["source"], "amount": x["amount"]} for x in p], "balance": bal})
    # today's headline
    if s["safe"] < 0 or (f and f.get("first_negative") and f["first_negative"] <= end.isoformat()):
        cond = "storm"
        head = "Stormy. You're short on safe money, so hold off on extras."
    elif s["per_day"] >= avg:
        cond = "sunny"
        head = "Sunny. $%.0f is safe to spend today." % s["per_day"]
    elif s["per_day"] >= avg * 0.6:
        cond = "partly"
        head = "Partly cloudy. $%.0f safe today, a bit under your usual $%.0f." % (s["per_day"], avg)
    else:
        cond = "cloudy"
        head = "Cloudy. Only $%.0f safe today; you usually spend $%.0f." % (s["per_day"], avg)
    ahead = []
    for d in days[1:]:
        if d["cond"] == "storm" and d["bills"]:
            ahead.append("Due %s: %s." % (d["day"], " + ".join(x["name"] for x in d["bills"])))
        elif d["pay"]:
            ahead.append("Payday %s: %s." % (d["day"], d["pay"][0]["name"]))
    line = head + (" " + " ".join(ahead[:2]) if ahead else "")
    return {"cond": cond, "icon": ICON[cond], "headline": head, "line": line, "days": days,
            "per_day": s["per_day"], "usual": round(avg, 2)}


# ---------------- weekly recap ----------------

def recap(offset=1):
    """offset=1: last full week (Mon-Sun). offset=0: this week so far."""
    t = today()
    start = t - dt.timedelta(days=t.weekday()) - dt.timedelta(days=7 * offset)
    end = min(start + dt.timedelta(days=6), t)
    pstart, pend = start - dt.timedelta(days=7), start - dt.timedelta(days=1)
    cats = insights.spending_by_category(start, end)
    prev = insights.spending_by_category(pstart, pend)
    spent = sum(c["spent"] for c in cats)
    prev_spent = sum(c["spent"] for c in prev)
    inc = insights.income_between(start, end)
    rows = [r for r in _expense_rows(start.isoformat()) if r["date"] <= end.isoformat()]
    biggest = max(rows, key=lambda r: -r["amount"]) if rows else None
    w = wage()["rate"]
    lines = []
    diff = spent - prev_spent
    if prev_spent:
        lines.append("You spent $%.0f, %s than the week before ($%.0f)." % (spent, "more" if diff > 0 else "less", prev_spent))
    else:
        lines.append("You spent $%.0f." % spent)
    if cats:
        lines.append("Most of it went to %s ($%.0f)." % (cats[0]["category"], cats[0]["spent"]))
    if biggest:
        lines.append("Biggest buy: %s, $%.0f%s." % (biggest["payee"] or biggest["description"], -biggest["amount"],
                                                   (" (%.1f hrs of work)" % (-biggest["amount"] / w)) if w else ""))
    if inc:
        lines.append("$%.0f came in." % inc)
    return {"start": start.isoformat(), "end": end.isoformat(), "spent": round(spent, 2), "prev": round(prev_spent, 2),
            "income": round(inc, 2), "categories": cats[:5], "biggest": biggest,
            "lines": lines,
            "hours": round(spent / w, 1) if w else None}

"""Looking back: where a month's money came from and went, balances over the last year, and the notes on the back of each card."""
import calendar
import datetime as dt
from collections import defaultdict

from . import db, insights


def _nth(d):
    n = d.day
    suf = "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return "%s the %d%s" % (d.strftime("%A"), n, suf)


def today():
    return insights.today()


def _month_bounds(month):
    y, m = int(month[:4]), int(month[5:7])
    return dt.date(y, m, 1), dt.date(y, m, calendar.monthrange(y, m)[1])


# ---------------- card backs ----------------

def card_backs():
    """Per account: this month's money out (or in), a 30-day balance trend, last 3 transactions."""
    t = today()
    start = t.replace(day=1).isoformat()
    since = (t - dt.timedelta(days=30)).isoformat()
    kinds = insights.kind_map()
    out = {}
    for a in insights.accounts():
        rows = db.q("SELECT date, amount, category, payee, description FROM transactions WHERE account_id=? AND date >= ? "
                    "ORDER BY date", (a["id"], since))
        spent = sum(-r["amount"] for r in rows if r["date"] >= start and r["amount"] < 0
                    and kinds.get(r["category"], "expense") == "expense")
        # walk back from today's balance to draw the last 30 days
        by_day = defaultdict(float)
        for r in rows:
            by_day[r["date"]] += r["amount"]
        bal = a["balance"]
        series = []
        for i in range(0, 31):
            d = (t - dt.timedelta(days=i)).isoformat()
            series.append(round(bal, 2))
            bal -= by_day.get(d, 0)
        series.reverse()
        recent = db.q("SELECT date, amount, payee, description FROM transactions WHERE account_id=? "
                      "ORDER BY date DESC, created_at DESC LIMIT 3", (a["id"],))
        out[a["id"]] = {"spent": round(spent, 2), "count": sum(1 for r in rows if r["date"] >= start),
                        "series": series, "recent": recent}
    return out


# ---------------- money flow map ----------------

def flow(month=None):
    """Where the month's money came from and where it went: income -> you -> categories (+ saved / from savings)."""
    month = month or today().strftime("%Y-%m")
    start, end = _month_bounds(month)
    end = min(end, today())
    kinds = insights.kind_map()
    rows = db.q("SELECT category, SUM(amount) AS total FROM transactions WHERE date BETWEEN ? AND ? GROUP BY category",
                (start.isoformat(), end.isoformat()))
    colors = {c["name"]: c["color"] for c in db.q("SELECT name, color FROM categories")}
    sources, uses = [], []
    for r in rows:
        k = kinds.get(r["category"], "expense")
        if k == "income" and r["total"] > 0:
            sources.append({"name": r["category"], "amount": round(r["total"], 2), "color": colors.get(r["category"], "#3BE0A0")})
        elif k == "expense" and r["total"] < 0:
            uses.append({"name": r["category"], "amount": round(-r["total"], 2), "color": colors.get(r["category"], "#7AACFF")})
    uses.sort(key=lambda x: -x["amount"])
    if len(uses) > 8:
        rest = uses[8:]
        uses = uses[:8] + [{"name": "Everything else", "amount": round(sum(x["amount"] for x in rest), 2), "color": "#5D6E8F"}]
    sources.sort(key=lambda x: -x["amount"])
    tin, tout = sum(s["amount"] for s in sources), sum(u["amount"] for u in uses)
    if tin > tout:
        uses.append({"name": "Left over", "amount": round(tin - tout, 2), "color": "#3BE0A0", "saved": True})
    elif tout > tin:
        sources.append({"name": "From what you had", "amount": round(tout - tin, 2), "color": "#8494B3", "cushion": True})
    months = [r["m"] for r in db.q("SELECT DISTINCT substr(date,1,7) AS m FROM transactions ORDER BY m DESC LIMIT 12")]
    return {"month": month, "label": start.strftime("%B %Y"), "sources": sources, "uses": uses,
            "income": round(tin, 2), "spent": round(tout, 2), "months": months}


# ---------------- time machine ----------------

def timemachine(days=365):
    """Every account's balance on every day of the last year, rebuilt backwards from today's balance."""
    t = today()
    start = t - dt.timedelta(days=days)
    accts = insights.accounts()
    dates = [(start + dt.timedelta(days=i)).isoformat() for i in range(days + 1)]
    series = {}
    for a in accts:
        by_day = defaultdict(float)
        for r in db.q("SELECT date, SUM(amount) AS s FROM transactions WHERE account_id=? AND date > ? GROUP BY date",
                      (a["id"], start.isoformat())):
            by_day[r["date"]] += r["s"]
        bal = a["balance"]
        vals = []
        for d in reversed(dates):
            vals.append(round(bal, 2))
            bal -= by_day.get(d, 0)
        vals.reverse()
        series[a["id"]] = vals
    cash = [round(sum(series[a["id"]][i] for a in accts if a["kind"] == "cash"), 2) for i in range(len(dates))]
    net = [round(sum(series[a["id"]][i] for a in accts), 2) for i in range(len(dates))]
    events = []
    for r in db.q("SELECT date, amount, payee, description, category FROM transactions WHERE date > ? AND ABS(amount) >= 100 "
                  "AND category != 'Transfer' ORDER BY ABS(amount) DESC LIMIT 40", (start.isoformat(),)):
        events.append({"date": r["date"], "amount": r["amount"], "name": r["payee"] or r["description"], "category": r["category"]})
    return {"dates": dates, "accounts": [{"id": a["id"], "name": a["name"], "org": a["org"], "kind": a["kind"],
                                          "card": a.get("card", "")} for a in accts],
            "series": series, "cash": cash, "net": net, "events": events}



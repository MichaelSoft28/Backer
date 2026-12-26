"""Ready-made actions: Backer prepares the move (a dispute letter, a cancel link, a payment reminder, a bill to turn off)
and you approve it. Nothing happens to your bank without you."""
import datetime as dt

from . import db, insights, watch

CANCEL = {
    "SPOTIFY": "https://www.spotify.com/account/subscription/",
    "YOUTUBE": "https://www.youtube.com/paid_memberships",
    "NETFLIX": "https://www.netflix.com/cancelplan",
}


def _status():
    t = dt.date.today().isoformat()
    out = {}
    for r in db.q("SELECT * FROM actions"):
        if r["status"] == "snoozed" and r["until"] and r["until"] <= t:
            continue
        out[r["key"]] = r["status"]
    return out


def _cancel_link(name):
    up = (name or "").upper()
    for k, url in CANCEL.items():
        if k in up:
            return url
    return ""


def build():
    t = insights.today()
    st = _status()
    out = []

    def add(key, kind, title, detail, **kw):
        if key in st:
            return
        out.append({"key": key, "kind": kind, "title": title, "detail": detail, **kw})

    # weird charges
    for a in watch.radar()["alerts"]:
        if a["status"] != "new" or a["severity"] < 2 or a["kind"] == "raise":
            continue
        tx = a["tx"]
        pp = "PAYPAL" in ("%s %s" % (tx.get("account_name"), tx.get("account_org"))).upper()
        title = ("Ask them to waive a $%.2f fee" % a["amount"]) if a["kind"] == "fee" else ("Check $%.2f from %s" % (a["amount"], a["merchant"]))
        add("radar:" + a["key"], "dispute", title, a["reason"],
            amount=-a["amount"], draft=a["draft"], radar_key=a["key"],
            link="https://www.paypal.com/disputes/" if pp else "",
            link_label="Open PayPal Resolution Center" if pp else "", prio=10 + a["severity"])
    # bills due in the next 3 days
    s = insights.safe_to_spend()
    for b in s["upcoming"]:
        due = dt.date.fromisoformat(b["due"])
        if 0 <= (due - t).days <= 3:
            add("bill:%s:%s" % (b["name"], b["due"]), "bill", "%s is due %s" % (b["name"], "today" if due == t else due.strftime("%A")),
                "$%.2f. You have $%.2f in cash." % (b["amount"], s["cash"]), amount=-b["amount"], prio=8)
    # credit owed
    for a in insights.accounts():
        if a["kind"] == "credit" and a["balance"] < -1:
            ym = t.strftime("%Y-%m")
            add("credit:%s:%s" % (a["id"], ym), "pay", "Pay down %s" % a["name"],
                "You owe $%.2f. Paying it before the statement due date keeps interest off. Payoff plan has the exact amount."
                % -a["balance"], amount=a["balance"], link="#/payoff", link_label="See the payoff plan", prio=6)
    # subscriptions: price raises, stopped ones, new ones
    for sub in insights.detect_subscriptions():
        if sub["price_change"] > 0 and not sub["stopped"] and sub["category"] == "Subscriptions":
            link = _cancel_link(sub["merchant"])
            add("subraise:%s:%s" % (sub["match"], sub["last_date"]), "subscription",
                "%s went up $%.2f" % (sub["merchant"], sub["price_change"]),
                "Now $%.2f (was $%.2f). That's $%.0f a year. Keep it or cancel?" % (sub["amount"], sub["previous"], sub["yearly_cost"]),
                link=link, link_label="Open the cancel page" if link else "", prio=6)
        if not sub["tracked"] and not sub["stopped"]:
            add("subtrack:%s" % sub["match"], "track", "Track %s as a bill?" % sub["merchant"],
                "It charges about $%.2f %s. Tracking it keeps Safe to spend honest." % (sub["amount"], sub["cadence"]),
                do="track_sub", payload={"name": sub["merchant"], "amount": sub["amount"], "match": sub["match"],
                                          "cadence": sub["cadence"]}, prio=4)
    subs = {x["match"].upper(): x for x in insights.detect_subscriptions()}
    for b in db.q("SELECT * FROM bills WHERE active=1 AND category='Subscriptions'"):
        sub = subs.get((b["match"] or "").upper().split(" ")[0])
        if sub and sub["stopped"]:
            add("billoff:%d" % b["id"], "billoff", "%s stopped charging you" % b["name"],
                "No charge since %s. Turn the bill off so it stops counting against Safe to spend?" % sub["last_date"],
                do="bill_off", payload={"id": b["id"]}, prio=4)
    # wishlist price hits
    for w in db.q("SELECT * FROM wishlist WHERE status='waiting' AND target > 0 AND price_now > 0 AND price_now <= target"):
        add("deal:%d:%s" % (w["id"], w["price_now"]), "deal", "%s hit your price" % w["name"],
            "Now $%.2f (target $%.2f, was $%.2f)." % (w["price_now"], w["target"], w["price"]),
            link=w["link"], link_label="Open the deal" if w["link"] else "", prio=7)
    # Roth IRA
    try:
        from . import retire
        r = retire.summary()
        for y in r["years"]:
            if y["open"] and y["over_earned"] > 0:
                add("rothover:%d:%.0f" % (y["year"], y["contributed"]), "dispute", "Roth %d: more in than you earned" % y["year"],
                    "You've put in $%.0f but Backer only sees $%.0f of paychecks. A Roth can't hold more than you earned from work "
                    "that year; if that's right, ask Fidelity to remove the extra before the tax deadline." % (y["contributed"], y["earned"]),
                    link="#/roth", link_label="Open Roth IRA", prio=9)
        ly = r["last_year"]
        if r["accounts"] and r["prior_open"] and ly and ly["room"] >= 25:
            add("rothprior:%d" % ly["year"], "deal", "Still time for your %d Roth" % ly["year"],
                "You can add up to $%.0f more for %d until April 15. Tell Fidelity it's a prior-year contribution." % (ly["room"], ly["year"]),
                link="#/roth", link_label="Open Roth IRA", prio=5)
        for tx in r["suggestions"][:2]:
            add("rothsugact:%s" % tx["id"], "track", "Was $%.2f to Fidelity a Roth contribution?" % -tx["amount"],
                "%s on %s. Count it so Backer can track your room for the year." % (tx["description"], tx["date"]),
                link="#/roth", link_label="Sort it out", prio=3)
    except Exception:
        pass
    n = db.q1("SELECT COUNT(*) AS n FROM transactions WHERE category='Uncategorized'")["n"]
    if n:
        add("uncat:%s:%d" % (t.isoformat(), n), "categorize", "Categorize %d transaction%s" % (n, "" if n == 1 else "s"),
            "So your budgets and charts are right.", link="#/transactions?cat=Uncategorized", link_label="Open them", prio=1)
    out.sort(key=lambda a: -a.get("prio", 0))
    return {"actions": out, "count": len(out)}


def resolve(body):
    key = body.get("key") or ""
    status = body.get("status")
    if status not in ("done", "dismissed", "snoozed"):
        raise ValueError("Bad status")
    do = body.get("do")
    p = body.get("payload") or {}
    if status == "done" and do == "bill_off":
        db.run("UPDATE bills SET active=0 WHERE id=?", (p.get("id"),))
    elif status == "done" and do == "track_sub":
        db.run("INSERT INTO bills(name, amount, cadence, due_day, match, category) VALUES (?,?,?,0,?, 'Subscriptions')",
               (p.get("name"), float(p.get("amount") or 0), p.get("cadence") or "monthly", (p.get("match") or "").upper()))
    if body.get("radar_key"):
        watch.mark_radar(body["radar_key"], "dispute" if status == "done" else "ok")
    until = (insights.today() + dt.timedelta(days=3)).isoformat() if status == "snoozed" else ""
    db.run("INSERT INTO actions(key, status, until) VALUES (?,?,?) ON CONFLICT(key) DO UPDATE SET status=excluded.status, "
           "until=excluded.until, updated_at=CURRENT_TIMESTAMP", (key, status, until))
    return {"ok": True}

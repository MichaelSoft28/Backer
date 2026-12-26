"""Sample data: a made-up person with made-up shops, so anyone can look around Backer without a bank.

It runs as its own Backer, on its own port, in a throwaway folder that is wiped at every start. It never reads or
writes your real data folder.
"""
import datetime as dt
import os
import random
import shutil
import tempfile

PORT = "5758"
FOLDER = os.path.join(tempfile.gettempdir(), "backer-sample-data")


def prepare():
    """Point Backer at an empty throwaway folder. Must run before the rest of Backer is imported."""
    shutil.rmtree(FOLDER, ignore_errors=True)
    os.makedirs(FOLDER, exist_ok=True)
    os.environ["BACKER_DATA_DIR"] = FOLDER
    os.environ["BACKER_PORT"] = PORT
    os.environ["BACKER_DEMO"] = "1"


def on():
    return os.environ.get("BACKER_DEMO") == "1"


def _months_back(day, n):
    y, m = day.year, day.month - n
    while m < 1:
        y, m = y - 1, m + 12
    return y, m


SHOPS = [  # name, category, low, high, chance on a weekday, chance on a weekend
    ("Corner Market", "Groceries", 18, 74, .20, .34),
    ("Luna Cafe", "Food & Drink", 4, 9, .34, .20),
    ("Noodle House", "Food & Drink", 13, 27, .13, .22),
    ("Taco Stand", "Food & Drink", 9, 17, .12, .16),
    ("Eastside Fuel", "Gas", 31, 48, .10, .10),
    ("City Transit", "Transportation", 2.5, 5, .10, .02),
    ("Oak & Thread", "Shopping", 22, 95, .03, .10),
    ("Pixel Games", "Gaming & Tech", 10, 60, .02, .05),
    ("Parkview Cinema", "Entertainment", 14, 32, .01, .09),
    ("Greenleaf Pharmacy", "Health", 8, 30, .03, .03),
]
BILLS = [  # name, category, amount, day
    ("Maple Street Apartments", "Housing", 1150.00, 1),
    ("Brightline Electric", "Bills & Utilities", 64.20, 12),
    ("Hometown Internet", "Phone & Internet", 55.00, 18),
    ("Pocket Mobile", "Phone & Internet", 35.00, 22),
    ("StreamBox", "Subscriptions", 15.49, 7),
    ("Tunewave", "Subscriptions", 11.99, 15),
    ("Iron Room Gym", "Health", 29.00, 3),
]


def seed():
    from . import db, insights
    r = random.Random(20)
    t = insights.today()
    db.get()
    accounts = [("chk", "Everyday Checking", "Harbor Credit Union", "cash"), ("sav", "Savings", "Harbor Credit Union", "savings"),
                ("card", "Rewards Card", "Northwind Bank", "credit"), ("inv", "Brokerage", "Summit Investing", "investment"),
                ("roth", "Roth IRA", "Summit Investing", "retirement")]
    for a in accounts:
        db.run("INSERT INTO accounts(id, name, org, kind, source, balance, balance_date) VALUES (?,?,?,?, 'manual', 0, ?)", a + (t.isoformat(),))
    rows, n = [], [0]

    def tx(acct, day, amount, name, cat, link=""):
        if day > t:
            return
        n[0] += 1
        rows.append(("demo:%d" % n[0], acct, day.isoformat(), round(amount, 2), name, name, cat, link))

    first = dt.date(*_months_back(t, 8), 1)
    payday = t - dt.timedelta(days=4)
    while payday > first:
        tx("chk", payday, 1420 + r.choice((0, 0, 35, 60)), "Riverside Clinic Payroll", "Paycheck")
        payday -= dt.timedelta(days=14)
    for back in range(8, -1, -1):
        y, m = _months_back(t, back)
        for name, cat, amount, day in BILLS:
            if name == "StreamBox" and back < 2:
                amount = 17.99  # a price raise for Backer to notice
            tx("chk", dt.date(y, m, day), -amount, name, cat)
        save, pay = "s%d" % back, "p%d" % back
        tx("chk", dt.date(y, m, 5), -150, "Transfer to Savings", "Transfer", save)
        tx("sav", dt.date(y, m, 5), 150, "Transfer from Checking", "Transfer", save)
        if back < 8:
            tx("chk", dt.date(y, m, 20), -260, "Rewards Card Payment", "Transfer", pay)
            tx("card", dt.date(y, m, 20), 260, "Payment Received", "Transfer", pay)
    d = first
    while d <= t:
        for name, cat, lo, hi, week, weekend in SHOPS:
            if r.random() < (weekend if d.weekday() >= 5 else week):
                tx("card" if r.random() < .42 else "chk", d, -r.uniform(lo, hi), name, cat)
        d += dt.timedelta(days=1)
    tx("card", t - dt.timedelta(days=47), -249.99, "Lakeside Electronics", "Gaming & Tech")
    tx("chk", t - dt.timedelta(days=40), 38.50, "Oak & Thread Refund", "Refunds")
    for _ in range(2):  # the same charge twice in one day, for Weird charges to find
        tx("card", t - dt.timedelta(days=3), -23.75, "Noodle House", "Food & Drink")
    db.run_many("INSERT INTO transactions(id, account_id, date, amount, description, payee, category, transfer_id, source) "
                "VALUES (?,?,?,?,?,?,?,?, 'manual')", rows)
    for a, balance in (("chk", 2864.36), ("sav", 2650.00), ("card", -412.18), ("inv", 1932.40), ("roth", 1510.75)):
        db.run("UPDATE accounts SET balance=? WHERE id=?", (balance, a))
    for name, cat, amount, day in BILLS:
        if name != "Tunewave":  # left out so Backer can suggest tracking it
            db.run("INSERT INTO bills(name, amount, cadence, due_day, match, category) VALUES (?,?, 'monthly', ?,?,?)", (name, amount, day, name.upper(), cat))
    db.run("INSERT INTO income_sources(name, kind, schedule, amount, anchor_date, match, hours) VALUES ('Riverside Clinic', 'job', 'biweekly', 0, ?, 'RIVERSIDE CLINIC', 72)",
           ((t - dt.timedelta(days=4)).isoformat(),))
    start = "%04d-%02d" % _months_back(t, 2)
    for cat, amount in (("Groceries", 400), ("Food & Drink", 290), ("Shopping", 150), ("Gas", 130)):
        db.run("INSERT INTO budgets(category, amount, start_month) VALUES (?,?,?)", (cat, amount, start))
    db.run("INSERT INTO goals(name, emoji, target, saved, target_date, held) VALUES ('Emergency fund', '🛟', 4000, 2650, ?, 'elsewhere')", ((t + dt.timedelta(days=240)).isoformat(),))
    db.run("INSERT INTO goals(name, emoji, target, saved, target_date, held) VALUES ('Weekend trip', '✈️', 600, 180, ?, 'cash')", ((t + dt.timedelta(days=75)).isoformat(),))
    stamp = (dt.datetime.now() - dt.timedelta(hours=60)).strftime("%Y-%m-%d %H:%M:%S")
    db.run("INSERT INTO wishlist(name, price, added_at) VALUES ('Headphones', 129, ?)", (stamp,))
    db.run("INSERT INTO holdings(account_id, symbol, asset, name, quantity, cost_basis, market_value, source, external_id) VALUES ('inv', 'DEMO1', 'fund', 'Total Market Fund (sample)', 10, 1650, 1932.40, 'simplefin', 'd1')")
    db.run("INSERT INTO holdings(account_id, symbol, asset, name, quantity, cost_basis, market_value, source, external_id) VALUES ('roth', 'DEMO2', 'fund', 'Target 2065 Fund (sample)', 8, 1400, 1510.75, 'simplefin', 'd2')")
    db.run("INSERT INTO contributions(account_id, date, amount, tax_year) VALUES ('roth', ?, 1400, ?)", ((t - dt.timedelta(days=90)).isoformat(), (t - dt.timedelta(days=90)).year))
    for k, v in (("cushion", "100"), ("birth_year", str(t.year - 27)), ("weather_notify", "0"), ("your_name", "Sam"),
                 ("payoff", '{"apr": "24.99", "monthly_payment": "260", "payment_day": "20"}')):
        db.set_setting(k, v)


NOTHING_REAL = {"/api/simplefin/connect", "/api/simplefin/sync", "/api/system/use-data", "/api/system/shortcut",
                "/api/system/backup", "/api/phone/code", "/api/ai/ask", "/api/ai/categorize", "/api/ai/receipt", "/api/ai/report", "/api/ai/statement",
                "/api/invest/lookup", "/api/demo/open"}


def refuse(path):
    """Sample mode is for looking around: no bank link, no phone access, no AI, nothing that leaves this folder."""
    if on() and path in NOTHING_REAL:
        raise ValueError("This is the sample-data copy, so that part is turned off. It works in the real Backer.")


def main():
    import socket
    import webbrowser
    with socket.socket() as s:
        s.settimeout(1)
        if s.connect_ex(("127.0.0.1", int(PORT))) == 0:
            webbrowser.open("http://127.0.0.1:" + PORT)
            return
    prepare()
    from . import server
    seed()
    server.main()


if __name__ == "__main__":
    main()

"""Every test runs on a throwaway folder with made-up data. Nothing here can touch your real Backer."""
import datetime as dt
import os
import sys
import tempfile
import unittest

os.environ["BACKER_DATA_DIR"] = tempfile.mkdtemp(prefix="backer-test-")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import db, insights, secure  # noqa: E402

if os.name != "nt":  # Windows locks secrets with DPAPI; tests on other systems use a stand-in
    secure._dpapi = lambda data, encrypt: bytes(b ^ 0x5A for b in data)

TODAY = dt.date(2026, 6, 15)


class Case(unittest.TestCase):
    def setUp(self):
        db.close()
        for f in os.listdir(db.DATA_DIR):
            if f.startswith("backer.db"):
                os.remove(os.path.join(db.DATA_DIR, f))
        db.get()
        insights.today = lambda: TODAY

    def account(self, id="chk", kind="cash", balance=1000.0, **extra):
        db.run("INSERT INTO accounts(id, name, kind, source, balance) VALUES (?,?,?,?,?)", (id, extra.pop("name", id), kind, extra.pop("source", "manual"), balance))
        for k, v in extra.items():
            db.run("UPDATE accounts SET %s=? WHERE id=?" % k, (v, id))

    def tx(self, id, date, amount, desc, category="Uncategorized", account="chk"):
        db.run("INSERT INTO transactions(id, account_id, date, amount, description, payee, category) VALUES (?,?,?,?,?,?,?)",
               (id, account, date, amount, desc, desc, category))

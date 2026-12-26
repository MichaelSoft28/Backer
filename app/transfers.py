"""Transfer matching: money that leaves one of your accounts and lands in another
(checking -> PayPal Credit payment, PayPal -> bank) isn't spending or income.
Find the two halves, link them, and label both "Transfer"."""
import datetime as dt
import uuid

from . import db


def match_transfers(window_days=4):
    rows = db.q("SELECT id, account_id, date, amount, category, category_locked, transfer_id FROM transactions "
                "WHERE (transfer_id IS NULL OR transfer_id='') ORDER BY date")
    outs = [r for r in rows if r["amount"] < 0]
    ins = [r for r in rows if r["amount"] > 0]
    by_amount = {}
    for r in ins:
        by_amount.setdefault(round(r["amount"], 2), []).append(r)
    used = set()
    pairs = 0
    for o in outs:
        cands = by_amount.get(round(-o["amount"], 2), [])
        od = dt.date.fromisoformat(o["date"])
        best = None
        for c in cands:
            if c["id"] in used or c["account_id"] == o["account_id"]:
                continue
            gap = abs((dt.date.fromisoformat(c["date"]) - od).days)
            if gap > window_days:
                continue
            # skip obvious real income (a paycheck that happens to equal a purchase)
            if c["category"] == "Paycheck" and c["category_locked"]:
                continue
            if best is None or gap < best[0]:
                best = (gap, c)
        if not best:
            continue
        c = best[1]
        # Only link when at least one side already looks like a transfer, or neither looks like
        # real spending/income (keeps a $20 lunch from pairing with a $20 Venmo you received)
        looks = {o["category"], c["category"]}
        if "Transfer" not in looks and not looks <= {"Uncategorized", "Other Income", "Refunds"}:
            continue
        used.add(c["id"])
        tid = uuid.uuid4().hex[:12]
        for r in (o, c):
            if r["category_locked"] and r["category"] != "Transfer":
                db.run("UPDATE transactions SET transfer_id=? WHERE id=?", (tid, r["id"]))
            else:
                db.run("UPDATE transactions SET transfer_id=?, category='Transfer' WHERE id=?", (tid, r["id"]))
        pairs += 1
    return pairs


def unlink(transfer_id):
    db.run("UPDATE transactions SET transfer_id='' WHERE transfer_id=?", (transfer_id,))


def pairs(limit=50):
    rows = db.q("SELECT t.*, a.name AS account_name FROM transactions t LEFT JOIN accounts a ON a.id=t.account_id "
                "WHERE t.transfer_id != '' ORDER BY t.date DESC")
    grouped = {}
    for r in rows:
        grouped.setdefault(r["transfer_id"], []).append(r)
    out = []
    for tid, rs in grouped.items():
        if len(rs) != 2:
            continue
        frm = [r for r in rs if r["amount"] < 0][0]
        to = [r for r in rs if r["amount"] > 0][0]
        out.append({"transfer_id": tid, "date": frm["date"], "amount": -frm["amount"],
                    "from": frm["account_name"], "to": to["account_name"],
                    "from_desc": frm["description"], "to_desc": to["description"]})
    out.sort(key=lambda x: x["date"], reverse=True)
    return out[:limit]

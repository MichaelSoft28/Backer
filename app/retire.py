"""Roth IRA (and other retirement accounts): contribution room for the tax year, the earned-income cap,
contributions you can take back vs growth, what $1 today could become, and Fidelity positions import."""
import csv
import datetime as dt
import io
import re
import uuid

from . import db, insights, invest

# IRS annual IRA limits (Roth + traditional combined), under 50. 2026: IRS IR-2025-111.
LIMITS = {2023: 6500, 2024: 7000, 2025: 7000, 2026: 7500, 2027: 7500}
NOT_CONTRIB = re.compile(r"DIVIDEND|INTEREST|REINVEST|YOU BOUGHT|YOU SOLD|BOUGHT|SOLD|CAP GAIN|FEE|ADVISORY|ROLLOVER|CONVERSION|"
                         r"FOREIGN TAX|RETURN OF CAPITAL|SPLIT|MERGER|EXCHANGE", re.I)
LOOKS_FIDELITY = re.compile(r"FIDELITY|FID BKG|FID BROKERAGE|FMR\b|NFS\b", re.I)


def limit(year):
    o = (db.setting("ira_limit_%d" % year) or "").strip()
    if o:
        try:
            return float(o)
        except ValueError:
            pass
    known = [y for y in LIMITS if y <= year]
    return float(LIMITS[max(known)] if known else 7000)


def accounts():
    return db.q("SELECT * FROM accounts WHERE kind='retirement' AND hidden=0 ORDER BY name")


def sync_from_transactions():
    """Deposits into a retirement account count as contributions automatically (not dividends, buys, sells...)."""
    linked = {r["tx_id"] for r in db.q("SELECT tx_id FROM contributions WHERE tx_id != ''")}
    for a in accounts():
        for t in db.q("SELECT * FROM transactions WHERE account_id=? AND amount > 0", (a["id"],)):
            if t["id"] in linked or NOT_CONTRIB.search("%s %s" % (t["description"], t["payee"])):
                continue
            db.run("INSERT INTO contributions(account_id, tx_id, date, amount, tax_year, note) VALUES (?,?,?,?,?, 'from the account')",
                   (a["id"], t["id"], t["date"], t["amount"], int(t["date"][:4])))


def suggestions():
    """Money that left checking for Fidelity: maybe a Roth contribution (works even if Fidelity isn't connected)."""
    linked = {r["tx_id"] for r in db.q("SELECT tx_id FROM contributions WHERE tx_id != ''")}
    gone = {r["key"] for r in db.q("SELECT key FROM actions WHERE key LIKE 'rothsug:%'")}
    out = []
    rows = db.q("SELECT t.*, a.name AS account_name FROM transactions t JOIN accounts a ON a.id=t.account_id "
                "WHERE t.amount < 0 AND a.kind IN ('cash','savings') AND t.date >= ? ORDER BY t.date DESC",
                ((insights.today() - dt.timedelta(days=500)).isoformat(),))
    for t in rows:
        if t["id"] in linked or ("rothsug:" + t["id"]) in gone:
            continue
        if LOOKS_FIDELITY.search("%s %s" % (t["description"], t["payee"])):
            out.append(t)
    return out[:8]


def _age():
    by = (db.setting("birth_year") or "").strip()
    try:
        return insights.today().year - int(by)
    except ValueError:
        return None


def growth(amount, years, rate):
    return amount * (1 + rate) ** years


def summary():
    t = insights.today()
    year = t.year
    # Jan 1 - Apr 15: you can still put money in for last year
    prior_open = t <= dt.date(year, 4, 15)
    rate = float(db.setting("growth_rate", "7") or 7) / 100.0
    rows = db.q("SELECT c.*, a.name AS account_name FROM contributions c LEFT JOIN accounts a ON a.id=c.account_id "
                "ORDER BY c.date DESC, c.id DESC")
    live = [r for r in rows if not r["ignored"]]
    years = {}
    for y in sorted({year, year - 1} | {r["tax_year"] for r in live}):
        contributed = round(sum(r["amount"] for r in live if r["tax_year"] == y), 2)
        earned = round(earned_income(y), 2)
        lim = limit(y)
        room = max(0.0, min(lim, earned) - contributed)
        years[y] = {"year": y, "limit": lim, "contributed": contributed, "earned": earned,
                    "room": round(room, 2), "room_if_full_limit": round(max(0.0, lim - contributed), 2),
                    "over_earned": round(max(0.0, contributed - earned), 2), "over_limit": round(max(0.0, contributed - lim), 2),
                    "open": y == year or (y == year - 1 and prior_open),
                    "deadline": dt.date(y + 1, 4, 15).isoformat()}
    accts = accounts()
    p = invest.portfolio()
    ret_ids = {a["id"] for a in accts}
    holdings = [h for h in p["holdings"] if h["account_id"] in ret_ids]
    value = round(sum(a["balance"] for a in accts), 2)
    basis = round(sum(r["amount"] for r in live), 2)
    age = _age()
    yrs_to_60 = (60 - age) if age is not None and age < 60 else 42
    monthly = []
    for m in (25, 50, 100, 200, 625):
        fv = sum(growth(m * 12, yrs_to_60 - k, rate) for k in range(yrs_to_60))  # yearly deposits, rough
        monthly.append({"monthly": m, "at_60": round(fv, -2), "put_in": m * 12 * yrs_to_60})
    return {"accounts": accts, "value": value, "contributions_total": basis, "growth": round(value - basis, 2),
            "years": [years[y] for y in sorted(years, reverse=True)], "this_year": years[year],
            "last_year": years.get(year - 1), "prior_open": prior_open, "contributions": rows[:60],
            "suggestions": suggestions(), "holdings": holdings, "age": age, "years_to_60": yrs_to_60,
            "rate": round(rate * 100, 2), "dollar_at_60": round(growth(1, yrs_to_60, rate), 1), "monthly_plans": monthly,
            "birth_year": db.setting("birth_year", "")}


def earned_income(year):
    """Roth contributions can't be more than what you earned from work that year. Paychecks are the best signal Backer has."""
    r = db.q1("SELECT COALESCE(SUM(amount),0) AS s FROM transactions WHERE category='Paycheck' AND amount > 0 AND date BETWEEN ? AND ?",
              ("%d-01-01" % year, "%d-12-31" % year))
    o = (db.setting("earned_%d" % year) or "").strip()
    try:
        return float(o) if o else r["s"]
    except ValueError:
        return r["s"]


def save_contribution(body):
    amt = float(body.get("amount") or 0)
    if amt <= 0:
        raise ValueError("How much did you put in?")
    date = (body.get("date") or insights.today().isoformat()).strip()
    ty = int(body.get("tax_year") or date[:4])
    if body.get("id"):
        db.run("UPDATE contributions SET date=?, amount=?, tax_year=?, note=?, account_id=? WHERE id=?",
               (date, amt, ty, body.get("note", ""), body.get("account_id", ""), body["id"]))
    else:
        db.run("INSERT INTO contributions(account_id, tx_id, date, amount, tax_year, note) VALUES (?,?,?,?,?,?)",
               (body.get("account_id", ""), body.get("tx_id", ""), date, amt, ty, body.get("note", "")))
    return {"ok": True}


def set_contribution(body):
    cid = body["id"]
    if "tax_year" in body:
        db.run("UPDATE contributions SET tax_year=? WHERE id=?", (int(body["tax_year"]), cid))
    if "ignored" in body:
        db.run("UPDATE contributions SET ignored=? WHERE id=?", (1 if body["ignored"] else 0, cid))
    if body.get("delete"):
        r = db.q1("SELECT tx_id FROM contributions WHERE id=?", (cid,))
        if r and r["tx_id"]:  # keep it, marked "not a contribution", so it doesn't come back
            db.run("UPDATE contributions SET ignored=1 WHERE id=?", (cid,))
        else:
            db.run("DELETE FROM contributions WHERE id=?", (cid,))
    return {"ok": True}


def save_settings(body):
    for k in ("birth_year", "growth_rate"):
        if k in body:
            db.set_setting(k, str(body[k] or "").strip())
    if body.get("earned_year"):
        db.set_setting("earned_%d" % int(body["earned_year"]), str(body.get("earned") or "").strip())
    return {"ok": True}


# ---------------- Fidelity positions CSV ----------------

def _num(v):
    v = (v or "").strip().replace("$", "").replace(",", "").replace("+", "")
    if v in ("", "--", "n/a", "N/A"):
        return None
    neg = v.startswith("(") and v.endswith(")")
    v = v.strip("()")
    try:
        x = float(v)
    except ValueError:
        return None
    return -x if neg else x


def parse_fidelity_positions(text):
    """Fidelity → Positions → Download (CSV). Columns include Account Name, Symbol, Description, Quantity, Current Value,
    Cost Basis Total. The bottom has disclaimer lines; those are skipped."""
    text = text.lstrip("﻿")
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if "Symbol" in l and ("Quantity" in l or "Current Value" in l)), None)
    if start is None:
        raise ValueError("That doesn't look like a Fidelity positions file. In Fidelity: Positions → Download (the arrow icon).")
    rdr = csv.DictReader(io.StringIO("\n".join(lines[start:])))
    out = []
    for row in rdr:
        row = {(k or "").strip(): (v or "").strip() for k, v in row.items() if k}
        sym = (row.get("Symbol") or "").strip()
        if not sym or sym.lower().startswith(("pending", "account total")) or len(sym) > 15:
            continue
        acct = row.get("Account Name") or row.get("Account Name/Number") or row.get("Account Number") or "Fidelity"
        value = _num(row.get("Current Value"))
        qty = _num(row.get("Quantity"))
        cost = _num(row.get("Cost Basis Total")) or _num(row.get("Cost Basis"))
        if value is None and qty is None:
            continue
        money_market = sym.endswith("**") or "MONEY MARKET" in (row.get("Description") or "").upper() or sym.upper() in ("CORE", "CASH")
        sym = sym.replace("*", "")
        desc = row.get("Description") or ""
        if money_market:
            out.append({"account": acct, "number": row.get("Account Number", ""), "symbol": sym or "CASH", "asset": "cash",
                        "name": desc or "Cash (core)", "quantity": round(value or qty or 0, 2), "cost_basis": 0, "value": value or qty or 0})
        else:
            asset = "etf" if re.search(r"\bETF\b|ISHARES|VANGUARD .* ETF|SPDR", desc.upper()) else \
                "fund" if re.search(r"\bFUND\b|\bINDEX\b|FIDELITY ZERO|FXAIX|FZROX", desc.upper() + " " + sym) and len(sym) == 5 else "stock"
            out.append({"account": acct, "number": row.get("Account Number", ""), "symbol": sym.upper(), "asset": asset,
                        "name": desc, "quantity": qty or 0, "cost_basis": cost or 0, "value": value or 0})
    if not out:
        raise ValueError("No positions found in that file.")
    return out


def import_fidelity(body):
    rows = parse_fidelity_positions(body.get("text", ""))
    groups = {}
    for r in rows:
        groups.setdefault((r["account"], r["number"]), []).append(r)
    preview = [{"account": a, "number": n, "positions": len(v), "value": round(sum(x["value"] for x in v), 2),
                "kind": db.account_kind_for(a, "investment")} for (a, n), v in groups.items()]
    if not body.get("commit"):
        return {"preview": preview, "rows": rows}
    mapping = body.get("mapping") or {}
    done = []
    for (a, n), v in groups.items():
        key = "%s|%s" % (a, n)
        target = mapping.get(key) or ""
        if target == "skip":
            continue
        if not target or target == "new":
            target = "acct:" + uuid.uuid4().hex[:10]
            name = a if "fidelity" in a.lower() else "Fidelity %s" % a
            db.run("INSERT INTO accounts(id, name, org, kind, source, balance, balance_date) VALUES (?,?, 'Fidelity', ?, 'manual', 0, ?)",
                   (target, name, db.account_kind_for(a, "investment"), insights.today().isoformat()))
        # positions file is a full snapshot: replace this account's imported holdings
        db.run("DELETE FROM holdings WHERE account_id=? AND source IN ('fidelity','manual')", (target,))
        for x in v:
            db.run("INSERT INTO holdings(account_id, symbol, asset, name, quantity, cost_basis, source, market_value, updated_at) "
                   "VALUES (?,?,?,?,?,?, 'fidelity', ?, ?)",
                   (target, x["symbol"], x["asset"], x["name"], x["quantity"], x["cost_basis"], x["value"], insights.today().isoformat()))
        total = round(sum(x["value"] for x in v), 2)
        db.run("UPDATE accounts SET balance=?, balance_date=? WHERE id=?", (total, insights.today().isoformat(), target))
        done.append({"account": a, "id": target, "value": total})
    try:
        invest.refresh(force=True)
        invest.sync_account_balances()
    except Exception:
        pass
    return {"ok": True, "imported": done}

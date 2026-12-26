"""CSV statement import with automatic column detection (PayPal, credit unions, most banks)."""
import csv
import datetime as dt
import hashlib
import io
import re

from . import db, categorize

DATE_FORMATS = ["%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y", "%m-%d-%Y", "%m-%d-%y", "%Y/%m/%d",
                "%b %d, %Y", "%d %b %Y", "%B %d, %Y", "%m/%d/%Y %H:%M:%S", "%Y-%m-%dT%H:%M:%S"]

# PayPal "Type" values that just move money between your own accounts
PAYPAL_TRANSFER_TYPES = ("BANK DEPOSIT TO PP", "GENERAL WITHDRAWAL", "USER INITIATED WITHDRAWAL",
                         "GENERAL CARD DEPOSIT", "TRANSFER", "STANDARD TRANSFER", "INSTANT TRANSFER",
                         "GENERAL CREDIT CARD DEPOSIT", "BANK DEPOSIT", "ADD FUNDS", "ADD MONEY",
                         "PAYPAL CREDIT", "BILL ME LATER", "BML", "WITHDRAW", "TRANSFER TO BANK")
# PayPal rows that never change your money (holds, authorizations, voids)
PAYPAL_SKIP_TYPES = ("AUTHORIZATION", "VOID", "ACCOUNT HOLD", "REVERSAL OF GENERAL ACCOUNT HOLD", "HOLD ON",
                     "RELEASE", "ORDER")


def _norm(h):
    return re.sub(r"[^a-z]", "", (h or "").lower())


def parse_date(s):
    s = (s or "").strip()
    for f in DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, f).strftime("%Y-%m-%d")
        except ValueError:
            pass
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", s)
    if m:
        y = int(m.group(3))
        y = y + 2000 if y < 100 else y
        return "%04d-%02d-%02d" % (y, int(m.group(1)), int(m.group(2)))
    return None


def parse_amount(s):
    s = (s or "").strip()
    if not s:
        return None
    neg = s.startswith("(") and s.endswith(")") or s.startswith("-") or s.endswith("-")
    s2 = re.sub(r"[^0-9.]", "", s)
    if not s2 or s2 == ".":
        return None
    try:
        v = float(s2)
    except ValueError:
        return None
    return -v if neg else v


def _read(csv_text):
    text = csv_text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    # Some banks put a few info lines above the header. Find the first line that looks like a header.
    start = 0
    for i, line in enumerate(lines[:20]):
        low = line.lower()
        if "date" in low and any(w in low for w in ("amount", "debit", "credit", "net", "withdrawal", "gross", "deposit", "description")):
            start = i
            break
    odd = sum(1 for c in text[:4000] if (ord(c) < 32 and c not in "\n\t") or c == "\ufffd")
    if odd > len(text[:4000]) * 0.02:
        raise ValueError("That doesn't look like a CSV file. Download the statement again and pick CSV or PDF.")
    body = "\n".join(lines[start:])
    try:
        dialect = csv.Sniffer().sniff(lines[start] if start < len(lines) else body[:2000], delimiters=",\t;|")
        delim = dialect.delimiter
    except csv.Error:
        delim = "\t" if lines[start].count("\t") > lines[start].count(",") else ","
    reader = csv.reader(io.StringIO(body), delimiter=delim)
    rows = [[c.strip() for c in r] for r in reader if any(c.strip() for c in r)]
    if not rows:
        raise ValueError("That file is empty.")
    return rows[0], rows[1:]


class NeedsMapping(ValueError):
    def __init__(self, msg, header, rows):
        ValueError.__init__(self, msg)
        self.header = header
        self.rows = rows


def detect(header, override=None):
    n = [_norm(h) for h in header]
    if override:
        m = {"paypal": False}
        for k in ("date", "desc", "desc2", "amount", "debit", "credit"):
            v = override.get(k)
            m[k] = int(v) if v not in (None, "", -1, "-1") else None
        if m["date"] is None or (m["amount"] is None and m["debit"] is None):
            raise ValueError("Pick at least a date column and an amount column.")
        return m

    def find(*names, exclude=()):
        for name in names:
            for i, h in enumerate(n):
                if h == name and i not in exclude:
                    return i
        for name in names:
            for i, h in enumerate(n):
                if name in h and i not in exclude:
                    return i
        return None

    has_money = any(h in ("net", "gross", "amount") for h in n)
    paypal_marks = sum(1 for h in n if h in ("timezone", "transactionid", "balanceimpact", "type", "status",
                                               "fromemailaddress", "toemailaddress", "referencetxnid"))
    is_paypal = has_money and paypal_marks >= 2
    m = {"paypal": is_paypal}
    m["date"] = find("transactiondate", "date", "posteddate", "postingdate", "effectivedate", "datetime")
    if is_paypal:
        m["desc"] = find("name")
        m["desc2"] = find("itemtitle", "subject", "note")
        m["amount"] = next((i for i, h in enumerate(n) if h == "net"), None)
        if m["amount"] is None:
            m["amount"] = next((i for i, h in enumerate(n) if h == "amount"), None)
        if m["amount"] is None:
            m["amount"] = next((i for i, h in enumerate(n) if h == "gross"), None)
        m["type"] = find("type", "description")
        m["status"] = find("status")
        m["currency"] = find("currency")
        m["balance_impact"] = find("balanceimpact")
        if m["date"] is None or m["amount"] is None:
            raise NeedsMapping("Couldn't match this PayPal file's columns automatically.", header, [])
        return m
    m["desc"] = find("description", "payee", "merchant", "name", "transactiondescription", "details", "memo", "narrative")
    m["desc2"] = find("memo", "extendeddescription", "notes", exclude=(m["desc"],) if m["desc"] is not None else ())
    m["amount"] = find("amount", "transactionamount", "net", "total", "value", "gross")
    m["debit"] = find("debit", "withdrawal", "withdrawals", "amountdebit", "moneyout", "paidout")
    m["credit"] = find("credit", "deposit", "deposits", "amountcredit", "moneyin", "paidin")
    if m["debit"] is not None and m["amount"] is not None and m["credit"] is not None:
        m["amount"] = None  # prefer the split columns when a bank gives both
    if (m["amount"] is None and m["debit"] is None) or m["date"] is None:
        raise NeedsMapping("Backer couldn't tell which columns are which. Pick them below.", header, [])
    return m


def _cell(row, i):
    return row[i].strip() if i is not None and i < len(row) else ""


def parse(csv_text, flip=False, mapping=None):
    header, rows = _read(csv_text)
    try:
        m = detect(header, mapping)
    except NeedsMapping as e:
        e.rows = rows[:5]
        raise
    out = []
    skipped = 0
    bal_col = next((i for i, h in enumerate(_norm(h) for h in header) if h in ("balance", "runningbalance", "runningbal", "accountbalance", "endingbalance")), None)
    running = []
    for r in rows:
        date = parse_date(_cell(r, m["date"]))
        if not date:
            skipped += 1
            continue
        desc = _cell(r, m["desc"])
        desc2 = _cell(r, m.get("desc2"))
        transfer = False
        if m["paypal"]:
            cur = _cell(r, m.get("currency")).upper()
            status = _cell(r, m.get("status")).upper()
            if cur and cur != "USD":
                skipped += 1
                continue
            if status in ("DENIED", "REVERSED", "CANCELED", "CANCELLED", "VOIDED"):
                skipped += 1
                continue
            impact = _cell(r, m.get("balance_impact")).upper()
            if impact == "MEMO":
                skipped += 1
                continue
            ptype = _cell(r, m.get("type")).upper()
            if any(t in ptype for t in PAYPAL_SKIP_TYPES) and "PAYMENT" not in ptype:
                skipped += 1
                continue
            if any(t in ptype for t in PAYPAL_TRANSFER_TYPES):
                transfer = True
            if not desc:
                desc = _cell(r, m.get("type"))
            amount = parse_amount(_cell(r, m["amount"]))
        elif m.get("amount") is not None:
            amount = parse_amount(_cell(r, m["amount"]))
        else:
            d = parse_amount(_cell(r, m["debit"])) if m.get("debit") is not None else None
            c = parse_amount(_cell(r, m.get("credit")))
            amount = (c or 0) - abs(d or 0)
            if d is None and c is None:
                amount = None
        if amount is None or amount == 0:
            skipped += 1
            continue
        if flip:
            amount = -amount
        bal = parse_amount(_cell(r, bal_col)) if bal_col is not None and not m["paypal"] else None
        if bal is not None:
            running.append((date, bal))
        out.append({"date": date, "amount": round(amount, 2), "description": (desc + (" — " + desc2 if desc2 and desc2 != desc else "")).strip(),
                    "payee": desc, "transfer": transfer})
    return {"header": header, "mapping": m, "rows": out, "skipped": skipped, "ending": _ending(running)}


def _ending(running):
    """The newest running balance in the file, whether the file lists newest or oldest first."""
    if not running:
        return None
    newest_first = running[0][0] >= running[-1][0] and running[0][0] != running[-1][0]
    last = max(d for d, _ in running)
    same_day = [b for d, b in running if d == last]
    return {"date": last, "balance": round(same_day[0] if newest_first else same_day[-1], 2)}


def _set_balance(acct, ending):
    """Use the statement's own balance, unless Backer already knows a newer one."""
    if not ending or acct["source"] == "simplefin" or (acct["balance_date"] or "") > ending["date"] and acct["balance"]:
        return None
    bal = -abs(ending["balance"]) if acct["kind"] == "credit" else ending["balance"]
    db.run("UPDATE accounts SET balance=?, balance_date=? WHERE id=?", (bal, ending["date"], acct["id"]))
    return bal


def preview(csv_text, account_id, mapping=None):
    acct = db.q1("SELECT * FROM accounts WHERE id=?", (account_id,)) if account_id else None
    try:
        p = parse(csv_text, mapping=mapping)
    except NeedsMapping as e:
        return {"needs_mapping": True, "message": str(e), "header": e.header, "rows": e.rows}
    rows = p["rows"]
    # Guess whether this file shows purchases as positive numbers (common for credit cards)
    pos = sum(1 for r in rows if r["amount"] > 0)
    flip_guess = bool(acct and acct["kind"] == "credit" and rows and pos > len(rows) * 0.6)
    sample = []
    for r in rows[:8]:
        amt = -r["amount"] if flip_guess else r["amount"]
        sample.append({"date": r["date"], "description": r["description"], "amount": amt,
                       "category": "Transfer" if r["transfer"] else categorize.guess(r["payee"], r["description"], amt)})
    mapping = {k: (p["header"][v] if isinstance(v, int) and v < len(p["header"]) else v)
               for k, v in p["mapping"].items() if v is not None}
    suggest = {"name": "PayPal", "org": "PayPal", "kind": "cash"} if p["mapping"].get("paypal") else None
    if not rows:
        return {"count": 0, "skipped": p["skipped"], "sample": [], "mapping": mapping, "suggest_account": suggest,
                "message": "Backer read the file but found no transactions in it (%d rows skipped). Check the date range you downloaded." % p["skipped"]}
    return {"suggest_account": suggest, "same_account": _seen_in(rows), "header": p["header"], "count": len(rows), "skipped": p["skipped"], "flip_guess": flip_guess, "sample": sample,
            "mapping": mapping, "first": rows[-1]["date"] if rows else None, "last": rows[0]["date"] if rows else None}


def commit(csv_text, account_id, flip=False, mapping=None):
    acct = db.q1("SELECT * FROM accounts WHERE id=?", (account_id,))
    if not acct:
        raise ValueError("Pick an account first.")
    p = parse(csv_text, flip=flip, mapping=mapping)
    added, dupes = _insert_rows(p["rows"], account_id)
    return {"added": added, "duplicates": dupes, "skipped": p["skipped"], "balance": _set_balance(acct, p["ending"])}


# ---------------- PDF statements (text lines extracted in the browser by pdf.js) ----------------

_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_DATE_RX = [
    (re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})\b"), "mdy"),
    (re.compile(r"^(\d{4})-(\d{2})-(\d{2})\b"), "ymd"),
    (re.compile(r"^([A-Za-z]{3,9})\.? (\d{1,2}),? (\d{4})\b"), "Mdy"),
    (re.compile(r"^(\d{1,2}) ([A-Za-z]{3,9})\.?,? (\d{4})\b"), "dMy"),
    (re.compile(r"^(\d{1,2})/(\d{1,2})(?![/\d])"), "md"),
    (re.compile(r"^([A-Za-z]{3})\.? (\d{1,2})(?![\d,])"), "Md"),
]
_AMT_RX = re.compile(r"(?<![\w./])(\(?[-+]?\s?\$?\s?\d{1,3}(?:,\d{3})*\.\d{2}\)?-?|\(?[-+]?\s?\$?\s?\d+\.\d{2}\)?-?)(?![\d])")
_SKIP_RX = re.compile(r"^(beginning|ending|opening|closing|previous|new|starting|total|subtotal|available|minimum|payment due|"
                      r"credit limit|statement|page \d|account summary|balance)", re.I)
_ID_RX = re.compile(r"\b(ID|Transaction ID|Ref(erence)?)\s*[:#]?\s*[A-Z0-9-]{6,}\b|\b(?=[A-Z0-9]*\d)[A-Z0-9]{12,}\b")
_INCOME_WORDS = ("DEPOSIT", "PAYROLL", "CREDIT", "REFUND", "RECEIVED", "TRANSFER FROM", "INTEREST PAID", "DIRECT DEP", "PAYMENT FROM")


def _match_date(text, default_year):
    for rx, kind in _DATE_RX:
        m = rx.match(text)
        if not m:
            continue
        g = m.groups()
        try:
            if kind == "mdy":
                y = int(g[2]); y = y + 2000 if y < 100 else y
                d = dt.date(y, int(g[0]), int(g[1]))
            elif kind == "ymd":
                d = dt.date(int(g[0]), int(g[1]), int(g[2]))
            elif kind == "Mdy":
                d = dt.date(int(g[2]), _MONTHS[g[0][:3].lower()], int(g[1]))
            elif kind == "dMy":
                d = dt.date(int(g[2]), _MONTHS[g[1][:3].lower()], int(g[0]))
            elif kind == "md":
                d = (int(g[0]), int(g[1]))
            else:
                d = (_MONTHS[g[0][:3].lower()], int(g[1]))
        except (ValueError, KeyError):
            continue
        return d, m.end()
    return None, 0


def _amount_value(tok):
    neg = "-" in tok or ("(" in tok and ")" in tok)
    v = float(re.sub(r"[^\d.]", "", tok))
    return -v if neg else v


def _known_bank(up):
    """Is a bank you already have in Backer named in this statement? Then suggest that account."""
    for a in db.q("SELECT name, org, kind FROM accounts WHERE hidden=0 AND kind='cash' AND org != '' ORDER BY source='simplefin', name"):
        org = a["org"].upper().strip()
        if len(org) >= 4 and org in up:
            return {"name": a["name"], "org": a["org"], "kind": a["kind"]}
    return None


def parse_statement(lines):
    lines = [re.sub(r"[−–]", "-", (l or "").replace("\xa0", " ")).strip() for l in lines]
    text = "\n".join(lines)
    up = text.upper()
    # what kind of statement is this?
    is_credit = any(w in up for w in ("PAYPAL CREDIT", "SYNCHRONY", "CREDIT LIMIT", "MINIMUM PAYMENT DUE", "NEW BALANCE"))
    if "PAYPAL CREDIT" in up or ("SYNCHRONY" in up and "PAYPAL" in up):
        suggest = {"name": "PayPal Credit", "org": "PayPal", "kind": "credit"}
    elif "PAYPAL" in up:
        suggest = {"name": "PayPal", "org": "PayPal", "kind": "cash"}
    else:
        suggest = _known_bank(up)
    # statement end date -> year for dates printed without one
    full_dates = []
    for l in lines:
        for tok in re.findall(r"\d{1,2}/\d{1,2}/\d{4}|[A-Z][a-z]{2,8}\.? \d{1,2}, \d{4}", l):
            d, _ = _match_date(tok, None)
            if isinstance(d, dt.date):
                full_dates.append(d)
    end = max(full_dates) if full_dates else dt.date.today()
    # does the table have a running balance column? then the amount is the second-to-last number
    balance_col = False
    for l in lines:
        low = l.lower()
        if "date" in low and "balance" in low and any(w in low for w in ("amount", "debit", "withdraw", "deposit", "credit", "total")):
            balance_col = low.rfind("balance") > max(low.rfind(w) for w in ("amount", "debit", "withdraw", "deposit", "credit", "total"))
            break
    signed = bool(re.search(r"(^|\s)-\$?\d|\(\$?\d[\d,]*\.\d{2}\)|\d\.\d{2}-", text))

    def to_date(d):
        if isinstance(d, dt.date):
            return d
        m, day = d
        y = end.year if m <= end.month + 1 else end.year - 1
        try:
            return dt.date(y, m, day)
        except ValueError:
            return None

    rows, skipped = [], 0
    pending = None
    last = {"i": None, "named": False}

    def finish(date, desc, amts):
        if not amts:
            return False
        if balance_col and len(amts) >= 2:
            tok = amts[-2]
        else:
            tok = amts[-1]
        amt = _amount_value(tok)
        desc = _ID_RX.sub(" ", desc)
        desc = re.sub(r"^\s*(?:\d{4,}|(?=[A-Z]*\d)(?=\d*[A-Z])[A-Z0-9]{5,10})\s+", "", desc)  # reference numbers
        desc = re.sub(r"\b(USD|US\$)\b", " ", desc)
        desc = re.sub(r"\s{2,}", " ", desc).strip(" -|:")
        if not desc or amt == 0:
            return False
        if not signed and not is_credit:
            amt = abs(amt) if any(w in desc.upper() for w in _INCOME_WORDS) else -abs(amt)
        up_desc = desc.upper()
        rows.append({"date": date.isoformat(), "amount": round(amt, 2), "description": desc[:140], "payee": desc[:80],
                     "transfer": any(t in up_desc for t in PAYPAL_TRANSFER_TYPES) and "PAYPAL" in up or
                     ("PAYMENT - THANK YOU" in up_desc or "PAYMENT THANK YOU" in up_desc)})
        last["i"], last["named"] = len(rows) - 1, False
        return True

    for l in lines:
        if not l:
            continue
        d, pos = _match_date(l, end.year)
        if d is None and not pending and last["i"] is not None and not last["named"] and not _AMT_RX.search(l):
            # PayPal prints who you paid on the line under the transaction type
            name = re.sub(r"\s{2,}", " ", _ID_RX.sub(" ", l)).strip(" -|:")
            if name and not _SKIP_RX.match(name) and len(name) < 60 and not re.match(r"^(ID|Transaction|Ref)\b", l, re.I):
                r = rows[last["i"]]
                r["payee"] = name
                r["description"] = (name + " — " + r["description"])[:140]
                last["named"] = True
            continue
        if d is None:
            if pending:
                amts = _AMT_RX.findall(l)
                if amts:
                    first = l.find(amts[0])
                    if finish(pending[0], pending[1] + " " + l[:first], amts):
                        pending = None
                        continue
                if len(pending[1]) < 120 and not _SKIP_RX.match(l):
                    pending = (pending[0], pending[1] + " " + l)
            continue
        date = to_date(d)
        if not date:
            continue
        rest = l[pos:].strip()
        d2, pos2 = _match_date(rest, end.year)  # a second (posting) date right after the first
        if d2 is not None:
            rest = rest[pos2:].strip()
        if _SKIP_RX.match(rest):
            skipped += 1
            pending = None
            continue
        amts = _AMT_RX.findall(rest)
        if amts:
            first = rest.find(amts[0])
            if not finish(date, rest[:first], amts):
                skipped += 1
            pending = None
        else:
            pending = (date, rest)
    if is_credit and rows:
        # Card statements print purchases as positive and payments as negative; Backer wants the opposite.
        pays = [r for r in rows if "PAYMENT" in r["description"].upper() or "CREDIT" in r["description"].upper()]
        if (pays and all(r["amount"] < 0 for r in pays)) or (not pays and sum(r["amount"] > 0 for r in rows) > len(rows) / 2):
            for r in rows:
                r["amount"] = -r["amount"]
    return {"rows": rows, "skipped": skipped, "suggest": suggest, "credit": is_credit, "signed": signed,
            "period_end": end.isoformat()}


def _seen_in(rows):
    """The account that already holds some of these transactions, if there is one."""
    for a in db.q("SELECT id FROM accounts WHERE source != 'simplefin'"):
        for r in rows[:60] + rows[-60:]:
            if db.q1("SELECT id FROM transactions WHERE id=?", (_row_id(a["id"], r, 1),)):
                return a["id"]
    return None


def _row_id(account_id, r, n):
    base = "%s|%s|%.2f|%s" % (account_id, r["date"], r["amount"], r["description"].upper())
    return "csv:" + hashlib.sha1(("%s|%d" % (base, n)).encode()).hexdigest()[:20]


def _insert_rows(rows, account_id):
    seen = {}
    added = dupes = 0
    for r in rows:
        base = "%s|%s|%.2f|%s" % (account_id, r["date"], r["amount"], r["description"].upper())
        seen[base] = seen.get(base, 0) + 1
        tid = _row_id(account_id, r, seen[base])
        if db.q1("SELECT id FROM transactions WHERE id=?", (tid,)):
            dupes += 1
            continue
        cat = "Transfer" if r.get("transfer") else categorize.guess(r.get("payee") or r["description"], r["description"], r["amount"])
        db.run("INSERT INTO transactions(id, account_id, date, amount, description, payee, category, source) "
               "VALUES (?,?,?,?,?,?,?, 'csv')",
               (tid, account_id, r["date"], r["amount"], r["description"], r.get("payee") or r["description"], cat))
        added += 1
    return added, dupes


def preview_rows(rows, suggest=None, credit=False, skipped=0, note=None):
    pos = sum(1 for r in rows if r["amount"] > 0)
    flip_guess = bool(credit and rows and pos > len(rows) * 0.6)
    sample = []
    for r in rows[:8]:
        amt = -r["amount"] if flip_guess else r["amount"]
        sample.append({"date": r["date"], "description": r["description"], "amount": amt,
                       "category": "Transfer" if r.get("transfer") else categorize.guess(r.get("payee"), r["description"], amt)})
    dates = sorted(r["date"] for r in rows)
    out = {"count": len(rows), "skipped": skipped, "flip_guess": flip_guess, "sample": sample, "suggest_account": suggest, "same_account": _seen_in(rows),
           "first": dates[0] if dates else None, "last": dates[-1] if dates else None}
    if note:
        out["note"] = note
    if not rows:
        out["message"] = "Backer couldn't find transactions in this file."
    return out


def commit_rows(rows, account_id, flip=False):
    acct = db.q1("SELECT * FROM accounts WHERE id=?", (account_id,))
    if not acct:
        raise ValueError("Pick an account first.")
    clean = []
    for r in rows:
        try:
            d = dt.date.fromisoformat(str(r["date"])[:10]).isoformat()
            a = round(float(r["amount"]), 2)
        except (KeyError, ValueError, TypeError):
            continue
        if a == 0:
            continue
        desc = str(r.get("description") or "").strip()[:140] or "Transaction"
        clean.append({"date": d, "amount": -a if flip else a, "description": desc, "payee": str(r.get("payee") or desc)[:80],
                      "transfer": bool(r.get("transfer"))})
    added, dupes = _insert_rows(clean, account_id)
    return {"added": added, "duplicates": dupes, "skipped": len(rows) - len(clean)}

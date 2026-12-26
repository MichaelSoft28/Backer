"""SimpleFIN Bridge sync (https://www.simplefin.org/protocol.html).

Setup token (base64) -> claim URL -> POST -> access URL with credentials.
The access URL is stored only in Backer/data/backer.db on this PC, encrypted by Windows (see secure.py).
"""
import base64
import datetime as dt
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from . import db, categorize, invest

USER_AGENT = "Backer/1.0 (personal finance tracker)"
MAX_REPLY = 30 * 1024 * 1024


def _is_simplefin(url):
    p = urllib.parse.urlsplit(url)
    host = (p.hostname or "").lower()
    return p.scheme == "https" and (host == "simplefin.org" or host.endswith(".simplefin.org"))


class _StayOnSimpleFIN(urllib.request.HTTPRedirectHandler):
    """The bank link's password goes along with every request, so never follow a redirect to another site."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _is_simplefin(newurl):
            raise ValueError("SimpleFIN tried to send Backer to another website, so Backer stopped.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(_StayOnSimpleFIN)


def claim(setup_token):
    token = setup_token.strip()
    try:
        claim_url = base64.b64decode(token + "=" * (-len(token) % 4)).decode("utf-8").strip()
    except Exception:
        raise ValueError("That doesn't look like a SimpleFIN setup token. Copy the whole token again.")
    if not _is_simplefin(claim_url):
        raise ValueError("That doesn't look like a SimpleFIN setup token. Copy the whole token again.")
    req = urllib.request.Request(claim_url, data=b"", method="POST",
                                 headers={"User-Agent": USER_AGENT, "Content-Length": "0"})
    try:
        with _opener.open(req, timeout=30) as resp:
            access_url = resp.read(10000).decode("utf-8").strip()
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise ValueError("SimpleFIN says this token was already used. If you didn't use it yourself, someone else may have: "
                             "disable it on bridge.simplefin.org. Then make a new setup token and try again.")
        raise ValueError("SimpleFIN returned an error (%s)." % e.code)
    if not _is_simplefin(access_url):
        raise ValueError("SimpleFIN sent back something Backer doesn't recognize. Make a new setup token and try again.")
    db.set_setting("simplefin_access_url", access_url)
    return True


def _fetch(access_url, start, end):
    if not _is_simplefin(access_url):
        raise ValueError("The saved bank link isn't a SimpleFIN link. Disconnect it in Settings and connect again.")
    parts = urllib.parse.urlsplit(access_url)
    auth = base64.b64encode(("%s:%s" % (urllib.parse.unquote(parts.username or ""),
                                        urllib.parse.unquote(parts.password or ""))).encode()).decode()
    host = parts.hostname + (":%d" % parts.port if parts.port else "")
    base = urllib.parse.urlunsplit((parts.scheme, host, parts.path.rstrip("/"), "", ""))
    qs = urllib.parse.urlencode({"start-date": int(start), "end-date": int(end), "pending": 1})
    req = urllib.request.Request(base + "/accounts?" + qs,
                                 headers={"Authorization": "Basic " + auth, "User-Agent": USER_AGENT})
    try:
        with _opener.open(req, timeout=60) as resp:
            raw = resp.read(MAX_REPLY + 1)
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise ValueError("SimpleFIN says this bank link was turned off. Make a new setup token, then connect again in Settings.")
        raise ValueError("SimpleFIN returned an error (%s). Try again later." % e.code)
    except urllib.error.URLError:
        raise ValueError("Couldn't reach SimpleFIN. Check your internet connection.")
    if len(raw) > MAX_REPLY:
        raise ValueError("SimpleFIN sent far more data than expected, so Backer stopped.")
    return json.loads(raw.decode("utf-8"))


def _kind_for(name, balance, has_holdings=False):
    n = (name or "").upper()
    if has_holdings or any(w in n for w in ("BROKERAGE", "INVEST", "ROTH", " IRA", "IRA ", "401K", "401(K)", "ROBINHOOD",
                                             "COINBASE", "CRYPTO", "STOCK", "WEBULL", "FIDELITY", "SCHWAB", "VANGUARD")):
        return "investment"
    if any(w in n for w in ("CREDIT", "CARD", "VISA", "MASTERCARD", "BILL ME LATER", "LOAN")):
        if "DEBIT" not in n:
            return "credit"
    return "cash"


def sync(days_back=None):
    access_url = db.setting("simplefin_access_url")
    if not access_url:
        raise ValueError("Connect SimpleFIN in Settings first.")
    now = time.time()
    if days_back is None:
        days_back = 14 if db.setting("last_sync") else 90
    # Bridge limits each request to a window, so ask in 45-day chunks
    windows = []
    end = now
    start_all = now - days_back * 86400
    while end > start_all:
        start = max(start_all, end - 45 * 86400)
        windows.append((start, end))
        end = start
    new_tx = 0
    errors = []
    seen_accounts = set()
    sent = {}
    for start, end in windows:
        data = _fetch(access_url, start, end)
        errors.extend(data.get("errors") or [])
        for a in data.get("accounts", []):
            aid = "sf:" + a["id"]
            org = (a.get("org") or {}).get("name") or (a.get("org") or {}).get("domain") or ""
            bal = float(a.get("balance") or 0)
            avail = a.get("available-balance")
            avail = float(avail) if avail not in (None, "") else None
            bdate = dt.datetime.fromtimestamp(int(a.get("balance-date") or now)).strftime("%Y-%m-%d")
            if aid not in seen_accounts:
                seen_accounts.add(aid)
                existing = db.q1("SELECT kind FROM accounts WHERE id=?", (aid,))
                if existing:
                    db.run("UPDATE accounts SET balance=?, available=?, balance_date=?, org=? WHERE id=?", (bal, avail, bdate, org, aid))
                else:
                    db.run("INSERT INTO accounts(id, name, org, kind, source, balance, available, balance_date) "
                           "VALUES (?,?,?,?, 'simplefin', ?, ?, ?)",
                           (aid, a.get("name") or "Account", org,
                            db.account_kind_for(a.get("name"), _kind_for(a.get("name"), bal, bool(a.get("holdings")))), bal, avail, bdate))
                if a.get("holdings"):
                    invest.import_simplefin_holdings(aid, a["holdings"])
            for t in a.get("transactions", []):
                tid = "sf:" + str(t["id"])
                sent.setdefault(aid, set()).add(tid)
                amount = float(t.get("amount") or 0)
                posted = int(t.get("transacted_at") or t.get("posted") or now)
                date = dt.datetime.fromtimestamp(posted).strftime("%Y-%m-%d")
                payee = t.get("payee") or ""
                desc = t.get("description") or t.get("memo") or ""
                pending = 1 if t.get("pending") else 0
                old = db.q1("SELECT id FROM transactions WHERE id=?", (tid,))
                if old:
                    db.run("UPDATE transactions SET pending=?, amount=?, date=? WHERE id=?", (pending, amount, date, tid))
                    continue
                cat = categorize.guess(payee, desc, amount)
                db.run("INSERT INTO transactions(id, account_id, date, amount, description, payee, category, pending, source) "
                       "VALUES (?,?,?,?,?,?,?,?, 'simplefin')", (tid, aid, date, amount, desc, payee, cat, pending))
                new_tx += 1
    if not errors:
        for aid in seen_accounts:
            settle_pending(aid, sent.get(aid, set()), dt.datetime.fromtimestamp(start_all).strftime("%Y-%m-%d"))
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    msg = "%d new transactions from %d accounts" % (new_tx, len(seen_accounts))
    if errors:
        msg += " — SimpleFIN says: " + "; ".join(re.sub(r"[^\w .,:;()'/-]", "", str(e))[:160] for e in errors[:3])
    db.set_setting("last_sync", stamp)
    db.set_setting("last_sync_result", msg)
    return {"new": new_tx, "accounts": len(seen_accounts), "errors": errors, "message": msg}


def settle_pending(aid, sent, since):
    """Drop pending purchases the bank stopped sending. Banks often give a purchase a new ID when it posts, so keeping the
    old copy would count it twice. A category or note you added by hand moves to the posted copy."""
    for p in db.q("SELECT * FROM transactions WHERE account_id=? AND source='simplefin' AND pending=1 AND date>=?", (aid, since)):
        if p["id"] in sent:
            continue
        if p["category_locked"] or p["notes"]:
            d = dt.date.fromisoformat(p["date"])
            key = categorize.merchant_key(p["payee"], p["description"])
            twins = [t for t in db.q("SELECT * FROM transactions WHERE account_id=? AND pending=0 AND category_locked=0 AND date BETWEEN ? AND ?",
                                     (aid, (d - dt.timedelta(days=2)).isoformat(), (d + dt.timedelta(days=10)).isoformat()))
                     if t["amount"] * p["amount"] > 0 and (abs(t["amount"] - p["amount"]) < 0.005 or categorize.merchant_key(t["payee"], t["description"]) == key)]
            twins.sort(key=lambda t: (abs(t["amount"] - p["amount"]), t["date"]))
            if twins:
                db.run("UPDATE transactions SET category=?, category_locked=?, notes=? WHERE id=?",
                       (p["category"] if p["category_locked"] else twins[0]["category"], p["category_locked"], p["notes"] or twins[0]["notes"], twins[0]["id"]))
        db.run("DELETE FROM transactions WHERE id=?", (p["id"],))


def needs_sync():
    if not db.setting("simplefin_access_url"):
        return False
    last = db.setting("last_sync")
    if not last:
        return True
    try:
        then = dt.datetime.strptime(last, "%Y-%m-%d %H:%M")
    except ValueError:
        return True
    return (dt.datetime.now() - then).total_seconds() > 20 * 3600

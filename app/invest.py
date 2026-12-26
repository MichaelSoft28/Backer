"""Stocks, ETFs and crypto. Prices: Yahoo Finance chart feed (no key; covers stocks, ETFs and crypto as BTC-USD),
with CoinGecko (crypto) and Stooq (stocks) as backups. Prices may be delayed ~15 minutes."""
import datetime as dt
import json
import threading
import time
import urllib.parse
import urllib.request

from . import db

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Backer/3"
ASSETS = ("stock", "etf", "crypto", "fund", "cash")
_lock = threading.Lock()
COINGECKO_IDS = {"BTC": "bitcoin", "ETH": "ethereum", "SOL": "solana", "DOGE": "dogecoin", "XRP": "ripple", "ADA": "cardano",
                 "LTC": "litecoin", "USDC": "usd-coin", "USDT": "tether", "AVAX": "avalanche-2", "SHIB": "shiba-inu",
                 "MATIC": "matic-network", "POL": "polygon-ecosystem-token", "DOT": "polkadot", "LINK": "chainlink",
                 "BNB": "binancecoin", "TRX": "tron", "PEPE": "pepe", "SUI": "sui", "XLM": "stellar", "HBAR": "hedera-hashgraph"}


def _get(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json,text/csv,*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _yahoo_symbol(symbol, asset):
    s = symbol.upper().strip()
    if asset == "crypto" and not s.endswith("-USD"):
        s += "-USD"
    return s


def fetch_yahoo(symbol, asset):
    ys = _yahoo_symbol(symbol, asset)
    data = json.loads(_get("https://query1.finance.yahoo.com/v8/finance/chart/%s?range=1mo&interval=1d" % urllib.parse.quote(ys)))
    res = (data.get("chart") or {}).get("result") or []
    if not res:
        raise ValueError("Yahoo doesn't know %s" % ys)
    r = res[0]
    meta = r.get("meta") or {}
    price = meta.get("regularMarketPrice")
    if price is None:
        raise ValueError("No price for %s" % ys)
    closes = ((r.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    stamps = r.get("timestamp") or []
    hist = [[dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%d"), round(c, 6)] for ts, c in zip(stamps, closes) if c is not None]
    prev = meta.get("chartPreviousClose") if len(hist) < 2 else hist[-2][1]
    if hist and hist[-1][0] == dt.date.today().isoformat():
        prev = hist[-2][1] if len(hist) >= 2 else prev
    elif hist:
        prev = hist[-1][1]
    name = meta.get("longName") or meta.get("shortName") or symbol.upper()
    itype = (meta.get("instrumentType") or "").upper()
    kind = "crypto" if itype == "CRYPTOCURRENCY" else "etf" if itype in ("ETF",) else "fund" if itype == "MUTUALFUND" else "stock"
    return {"price": float(price), "prev_close": float(prev or price), "name": name.replace(" USD", ""), "history": hist, "kind": kind}


def fetch_coingecko(symbol):
    cid = COINGECKO_IDS.get(symbol.upper())
    if not cid:
        found = json.loads(_get("https://api.coingecko.com/api/v3/search?query=" + urllib.parse.quote(symbol)))
        coins = [c for c in found.get("coins", []) if c.get("symbol", "").upper() == symbol.upper()]
        if not coins:
            raise ValueError("CoinGecko doesn't know %s" % symbol)
        cid = coins[0]["id"]
    d = json.loads(_get("https://api.coingecko.com/api/v3/simple/price?ids=%s&vs_currencies=usd&include_24hr_change=true" % cid))[cid]
    price = float(d["usd"])
    chg = float(d.get("usd_24h_change") or 0)
    return {"price": price, "prev_close": price / (1 + chg / 100.0) if chg > -100 else price, "name": cid.replace("-", " ").title(),
            "history": [], "kind": "crypto"}


def fetch_stooq(symbol):
    txt = _get("https://stooq.com/q/l/?s=%s.us&f=sd2t2ohlcv&h&e=csv" % urllib.parse.quote(symbol.lower()))
    lines = [l for l in txt.strip().splitlines() if l]
    if len(lines) < 2:
        raise ValueError("Stooq has no %s" % symbol)
    head = lines[0].split(",")
    row = dict(zip(head, lines[1].split(",")))
    close = float(row["Close"])
    return {"price": close, "prev_close": float(row.get("Open") or close), "name": symbol.upper(), "history": [], "kind": "stock"}


def fetch(symbol, asset):
    errors = []
    tries = [fetch_yahoo] + ([lambda s, a: fetch_coingecko(s)] if asset == "crypto" else [lambda s, a: fetch_stooq(s)])
    for fn in tries:
        try:
            return fn(symbol, asset)
        except Exception as e:  # network down, symbol unknown, feed changed
            errors.append(str(e)[:200])
    print("  Price lookup failed for %s: %s" % (symbol.upper(), "; ".join(errors)[:300]))
    raise ValueError("Couldn't get a price for %s. Check the symbol and your internet connection." % symbol.upper())


def _key(asset, symbol):
    return "%s:%s" % ("crypto" if asset == "crypto" else "sec", symbol.upper())


def cached(asset, symbol):
    return db.q1("SELECT * FROM prices WHERE key=?", (_key(asset, symbol),))


def refresh(force=False, max_age_min=10):
    """Update prices for everything you hold or watch. Safe to call often; skips fresh prices."""
    if not _lock.acquire(blocking=False):
        return {"updated": 0, "errors": [], "busy": True}
    try:
        rows = db.q("SELECT DISTINCT symbol, asset FROM holdings WHERE asset != 'cash'")
        now = dt.datetime.now()
        updated, errors = 0, []
        for r in rows:
            c = cached(r["asset"], r["symbol"])
            if c and not force and c["updated_at"]:
                try:
                    age = (now - dt.datetime.strptime(c["updated_at"], "%Y-%m-%d %H:%M:%S")).total_seconds() / 60
                    if age < max_age_min:
                        continue
                except ValueError:
                    pass
            try:
                p = fetch(r["symbol"], r["asset"])
                hist = json.dumps(p["history"]) if p["history"] else (c["history"] if c else "")
                db.run("INSERT INTO prices(key, price, prev_close, name, history, updated_at) VALUES (?,?,?,?,?,?) "
                       "ON CONFLICT(key) DO UPDATE SET price=excluded.price, prev_close=excluded.prev_close, "
                       "name=CASE WHEN excluded.name != '' THEN excluded.name ELSE prices.name END, history=excluded.history, "
                       "updated_at=excluded.updated_at",
                       (_key(r["asset"], r["symbol"]), p["price"], p["prev_close"], p["name"], hist, now.strftime("%Y-%m-%d %H:%M:%S")))
                db.run("UPDATE holdings SET name=? WHERE symbol=? AND asset=? AND (name='' OR name IS NULL)", (p["name"], r["symbol"], r["asset"]))
                updated += 1
                time.sleep(0.15)
            except Exception as e:
                errors.append(str(e)[:200])
        sync_account_balances()
        if updated:
            db.set_setting("prices_updated", now.strftime("%Y-%m-%d %H:%M"))
        return {"updated": updated, "errors": errors}
    finally:
        _lock.release()


def lookup(symbol, asset):
    symbol = (symbol or "").strip().upper().replace("$", "")
    if not symbol:
        raise ValueError("Type a ticker like AAPL, VOO or BTC.")
    if asset == "crypto":
        symbol = symbol.replace("-USD", "")
    p = fetch(symbol, asset or "stock")
    return {"symbol": symbol, "name": p["name"], "price": p["price"], "kind": p["kind"] if asset != "crypto" else "crypto"}


def _value(h):
    if h["asset"] == "cash":
        return h["quantity"], h["quantity"], None
    c = cached(h["asset"], h["symbol"])
    if c and c["price"] is not None:
        return h["quantity"] * c["price"], h["quantity"] * (c["prev_close"] or c["price"]), c
    known = h["market_value"] or h["cost_basis"] or 0  # no price yet: show what you paid, not a total loss
    return known, known, None


def sync_account_balances():
    """Manual investment accounts: balance = what your holdings are worth right now."""
    for a in db.q("SELECT id FROM accounts WHERE kind IN ('investment','retirement') AND source != 'simplefin'"):
        hs = db.q("SELECT * FROM holdings WHERE account_id=?", (a["id"],))
        if not hs:
            continue
        total = sum(_value(h)[0] for h in hs)
        db.run("UPDATE accounts SET balance=?, balance_date=? WHERE id=?", (round(total, 2), dt.date.today().isoformat(), a["id"]))


def portfolio():
    accts = {a["id"]: a for a in db.q("SELECT * FROM accounts WHERE kind IN ('investment','retirement')")}
    hs = db.q("SELECT * FROM holdings ORDER BY asset, symbol")
    rows, alloc = [], {}
    total = prev_total = cost_total = 0.0
    hist_by_day = {}
    for h in hs:
        val, prev_val, c = _value(h)
        held = h["quantity"] > 0 or h["asset"] == "cash"
        price = c["price"] if c else (h["market_value"] / h["quantity"] if h["quantity"] and h["market_value"] else None)
        r = dict(h, price=price, value=round(val, 2), day_change=round(val - prev_val, 2),
                 day_pct=round((val / prev_val - 1) * 100, 2) if prev_val else 0,
                 gain=round(val - h["cost_basis"], 2) if h["cost_basis"] and price is not None else None,
                 gain_pct=round((val / h["cost_basis"] - 1) * 100, 2) if h["cost_basis"] and price is not None else None,
                 account_name=(accts.get(h["account_id"]) or {}).get("name", ""), watch=not held,
                 price_updated=c["updated_at"] if c else "", name=h["name"] or (c["name"] if c else h["symbol"]))
        rows.append(r)
        if held:
            total += val
            prev_total += prev_val
            if h["cost_basis"]:
                cost_total += h["cost_basis"]
            alloc[h["asset"]] = alloc.get(h["asset"], 0) + val
            if c and c["history"]:
                for d, close in json.loads(c["history"]):
                    hist_by_day.setdefault(d, 0)
                    hist_by_day[d] += close * h["quantity"]
    # SimpleFIN investment accounts without holdings still count
    for a in accts.values():
        if a["source"] == "simplefin" and not any(h["account_id"] == a["id"] for h in hs):
            total += a["balance"]
            prev_total += a["balance"]
            alloc["other"] = alloc.get("other", 0) + a["balance"]
    history = [{"date": d, "value": round(v, 2)} for d, v in sorted(hist_by_day.items())]
    held_with_cost = [r for r in rows if not r["watch"] and r["cost_basis"]]
    movers = sorted([r for r in rows if not r["watch"] and r["asset"] != "cash"], key=lambda r: -abs(r["day_pct"]))[:3]
    return {"total": round(total, 2), "day_change": round(total - prev_total, 2),
            "day_pct": round((total / prev_total - 1) * 100, 2) if prev_total else 0,
            "cost": round(cost_total, 2), "gain": round(sum(r["value"] for r in held_with_cost) - cost_total, 2) if cost_total else None,
            "gain_pct": round((sum(r["value"] for r in held_with_cost) / cost_total - 1) * 100, 2) if cost_total else None,
            "allocation": [{"asset": k, "value": round(v, 2), "pct": round(v / total * 100, 1) if total else 0}
                           for k, v in sorted(alloc.items(), key=lambda kv: -kv[1])],
            "holdings": [r for r in rows if not r["watch"]], "watchlist": [r for r in rows if r["watch"]],
            "accounts": list(accts.values()), "history": history, "movers": movers,
            "updated": db.setting("prices_updated")}


def save_holding(body):
    sym = (body.get("symbol") or "").strip().upper().replace("$", "")
    asset = body.get("asset") if body.get("asset") in ASSETS else "stock"
    if asset == "crypto":
        sym = sym.replace("-USD", "")
    if asset == "cash":
        sym = sym or "CASH"
    if not sym:
        raise ValueError("Add a ticker (like AAPL or BTC).")
    acct = body.get("account_id")
    if body.get("new_account"):
        import uuid
        acct = "acct:" + uuid.uuid4().hex[:10]
        db.run("INSERT INTO accounts(id, name, org, kind, source, balance, balance_date) VALUES (?,?,?,?, 'manual', 0, ?)",
               (acct, body["new_account"].strip() or "Investments", body.get("new_org", ""),
                db.account_kind_for(body["new_account"], "investment"), dt.date.today().isoformat()))
    if not acct or not db.q1("SELECT id FROM accounts WHERE id=?", (acct,)):
        raise ValueError("Pick which account holds it.")
    qty = float(body.get("quantity") or 0)
    cost = float(body.get("cost_basis") or 0)
    if body.get("avg_price") and not cost:
        cost = float(body["avg_price"]) * qty
    vals = (acct, sym, asset, body.get("name", ""), qty, round(cost, 2))
    if body.get("id"):
        db.run("UPDATE holdings SET account_id=?, symbol=?, asset=?, name=?, quantity=?, cost_basis=? WHERE id=?", vals + (body["id"],))
    else:
        db.run("INSERT INTO holdings(account_id, symbol, asset, name, quantity, cost_basis) VALUES (?,?,?,?,?,?)", vals)
    threading.Thread(target=lambda: refresh(force=False), daemon=True).start()
    return {"ok": True, "account_id": acct}


def import_simplefin_holdings(account_id, holdings):
    """SimpleFIN brokerage accounts can include holdings (symbol, shares, market_value, cost_basis)."""
    seen = []
    for h in holdings or []:
        sym = (h.get("symbol") or "").upper().strip()
        if not sym:
            continue
        ext = str(h.get("id") or sym)
        seen.append(ext)
        shares = float(h.get("shares") or 0)
        mv = float(h.get("market_value") or 0)
        cost = float(h.get("cost_basis") or 0)
        desc = (h.get("description") or "").upper()
        asset = "crypto" if ("CRYPTO" in desc or sym in COINGECKO_IDS) else "etf" if " ETF" in desc else "stock"
        if sym in ("CASH", "USD", "SPAXX", "FDRXX", "CORE"):
            asset = "cash"
            shares = mv
        old = db.q1("SELECT id FROM holdings WHERE account_id=? AND external_id=?", (account_id, ext))
        if old:
            db.run("UPDATE holdings SET quantity=?, market_value=?, cost_basis=?, name=? WHERE id=?",
                   (shares, mv, cost, h.get("description") or sym, old["id"]))
        else:
            db.run("INSERT INTO holdings(account_id, symbol, asset, name, quantity, cost_basis, source, external_id, market_value) "
                   "VALUES (?,?,?,?,?,?, 'simplefin', ?, ?)", (account_id, sym, asset, h.get("description") or sym, shares, cost, ext, mv))
    if seen:
        marks = ",".join("?" * len(seen))
        db.run("DELETE FROM holdings WHERE account_id=? AND source='simplefin' AND external_id NOT IN (%s)" % marks, [account_id] + seen)


_started = {"v": False}


def start_auto_refresh(every_min=15):
    if _started["v"]:
        return
    _started["v"] = True

    def loop():
        while True:
            try:
                if db.q1("SELECT id FROM holdings LIMIT 1"):
                    refresh()
            except Exception:
                pass
            time.sleep(every_min * 60)
    threading.Thread(target=loop, daemon=True).start()

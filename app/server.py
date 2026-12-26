"""Backer local server. Run from the Backer folder:  python -m app.server
Only listens on this computer (127.0.0.1) — nothing is reachable from the internet.
"""
import datetime as dt
import base64
import ctypes
import hashlib
import http.client
import json
import re
import time
import os
import socket
import subprocess
import sys
import threading
import traceback
import urllib.parse
import urllib.request
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import db, categorize, importer, insights, simplefin, transfers, plan, ai, system, income, invest
from . import watch, deals, offers, actions, retire, history, mcpb, futures, secure, demo

HOST = "127.0.0.1"
PORT = int(os.environ.get("BACKER_PORT", "5757"))
WEB_DIR = os.path.join(db.APP_DIR, "web")
VERSION = "6.2.0"


def _date(s, fallback):
    try:
        return dt.datetime.strptime(s, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return fallback


# ---------------- API handlers ----------------

def api_dashboard(qs, body):
    t = insights.today()
    month_start = t.replace(day=1)
    return {
        "safe": insights.safe_to_spend(),
        "month": insights.month_summary(),
        "heatmap": insights.daily_spending(91),
        "merchants": insights.top_merchants(month_start, t),
        "accounts": insights.accounts(),
        "networth": insights.net_worth_history(180), "networth_month": insights.net_worth_change(month_start),
        "recent": db.q("SELECT t.*, a.name AS account_name FROM transactions t LEFT JOIN accounts a ON a.id=t.account_id "
                       "ORDER BY t.date DESC, t.created_at DESC LIMIT 8"),
        "subs_untracked": len([s for s in insights.detect_subscriptions() if not s["tracked"] and not s["stopped"]]),
        "sync": {"connected": bool(db.setting("simplefin_access_url")), "last": db.setting("last_sync"),
                 "result": db.setting("last_sync_result")},
        "uncategorized": db.q1("SELECT COUNT(*) AS n FROM transactions WHERE category='Uncategorized'")["n"],
        "tx_count": db.q1("SELECT COUNT(*) AS n FROM transactions")["n"],
        **_dashboard_v2(),
    }


def _dashboard_v2():
    out = {}
    try:
        f = plan.forecast(30)
        out["forecast"] = {k: f[k] for k in ("low", "low_date", "first_negative", "first_under_cushion", "end", "burn", "cushion")}
        out["forecast"]["points"] = [{"date": p["date"], "balance": p["balance"]} for p in f["points"]]
    except Exception:
        traceback.print_exc()
    td = insights.today()
    nxt = income.expected_paychecks(td, td + dt.timedelta(days=60))
    out["next_pay"] = nxt[0] if nxt else None
    out["paydays"] = nxt[:4]
    try:
        p = invest.portfolio()
        out["invest"] = {k: p[k] for k in ("total", "day_change", "day_pct", "gain", "gain_pct", "updated")}
        out["invest"]["has"] = bool(p["holdings"] or p["accounts"])
    except Exception:
        traceback.print_exc()
    b = plan.budgets()["budgets"]
    out["budget_alerts"] = [x for x in b if x["status"] != "ok"][:4]
    out["budgets_count"] = len(b)
    w = plan.wishlist()["items"]
    out["wish_ready"] = [x for x in w if x["status"] == "waiting" and x["ready"]][:3]
    gl = plan.goals()["goals"]
    out["goals"] = [x for x in gl if not x["done_at"]][:3]
    return out


def api_transactions(qs, body):
    where, params = [], []
    if qs.get("q"):
        where.append("(UPPER(t.description) LIKE ? OR UPPER(t.payee) LIKE ? OR UPPER(t.notes) LIKE ?)")
        like = "%" + qs["q"].upper() + "%"
        params += [like, like, like]
    if qs.get("account"):
        where.append("t.account_id = ?")
        params.append(qs["account"])
    if qs.get("category"):
        where.append("t.category = ?")
        params.append(qs["category"])
    if qs.get("start"):
        where.append("t.date >= ?")
        params.append(qs["start"])
    if qs.get("end"):
        where.append("t.date <= ?")
        params.append(qs["end"])
    if qs.get("flow") == "out":
        where.append("t.amount < 0")
    elif qs.get("flow") == "in":
        where.append("t.amount > 0")
    w = (" WHERE " + " AND ".join(where)) if where else ""
    limit = min(int(qs.get("limit", 200)), 2000)
    offset = int(qs.get("offset", 0))
    rows = db.q("SELECT t.*, a.name AS account_name FROM transactions t LEFT JOIN accounts a ON a.id=t.account_id" + w +
                " ORDER BY t.date DESC, t.created_at DESC LIMIT ? OFFSET ?", params + [limit, offset])
    tot = db.q1("SELECT COUNT(*) AS n, COALESCE(SUM(CASE WHEN amount<0 THEN amount END),0) AS outflow, "
                "COALESCE(SUM(CASE WHEN amount>0 THEN amount END),0) AS inflow FROM transactions t" + w, params)
    return {"rows": rows, "total": tot["n"], "outflow": round(-tot["outflow"], 2), "inflow": round(tot["inflow"], 2)}


def api_tx_add(qs, body):
    acct = body.get("account_id")
    if not db.q1("SELECT id FROM accounts WHERE id=?", (acct,)):
        raise ValueError("Pick an account.")
    amount = float(body.get("amount") or 0)
    if body.get("type", "out") == "out":
        amount = -abs(amount)
    else:
        amount = abs(amount)
    if amount == 0:
        raise ValueError("Enter an amount.")
    desc = (body.get("description") or "").strip() or "Cash"
    cat = body.get("category") or categorize.guess(desc, desc, amount)
    tid = "man:" + uuid.uuid4().hex[:16]
    date = _date(body.get("date"), insights.today()).isoformat()
    db.run("INSERT INTO transactions(id, account_id, date, amount, description, payee, category, category_locked, source, notes) "
           "VALUES (?,?,?,?,?,?,?,?, 'manual', ?)",
           (tid, acct, date, amount, desc, desc, cat, 1 if body.get("category") else 0, body.get("notes", "")))
    acc = db.q1("SELECT source FROM accounts WHERE id=?", (acct,))
    if acc and acc["source"] == "manual":
        db.run("UPDATE accounts SET balance = balance + ? WHERE id=?", (amount, acct))
    return {"ok": True, "id": tid}


def api_tx_update(qs, body):
    tid = body["id"]
    tx = db.q1("SELECT * FROM transactions WHERE id=?", (tid,))
    if not tx:
        raise ValueError("Transaction not found.")
    changed = 0
    if "notes" in body:
        db.run("UPDATE transactions SET notes=? WHERE id=?", (body["notes"], tid))
    if body.get("category"):
        cat = body["category"]
        db.run("UPDATE transactions SET category=?, category_locked=1 WHERE id=?", (cat, tid))
        if body.get("apply_rule"):
            pattern = (body.get("pattern") or categorize.merchant_key(tx["payee"], tx["description"])).strip().upper()
            if pattern:
                db.run("DELETE FROM rules WHERE UPPER(pattern)=? AND created_by='user'", (pattern,))
                db.run("INSERT INTO rules(pattern, category, created_by) VALUES (?,?, 'user')", (pattern, cat))
                categorize.invalidate()
                same = [r["id"] for r in db.q("SELECT id, payee, description FROM transactions WHERE category_locked=0 AND category != ?", (cat,))
                        if categorize.matches(pattern, r["payee"], r["description"])]
                db.run_many("UPDATE transactions SET category=? WHERE id=?", [(cat, i) for i in same])
                changed = len(same)
    return {"ok": True, "also_changed": changed}


def api_tx_delete(qs, body):
    tx = db.q1("SELECT t.*, a.source AS asrc FROM transactions t LEFT JOIN accounts a ON a.id=t.account_id WHERE t.id=?",
               (body["id"],))
    if tx and tx["asrc"] == "manual":
        db.run("UPDATE accounts SET balance = balance - ? WHERE id=?", (tx["amount"], tx["account_id"]))
    db.run("DELETE FROM transactions WHERE id=?", (body["id"],))
    return {"ok": True}


def api_categories(qs, body):
    return {"categories": db.q("SELECT c.*, (SELECT COUNT(*) FROM transactions t WHERE t.category=c.name) AS used "
                               "FROM categories c ORDER BY kind DESC, name")}


def api_category_save(qs, body):
    name = (body.get("name") or "").strip()
    if not name:
        raise ValueError("Give the category a name.")
    db.run("INSERT INTO categories(name, kind, color) VALUES (?,?,?) ON CONFLICT(name) DO UPDATE SET kind=excluded.kind, "
           "color=excluded.color", (name, body.get("kind", "expense"), body.get("color", "#8a8f98")))
    categorize.reset_kind_cache()
    return {"ok": True}


def api_rules(qs, body):
    return {"rules": db.q("SELECT * FROM rules ORDER BY created_by DESC, category, pattern")}


def api_rule_save(qs, body):
    pattern = (body.get("pattern") or "").strip().upper()
    if not pattern or not body.get("category"):
        raise ValueError("A rule needs text to match and a category.")
    db.run("DELETE FROM rules WHERE UPPER(pattern)=? AND created_by='user'", (pattern,))
    db.run("INSERT INTO rules(pattern, category, created_by) VALUES (?,?, 'user')", (pattern, body["category"]))
    categorize.invalidate()
    n = categorize.recategorize_all()
    return {"ok": True, "rechecked": n}


def api_rule_delete(qs, body):
    db.run("DELETE FROM rules WHERE id=?", (body["id"],))
    categorize.invalidate()
    categorize.recategorize_all()
    return {"ok": True}


def api_recategorize(qs, body):
    categorize.invalidate()
    return {"ok": True, "rechecked": categorize.recategorize_all()}


def api_accounts(qs, body):
    return {"accounts": db.q("SELECT a.*, (SELECT COUNT(*) FROM transactions t WHERE t.account_id=a.id) AS tx_count, "
                             "(SELECT MAX(date) FROM transactions t WHERE t.account_id=a.id) AS last_tx FROM accounts a "
                             "ORDER BY hidden, kind, name"), "name": db.setting("your_name", "")}


def api_account_save(qs, body):
    name = (body.get("name") or "").strip()
    if not name:
        raise ValueError("Give the account a name.")
    bal = float(body.get("balance") or 0)
    kind = body.get("kind", "cash")
    if kind == "credit" and bal > 0 and body.get("owed_positive", True):
        bal = -bal  # you type what you owe; Backer stores it as negative
    if body.get("id"):
        db.run("UPDATE accounts SET name=?, org=?, kind=?, balance=?, balance_date=?, hidden=? WHERE id=?",
               (name, body.get("org", ""), kind, bal, insights.today().isoformat(), 1 if body.get("hidden") else 0,
                body["id"]))
        return {"ok": True, "id": body["id"]}
    aid = "acct:" + uuid.uuid4().hex[:10]
    db.run("INSERT INTO accounts(id, name, org, kind, source, balance, balance_date) VALUES (?,?,?,?,?,?,?)",
           (aid, name, body.get("org", ""), kind, body.get("source", "csv"), bal, insights.today().isoformat()))
    return {"ok": True, "id": aid}


def api_account_delete(qs, body):
    db.run("DELETE FROM transactions WHERE account_id=?", (body["id"],))
    db.run("DELETE FROM accounts WHERE id=?", (body["id"],))
    return {"ok": True}


def api_bills(qs, body):
    t = insights.today()
    start = _date(qs.get("start"), t.replace(day=1))
    end = _date(qs.get("end"), (start.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1))
    bills = [insights.resolve_due_day(b) for b in db.q("SELECT * FROM bills ORDER BY active DESC, name")]
    monthly_cost = sum(b["amount"] * (1 if b["cadence"] == "monthly" else 52 / 12.0 if b["cadence"] == "weekly" else 1 / 12.0)
                       for b in bills if b["active"])
    return {"bills": bills, "calendar": insights.bills_calendar(start, end), "monthly_cost": round(monthly_cost, 2),
            "start": start.isoformat(), "end": end.isoformat()}


def api_bill_save(qs, body):
    name = (body.get("name") or "").strip()
    if not name:
        raise ValueError("Give the bill a name.")
    vals = (name, float(body.get("amount") or 0), body.get("cadence", "monthly"), int(body.get("due_day") or 0),
            int(body.get("due_month") or 1), (body.get("match") or name).strip().upper(),
            body.get("category", "Subscriptions"), 0 if body.get("active") is False else 1)
    if body.get("id"):
        db.run("UPDATE bills SET name=?, amount=?, cadence=?, due_day=?, due_month=?, match=?, category=?, active=? WHERE id=?",
               vals + (body["id"],))
    else:
        db.run("INSERT INTO bills(name, amount, cadence, due_day, due_month, match, category, active) VALUES (?,?,?,?,?,?,?,?)",
               vals)
    return {"ok": True}


def api_bill_delete(qs, body):
    db.run("DELETE FROM bills WHERE id=?", (body["id"],))
    return {"ok": True}


def api_subscriptions(qs, body):
    return {"subscriptions": insights.detect_subscriptions()}


def api_income(qs, body):
    r = income.report()
    r["shifts"] = income.shifts()
    return r


def api_income_source_save(qs, body):
    return income.save_source(body)


def api_income_source_delete(qs, body):
    db.run("DELETE FROM income_sources WHERE id=?", (body["id"],))
    if body.get("with_shifts"):
        db.run("DELETE FROM games WHERE source_id=?", (body["id"],))
    return {"ok": True}


def api_invest(qs, body):
    return invest.portfolio()


def api_invest_refresh(qs, body):
    if demo.on():
        return invest.portfolio()
    r = invest.refresh(force=not body.get("if_stale"))
    p = invest.portfolio()
    p["refresh"] = r
    return p


def api_invest_lookup(qs, body):
    return invest.lookup(body.get("symbol"), body.get("asset"))


def api_invest_save(qs, body):
    return invest.save_holding(body)


def api_invest_delete(qs, body):
    db.run("DELETE FROM holdings WHERE id=?", (body["id"],))
    invest.sync_account_balances()
    return {"ok": True}


def api_import_preview(qs, body):
    if body.get("lines") is not None:
        st = importer.parse_statement(body["lines"])
        r = importer.preview_rows(st["rows"], st["suggest"], False, st["skipped"])
        r["kind"] = "pdf"
        r["signs_guessed"] = not st["signed"] and not st["credit"]
        return r
    if body.get("rows") is not None:
        return importer.preview_rows(body["rows"], body.get("suggest"), bool(body.get("credit")))
    return importer.preview(body.get("csv", ""), body.get("account_id"), body.get("mapping"))


def api_import_commit(qs, body):
    acct_id = body.get("account_id")
    new = body.get("new_account")
    if new:
        acct_id = api_account_save({}, {"name": new.get("name"), "org": new.get("org", ""), "kind": new.get("kind", "cash"),
                                         "balance": new.get("balance") or 0, "source": "csv"})["id"]
    if body.get("lines") is not None:
        rows = importer.parse_statement(body["lines"])["rows"]
        r = importer.commit_rows(rows, acct_id, bool(body.get("flip")))
    elif body.get("rows") is not None:
        r = importer.commit_rows(body["rows"], acct_id, bool(body.get("flip")))
    else:
        r = importer.commit(body.get("csv", ""), acct_id, bool(body.get("flip")), body.get("mapping"))
    r["account_id"] = acct_id
    r["transfers"] = transfers.match_transfers()
    return r


def api_settings(qs, body):
    return {"reserve_credit": db.setting("reserve_credit") == "1", "cushion": float(db.setting("cushion", "0") or 0),
            "reserve_goals": db.setting("reserve_goals") == "1", "pay_lag_days": int(db.setting("pay_lag_days", "7") or 7),
            "pay_per_shift": db.setting("pay_per_shift"), "cooloff_hours": float(db.setting("cooloff_hours", "48") or 48),
            "ai_enabled": ai.enabled(), "ai_model": db.setting("ai_model"), "ai_fast_model": db.setting("ai_fast_model"),
            "phone_access": db.setting("phone_access") == "1", "phone_pin_set": bool(db.setting("phone_pin_hash")), "phones": secure.phones(),
            "phone_url": "http://%s:%d" % (system.lan_ip(), PORT), "phone_active": SERVER_HOST == "0.0.0.0",
            "backups": system.list_backups()[:5], "windows": system.IS_WINDOWS,
            "simplefin_connected": bool(db.setting("simplefin_access_url")), "last_sync": db.setting("last_sync"),
            "last_sync_result": db.setting("last_sync_result"), "data_path": db.DB_PATH, "version": VERSION,
            "ai_provider": db.setting("ai_provider", "claude"), "ai_key_set": bool(db.setting("ai_key")),
            "ollama_url": db.setting("ollama_url"), "ollama_model": db.setting("ollama_model"),
            "cash_week": db.setting("cash_week"),
            "hourly_override": db.setting("hourly_override"), "weather_notify": db.setting("weather_notify", "1") == "1",
            "your_name": db.setting("your_name", ""), "wage": watch.wage()}


def api_settings_save(qs, body):
    if demo.on() and any(k in body for k in PC_ONLY_SETTINGS):
        raise ValueError("This is the sample-data copy, so that part is turned off. It works in the real Backer.")
    for k in ("reserve_credit", "reserve_goals"):
        if k in body:
            db.set_setting(k, "1" if body[k] else "0")
    if "cushion" in body:
        db.set_setting("cushion", float(body["cushion"] or 0))
    if "pay_lag_days" in body:
        db.set_setting("pay_lag_days", int(body["pay_lag_days"] or 7))
    if "pay_per_shift" in body:
        v = str(body["pay_per_shift"] or "").strip()
        db.set_setting("pay_per_shift", v)
    if "cooloff_hours" in body:
        db.set_setting("cooloff_hours", float(body["cooloff_hours"] or 48))
    if body.get("ai_key"):
        db.set_setting("ai_key", body["ai_key"].strip())
    if body.get("ai_key_clear"):
        db.set_setting("ai_key", "")
    for k in ("ai_model", "ai_fast_model"):
        if body.get(k):
            db.set_setting(k, body[k].strip())
    if body.get("ai_provider") in ("claude", "local"):
        db.set_setting("ai_provider", body["ai_provider"])
    if body.get("ollama_url"):
        db.set_setting("ollama_url", secure.local_url(str(body["ollama_url"]).strip()))
    for k in ("ollama_model", "cash_week", "hourly_override", "your_name"):
        if k in body:
            db.set_setting(k, str(body[k] or "").strip())
    if "weather_notify" in body:
        db.set_setting("weather_notify", "1" if body["weather_notify"] else "0")
    if body.get("phone_pin"):
        pin = str(body["phone_pin"]).strip()
        secure.check_new_pin(pin)
        db.set_setting("phone_pin_hash", secure.hash_pin(pin))
        secure.sign_out_all()  # a new PIN means every phone signs in again
    if "phone_access" in body:
        if body["phone_access"] and not db.setting("phone_pin_hash"):
            raise ValueError("Set a PIN first.")
        db.set_setting("phone_access", "1" if body["phone_access"] else "0")
        if not body["phone_access"]:
            secure.sign_out_all()
    return {"ok": True}


# ---- v2 ----

def api_forecast(qs, body):
    return plan.forecast(int(qs.get("days", 45)), qs.get("burn") or None)


def api_games(qs, body):
    return {"games": plan.games(), "per_shift": round(plan.pay_per_shift(), 2),
            "lag": int(db.setting("pay_lag_days", "7") or 7)}


def api_game_save(qs, body):
    if body.get("id"):
        if "plan" in body and len(body) == 2:
            db.run("UPDATE games SET plan=? WHERE id=?", (1 if body["plan"] else 0, body["id"]))
        else:
            db.run("UPDATE games SET date=?, opponent=?, kind=?, plan=?, tbd=0, note=?, source_id=? WHERE id=?",
                   (body["date"], body["opponent"], body.get("kind", "regular"), 1 if body.get("plan") else 0, body.get("note", ""),
                    int(body.get("source_id") or 0), body["id"]))
    else:
        if not body.get("date") or not body.get("opponent"):
            raise ValueError("A game needs a date and an opponent / event name.")
        db.run("INSERT INTO games(date, opponent, kind, plan, note, source_id) VALUES (?,?,?,?,?,?)",
               (body["date"], body["opponent"], body.get("kind", "other"), 1 if body.get("plan") else 0, body.get("note", ""),
                int(body.get("source_id") or 0)))
    return {"ok": True}


def api_game_delete(qs, body):
    db.run("DELETE FROM games WHERE id=?", (body["id"],))
    return {"ok": True}


def api_budgets(qs, body):
    return plan.budgets()


def api_budget_save(qs, body):
    plan.save_budget(body.get("category"), body.get("amount"))
    return {"ok": True}


def api_goals(qs, body):
    return plan.goals()


def api_goal_save(qs, body):
    plan.save_goal(body)
    return {"ok": True}


def api_goal_add(qs, body):
    return plan.add_to_goal(body["id"], body.get("amount"))


def api_goal_delete(qs, body):
    db.run("DELETE FROM goals WHERE id=?", (body["id"],))
    return {"ok": True}


def api_wishlist(qs, body):
    return plan.wishlist()


def api_wish_add(qs, body):
    plan.add_wish(body)
    return {"ok": True}


def api_wish_target(qs, body):
    db.run("UPDATE wishlist SET target=?, link=COALESCE(?, link) WHERE id=?",
           (float(body.get("target") or 0), secure.safe_link(body["link"]) if "link" in body else None, body["id"]))
    deals.write_watch_file()
    return {"ok": True}


def api_wish_decide(qs, body):
    plan.decide_wish(body["id"], body["status"], body.get("paid"))
    return {"ok": True}


def api_wish_delete(qs, body):
    db.run("DELETE FROM wishlist WHERE id=?", (body["id"],))
    return {"ok": True}


def api_payoff(qs, body):
    return plan.payoff_plan()


def api_payoff_save(qs, body):
    plan.save_payoff(body)
    return plan.payoff_plan()


def api_payoff_try(qs, body):
    return plan.payoff_plan(body)


def api_transfers(qs, body):
    return {"pairs": transfers.pairs()}


def api_transfers_match(qs, body):
    return {"matched": transfers.match_transfers()}


def api_transfer_unlink(qs, body):
    transfers.unlink(body["transfer_id"])
    return {"ok": True}


def api_ai_ask(qs, body):
    return ai.ask(body.get("question"))


def api_ai_history(qs, body):
    return {"messages": ai.chat_history(), "enabled": ai.enabled()}


def api_ai_clear(qs, body):
    ai.clear_chat()
    return {"ok": True}


def api_ai_categorize(qs, body):
    return ai.ai_categorize()


def api_ai_receipt(qs, body):
    return ai.read_receipt(body.get("image", ""), body.get("media_type", ""))


def api_ai_statement(qs, body):
    return ai.read_statement("\n".join(body.get("lines") or []))


def api_ai_report(qs, body):
    return ai.report_card(body.get("month"))


def api_backup(qs, body):
    return system.backup()


def api_shortcuts(qs, body):
    return system.shortcut_status()


def api_shortcut_set(qs, body):
    return system.set_shortcut(body.get("which"), bool(body.get("on")))


def api_find_data(qs, body):
    return {"found": system.find_other_data(), "mine": db.stats(db.DB_PATH)}


def api_use_data(qs, body):
    return system.adopt_data(body.get("path", ""))


def api_phone_code(qs, body):
    if db.setting("phone_access") != "1" or not db.setting("phone_pin_hash"):
        raise ValueError("Set a PIN and turn on phone access first.")
    return secure.new_code()


def api_phone_signout(qs, body):
    secure.sign_out_all()
    return {"ok": True}


def api_version(qs, body):
    return {"version": VERSION, "demo": demo.on()}


def api_demo_open(qs, body):
    """Open the sample-data copy next to this one. It is a separate program with its own throwaway folder."""
    subprocess.Popen([sys.executable, "-m", "app.demo"], cwd=db.ROOT_DIR, **({"creationflags": 0x08000000} if system.IS_WINDOWS else {}))
    return {"ok": True}


def api_quit(qs, body):
    threading.Timer(0.5, lambda: os._exit(0)).start()
    return {"ok": True}


def api_sf_connect(qs, body):
    simplefin.claim(body.get("token", ""))
    r = simplefin.sync(days_back=90)
    transfers.match_transfers()
    return r


def api_sf_sync(qs, body):
    r = simplefin.sync(days_back=int(body.get("days", 0)) or None)
    transfers.match_transfers()
    return r


def api_sf_disconnect(qs, body):
    db.set_setting("simplefin_access_url", "")
    return {"ok": True}


# ---------------- v4 ----------------

def _guard(fn, default=None):
    try:
        return fn()
    except Exception:
        traceback.print_exc()
        return default


def api_home(qs, body):
    """The extra pieces of the v4 Home screen."""
    t = insights.today()
    flows = db.q("SELECT a.account_id AS from_id, b.account_id AS to_id, -a.amount AS amount, a.date FROM transactions a "
                 "JOIN transactions b ON a.transfer_id=b.transfer_id AND a.id != b.id "
                 "WHERE a.amount < 0 AND a.transfer_id != '' AND a.date >= ? ORDER BY a.date DESC LIMIT 3",
                 ((t - dt.timedelta(days=10)).isoformat(),))
    acts = _guard(actions.build, {"actions": [], "count": 0})
    return {"weather": _guard(watch.weather), "cash": _guard(watch.cash_stack), "ghost": _guard(watch.ghost),
            "wage": watch.wage(), "actions": acts["actions"][:6], "actions_count": acts["count"],
            "radar_new": _guard(lambda: watch.radar()["new"], 0), "flows": flows,
            "account_recent": {a["id"]: db.q("SELECT id, date, amount, payee, description, category FROM transactions "
                                             "WHERE account_id=? ORDER BY date DESC, created_at DESC LIMIT 6", (a["id"],))
                               for a in insights.accounts()}}


def api_wage(qs, body):
    return watch.wage()


def api_radar(qs, body):
    return watch.radar(include_reviewed=qs.get("all") == "1")


def api_radar_mark(qs, body):
    return watch.mark_radar(body["key"], body["status"])


def api_recap(qs, body):
    return {"last": watch.recap(1), "this": watch.recap(0)}


def api_cash(qs, body):
    return watch.cash_stack()


def api_deals_stats(qs, body):
    return deals.deal_stats()


def api_deals_price(qs, body):
    return deals.record_price(body)


def api_offers(qs, body):
    return offers.offers()


def api_offer_save(qs, body):
    return offers.save(body)


def api_offer_delete(qs, body):
    return offers.delete(body["id"])


def api_offer_take(qs, body):
    return offers.take(body["id"])


def api_actions(qs, body):
    return actions.build()


def api_action_resolve(qs, body):
    return actions.resolve(body)


def api_retire(qs, body):
    return retire.summary()


def api_retire_add(qs, body):
    return retire.save_contribution(body)


def api_retire_set(qs, body):
    return retire.set_contribution(body)


def api_retire_settings(qs, body):
    return retire.save_settings(body)


def api_retire_dismiss(qs, body):
    db.run("INSERT OR REPLACE INTO actions(key, status) VALUES (?, 'dismissed')", ("rothsug:" + body["tx_id"],))
    return {"ok": True}


def api_fidelity(qs, body):
    return retire.import_fidelity(body)


COVERS_DIR = os.path.join(db.DATA_DIR, "covers")


def api_account_card(qs, body):
    """Card cover: a preset finish, your own colors, or your own picture."""
    aid = body["id"]
    a = db.q1("SELECT card FROM accounts WHERE id=?", (aid,))
    if not a:
        raise ValueError("That account is gone.")
    try:
        style = json.loads(a["card"] or "{}")
    except ValueError:
        style = {}
    for k in ("finish", "c1", "c2", "angle", "text", "pattern", "dim", "chip", "label"):
        if k in body.get("style", {}):
            style[k] = body["style"][k]
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", aid)
    if body.get("image"):
        m = re.match(r"data:image/(png|jpe?g|webp);base64,(.+)$", body["image"], re.S)
        if not m:
            raise ValueError("Use a PNG, JPG or WebP picture.")
        try:
            data = base64.b64decode(m.group(2), validate=True)
        except ValueError:
            raise ValueError("That picture is damaged. Try another one.")
        if len(data) > 4 * 1024 * 1024:
            raise ValueError("That picture is too big (4 MB max).")
        ext = secure.picture_kind(data)  # look inside the file; the name and label can lie
        if not ext:
            raise ValueError("Use a PNG, JPG or WebP picture.")
        os.makedirs(COVERS_DIR, exist_ok=True)
        for old in os.listdir(COVERS_DIR):
            if old.startswith(safe + "."):
                os.remove(os.path.join(COVERS_DIR, old))
        name = "%s.%s" % (safe, ext)
        with open(os.path.join(COVERS_DIR, name), "wb") as f:
            f.write(data)
        style["image"] = "/covers/%s?v=%d" % (name, int(time.time()))
        style["finish"] = "image"
    if body.get("clear_image") and style.get("image"):
        for old in (os.listdir(COVERS_DIR) if os.path.isdir(COVERS_DIR) else []):
            if old.startswith(safe + "."):
                os.remove(os.path.join(COVERS_DIR, old))
        style.pop("image", None)
        if style.get("finish") == "image":
            style["finish"] = ""
    if body.get("reset"):
        style = {}
    db.run("UPDATE accounts SET card=? WHERE id=?", (json.dumps(style), aid))
    return {"ok": True, "card": style}


def api_futures(qs, body):
    out = futures.inputs()
    out["wishes"] = [w for w in db.q("SELECT id, name, price FROM wishlist WHERE status='waiting' ORDER BY id DESC LIMIT 12")]
    return out


def api_card_backs(qs, body):
    return history.card_backs()


def api_flow(qs, body):
    return history.flow(qs.get("month"))


def api_timemachine(qs, body):
    return history.timemachine()


def api_mcp_info(qs, body):
    return mcpb.info()


def api_ollama(qs, body):
    return ai.ollama_models()


def housekeeping():
    """Small automatic updates that used to happen while a page loaded. Now they run after you save or sync something."""
    _guard(retire.sync_from_transactions)


ROUTES = {
    ("GET", "/api/home"): api_home,
    ("GET", "/api/wage"): api_wage,
    ("GET", "/api/radar"): api_radar,
    ("POST", "/api/radar/mark"): api_radar_mark,
    ("GET", "/api/recap"): api_recap,
    ("GET", "/api/cash"): api_cash,
    ("GET", "/api/deals/stats"): api_deals_stats,
    ("POST", "/api/deals/price"): api_deals_price,
    ("POST", "/api/wishlist/target"): api_wish_target,
    ("GET", "/api/offers"): api_offers,
    ("POST", "/api/offers/save"): api_offer_save,
    ("POST", "/api/offers/delete"): api_offer_delete,
    ("POST", "/api/offers/take"): api_offer_take,
    ("GET", "/api/actions"): api_actions,
    ("POST", "/api/actions/resolve"): api_action_resolve,
    ("GET", "/api/ai/ollama"): api_ollama,
    ("GET", "/api/cards/backs"): api_card_backs,
    ("GET", "/api/futures"): api_futures,
    ("GET", "/api/flow"): api_flow,
    ("GET", "/api/timemachine"): api_timemachine,
    ("GET", "/api/mcp/info"): api_mcp_info,
    ("GET", "/api/retire"): api_retire,
    ("POST", "/api/retire/add"): api_retire_add,
    ("POST", "/api/retire/set"): api_retire_set,
    ("POST", "/api/retire/settings"): api_retire_settings,
    ("POST", "/api/retire/dismiss"): api_retire_dismiss,
    ("POST", "/api/invest/fidelity"): api_fidelity,
    ("POST", "/api/accounts/card"): api_account_card,
    ("GET", "/api/dashboard"): api_dashboard,
    ("GET", "/api/transactions"): api_transactions,
    ("POST", "/api/transactions/add"): api_tx_add,
    ("POST", "/api/transactions/update"): api_tx_update,
    ("POST", "/api/transactions/delete"): api_tx_delete,
    ("GET", "/api/categories"): api_categories,
    ("POST", "/api/categories/save"): api_category_save,
    ("GET", "/api/rules"): api_rules,
    ("POST", "/api/rules/save"): api_rule_save,
    ("POST", "/api/rules/delete"): api_rule_delete,
    ("POST", "/api/recategorize"): api_recategorize,
    ("GET", "/api/accounts"): api_accounts,
    ("POST", "/api/accounts/save"): api_account_save,
    ("POST", "/api/accounts/delete"): api_account_delete,
    ("GET", "/api/bills"): api_bills,
    ("POST", "/api/bills/save"): api_bill_save,
    ("POST", "/api/bills/delete"): api_bill_delete,
    ("GET", "/api/subscriptions"): api_subscriptions,
    ("GET", "/api/income"): api_income,
    ("POST", "/api/income/source/save"): api_income_source_save,
    ("POST", "/api/income/source/delete"): api_income_source_delete,
    ("GET", "/api/invest"): api_invest,
    ("POST", "/api/invest/refresh"): api_invest_refresh,
    ("POST", "/api/invest/lookup"): api_invest_lookup,
    ("POST", "/api/invest/holding/save"): api_invest_save,
    ("POST", "/api/invest/holding/delete"): api_invest_delete,
    ("POST", "/api/import/preview"): api_import_preview,
    ("POST", "/api/import/commit"): api_import_commit,
    ("GET", "/api/settings"): api_settings,
    ("POST", "/api/settings/save"): api_settings_save,
    ("POST", "/api/simplefin/connect"): api_sf_connect,
    ("POST", "/api/simplefin/sync"): api_sf_sync,
    ("POST", "/api/simplefin/disconnect"): api_sf_disconnect,
    ("GET", "/api/forecast"): api_forecast,
    ("GET", "/api/games"): api_games,
    ("POST", "/api/games/save"): api_game_save,
    ("POST", "/api/games/delete"): api_game_delete,
    ("GET", "/api/budgets"): api_budgets,
    ("POST", "/api/budgets/save"): api_budget_save,
    ("GET", "/api/goals"): api_goals,
    ("POST", "/api/goals/save"): api_goal_save,
    ("POST", "/api/goals/add"): api_goal_add,
    ("POST", "/api/goals/delete"): api_goal_delete,
    ("GET", "/api/wishlist"): api_wishlist,
    ("POST", "/api/wishlist/add"): api_wish_add,
    ("POST", "/api/wishlist/decide"): api_wish_decide,
    ("POST", "/api/wishlist/delete"): api_wish_delete,
    ("GET", "/api/payoff"): api_payoff,
    ("POST", "/api/payoff/save"): api_payoff_save,
    ("POST", "/api/payoff/try"): api_payoff_try,
    ("GET", "/api/transfers"): api_transfers,
    ("POST", "/api/transfers/match"): api_transfers_match,
    ("POST", "/api/transfers/unlink"): api_transfer_unlink,
    ("POST", "/api/ai/ask"): api_ai_ask,
    ("GET", "/api/ai/history"): api_ai_history,
    ("POST", "/api/ai/clear"): api_ai_clear,
    ("POST", "/api/ai/categorize"): api_ai_categorize,
    ("POST", "/api/ai/receipt"): api_ai_receipt,
    ("POST", "/api/ai/report"): api_ai_report,
    ("POST", "/api/ai/statement"): api_ai_statement,
    ("POST", "/api/system/backup"): api_backup,
    ("GET", "/api/system/shortcuts"): api_shortcuts,
    ("POST", "/api/system/shortcut"): api_shortcut_set,
    ("POST", "/api/system/quit"): api_quit,
    ("GET", "/api/system/find-data"): api_find_data,
    ("POST", "/api/system/use-data"): api_use_data,
    ("GET", "/api/version"): api_version,
    ("POST", "/api/demo/open"): api_demo_open,
    ("POST", "/api/phone/code"): api_phone_code,
    ("POST", "/api/phone/signout"): api_phone_signout,
}

FILE_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
              ".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".png": "image/png", ".ico": "image/x-icon", ".txt": "text/plain; charset=utf-8"}
MB = 1024 * 1024
MAX_BODY = MB
BIGGER = {"/api/import/preview": 20 * MB, "/api/import/commit": 20 * MB, "/api/ai/statement": 20 * MB, "/api/invest/fidelity": 20 * MB,
          "/api/accounts/card": 8 * MB, "/api/ai/receipt": 12 * MB}

# Never from a phone, even a signed-in one
PC_ONLY = {"/api/system/quit", "/api/demo/open", "/api/system/shortcut", "/api/system/shortcuts", "/api/system/use-data",
           "/api/system/find-data", "/api/system/backup", "/api/simplefin/connect", "/api/simplefin/disconnect", "/api/phone/code",
           "/api/phone/signout", "/api/mcp/info", "/api/mcp/download", "/api/export.xlsx", "/api/ai/ollama"}
PC_ONLY_SETTINGS = ("phone_access", "phone_pin", "ai_key", "ai_key_clear", "ai_provider", "ai_model", "ai_fast_model", "ollama_url", "ollama_model")

CSP = ("default-src 'none'; script-src %s; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; "
       "connect-src 'self'; worker-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")

LOGIN_SCRIPT = """
const f = document.getElementById('f'), e = document.getElementById('e');
f.onsubmit = async ev => {
  ev.preventDefault(); e.textContent = '';
  try {
    const r = await fetch('/api/login', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Backer': '1' },
      body: JSON.stringify({ code: document.getElementById('code').value, pin: document.getElementById('pin').value }) });
    if (r.ok) { location.href = '/'; return; }
    e.textContent = (await r.json()).error || 'That did not work.';
  } catch (x) { e.textContent = 'Backer did not answer. Is it running on your PC?'; }
};"""
LOGIN_CSP = CSP % ("'sha256-%s'" % base64.b64encode(hashlib.sha256(LOGIN_SCRIPT.encode("utf-8")).digest()).decode("ascii"))
LOGIN_PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Backer</title><style>body{margin:0;background:#0b0f14;color:#e6edf3;font-family:system-ui,sans-serif;display:grid;place-items:center;min-height:100vh}
form{background:#121821;border:1px solid #232d3a;border-radius:16px;padding:28px;width:280px;text-align:center}
.l{width:52px;height:52px;border-radius:14px;background:#22c55e;color:#0b0f14;font-weight:800;font-size:28px;display:grid;place-items:center;margin:0 auto 14px}
label{display:block;text-align:left;font-size:14px;color:#a9b4c0;margin-top:14px}
input{width:100%%;box-sizing:border-box;font-size:22px;letter-spacing:4px;text-align:center;padding:12px;border-radius:10px;border:1px solid #232d3a;background:#0b0f14;color:#fff;margin-top:6px}
button{width:100%%;padding:12px;border:0;border-radius:10px;background:#22c55e;font-weight:700;font-size:16px;margin-top:18px}p{color:#f87171;min-height:18px}</style></head>
<body><form id="f"><div class="l">B</div><b>Backer</b>
<label>Code from your PC (Settings)<input id="code" autocomplete="off" autocapitalize="characters" placeholder="ABCD-2345" autofocus></label>
<label>PIN<input id="pin" type="password" inputmode="numeric" autocomplete="off"></label>
<button>Sign in</button><p id="e" role="alert"></p></form>
<script>%s</script></body></html>""" % LOGIN_SCRIPT

LOOPBACK = ("127.0.0.1", "::1", "::ffff:127.0.0.1")
_lan = {"ip": "", "at": 0.0}


def _lan_ip():
    """This PC's own Wi-Fi address, looked up at most every 15 seconds."""
    if time.monotonic() - _lan["at"] > 15 or not _lan["ip"]:
        _lan.update(ip=system.lan_ip(), at=time.monotonic())
    return _lan["ip"]


def hosts_for(local):
    """The only names Backer answers to. A website can point its own name at this PC, but it can't fake one of these."""
    if local:
        return {"127.0.0.1:%d" % PORT, "localhost:%d" % PORT}
    if SERVER_HOST == "0.0.0.0" and db.setting("phone_access") == "1" and db.setting("phone_pin_hash"):
        ip = _lan_ip()
        if ip and not ip.startswith("127."):
            return {"%s:%d" % (ip, PORT)}
    return set()


class Refused(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


class Handler(BaseHTTPRequestHandler):
    server_version = "Backer"
    sys_version = ""
    timeout = 30  # seconds a connection may sit silent
    csp = CSP % "'self'"

    def log_message(self, fmt, *args):
        pass  # keep the console quiet

    def end_headers(self):
        """Every answer goes through here, so every answer gets these."""
        for k, v in (("Content-Security-Policy", self.csp), ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                     ("Referrer-Policy", "no-referrer"), ("Cross-Origin-Opener-Policy", "same-origin"),
                     ("Cross-Origin-Resource-Policy", "same-origin"),
                     ("Permissions-Policy", "microphone=(self), camera=(), geolocation=(), payment=(), usb=()")):
            self.send_header(k, v)
        super().end_headers()

    def _send(self, code, payload, ctype="application/json; charset=utf-8", extra=()):
        data = payload if isinstance(payload, bytes) else json.dumps(payload, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _gate(self, method, path):
        """One check in front of every page and every route. Returns True if the request comes from this PC."""
        local = self.client_address[0] in LOOPBACK
        allowed = hosts_for(local)
        host = self.headers.get_all("Host") or []
        if len(host) != 1 or host[0].strip().lower() not in allowed:
            raise Refused(403, "Backer only answers at its own address.")
        if not self.path.startswith("/") or self.path.startswith("//"):
            raise Refused(400, "Bad address.")
        origin = self.headers.get_all("Origin") or []
        if any(o.strip().lower() not in {"http://" + h for h in allowed} for o in origin):
            raise Refused(403, "Another website can't use Backer.")
        if path.startswith("/api/") and (self.headers.get("Sec-Fetch-Site") or "same-origin").lower() not in ("same-origin", "none"):
            raise Refused(403, "Another website can't use Backer.")
        return local

    def _body(self, limit):
        """A POST has to be JSON, carry Backer's own header (another website can't add it) and stay under the size limit."""
        if self.headers.get("X-Backer") != "1":
            raise Refused(403, "This request didn't come from Backer's own page. Reload the page and try again.")
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            raise Refused(415, "Backer only takes JSON.")
        size = self.headers.get_all("Content-Length") or []
        if self.headers.get("Transfer-Encoding") or len(size) != 1 or not re.fullmatch(r"[0-9]{1,12}", size[0].strip()):
            raise Refused(411, "The request didn't say how big it is.")
        n = int(size[0])
        if n > limit:
            raise Refused(413, "That's too big for Backer (%d MB max here)." % max(1, limit // MB))
        raw = self.rfile.read(n)
        if len(raw) != n:
            raise Refused(400, "The request was cut off.")
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except (ValueError, RecursionError):
            raise Refused(400, "That request wasn't readable.")
        if not isinstance(body, dict):
            raise Refused(400, "That request wasn't readable.")
        return body

    def _handle(self, method):
        try:
            return self._answer(method)
        except Refused as e:
            self.close_connection = True
            return self._send(e.code, {"error": e.message})
        except (ConnectionError, TimeoutError):
            self.close_connection = True

    def _answer(self, method):
        parsed = urllib.parse.urlsplit(self.path if not self.path.startswith("//") else "/")
        path = parsed.path
        local = self._gate(method, path)
        if not local:
            if path == "/api/login" and method == "POST":
                return self._login(self._body(2048))
            if not secure.signed_in(self.headers.get("Cookie")):
                if path.startswith("/api/") or method != "GET":
                    return self._send(401, {"error": "Locked. Reload the page and sign in."})
                self.csp = LOGIN_CSP
                return self._send(200, LOGIN_PAGE.encode("utf-8"), "text/html; charset=utf-8")
            if path in PC_ONLY:
                return self._send(403, {"error": "Only from the computer itself."})
        if path.startswith("/api/"):
            return self._api(method, path, parsed.query, local)
        if method != "GET":
            return self._send(405, {"error": "Method not allowed"})
        return self._file(path)

    def _api(self, method, path, query, local):
        try:
            if method == "GET" and path == "/api/export.xlsx":
                with db.read_only():
                    name, data = system.export_xlsx()
                return self._send(200, data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                  [("Content-Disposition", 'attachment; filename="%s"' % name)])
            if method == "GET" and path == "/api/mcp/download":
                return self._send(200, mcpb.build_bytes(), "application/zip", [("Content-Disposition", 'attachment; filename="Backer.mcpb"')])
            fn = ROUTES.get((method, path))
            if not fn:
                return self._send(404, {"error": "Unknown endpoint"})
            qs = {k: v[0] for k, v in urllib.parse.parse_qs(query).items()}
            if method == "GET":
                with db.read_only():
                    out = fn(qs, {})
            else:
                body = self._body(BIGGER.get(path, MAX_BODY))
                demo.refuse(path)
                if not local and path == "/api/settings/save" and any(k in body for k in PC_ONLY_SETTINGS):
                    return self._send(403, {"error": "Change that on the computer itself."})
                out = fn(qs, body)
                if path not in ("/api/system/quit", "/api/demo/open"):
                    housekeeping()
            return self._send(200, out)
        except ValueError as e:
            return self._send(400, {"error": secure.scrub(e)})
        except (Refused, ConnectionError, TimeoutError):
            raise
        except Exception as e:
            traceback.print_exc()
            return self._send(500, {"error": "Something broke (%s). The details are in Backer's log." % type(e).__name__})

    def _file(self, path):
        if path.startswith("/covers/"):
            name = path[len("/covers/"):]
            full = secure.inside(COVERS_DIR, name) if re.fullmatch(r"[A-Za-z0-9_-]+\.(png|jpg|webp)", name) else None
            if not full or not os.path.isfile(full):
                return self._send(404, {"error": "No such cover"})
            with open(full, "rb") as f:
                data = f.read()
            kind = secure.picture_kind(data)
            if not kind:
                return self._send(404, {"error": "No such cover"})
            return self._send(200, data, "image/" + ("jpeg" if kind == "jpg" else kind))
        full = os.path.join(WEB_DIR, "index.html") if path == "/" else secure.inside(WEB_DIR, path.lstrip("/"))
        ctype = FILE_TYPES.get(os.path.splitext(full or "")[1].lower())
        if not full or not ctype or not os.path.isfile(full):
            return self._send(404, {"error": "Not found"})
        with open(full, "rb") as f:
            self._send(200, f.read(), ctype)

    def _login(self, body):
        token, problem = secure.try_sign_in(body.get("code", ""), body.get("pin", ""))
        if not token:
            return self._send(429 if problem.startswith("Too many") else 401, {"error": problem})
        cookie = "%s=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Strict" % (secure.COOKIE, token, secure.SESSION_SECONDS)
        return self._send(200, {"ok": True}, extra=[("Set-Cookie", cookie)])

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")


SERVER_HOST = HOST


class Server(ThreadingHTTPServer):
    """Windows lets two programs share a port when "reuse" is on, so old copies of Backer could stay open without anyone
    noticing. Ask Windows for the port to ourselves instead."""
    allow_reuse_address = not system.IS_WINDOWS
    allow_reuse_port = False

    def server_bind(self):
        if system.IS_WINDOWS:
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


_only_one = {"handle": None}


def _claim():
    """True if this is the only Backer using this data folder. Windows lets go of the claim when Backer closes, even in a crash."""
    if not system.IS_WINDOWS or _only_one["handle"]:
        return True
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    name = hashlib.sha256(os.path.normcase(os.path.realpath(db.DATA_DIR)).encode("utf-8")).hexdigest()[:24]
    h = k.CreateMutexW(None, 0, "Local\\Backer-" + name)
    if h and ctypes.get_last_error() == 183:  # it exists already: another Backer holds it
        k.CloseHandle(h)
        return False
    _only_one["handle"] = h
    return True


def _already_there():
    """Is something on Backer's port? -> "" or its version ("?" if it won't say). Looks on the Wi-Fi side too, where an old copy can hide."""
    for ip in dict.fromkeys((HOST, system.lan_ip())):
        try:
            c = http.client.HTTPConnection(ip, PORT, timeout=3)
            try:
                c.request("GET", "/api/version")
                r = c.getresponse()
                raw = r.read(2000)
                if ip != HOST:
                    if (r.getheader("Server") or "").startswith("Backer"):
                        return "?"
                    continue
                try:
                    return str(json.loads(raw.decode("utf-8")).get("version") or "?")
                except (ValueError, AttributeError):
                    return "?"
            finally:
                c.close()
        except ConnectionRefusedError:
            continue
        except (OSError, http.client.HTTPException):
            if ip == HOST:
                continue
    return ""


def _open_port():
    """-> (server, "") or (None, what is in the way)."""
    there = ""
    there = _already_there()
    if there:
        return None, there
    if not _claim():
        return None, "?"
    try:
        return Server((SERVER_HOST, PORT), Handler), ""
    except OSError:
        return None, "?"


def _auto_sync():
    if db.setting("needs_recategorize") == "1":
        try:
            categorize.invalidate()
            categorize.recategorize_all()
            transfers.match_transfers()
        finally:
            db.set_setting("needs_recategorize", "0")
    try:
        system.auto_backup()
    except Exception as e:
        print("  Backup skipped: %s" % e)
    try:
        transfers.match_transfers()
    except Exception:
        traceback.print_exc()
    try:
        if simplefin.needs_sync():
            print("  Syncing with SimpleFIN...")
            r = simplefin.sync()
            transfers.match_transfers()
            print("  " + r["message"])
    except Exception as e:
        db.set_setting("last_sync_result", "Sync failed: %s" % secure.scrub(e))
        print("  Sync failed: %s" % secure.scrub(e))
    housekeeping()


def _weather_loop():
    """Once a day after 8am: a Windows notification with today's money weather."""
    while True:
        try:
            now = dt.datetime.now()
            day = now.date().isoformat()
            if db.setting("weather_notify", "1") == "1" and now.hour >= 8 and db.setting("weather_notified") != day:
                db.set_setting("weather_notified", day)
                w = watch.weather()
                system.notify("Backer %s" % w["icon"], w["line"])
        except Exception:
            traceback.print_exc()
        time.sleep(600)


def main():
    global SERVER_HOST
    if sys.stdout is None or sys.stderr is None:  # started hidden (pythonw): log to a file instead
        os.makedirs(db.DATA_DIR, exist_ok=True)
        log = secure.ScrubbedLog(open(os.path.join(db.DATA_DIR, "backer.log"), "a", buffering=1, encoding="utf-8"))
        sys.stdout = sys.stderr = log
    if not system.IS_WINDOWS and not demo.on():
        print("Backer locks its saved keys with Windows, so the real app needs Windows 10 or 11.")
        print("The sample-data copy works anywhere:  python3 -m app.demo")
        return
    db.get()
    url = "http://%s:%d" % (HOST, PORT)
    SERVER_HOST = "0.0.0.0" if db.setting("phone_access") == "1" and db.setting("phone_pin_hash") else HOST
    httpd, there = _open_port()
    if httpd is None:
        if there == VERSION:
            print("Backer is already running. Opening it in your browser...")
            webbrowser.open(url)
            return
        line = "Another copy of Backer, or another program, is using Backer's spot. Restart your PC, then open Backer again."
        print("")
        print("  " + line)
        print("")
        if sys.stdin and sys.stdin.isatty():
            input("  Press Enter to close this window...")
        else:
            system.notify("Backer couldn't start", line)
        return
    print("")
    print("  ==============================")
    print("   BACKER is running%s" % (" with SAMPLE DATA" if demo.on() else ""))
    print("   " + url)
    print("  ==============================")
    if SERVER_HOST == "0.0.0.0":
        print("   Phone: http://%s:%d (code and PIN required)" % (system.lan_ip(), PORT))
    print("  Keep this window open while you use Backer.")
    print("  Close it (or press Ctrl+C) to shut Backer down.")
    print("")
    if not demo.on():
        threading.Thread(target=_auto_sync, daemon=True).start()
        invest.start_auto_refresh()
        threading.Thread(target=_weather_loop, daemon=True).start()
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("Backer stopped.")


if __name__ == "__main__":
    main()

"""Auto-categorization: user rules first, then default rules, longest pattern wins."""
import re
from . import db

_cache = {"rules": None}


def invalidate():
    _cache["rules"] = None


def _rules():
    if _cache["rules"] is None:
        rows = db.q("SELECT pattern, category, created_by FROM rules")
        compiled = []
        for r in rows:
            pat = r["pattern"].strip().upper()
            if not pat:
                continue
            # must start at the beginning of a word; may run into the next characters
            # short words must match whole ("MOBIL" gas shouldn't catch "MOBILE PAYMENT")
            tail = r"(?![A-Z])" if len(pat) <= 5 and pat[-1:].isalpha() else ""
            rx = re.compile(r"(?<![A-Z0-9])" + re.escape(pat) + tail)
            # your rules win, then housing (so "RENT ... ONLINE PAYMENT" isn't filed as a move between accounts), then the rest
            prio = 0 if r["created_by"] == "user" else 1 if r["category"] == "Housing" else 2
            compiled.append((prio, -len(pat), rx, r["category"]))
        compiled.sort(key=lambda t: (t[0], t[1]))
        _cache["rules"] = compiled
    return _cache["rules"]


def _text(payee, description):
    """What rules look at: the bank's text, plus the short shop name (store numbers removed)."""
    return ("%s %s" % (payee or "", description or "")).upper() + " | " + merchant_key(payee, description)


def matches(pattern, payee, description):
    return re.search(r"(?<![A-Z0-9])" + re.escape(pattern.strip().upper()), _text(payee, description)) is not None


def guess(payee, description, amount):
    text = _text(payee, description)
    for _prio, _len, rx, cat in _rules():
        if rx.search(text):
            # an income rule should not grab money going out (and vice versa)
            kind = category_kind(cat)
            if kind == "income" and amount < 0:
                continue
            if kind == "expense" and amount > 0 and cat != "Uncategorized":
                return cat  # money back from a shop you know comes off that category
            if cat == "Uncategorized" and amount > 0:
                return "Other Income"
            return cat
    return "Other Income" if amount > 0 else "Uncategorized"


_kinds = {}


def category_kind(name):
    if name not in _kinds:
        row = db.q1("SELECT kind FROM categories WHERE name=?", (name,))
        _kinds[name] = row["kind"] if row else "expense"
    return _kinds[name]


def reset_kind_cache():
    _kinds.clear()


_PREFIXES = re.compile(r"^(POS|DEBIT|CREDIT|PURCHASE|CARD|CHECKCARD|CHECK CARD|RECURRING|PREAUTHORIZED|ACH|"
                       r"DEPOSIT|WITHDRAWAL|ONLINE|SQ ?\*|TST ?\*|PAYPAL ?\*|PP ?\*|SP ?\*|DD ?\*|GOOGLE ?\*)\s*")


def merchant_key(payee, description):
    """Short, stable merchant name used for rules and subscription detection."""
    text = (payee or description or "").upper().strip()
    for _ in range(4):
        new = _PREFIXES.sub("", text)
        if new == text:
            break
        text = new
    text = re.sub(r"[#*]\S*", " ", text)
    text = re.sub(r"\S*\d{3,}\S*", " ", text)
    text = re.sub(r"\.COM\b", " ", text)
    text = re.sub(r"[^A-Z&' -]+", " ", text)
    words = [w.strip("-'") for w in text.split()]
    words = [w for w in words if len(w) > 2 and w not in ("USA", "INC", "LLC", "THE", "STORE", "CORP")][:2]
    return " ".join(words) or (payee or description or "").upper()[:20]


def recategorize_all(only_unlocked=True):
    # transfers (linked pairs, or marked as transfers on import) keep their label
    rows = db.q("SELECT id, payee, description, amount FROM transactions WHERE category != 'Transfer' "
                "AND (transfer_id IS NULL OR transfer_id = '')" + (" AND category_locked=0" if only_unlocked else ""))
    updates = [(guess(r["payee"], r["description"], r["amount"]), r["id"]) for r in rows]
    db.run_many("UPDATE transactions SET category=? WHERE id=?", updates)
    return len(updates)

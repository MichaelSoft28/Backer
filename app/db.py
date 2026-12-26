"""Backer database layer: one SQLite file in Backer/data/backer.db."""
import os
import re
import sqlite3
import threading

from . import secure

APP_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(APP_DIR)
DATA_DIR = os.environ.get("BACKER_DATA_DIR") or os.path.join(ROOT_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "backer.db")

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    org TEXT DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'cash',       -- cash | savings | credit | investment | retirement
    source TEXT NOT NULL DEFAULT 'manual',   -- simplefin | csv | manual
    balance REAL DEFAULT 0,
    balance_date TEXT DEFAULT '',
    hidden INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS transactions (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    date TEXT NOT NULL,                      -- YYYY-MM-DD
    amount REAL NOT NULL,                    -- negative = money out
    description TEXT DEFAULT '',
    payee TEXT DEFAULT '',
    category TEXT DEFAULT 'Uncategorized',
    category_locked INTEGER DEFAULT 0,       -- 1 = user picked it by hand
    pending INTEGER DEFAULT 0,
    source TEXT DEFAULT 'manual',
    notes TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_tx_date ON transactions(date);
CREATE INDEX IF NOT EXISTS idx_tx_account ON transactions(account_id);
CREATE TABLE IF NOT EXISTS categories (
    name TEXT PRIMARY KEY,
    kind TEXT NOT NULL DEFAULT 'expense',    -- expense | income | transfer
    color TEXT DEFAULT '#8a8f98'
);
CREATE TABLE IF NOT EXISTS rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pattern TEXT NOT NULL,
    category TEXT NOT NULL,
    created_by TEXT DEFAULT 'default'        -- default | user
);
CREATE TABLE IF NOT EXISTS bills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    amount REAL NOT NULL,
    cadence TEXT DEFAULT 'monthly',          -- monthly | yearly | weekly
    due_day INTEGER DEFAULT 1,               -- day of month (monthly/yearly)
    due_month INTEGER DEFAULT 1,             -- month (yearly only)
    match TEXT DEFAULT '',                   -- text that appears on the bank line
    category TEXT DEFAULT 'Subscriptions',
    active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS games (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    opponent TEXT NOT NULL,
    kind TEXT DEFAULT 'regular',             -- preseason | regular | playoff | other
    plan INTEGER DEFAULT 0,                  -- 1 = planning to work it
    tbd INTEGER DEFAULT 0,
    note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS budgets (
    category TEXT PRIMARY KEY,
    amount REAL NOT NULL,
    start_month TEXT NOT NULL                -- YYYY-MM, rollover counts from here
);
CREATE TABLE IF NOT EXISTS goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    emoji TEXT DEFAULT '🎯',
    target REAL NOT NULL,
    saved REAL DEFAULT 0,
    target_date TEXT DEFAULT '',
    done_at TEXT DEFAULT '',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS wishlist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    price REAL NOT NULL,
    link TEXT DEFAULT '',
    added_at TEXT NOT NULL,                  -- YYYY-MM-DD HH:MM:SS local
    status TEXT DEFAULT 'waiting',           -- waiting | bought | skipped
    decided_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS income_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    kind TEXT DEFAULT 'job',                 -- job | shift | side | other
    schedule TEXT DEFAULT 'irregular',       -- weekly | biweekly | semimonthly | monthly | per_shift | irregular
    amount REAL DEFAULT 0,                   -- expected per paycheck (0 = learn from history)
    anchor_date TEXT DEFAULT '',             -- a known payday (weekly/biweekly) or day-of-month for monthly
    match TEXT DEFAULT '',                   -- text on the deposit line
    pay_lag_days INTEGER DEFAULT 7,          -- per_shift: days from shift to paycheck
    active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS holdings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    symbol TEXT NOT NULL,                    -- AAPL, VOO, BTC, ETH...
    asset TEXT DEFAULT 'stock',              -- stock | etf | crypto | fund | cash
    name TEXT DEFAULT '',
    quantity REAL DEFAULT 0,                 -- 0 = watchlist only
    cost_basis REAL DEFAULT 0,               -- total paid
    source TEXT DEFAULT 'manual',            -- manual | simplefin
    external_id TEXT DEFAULT '',
    market_value REAL DEFAULT 0,             -- last value from SimpleFIN when no live price
    updated_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS prices (
    key TEXT PRIMARY KEY,                    -- asset:symbol
    price REAL,
    prev_close REAL,
    name TEXT DEFAULT '',
    currency TEXT DEFAULT 'USD',
    history TEXT DEFAULT '',                 -- JSON [[date, close], ...] ~1 month
    updated_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS offers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    pay_type TEXT DEFAULT 'hourly',          -- hourly | salary | per_shift
    rate REAL DEFAULT 0,                     -- $/hr, $/yr or $/shift
    hours_week REAL DEFAULT 20,
    shifts_week REAL DEFAULT 0,
    commute_miles REAL DEFAULT 0,            -- one way
    commute_minutes REAL DEFAULT 0,          -- one way
    note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS actions (
    key TEXT PRIMARY KEY,
    status TEXT DEFAULT 'new',               -- done | dismissed | snoozed
    until TEXT DEFAULT '',
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS radar (
    key TEXT PRIMARY KEY,                    -- kind:tx_id
    status TEXT DEFAULT 'ok',                -- ok (it was me) | dispute
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS contributions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT DEFAULT '',
    tx_id TEXT DEFAULT '',                   -- the deposit/transfer it came from (blank = typed in)
    date TEXT NOT NULL,
    amount REAL NOT NULL,
    tax_year INTEGER NOT NULL,
    note TEXT DEFAULT '',
    ignored INTEGER DEFAULT 0                -- 1 = "that wasn't a contribution"
);
CREATE TABLE IF NOT EXISTS ai_chat (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

DEFAULT_CATEGORIES = [
    # name, kind, color
    ("Paycheck", "income", "#22c55e"),
    ("Other Income", "income", "#4ade80"),
    ("Refunds", "income", "#86efac"),
    ("Transfer", "transfer", "#64748b"),
    ("Food & Drink", "expense", "#f97316"),
    ("Groceries", "expense", "#eab308"),
    ("Gas", "expense", "#ef4444"),
    ("Transportation", "expense", "#f43f5e"),
    ("Shopping", "expense", "#a855f7"),
    ("Subscriptions", "expense", "#6366f1"),
    ("Entertainment", "expense", "#ec4899"),
    ("Gaming & Tech", "expense", "#06b6d4"),
    ("School", "expense", "#0ea5e9"),
    ("Health", "expense", "#14b8a6"),
    ("Phone & Internet", "expense", "#3b82f6"),
    ("Housing", "expense", "#8b5cf6"),
    ("Bills & Utilities", "expense", "#2563eb"),
    ("Fees & Interest", "expense", "#dc2626"),
    ("Gifts & Donations", "expense", "#d946ef"),
    ("Personal Care", "expense", "#f472b6"),
    ("Cash & ATM", "expense", "#84cc16"),
    ("Uncategorized", "expense", "#8a8f98"),
]

# Pattern text is matched case-insensitively against "payee + description".
DEFAULT_RULES = [
    # income
    ("PAYROLL", "Paycheck"), ("DIR DEP", "Paycheck"),
    ("DIRECT DEP", "Paycheck"), ("REFUND", "Refunds"), ("RETURN", "Refunds"),
    # rent and loans first: "RENT ... ONLINE PAYMENT" is a bill, not a move between your own accounts
    ("RENT", "Housing"), ("MORTGAGE", "Housing"), ("APARTMENT", "Housing"), ("APARTMENTS", "Housing"), ("PROPERTY MANAGEMENT", "Housing"), ("PROPERTY MGMT", "Housing"),
    ("STUDENT LOAN", "Bills & Utilities"), ("AUTO LOAN", "Bills & Utilities"), ("INSURANCE", "Bills & Utilities"), ("ELECTRIC", "Bills & Utilities"), ("ENERGY", "Bills & Utilities"), ("POWER", "Bills & Utilities"), ("DELTA AIR", "Transportation"), ("SOUTHWEST AIR", "Transportation"), ("UNITED AIR", "Transportation"), ("AMERICAN AIR", "Transportation"), ("AMTRAK", "Transportation"),
    # transfers between your own accounts (not spending, not income)
    ("PAYPAL CREDIT PAYMENT", "Transfer"), ("BILL ME LATER", "Transfer"),
    ("INST XFER", "Transfer"), ("PAYPAL TRANSFER", "Transfer"),
    ("TRANSFER", "Transfer"), ("XFER", "Transfer"), ("PAYMENT THANK YOU", "Transfer"),
    ("AUTOPAY PAYMENT", "Transfer"), ("ONLINE PAYMENT", "Transfer"), ("PAYMENT - THANK YOU", "Transfer"),
    ("GENERAL CARD DEPOSIT", "Transfer"), ("BANK DEPOSIT TO PP", "Transfer"), ("GENERAL WITHDRAWAL", "Transfer"),
    ("GENERAL CREDIT CARD DEPOSIT", "Transfer"), ("ADD MONEY", "Transfer"), ("TRANSFER TO BANK", "Transfer"),
    # subscriptions
    ("SPOTIFY", "Subscriptions"), ("YOUTUBE", "Subscriptions"), ("GOOGLE *YOUTUBE", "Subscriptions"),
    ("NETFLIX", "Subscriptions"), ("HULU", "Subscriptions"), ("DISNEY PLUS", "Subscriptions"),
    ("APPLE.COM/BILL", "Subscriptions"), ("AMAZON PRIME", "Subscriptions"), ("CRUNCHYROLL", "Subscriptions"),
    ("CHATGPT", "Subscriptions"), ("OPENAI", "Subscriptions"), ("ANTHROPIC", "Subscriptions"),
    ("CLAUDE.AI", "Subscriptions"), ("DISCORD", "Subscriptions"),
    # gaming & tech
    ("STEAM", "Gaming & Tech"), ("STEAMGAMES", "Gaming & Tech"), ("STEAMPOWERED", "Gaming & Tech"), ("PLAYSTATION", "Gaming & Tech"),
    ("XBOX", "Gaming & Tech"), ("MICROSOFT", "Gaming & Tech"), ("NINTENDO", "Gaming & Tech"),
    ("META QUEST", "Gaming & Tech"), ("OCULUS", "Gaming & Tech"), ("ROBLOX", "Gaming & Tech"),
    ("BEST BUY", "Gaming & Tech"), ("NEWEGG", "Gaming & Tech"), ("MICRO CENTER", "Gaming & Tech"),
    ("GAMESTOP", "Gaming & Tech"), ("EPIC GAMES", "Gaming & Tech"),
    # food
    ("MCDONALD", "Food & Drink"), ("TACO BELL", "Food & Drink"), ("CHIPOTLE", "Food & Drink"),
    ("IN-N-OUT", "Food & Drink"), ("IN N OUT", "Food & Drink"), ("STARBUCKS", "Food & Drink"),
    ("JACK IN THE BOX", "Food & Drink"), ("WENDY", "Food & Drink"), ("BURGER KING", "Food & Drink"),
    ("CHICK-FIL-A", "Food & Drink"), ("POPEYES", "Food & Drink"), ("DOMINO", "Food & Drink"),
    ("PIZZA", "Food & Drink"), ("DOORDASH", "Food & Drink"), ("UBER EATS", "Food & Drink"),
    ("UBEREATS", "Food & Drink"), ("GRUBHUB", "Food & Drink"), ("PANDA EXPRESS", "Food & Drink"),
    ("WINGSTOP", "Food & Drink"), ("RAISING CANE", "Food & Drink"), ("DUNKIN", "Food & Drink"),
    ("SUBWAY", "Food & Drink"), ("PANERA", "Food & Drink"), ("APPLEBEE", "Food & Drink"), ("OLIVE GARDEN", "Food & Drink"), ("COFFEE", "Food & Drink"), ("GRILL", "Food & Drink"), ("DINER", "Food & Drink"), ("BOBA", "Food & Drink"), ("TEA", "Food & Drink"),
    ("CAFE", "Food & Drink"), ("RESTAURANT", "Food & Drink"), ("TAQUERIA", "Food & Drink"),
    ("7-ELEVEN", "Food & Drink"), ("7 ELEVEN", "Food & Drink"),
    # groceries
    ("VONS", "Groceries"), ("RALPHS", "Groceries"), ("ALDI", "Groceries"), ("TRADER JOE", "Groceries"),
    ("FOOD 4 LESS", "Groceries"), ("SMART & FINAL", "Groceries"), ("COSTCO", "Groceries"),
    ("SPROUTS", "Groceries"), ("NORTHGATE", "Groceries"), ("SUPERIOR GROCERS", "Groceries"),
    ("STATER BROS", "Groceries"), ("KROGER", "Groceries"), ("SAFEWAY", "Groceries"), ("PUBLIX", "Groceries"), ("ALBERTSONS", "Groceries"),
    ("WEGMANS", "Groceries"), ("H-E-B", "Groceries"), ("MEIJER", "Groceries"), ("GIANT EAGLE", "Groceries"), ("STOP & SHOP", "Groceries"), ("FOOD LION", "Groceries"), ("WINCO", "Groceries"), ("GROCERY", "Groceries"), ("SAMS CLUB", "Groceries"), ("SAM'S CLUB", "Groceries"),
    ("WHOLE FOODS", "Groceries"), ("SEAFOOD CITY", "Groceries"),
    # gas & transport
    ("CHEVRON", "Gas"), ("SHELL", "Gas"), ("ARCO", "Gas"), ("MOBIL", "Gas"), ("76 ", "Gas"),
    ("SPEEDWAY", "Gas"), ("EXXON", "Gas"), ("SUNOCO", "Gas"), ("WAWA", "Gas"), ("MARATHON", "Gas"), ("PHILLIPS 66", "Gas"), ("CONOCO", "Gas"), ("CIRCLE K", "Gas"), ("VALERO", "Gas"), ("UBER", "Transportation"),
    ("LYFT", "Transportation"), ("METRO", "Transportation"), ("TAP ", "Transportation"),
    ("PARKING", "Transportation"), ("DMV", "Transportation"),
    # shopping
    ("AMAZON", "Shopping"), ("HOME DEPOT", "Shopping"), ("LOWE'S", "Shopping"), ("LOWES", "Shopping"), ("IKEA", "Shopping"), ("KOHL", "Shopping"), ("MACY", "Shopping"), ("DOLLAR TREE", "Shopping"), ("DOLLAR GENERAL", "Shopping"), ("ETSY", "Shopping"), ("AMZN", "Shopping"), ("TARGET", "Shopping"), ("WALMART", "Shopping"),
    ("OLD NAVY", "Shopping"), ("NIKE", "Shopping"), ("FOOT LOCKER", "Shopping"), ("SHEIN", "Shopping"),
    ("TEMU", "Shopping"), ("EBAY", "Shopping"), ("ROSS", "Shopping"), ("MARSHALLS", "Shopping"),
    ("TJ MAXX", "Shopping"), ("ZUMIEZ", "Shopping"), ("H&M", "Shopping"), ("UNIQLO", "Shopping"),
    ("STOCKX", "Shopping"), ("GOAT", "Shopping"), ("GRAILED", "Shopping"), ("DEPOP", "Shopping"),
    # school
    ("UNIVERSITY", "School"), ("CHEGG", "School"),
    ("PEARSON", "School"), ("MCGRAW", "School"), ("BOOKSTORE", "School"),
    # entertainment
    ("AMC", "Entertainment"), ("REGAL", "Entertainment"), ("CINEMA", "Entertainment"),
    ("TICKETMASTER", "Entertainment"), ("STUBHUB", "Entertainment"),
    # phone/bills
    ("T-MOBILE", "Phone & Internet"), ("TMOBILE", "Phone & Internet"), ("VERIZON", "Phone & Internet"),
    ("AT&T", "Phone & Internet"), ("SPECTRUM", "Phone & Internet"), ("METRO BY T", "Phone & Internet"),
    ("CRICKET", "Phone & Internet"), ("COMCAST", "Phone & Internet"), ("XFINITY", "Phone & Internet"), ("COX COMM", "Phone & Internet"), ("MINT MOBILE", "Phone & Internet"), ("VISIBLE", "Phone & Internet"),
    ("EDISON", "Bills & Utilities"), ("SOCALGAS", "Bills & Utilities"), ("WATER", "Bills & Utilities"),
    ("GEICO", "Bills & Utilities"), ("PROGRESSIVE", "Bills & Utilities"), ("STATE FARM", "Bills & Utilities"),
    # health & care
    ("CVS", "Health"), ("WALGREENS", "Health"), ("RITE AID", "Health"), ("KAISER", "Health"),
    ("PLANET FITNESS", "Health"), ("24 HOUR FITNESS", "Health"), ("LA FITNESS", "Health"),
    ("BARBER", "Personal Care"), ("SALON", "Personal Care"),
    # fees
    ("INTEREST CHARGE", "Fees & Interest"), ("LATE FEE", "Fees & Interest"), ("OVERDRAFT", "Fees & Interest"),
    ("NSF FEE", "Fees & Interest"), ("SERVICE FEE", "Fees & Interest"), ("FOREIGN TRANSACTION", "Fees & Interest"),
    ("ATM", "Cash & ATM"), ("CASH WITHDRAWAL", "Cash & ATM"),
    ("VENMO", "Uncategorized"), ("ZELLE", "Uncategorized"), ("CASH APP", "Uncategorized"),
]

DEFAULT_SETTINGS = {
    "reserve_goals": "1",    # money saved toward goals isn't safe to spend
    "pay_lag_days": "7",     # per-shift jobs: days from a shift to the paycheck landing
    "pay_per_shift": "",     # blank = use your average paycheck
    "cooloff_hours": "48",
    "ai_key": "",
    "ai_provider": "claude",          # claude | local
    "ollama_url": "http://127.0.0.1:11434",
    "ollama_model": "",
    "cash_week": "",                  # blank = work it out from Safe to spend
    "hourly_override": "",            # blank = work it out from your income sources
    "weather_notify": "1",
    "weather_notified": "",
    "gas_price": "4.79",
    "mpg": "28",
    "takehome_pct": "88",
    "birth_year": "",
    "growth_rate": "7",
    "ai_model": "claude-sonnet-5-5",
    "ai_fast_model": "claude-haiku-5-5",
    "phone_access": "0",
    "phone_pin_hash": "",
    "phone_sessions": "[]",
    "phone_lock": "",
    "your_name": "",
    "payoff": "",
    "last_auto_backup": "",
    "reserve_credit": "1",   # subtract credit-card balances from Safe to Spend
    "cushion": "50",         # always keep this much untouched
    "simplefin_access_url": "",
    "last_sync": "",
    "last_sync_result": "",
}


def connect():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA secure_delete = ON")  # overwrite deleted data instead of leaving it in the file
    return conn


_conn = None


def get():
    global _conn
    with _lock:
        if _conn is None:
            _conn = connect()
            init(_conn)
        return _conn


def init(conn):
    conn.executescript(SCHEMA)
    if conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
        conn.executemany("INSERT INTO categories(name, kind, color) VALUES (?,?,?)", DEFAULT_CATEGORIES)
    if conn.execute("SELECT COUNT(*) FROM rules").fetchone()[0] == 0:
        conn.executemany("INSERT INTO rules(pattern, category, created_by) VALUES (?,?, 'default')", DEFAULT_RULES)
    for k, v in DEFAULT_SETTINGS.items():
        conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?,?)", (k, v))
    migrate(conn)
    conn.commit()
    secure.upgrade(conn)


def _columns(conn, table):
    return {r[1] for r in conn.execute("PRAGMA table_info(%s)" % table).fetchall()}


def account_kind_for(name, kind):
    """Savings and retirement accounts by their names. Credit union "share draft" is checking; "share"/"savings" is savings."""
    n = (name or "").upper()
    if kind in ("cash", "investment") and re.search(r"\bROTH\b|\bIRA\b|401\(?K\)?|403\(?B\)?|RETIREMENT|\bSEP\b", n):
        return "retirement"
    if kind == "cash" and "DRAFT" not in n and "CHECKING" not in n and re.search(
            r"SAVING|\bSHARES?\b|MONEY MARKET|CERTIFICATE|HIGH.YIELD|\bHYSA\b|CHRISTMAS CLUB|VACATION CLUB", n):
        return "savings"
    return kind


def migrate(conn):
    """Upgrade a v1 database in place. Safe to run every start."""
    if "transfer_id" not in _columns(conn, "transactions"):
        conn.execute("ALTER TABLE transactions ADD COLUMN transfer_id TEXT DEFAULT ''")
    if "source_id" not in _columns(conn, "games"):
        conn.execute("ALTER TABLE games ADD COLUMN source_id INTEGER DEFAULT 0")
    conn.execute("INSERT OR IGNORE INTO categories(name, kind, color) VALUES ('Housing', 'expense', '#8b5cf6')")
    conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('schema_version', '2')")
    # new built-in rules from updates get added; ones you deleted on purpose are user-side, so this only adds
    have = {r[0].upper() for r in conn.execute("SELECT pattern FROM rules").fetchall()}
    missing = [(p_, c_) for p_, c_ in DEFAULT_RULES if p_.upper() not in have]
    if missing:
        conn.executemany("INSERT INTO rules(pattern, category, created_by) VALUES (?,?, 'default')", missing)
    ver = int(conn.execute("SELECT value FROM settings WHERE key='schema_version'").fetchone()[0])
    if ver < 3:
        conn.execute("UPDATE settings SET value='3' WHERE key='schema_version'")
        conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('needs_recategorize', '1')")
        ver = 3
    if ver < 4:
        # repair: v2.2's one-time re-check could relabel transfers; put linked pairs and PayPal moves back
        conn.execute("UPDATE transactions SET category='Transfer' WHERE transfer_id IS NOT NULL AND transfer_id != '' AND category_locked=0")
        for pat in ("GENERAL CARD DEPOSIT", "BANK DEPOSIT TO PP", "GENERAL WITHDRAWAL", "GENERAL CREDIT CARD DEPOSIT",
                    "PAYMENT - THANK YOU", "PAYMENT THANK YOU", "INST XFER", "PAYPAL TRANSFER", "PAYPAL CREDIT PAYMENT"):
            conn.execute("UPDATE transactions SET category='Transfer' WHERE category_locked=0 AND "
                         "(UPPER(description) LIKE ? OR UPPER(payee) LIKE ?)", ("%" + pat + "%", "%" + pat + "%"))
        conn.execute("UPDATE settings SET value='4' WHERE key='schema_version'")
        ver = 4
    if ver < 5:
        # v4: games that never belonged to an income source were built-in examples
        conn.execute("DELETE FROM games WHERE source_id=0 OR source_id IS NULL")
        conn.execute("UPDATE settings SET value='5' WHERE key='schema_version'")
        ver = 5
    if ver < 6:
        # v4.1: savings and retirement accounts get their own types, so they don't count as spendable cash
        for a in conn.execute("SELECT id, name, org, kind FROM accounts").fetchall():
            kind = account_kind_for(a[1], a[3])
            if kind != a[3]:
                conn.execute("UPDATE accounts SET kind=? WHERE id=?", (kind, a[0]))
        conn.execute("UPDATE settings SET value='6' WHERE key='schema_version'")
        ver = 6
    if "card" not in _columns(conn, "accounts"):
        conn.execute("ALTER TABLE accounts ADD COLUMN card TEXT DEFAULT ''")
    if "available" not in _columns(conn, "accounts"):
        conn.execute("ALTER TABLE accounts ADD COLUMN available REAL")          # the bank's spendable figure, if it sends one
    if "held" not in _columns(conn, "goals"):
        conn.execute("ALTER TABLE goals ADD COLUMN held TEXT DEFAULT 'cash'")   # cash = sits in checking | elsewhere
    for col, ddl in (("hours", "REAL DEFAULT 0"),):
        if col not in _columns(conn, "income_sources"):
            conn.execute("ALTER TABLE income_sources ADD COLUMN %s %s" % (col, ddl))
    for col, ddl in (("target", "REAL DEFAULT 0"), ("price_now", "REAL DEFAULT 0"), ("price_low", "REAL DEFAULT 0"),
                     ("price_checked", "TEXT DEFAULT ''"), ("paid", "REAL DEFAULT 0"), ("history", "TEXT DEFAULT ''")):
        if col not in _columns(conn, "wishlist"):
            conn.execute("ALTER TABLE wishlist ADD COLUMN %s %s" % (col, ddl))


def q(sql, params=()):
    with _lock:
        return [dict(r) for r in get().execute(sql, params).fetchall()]


def q1(sql, params=()):
    rows = q(sql, params)
    return rows[0] if rows else None


_reading = threading.local()


class ReadOnly(RuntimeError):
    pass


class read_only:
    """Inside this, saving is refused. Page loads run in it, so looking at Backer can never change it."""
    def __enter__(self):
        _reading.on = True

    def __exit__(self, *a):
        _reading.on = False


def _may_write():
    if getattr(_reading, "on", False):
        raise ReadOnly("Opening a page tried to change data.")


def run(sql, params=()):
    _may_write()
    with _lock:
        c = get()
        cur = c.execute(sql, params)
        c.commit()
        return cur


def run_many(sql, seq):
    _may_write()
    with _lock:
        c = get()
        c.executemany(sql, seq)
        c.commit()


def setting(key, default=""):
    row = q1("SELECT value FROM settings WHERE key=?", (key,))
    value = row["value"] if row and row["value"] is not None else default
    if key in secure.SECRET_KEYS and value:
        try:
            return secure.unprotect(value)
        except secure.Locked:
            return default  # another PC's or account's key: treat it as not connected
    return value


def set_setting(key, value):
    if key in secure.SECRET_KEYS and value:
        value = secure.protect(str(value))
    run("INSERT INTO settings(key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)))


def close():
    """Close the open database (used before swapping in another data file)."""
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
            _conn = None


def stats(path):
    """Quick look inside another backer.db without opening it as ours."""
    c = sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)
    try:
        n = c.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        last = c.execute("SELECT MAX(date) FROM transactions").fetchone()[0]
        try:
            sf = c.execute("SELECT value FROM settings WHERE key='simplefin_access_url'").fetchone()
        except sqlite3.Error:
            sf = None
        accts = c.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
        return {"transactions": n, "last": last, "accounts": accts, "simplefin": bool(sf and sf[0])}
    finally:
        c.close()

"""Backer's locks: encrypted secrets, the phone code + PIN, sign-ins, and the rules for who may talk to Backer.

Secrets (the bank link and the AI key) are encrypted with Windows' own protection (DPAPI). Only this Windows account
on this PC can open them, so a copied database or backup doesn't give the bank link away.
"""
import base64
import ctypes
import hashlib
import hmac
import json
import os
import re
import secrets as _secrets
import sys
import threading
import time

SECRET_KEYS = ("simplefin_access_url", "ai_key", "phone_pin_hash")
PREFIX = "dpapi:"
_ENTROPY = b"Backer saved secret v1"
IS_WINDOWS = sys.platform.startswith("win")


class Locked(ValueError):
    """The secret is there, but this Windows account can't open it (new PC, new account, or a damaged value)."""


# ---------------- Windows encryption ----------------

class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data, encrypt):
    if not IS_WINDOWS:
        raise Locked("Saving keys needs Windows, because Windows does the encrypting.")
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    fn = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p,
                   ctypes.c_uint32, ctypes.POINTER(_Blob)]
    fn.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    buf, ent = ctypes.create_string_buffer(data, len(data)), ctypes.create_string_buffer(_ENTROPY, len(_ENTROPY))
    src = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    salt = _Blob(len(_ENTROPY), ctypes.cast(ent, ctypes.POINTER(ctypes.c_char)))
    out = _Blob()
    if not fn(ctypes.byref(src), None, ctypes.byref(salt), None, None, 0x1, ctypes.byref(out)):  # 0x1 = never show a window
        raise Locked("Windows couldn't %s this saved key (error %d)." % ("lock" if encrypt else "open", ctypes.get_last_error()))
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def protect(text):
    """Encrypt, then prove it opens again before anyone throws the original away."""
    if not text:
        return ""
    locked = PREFIX + base64.b64encode(_dpapi(text.encode("utf-8"), True)).decode("ascii")
    if unprotect(locked) != text:
        raise Locked("Windows encryption didn't give the same value back, so nothing was changed.")
    return locked


def unprotect(value):
    if not value:
        return ""
    if not value.startswith(PREFIX):
        return value  # saved by an older Backer; upgrade() encrypts it
    try:
        raw = base64.b64decode(value[len(PREFIX):], validate=True)
    except ValueError:
        raise Locked("This saved key is damaged.")
    return _dpapi(raw, False).decode("utf-8")


# ---------------- upgrading a database from before v6.1 ----------------

def _get(conn, key):
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return (row[0] if row else "") or ""


def _set(conn, key, value):
    conn.execute("INSERT INTO settings(key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def clean(conn, phone_off=True):
    """Encrypt plain-text secrets and drop the old readable PIN. True if anything changed."""
    changed = False
    for key in ("simplefin_access_url", "ai_key"):
        value = _get(conn, key)
        if value and not value.startswith(PREFIX):
            _set(conn, key, protect(value))
            changed = True
    if conn.execute("SELECT 1 FROM settings WHERE key IN ('phone_pin', 'auth_secret')").fetchone():
        conn.execute("DELETE FROM settings WHERE key IN ('phone_pin', 'auth_secret')")  # the PIN was readable; a new one is needed
        if phone_off:
            _set(conn, "phone_access", "0")
        changed = True
    return changed


def upgrade(conn):
    """Runs at every start. If Windows says no, everything stays as it was and Backer tries again next time."""
    try:
        if clean(conn):
            _set(conn, "needs_wipe", "1")
        conn.commit()
    except Locked as e:
        conn.rollback()
        print("  Security: couldn't encrypt the saved keys yet. %s" % e)
        return
    if _get(conn, "needs_wipe") == "1":
        try:
            conn.execute("VACUUM")  # rewrites the file, so old plain text doesn't linger in unused space
            _set(conn, "needs_wipe", "0")
            conn.commit()
        except Exception as e:  # the file is busy: next start does it
            print("  Security: old traces will be wiped next time Backer starts. (%s)" % type(e).__name__)


_SCRUB = [(re.compile(r"//[^/\s:@'\"]+:[^/\s@'\"]+@"), "//[hidden]@"), (re.compile(r"sk-ant-[A-Za-z0-9_-]+"), "[hidden key]")]


def scrub(text):
    """Take links with passwords, and AI keys, out of anything that gets logged or shown."""
    text = str(text)
    for rx, to in _SCRUB:
        text = rx.sub(to, text)
    return text


class ScrubbedLog:
    def __init__(self, f):
        self.f = f

    def write(self, text):
        self.f.write(scrub(text))
        return len(text)

    def flush(self):
        self.f.flush()

    def isatty(self):
        return False


# ---------------- phone: PIN ----------------

PIN_MIN, PIN_MAX = 8, 16


def check_new_pin(pin):
    if not pin.isascii() or not pin.isdigit() or not PIN_MIN <= len(pin) <= PIN_MAX:
        raise ValueError("The PIN needs %d to %d digits." % (PIN_MIN, PIN_MAX))
    steps = {(int(b) - int(a)) % 10 for a, b in zip(pin, pin[1:])}
    if len(set(pin)) < 4 or steps in ({1}, {9}):
        raise ValueError("That PIN is too easy to guess. Mix it up more.")


def _scrypt(pin, salt):
    return hashlib.scrypt(pin.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def hash_pin(pin):
    salt = os.urandom(16)
    return "%s$%s" % (salt.hex(), _scrypt(pin, salt).hex())


def pin_matches(pin, saved):
    try:
        salt, want = saved.split("$")
        got = _scrypt(str(pin)[:64], bytes.fromhex(salt))
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(got.hex(), want)


# ---------------- phone: one-time code, sign-ins and the lock ----------------

CODE_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no look-alikes (0/O, 1/I/L)
CODE_SECONDS = 5 * 60
SESSION_SECONDS = 30 * 86400
TRIES = 5
LOCK_SECONDS = 10 * 60
COOKIE = "backer_session"
_code = {"hash": "", "until": 0.0}
_phone_lock = threading.RLock()


def _h(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def new_code():
    """A code to type on the phone. Works once, for 5 minutes. Only this PC can ask for one. Lives in memory only."""
    from . import db
    code = "".join(_secrets.choice(CODE_LETTERS) for _ in range(8))
    with _phone_lock:
        _code.update(hash=_h(code), until=time.time() + CODE_SECONDS)
        db.set_setting("phone_lock", "")
    return {"code": code[:4] + "-" + code[4:], "minutes": CODE_SECONDS // 60}


def _load(key, default):
    from . import db
    try:
        v = json.loads(db.setting(key) or "null")
    except ValueError:
        v = None
    return v if isinstance(v, type(default)) else default


def _sessions():
    now = time.time()
    return [s for s in _load("phone_sessions", []) if isinstance(s, dict) and s.get("until", 0) > now]


def phones():
    return len(_sessions())


def sign_out_all():
    from . import db
    with _phone_lock:
        db.set_setting("phone_sessions", "[]")
        _code.update(hash="", until=0.0)


def signed_in(cookie_header):
    from http.cookies import CookieError, SimpleCookie
    try:
        jar = SimpleCookie(cookie_header or "")
    except CookieError:
        return False
    if COOKIE not in jar:
        return False
    mine = _h(jar[COOKIE].value)
    return any([hmac.compare_digest(mine, str(s.get("hash", ""))) for s in _sessions()])


def try_sign_in(code, pin):
    """-> (token, "") when both are right, else ("", message). Every wrong try counts, and the lock comes back every time."""
    from . import db
    code = re.sub(r"[^A-Z0-9]", "", str(code).upper()[:32])
    with _phone_lock:  # one at a time, so guesses can't race past the counter
        now = time.time()
        lock = _load("phone_lock", {})
        if lock.get("until", 0) > now:
            return "", "Too many wrong tries. Wait %d minutes, or make a new code on your PC." % max(1, round((lock["until"] - now) / 60))
        code_ok = bool(_code["hash"]) and _code["until"] > now and hmac.compare_digest(_h(code), _code["hash"])
        pin_ok = pin_matches(pin, db.setting("phone_pin_hash"))
        if code_ok and pin_ok:
            _code.update(hash="", until=0.0)
            token = _secrets.token_urlsafe(32)
            live = sorted(_sessions(), key=lambda s: s["until"])[-9:]
            db.set_setting("phone_sessions", json.dumps(live + [{"hash": _h(token), "until": now + SESSION_SECONDS}]))
            db.set_setting("phone_lock", "")
            return token, ""
        fails, rounds = int(lock.get("fails", 0)) + 1, int(lock.get("rounds", 0))
        if fails >= TRIES:  # lock, start the count over, and wait twice as long next time (up to a day)
            wait = min(LOCK_SECONDS * 2 ** min(rounds, 8), 86400)
            lock = {"fails": 0, "rounds": rounds + 1, "until": now + wait}
            _code.update(hash="", until=0.0)
        else:
            lock = {"fails": fails, "rounds": rounds, "until": 0}
        db.set_setting("phone_lock", json.dumps(lock))
        return "", "That code or PIN isn't right. Codes work once and last 5 minutes."


# ---------------- links, files and pictures from outside ----------------

def safe_link(url):
    """Only web links. A "javascript:" link would run code when clicked."""
    url = str(url or "").strip()
    return url[:2000] if re.match(r"https?://[^\s/\\]+", url, re.I) and not re.search(r"[\x00-\x20\"<>\\]", url) else ""


def inside(folder, *parts):
    """The full path if it's really inside folder, else None."""
    if any(re.search(r"[\\:\x00-\x1f]", p) for p in parts):
        return None
    base = os.path.realpath(folder)
    full = os.path.realpath(os.path.join(base, *[x for p in parts for x in p.split("/")]))
    return full if os.path.normcase(full).startswith(os.path.normcase(base.rstrip(os.sep) + os.sep)) else None


def picture_kind(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return ""


def local_url(url):
    """The private AI has to be on this PC, because your money data is sent to it."""
    from urllib.parse import urlsplit
    try:
        p = urlsplit(url)
        ok = p.scheme in ("http", "https") and p.hostname in ("127.0.0.1", "localhost", "::1") and not p.username and (p.port or 1)
    except ValueError:
        ok = False
    if not ok:
        raise ValueError("The private AI address has to be on this PC, like http://127.0.0.1:11434.")
    return url.rstrip("/")

"""Tries to break into Backer, the way a hostile website, phone or file would.

Run from the Backer folder:   python -m app.security_check
The attacks run against a throwaway copy with made-up data in a temporary folder. Your real database is only opened
read-only, and only to answer yes/no questions. Nothing private is ever printed.
"""
import base64
import io
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import traceback
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL_DATA = os.environ.get("BACKER_DATA_DIR") or os.path.join(ROOT, "data")
TEMP = tempfile.mkdtemp(prefix="backer-check-")
os.environ["BACKER_DATA_DIR"] = os.path.join(TEMP, "data")  # everything imported below uses the made-up data
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import ai, db, insights, invest, mcpb, secure, server, simplefin, system  # noqa: E402

results = []
PC, PHONE, LAN = "127.0.0.1", "192.168.50.77", "192.168.50.10"
FAKE_LINK = "https://demo-user:demo-SECRET-123@bridge.simplefin.org/simplefin"
PIN = "84027519"


def check(name, ok, note=""):
    results.append((name, bool(ok)))
    print("  [%s] %s%s" % ("ok" if ok else "FAIL", name, "" if ok or not note else "  (%s)" % note))


def group(title):
    print("\n  " + title)


# ---------------- a pretend network connection, so no port is opened and Windows never asks about the firewall ----------------

class _Sock:
    def __init__(self, data):
        self.data, self.out = data, b""

    def makefile(self, mode, *a, **k):
        return io.BytesIO(self.data)

    def sendall(self, b):
        self.out += bytes(b)

    def settimeout(self, *a):
        pass

    def close(self):
        pass


class Answer:
    def __init__(self, raw):
        head, _, self.body = raw.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        self.code = int(lines[0].split()[1]) if raw else 0
        self.headers = {}
        for l in lines[1:]:
            k, _, v = l.partition(": ")
            self.headers[k.lower()] = v

    def json(self):
        return json.loads(self.body.decode("utf-8"))


def ask(method, path, body=None, headers=None, who=PC, raw_body=None):
    h = {"Host": ("127.0.0.1" if who == PC else LAN) + ":%d" % server.PORT}
    data = b""
    if method == "POST":
        data = raw_body if raw_body is not None else json.dumps(body or {}).encode()
        h.update({"Content-Type": "application/json", "X-Backer": "1", "Content-Length": str(len(data))})
    for k, v in (headers or {}).items():
        if v is None:
            h.pop(k, None)
        else:
            h[k] = v
    text = "%s %s HTTP/1.1\r\n" % (method, path)
    for k, v in h.items():
        for one in (v if isinstance(v, list) else [v]):
            text += "%s: %s\r\n" % (k, one)
    s = _Sock((text + "Connection: close\r\n\r\n").encode("latin-1") + data)
    server.Handler(s, (who, 50000), None)
    return Answer(s.out)


def everything():
    """Every row in the made-up database plus every file next to it."""
    rows = {t["name"]: repr(db.q('SELECT * FROM "%s"' % t["name"])) for t in db.q("SELECT name FROM sqlite_master WHERE type='table'")}
    files = sorted(os.path.join(a, f) for a, _, c in os.walk(db.DATA_DIR) for f in c if not f.startswith("backer.db-"))
    return rows, files


# ---------------- the checks ----------------

def real_copy():
    group("Your real Backer (yes/no only)")
    path = os.path.join(REAL_DATA, "backer.db")
    if not os.path.isfile(path):
        check("Your database was found", False)
        return
    uri = "file:" + ("/" if re.match(r"[A-Za-z]:", path) else "") + path.replace("\\", "/").replace("%", "%25").replace("#", "%23").replace("?", "%3f")
    c = sqlite3.connect(uri + "?mode=ro", uri=True, timeout=20)
    try:
        check("Your database opens and isn't damaged", c.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
        s = dict(c.execute("SELECT key, value FROM settings").fetchall())
    finally:
        c.close()
    link = s.get("simplefin_access_url") or ""
    if link:
        check("Your bank link is encrypted", link.startswith(secure.PREFIX))
        try:
            opened = secure.unprotect(link)
        except ValueError:
            opened = ""
        check("Backer can still open your bank link", opened.startswith("https://"))
    else:
        print("  [--] No bank link is saved right now")
        opened = ""
    if s.get("ai_key"):
        check("Your AI key is encrypted", s["ai_key"].startswith(secure.PREFIX))
    check("The old readable PIN is gone", "phone_pin" not in s and "auth_secret" not in s)
    check("Phone access is off", s.get("phone_access") != "1")
    with open(path, "rb") as f:
        raw = f.read()
    secret = re.search(r"//[^:/@]*:([^@]+)@", opened)
    left = (secret and secret.group(1).encode() in raw) or re.search(rb"https://[^\s/:@]{3,}:[^\s/@]{3,}@[a-z.-]*simplefin", raw) or b"sk-ant-" in raw
    check("No readable copy of the link or a Claude key is left in the database file", not left)


class _NoTimer:
    def __init__(self, *a, **k):
        pass

    def start(self):
        pass


def _off(*a, **k):
    raise ValueError("Turned off during the check.")


def setup():
    # If a lock is broken, the attacks below would get through. Make sure they can't touch anything real.
    server.threading = type("T", (), {"Timer": _NoTimer, "Thread": server.threading.Thread})
    server.subprocess = type("S", (), {"Popen": staticmethod(_off)})
    system.set_shortcut = system.adopt_data = ai._call = ai._call_local = invest._get = _off
    system.shortcut_status = lambda: {"windows": False}
    system.find_other_data = lambda *a: []
    ai.ollama_models = lambda: {"running": False, "models": []}
    db.get()
    for i, (n, k, b) in enumerate((("Demo Checking", "cash", 500), ("Demo Card", "credit", -40), ("Demo Roth", "retirement", 100))):
        db.run("INSERT INTO accounts(id,name,org,kind,source,balance) VALUES(?,?,?,?,'manual',?)", ("a%d" % i, n, "Demo Bank", k, b))
    t = insights.today().isoformat()
    db.run("INSERT INTO transactions(id,account_id,date,amount,description,payee) VALUES('t1','a0',?,-12.5,'DEMO TACOS','DEMO TACOS')", (t,))
    db.run("INSERT INTO transactions(id,account_id,date,amount,description,payee) VALUES('t2','a2',?,50,'CONTRIBUTION','CONTRIBUTION')", (t,))
    db.run("INSERT INTO transactions(id,account_id,date,amount,description,payee) VALUES('t3','a0',?,20,'DEMOSHOP REFUND','DEMOSHOP')", (t,))
    db.set_setting("simplefin_access_url", FAKE_LINK)
    db.set_setting("last_sync", time.strftime("%Y-%m-%d %H:%M"))


def fake_sites():
    group("1. A hostile website")
    P = server.PORT
    gets = sorted(p for m, p in server.ROUTES if m == "GET") + ["/", "/style.css", "/covers/x.png", "/api/export.xlsx", "/api/mcp/download", "/nope"]
    posts = sorted(p for m, p in server.ROUTES if m == "POST") + ["/api/login"]
    before = everything()
    evil = ["evil.example:%d" % P, "evil.example", "127.0.0.1", "127.0.0.1:1", "localhost.:%d" % P, "127.0.0.1.evil.example:%d" % P, "%s:%d" % (LAN, P), ""]
    bad = [(p, e) for p in gets for e in evil if ask("GET", p, headers={"Host": e}).code != 403]
    check("A fake Host is refused on all %d pages and reads" % len(gets), not bad, str(bad[:3]))
    bad = [(p, e) for p in posts for e in evil if ask("POST", p, headers={"Host": e, "Origin": "http://" + e}).code != 403]
    check("A fake Host is refused on all %d saves, even with a matching Origin" % len(posts), not bad, str(bad[:3]))
    check("A missing Host, or two of them, is refused", ask("GET", "/", headers={"Host": None}).code == 403 and
          ask("GET", "/", headers={"Host": ["127.0.0.1:%d" % P, "evil.example"]}).code == 403)
    bad = [p for p in posts for o in ("http://evil.example", "null", "https://127.0.0.1:%d" % P, "http://127.0.0.1:1") if ask("POST", p, headers={"Origin": o}).code != 403]
    check("Another website's Origin is refused on every save", not bad, str(bad[:3]))
    check("Another website can't load Backer's data into its page", ask("GET", "/api/accounts", headers={"Sec-Fetch-Site": "cross-site"}).code == 403)
    check("None of that changed anything", everything() == before)
    check("Backer's own page still works", ask("GET", "/").code == 200 and ask("GET", "/api/accounts", headers={"Host": "localhost:%d" % P}).code == 200)


def requests():
    group("2. Reading, saving and size")
    server.housekeeping()
    db.run("DELETE FROM contributions")
    before, broke = everything(), []
    for m, p in sorted(server.ROUTES):
        if m == "GET":
            for q in ("", "?refresh=1&all=1"):
                a = ask("GET", p + q)
                if a.code != 200:
                    broke.append((p, a.code))
    ask("GET", "/api/export.xlsx")
    ask("GET", "/api/mcp/download")
    check("Opening every page changes nothing", everything() == before)
    check("Every page still loads", not broke, str(broke[:4]))
    server.housekeeping()
    check("Roth deposits still update on their own after a save", db.q1("SELECT COUNT(*) AS n FROM contributions")["n"] == 1)
    save = "/api/settings/save"
    check("A save without Backer's header is refused", ask("POST", save, headers={"X-Backer": None}).code == 403)
    check("A save that isn't JSON is refused", ask("POST", save, headers={"Content-Type": "text/plain"}).code == 415)
    check("Broken or odd JSON is refused", [ask("POST", save, raw_body=b).code for b in (b"{", b"[1]", b"\xff\xff", b"[" * 9000)] == [400] * 4)
    check("Too big is refused before it's read", ask("POST", save, headers={"Content-Length": str(2 * 1024 * 1024)}).code == 413)
    check("No size, a fake size or a chunked upload is refused", [ask("POST", save, headers=h).code for h in
          ({"Content-Length": None}, {"Content-Length": "-1"}, {"Content-Length": ["2", "3"]}, {"Transfer-Encoding": "chunked"})] == [411] * 4)
    check("A normal save works", ask("POST", save, {"cushion": 75}).code == 200 and db.setting("cushion") == "75.0")


def secrets_():
    group("3. Bank link and keys")
    db.set_setting("ai_key", "sk-ant-demo-KEY-456")
    raw = open(db.DB_PATH, "rb").read()
    b = system.backup("check")
    raw2 = open(b["path"], "rb").read()
    check("The bank link and AI key can't be read in the database or a new backup",
          not any(w in r for r in (raw, raw2) for w in (b"demo-SECRET-123", b"demo-KEY-456")))
    check("Backer itself can still use them", db.setting("simplefin_access_url") == FAKE_LINK and db.setting("ai_key") == "sk-ant-demo-KEY-456")
    text = ask("GET", "/api/settings").body + ask("GET", "/api/dashboard").body
    check("They're never sent to the page", b"demo-SECRET" not in text and b"demo-KEY" not in text and b"dpapi:" not in text)
    db.run("UPDATE settings SET value=? WHERE key='simplefin_access_url'", (secure.PREFIX + base64.b64encode(b"from another pc").decode(),))
    check("A link from another PC is treated as not connected", db.setting("simplefin_access_url") == "" and ask("GET", "/api/settings").json()["simplefin_connected"] is False)
    # an old, readable database gets cleaned up
    old = os.path.join(TEMP, "old.db")
    c = sqlite3.connect(old)
    c.executescript("CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT)")
    for kv in (("simplefin_access_url", FAKE_LINK), ("ai_key", "sk-ant-demo-KEY-456"), ("phone_pin", "4821"), ("auth_secret", "demo-auth"), ("phone_access", "1")):
        c.execute("INSERT INTO settings VALUES(?,?)", kv)
    c.commit()
    secure.upgrade(c)
    now = dict(c.execute("SELECT key, value FROM settings").fetchall())
    c.close()
    raw = open(old, "rb").read()
    check("Updating an old database encrypts the link, drops the old PIN and turns phones off", now["simplefin_access_url"].startswith(secure.PREFIX) and
          secure.unprotect(now["simplefin_access_url"]) == FAKE_LINK and "phone_pin" not in now and "auth_secret" not in now and now["phone_access"] == "0")
    check("No readable traces are left in that file", not any(w in raw for w in (b"demo-SECRET-123", b"demo-KEY-456", b"4821", b"demo-auth")))
    check("Links with passwords are taken out of the log", "demo-SECRET" not in secure.scrub("x " + FAKE_LINK + " y") and "demo-KEY" not in secure.scrub("sk-ant-demo-KEY-456"))
    db.set_setting("simplefin_access_url", FAKE_LINK)


def sync():
    group("4. Bank sync")
    seen = []
    now = int(time.time())

    class Reply(io.BytesIO):
        pass

    class Bank:
        def open(self, req, timeout=0):
            seen.append(req)
            if "/claim/" in req.full_url:
                return Reply(FAKE_LINK.encode())
            return Reply(json.dumps({"errors": ["<img src=x onerror=alert(1)>"], "accounts": [{"id": "DEMO1", "name": "Demo Share Draft", "org": {"name": "Demo CU"},
                         "balance": "321.09", "balance-date": now, "transactions": [
                             {"id": "S1", "posted": now, "amount": "-4.25", "description": "DEMO COFFEE", "payee": "Demo Coffee"}]}]}).encode())
    real, simplefin._opener = simplefin._opener, Bank()
    try:
        ask("POST", "/api/simplefin/disconnect")
        off = ask("POST", "/api/simplefin/sync").code
        a = ask("POST", "/api/simplefin/connect", {"token": base64.b64encode(b"https://bridge.simplefin.org/simplefin/claim/DEMO").decode()})
        b = ask("POST", "/api/simplefin/sync", {"days": 90})
        want = "Basic " + base64.b64encode(b"demo-user:demo-SECRET-123").decode()
        check("Disconnect, connect and sync work with the encrypted link", off == 400 and a.code == 200 and b.code == 200 and
              db.q1("SELECT balance FROM accounts WHERE id='sf:DEMO1'")["balance"] == 321.09 and db.q1("SELECT COUNT(*) AS n FROM transactions WHERE id='sf:S1'")["n"] == 1)
        check("Syncing twice doesn't double anything, and SimpleFIN gets the right key", b.json()["new"] == 0 and seen[-1].get_header("Authorization") == want)
        check("Code hidden in a SimpleFIN message is taken out", "<" not in b.json()["message"])
        n = len(seen)
        bad = [ask("POST", "/api/simplefin/connect", {"token": base64.b64encode(u).decode()}).code for u in
               (b"https://evil.example/claim/x", b"http://bridge.simplefin.org/claim/x", b"https://bridge.simplefin.org.evil.example/x", b"file:///c:/x")]
        check("A setup token for any other website is refused", bad == [400] * 4 and len(seen) == n)
    finally:
        simplefin._opener = real
    try:
        simplefin._StayOnSimpleFIN().redirect_request(None, None, 302, "", {}, "https://evil.example/")
        ok = False
    except ValueError:
        ok = True
    check("The bank link is never sent along to another website", ok)


def phone():
    group("5. Phone access")
    clock = [time.time()]
    real_time, real_lan = secure.time.time, server._lan_ip
    P = server.PORT
    check("Off by default: a phone gets nothing", ask("GET", "/", who=PHONE).code == 403 and ask("GET", "/api/accounts", who=PHONE).code == 403)
    bad = [p for p in ("1234", "1234567", "12345678", "87654321", "11111111", "abcdefgh") if ask("POST", "/api/settings/save", {"phone_pin": p}).code != 400]
    check("Short and easy PINs are refused", not bad, str(bad))
    check("It can't be turned on without a PIN", ask("POST", "/api/settings/save", {"phone_access": True}).code == 400)
    ask("POST", "/api/settings/save", {"phone_pin": PIN})
    ask("POST", "/api/settings/save", {"phone_access": True})
    check("The PIN can't be read back from the database", PIN.encode() not in open(db.DB_PATH, "rb").read())
    server.SERVER_HOST, server._lan_ip = "0.0.0.0", lambda: LAN

    class Clock:
        time = staticmethod(lambda: clock[0])
    secure.time = Clock
    login = lambda code, pin: ask("POST", "/api/login", {"code": code, "pin": pin}, who=PHONE)
    code = lambda: ask("POST", "/api/phone/code").json()["code"]
    try:
        page = ask("GET", "/", who=PHONE)
        locked = [ask(m, p, who=PHONE).code for m, p in list(server.ROUTES)]
        check("Not signed in: every one of %d routes is locked" % len(locked), set(locked) == {401} and b"Code from your PC" in page.body)
        check("A phone has to use this PC's own address too", ask("GET", "/", who=PHONE, headers={"Host": "evil.example:%d" % P}).code == 403 and
              ask("GET", "/", who=PHONE, headers={"Host": "127.0.0.1:%d" % P}).code == 403)
        c = code()
        check("The PIN alone, or the code alone, isn't enough", login("", PIN).code == 401 and login("AAAA-AAAA", PIN).code == 401 and login(c, "99999999").code == 401)
        c = code()
        a = login(c.lower(), PIN)
        cookie = a.headers.get("set-cookie", "")
        me = {"Cookie": cookie.split(";")[0]}
        check("The code plus the PIN signs in", a.code == 200 and ask("GET", "/api/accounts", who=PHONE, headers=me).code == 200)
        check("The sign-in cookie is locked down", "HttpOnly" in cookie and "SameSite=Strict" in cookie and len(cookie.split("=")[1].split(";")[0]) >= 40)
        check("A code only works once", login(c, PIN).code == 401)
        c = code()
        clock[0] += secure.CODE_SECONDS + 1
        check("A code runs out after 5 minutes", login(c, PIN).code == 401)
        bad = [p for p in server.PC_ONLY if ask("POST" if ("POST", p) in server.ROUTES else "GET", p, who=PHONE, headers=me).code != 403]
        bad += [k for k in server.PC_ONLY_SETTINGS if ask("POST", "/api/settings/save", {k: "x"}, who=PHONE, headers=me).code != 403]
        check("Bank link, keys and phone settings stay on the PC", not bad, str(bad))
        ask("POST", "/api/phone/code")  # clears earlier wrong tries
        waits = []
        for _ in range(3):  # the old lock only worked the first time
            codes = [login("AAAA-AAAA", "99999999").code for _ in range(secure.TRIES + 3)]
            until = json.loads(db.setting("phone_lock"))["until"] - clock[0]
            waits.append((codes == [401] * secure.TRIES + [429] * 3, round(until)))
            clock[0] += until + 1
        check("Wrong guesses lock it, and lock it again every time after", all(w[0] for w in waits), str(waits))
        check("Each lock lasts longer than the last", waits[0][1] < waits[1][1] < waits[2][1])
        [login("AAAA-AAAA", "99999999") for _ in range(secure.TRIES)]
        with secure._phone_lock:
            secure._code.update(hash=secure._h("GOODCODE"), until=clock[0] + 60)
        check("While it's locked, even the right code and PIN are refused", login("GOODCODE", PIN).code == 429)
        a2 = login(code(), PIN)
        me2 = {"Cookie": a2.headers.get("set-cookie", "").split(";")[0]}
        ok = ask("GET", "/api/accounts", who=PHONE, headers=me).code == 200 and ask("GET", "/api/accounts", who=PHONE, headers=me2).code == 200
        ask("POST", "/api/phone/signout")
        check("Sign out all phones works right away", ok and [ask("GET", "/api/accounts", who=PHONE, headers=h).code for h in (me, me2)] == [401, 401])
        me = {"Cookie": login(code(), PIN).headers.get("set-cookie", "").split(";")[0]}
        ask("POST", "/api/settings/save", {"phone_access": False})
        check("Turning phone access off cuts phones off right away", ask("GET", "/api/accounts", who=PHONE, headers=me).code == 403)
    finally:
        secure.time = time
        server.SERVER_HOST, server._lan_ip = "127.0.0.1", real_lan
        db.set_setting("phone_access", "0")
    assert real_time is time.time


def files():
    group("6. Files, pages and outside text")
    covers = server.COVERS_DIR
    os.makedirs(covers, exist_ok=True)
    os.makedirs(covers + "-old", exist_ok=True)
    for p in (covers + "-old", db.DATA_DIR):
        with open(os.path.join(p, "secret.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\nsecret")
    tries = ["/covers/../covers-old/secret.png", "/covers/..\\covers-old\\secret.png", "/covers/../secret.png", "/covers/%2e%2e/secret.png", "/covers/../backer.db",
             "/../data/backer.db", "/..\\..\\data\\backer.db", "/../server.py", "/..\\server.py", "/" + db.DB_PATH.replace("\\", "/"), "/covers/" + db.DB_PATH, "/covers/secret.png:x"]
    got = [(t, ask("GET", t).code) for t in tries]
    check("Nothing outside the allowed folders can be opened", all(c in (400, 403, 404) for _, c in got), str([g for g in got if g[1] == 200]))
    check("A folder with a similar name doesn't count as inside", secure.inside(covers, "../covers-old/secret.png") is None)
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 40
    up = lambda kind, data: ask("POST", "/api/accounts/card", {"id": "a0", "image": "data:image/%s;base64,%s" % (kind, base64.b64encode(data).decode())}).code
    check("A fake picture is refused, and a real one still works as a card cover", up("png", b"<script>alert(1)</script>") == 400 and up("png", png) == 200 and
          ask("GET", "/covers/a0.png").headers.get("content-type") == "image/png")
    a = [ask("GET", "/"), ask("GET", "/api/accounts"), ask("GET", "/nope"), ask("GET", "/", headers={"Host": "evil.example"}), ask("POST", "/api/quit")]
    need = {"content-security-policy", "x-content-type-options", "x-frame-options", "referrer-policy", "cross-origin-resource-policy"}
    csp = a[0].headers["content-security-policy"]
    check("Every answer has the safety headers, refusals too", all(need <= set(x.headers) for x in a))
    check("The page rules block outside code and framing", "script-src 'self';" in csp and "frame-ancestors 'none'" in csp and "default-src 'none'" in csp)
    ask("POST", "/api/wishlist/add", {"name": "demo", "price": 5, "link": "javascript:alert(1)"})
    ask("POST", "/api/wishlist/add", {"name": "demo2", "price": 5, "link": "https://example.com/a?b=1"})
    check("Script links aren't saved, and web links are", [w["link"] for w in db.q("SELECT link FROM wishlist ORDER BY id")] == ["", "https://example.com/a?b=1"])
    check("The private AI can only be on this PC", [ask("POST", "/api/settings/save", {"ollama_url": u}).code for u in
          ("http://evil.example:11434", "http://127.0.0.1@evil.example", "file:///c:/x", "http://127.0.0.1:11434")] == [400, 400, 400, 200])


def statements():
    group("7. Statement import")
    # the lines Backer's page pulls out of a PDF, with an attack hidden in one store name
    d = insights.today()
    lines = ["Demo Bank Statement", "Date Description Amount", d.strftime("%m/%d/%Y") + " DEMO MARKET -$23.45", d.strftime("%m/%d/%Y") + " <img src=x onerror=alert(1)> SHOP -$5.00"]
    p = ask("POST", "/api/import/preview", {"lines": lines})
    check("A PDF statement is read, and Backer picks your matching account", p.code == 200 and p.json()["count"] == 2 and (p.json()["suggest_account"] or {}).get("name") == "Demo Checking",
          p.body[:200].decode("utf-8", "replace") if p.code != 200 else "")
    a = ask("POST", "/api/import/commit", {"lines": lines, "account_id": "a0"}).json()
    b = ask("POST", "/api/import/commit", {"lines": lines, "account_id": "a0"}).json()
    check("It imports once, and a second time adds nothing", a.get("added") == 2 and b.get("added") == 0, "%s %s" % (a.get("added"), b.get("added")))


def one_copy():
    group("8. Only one Backer at a time")
    if not secure.IS_WINDOWS:
        return
    first = server.Server(("127.0.0.1", 0), server.Handler)  # this PC only, so Windows doesn't ask about the firewall
    port, got = first.server_address[1], []
    try:
        for reuse in (False, True):  # another Backer, then a program that asks to share the port
            s = socket.socket()
            try:
                if reuse:
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind(("127.0.0.1", port))
                got.append("shared")
            except OSError:
                got.append("refused")
            finally:
                s.close()
        check("No other program can share Backer's port", got == ["refused", "refused"], str(got))
    finally:
        first.server_close()
    code = "import sys; sys.path.insert(0, sys.argv[1]); from app import server; print('first' if server._claim() else 'second')"
    try2 = lambda: subprocess.run([sys.executable, "-c", code, ROOT], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60, creationflags=0x08000000).stdout.decode().strip()
    alone = try2()
    mine = server._claim()
    check("A second Backer notices the first one and stops", alone == "first" and mine and try2() == "second")


def claude():
    group("9. Claude extension")
    box = os.path.join(TEMP, "ext")
    zipfile.ZipFile(io.BytesIO(mcpb.build_bytes())).extractall(box)
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "check", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"}, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "list_accounts", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "get_overview", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "roth_ira", "arguments": {}}}]
    env = dict(os.environ, BACKER_HOME=ROOT, BACKER_DATA_DIR=db.DATA_DIR)
    r = subprocess.run([sys.executable, os.path.join(box, "server", "main.py")], input="".join(json.dumps(m) + "\n" for m in msgs).encode(),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90, env=env, creationflags=0x08000000 if secure.IS_WINDOWS else 0)
    out = {m.get("id"): m for m in (json.loads(l) for l in r.stdout.decode("utf-8").splitlines() if l.strip())}
    tools = ((out.get(2) or {}).get("result") or {}).get("tools") or []
    ok = [not ((out.get(i) or {}).get("result") or {"isError": True}).get("isError") for i in (3, 4, 5)]
    check("It starts, lists its tools and reads accounts", len(tools) >= 18 and all(ok) and "Demo Checking" in json.dumps(out[3]), "%d tools, %s" % (len(tools), ok))
    check("It never shows the bank link or keys", b"demo-SECRET" not in r.stdout and b"demo-KEY" not in r.stdout and b"dpapi:" not in r.stdout)


def main():
    print("\n  BACKER SECURITY CHECK (v%s)" % server.VERSION)
    print("  The attacks use a throwaway copy with made-up data.")
    for fn in ([] if "--fake-only" in sys.argv else [real_copy]) + [setup, fake_sites, requests, secrets_, sync, phone, files, statements, one_copy, claude]:
        try:
            fn()
        except Exception as e:
            t = traceback.extract_tb(sys.exc_info()[2])[-1]
            check("%s finished" % fn.__name__.strip("_"), False, "%s at %s line %s" % (type(e).__name__, os.path.basename(t.filename), t.lineno))
            if "--debug" in sys.argv:
                traceback.print_exc()
    db.close()
    shutil.rmtree(TEMP, ignore_errors=True)
    bad = [n for n, ok in results if not ok]
    print("\n  %d of %d checks passed" % (len(results) - len(bad), len(results)))
    print("\n  RESULT: " + ("PASS" if not bad else "FAIL. " + "; ".join(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

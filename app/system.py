"""Backups, Excel export, Windows shortcuts / start-with-Windows, phone access."""
import datetime as dt
import glob
import io
import os
import socket
import sqlite3
import subprocess
import sys
import zipfile
from xml.sax.saxutils import escape

from . import db, insights, secure

BACKUP_DIR = os.path.join(db.DATA_DIR, "backups")
IS_WINDOWS = sys.platform.startswith("win")


# ---------------- backups ----------------

def backup(tag="manual", keep=20):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    name = "backer-%s-%s.db" % (dt.datetime.now().strftime("%Y-%m-%d-%H%M%S"), tag)
    path = os.path.join(BACKUP_DIR, name)
    with db._lock:
        dest = sqlite3.connect(path)
        db.get().backup(dest)
        dest.close()
    files = sorted(glob.glob(os.path.join(BACKUP_DIR, "backer-*.db")))
    for old in files[:-keep]:
        try:
            os.remove(old)
        except OSError:
            pass
    return {"path": path, "name": name}


def auto_backup():
    today = dt.date.today().isoformat()
    if db.setting("last_auto_backup") != today and db.q1("SELECT COUNT(*) AS n FROM transactions")["n"]:
        backup("auto")
        db.set_setting("last_auto_backup", today)


def list_backups():
    files = sorted(glob.glob(os.path.join(BACKUP_DIR, "backer-*.db")), reverse=True)
    return [{"name": os.path.basename(f), "size": os.path.getsize(f)} for f in files]


# ---------------- Excel export (no libraries: an .xlsx is a zip of XML) ----------------

def _col(n):
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _sheet_xml(rows, widths):
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
           '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>',
           '<cols>' + "".join('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (i + 1, i + 1, w) for i, w in enumerate(widths)) + '</cols>',
           '<sheetData>']
    for ri, row in enumerate(rows):
        cells = []
        for ci, v in enumerate(row):
            ref = "%s%d" % (_col(ci), ri + 1)
            style = ' s="1"' if ri == 0 else (' s="2"' if isinstance(v, float) else "")
            if v is None or v == "":
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                cells.append('<c r="%s"%s><v>%s</v></c>' % (ref, style, repr(float(v)) if isinstance(v, float) else v))
            else:
                cells.append('<c r="%s" t="inlineStr"%s><is><t xml:space="preserve">%s</t></is></c>' % (ref, style, escape(str(v))))
        out.append('<row r="%d">%s</row>' % (ri + 1, "".join(cells)))
    out.append('</sheetData><autoFilter ref="A1:%s%d"/></worksheet>' % (_col(max(len(rows[0]) - 1, 0)), max(len(rows), 1)))
    return "".join(out)


def _xlsx(sheets):
    buf = io.BytesIO()
    z = zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED)
    z.writestr("[Content_Types].xml",
               '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
               '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
               '<Default Extension="xml" ContentType="application/xml"/>'
               '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
               '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
               + "".join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % (i + 1)
                         for i in range(len(sheets))) + '</Types>')
    z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
    z.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
               'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
               + "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(n), i + 1, i + 1) for i, (n, _, _) in enumerate(sheets))
               + '</sheets></workbook>')
    z.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               + "".join('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet%d.xml"/>' % (i + 1, i + 1)
                         for i in range(len(sheets)))
               + '<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>' % (len(sheets) + 1))
    z.writestr("xl/styles.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
               '<numFmts count="1"><numFmt numFmtId="164" formatCode="&quot;$&quot;#,##0.00;[Red]-&quot;$&quot;#,##0.00"/></numFmts>'
               '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
               '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
               '<fill><patternFill patternType="solid"><fgColor rgb="FF16A34A"/></patternFill></fill></fills>'
               '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
               '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
               '<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
               '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
               '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>'
               '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
    for i, (_, rows, widths) in enumerate(sheets):
        z.writestr("xl/worksheets/sheet%d.xml" % (i + 1), _sheet_xml(rows, widths))
    z.close()
    return buf.getvalue()


def export_xlsx():
    tx = db.q("SELECT t.date, t.description, t.payee, t.category, a.name AS account, t.amount, t.notes FROM transactions t "
              "LEFT JOIN accounts a ON a.id=t.account_id ORDER BY t.date DESC")
    t_rows = [["Date", "Description", "Merchant", "Category", "Account", "Amount", "Notes"]] + \
             [[r["date"], r["description"], r["payee"], r["category"], r["account"] or "", float(r["amount"]), r["notes"]] for r in tx]
    inc = insights.income_report()
    m_rows = [["Month", "Paychecks", "Income", "Spent", "Difference"]] + \
             [[m["month"], m["paychecks"], float(m["income"]), float(m["spent"]), float(m["income"] - m["spent"])] for m in inc["months"]]
    kinds = insights.kind_map()
    cat_rows = [["Month", "Category", "Spent"]]
    for r in db.q("SELECT substr(date,1,7) AS m, category, SUM(amount) AS t FROM transactions WHERE amount < 0 GROUP BY m, category ORDER BY m DESC, t"):
        if kinds.get(r["category"], "expense") == "expense":
            cat_rows.append([r["m"], r["category"], float(-r["t"])])
    a_rows = [["Account", "Bank / app", "Type", "Balance"]] + \
             [[a["name"], a["org"], a["kind"], float(a["balance"])] for a in db.q("SELECT * FROM accounts")]
    b_rows = [["Bill", "Amount", "How often", "Due day", "Active"]] + \
             [[b["name"], float(b["amount"]), b["cadence"], b["due_day"] or "auto", "yes" if b["active"] else "no"] for b in db.q("SELECT * FROM bills")]
    data = _xlsx([("Transactions", t_rows, [12, 44, 24, 18, 20, 12, 24]),
                  ("Monthly", m_rows, [12, 11, 12, 12, 12]),
                  ("By category", cat_rows, [10, 20, 12]),
                  ("Accounts", a_rows, [24, 24, 10, 12]),
                  ("Bills", b_rows, [26, 10, 11, 9, 8])])
    return "Backer-export-%s.xlsx" % dt.date.today().isoformat(), data


# ---------------- Windows shortcuts ----------------

def _ps(script):
    if not IS_WINDOWS:
        raise ValueError("Shortcuts only work on Windows.")
    flags = 0x08000000  # CREATE_NO_WINDOW
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                       capture_output=True, text=True, timeout=30, creationflags=flags)
    if r.returncode != 0:
        raise ValueError("Windows wouldn't make the shortcut: " + (r.stderr or r.stdout).strip()[:200])
    return r.stdout.strip()


def _special_folder(name):
    return _ps("[Environment]::GetFolderPath('%s')" % name)


def _make_shortcut(path, args):
    bat = os.path.join(db.ROOT_DIR, "Start Backer.bat")
    icon = os.path.join(db.APP_DIR, "web", "backer.ico")
    q = lambda s: s.replace("'", "''")
    _ps("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s'); $s.TargetPath='%s'; $s.Arguments='%s'; "
        "$s.WorkingDirectory='%s'; $s.IconLocation='%s'; $s.WindowStyle=7; $s.Description='Backer - the Bank tracker'; $s.Save()"
        % (q(path), q(bat), q(args), q(db.ROOT_DIR), q(icon)))


def shortcut_status():
    if not IS_WINDOWS:
        return {"windows": False}
    try:
        desk = os.path.join(_special_folder("Desktop"), "Backer.lnk")
        start = os.path.join(_special_folder("Startup"), "Backer.lnk")
    except Exception:
        return {"windows": True, "error": True}
    return {"windows": True, "desktop": os.path.exists(desk), "startup": os.path.exists(start),
            "desktop_path": desk, "startup_path": start}


def set_shortcut(which, on):
    folder = "Desktop" if which == "desktop" else "Startup"
    path = os.path.join(_special_folder(folder), "Backer.lnk")
    if on:
        _make_shortcut(path, "--quiet" if which == "desktop" else "--quiet --no-browser")
    elif os.path.exists(path):
        os.remove(path)
    return shortcut_status()


# ---------------- phone access ----------------

def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is sent; just picks the Wi-Fi/Ethernet address
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


# ---------------- finding data from another Backer folder ----------------

def _candidate_roots():
    home = os.path.expanduser("~")
    roots = [os.path.dirname(db.ROOT_DIR), os.path.dirname(os.path.dirname(db.ROOT_DIR))]
    for name in ("Downloads", "Documents", "Desktop", "OneDrive", os.path.join("OneDrive", "Documents"),
                 os.path.join("OneDrive", "Desktop")):
        roots.append(os.path.join(home, name))
    seen, out = set(), []
    for r in roots:
        r = os.path.normpath(r)
        if r not in seen and os.path.isdir(r):
            seen.add(r)
            out.append(r)
    return out


def find_other_data(max_depth=4):
    mine = os.path.normcase(os.path.abspath(db.DB_PATH))
    found = {}
    for root in _candidate_roots():
        base_depth = root.rstrip(os.sep).count(os.sep)
        for dirpath, dirnames, filenames in os.walk(root):
            depth = dirpath.count(os.sep) - base_depth
            # don't wander into huge or irrelevant folders
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d.lower() not in
                           ("node_modules", "appdata", "backups", "exports", "$recycle.bin", "windows", "program files")]
            if depth >= max_depth:
                dirnames[:] = []
            if "backer.db" in filenames and os.path.basename(dirpath).lower() == "data":
                path = os.path.join(dirpath, "backer.db")
                if os.path.normcase(os.path.abspath(path)) == mine or path in found:
                    continue
                try:
                    st = db.stats(path)
                except Exception:
                    continue
                if st["transactions"] or st["simplefin"]:
                    st["path"] = path
                    st["folder"] = os.path.dirname(os.path.dirname(path))
                    st["modified"] = dt.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M")
                    found[path] = st
    return sorted(found.values(), key=lambda x: (x["transactions"], x["modified"]), reverse=True)


def adopt_data(path):
    """Use another folder's backer.db as this Backer's data (the current one is backed up first)."""
    path = os.path.abspath(path)
    allowed = [x["path"] for x in find_other_data()]
    if path not in [os.path.abspath(p) for p in allowed]:
        raise ValueError("That data file wasn't found anymore.")
    if db.q1("SELECT COUNT(*) AS n FROM transactions")["n"]:
        backup("before-adopt")
    db.close()
    os.makedirs(db.DATA_DIR, exist_ok=True)
    src = sqlite3.connect(path)
    dest = sqlite3.connect(db.DB_PATH)
    src.backup(dest)
    dest.close()
    src.close()
    db.get()  # reopens and upgrades it (and encrypts its saved keys)
    db.set_setting("phone_access", "0")  # another folder's phone settings don't carry over
    secure.sign_out_all()
    return {"ok": True, "stats": db.stats(db.DB_PATH)}


# ---------------- Windows notification (money weather) ----------------

def notify(title, text):
    """Show a Windows toast. Best effort: quietly does nothing if Windows says no."""
    if not IS_WINDOWS:
        return False
    q = lambda s: (s or "").replace("'", "''")[:240]
    script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
        "$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
        "[Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
        "$x = $t.GetElementsByTagName('text');"
        "$x.Item(0).AppendChild($t.CreateTextNode('%s')) > $null;"
        "$x.Item(1).AppendChild($t.CreateTextNode('%s')) > $null;"
        "$n = [Windows.UI.Notifications.ToastNotification]::new($t);"
        "$id = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show($n)" % (q(title), q(text)))
    try:
        _ps(script)
        return True
    except Exception:
        return False

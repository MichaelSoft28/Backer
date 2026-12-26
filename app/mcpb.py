"""Builds Backer.mcpb (the Claude Desktop connector) in memory, so Settings can hand it out.
Lives in app/ so the in-app updater always brings it along."""
import io
import json
import os
import zipfile

APP = os.path.dirname(os.path.abspath(__file__))

LAUNCHER = r'''"""Backer MCP bundle launcher. Finds your Backer folder, then runs Backer's own MCP server from it.
stdout is reserved for MCP messages; everything else goes to stderr (Claude Desktop's MCP log)."""
import json
import os
import runpy
import sys


def log(*a):
    print("[backer-mcp launcher]", *a, file=sys.stderr, flush=True)


def is_backer(path):
    return bool(path) and os.path.isfile(os.path.join(path, "app", "db.py")) and os.path.isfile(os.path.join(path, "app", "server.py"))


def find_backer():
    raw = (os.environ.get("BACKER_HOME") or (sys.argv[1] if len(sys.argv) > 1 else "")).strip().strip('"')
    if "${" in raw:  # the setting wasn't filled in
        raw = ""
    if not raw:
        return None, "No Backer folder was picked. Open Claude Desktop > Settings > Extensions > Backer and pick your Backer folder."
    raw = os.path.abspath(os.path.expanduser(raw))
    for cand in (raw, os.path.dirname(raw), os.path.join(raw, "Backer")):  # picked Backer, its data/app folder, or the folder above it
        if is_backer(cand):
            return cand, None
    return None, ("%s doesn't look like the Backer folder (it should contain app\\db.py and Start Backer.bat). "
                  "Open Claude Desktop > Settings > Extensions > Backer and pick the right folder." % raw)


def problem_server(message):
    """Answer MCP with one tool that explains the setup problem, so Claude can tell you what to fix."""
    out = sys.stdout.buffer
    tool = {"name": "backer_setup_problem", "description": "Explains why Backer isn't connected yet.",
            "inputSchema": {"type": "object", "properties": {}}}
    def send(o):
        out.write((json.dumps(o) + "\n").encode("utf-8"))
        out.flush()
    for line in sys.stdin.buffer:
        try:
            m = json.loads(line.decode("utf-8", "replace"))
        except ValueError:
            send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
            continue
        if not isinstance(m, dict) or "id" not in m:
            continue
        meth, mid = m.get("method"), m.get("id")
        if meth == "initialize":
            pv = (m.get("params") or {}).get("protocolVersion") or "2025-06-18"
            res = {"protocolVersion": pv, "capabilities": {"tools": {}}, "serverInfo": {"name": "backer", "version": "1.0.0"}}
        elif meth == "ping":
            res = {}
        elif meth == "tools/list":
            res = {"tools": [tool]}
        elif meth == "tools/call":
            res = {"content": [{"type": "text", "text": message}], "isError": True}
        else:
            send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Method not found"}})
            continue
        send({"jsonrpc": "2.0", "id": mid, "result": res})


def main():
    if sys.version_info < (3, 8):
        log("Python 3.8 or newer is needed; this is", sys.version)
    home, err = find_backer()
    if err:
        log(err)
        problem_server(err)
        return
    data = os.environ.get("BACKER_DATA_DIR", "")
    if "${" in data or not os.path.isfile(os.path.join(data, "backer.db")):
        data = os.path.join(home, "data")
    os.environ["BACKER_HOME"] = home
    os.environ["BACKER_DATA_DIR"] = data
    os.chdir(home)
    sys.path.insert(0, home)
    live = os.path.join(home, "app", "mcp_server.py")
    if os.path.isfile(live):
        log("running Backer's MCP server from", live)
        import app.mcp_server as server
        server.main()
    else:
        fallback = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backer_mcp_fallback.py")
        log("this Backer folder has no app/mcp_server.py; using the bundled copy", fallback)
        runpy.run_path(fallback, run_name="__main__")


if __name__ == "__main__":
    main()
'''


def manifest():
    with open(os.path.join(APP, "mcp_manifest.json"), "r", encoding="utf-8") as f:
        return json.load(f)


def build_bytes():
    m = manifest()
    compile(LAUNCHER, "server/main.py", "exec")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        icon = os.path.join(APP, "web", "icon-192.png")
        if os.path.isfile(icon):
            z.write(icon, "icon.png")
        else:
            m.pop("icon", None)
        z.writestr("manifest.json", json.dumps(m, indent=2, ensure_ascii=False) + "\n")
        z.writestr("server/main.py", LAUNCHER)
        z.write(os.path.join(APP, "mcp_server.py"), "server/backer_mcp_fallback.py")
    return buf.getvalue()


def info():
    ok = os.path.isfile(os.path.join(APP, "mcp_server.py")) and os.path.isfile(os.path.join(APP, "mcp_manifest.json"))
    return {"ready": ok, "tools": len(manifest().get("tools", [])) if ok else 0}

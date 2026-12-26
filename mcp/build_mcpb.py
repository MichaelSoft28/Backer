"""Pack Backer's MCP server into Backer.mcpb for Claude Desktop (Settings > Extensions > Advanced settings > Install Extension).

Run from anywhere:   python mcp/build_mcpb.py      (Python standard library only)
Easier: in Backer, Settings > Let Claude read Backer > Download Backer.mcpb (same file).

The bundle is built by app/mcpb.py from app/mcp_manifest.json and app/mcp_server.py, so it always
matches your Backer version. The launcher inside runs the server from the Backer folder you pick at install.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from app import mcpb  # noqa: E402

OUT = os.path.join(HERE, "Backer.mcpb")

if __name__ == "__main__":
    data = mcpb.build_bytes()
    with open(OUT, "wb") as f:
        f.write(data)
    print("Built %s (%d bytes)" % (OUT, len(data)))

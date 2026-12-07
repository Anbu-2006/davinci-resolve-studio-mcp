"""Run the official MCP conformance suite (@modelcontextprotocol/conformance 0.1.16, MIT) against the test-only HTTP mode.

    python scripts/conformance.py            # exit 0 when every failure is listed in evals/conformance/expected-failures.yaml
Needs Node.js (npx). The server runs on 127.0.0.1 only and is stopped afterwards.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8765


def main() -> int:
    npx = shutil.which("npx.cmd") or shutil.which("npx")
    if not npx:
        print("conformance: skipped (no npx)")
        return 0
    env = {**os.environ, "RESOLVE_STUDIO_MCP_PROJECTS": "MCP_TEST"}
    server = subprocess.Popen([sys.executable, "-m", "resolve_studio_mcp.server", "--http", f"127.0.0.1:{PORT}"], env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # fmt: skip
    try:
        time.sleep(6)
        res = subprocess.run([npx, "-y", "@modelcontextprotocol/conformance@0.1.16", "server", "--url", f"http://127.0.0.1:{PORT}/mcp",
                              "--expected-failures", str(ROOT / "evals" / "conformance" / "expected-failures.yaml")],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)  # fmt: skip
        print("\n".join(res.stdout.splitlines()[-3:]))
        return res.returncode
    finally:
        server.kill()
        server.wait()


if __name__ == "__main__":
    sys.exit(main())

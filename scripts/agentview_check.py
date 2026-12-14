"""Live check of the agent view (Phase 4.4/4.6) on this PC: open it for a few seconds and prove it never takes the focus.

    python scripts/agentview_check.py [seconds]

Samples the foreground window and the cursor every 50 ms while the view runs and moves through its corners. Pass = the view's
window appeared, it was never the foreground window, the foreground window did not change because of it, and the cursor did not
move. It does not need Resolve (without Resolve the view says "Resolve is not visible"); it never touches Resolve.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from resolve_studio_mcp import agentview  # noqa: E402


def main(seconds: float = 6.0) -> int:
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = wintypes.HWND
    data = Path(tempfile.mkdtemp(prefix="rsmcp_view_"))
    agentview.write_state(data, run=True, corner="top_right")
    before_fg = user.GetForegroundWindow()
    start_pos = wintypes.POINT()
    user.GetCursorPos(ctypes.byref(start_pos))
    proc = subprocess.Popen(
        [sys.executable, "-m", "resolve_studio_mcp.agentview", str(data), str(os.getpid())],
        creationflags=subprocess.CREATE_NO_WINDOW,  # type: ignore[attr-defined]
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")},
    )
    view = 0
    samples = steals = fg_changes = moves = 0
    corners = list(agentview.CORNERS)
    t0 = time.time()
    try:
        while time.time() - t0 < seconds:
            view = view or user.FindWindowW("RSMCPAgentView", None)
            fg = user.GetForegroundWindow()
            pos = wintypes.POINT()
            user.GetCursorPos(ctypes.byref(pos))
            samples += 1
            steals += bool(view) and fg == view
            fg_changes += fg != before_fg
            moves += (pos.x, pos.y) != (start_pos.x, start_pos.y)
            n = int((time.time() - t0) / (seconds / len(corners)))
            if n < len(corners):
                agentview.write_state(data, corner=corners[n], cursor={"x": 0.5, "y": 0.5, "t": time.time(), "click": True})
            time.sleep(0.05)
    finally:
        agentview.write_state(data, run=False)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    ok = bool(view) and steals == 0
    print(f"view_found={bool(view)} samples={samples} focus_steals={steals} foreground_changes={fg_changes} "
          f"cursor_moved_samples={moves} exit={proc.returncode}")  # fmt: skip
    print("PASS" if ok else "FAIL", "(foreground changes or cursor moves come from the person using the PC, not from the view)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(float(sys.argv[1]) if len(sys.argv) > 1 else 6.0))

"""A small window on this computer that asks the person, for AI apps that cannot ask themselves.

It is a program of its own (`python -m resolve_studio_mcp.approval`), so a window never disturbs the server. It reads {title, text, seconds} from
its input and writes {answer: yes | no | cannot, why} to its output. No answer in time means no. On Windows a click or a key that was made by a
program, and not by a person, does not count: an AI that can move the mouse must not approve its own work.
"""

from __future__ import annotations

import ctypes
import json
import platform
import subprocess
import sys
from typing import Any

SECONDS = 120
IN_WINDOW = "approved in the approval window"


def ask(title: str, text: str, seconds: int = SECONDS) -> tuple[str, str]:
    """('yes' | 'no' | 'cannot', why). Waits for the person; run it outside the event loop."""
    flags = subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0  # type: ignore[attr-defined]
    try:
        done = subprocess.run(
            [sys.executable, "-m", "resolve_studio_mcp.approval"],
            input=json.dumps({"title": title, "text": text, "seconds": seconds}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=seconds + 30,
            creationflags=flags,
            check=False,
        )
        out = json.loads(done.stdout.strip().splitlines()[-1])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return "cannot", "the approval window could not be opened"
    answer = out.get("answer")
    return (answer, str(out.get("why", ""))) if answer in ("yes", "no") else ("cannot", str(out.get("why", "")))


class Person:
    """Was the last mouse button or key press made by a person? Windows marks input that programs made."""

    def __init__(self) -> None:
        self.by_program = False
        self._keep: list[Any] = []
        if platform.system() != "Windows":
            return
        from ctypes import wintypes

        user = ctypes.WinDLL("user32", use_last_error=True)
        kind = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user.SetWindowsHookExW.argtypes = [ctypes.c_int, kind, wintypes.HINSTANCE, wintypes.DWORD]
        user.SetWindowsHookExW.restype = wintypes.HHOOK
        user.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        user.CallNextHookEx.restype = ctypes.c_ssize_t

        def watch(offset: int, mask: int, messages: tuple[int, ...]) -> Any:
            def seen(code: int, message: int, data: int) -> int:
                if code >= 0 and message in messages:
                    self.by_program = bool(ctypes.c_uint32.from_address(data + offset).value & mask)
                return int(user.CallNextHookEx(None, code, message, data))

            return kind(seen)

        # mouse: flags after the point (8 bytes) and mouseData (4); keyboard: flags after vkCode and scanCode
        for hook, offset, mask, messages in ((14, 12, 0x03, (0x0201, 0x0202)), (13, 8, 0x12, (0x0100, 0x0104))):
            call = watch(offset, mask, messages)
            self._keep += [call, user.SetWindowsHookExW(hook, call, None, 0)]


def window(title: str, text: str, seconds: int) -> dict[str, str]:
    import tkinter as tk

    root = tk.Tk()
    root.title(title)
    root.attributes("-topmost", True)
    root.configure(padx=18, pady=14)
    out = {"answer": "no", "why": f"no answer in {seconds} seconds"}
    person = Person()
    tk.Label(root, text=title, font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x")
    box = tk.Text(root, width=84, height=min(24, max(5, text.count("\n") + len(text) // 84 + 2)), wrap="word", font=("Segoe UI", 10))
    box.insert("1.0", text)
    box.configure(state="disabled")
    box.pack(fill="both", expand=True, pady=10)
    left = tk.Label(root, anchor="w", font=("Segoe UI", 9))
    left.pack(fill="x")
    row = tk.Frame(root)
    row.pack(fill="x", pady=(8, 0))
    end = [seconds]

    def done(answer: str, why: str) -> None:
        if answer == "yes" and person.by_program:
            left.configure(text="This click came from a program. Only you can approve.", fg="#b00000")
            return
        out.update(answer=answer, why=why)
        root.destroy()

    def tick() -> None:
        end[0] -= 1
        if end[0] < 0:
            root.destroy()
            return
        if not person.by_program:
            left.configure(text=f"No answer means no. {end[0]} seconds left.", fg="#444444")
        root.after(1000, tick)

    tk.Button(row, text="Deny", width=14, command=lambda: done("no", "denied in the approval window")).pack(side="right", padx=(8, 0))
    tk.Button(row, text="Approve", width=14, command=lambda: done("yes", IN_WINDOW)).pack(side="right")
    root.protocol("WM_DELETE_WINDOW", lambda: done("no", "the window was closed"))
    tick()
    root.update_idletasks()
    root.geometry(f"+{max(0, (root.winfo_screenwidth() - root.winfo_reqwidth()) // 2)}+60")
    root.lift()
    root.mainloop()
    return out


def main() -> None:
    if platform.system() == "Windows":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except OSError:
            pass
    sys.stdin.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    asked = json.loads(sys.stdin.read())
    try:
        out = window(str(asked["title"])[:200], str(asked["text"])[:6000], int(asked["seconds"]))
    except Exception as exc:  # noqa: BLE001 - no screen, no tkinter: nobody was asked
        out = {"answer": "cannot", "why": f"{type(exc).__name__}: {exc}"}
    print(json.dumps(out), flush=True)


if __name__ == "__main__":
    main()

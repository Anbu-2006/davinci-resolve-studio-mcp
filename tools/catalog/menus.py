"""C9: the menus of every page, read through Windows UI Automation. English interface only. Needs the package pywinauto.

Only the names in the menu bar are clicked. Submenus open by hovering. No command is ever clicked. It stops if Resolve is not in front,
and the result is saved after every menu, so a stopped run goes on where it was.

    python tools/catalog/menus.py                 # every page
    python tools/catalog/menus.py --pages edit    # only some
"""

from __future__ import annotations

import argparse
import ctypes
import json
import sys
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from base import ROOT  # noqa: E402

from resolve_studio_mcp.config import Config  # noqa: E402
from resolve_studio_mcp.connection import Connection  # noqa: E402

PAGES = ("media", "cut", "edit", "fusion", "color", "fairlight", "deliver", "photo")
EXPECTED = {"File", "Edit", "Timeline", "View", "Workspace", "Help"}  # otherwise the interface is not English
EXPAND_COLLAPSE = 10005
MAX_DEPTH = 3


class Stop(Exception):
    """Something is not as expected. Nothing more is clicked."""


class Screen:
    def __init__(self) -> None:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except OSError:
            pass
        from pywinauto import Desktop, mouse
        from pywinauto.controls.uiawrapper import UIAWrapper
        from pywinauto.keyboard import send_keys
        from pywinauto.uia_element_info import UIAElementInfo

        self.user, self.mouse, self.keys = ctypes.windll.user32, mouse, send_keys
        self.wrap = lambda handle: UIAWrapper(UIAElementInfo(handle))
        found = [x for x in Desktop(backend="uia").windows() if x.element_info.class_name == "UiMainWindowImp"]
        if len(found) != 1:
            raise Stop("The main window of Resolve was not found.")
        self.main = found[0]
        self.pid = self.main.process_id()

    def _pid(self, handle: int) -> int:
        out = ctypes.c_ulong()
        self.user.GetWindowThreadProcessId(handle, ctypes.byref(out))
        return out.value

    def front(self) -> bool:
        return self._pid(self.user.GetForegroundWindow()) == self.pid

    def need_front(self) -> None:
        if not self.front():
            raise Stop("Resolve is not in front.")

    def windows(self) -> dict[int, str]:
        out: dict[int, str] = {}

        def each(handle: int, _: Any) -> bool:
            if self._pid(handle) == self.pid and self.user.IsWindowVisible(handle):
                name = ctypes.create_unicode_buffer(200)
                self.user.GetClassNameW(handle, name, 200)
                out[handle] = name.value
            return True

        kind = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        self.user.EnumWindows(kind(each), 0)
        return out

    def popups(self) -> list[int]:
        return [h for h, name in self.windows().items() if "Popup" in name]

    def check_no_dialog(self) -> None:
        other = [n for n in self.windows().values() if "Popup" not in n]
        if len(other) != 1:
            raise Stop(f"Another window of Resolve is open: {other}")

    def close_menus(self) -> None:
        for _ in range(6):
            if not self.popups():
                return
            self.need_front()
            self.keys("{ESC}")
            time.sleep(0.25)
        if self.popups():
            raise Stop("A menu did not close.")

    def new_popup(self, before: set[int], seconds: float) -> int | None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            new = [h for h in self.popups() if h not in before]
            if new:
                return new[0]
            time.sleep(0.06)
        return None

    def bar(self) -> list[Any]:
        bars = [b for b in self.main.descendants(control_type="MenuBar") if b.element_info.class_name == "UiMainMenuBar"]
        if not bars:
            raise Stop("The menu bar was not found.")
        return bars[0].children()

    def has_submenu(self, item: Any) -> bool:
        try:
            return bool(item.element_info.element.GetCurrentPattern(EXPAND_COLLAPSE))
        except Exception:  # noqa: BLE001 - the pattern is not there
            return False

    def hover(self, r: Any, before: set[int]) -> int | None:
        """Open a submenu by moving the mouse over its line, a few times if needed. Never a click."""
        for step in (30, 60, 45):
            self.need_front()
            self.mouse.move(coords=(r.left + min(step, r.width() // 2), r.mid_point().y))
            found = self.new_popup(before, 0.9)
            if found is not None:
                return found
        return None

    def again(self, name: str, path: list[str]) -> list[dict[str, Any]] | None:
        """One submenu that was missed: open its menu afresh and go straight to it."""
        self.close_menus()
        self.check_no_dialog()
        self.need_front()
        top = next((i for i in self.bar() if i.window_text() == name), None)
        if top is None:
            return None
        r, before = top.rectangle(), set(self.popups())
        self.mouse.click(coords=(r.mid_point().x, r.mid_point().y))
        handle = self.new_popup(before, 3.0)
        try:
            for part in path:
                if handle is None:
                    return None
                line = next((i for i in self.wrap(handle).children() if i.window_text() == part), None)
                if line is None or not line.is_enabled():
                    return None
                handle = self.hover(line.rectangle(), set(self.popups()))
            return None if handle is None else self.read(handle, len(path) + 1)
        finally:
            self.close_menus()

    def repair(self, name: str, rows: list[dict[str, Any]], path: list[str] | None = None) -> int:
        """Second pass over the submenus that could be opened but were not. Says how many are still missing."""
        missing = 0
        for row in rows:
            here = [*(path or []), row["name"]]
            if row.get("submenu_not_read") and row["enabled"] and len(here) <= MAX_DEPTH:
                got = self.again(name, here)
                if got is None:
                    missing += 1
                else:
                    row.pop("submenu_not_read")
                    row["items"] = got
            missing += self.repair(name, row.get("items", []), here)
        return missing

    def read(self, handle: int, depth: int) -> list[dict[str, Any]]:
        rows = []
        for item in self.wrap(handle).children():
            if item.element_info.control_type != "MenuItem" or not item.window_text():
                continue
            row: dict[str, Any] = {"name": item.window_text(), "enabled": bool(item.is_enabled())}
            rows.append(row)
            if not self.has_submenu(item) or not row["enabled"] or depth >= MAX_DEPTH:
                if self.has_submenu(item):
                    row["submenu_not_read"] = True
                continue
            self.need_front()
            before, r = set(self.popups()), item.rectangle()
            if r.width() < 5 or r.height() < 5:
                row["submenu_not_read"] = True
                continue
            sub = self.hover(r, before)
            if sub is None:
                row["submenu_not_read"] = True
                continue
            row["items"] = self.read(sub, depth + 1)
            for _ in range(3):  # close only this submenu
                if sub not in self.popups():
                    break
                self.need_front()
                self.keys("{LEFT}")
                time.sleep(0.15)
        return rows

    def menu(self, name: str) -> list[dict[str, Any]]:
        self.close_menus()
        self.check_no_dialog()
        self.need_front()
        top = next((i for i in self.bar() if i.window_text() == name), None)
        if top is None:
            raise Stop(f"The menu {name} was not found.")
        r, before = top.rectangle(), set(self.popups())
        self.mouse.click(coords=(r.mid_point().x, r.mid_point().y))
        handle = self.new_popup(before, 3.0)
        if handle is None:
            raise Stop(f"The menu {name} did not open.")
        try:
            return self.read(handle, 1)
        finally:
            self.close_menus()


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--pages", nargs="*", default=list(PAGES), choices=PAGES)
    ap.add_argument("--selected", action="store_true", help="select every clip first (Ctrl+A) and keep the result apart")
    ap.add_argument("--seconds", type=float, default=520, help="stop after this time; run again to go on")
    args = ap.parse_args()
    conn, end = Connection(Config.from_env()), time.monotonic() + args.seconds
    start_page = ""
    try:

        def look(app: Any) -> tuple[str, str, str]:
            p = app.GetProjectManager().GetCurrentProject()
            return app.GetVersionString(), app.GetCurrentPage(), p.GetName() if p else ""

        version, start_page, project = conn.call(look, "look", 30)
        if project != "MCP_TEST":
            raise Stop("Open the project MCP_TEST first.")
        file = ROOT / ".inventory" / version / "menus.json"
        done: dict[str, Any] = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
        screen = Screen()
        screen.main.set_focus()
        time.sleep(0.8)
        for page in args.pages:
            conn.call(lambda app, p=page: app.OpenPage(p), "page", 30)
            time.sleep(2.0)
            screen.close_menus()
            key = page
            if args.selected:
                key = page + "+selected"
                screen.need_front()
                screen.keys("^a")
                time.sleep(0.8)
            names = [i.window_text() for i in screen.bar() if i.window_text()]
            if not set(names) >= EXPECTED:
                raise Stop("The menus are not in English.")
            for name in names:
                if name in done.get(key, {}):
                    continue
                if time.monotonic() > end:
                    print("time is up, run again to go on")
                    return 3
                done.setdefault(key, {})[name] = screen.menu(name)
                file.write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
            for name, rows in done[key].items():
                if time.monotonic() > end:
                    print("time is up, run again to go on")
                    return 3
                left = screen.repair(name, rows)
                file.write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
                if left:
                    print(f"  {page} > {name}: {left} submenus still not read")
            print(page, {n: len(x) for n, x in done[key].items()})
        print("finished:", sorted(done))
        return 0
    except Stop as exc:
        print("STOPPED:", exc)
        return 1
    finally:
        if start_page:
            try:
                conn.call(lambda app: app.OpenPage(start_page), "page", 30)
            except Exception:  # noqa: BLE001 - Resolve was closed
                pass
        conn.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())

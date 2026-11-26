"""resolve-studio-mcp-livetest: live verification harness for a licensed DaVinci Resolve Studio 21.x.

Safety:
* Runs ONLY when the project open in Resolve is named RSMCP_LIVETEST (create an empty project with that name first).
* Writes only inside that project and inside the output folder (<output_dir>/livetest).
* Makes a .drp backup of RSMCP_LIVETEST before the first write.
* Rendering (G6) runs only with --render. Nothing else on disk or in other projects is touched.

Groups: G0 read-only, G1 project + backup, G2 edit, G3 Fusion, G4 effects, G5 color, G6 deliver.
Writes LIVE_TEST_REPORT.md and live_results.json; every count in the report is computed from the results.
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import subprocess
import time
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import __version__, routes, workflows
from . import errors as E
from .config import Config
from .runtime import Runtime

PROJECT = "RSMCP_LIVETEST"


def _short(value: Any, limit: int = 600) -> str:
    return json.dumps(value, default=str)[:limit]


class Harness:
    def __init__(self, render: bool, groups: list[str], rt: Runtime | None = None) -> None:
        cfg = rt.config if rt else Config.from_env()
        cfg.projects = [PROJECT]  # every write re-checks that this project is open
        self.rt = rt or Runtime(cfg)
        self.out = cfg.subdir("livetest")
        self.render = render
        self.groups = groups
        self.results: list[dict[str, Any]] = []
        self.ctx: dict[str, Any] = {}

    # ------------------------------------------------------------------ plumbing
    def run(self, fn: Callable[[Runtime, Any], Any], label: str, timeout: float = 120) -> Any:
        return self.rt.conn.call(lambda app: fn(self.rt, app), label, timeout)

    def confirmed(self, fn: Callable[[str | None], Any]) -> Any:
        """Run fn(token); on CONFIRMATION_REQUIRED re-run once with the issued token (harness owner consented)."""
        try:
            return fn(None)
        except E.ResolveStudioError as exc:
            if exc.code != E.CONFIRMATION_REQUIRED:
                raise
            return fn(exc.extra["confirm_token"])

    def test(self, group: str, name: str, fn: Callable[[], Any], expect: Callable[[Any], bool] | None = None) -> Any:
        t0 = time.perf_counter()
        rec: dict[str, Any] = {"group": group, "test": name}
        try:
            res = fn()
            ok = expect(res) if expect else bool(res) and (not isinstance(res, dict) or res.get("ok", True))
            status = (res or {}).get("verify", {}).get("status") if isinstance(res, dict) and isinstance(
                (res or {}).get("verify"), dict) else None
            rec.update({"result": "PASS" if ok else "FAIL", "verify": status, "detail": _short(res)})
        except E.ResolveStudioError as exc:
            rec.update({"result": "FAIL", "error": exc.to_dict()})
            res = None
        except Exception as exc:  # noqa: BLE001
            rec.update({"result": "ERROR", "error": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc(limit=4)})
            res = None
        rec["ms"] = round((time.perf_counter() - t0) * 1000, 1)
        self.results.append(rec)
        print(f"[{rec['result']:5}] {group} {name} ({rec['ms']} ms)" + (f" verify={rec.get('verify')}" if rec.get("verify") else ""))
        return res

    # ------------------------------------------------------------------ groups
    def g0(self) -> None:
        self.test("G0", "connect + product is Studio", lambda: self.run(
            lambda rt, app: {"ok": "studio" in str(app.GetProductName()).lower(), "product": app.GetProductName(),
                             "version": app.GetVersionString()}, "g0"))
        self.test("G0", "index loaded", lambda: {"ok": self.rt.index.stats().get("methods", 0) > 400, **self.rt.index.stats()})
        self.test("G0", "current project is RSMCP_LIVETEST", lambda: self.run(
            lambda rt, app: {"ok": rt.current_project_name(app) == PROJECT, "project": rt.current_project_name(app)}, "g0p"))
        self.test("G0", "effects list (video)", lambda: self.run(
            lambda rt, app: routes.effects_op(rt, app, "list", {"media": "video", "limit": 5}), "g0fx"))

    def g1(self) -> None:
        self.test("G1", "project backup (.drp)", lambda: self.run(lambda rt, app: routes.backup_op(rt, app, "create",
                                                                                                    {"reason": "livetest"}), "g1", 300))

    def _media(self) -> Path | None:
        clip = self.out / "rsmcp_testsrc.mov"
        if clip.is_file():
            return clip
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            return None
        subprocess.run([ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=24:duration=10",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=10", "-c:v", "prores_ks", "-profile:v", "0",
                        "-c:a", "pcm_s16le", str(clip)], check=True, timeout=120)
        return clip

    def g2(self) -> None:
        media = self.test("G2", "make test media (ffmpeg)", lambda: {"ok": bool(self._media()), "path": str(self._media())})
        if not media or not media.get("ok"):
            return
        imp = self.test("G2", "import media", lambda: self.run(
            lambda rt, app: routes.import_op(rt, app, "media", {"paths": [media["path"]]}), "g2imp"),
            lambda r: r.get("verify", {}).get("status") == "verified")
        if not imp:
            return
        clip = imp["result"][0]["handle"]
        self.ctx["clip"] = clip
        name = f"RSMCP rough {int(time.time())}"
        rc = self.test("G2", "rough_cut builds new timeline", lambda: self.run(
            lambda rt, app: workflows.rough_cut(rt, app, {"name": name, "dry_run": False, "cuts": [
                {"clip": clip, "in": 0, "out": 48}, {"clip": clip, "in": 96, "out": 144}]}), "g2rc", 300),
            lambda r: r.get("verify", {}).get("status") == "verified")
        if rc:
            self.ctx["timeline"] = rc["timeline"]
        self.test("G2", "markers add (read back)", lambda: self.run(
            lambda rt, app: workflows.markers_bulk(rt, app, {"action": "add", "dry_run": False, "markers": [
                {"frame": 10, "color": "Blue", "name": "a"}, {"frame": 30, "color": "Red", "name": "b"}]}), "g2mk"),
            lambda r: r.get("verify", {}).get("status") == "verified")
        self.test("G2", "markers delete (confirmed + read back)", lambda: self.run(
            lambda rt, app: self.confirmed(lambda tok: workflows.markers_bulk(
                rt, app, {"action": "delete", "dry_run": False, "markers": [30], "confirm_token": tok})), "g2md", 300),
            lambda r: r.get("verify", {}).get("status") == "verified")
        self.test("G2", "SetClipProperty read-back", lambda: self.run(
            lambda rt, app: rt.invoke_sync(app, clip, "SetClipProperty", ["Comments", "rsmcp livetest"]), "g2cp"),
            lambda r: r.get("verify", {}).get("status") == "verified")
        self.test("G2", "export frame", lambda: self.run(
            lambda rt, app: routes.export_frame_op(rt, app, {"handle": "timeline", "frame": 12}), "g2ef", 60))

    def _first_item(self) -> str | None:
        def go(rt, app):
            tl = app.GetProjectManager().GetCurrentProject().GetCurrentTimeline()
            items = tl.GetItemListInTrack("video", 1) if tl else []
            return rt.handles.register(items[0], "TimelineItem") if items else None
        return self.run(go, "first_item")

    def g3(self) -> None:
        item = self._first_item()
        if not item:
            self.test("G3", "needs a timeline item", lambda: {"ok": False})
            return
        self.ctx["item"] = item
        self.test("G3", "AddFusionComp", lambda: self.run(lambda rt, app: rt.invoke_sync(app, item, "AddFusionComp", []), "g3a"),
                  lambda r: r.get("result") is not None)
        tgt = {"item": item, "comp_index": 1}
        self.test("G3", "add TextPlus", lambda: self.run(lambda rt, app: routes.fusion_op(rt, app, tgt, "add_tool", {
            "tool_id": "TextPlus", "name": "RSMCPText"}), "g3b"))
        self.test("G3", "set StyledText (read back)", lambda: self.run(lambda rt, app: routes.fusion_op(
            rt, app, tgt, "set_inputs", {"tool": "RSMCPText", "inputs": {"StyledText": "RSMCP live", "Size": 0.1}}), "g3c"),
            lambda r: r.get("all_verified"))
        self.test("G3", "keyframes Size 0->48", lambda: self.run(lambda rt, app: routes.fusion_op(
            rt, app, tgt, "add_keyframes", {"tool": "RSMCPText", "input": "Size", "keys": {"0": 0.05, "48": 0.15}}), "g3d"))
        self.test("G3", "frame shows title (exported)", lambda: self.run(
            lambda rt, app: routes.export_frame_op(rt, app, {"handle": item, "frame": 24}), "g3e", 60))

    def g4(self) -> None:
        item = self.ctx.get("item") or self._first_item()
        if not item:
            return

        def add_first(rt, app):
            fx = [e for e in (app.GetEffectsList("video") or []) if e.get("category") == "fusion"]
            if not fx:
                return {"ok": False, "reason": "no fusion effects listed"}
            return routes.effects_op(rt, app, "add", {"item": item, "category": "fusion", "effect_id": fx[0]["id"]})
        self.test("G4", "AddEffect fusion (count read back)", lambda: self.run(add_first, "g4a"),
                  lambda r: r.get("verify", {}).get("status") == "verified")
        self.test("G4", "effects on item", lambda: self.run(lambda rt, app: routes.effects_op(rt, app, "on_item",
                                                                                            {"item": item}), "g4b"))

    def g5(self) -> None:
        item = self.ctx.get("item") or self._first_item()
        if not item:
            return
        self.test("G5", "describe grade", lambda: self.run(lambda rt, app: routes.grade_op(rt, app, "describe", {"item": item}), "g5a"))
        self.test("G5", "SetCDL (GetCDL read back)", lambda: self.run(lambda rt, app: routes.grade_op(rt, app, "set_cdl", {
            "item": item, "node": 1, "slope": [1.1, 1.0, 0.9], "offset": [0, 0, 0], "power": [1, 1, 1],
            "saturation": 1.2}), "g5b"), lambda r: r.get("verify", {}).get("status") == "verified")
        self.test("G5", "node label (read back)", lambda: self.run(lambda rt, app: routes.grade_op(rt, app, "set_node", {
            "item": item, "node": 1, "label": "RSMCP"}), "g5c"),
            lambda r: all(v.get("verify", {}).get("status") == "verified" for v in r.get("changes", {}).values()))

    def g6(self) -> None:
        if not self.render:
            self.test("G6", "render skipped (use --render)", lambda: {"ok": True, "skipped": True})
            return
        prep = self.test("G6", "prepare render job", lambda: self.run(lambda rt, app: routes.render_prepare(rt, app, {
            "format": "mov", "codec": "ProRes422", "name": "rsmcp_live", "target_dir": str(self.out / "renders")}), "g6a"),
            lambda r: r.get("verify", {}).get("status") == "verified")
        if not prep:
            return
        job = prep["job_id"]
        self.test("G6", "start render", lambda: self.run(lambda rt, app: rt.invoke_sync(
            app, "project", "StartRendering", [[job]], verify=False, _pre_confirmed=True), "g6b"), lambda r: True)
        deadline = time.time() + 600
        while time.time() < deadline:
            st = self.run(lambda rt, app: routes.render_job_status(app, job), "g6s")
            if not st["rendering"]:
                break
            time.sleep(2)
        self.test("G6", "render file verified (ffprobe)", lambda: self.run(
            lambda rt, app: {"ok": True, "verify": routes.verify_render_file(routes.render_job_status(app, job)["job"], None)},
            "g6c"), lambda r: r["verify"]["status"] == "verified")

    # ------------------------------------------------------------------ report
    def report(self) -> Path:
        counts: dict[str, dict[str, int]] = {}
        for r in self.results:
            g = counts.setdefault(r["group"], {"PASS": 0, "FAIL": 0, "ERROR": 0})
            g[r["result"]] = g.get(r["result"], 0) + 1
        verify: dict[str, int] = {}
        for r in self.results:
            if r.get("verify"):
                verify[r["verify"]] = verify.get(r["verify"], 0) + 1
        total = {k: sum(c.get(k, 0) for c in counts.values()) for k in ("PASS", "FAIL", "ERROR")}
        (self.out / "live_results.json").write_text(json.dumps(self.results, indent=1, default=str), encoding="utf-8")
        lines = [f"# LIVE_TEST_REPORT — resolve-studio-mcp {__version__}", "",
                 f"- Date: {time.strftime('%Y-%m-%d %H:%M:%S')}", f"- Resolve: {self.rt.conn.product} {self.rt.conn.version}",
                 f"- OS: {platform.platform()}", f"- Project: {PROJECT}", f"- Render group: {'run' if self.render else 'skipped'}",
                 "", f"Totals (computed): PASS {total['PASS']} · FAIL {total['FAIL']} · ERROR {total['ERROR']}", "",
                 "| Group | PASS | FAIL | ERROR |", "|---|---|---|---|"]
        lines += [f"| {g} | {c.get('PASS', 0)} | {c.get('FAIL', 0)} | {c.get('ERROR', 0)} |" for g, c in sorted(counts.items())]
        lines += ["", "Read-back statuses: " + ", ".join(f"{k} {v}" for k, v in sorted(verify.items())), "",
                  "| Group | Test | Result | Verify | ms | Error |", "|---|---|---|---|---|---|"]
        for r in self.results:
            err = r.get("error")
            err = (err.get("code") + ": " + err.get("message", "")) if isinstance(err, dict) else (err or "")
            lines.append(f"| {r['group']} | {r['test']} | {r['result']} | {r.get('verify') or ''} | {r['ms']} | "
                         f"{str(err).replace('|', '/')[:160]} |")
        lines += ["", "Send this file and live_results.json back to the maintainer. They contain no media, only test results."]
        path = self.out / "LIVE_TEST_REPORT.md"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="resolve-studio-mcp-livetest", description=__doc__.splitlines()[0])
    ap.add_argument("--render", action="store_true", help="also run G6 (renders a short file into the output folder)")
    ap.add_argument("--groups", default="G0,G1,G2,G3,G4,G5,G6")
    ap.add_argument("--yes", action="store_true", help=f"I opened an empty project named {PROJECT} and agree to the writes")
    args = ap.parse_args(argv)
    if not args.yes:
        print(__doc__)
        print("Re-run with --yes to start.")
        return 2
    h = Harness(args.render, [g.strip().upper() for g in args.groups.split(",")])
    try:
        project = h.run(lambda rt, app: rt.current_project_name(app), "precheck", 20)
    except E.ResolveStudioError as exc:
        print(json.dumps(exc.to_dict(), indent=1))
        return 1
    if project != PROJECT:
        print(f"Open project is '{project}'. Open (or create) an empty project named {PROJECT} and run again.")
        return 1
    for g in ("G0", "G1", "G2", "G3", "G4", "G5", "G6"):
        if g in h.groups:
            getattr(h, g.lower())()
            if g == "G0" and any(r["result"] != "PASS" for r in h.results if r["group"] == "G0" and "project" in r["test"]):
                break
    path = h.report()
    h.rt.conn.shutdown()
    print(f"\nReport: {path}")
    return 0 if all(r["result"] == "PASS" for r in h.results) else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Try whole families on the real Resolve, one entry at a time, in new timelines of MCP_TEST. Uses the server's own tools.

    python tools/catalog/sweep.py codecs effects fusion transitions titles generators keys

Results go to .inventory/<version>/sweep.jsonl at once, so that a run can go on after a crash: what was started and has no result is
written down as 'failed' and not tried again. tools/catalog/build.py puts the results into the catalog.
"""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from base import ROOT  # noqa: E402
from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402

from resolve_studio_mcp import catalog, indexer, screen  # noqa: E402
from resolve_studio_mcp.config import Config  # noqa: E402

PROJECT = "MCP_TEST"
CLIP = Path(os.environ.get("RSMCP_SWEEP_CLIP", Path.home() / "Downloads/resolve-studio-tools/demo/v1.mp4"))
SOUND = Path(os.environ.get("RSMCP_SWEEP_CLIP2", Path.home() / "Downloads/resolve-studio-tools/demo/talk_long.mp4"))
KINDS = {
    "codecs": "render_codec",
    "effects": "effect",
    "fusion": "fusion_tool",
    "transitions": "transition",
    "titles": "title",
    "generators": "generator",
    "keys": "keyboard_command",
}


class Stop(Exception):
    pass


class Sweep:
    def __init__(self, session: Any, out: Path, entries: list[dict[str, Any]]) -> None:
        self.s, self.out, self.entries = session, out, entries
        self.done: dict[str, str] = {}
        self.silent = 0
        rows = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()] if out.is_file() else []
        for r in rows:
            self.done[r["id"]] = r["result"]
        for entry_id, result in list(self.done.items()):
            if result == "started":
                self.write(entry_id, "failed", "Resolve stopped answering during this try")

    def write(self, entry_id: str, result: str, note: str = "") -> None:
        self.done[entry_id] = result
        with self.out.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"id": entry_id, "result": result, "note": note[:200], "on": time.strftime("%Y-%m-%d")}) + "\n")

    async def call(self, tool: str, **args: Any) -> dict[str, Any]:
        async def once(**more: Any) -> dict[str, Any]:
            res = await asyncio.wait_for(self.s.call_tool(tool, {**args, **more}), 120)
            return dict(json.loads(next(c.text for c in res.content if c.type == "text")))

        data = await once()
        for _ in range(3):
            if not data.get("confirm_token"):
                break
            data = await once(dry_run=False, confirm_token=data["confirm_token"])
        code = (data.get("error") or {}).get("code", "")
        self.silent = self.silent + 1 if code in ("TIMEOUT", "RESOLVE_NOT_RUNNING", "RESOLVE_BUSY", "SCRIPTING_UNAVAILABLE") else 0
        if self.silent >= 3:
            raise Stop(f"Resolve does not answer: {code}")
        return data

    def why(self, d: dict[str, Any]) -> str:
        return str((d.get("error") or {}).get("message") or d.get("verification") or "no reason")

    async def each(self, family: str, fn: Any, skip: Any = None) -> None:
        mine = [e for e in self.entries if e["kind"] == KINDS[family] and e["id"] not in self.done]
        t0, good, bad = time.time(), 0, 0
        for e in mine:
            reason = skip(e) if skip else ""
            if reason:
                self.write(e["id"], "skipped", reason)
                continue
            self.write(e["id"], "started")
            try:
                ok, note = await fn(e)
            except Stop:
                raise
            except Exception as exc:  # noqa: BLE001 - one entry must not end the run
                ok, note = False, f"{type(exc).__name__}: {exc}"
            self.write(e["id"], "verified" if ok else "failed", note)
            good, bad = good + ok, bad + (not ok)
            if (good + bad) % 50 == 0:
                print(f"{family}: {good + bad} of {len(mine)}, {bad} failed, {time.time() - t0:.0f} s", flush=True)
        print(f"{family}: {good} verified, {bad} failed, {time.time() - t0:.0f} s", flush=True)

    async def timeline(self, tag: str, clips: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
        d = await self.call("append_clips", new_timeline=f"RSMCP sweep {tag} {time.strftime('%H%M%S')}", clips=clips)
        tl = d["result"]["timeline"]["handle"]
        return tl, (await self.call("get_timeline", timeline=tl))["result"]["tracks"]

    async def media(self, path: Path) -> str:
        return str((await self.call("import_media", paths=[str(path)]))["result"]["imported"][0]["handle"])

    # -------------------------------------------------------------- families
    async def codecs(self) -> None:
        async def one(e: dict[str, Any]) -> tuple[bool, str]:
            fmt, codec = e["id"].split(":", 1)[1].rsplit("/", 1)
            d = await self.call("set_render", format=fmt.split("/")[-1], codec=codec)
            got = (((d.get("result") or {}).get("results") or {}).get("format") or {}) if d.get("ok") else {}
            return got.get("format") == fmt.split("/")[-1] and got.get("codec") == codec, "" if got else self.why(d)

        await self.each("codecs", one, lambda e: "sound only: needs another render mode" if ":audio/" in e["id"] else "")

    async def effects(self) -> None:
        clip = await self.media(SOUND)
        tl, tracks = await self.timeline("effects", [{"clip": clip, "in_frame": 0, "out_frame": 48}])
        items = {"video": tracks["video"][0]["items"][0]["handle"], "audio": tracks["audio"][0]["items"][0]["handle"]}

        async def one(e: dict[str, Any]) -> tuple[bool, str]:
            media, category, effect = e["id"].split(":", 1)[1].split("/", 2)
            on = {"item": items[media], "category": category, "timeline": tl}
            d = await self.call("clip_effects", action="add", effect=effect, **on)
            if not d.get("ok") or (d["result"] or {}).get("verify") != "verified":
                return False, self.why(d)
            rows = (await self.call("clip_effects", action="list", item=items[media], timeline=tl))["result"]["effects"]
            seen = effect.rsplit("/", 1)[-1].lower() in json.dumps(rows).lower()
            off = await self.call("clip_effects", action="remove", number=1, **on)
            gone = off.get("ok") and off["result"].get("verify") == "verified"
            return bool(seen and gone), "" if seen and gone else f"seen {seen}, removed {gone}: {self.why(off)}"

        def skip(e: dict[str, Any]) -> str:
            kind = e["id"].split(":", 1)[1].split("/")[0]
            return {"photo": "needs a photo on the Photo page", "template": "the same effect under its own name"}.get(kind, "")

        await self.each("effects", one, skip)
        await self.call("manage_timeline", action="delete", timeline=tl)

    async def fusion(self) -> None:
        clip = await self.media(CLIP)
        tl, tracks = await self.timeline("fusion", [{"clip": clip, "in_frame": 0, "out_frame": 48}])
        item = tracks["video"][0]["items"][0]["handle"]
        await self.call("fusion_comps", action="add", item=item, timeline=tl)

        async def one(e: dict[str, Any]) -> tuple[bool, str]:
            d = await self.call("edit_fusion", op="add_tool", item=item, tool_id=e["id"].split(":", 1)[1], timeline=tl)
            added = (d.get("result") or {}).get("added") or [] if d.get("ok") else []
            if not added:
                return False, self.why(d)
            look = await self.call("get_fusion", item=item, tool_name=added[0], limit=5)
            inputs = ((look.get("result") or {}).get("inputs") or {}).get("total", 0) if look.get("ok") else -1
            for name in added:  # a helper tool may go together with its main tool
                await self.call("edit_fusion", op="delete_tool", item=item, tool_name=name, timeline=tl)
            rest = [x["name"] for x in (await self.call("get_fusion", item=item))["result"]["tools"]]
            gone = not set(added) & set(rest)
            return (
                inputs >= 0 and gone,
                f"{inputs} inputs" if inputs >= 0 and gone else f"inputs {inputs}, still there: {sorted(set(added) & set(rest))}",
            )

        await self.each("fusion", one)
        await self.call("manage_timeline", action="delete", timeline=tl)

    async def transitions(self) -> None:
        clip = await self.media(CLIP)

        async def one(e: dict[str, Any]) -> tuple[bool, str]:
            tl, tracks = await self.timeline(
                "tr", [{"clip": clip, "in_frame": 48, "out_frame": 96}, {"clip": clip, "in_frame": 200, "out_frame": 248}]
            )
            try:
                first = tracks["video"][0]["items"][0]["handle"]
                d = await self.call("clip_effects", action="add_transition", item=first, effect=e["label"], position="end", duration=12, timeline=tl)
                return bool(d.get("ok") and d["result"].get("transition")), "" if d.get("ok") else self.why(d)
            finally:
                await self.call("manage_timeline", action="delete", timeline=tl)

        await self.each("transitions", one)

    async def inserted(self, family: str, kind: str, skip: Any = None) -> None:
        clip = await self.media(CLIP)
        tl, _ = await self.timeline(family, [{"clip": clip, "in_frame": 0, "out_frame": 24}])
        await self.call("manage_tracks", action="add", track_type="video", timeline=tl)

        async def one(e: dict[str, Any]) -> tuple[bool, str]:
            d = await self.call("insert_element", kind=kind, name=e["label"], track=2, timecode="01:00:00:00", timeline=tl)
            item = ((d.get("result") or {}).get("item") or {}).get("handle") if d.get("ok") else None
            if not item:
                return False, self.why(d)
            off = await self.call("arrange_items", action="delete", items=[item], timeline=tl)
            return bool(off.get("ok")), "" if off.get("ok") else self.why(off)

        await self.each(family, one, skip)
        await self.call("manage_timeline", action="delete", timeline=tl)

    async def titles(self) -> None:
        await self.inserted("titles", "fusion_title")

    async def generators(self) -> None:
        await self.inserted(
            "generators", "fusion_generator", lambda e: "a Fusion template: used inside a composition" if "/Fusion/" in e["id"] else ""
        )


def keys(sweep: Sweep) -> None:
    """Give every command a key in a temporary preset, export it, and look whether the key is there. No key is pressed. The user's preset
    is chosen again in any case, and its export must be the same as before."""
    import tempfile

    from resolve_studio_mcp.connection import Connection

    name, folder = "RSMCP_sweep", Path(tempfile.mkdtemp())
    commands = [e["id"].split(":", 1)[1] for e in sweep.entries if e["kind"] == "keyboard_command" and e["id"] not in sweep.done]
    letters = [*"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", *(f"F{n}" for n in range(1, 13))]
    combos = [f"{m}+{k}" for m in ("Ctrl+Alt+Shift", "Ctrl+Alt", "Alt+Shift") for k in letters]

    def export(app: Any, preset: str, tag: str) -> str:
        path = folder / f"{tag}.txt"
        app.ExportKeyboardPreset(preset, str(path))
        made = next((f for f in folder.glob(f"{tag}*") if f.is_file()), None)
        text = made.read_text(encoding="utf-8", errors="replace") if made else ""
        if made:
            made.unlink()
        return text

    def run(app: Any) -> str:
        before = app.GetCurrentKeyboardPreset()
        own = export(app, before, "own")
        try:
            for start in range(0, len(commands), len(combos)):
                part = dict(zip(commands[start : start + len(combos)], combos))
                file = folder / f"sweep{start}.txt"
                file.write_text(f'import "{before}"\n' + "".join(f"{c} := {k}\n" for c, k in part.items()), encoding="utf-8", newline="\n")
                for c in part:
                    sweep.write(f"keyboard_command:{c}", "started")
                app.ImportKeyboardPreset(str(file), name)
                # Resolve takes old command names and writes the new ones, so the key is what counts
                owner = {k.lower().replace(" ", ""): r["command"] for r in screen.parse_keys(export(app, name, "back")) for k in r["shortcuts"]}
                app.LoadKeyboardPreset(before)
                app.DeleteKeyboardPreset(name)
                for c, k in part.items():
                    got = owner.get(k.lower())
                    note = "a key can be given to it; it was not pressed" + (f"; Resolve now calls it {got}" if got and got != c else "")
                    sweep.write(f"keyboard_command:{c}", "verified" if got else "failed", note if got else "the key is not in the export")
        finally:
            if app.GetCurrentKeyboardPreset() != before:
                app.LoadKeyboardPreset(before)
            if name in (app.GetKeyboardPresetList() or []):
                app.DeleteKeyboardPreset(name)
        same = export(app, before, "own2") == own and app.GetCurrentKeyboardPreset() == before
        return f"preset '{before}' unchanged: {same}, temporary one gone: {name not in (app.GetKeyboardPresetList() or [])}"

    conn = Connection(Config.from_env())
    try:
        print("keys:", conn.call(run, "keyboard sweep", 300))
    finally:
        conn.shutdown()
    mine = [v for k, v in sweep.done.items() if k.startswith("keyboard_command:")]
    print(f"keys: {mine.count('verified')} verified, {mine.count('failed')} failed")


async def main(families: list[str]) -> int:
    path = catalog.find(Config.from_env().data_dir / "catalog", indexer.stub_sha())
    if path is None:
        print("Build the catalog first: python tools/catalog/build.py --live")
        return 2
    db = sqlite3.connect(path)
    entries = [json.loads(d) for (d,) in db.execute("select data from entries order by id")]
    version = path.name.rsplit("-", 1)[0]
    db.close()
    out = ROOT / ".inventory" / version / "sweep.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "RESOLVE_STUDIO_MCP_PROJECTS": PROJECT, "RESOLVE_STUDIO_MCP_TOOLSETS": "all"}
    async with (
        stdio_client(StdioServerParameters(command=sys.executable, args=["-m", "resolve_studio_mcp.server"], env=env)) as (r, w),
        ClientSession(r, w) as s,
    ):
        await s.initialize()
        status = json.loads((await s.call_tool("status", {})).content[0].text)["result"]  # type: ignore[union-attr]
        if (status.get("resolve") or {}).get("project") != PROJECT:
            print(f"Open the project {PROJECT} in Resolve first.")
            return 2
        sweep = Sweep(s, out, entries)
        for f in families:
            try:
                if f != "keys":
                    await getattr(sweep, f)()
            except Stop as exc:
                print("stopped:", exc)
                return 1
    if "keys" in families:
        keys(sweep)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(sys.argv[1:] or list(KINDS))))

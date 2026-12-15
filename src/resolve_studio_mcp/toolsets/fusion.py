"""fusion: compositions on clips, their tools and inputs, templates, and (switched off by default) Fusion scripts."""

from __future__ import annotations

import contextlib
import json
import os
import platform
import re
import shutil
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import polyline, watchdogs
from ..engine import Ctx
from ..errors import ResolveError, need
from ..handles import uid
from ..registry import tool
from ..serialize import page as paginate
from ..sessions import comp_print
from .common import GRADED, AsyncCtx, Confirm, missing
from .fusion_ops import plain, read_input, reg_id, set_inputs, tool_named, tools_of, write_input

Where = Annotated[
    str,
    Field(
        description=(
            "Composition handle (fc:... from place_title or get_fusion), or timeline clip or photo handle (ti:..., pai:...); 'page' = the comp open on "
            "the Fusion page. 'current' (clip under the playhead) only if the user asks for exactly that clip"
        )
    ),
]
NAMESPACE = "resolve-studio-mcp"


def clip_of(c: Ctx, item: str) -> tuple[Any, str]:
    """(clip, kind). A composition handle names its clip, too. 'current' is a guess, so it comes with a warning."""
    need(item, "BAD_ARGUMENTS", "Which clip? Give its handle (ti:... or fc:...).", "place_title and get_timeline give the handles.")
    if item.startswith("fc:"):
        item = "ti:" + item[3:].partition(":")[0]
    if item == "current":
        c.warnings.append("'current' is the clip under the playhead. That may be another clip than you think: use handles.")
    return c.any(item, GRADED)


def comp_handle(c: Ctx, it: Any, comp: str = "", kind: str = "TimelineItem") -> str:
    """fc:<clip>:<name of the composition>"""
    names = list(c.api(it, "TimelineItem|PhotoAlbumItem.GetFusionCompNameList", kind=kind) or [])
    name = comp if comp and not comp.isdigit() else names[int(comp or 1) - 1] if len(names) >= int(comp or 1) else ""
    return f"fc:{uid(it)}:{name}"


def touched(c: Ctx, handle: str, comp: Any) -> Any:
    """Remember which compositions a call uses; in a work session, check that nobody else changed them."""
    if c.session is not None and handle not in c.comps:  # later in the same call it is our own change
        c.session.comp(handle, comp)
    if handle in c.expected and handle not in c.comps:  # the first use in the real run: as in the dry run?
        need(json.dumps(comp_print(comp), default=str) == c.expected[handle], "PLAN_MISMATCH", "The Fusion composition changed since the dry run (another program or a person).",
             "Make a new dry run and look at the composition first.")  # fmt: skip
    c.comps[handle] = comp
    if c.atomic and handle not in c.groups:
        c.prints[handle] = json.dumps(comp_print(comp), default=str)
        comp.StartUndo("RSMCP batch")
        c.groups[handle] = comp
    return comp


@contextlib.contextmanager
def undo_group(c: Ctx, comp: Any, name: str) -> Iterator[None]:
    """One step for Ctrl+Z. Inside an atomic batch the batch's own group is enough."""
    if c.groups:
        yield
        return
    comp.StartUndo(name)
    try:
        yield
    finally:
        comp.EndUndo(True)


def comp_of(c: Ctx, item: str, comp: str = "", effect: int = 0) -> Any:
    if comp.startswith("fc:") and not item:  # animate and set_keys take the handle as comp; here comp is a name: accept both
        item, comp = comp, ""
    if item == "page":
        fusion = c.api(c.app, "Resolve.Fusion")
        return need(fusion and fusion.GetCurrentComp(), "NOT_FOUND", "No composition is open.", "Open the Fusion page on a clip first.")
    if item.startswith("fc:"):
        u, _, name = item[3:].partition(":")
        it, kind = c.any(f"ti:{u}", GRADED)
        found = c.api(it, "TimelineItem|PhotoAlbumItem.GetFusionCompByName", name, kind=kind)
        return touched(c, item, need(found, "NOT_FOUND", f"This clip has no composition '{name}' any more.", "Look with get_fusion."))
    it, kind = clip_of(c, item)
    if effect:
        found = c.api(it, "TimelineItem|PhotoAlbumItem.GetEffects", "fusion", kind=kind) or []
        need(1 <= effect <= len(found), "NOT_FOUND", f"There is no Fusion effect number {effect} on this clip.")
        return need(c.api(found[effect - 1], "Effect.GetFusionComp"), "NOT_FOUND", "This effect has no Fusion composition.")
    if comp and not comp.isdigit():
        got = c.api(it, "TimelineItem|PhotoAlbumItem.GetFusionCompByName", comp, kind=kind)
    else:
        got = c.api(it, "TimelineItem|PhotoAlbumItem.GetFusionCompByIndex", int(comp or 1), kind=kind)
    need(got, "NOT_FOUND", "This clip has no such Fusion composition.", "Add one with fusion_comps action=add.")
    return touched(c, comp_handle(c, it, comp, kind), got) if kind == "TimelineItem" else got


@tool("fusion")
def get_fusion(
    c: Ctx,
    item: Where = "",
    comp: Annotated[str, Field(description="Composition name or number; empty = the first")] = "",
    effect: Annotated[int, Field(description="Look inside Fusion effect number N instead of a composition")] = 0,
    tool_name: Annotated[str, Field(description="Also list the inputs of this tool with their values")] = "",
    inputs: Annotated[list[str], Field(description="Only these input IDs")] = [],
    time: float | None = None,  # noqa: B006
    limit: int = 80,
    cursor: int = 0,
) -> dict[str, Any]:
    """Look inside Fusion: the compositions of a clip, the tools in one of them, and the inputs and values of a tool."""
    out: dict[str, Any] = {}
    if item != "page":
        it, kind = clip_of(c, item)
        out = {
            **(c.ref(it, kind) or {}),
            "comps": c.api(it, "TimelineItem|PhotoAlbumItem.GetFusionCompNameList", kind=kind),
            "comp_count": c.api(it, "TimelineItem|PhotoAlbumItem.GetFusionCompCount", kind=kind),
        }
        if not effect and not out["comp_count"]:
            return out
    cp = comp_of(c, item, comp, effect)
    out["comp"] = next(iter(c.comps), None)
    tools = tools_of(cp)
    out["tools"] = [{"name": n, "id": reg_id(t)} for n, t in tools.items()]
    if tool_name:
        t = tool_named(cp, tool_name)
        if inputs:
            out["values"] = {i: plain(read_input(t, i, time)) for i in inputs}
        else:
            raw = t.GetInputList() or {}
            rows = []
            for inp in raw.values() if isinstance(raw, dict) else raw:
                at = inp.GetAttrs() or {}
                rows.append({"id": at.get("INPS_ID"), "name": at.get("INPS_Name"), "type": at.get("INPS_DataType")})
            out["inputs"] = paginate(rows, limit, cursor)
    return out


@tool("fusion", destructive=True, session=True)
def fusion_comps(
    c: Ctx,
    action: Literal["add", "import", "export", "load", "rename", "delete"],
    item: Where = "",
    name: Annotated[str, Field(description="Composition name for load, rename and delete")] = "",
    new_name: str = "",
    path: Annotated[str, Field(description=".comp or .setting file for import and export")] = "",
    index: int = 1,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Fusion compositions of a timeline clip or photo: add an empty one, import or export a .comp file, load (make active), rename or
    delete. Deleting needs the user's agreement. Only import files you trust: compositions can contain scripts."""
    it, kind = clip_of(c, item)
    before = int(c.api(it, "TimelineItem|PhotoAlbumItem.GetFusionCompCount", kind=kind) or 0)
    if action == "add":
        need(c.api(it, "TimelineItem|PhotoAlbumItem.AddFusionComp", kind=kind), "CALL_FAILED", "The composition was not added.")
        names = list(c.api(it, "TimelineItem|PhotoAlbumItem.GetFusionCompNameList", kind=kind) or [])
        return {
            "comp": comp_handle(c, it, names[-1], kind) if names else None,
            "comps": names,
            "count_before": before,
            "count_now": len(names),
            "verify": "verified" if len(names) == before + 1 else "mismatch",
        }
    elif action == "import":
        missing(path=path)
        need(Path(path).is_file(), "NOT_FOUND", f"There is no file {path}.")
        saved = ""
        if before:  # Resolve replaces the composition that is there, without a word (measured on 21.2.0.6): the old one is kept as a file
            c.ask("replace the clip's Fusion composition with a file (the old one is saved first)", clip=it.GetName(), file=path)
            keep = c.rt.config.data_subdir("comps") / f"{time.strftime('%Y%m%d-%H%M%S')}_{uuid.uuid4().hex[:6]}.comp"
            c.changing("save the composition and import another one", file=path)
            c.api(it, "TimelineItem|PhotoAlbumItem.ExportFusionComp", str(keep), 1, kind=kind)
            need(keep.is_file(), "CALL_FAILED", "The old composition could not be saved, so nothing was imported.")
            saved = str(keep)
        need(c.api(it, "TimelineItem|PhotoAlbumItem.ImportFusionComp", path, kind=kind), "CALL_FAILED", "The composition was not imported.")
        names = list(c.api(it, "TimelineItem|PhotoAlbumItem.GetFusionCompNameList", kind=kind) or [])
        return {
            "comps": names,
            "count_before": before,
            "count_now": len(names),
            "replaced_one_saved_at": saved or None,
            "verify": "verified" if names else "mismatch",
        }
    elif action == "export":
        missing(path=path)
        c.api(it, "TimelineItem|PhotoAlbumItem.ExportFusionComp", path, index, kind=kind)
        return {"file": path, "exists": Path(path).is_file()}
    else:
        missing(name=name)
        if action == "load":
            c.api(it, "TimelineItem|PhotoAlbumItem.LoadFusionCompByName", name, kind=kind)
        elif action == "rename":
            missing(new_name=new_name)
            c.api(it, "TimelineItem|PhotoAlbumItem.RenameFusionCompByName", name, new_name, kind=kind)
        else:
            c.ask("delete a Fusion composition", clip=c.api(it, "TimelineItem|PhotoAlbumItem.GetName", kind=kind), composition=name)
            c.api(it, "TimelineItem|PhotoAlbumItem.DeleteFusionCompByName", name, kind=kind)
    return {
        "comps": c.api(it, "TimelineItem|PhotoAlbumItem.GetFusionCompNameList", kind=kind),
        "count_before": before,
        "count_now": c.api(it, "TimelineItem|PhotoAlbumItem.GetFusionCompCount", kind=kind),
    }


def registered(c: Ctx, tool_id: str) -> bool:
    """Resolve has some tools that its documentation does not list (modifiers such as PerturbNumber)."""
    fusion = c.api(c.app, "Resolve.Fusion")
    return bool(fusion and fusion.FindReg(tool_id))


@tool("fusion", destructive=True, session=True)
def edit_fusion(
    c: Ctx,
    op: Literal["add_tool", "delete_tool", "rename_tool", "set_inputs", "connect", "disconnect", "keyframes", "set_polyline"],
    item: Where = "",
    comp: str = "",
    effect: int = 0,
    tool_id: Annotated[str, Field(description="add_tool: script ID such as TextPlus, Merge, Transform, Blur (see fusion_tools)")] = "",
    tool_name: Annotated[str, Field(description="Name of the tool in this composition")] = "",
    new_name: str = "",
    inputs: Annotated[
        dict[str, Any] | None,
        Field(
            description=(
                "set_inputs: {InputID: value}. Number; list choice = number from 0; point = [x, y] from 0 to 1; color = one input per channel such as Red1"
            )
        ),
    ] = None,
    input_id: Annotated[
        str, Field(description="connect, disconnect, keyframes: input of tool_name, e.g. Background, Foreground, EffectMask, Size")
    ] = "",
    source_tool: Annotated[str, Field(description="connect: the tool whose output goes in")] = "",
    keys: Annotated[dict[str, Any] | None, Field(description="keyframes: {frame: value}")] = None,
    points: Annotated[
        list[list[float]],
        Field(description="set_polyline: [[x, y], ...] in Fusion's shape units: 0,0 = the middle, x from -0.5 (left) to 0.5 (right), y up"),
    ] = [],  # noqa: B006
    closed: Annotated[bool, Field(description="set_polyline: a closed shape (mask, pattern) or an open line (paint stroke)")] = True,
    time: float | None = None,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Build and change a Fusion composition: add, rename or delete tools, set inputs (each is read back), connect tools, add keyframes,
    or set the points of a shape (set_polyline: a mask's Polyline, a PlanarTracker's Pattern.Polygon, a paint stroke's Polyline).
    Keep MediaIn connected through to MediaOut, and check the picture with export_frame. Deleting a tool needs the user's agreement."""
    cp = comp_of(c, item, comp, effect)
    if op != "delete_tool":
        c.changing(f"Fusion {op}", tool=tool_name or tool_id, inputs=inputs, keys=keys)
    if op == "add_tool":
        missing(tool_id=tool_id)
        known = c.rt.index.fusion_tools
        need(
            not known or tool_id in known or "." in tool_id or registered(c, tool_id),
            "BAD_ARGUMENTS",
            f"Unknown Fusion tool '{tool_id}'.",
            "Search the right ID with fusion_tools.",
        )
        have = set(tools_of(cp))
        # Lock: without it, tools such as Loader open a file window that blocks Resolve (measured on 21.2.0.6); one undo step
        with watchdogs.fusion_edit(cp, "RSMCP add tool", undo=not c.groups):
            t = cp.AddTool(tool_id, -32768, -32768)
        need(t, "CALL_FAILED", f"Fusion did not add '{tool_id}'.")
        if new_name or tool_name:
            t.SetAttrs({"TOOLS_Name": new_name or tool_name})
        return {"added": sorted(set(tools_of(cp)) - have), "tools": sorted(tools_of(cp))}
    missing(tool_name=tool_name)
    t = tool_named(cp, tool_name)
    if op == "delete_tool":
        c.ask("delete a Fusion tool", tool=tool_name)
        c.changing("Fusion delete_tool", tool=tool_name)
        t.Delete()
        return {"deleted": tool_name not in tools_of(cp), "tools": sorted(tools_of(cp))}
    if op == "rename_tool":
        missing(new_name=new_name)
        t.SetAttrs({"TOOLS_Name": new_name})
        return {"renamed": new_name in tools_of(cp)}
    if op == "set_inputs":
        missing(inputs=inputs)
        res = set_inputs(c, t, inputs or {}, time)
        return {"results": res, "all_verified": all(r["status"] == "verified" for r in res.values())}
    if op == "set_polyline":
        missing(points=points)
        shape = input_id or (PATTERN_INPUT if reg_id(t) == PLANAR else "Polyline")
        return polyline.write_polyline(t, shape, points, closed, c.rt.config.subdir("fusion_shapes"))
    missing(input_id=input_id)
    if op in ("connect", "disconnect"):
        if op == "connect":
            missing(source_tool=source_tool)
        src = tool_named(cp, source_tool) if op == "connect" else None
        done = t.ConnectInput(input_id, src)
        try:
            output = getattr(t, input_id).GetConnectedOutput()
            now = (output.GetTool().GetAttrs() or {}).get("TOOLS_Name") if output else None
            check = "verified" if now == (source_tool or None) else "mismatch"
        except Exception:  # noqa: BLE001
            now, check = None, "unverifiable"
        return {"accepted": bool(done), "connected_to": now, "verify": check}
    missing(keys=keys)
    frames = {float(k): v for k, v in (keys or {}).items()}
    point = any(isinstance(v, (list, tuple, dict)) for v in frames.values())
    if not t.AddModifier(input_id, "PolyPath" if point else "BezierSpline"):
        t[input_id] = cp.PolyPath() if point else cp.BezierSpline()
    from ..engine import same

    for frame, value in sorted(frames.items()):
        write_input(t, input_id, value, frame)
    return {
        "keys": {str(f): {"status": "verified" if same(v, read_input(t, input_id, f)) else "mismatch"} for f, v in frames.items()},
        "note": "Fusion also keeps a key at the current frame.",
    }


# A Fusion input of the PlanarTracker, not a Resolve method (the registry reads "Class.Method" strings inside tools)
PATTERN_INPUT = "Pattern" + ".Polygon"
PLANAR = "Dimension" + ".PlanarTracker"  # the Fusion tool id, also not a Resolve method
PRESS = {"to_end": "TrackToEnd", "to_start": "TrackToStart", "both": "TrackBidirectional"}


def track_keys(tracker: Any) -> list[float]:
    """Frames that hold a key on the PlanarTracker's Track spline."""
    inp = next((i for i in (tracker.GetInputList() or {}).values() if (i.GetAttrs() or {}).get("INPS_ID") == "Track"), None)
    out = inp.GetConnectedOutput() if inp is not None else None
    spline = out.GetTool() if out is not None else None
    keys = (spline.GetKeyFrames() or {}) if spline is not None else {}
    return sorted(float(k) for k in keys if isinstance(k, (int, float)))


@tool("fusion", write=True, timeout=240, session=True)
def planar_track(
    c: Ctx,
    item: Where = "",
    comp: str = "",
    pattern: Annotated[
        list[list[float]],
        Field(
            description="Corners of a flat area to follow (a drawer front, a screen, a sign), at least 3: [x, y] in Fusion's shape units, 0,0 = the middle, x from -0.5 to 0.5, y up"
        ),
    ] = [],  # noqa: B006
    reference_frame: Annotated[int, Field(ge=0, description="Frame of the composition where the pattern fits the picture")] = 0,
    direction: Literal["to_end", "to_start", "both"] = "to_end",
    tool_name: Annotated[str, Field(description="An existing PlanarTracker; empty = add a new one beside the picture that goes into MediaOut")] = "",
    wait_seconds: Annotated[int, Field(ge=5, le=45, description="Seconds to wait (at most 45): tracking goes on in Fusion after the answer")] = 20,
) -> dict[str, Any]:
    """Track a flat area with Fusion's PlanarTracker and keep the motion, so a label or arrow can follow it. The pattern is written by file
    (scripts cannot write shape points directly), then Set and Track are pressed like the buttons. A track button pressed while the Track
    curve is empty crashes Resolve (forum t=240533): this tool refuses that."""
    cp = comp_of(c, item, comp)
    need(len(pattern) >= 3, "BAD_ARGUMENTS", "pattern needs at least 3 corners.")
    c.changing("Fusion planar_track", pattern=pattern, reference_frame=reference_frame, direction=direction)
    if tool_name:
        t = tool_named(cp, tool_name)
        need(reg_id(t) == PLANAR, "BAD_ARGUMENTS", f"'{tool_name}' is not a PlanarTracker.")
    else:
        need(
            any(reg_id(x) == "MediaIn" for x in tools_of(cp).values()),
            "BAD_ARGUMENTS",
            "This composition has no footage (no MediaIn: a title or generator), and tracking a made picture ended Resolve (live run 2026-12-15).",
            "Track the clip with the footage: planar_track item=<its ti: handle>.",
        )
        media_out = next((x for x in tools_of(cp).values() if reg_id(x) == "MediaOut"), None)
        out = media_out.Input.GetConnectedOutput() if media_out is not None else None
        need(out is not None, "NOT_FOUND", "Nothing goes into MediaOut, so there is no picture to track.")
        with watchdogs.fusion_edit(cp, "RSMCP planar tracker", undo=not c.groups):
            t = cp.AddTool(PLANAR, -32768, -32768)
        need(t, "CALL_FAILED", "Fusion did not add a PlanarTracker.")
        t.ConnectInput("Background", out.GetTool())  # a branch on its own: MediaOut keeps its picture
    shape = polyline.write_polyline(t, PATTERN_INPUT, pattern, True, c.rt.config.subdir("fusion_shapes"))
    need(shape["verify"] == "verified", "CALL_FAILED", f"The pattern did not arrive in the PlanarTracker (it reads {shape['points']}).")
    attrs = cp.GetAttrs() or {}
    first, last = int(attrs.get("COMPN_RenderStart", 0)), int(attrs.get("COMPN_RenderEnd", 0))
    need(first <= reference_frame <= last, "BAD_ARGUMENTS", f"reference_frame must be from {first} to {last}.")
    need(
        track_keys(t),
        "KNOWN_CRASH",
        "The PlanarTracker's Track curve is empty: pressing a track button now crashes Resolve.",
        "Delete this PlanarTracker and call planar_track without tool_name.",
    )
    cp.SetAttrs({"COMPN_CurrentTime": float(reference_frame)})
    t.SetInput("SetReferenceTimeToNow", 1)
    t.SetInput(PRESS[direction], 1)
    want = {"to_end": last - reference_frame + 1, "to_start": reference_frame - first + 1, "both": last - first + 1}[direction]
    end, seen, still = time.monotonic() + wait_seconds, -1, 0
    while time.monotonic() < end:
        n = len(track_keys(t))
        still = still + 1 if n == seen and n > 1 else 0
        if n >= want or still >= 3:
            break
        seen = n
        time.sleep(1)
    keys = track_keys(t)
    done = len(keys) >= max(2, int(want * 0.95))
    running = not done and still < 3  # keys were still coming in when the wait ended (R35: no call over 45 s)
    return {
        "tool": (t.GetAttrs() or {}).get("TOOLS_Name"),
        "pattern": shape["points"],
        "keys": len(keys),
        "frames": [keys[0], keys[-1]] if keys else [],
        "expected": want,
        "verify": "verified" if done else ("unverifiable" if running else "mismatch"),
        "running": running,
        "note": ""
        if done
        else (
            "Tracking still runs in Fusion: count the keys again in about 20 s with get_fusion."
            if running
            else "Fewer keys than frames and no new ones: the pattern may have left the picture."
        ),
        "next": "Make the motion usable: press its CreatePlanarTransform button (edit_fusion set_inputs CreatePlanarTransform=1) or read the track, then look with preview_animation.",
    }


@tool("fusion")
async def fusion_tools(
    a: AsyncCtx,
    query: str = "",
    tool_id: Annotated[str, Field(description="Show one tool with all its inputs")] = "",
    limit: int = 40,
    cursor: int = 0,
) -> dict[str, Any]:
    """Search the Fusion tools of this Resolve: script IDs, what they do, and every input ID with type and default."""
    tools = a.rt.index.fusion_tools
    need(tools, "INDEX_MISSING", "The Fusion tool list was not found on this PC.")
    if tool_id:
        return {"id": tool_id, **need(tools.get(tool_id), "NOT_FOUND", f"There is no Fusion tool '{tool_id}'.")}
    q = query.lower()
    rows = [
        {"id": i, "name": t["name"], "category": t.get("category"), "inputs": len(t.get("controls", []))}
        for i, t in tools.items()
        if q in f"{i} {t['name']} {t.get('category') or ''} {t.get('summary', '')}".lower()
    ]
    return paginate(rows, limit, cursor)


def template_folder() -> Path:
    home = Path.home()
    if platform.system() == "Windows":
        return (
            Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
            / "Blackmagic Design"
            / "DaVinci Resolve"
            / "Support"
            / "Fusion"
            / "Templates"
            / "Edit"
        )
    if platform.system() == "Darwin":
        return home / "Library" / "Application Support" / "Blackmagic Design" / "DaVinci Resolve" / "Fusion" / "Templates" / "Edit"
    return home / ".local" / "share" / "DaVinciResolve" / "Fusion" / "Templates" / "Edit"


@tool("fusion", destructive=True)
def install_fusion_template(
    c: Ctx,
    path: Annotated[str, Field(description="A .setting file or a .drfx package")],
    category: Literal["Titles", "Transitions", "Generators", "Effects"] = "Titles",
    allow_code: Annotated[
        bool, Field(description="Also install script files (.fuse, .lua ...): only if the user agrees after seeing the list")
    ] = False,
    license: Literal["own", "client", "licensed", "permission", "cc0", "cc-by", "cc-by-sa", "cc-by-nc", "public-domain"] = "own",
    author: str = "",
    source_url: str = "",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Install a Fusion title, transition, generator or effect template (.setting) or a .drfx package for the Edit page: unpacks it into a
    new folder, lists what is inside, refuses script files unless the user agrees, copies it into this user's template folder and writes
    the licence ledger. Resolve shows it after a restart; then fusion_templates lists it. Needs the user's agreement."""
    import time
    import zipfile

    from .. import assets
    from .assets import safe_name

    src = Path(path).expanduser()
    need(src.is_file() and src.suffix.lower() in (".setting", ".drfx"), "NOT_FOUND", "Give an existing .setting or .drfx file.")
    work = c.rt.config.data_subdir("templates_in") / f"{safe_name(src.stem)}_{time.strftime('%Y%m%d%H%M%S')}"
    if src.suffix.lower() == ".drfx":
        with zipfile.ZipFile(src) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
            bad = [n for n in names if n.startswith(("/", "\\")) or ".." in Path(n).parts or ":" in n]
            need(not bad, "BAD_ARGUMENTS", f"The package has unsafe paths: {bad[:3]}.", "Do not install it.")
            need(sum(i.file_size for i in z.infolist()) < 2 * 1024**3, "BAD_ARGUMENTS", "The package is larger than 2 GB when unpacked.")
            z.extractall(work)
    else:
        work.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, work / src.name)
    files = sorted(p for p in work.rglob("*") if p.is_file())
    code = [str(p.relative_to(work)) for p in files if p.suffix.lower() in TEMPLATE_CODE]
    code += [
        str(p.relative_to(work))
        for p in files
        if p.suffix.lower() == ".setting" and CODE_IN_SETTING.search(p.read_text(encoding="utf-8", errors="replace"))
    ]
    settings = [p for p in files if p.suffix.lower() == ".setting"]
    need(settings, "BAD_ARGUMENTS", "There is no .setting file in it.")
    need(
        not code or allow_code,
        "NOT_APPROVED",
        f"The package holds code: {code[:10]}.",
        "Show the user this list. Only if they agree, call again with allow_code=true.",
    )
    dest = template_folder() / category / NAMESPACE / safe_name(src.stem)
    c.ask(
        "copy a template into Resolve's template folder of this user",
        to=str(dest),
        files=[str(p.relative_to(work)) for p in files][:40],
        code=code or "none",
        replaces=dest.exists(),
    )
    c.rt.safety.audit(event="install_template", path=str(dest), code=code)
    copied = []
    for p in files:
        if p.suffix.lower() in TEMPLATE_CODE and not allow_code:
            continue
        target = dest / p.relative_to(work)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, target)
        copied.append(str(target))
    names = [p.stem for p in settings]
    assets.Ledger(c.rt.config).add(assets.Ledger.record(file=str(dest), original=str(src), kind="template", provider="own", author=author, source_url=source_url,
                                                        license=license, title=src.stem, templates=names))  # fmt: skip
    ok = bool(copied) and all(Path(x).is_file() for x in copied)
    return {"installed": {"status": "verified" if ok else "mismatch", "folder": str(dest), "files": copied[:60]}, "templates": names, "code": code,
            "next": f"Restart Resolve; then fusion_templates lists it, and insert_element name='{names[0]}' uses it."}  # fmt: skip


TEMPLATE_CODE = {".fuse", ".lua", ".py", ".pyc", ".dll", ".so", ".dylib", ".exe", ".bat", ".cmd", ".ps1", ".sh", ".js", ".ofx", ".dctl", ".scriptlib"}
CODE_IN_SETTING = re.compile(r"\b(os\.execute|io\.popen|bmd\.executebg|loadstring|require\s*\(|ffi\.)", re.I)


# Only these actions are ever run. Fusion has others that close Resolve, run scripts, install files, save, or even give back the
# licence, so every action that is not named here is refused.
OK_ACTIONS = frozenset(
    [
        "AddTool",
        "Comp_Undo",
        "Comp_Redo",
        "App_Copy",
        "App_Cut",
        "App_Paste",
        "App_PasteSettings",
        "App_SelectAll",
        "App_DeselectAll",
        "App_Delete",
        "Comp_Activate_Tool",
        "Comp_Proxy",
        "Comp_Auto_Proxy",
        "Comp_High_Quality",
        "Comp_Motion_Blur",
        "Comp_Set_Active",
        "Fusion_Time_Get",
        "Fusion_Time_Set",
        "Time_Set",
        "Time_Step_Back",
        "Time_Step_Forward",
        "Time_Step_NextKey",
        "Time_Step_PrevKey",
        "Time_Goto_GlobalStart",
        "Time_Goto_GlobalEnd",
        "Time_Goto_RenderStart",
        "Time_Goto_RenderEnd",
        "Time_Goto_Key_Next",
        "Time_Goto_Key_Prev",
        "Tool_ViewOn",
        "Tool_ViewClear",
        "Tool_Settings_Store",
        "Tool_Settings_Activate",
        "Recenter_To_Pivot",
        "View_Show",
        "View_Zoom_Fit",
        "View_Zoom_In",
        "View_Zoom_Out",
        "GraphView_ZoomToFit",
        "GraphView_ZoomX",
        "GraphView_ZoomY",
        "Viewer_Buffer",
        "Viewer_Channel",
        "Viewer_Reset",
        "Viewer_Scale_Abs",
        "Viewer_Scale_Rel",
        "Viewer_Unview_All",
        "Viewer_Guides_Show",
        "Viewer_Checker_Enable",
        "Viewer_ROI_Enable",
        "Viewer_ROI_Reset",
        "Viewer_ROI_Auto",
        "Viewer_DOD_Enable",
        "Viewer_QuadView",
        "Viewer_Lock",
        "Viewer_3D_FitAll",
        "Viewer_3D_FitSelected",
        "Viewer_3D_CentreSelected",
        "Viewer_3D_Lighting",
        "Viewer_3D_Shadows",
        "Viewer_3D_Wireframe",
        "Viewer_3D_Solid",
    ]
)


def action_names(c: Ctx) -> list[str]:
    manager = c.api(c.app, "Resolve.Fusion").ActionManager
    found = manager.GetActions() or {}
    return sorted({str(a.ID) for a in (found.values() if isinstance(found, dict) else found)})


@tool("fusion", destructive=True, timeout=60)
def fusion_action(
    c: Ctx,
    op: Literal["list", "run"],
    query: str = "",
    action: Annotated[str, Field(description="run: an action from op=list, e.g. Comp_Undo")] = "",
    args: Annotated[dict[str, Any] | None, Field(description="run: plain values the action takes, e.g. {id: 'Glow'} for AddTool")] = None,
    item: Where = "",
    comp: str = "",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Run an action of Fusion in a composition, such as undo, redo, copy, paste or align: for things without a tool of their own. Says which
    tools were added, removed or changed. Only a fixed list of harmless actions is allowed."""
    names = action_names(c)
    if op == "list":
        return paginate([{"action": n, "allowed": n in OK_ACTIONS} for n in names if query.lower() in n.lower()], 100)
    missing(action=action)
    need(action in names, "NOT_FOUND", f"There is no Fusion action '{action}'.", "Find it with op=list.")
    need(action in OK_ACTIONS, "FEATURE_DISABLED", f"'{action}' is never run by this server.", "Ask the user to do it.")
    plain_values = all(isinstance(v, (str, int, float, bool)) for v in (args or {}).values())
    need(plain_values, "BAD_ARGUMENTS", "args may only hold texts, numbers and true or false.")
    cp = comp_of(c, item, comp)
    if re.search(r"delete|remove|clear|reset|cut|undo", action, re.I):
        c.ask("run an action that can remove things in a Fusion composition", fusion_action=action, values=args)
    c.changing(f"run the Fusion action {action}", values=args)

    def state() -> dict[str, Any]:
        return {n: (t.GetAttrs() or {}).get("TOOLB_PassThrough") for n, t in tools_of(cp).items()}

    before = state()
    result = cp.DoAction(action, args or {})
    after = state()
    need(result is not False, "CALL_FAILED", f"Fusion did not run '{action}'.", "Some actions need a selected tool or the Fusion page.")
    out = {
        "action": action,
        "added": sorted(set(after) - set(before)),
        "removed": sorted(set(before) - set(after)),
        "changed": sorted(n for n in before if n in after and before[n] != after[n]),
    }
    out["verify"] = "verified" if before != after else "unverifiable"
    if before == after:
        out["next"] = "No tool was added or removed. Look at the result with get_fusion and export_frame."
    return out


# Methods seen with dir() on real Fusion objects (21.2.0.6). Left out: everything that runs code, writes files, deletes, or opens windows.
FUSION_READ = {
    "comp": ("GetNextKeyTime", "GetPrevKeyTime", "GetFrameList", "IsLocked", "IsRendering", "GetData"),
    "tool": ("GetControlPageNames", "GetChildrenList", "GetKeyFrames", "GetData"),
    "input": ("GetExpression", "GetKeyFrames", "GetConnectedOutput", "GetData"),
}
FUSION_WRITE = {
    "comp": ("SetActiveTool",),
    "tool": ("AddModifier", "Refresh", "ResetEnabledRegion"),
    "input": ("SetExpression",),
}
MATH = frozenset(
    [
        "abs",
        "acos",
        "asin",
        "atan",
        "ceil",
        "cos",
        "deg",
        "exp",
        "floor",
        "fmod",
        "iif",
        "log",
        "log10",
        "max",
        "min",
        "noise",
        "pow",
        "rad",
        "random",
        "sin",
        "sqrt",
        "tan",
        "Point",
        "Text",
    ]
)


def safe_expression(text: str) -> str:
    """Numbers, math and other inputs (Transform1.Center.X, time). Fusion could run programs from an expression, so nothing else passes."""
    ok = len(text) <= 400 and re.fullmatch(r"[\w\s+\-*/%^().,<>=~?]*", text) is not None
    calls = re.findall(r"([\w.]+)\s*\(", text)
    first = {w.split(".")[0].lower() for w in re.findall(r"[A-Za-z_][\w.]*", text)}
    banned = {
        "os",
        "io",
        "bmd",
        "fusion",
        "fu",
        "comp",
        "composition",
        "app",
        "resolve",
        "self",
        "debug",
        "package",
        "string",
        "_g",
        "require",
        "dofile",
        "load",
        "loadstring",
    }
    need(
        ok and all(w in MATH for w in calls) and not first & banned,
        "BAD_ARGUMENTS",
        "This expression is not allowed.",
        "Use numbers, + - * / and math such as sin(time/10), or another input such as Transform1.Angle.",
    )
    return text


@tool("fusion", write=True, session=True)
def fusion_call(
    c: Ctx,
    method: Annotated[str, Field(description="For example SetExpression, GetExpression, GetKeyFrames, AddModifier, SetActiveTool")],
    tool_name: Annotated[str, Field(description="Tool in the composition; empty = the composition itself")] = "",
    input_id: Annotated[str, Field(description="Input of the tool, e.g. Angle; for methods of an input")] = "",
    args: Annotated[
        list[Any], Field(description="Plain values in order. SetExpression: ['sin(time/10)'], empty text removes it. AddModifier: ['Angle', 'Shake']")
    ] = [],  # noqa: B006
    item: Where = "",
    comp: str = "",
) -> dict[str, Any]:
    """Call a Fusion scripting method on a composition, a tool or an input: expressions, modifiers, key frames. Only a fixed list of
    harmless methods; everything else has its own tool (edit_fusion, fusion_comps)."""
    kind = "input" if input_id else "tool" if tool_name else "comp"
    need(not input_id or tool_name, "BAD_ARGUMENTS", "input_id needs tool_name.")
    reads, writes = FUSION_READ[kind], FUSION_WRITE[kind]
    need(method in reads + writes, "FEATURE_DISABLED", f"{method} is not allowed on a {kind}.", f"Allowed: {', '.join(reads + writes)}.")
    need(all(isinstance(a, (str, int, float, bool)) for a in args), "BAD_ARGUMENTS", "args may only hold texts, numbers and true or false.")
    cp = comp_of(c, item, comp)
    obj = tool_named(cp, tool_name) if tool_name else cp
    if input_id:
        rows = obj.GetInputList() or {}
        all_inputs = list(rows.values()) if isinstance(rows, dict) else list(rows)
        obj = next((i for i in all_inputs if (i.GetAttrs() or {}).get("INPS_ID") == input_id), None)
        need(obj, "NOT_FOUND", f"{tool_name} has no input '{input_id}'.", "List them with get_fusion tool_name=...")
    values: list[Any] = list(args)
    if method == "SetExpression":
        need(len(values) == 1 and isinstance(values[0], str), "BAD_ARGUMENTS", "SetExpression takes one text.")
        values = [safe_expression(values[0]) or None]
    if method == "SetActiveTool":
        values = [tool_named(cp, str(values[0]))] if values else [None]
    call = getattr(obj, method)
    if method in reads:
        found = call(*values)
        return {
            "method": method,
            "on": input_id or tool_name or "composition",
            "result": plain(found) if not method.startswith("GetConnected") else (found.GetTool().Name if found else None),
        }
    c.changing(f"call {method} in a Fusion composition", tool=tool_name, input=input_id, args=args)
    before = sorted(tools_of(cp))
    result = call(*values)
    out: dict[str, Any] = {
        "method": method,
        "on": input_id or tool_name or "composition",
        "result": plain(result) if isinstance(result, (str, int, float, bool)) else None,
    }
    if method == "SetExpression":
        now = obj.GetExpression()
        out |= {"expression": now, "verify": "verified" if (now or None) == values[0] else "mismatch"}
    elif method == "AddModifier":
        added = sorted(set(tools_of(cp)) - set(before))
        out |= {"added": added, "verify": "verified" if added else "mismatch"}
    else:
        out["verify"] = "unverifiable"
    return out


@tool("fusion", destructive=True, gate="enable_script", timeout=120)
def run_fusion_script(
    c: Ctx,
    code: Annotated[str, Field(description="Lua code; 'comp' is the composition")],
    item: Where = "page",
    comp: str = "",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Run a Lua script inside a Fusion composition. Only offered when RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1; needs the user's agreement each time.
    Prefer edit_fusion."""
    if not c.rt.config.enable_script:
        raise ResolveError("FEATURE_DISABLED", "Fusion scripts are turned off.", "Set RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1 and restart the server.")
    cp = comp_of(c, item, comp)
    c.ask("run a script in Fusion", code=code[:4000])
    c.changing("run a script in Fusion")
    c.rt.safety.audit(event="fusion_script", project=c.project_name(), code=code[:4000])
    said = plain(cp.Execute(code))
    last, same, end = sorted(tools_of(cp)), 0, time.monotonic() + 5
    while same < 3 and time.monotonic() < end:  # measured: Execute comes back before the script has run
        time.sleep(0.3)
        now = sorted(tools_of(cp))
        last, same = now, same + 1 if now == last else 0
    return {"result": said, "tools": last}

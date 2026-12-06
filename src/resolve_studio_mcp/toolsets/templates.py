"""Workarounds: our own Fusion titles, zooms with keyframes, and looks."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import frames, fusion_build, looks
from ..engine import Ctx, same
from ..errors import ResolveError, need
from ..registry import tool
from .common import Confirm, frame_of, free_track, insert_safely, missing
from .fusion import template_folder
from .fusion_ops import read_input, reg_id, set_inputs, tools_of, write_input

Key = Literal["lower_third", "word_caption", "title_card", "callout_box", "progress_bar", "end_card"]


@tool("fusion", destructive=True, timeout=120)
def fusion_templates(
    c: Ctx,
    action: Literal["list", "install", "insert", "set_params"],
    template: Key = "lower_third",
    text: Annotated[
        dict[str, str] | None, Field(description="Texts by tool name, e.g. {NameText: 'Anna Lee', RoleText: 'Editor'}; see action=list")
    ] = None,
    params: Annotated[dict[str, Any] | None, Field(description="Other values: {tool: {input: value}}, e.g. {Panel: {TopLeftAlpha: 0.5}}")] = None,
    timecode: str = "",
    track: Annotated[int, Field(ge=0, description="Video track; 0 = the first free track above the other clips")] = 0,
    start_frame: Annotated[int | None, Field(description="Timeline frame where it starts; empty = timecode, or the playhead")] = None,
    item: Annotated[str, Field(description="set_params: the title's handle")] = "",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Ready-made titles of this server: lower third, word caption, title card, callout box, progress bar, end card. install copies them
    to your template folder (restart Resolve once). insert puts one on the timeline and fills it. Then look at it with export_frame."""
    if action == "list":
        here = template_folder() / "Titles"
        out = {}
        for key, make in fusion_build.TEMPLATES.items():
            m = make()
            out[key] = {
                "name": fusion_build.title_name(key),
                "installed": (here / f"{fusion_build.title_name(key)}.setting").is_file(),
                "text_tools": sorted({line.split(" = ")[0].strip() for line in m.tools if "TextPlus" in line.split("\n")[0]}),
            }
        return {"templates": out, "folder": str(here)}
    if action == "install":
        dest = template_folder() / "Titles"
        names = [f"{fusion_build.title_name(k)}.setting" for k in fusion_build.TEMPLATES]
        c.ask(
            "copy this server's title templates into your Resolve template folder",
            to=str(dest),
            files=names,
            replaces=[n for n in names if (dest / n).exists()],
        )
        made = fusion_build.write(dest)
        c.rt.safety.audit(event="install_templates", folder=str(dest))
        return {
            "installed": [str(p) for p in made],
            "verify": "verified" if all(p.is_file() for p in made) else "mismatch",
            "next": "Restart Resolve, then use action=insert.",
        }
    if action == "insert":
        tl = c.timeline()
        c.changing(f"insert template {template}", text=text, params=params)
        fps = float((c.api(tl, "Timeline.GetSettings") or {}).get("timelineFrameRate") or 24)
        if start_frame is None:
            start_frame = frame_of(timecode or str(c.api(tl, "Timeline.GetCurrentTimecode")), fps)
        it = insert_safely(c, tl, lambda: c.api(tl, "Timeline.InsertFusionTitleIntoTimeline", fusion_build.title_name(template)))
        need(
            it,
            "CALL_FAILED",
            f"Resolve does not know '{fusion_build.title_name(template)}'.",
            "Run action=install, restart Resolve, and check that the target track is not locked.",
        )
        out = {"item": c.ref(it, "TimelineItem"), "results": fill(c, it, text or {}, params or {})}
        want = {"startFrame": start_frame, "trackIndex": track or free_track(c, tl, start_frame, int(c.api(it, "TimelineItem.GetDuration")), it)}
        out["position"] = c.put(it, "TimelineItem.SetPosition", want, getter_args=())
        out["next"] = "Look at it with export_frame. Do not make a compound clip of it: Fusion titles can lose their text."
        return out
    missing(item=item)
    it = c.item(item)
    c.changing(f"change template {template}", text=text, params=params)
    return {"item": c.ref(it, "TimelineItem"), "results": fill(c, it, text or {}, params or {})}


def fill(c: Ctx, item: Any, text: dict[str, str], params: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Write texts and values into the title's composition (never under Lock) and read them back."""
    comp = need(c.api(item, "TimelineItem.GetFusionCompByIndex", 1), "NOT_FOUND", "This title has no Fusion composition.")
    tools = tools_of(comp)
    out: dict[str, Any] = {}
    jobs: dict[str, dict[str, Any]] = {t: {"StyledText": v} for t, v in text.items()}
    need(
        all(isinstance(v, dict) for v in params.values()),
        "BAD_ARGUMENTS",
        "params must be {tool: {input: value}}.",
        "Texts go in text: {NameText: 'Anna'}.",
    )
    for t, values in params.items():
        jobs.setdefault(t, {}).update(values)
    macro, published = our_macro(tools)
    for name, values in jobs.items():
        t = tools.get(name)
        if t is not None:
            out[name] = set_inputs(c, t, values)
            continue
        known = {k: published[(name, k)] for k in values if (name, k) in published}
        if macro is None or len(known) < len(values):
            text_tools = [x for x in tools.values() if reg_id(x) == "TextPlus"]
            if len(jobs) == 1 and len(text_tools) == 1:
                out[name] = set_inputs(c, text_tools[0], values)
            else:
                out[name] = {"status": "refused", "reason": f"There is no tool '{name}' with these inputs. Here: {sorted(tools)[:20]}"}
            continue
        done = set_inputs(c, macro, {known[k]: v for k, v in values.items()})
        out[name] = {k: done[known[k]] for k in values}
    return out


def our_macro(tools: dict[str, Any]) -> tuple[Any, dict[tuple[str, str], str]]:
    """The template of this server inside a composition, and its published inputs."""
    for make in fusion_build.TEMPLATES.values():
        m = make()
        for name, t in tools.items():
            if name.startswith(m.id) or str(reg_id(t)).startswith(m.id):
                return t, m.published
    return None, {}


def zoom_comp(c: Ctx, item: Any, keys: list[dict[str, Any]]) -> dict[str, Any]:
    """MediaIn -> Transform -> MediaOut inside the clip, with keyframes. Resolve has no script command for Inspector keyframes."""
    comp = (
        c.api(item, "TimelineItem.GetFusionCompByIndex", 1)
        if int(c.api(item, "TimelineItem.GetFusionCompCount") or 0)
        else c.api(item, "TimelineItem.AddFusionComp")
    )
    need(comp, "CALL_FAILED", "The clip has no Fusion composition.")
    tools = tools_of(comp)
    inp = next((t for t in tools.values() if reg_id(t) == "MediaIn"), None)
    out = next((t for t in tools.values() if reg_id(t) == "MediaOut"), None)
    need(inp and out, "CALL_FAILED", "The composition has no MediaIn and MediaOut.", "Open the clip once on the Fusion page, then try again.")
    t = tools.get("RSMCPZoom")
    if t is None:
        t = need(comp.AddTool("Transform", -32768, -32768), "CALL_FAILED", "Fusion did not add a Transform.")
        t.SetAttrs({"TOOLS_Name": "RSMCPZoom"})
        t.ConnectInput("Input", inp)
        out.ConnectInput("Input", t)
    frames = {float(k["frame"]): k for k in keys}
    result: dict[str, str] = {}
    for input_id, get, modifier in (
        ("Size", lambda k: k.get("zoom"), "BezierSpline"),
        ("Center", lambda k: [k.get("x", 0.5), k.get("y", 0.5)] if "x" in k or "y" in k else None, "PolyPath"),
    ):
        values = {f: get(k) for f, k in frames.items() if get(k) is not None}
        if not values:
            continue
        if not t.AddModifier(input_id, modifier):
            raise ResolveError("CALL_FAILED", f"Fusion did not animate {input_id}.")
        for f, v in sorted(values.items()):
            write_input(t, input_id, v, f)
        result[input_id] = "verified" if all(same(v, read_input(t, input_id, f)) for f, v in values.items()) else "mismatch"
    wired = out.Input.GetConnectedOutput() is not None
    status = "verified" if wired and result and set(result.values()) == {"verified"} else "mismatch"
    return {
        "status": status,
        "inputs": result,
        "connected_to_mediaout": wired,
        "known_limitation": "Only a rendered frame proves it: use export_frame.",
    }


@tool("fusion", write=True)
def clip_zoom(
    c: Ctx,
    item: Annotated[str, Field(description="Timeline clip handle")],
    keys: Annotated[
        list[dict[str, Any]],
        Field(
            min_length=1,
            description="[{frame, zoom?, x?, y?}]: frame from the start of the clip, zoom 1 = normal, x and y from 0 to 1 (0.5 = middle)",
        ),
    ],
) -> dict[str, Any]:
    """Zoom and pan inside a clip with keyframes: punch-in, slow push, or zoom to a part of a screen recording."""
    it = c.item(item)
    c.changing("add a zoom to a clip", keys=keys)
    tl = c.timeline()
    first = int(c.api(it, "TimelineItem.GetStart")) - int(c.api(tl, "Timeline.GetStartFrame"))
    length = int(c.api(it, "TimelineItem.GetDuration"))
    on = sorted({min(length - 1, max(0, int(k.get("frame", 0)))) for k in keys})[:4]
    before = frames.shots(c, tl, [first + f for f in on])
    out: dict[str, Any] = {"item": c.ref(it, "TimelineItem"), "verify": zoom_comp(c, it, keys)}
    after = frames.shots(c, tl, [first + f for f in on])
    share = {f: frames.changed(before[first + f], after[first + f]) for f in on}
    moving = any(
        abs(float(k.get("zoom", 1)) - 1) > 0.005 or abs(float(k.get("x", 0.5)) - 0.5) > 0.005 or abs(float(k.get("y", 0.5)) - 0.5) > 0.005
        for k in keys
    )
    known = [v for v in share.values() if v is not None]
    good = not known or max(known) > frames.SEEN or not moving
    out["picture"] = {"changed_share_by_frame": share, "status": "unverifiable" if not known else "verified" if good else "mismatch"}
    return out


@tool("color", destructive=True, timeout=120)
def look_library(
    c: Ctx,
    action: Literal["list", "install", "save_from_clip", "apply"],
    name: str = "",
    item: Annotated[str, Field(description="save_from_clip: clip whose grade is saved; apply: clip that gets it")] = "",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Looks: calculated LUTs (contrast, teal_orange, black_white, warm, cool, faded; log to Rec.709 for slog3, vlog, logc3, clog3, davinci)
    to install, and your own grade files. save_from_clip
    keeps the grade of a clip as .drx (Color page with the Gallery panel open); apply replaces a clip's grade with a saved one."""
    folder = c.rt.config.data_dir / "grades"
    saved = sorted(p.stem for p in folder.glob("*.drx")) if folder.is_dir() else []
    if action == "list":
        from .color import NAMESPACE, lut_folder

        here = lut_folder() / NAMESPACE / "looks"
        return {
            "luts": {
                n: {"what": d, "installed": (here / f"{n}.cube").is_file(), "lut": f"{NAMESPACE}/looks/{n}.cube"} for n, (d, _) in looks.LOOKS.items()
            },
            "saved_grades": saved,
            "note": "The looks are for Rec.709 pictures. Log footage: first node the fitting ..._to_rec709 LUT, next node the look.",
        }
    if action == "install":
        from .color import NAMESPACE, lut_folder

        dest = lut_folder() / NAMESPACE / "looks"
        c.ask(f"copy {len(looks.LOOKS)} LUT files into Resolve's shared LUT folder", to=str(dest), files=[f"{n}.cube" for n in looks.LOOKS])
        with tempfile.TemporaryDirectory() as tmp:
            made = looks.write(Path(tmp))
            try:
                dest.mkdir(parents=True, exist_ok=True)
                for f in made:
                    shutil.copy2(f, dest / f.name)
            except OSError as exc:
                raise ResolveError("PATH_NOT_ALLOWED", f"The LUT folder cannot be written: {exc}.", "Copy the files there by hand.") from exc
        c.api(c.project, "Project.RefreshLUTList")
        return {"installed": str(dest), "verify": "verified", "next": "Use set_grade lut='resolve-studio-mcp/looks/contrast.cube'."}
    missing(name=name, item=item)
    safe = "".join(ch for ch in name if ch.isalnum() or ch in "-_ ").strip()
    need(safe, "BAD_ARGUMENTS", "The name has no letters or numbers.")
    path = folder / f"{safe}.drx"
    it = c.item(item)
    if action == "apply":
        need(path.is_file(), "NOT_FOUND", f"There is no saved grade '{safe}'. Saved: {saved}.")
        graph = c.api(it, "TimelineItem.GetNodeGraph")
        c.ask("replace the grade of a clip", clip=c.api(it, "TimelineItem.GetName"), with_grade=safe)
        c.api(graph, "Graph.ApplyGradeFromDRX", str(path), 0)
        now = c.api(it, "TimelineItem.GetNodeGraph")
        return {"applied": safe, "nodes": c.api(now, "Graph.GetNumNodes"), "verify": "unverifiable", "next": "Compare with export_frame."}
    tl = c.timeline()
    if path.exists():
        c.ask("overwrite a saved grade", name=safe)
    c.changing("grab a still and save it as a grade file", name=safe)
    album = need(c.api(c.gallery, "Gallery.GetCurrentStillAlbum"), "NOT_FOUND", "There is no still album.")
    still = need(c.api(tl, "Timeline.GrabStill"), "CALL_FAILED", "No still was grabbed.", "Open the Color page with this clip under the playhead.")
    out = c.rt.config.data_subdir("grades")
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        c.api(album, "GalleryStillAlbum.ExportStills", [still], tmp, "grade", "drx", allow_false=True)
        made = next(iter(Path(tmp).glob("*.drx")), None)
        need(made, "CALL_FAILED", "Resolve wrote no .drx file.", "Open the Color page, show the Gallery panel, and try again.")
        shutil.copy2(made, path)
    return {"saved": str(path), "verify": "verified"}

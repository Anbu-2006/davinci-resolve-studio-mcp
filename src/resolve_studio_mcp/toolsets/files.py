"""color: one tool that applies a file of any kind (grade, LUT, CDL, DCTL, preset, macro), and a small library of grades made on this PC."""

from __future__ import annotations

import re
import time
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import settingfile
from ..engine import Ctx
from ..errors import ResolveError, need
from ..registry import tool
from . import advanced, color
from .common import Confirm, TimelineRef, missing, rate, timecode_of
from .fusion import comp_of, fusion_comps, template_folder
from .fusion_ops import tools_of

KINDS = {
    ".drx": "grade",
    ".cube": "lut",
    ".3dl": "lut",
    ".dat": "lut",
    ".vlt": "lut",
    ".clf": "lut",
    ".dctl": "dctl",
    ".dctle": "dctl",
    ".cdl": "cdl",
    ".cc": "cdl",
    ".ccc": "cdl",
    ".setting": "macro",
    ".drfx": "template",
    ".comp": "comp",
}
# Grades made with CDL numbers on this PC: slope, offset, power (red, green, blue) and saturation. Our own numbers.
GRADES: dict[str, dict[str, Any]] = {
    "neutral": {"slope": [1, 1, 1], "offset": [0, 0, 0], "power": [1, 1, 1], "saturation": 1.0},
    "contrast": {"slope": [1.12, 1.12, 1.12], "offset": [-0.03, -0.03, -0.03], "power": [1.05, 1.05, 1.05], "saturation": 1.05},
    "soft": {"slope": [0.94, 0.94, 0.94], "offset": [0.03, 0.03, 0.03], "power": [0.96, 0.96, 0.96], "saturation": 0.92},
    "warm": {"slope": [1.06, 1.0, 0.94], "offset": [0.005, 0, -0.005], "power": [1, 1, 1], "saturation": 1.03},
    "cool": {"slope": [0.95, 1.0, 1.07], "offset": [-0.005, 0, 0.005], "power": [1, 1, 1], "saturation": 1.0},
    "teal_orange": {"slope": [1.08, 1.0, 0.96], "offset": [-0.02, 0.0, 0.025], "power": [1.02, 1.0, 0.98], "saturation": 1.12},
    "black_white": {"slope": [1.05, 1.05, 1.05], "offset": [-0.01, -0.01, -0.01], "power": [1, 1, 1], "saturation": 0.0},
}


def cdl_of(path: Path) -> dict[str, Any]:
    """Slope, offset, power and saturation of an ASC CDL file (.cdl, .cc, .ccc: the first correction)."""
    need(path.stat().st_size < 5_000_000, "BAD_ARGUMENTS", "This file is too large for a CDL.")
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    need("<!DOCTYPE" not in text and "<!ENTITY" not in text, "BAD_ARGUMENTS", "This CDL file holds things that are not allowed.")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ResolveError("BAD_ARGUMENTS", f"This is not a CDL file: {exc}.", "Give an ASC CDL file.") from exc

    def numbers(name: str, count: int) -> list[float] | None:
        el = next((e for e in root.iter() if e.tag.rsplit("}", 1)[-1].lower() == name), None)
        try:
            got = [float(x) for x in (el.text or "").split()] if el is not None else []
        except ValueError:
            got = []
        return got if len(got) == count else None

    out: dict[str, Any] = {k: numbers(k, 3) for k in ("slope", "offset", "power")}
    sat = numbers("saturation", 1)
    need(all(out.values()) or sat, "BAD_ARGUMENTS", "No slope, offset, power or saturation was found in this file.")
    out["saturation"] = sat[0] if sat else None
    return {k: v for k, v in out.items() if v is not None}


@tool("color", destructive=True, timeout=180)
def file_apply(
    c: Ctx,
    path: Annotated[str, Field(description="File to use: .drx, .cube, .dctl, .cdl, .cc, .setting, .comp, .drfx, or a preset file with kind")] = "",
    kind: Literal[
        "auto",
        "grade",
        "lut",
        "dctl",
        "cdl",
        "macro",
        "template",
        "comp",
        "render_preset",
        "project_settings_preset",
        "layout_preset",
        "fairlight_preset",
    ] = "auto",
    item: Annotated[str, Field(description="Clip that gets the grade, LUT, CDL, macro or composition")] = "current",
    node: Annotated[int, Field(ge=1)] = 1,
    name: Annotated[str, Field(description="Presets: the name in Resolve; fairlight_preset needs only the name")] = "",
    timeline: TimelineRef = "current",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Use a file in Resolve, whatever it is: a saved grade, LUT, CDL, DCTL, Fusion macro or composition, template, or a preset. It finds the
    right way by the file ending, checks the file first, and reads the result back where Resolve allows it."""
    if kind == "fairlight_preset":
        missing(name=name)
        have = c.api(c.app, "Resolve.GetFairlightPresets") or []
        need(name in have, "NOT_FOUND", f"There is no Fairlight preset '{name}'. Here: {have}.")
        c.ask("apply a Fairlight preset to the whole timeline", preset=name)
        return {"kind": kind, "applied": c.api(c.project, "Project.ApplyFairlightPresetToCurrentTimeline", name), "verify": "unverifiable"}
    missing(path=path)
    f = Path(path).expanduser()
    need(f.is_file(), "NOT_FOUND", f"There is no file {path}.")
    what = kind if kind != "auto" else KINDS.get(f.suffix.lower(), "")
    need(what, "BAD_ARGUMENTS", f"I do not know what to do with a {f.suffix} file.", "Say what it is with kind.")
    if what == "grade":
        return {
            "kind": what,
            **color.apply_grade(c, "drx", item, path=str(f), confirm=confirm),
            "verify": "unverifiable",
            "next": "Compare with export_frame.",
        }
    if what == "cdl":
        return {"kind": what, "values": cdl_of(f), **color.set_grade(c, item, node=node, **cdl_of(f))}
    if what in ("lut", "dctl"):
        put = color.luts(c, "install", path=str(f), confirm=confirm)
        return {"kind": what, "installed": put["installed"], **color.set_grade(c, item, node=node, lut=put["lut"])}
    if what == "comp":
        return {"kind": what, **fusion_comps(c, "import", item, path=str(f), confirm=confirm)}
    if what == "macro":
        text = f.read_text(encoding="utf-8", errors="replace")[:4_000_000]
        bad = re.search(r"\b(FuScript|EventHandler|StartupScript|Execute|os\.execute|io\.(open|popen)|bmd\.(run|exec)\w*)\b", text)
        need(not bad, "FEATURE_DISABLED", "This macro contains a script.", "Only use macros without scripts, or ask the user to check it.")
        it = c.item(item)
        count = int(c.api(it, "TimelineItem.GetFusionCompCount") or 0)
        need(count == 1, "BAD_ARGUMENTS", f"The clip has {count} compositions; exactly one is needed.", "Add one with fusion_comps action=add.")
        c.ask("add a Fusion macro to a clip's composition", file=str(f), clip=it.GetName())
        # Fusion's own command puts a macro into whatever composition is open on the Fusion page, which can belong to another clip
        # (measured on 21.2.0.6). So the composition is written to a file, the macro is merged into it, and it is read again.
        saved = c.rt.config.data_subdir("comps") / f"{time.strftime('%Y%m%d-%H%M%S')}_{uuid.uuid4().hex[:6]}.comp"
        c.changing("merge a Fusion macro into a composition", file=str(f))
        need(c.api(it, "TimelineItem.ExportFusionComp", str(saved), 1) and saved.is_file(), "CALL_FAILED", "The composition could not be saved.")
        old = set(tools_of(comp_of(c, item)))
        whole, new = settingfile.merge(saved.read_text(encoding="utf-8", errors="replace"), text)
        merged = saved.with_name(saved.stem + "_merged.comp")
        merged.write_text(whole, encoding="utf-8")
        need(c.api(it, "TimelineItem.ImportFusionComp", str(merged)), "CALL_FAILED", "Resolve did not read the merged composition.")
        now = set(tools_of(comp_of(c, item)))
        if not (old | set(new)) <= now:
            c.api(it, "TimelineItem.ImportFusionComp", str(saved))
            raise ResolveError("CALL_FAILED", "The merged composition was not complete, so the old one was put back.", "Check the macro in Fusion.")
        return {
            "kind": what,
            "added": new,
            "backup": str(saved),
            "verify": "verified",
            "next": "Connect it with edit_fusion op=connect, then look at a frame.",
        }
    if what == "template":
        goal = template_folder().parent / f.name
        c.ask("copy a template bundle into your Resolve template folder", file=str(f), to=str(goal), replaces_existing_file=goal.exists())
        goal.parent.mkdir(parents=True, exist_ok=True)
        goal.write_bytes(f.read_bytes())
        c.rt.safety.audit(event="install_template", path=str(goal))
        return {"kind": what, "installed": str(goal), "verify": "verified", "next": "Restart Resolve to see it."}
    group = what.removesuffix("_preset")
    missing(name=name)
    return {"kind": what, **advanced.presets(c, group, "import", name=name, file_path=str(f), confirm=confirm)}


@tool("color", destructive=True, timeout=180)
def grade_library(
    c: Ctx,
    action: Literal["list", "build", "apply"],
    name: Annotated[str, Field(description="neutral, contrast, soft, warm, cool, teal_orange, black_white")] = "",
    item: Annotated[str, Field(description="build: a clip to make them on (its grade is put back); apply: clip that gets it")] = "current",
    timeline: TimelineRef = "current",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Seven simple grades as grade files (.drx), made on this PC with CDL numbers. build makes the files once; apply replaces a clip's grade
    with one. For Rec.709 pictures; log footage needs color management first."""
    folder = c.rt.config.data_dir / "grades"
    if action == "list":
        return {"grades": {n: {**v, "file_is_there": (folder / f"rsmcp_{n}.drx").is_file()} for n, v in GRADES.items()}, "folder": str(folder)}
    it = c.item(item)
    if action == "apply":
        need(name in GRADES, "NOT_FOUND", f"There is no grade '{name}'.", f"Use one of: {', '.join(GRADES)}.")
        f = folder / f"rsmcp_{name}.drx"
        need(f.is_file(), "NOT_FOUND", "The grade files are not made yet.", "Run grade_library action=build once.")
        return {
            "applied": name,
            **color.apply_grade(c, "drx", item, path=str(f), confirm=confirm),
            "verify": "unverifiable",
            "next": "Compare with export_frame.",
        }
    tl = c.timeline(timeline)
    keep = c.api(it, "TimelineItem.GetCurrentVersion") or {}
    c.ask("make seven grade files on a clip, with a color version of its own", clip=it.GetName())
    page = c.api(c.app, "Resolve.GetCurrentPage")
    c.api(c.app, "Resolve.OpenPage", "color")
    time.sleep(1.5 if page != "color" else 0)
    version = f"RSMCP build {time.strftime('%H%M%S')}"
    c.api(it, "TimelineItem.AddVersion", version, 0)
    made, problems = [], []
    out = c.rt.config.data_subdir("grades")
    try:
        spot = int(c.api(it, "TimelineItem.GetStart")) + 1
        fps, drop = rate(c, tl)
        c.api(tl, "Timeline.SetCurrentTimecode", timecode_of(spot, fps, drop))
        album = need(c.api(c.gallery, "Gallery.GetCurrentStillAlbum"), "NOT_FOUND", "There is no still album.")
        for n, v in GRADES.items():
            done = color.set_grade(c, item, node=1, **v)
            if done["results"]["cdl"]["status"] not in ("verified", "unverifiable"):
                problems.append({n: done["results"]["cdl"]})
                continue
            still = c.api(tl, "Timeline.GrabStill", allow_false=True)
            if not still:
                problems.append({n: "no still"})
                continue
            before = set(out.glob("*.drx"))
            c.api(album, "GalleryStillAlbum.ExportStills", [still], str(out), f"tmp_{n}", "drx", allow_false=True)
            new = sorted(set(out.glob("*.drx")) - before)
            if new:
                new[0].replace(out / f"rsmcp_{n}.drx")
                made.append(n)
            else:
                problems.append({n: "Resolve wrote no .drx file; show the Gallery panel on the Color page"})
            for other in out.glob(f"tmp_{n}*"):
                other.unlink(missing_ok=True)
            c.api(album, "GalleryStillAlbum.DeleteStills", [still], approved=True, allow_false=True)
    finally:
        if keep.get("versionName"):
            c.api(it, "TimelineItem.LoadVersionByName", keep["versionName"], int(keep.get("versionType", 0)), allow_false=True)
            c.api(it, "TimelineItem.DeleteVersionByName", version, 0, approved=True, allow_false=True)
        if page and page != "color":
            c.api(c.app, "Resolve.OpenPage", page)
    return {"made": made, "problems": problems, "folder": str(out), "verify": "verified" if len(made) == len(GRADES) else "mismatch"}

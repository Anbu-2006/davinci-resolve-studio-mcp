"""color: grades, nodes, versions, groups, gallery, LUTs, stabilizer and other picture AI."""

from __future__ import annotations

import os
import platform
import shutil
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import dctl, frames
from ..engine import Ctx
from ..errors import ResolveError, need
from ..registry import tool
from .common import GRADED, AsyncCtx, Color16, Confirm, ItemRefs, TimelineRef, Wait, job_begin, job_started, job_wait, missing, refuse_text

Scope = Annotated[
    Literal["clip", "timeline", "group_pre", "group_post"],
    Field(description="clip = the clip's own nodes, timeline = nodes for the whole timeline, group_pre/group_post = nodes of the clip's color group"),
]
Gradable = Annotated[str, Field(description="Timeline clip or photo handle, or exact clip name; 'current' = clip under the playhead")]


def graph_of(c: Ctx, item: str, scope: str, layer: int = 0) -> Any:
    if scope == "timeline":
        return need(c.api(c.timeline(), "Timeline.GetNodeGraph"), "NOT_FOUND", "The timeline has no node graph.")
    it, kind = c.any(item, GRADED)
    if scope.startswith("group"):
        group = need(c.api(it, "TimelineItem|PhotoAlbumItem.GetColorGroup", kind=kind), "NOT_FOUND", "This clip is in no color group.")
        graph = c.api(group, "ColorGroup.GetPreClipNodeGraph") if scope == "group_pre" else c.api(group, "ColorGroup.GetPostClipNodeGraph")
    else:
        graph = c.api(it, "TimelineItem|PhotoAlbumItem.GetNodeGraph", layer or None, kind=kind)
    return need(graph, "NOT_FOUND", "There is no node graph here.")


def node_rows(c: Ctx, graph: Any) -> list[dict[str, Any]]:
    rows = []
    for i in range(1, int(c.api(graph, "Graph.GetNumNodes") or 0) + 1):
        row = {
            "node": i,
            "label": c.api(graph, "Graph.GetNodeLabel", i),
            "lut": c.api(graph, "Graph.GetLUT", i),
            "tools": c.api(graph, "Graph.GetToolsInNode", i),
            "cache": c.api(graph, "Graph.GetNodeCacheMode", i),
            "color": c.api(graph, "Graph.GetNodeColor", i),
        }
        if c.supported(graph, "Graph", "GetNodeEnabled"):
            row["enabled"] = c.api(graph, "Graph.GetNodeEnabled", i)
        rows.append(row)
    return rows


@tool("color")
def get_grade(c: Ctx, item: Gradable = "current", scope: Scope = "clip", layer: int = 0) -> dict[str, Any]:
    """The grade of a clip: every node with its label, LUT, tools, on/off state and CDL numbers, plus versions, color group and auto color.
    Scripts can see which tools a node uses but not the wheel or curve values."""
    graph = graph_of(c, item, scope, layer)
    out: dict[str, Any] = {"scope": scope, "nodes": node_rows(c, graph)}
    if scope == "clip":
        it, kind = c.any(item, GRADED)
        out = {**(c.ref(it, kind) or {}), **out}
        if c.supported(it, kind, "GetCDL"):
            for row in out["nodes"]:
                row["cdl"] = c.json(c.api(it, "TimelineItem|PhotoAlbumItem.GetCDL", row["node"], kind=kind))
        out["version"] = c.json(c.api(it, "TimelineItem|PhotoAlbumItem.GetCurrentVersion", kind=kind))
        group = c.api(it, "TimelineItem|PhotoAlbumItem.GetColorGroup", kind=kind)
        out["color_group"] = c.api(group, "ColorGroup.GetName") if group else None
        if c.supported(it, kind, "GetAutoColorEnabled"):
            out["auto_color"] = c.api(it, "TimelineItem|PhotoAlbumItem.GetAutoColorEnabled", kind=kind)
    return out


def triple(v: list[float] | None) -> str | None:
    if v is None:
        return None
    need(len(v) == 3, "BAD_ARGUMENTS", "Give three numbers: red, green, blue.")
    return " ".join(str(float(x)) for x in v)


def set_cdl(c: Ctx, it: Any, kind: str, node: int, values: dict[str, Any]) -> dict[str, Any]:
    """Write CDL numbers and read them back. Values left out keep what they are."""
    can_read = c.supported(it, kind, "GetCDL")
    now = (c.api(it, "TimelineItem|PhotoAlbumItem.GetCDL", node, kind=kind) if can_read else None) or {}
    saturation = values.get("saturation")
    cdl = {
        "NodeIndex": node,
        "Slope": triple(values.get("slope")) or now.get("Slope", "1.0 1.0 1.0"),
        "Offset": triple(values.get("offset")) or now.get("Offset", "0.0 0.0 0.0"),
        "Power": triple(values.get("power")) or now.get("Power", "1.0 1.0 1.0"),
        "Saturation": float(saturation if saturation is not None else now.get("Saturation", 1.0)),
    }
    c.api(it, "TimelineItem|PhotoAlbumItem.SetCDL", cdl, kind=kind)
    if not can_read:
        return {"status": "unverifiable"}
    after = c.api(it, "TimelineItem|PhotoAlbumItem.GetCDL", node, kind=kind) or {}

    def nums(d: dict[str, Any]) -> list[float]:
        return [round(float(x), 3) for k in ("Slope", "Offset", "Power") for x in str(d.get(k, "")).split()] + [
            round(float(d.get("Saturation", 1)), 3)
        ]

    return {"status": "verified" if nums(cdl) == nums(after) else "mismatch", "now": c.json(after)}


@tool("color", write=True)
def set_grade(
    c: Ctx,
    item: Gradable = "current",
    node: int = 1,
    scope: Scope = "clip",
    layer: int = 0,
    slope: Annotated[list[float] | None, Field(description="CDL gain per channel [r, g, b]; 1 = unchanged")] = None,
    offset: Annotated[list[float] | None, Field(description="CDL lift per channel [r, g, b]; 0 = unchanged")] = None,
    power: Annotated[list[float] | None, Field(description="CDL gamma per channel [r, g, b]; 1 = unchanged")] = None,
    saturation: float | None = None,
    lut: Annotated[str | None, Field(description="LUT or DCTL path relative to Resolve's LUT folder; '' removes it")] = None,
    label: str | None = None,
    enabled: bool | None = None,
    color: Annotated[Color16 | None, Field(description="Node color; '' removes it")] = None,
    cache: Literal["", "auto", "on", "off"] = "",
) -> dict[str, Any]:
    """Change one node: brightness and color with CDL numbers (slope, offset, power, saturation), LUT, label, color, on/off, cache.
    Every change is read back. Values you leave out keep their current value. Look at the result with export_frame."""
    r: dict[str, Any] = {}
    if any(v is not None for v in (slope, offset, power, saturation)):
        need(scope == "clip", "BAD_ARGUMENTS", "CDL numbers can only be set with scope=clip.")
        it, kind = c.any(item, GRADED)
        r["cdl"] = set_cdl(c, it, kind, node, {"slope": slope, "offset": offset, "power": power, "saturation": saturation})
    if any(v is not None for v in (lut, label, enabled, color)) or cache:
        graph = graph_of(c, item, scope, layer)
        count = int(c.api(graph, "Graph.GetNumNodes") or 0)
        need(1 <= node <= count, "NOT_FOUND", f"There is no node {node}; this grade has {count}.")
        if lut is not None:
            r["lut"] = c.put(graph, "Graph.SetLUT", node, lut)
            if str(r["lut"].get("now", "")).replace("\\", "/").lower() == lut.replace("\\", "/").lower():
                r["lut"] = {"status": "verified", "now": lut}  # Resolve answers with its own kind of slash
            if r["lut"]["status"] != "verified":
                r["lut"]["hint"] = "Only files inside Resolve's own LUT folder work; install the file with luts action=install first."
        if label is not None:
            r["label"] = c.put(graph, "Graph.SetNodeLabel", node, label)
        if color is not None:
            r["color"] = c.put(graph, "Graph.SetNodeColor", node, color)
        if enabled is not None:
            r["enabled"] = c.put(graph, "Graph.SetNodeEnabled", node, enabled)
        if cache:
            r["cache"] = c.put(
                graph, "Graph.SetNodeCacheMode", node, c.const({"auto": "CACHE_AUTO_ENABLED", "on": "CACHE_ENABLED", "off": "CACHE_DISABLED"}[cache])
            )
    need(r, "BAD_ARGUMENTS", "Nothing to change was given.")
    return {"node": node, "results": r}


@tool("color", destructive=True)
def apply_grade(
    c: Ctx,
    action: Literal["drx", "copy", "auto_color", "auto_color_on", "auto_color_off", "clear_auto_color", "reset", "reset_node_colors", "arri_cdl_lut"],
    item: Gradable = "current",
    targets: Annotated[list[str], Field(description="copy: clips that receive the grade")] = [],  # noqa: B006
    path: Annotated[str, Field(description="drx: the .drx file")] = "",
    keyframes: Annotated[Literal["none", "source_timecode", "start_frames"], Field(description="drx: how keyframes are lined up")] = "none",
    all_layers: bool = False,
    scope: Scope = "clip",
    layer: int = 0,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Replace a whole grade: apply a saved .drx grade, copy a grade to other clips, auto color, reset, or apply ARRI CDL and LUT.
    Actions that overwrite a grade need the user's agreement. Tip: add a color version first (grade_versions) to keep the old grade."""
    it, kind = c.any(item, GRADED)
    label = c.api(it, "TimelineItem|PhotoAlbumItem.GetName", kind=kind)
    if action == "copy":
        missing(targets=targets)
        objs = [c.any(t, (kind,))[0] for t in targets]
        c.ask("overwrite the grades of other clips", source=label, targets=[c.api(o, "TimelineItem|PhotoAlbumItem.GetName", kind=kind) for o in objs])
        return {"copied": c.api(it, "TimelineItem|PhotoAlbumItem.CopyGrades", objs, kind=kind), "from": label}
    if action == "auto_color":
        # ApplyAutoColor answers False on any page but Color (measured on 21.2.0.6, quirk auto-color-color-page)
        page = c.api(c.app, "Resolve.GetCurrentPage") if kind == "TimelineItem" else "color"
        if page != "color":
            c.api(c.app, "Resolve.OpenPage", "color")
        try:
            need(c.api(it, "TimelineItem|PhotoAlbumItem.ApplyAutoColor", kind=kind, allow_false=True), "CALL_FAILED", "Resolve refused auto color.")
        finally:
            if page and page != "color":
                c.api(c.app, "Resolve.OpenPage", page)
    elif action in ("auto_color_on", "auto_color_off"):
        return {"verify": c.put(it, "TimelineItem|PhotoAlbumItem.SetAutoColorEnabled", action == "auto_color_on", kind=kind)}
    elif action == "clear_auto_color":
        c.api(it, "TimelineItem|PhotoAlbumItem.ClearAutoColor", kind=kind)
    elif action == "reset_node_colors":
        return {"reset": c.api(it, "TimelineItem|PhotoAlbumItem.ResetAllNodeColors", kind=kind)}
    if action in ("auto_color", "clear_auto_color"):
        return {"auto_color": c.api(it, "TimelineItem|PhotoAlbumItem.GetAutoColorEnabled", kind=kind)}
    graph = graph_of(c, item, scope, layer)
    if action == "drx":
        missing(path=path)
        need(Path(path).is_file(), "NOT_FOUND", f"There is no file {path}.")
        c.ask("replace the whole grade with a .drx file", clip=label, file=path, nodes_now=len(node_rows(c, graph)))
        c.api(graph, "Graph.ApplyGradeFromDRX", path, {"none": 0, "source_timecode": 1, "start_frames": 2}[keyframes], all_layers)
    elif action == "reset":
        c.ask("remove the whole grade", clip=label, nodes_now=len(node_rows(c, graph)))
        c.api(graph, "Graph.ResetAllGrades")
    else:
        c.ask("apply the ARRI CDL and LUT from the clip's metadata", clip=label)
        c.api(graph, "Graph.ApplyArriCdlLut")
    return {"nodes": node_rows(c, graph_of(c, item, scope, layer))}  # Resolve makes a new graph, so fetch it again


@tool("color", destructive=True)
def grade_versions(
    c: Ctx,
    action: Literal["list", "add", "load", "rename", "delete"] = "list",
    item: Gradable = "current",
    name: str = "",
    new_name: str = "",
    version_type: Annotated[Literal["local", "remote"], Field(description="Photos only have remote versions")] = "local",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Color versions of a clip: list, add (keeps the current grade safe), load, rename or delete. Deleting needs the user's agreement."""
    it, kind = c.any(item, GRADED)
    vt: tuple[Any, ...] = () if kind == "PhotoAlbumItem" else ({"local": 0, "remote": 1}[version_type],)
    if action != "list":
        missing(name=name)
    if action == "add":
        c.api(it, "TimelineItem|PhotoAlbumItem.AddVersion", name, *vt, kind=kind)
    elif action == "load":
        c.api(it, "TimelineItem|PhotoAlbumItem.LoadVersionByName", name, *vt, kind=kind)
    elif action == "rename":
        missing(new_name=new_name)
        c.api(it, "TimelineItem|PhotoAlbumItem.RenameVersionByName", name, new_name, *vt, kind=kind)
    elif action == "delete":
        c.ask("delete a color version", clip=c.api(it, "TimelineItem|PhotoAlbumItem.GetName", kind=kind), version=name)
        c.api(it, "TimelineItem|PhotoAlbumItem.DeleteVersionByName", name, *vt, kind=kind)
    return {
        "versions": c.api(it, "TimelineItem|PhotoAlbumItem.GetVersionNameList", *vt, kind=kind),
        "current": c.json(c.api(it, "TimelineItem|PhotoAlbumItem.GetCurrentVersion", kind=kind)),
    }


def group_named(c: Ctx, name: str) -> Any:
    groups = c.api(c.project, "Project.GetColorGroupsList") or []
    return need(next((g for g in groups if c.api(g, "ColorGroup.GetName") == name), None), "NOT_FOUND", f"There is no color group '{name}'.")


@tool("color", destructive=True)
def color_groups(
    c: Ctx,
    action: Literal["list", "create", "rename", "delete", "assign", "remove"] = "list",
    name: str = "",
    new_name: str = "",
    items: Annotated[list[str], Field(description="Clip handles for assign and remove")] = [],
    timeline: TimelineRef = "current",  # noqa: B006
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Color groups: list with their clips, create, rename, delete, put clips in or take clips out. Grade a group's shared nodes with
    set_grade scope=group_pre or group_post. Deleting needs the user's agreement."""
    if action in ("assign", "remove"):
        missing(items=items)
        group = group_named(c, name) if action == "assign" else None
        for h in items:
            it, kind = c.any(h, GRADED)
            if group is not None:
                c.api(it, "TimelineItem|PhotoAlbumItem.AssignToColorGroup", group, kind=kind)
            else:
                c.api(it, "TimelineItem|PhotoAlbumItem.RemoveFromColorGroup", kind=kind)
    elif action != "list":
        missing(name=name)
        if action == "create":
            need(
                c.api(c.project, "Project.AddColorGroup", name),
                "CALL_FAILED",
                f"The group '{name}' was not created.",
                "Choose a name that is not in use.",
            )
        elif action == "rename":
            missing(new_name=new_name)
            return {"verify": c.put(group_named(c, name), "ColorGroup.SetName", new_name)}
        else:
            c.ask("delete a color group (its shared grade is lost)", group=name)
            c.api(c.project, "Project.DeleteColorGroup", group_named(c, name))
    tl = c.api(c.project, "Project.GetCurrentTimeline")
    photos = c.supported(c.project, "Project", "GetCurrentPhotoAlbum") and c.api(c.project, "Project.GetCurrentPhotoAlbum") is not None
    return {
        "groups": [
            {
                "name": c.api(g, "ColorGroup.GetName"),
                "clips": c.refs(c.api(g, "ColorGroup.GetClipsInTimeline", c.timeline(timeline)), "TimelineItem") if tl else [],
                "photos": c.refs(c.api(g, "ColorGroup.GetPhotosInPhotoAlbum"), "PhotoAlbumItem") if photos else [],
            }
            for g in c.api(c.project, "Project.GetColorGroupsList") or []
        ]
    }


def album_at(c: Ctx, kind: str, index: int) -> Any:
    gal = c.gallery
    if index == 0 and kind == "stills":
        return need(c.api(gal, "Gallery.GetCurrentStillAlbum"), "NOT_FOUND", "There is no current still album.")
    albums = (c.api(gal, "Gallery.GetGalleryStillAlbums") if kind == "stills" else c.api(gal, "Gallery.GetGalleryPowerGradeAlbums")) or []
    need(1 <= index <= len(albums), "NOT_FOUND", f"There is no {kind} album {index}; there are {len(albums)}.")
    return albums[index - 1]


@tool("color", destructive=True, timeout=120)
def gallery(
    c: Ctx,
    action: Literal[
        "list", "stills", "create_album", "rename_album", "open_album", "grab", "grab_all", "import", "export", "label", "delete"
    ] = "list",
    album_type: Annotated[Literal["stills", "powergrades"], Field(description="Normal still albums or PowerGrade albums")] = "stills",
    album: Annotated[int, Field(description="Album number from action=list; 0 = the open still album")] = 0,
    stills: Annotated[list[int], Field(description="Still numbers from action=stills, from 1")] = [],
    name: str = "",  # noqa: B006
    paths: Annotated[list[str], Field(description="import: .drx or image files")] = [],
    folder: str = "",  # noqa: B006
    format: Literal["dpx", "cin", "tif", "jpg", "png", "ppm", "bmp", "xpm", "drx"] = "drx",
    middle_frame: Annotated[bool, Field(description="grab_all: middle frame of each clip instead of the first")] = True,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """The gallery: list still and PowerGrade albums, look inside, create or rename albums, grab stills, import, export (with grade as
    .drx), label or delete stills. Export only works while the Gallery panel is visible on the Color page. Deleting needs the user's agreement."""
    gal = c.gallery
    if action == "create_album":
        made = c.api(gal, "Gallery.CreateGalleryStillAlbum") if album_type == "stills" else c.api(gal, "Gallery.CreateGalleryPowerGradeAlbum")
        need(made, "CALL_FAILED", "The album was not created.")
        if name:
            c.api(gal, "Gallery.SetAlbumName", made, name)
        action = "list"
    if action == "list":

        def rows(albums: Any) -> list[dict[str, Any]]:
            return [
                {"album": n, "name": c.api(gal, "Gallery.GetAlbumName", a), "stills": len(c.api(a, "GalleryStillAlbum.GetStills") or [])}
                for n, a in enumerate(albums or [], 1)
            ]

        return {"stills": rows(c.api(gal, "Gallery.GetGalleryStillAlbums")), "powergrades": rows(c.api(gal, "Gallery.GetGalleryPowerGradeAlbums"))}
    target = album_at(c, album_type, album)
    if action == "rename_album":
        missing(name=name)
        c.api(gal, "Gallery.SetAlbumName", target, name)
        return {"name": c.api(gal, "Gallery.GetAlbumName", target)}
    if action == "open_album":
        return {"opened": c.api(gal, "Gallery.SetCurrentStillAlbum", target)}
    before = c.api(target, "GalleryStillAlbum.GetStills") or []
    if action in ("grab", "grab_all"):
        c.api(gal, "Gallery.SetCurrentStillAlbum", target)
        if action == "grab":
            need(
                c.api(c.timeline(), "Timeline.GrabStill"),
                "CALL_FAILED",
                "No still was grabbed.",
                "Open the Color page with a clip under the playhead.",
            )
        else:
            c.api(c.timeline(), "Timeline.GrabAllStills", 2 if middle_frame else 1)
    elif action == "import":
        missing(paths=paths)
        need(all(Path(p).is_file() for p in paths), "NOT_FOUND", "One of the files does not exist.")
        c.api(target, "GalleryStillAlbum.ImportStills", paths)
    elif action in ("export", "label", "delete"):
        missing(stills=stills)
        need(all(1 <= s <= len(before) for s in stills), "NOT_FOUND", f"This album has {len(before)} stills.")
        chosen = [before[s - 1] for s in stills]
        if action == "label":
            for s in chosen:
                c.api(target, "GalleryStillAlbum.SetLabel", s, name)
        elif action == "delete":
            c.ask(
                "delete stills",
                album=c.api(gal, "Gallery.GetAlbumName", target),
                labels=[c.api(target, "GalleryStillAlbum.GetLabel", s) for s in chosen],
            )
            c.api(target, "GalleryStillAlbum.DeleteStills", chosen)
        else:
            out = Path(folder) if folder else c.rt.config.subdir("stills")
            out.mkdir(parents=True, exist_ok=True)
            have = set(out.iterdir())
            c.api(target, "GalleryStillAlbum.ExportStills", chosen, str(out), name or "still", format)
            files = sorted(str(f) for f in set(out.iterdir()) - have)
            need(files, "CALL_FAILED", "Resolve wrote no files.", "Open the Color page, show the Gallery panel, and try again.")
            return {"files": files}
    after = c.api(target, "GalleryStillAlbum.GetStills") or []
    return {
        "album": c.api(gal, "Gallery.GetAlbumName", target),
        "stills_before": len(before),
        "stills_now": len(after),
        "stills": [{"still": n, "label": c.api(target, "GalleryStillAlbum.GetLabel", s)} for n, s in enumerate(after[:200], 1)],
    }


def lut_folder() -> Path:
    if platform.system() == "Windows":
        return Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Blackmagic Design" / "DaVinci Resolve" / "Support" / "LUT"
    if platform.system() == "Darwin":
        return Path("/Library/Application Support/Blackmagic Design/DaVinci Resolve/LUT")
    return Path("/opt/resolve/LUT")


NAMESPACE = "resolve-studio-mcp"


@tool("color", destructive=True)
def luts(
    c: Ctx,
    action: Literal["refresh", "list", "install", "validate_dctl", "encrypt_dctl", "export_from_grade"],
    path: Annotated[str, Field(description="LUT or DCTL file, or where to save the exported LUT")] = "",
    source: Annotated[str, Field(description="validate_dctl: DCTL code instead of a file")] = "",
    item: Gradable = "current",
    size: Literal["17", "33", "65", "panasonic"] = "33",
    options: Annotated[dict[str, Any] | None, Field(description="encrypt_dctl: {Name, Expiry, OutputFolder}")] = None,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """LUTs and DCTLs: refresh Resolve's list, see installed files, install a .cube or .dctl into Resolve's LUT folder, check DCTL code,
    encrypt a DCTL, or export a grade as a LUT (Color page). Installing copies a file into Resolve's shared LUT folder: needs the user's agreement."""
    if action == "refresh":
        return {"refreshed": c.api(c.project, "Project.RefreshLUTList")}
    root = lut_folder()
    if action == "list":
        found = (
            sorted(
                str(f.relative_to(root)).replace("\\", "/")
                for f in root.rglob("*")
                if f.suffix.lower() in (".cube", ".3dl", ".dat", ".dctl", ".dctle", ".vlt", ".clf", ".ilut", ".olut")
            )
            if root.is_dir()
            else []
        )
        return {"folder": str(root), "total": len(found), "files": [f for f in found if path.lower() in f.lower()][:300]}
    if action == "validate_dctl":
        missing(path_or_source=path or source)
        text = source or Path(path).read_text(encoding="utf-8", errors="replace")
        error = c.api(c.app, "Resolve.ValidateDCTL", text)
        return {"valid": not error, "error": error, "note": "One-line functions can be reported as having no return value although they are fine."}
    missing(path=path)
    if action == "encrypt_dctl":
        return {"encrypted": c.api(c.app, "Resolve.EncryptDCTL", path, {"OutputFolder": str(c.rt.config.subdir("dctl")), **(options or {})})}
    if action == "export_from_grade":
        it, kind = c.any(item, GRADED)
        c.api(c.app, "Resolve.OpenPage", "color")  # ExportLUT only works on the Color page
        const = {"17": "EXPORT_LUT_17PTCUBE", "33": "EXPORT_LUT_33PTCUBE", "65": "EXPORT_LUT_65PTCUBE", "panasonic": "EXPORT_LUT_PANASONICVLUT"}[size]
        c.api(it, "TimelineItem|PhotoAlbumItem.ExportLUT", c.const(const), path, kind=kind)
        return {"file": path, "exists": Path(path).exists()}
    src = Path(path)
    need(src.is_file(), "NOT_FOUND", f"There is no file {path}.")
    need(
        src.suffix.lower() in (".cube", ".3dl", ".dat", ".dctl", ".dctle", ".vlt", ".clf", ".ilut", ".olut"),
        "BAD_ARGUMENTS",
        f"{src.suffix} is not a LUT or DCTL file.",
    )
    if src.suffix.lower() == ".dctl" and c.supported(c.app, "Resolve", "ValidateDCTL"):
        error = c.api(c.app, "Resolve.ValidateDCTL", src.read_text(encoding="utf-8", errors="replace"))
        need(not error, "BAD_ARGUMENTS", f"Resolve rejects this DCTL: {str(error)[:300]}", "Correct the code and install it again.")
    dest = root / NAMESPACE / src.name
    c.ask("copy a file into Resolve's shared LUT folder", file=str(src), to=str(dest), replaces_existing_file=dest.exists())
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
    except OSError as exc:
        raise ResolveError(
            "PATH_NOT_ALLOWED",
            f"The LUT folder {dest.parent} cannot be written: {exc}.",
            "Copy the file there by hand, or add its folder as a LUT location in Resolve's preferences.",
        ) from exc
    c.rt.safety.audit(event="install_lut", path=str(dest))
    c.api(c.project, "Project.RefreshLUTList")
    return {"installed": str(dest), "lut": f"{NAMESPACE}/{src.name}", "next": "Use this 'lut' value in set_grade."}


@tool("color", destructive=True, timeout=60)
def color_dctl(
    c: Ctx,
    kind: Annotated[Literal["curves", "mixer", "qualifier", "window"], Field(description="What the node does")],
    item: Gradable = "current",
    node: Annotated[int, Field(ge=1, description="Node of the clip's grade that gets the DCTL (as its LUT)")] = 1,
    curves: Annotated[
        dict[str, list[list[float]]] | None,
        Field(description="curves: {master|red|green|blue: [[x, y], ...]}, x from 0 to 1 growing; a smooth curve through the points"),
    ] = None,
    matrix: Annotated[list[list[float]] | None, Field(description="mixer: [[r from r,g,b], [g from r,g,b], [b from r,g,b]]")] = None,
    key: Annotated[
        dict[str, float] | None,
        Field(description="qualifier: {hue_center (deg), hue_width (deg), sat_min, sat_max, lum_min, lum_max, softness}"),
    ] = None,
    window: Annotated[
        dict[str, Any] | None,
        Field(description="window: {shape: ellipse|rectangle|linear, center: [x, y] (0..1, y from the top), size: [w, h], softness, angle, invert}"),
    ] = None,
    inside: Annotated[
        dict[str, Any] | None,
        Field(description="Correction inside the key or window: {exposure (stops), gain, offset, saturation, hue_shift (deg), contrast, pivot}"),
    ] = None,
    outside: Annotated[dict[str, Any] | None, Field(description="Correction outside the key or window (same fields), e.g. a vignette")] = None,
    show_key: Annotated[bool, Field(description="qualifier/window: show the key as black and white instead (to check it)")] = False,
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Curves, RGB mixer, HSL qualifier corrections and static power windows, which Resolve's scripts cannot set: writes them as a DCTL
    (Resolve's own colour program), installs it into Resolve's LUT folder and puts it on a node of the clip. Proved by the picture
    before and after (and, for a window, where it changed). Tracked windows and noise reduction cannot be done this way."""
    made = dctl.make(kind, curves, matrix, key, window, inside, outside, show_key)
    it, kd = c.any(item, GRADED)
    need(kd == "TimelineItem", "BAD_ARGUMENTS", "color_dctl works on timeline clips.", "Give a ti: handle.")
    graph = graph_of(c, item, "clip", 0)
    count = int(c.api(graph, "Graph.GetNumNodes") or 0)
    need(1 <= node <= count, "NOT_FOUND", f"There is no node {node}; this grade has {count}.", "Add a node by hand or use node 1.")
    dest = lut_folder() / NAMESPACE / f"{made['name']}.dctl"
    lut = f"{NAMESPACE}/{made['name']}.dctl"
    c.ask(
        f"put a generated {kind} DCTL on node {node} (the file goes into Resolve's shared LUT folder)",
        clip=c.api(it, "TimelineItem.GetName"),
        node=node,
        file=str(dest),
        settings=made["facts"],
    )
    # Resolve 21.2.1.7 only checks that transform() is there (measured 2026-12-15): the picture below is the real proof
    error = c.api(c.app, "Resolve.ValidateDCTL", made["code"]) if c.supported(c.app, "Resolve", "ValidateDCTL") else None
    need(not error, "CALL_FAILED", f"Resolve rejects the DCTL: {str(error)[:300]}", "Report this: the code is made by this server.")
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(made["code"], encoding="utf-8", newline="\n")
    except OSError as exc:
        raise ResolveError("PATH_NOT_ALLOWED", f"The LUT folder {dest.parent} cannot be written: {exc}.", "Check the folder's rights.") from exc
    c.rt.safety.audit(event="install_dctl", path=str(dest))
    c.api(c.project, "Project.RefreshLUTList")
    tl = c.timeline()
    start = int(c.api(tl, "Timeline.GetStartFrame"))
    frame = (int(c.api(it, "TimelineItem.GetStart")) + int(c.api(it, "TimelineItem.GetEnd"))) // 2 - start
    before = frames.shot(c, tl, frame)
    put = c.put(graph, "Graph.SetLUT", node, lut)
    if put["status"] == "verified" or str(put.get("now", "")).replace("\\", "/").lower() == lut.lower():
        put = {"status": "verified", "now": lut}  # Resolve answers with its own kind of slash
    after = frames.shot(c, tl, frame)
    diff = frames.difference(before, after)
    picture: dict[str, Any] = {"frame": frame, "difference": diff, "changed_share": frames.changed(before, after)}
    if kind == "window" and not show_key:
        picture["where"] = frames.box_of_change(before, after)  # left, bottom, right, top (0..1, bottom = 0)
    seen = diff is not None and diff > frames.VISIBLE
    status = "unverifiable" if diff is None else "verified" if put["status"] == "verified" and seen else "mismatch"
    out = {"node": node, "lut": put, "file": str(dest), "picture": picture, "verify": status, "settings": made["facts"]}
    if status == "mismatch":
        out["next"] = ("The picture did not change: the settings may do nothing on this frame, or Resolve could not compile the DCTL "
                       "(the node shows a red mark on the Color page). Look with vision_inspect_frame; take it off with set_grade lut=''.")  # fmt: skip
    else:
        out["next"] = "Look at it with vision_inspect_frame; set_grade lut='' takes it off again."
    return out


@tool("color", write=True)
async def enhance_clips(
    a: AsyncCtx,
    op: Literal["stabilize", "smart_reframe", "magic_mask", "regenerate_magic_mask"],
    items: ItemRefs,
    mask_direction: Annotated[
        Literal["forward", "backward", "both"], Field(description="magic_mask: the user must first draw a stroke on the subject")
    ] = "both",
    wait_seconds: Wait = 20,
) -> dict[str, Any]:
    """Picture AI on timeline clips (Studio): stabilize, Smart Reframe, or Magic Mask. Smart Reframe needs the new timeline size first
    (reframe_timeline does all of it) and works on one clip at a time here."""

    def start(c: Ctx) -> dict[str, Any]:
        its = c.items(items)
        if op == "smart_reframe":
            need(len(its) == 1, "BAD_ARGUMENTS", "Smart Reframe takes one clip at a time here.", "Use reframe_timeline for a whole timeline.")
            job_begin(c, "smart_reframe")
            job_started(c, "smart_reframe", c.api(its[0], "TimelineItem.SmartReframe"))
            return {}
        results = []
        for it in its:
            if op == "stabilize":
                res = c.api(it, "TimelineItem.Stabilize", allow_false=True)
            elif op == "magic_mask":
                res = c.api(it, "TimelineItem.CreateMagicMask", {"forward": "F", "backward": "B", "both": "BI"}[mask_direction], allow_false=True)
            else:
                res = c.api(it, "TimelineItem.RegenerateMagicMask", allow_false=True)
            refuse_text(res)
            results.append({**(c.ref(it, "TimelineItem") or {}), "done": bool(res)})
        out: dict[str, Any] = {"op": op, "items": results}
        if op == "magic_mask" and not all(r["done"] for r in results):
            out["hint"] = "Resolve needs a stroke on the subject first: draw it by hand on the Color page, then run this again."
        return out

    out = await a.run(start, timeout=600, write=True)
    return out or await job_wait(a, "smart_reframe", wait_seconds)

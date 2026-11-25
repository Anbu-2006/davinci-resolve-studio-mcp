"""Route implementations (Fusion, effects, grade, imports, render, frames, async jobs, UI).

Every function here runs on the worker thread with ``(rt, app, ...)`` and returns a JSON-able dict.
Writes go through ``rt.invoke_sync`` (validation, allowlist, confirm tokens, backups, audit) wherever a
documented API method exists, and each operation reads its effect back.
"""

from __future__ import annotations

import base64
import json
import os
import platform
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from . import errors as E
from .serialize import object_ref, paginate, to_json

# ====================================================================================== shared helpers


def _ok(**kw: Any) -> dict[str, Any]:
    return {"ok": True, **kw}


def _obj(rt, app, handle: str) -> tuple[Any, str]:
    return rt.handles.get(handle, app)


def _need(cond: Any, code: str, msg: str, fix: str = "") -> None:
    if not cond:
        raise E.ResolveStudioError(code, msg, fix=fix)


def _resolve_support_dirs() -> dict[str, Path]:
    system = platform.system()
    home = Path.home()
    if system == "Windows":
        pd = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Blackmagic Design" / "DaVinci Resolve" / "Support"
        user = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming")) / "Blackmagic Design" / "DaVinci Resolve" / "Support"
        return {"lut": pd / "LUT", "templates": user / "Fusion" / "Templates" / "Edit"}
    if system == "Darwin":
        lib = Path("/Library/Application Support/Blackmagic Design/DaVinci Resolve")
        user = home / "Library" / "Application Support" / "Blackmagic Design" / "DaVinci Resolve"
        return {"lut": lib / "LUT", "templates": user / "Fusion" / "Templates" / "Edit"}
    return {"lut": Path("/opt/resolve/LUT"), "templates": home / ".local" / "share" / "DaVinciResolve" / "Fusion" / "Templates" / "Edit"}


NAMESPACE = "resolve-studio-mcp"

# ====================================================================================== Fusion (route C)


def comp_from(rt, app, target: dict[str, Any]) -> tuple[Any, str]:
    """target: {"item": handle, "comp_index": 1 | "comp_name": str} | {"effect": handle} | {"page": true}"""
    if target.get("effect"):
        fx, _ = _obj(rt, app, target["effect"])
        comp = fx.GetFusionComp()
        _need(comp, E.NOT_FOUND, "This effect has no Fusion composition (only Fusion effects expose one).",
              fix=("No documented 21.x call reads or sets ResolveFX/OFX parameters on a clip-level effect. Workaround: "
                   "add the ResolveFX as a tool inside a Fusion comp (fusion_call add_tool with its ofx.* ID from "
                   "fusion_catalog) and set its inputs there."))
        return comp, f"effect {target['effect']}"
    if target.get("item"):
        item, _ = _obj(rt, app, target["item"])
        if target.get("comp_name"):
            comp = item.GetFusionCompByName(target["comp_name"])
        else:
            comp = item.GetFusionCompByIndex(int(target.get("comp_index", 1)))
        _need(comp, E.NOT_FOUND, "The timeline item has no such Fusion composition.",
              fix="Add one with call(handle=<item>, method='AddFusionComp') or import one with import_assets.")
        return comp, f"item {target['item']}"
    if target.get("page"):
        fusion = app.Fusion()
        comp = fusion.GetCurrentComp() if fusion else None
        _need(comp, E.NOT_FOUND, "No current Fusion page composition.", fix="Open the Fusion page on a clip first.")
        return comp, "fusion page"
    raise E.ResolveStudioError(E.BAD_ARGUMENTS, "target must contain 'item', 'effect' or 'page'.")


def _tools(comp: Any) -> dict[str, Any]:
    raw = comp.GetToolList(False) or {}
    out = {}
    for t in (raw.values() if isinstance(raw, dict) else raw):
        try:
            attrs = t.GetAttrs() or {}
            out[attrs.get("TOOLS_Name") or str(t)] = t
        except Exception:  # noqa: BLE001
            continue
    return out


def _tool(comp: Any, name: str) -> Any:
    tools = _tools(comp)
    _need(name in tools, E.NOT_FOUND, f"No tool named '{name}' in this composition.", fix=f"Tools: {sorted(tools)[:40]}")
    return tools[name]


def _input_value(tool: Any, input_id: str, time_: float | None = None) -> Any:
    return tool.GetInput(input_id, time_) if time_ is not None else tool.GetInput(input_id)


def _set_input(tool: Any, input_id: str, value: Any, time_: float | None = None) -> None:
    """SetInput, falling back to item syntax (tool['Translate.X'] = v / tool[id][t] = v) for dotted IDs."""
    try:
        ok = tool.SetInput(input_id, value, time_) if time_ is not None else tool.SetInput(input_id, value)
        if ok is not False:
            return
    except Exception:  # noqa: BLE001
        if "." not in input_id:
            raise
    if time_ is None:
        tool[input_id] = value
    else:
        tool[input_id][time_] = value


def fusion_op(rt, app, target: dict[str, Any], op: str, p: dict[str, Any]) -> dict[str, Any]:
    comp, where = comp_from(rt, app, target)
    project = rt.current_project_name(app)
    if op != "list_tools" and op != "get_inputs" and op != "list_inputs":
        rt.safety.check_project(project, "write")
    if op == "list_tools":
        tools = []
        for name, t in _tools(comp).items():
            attrs = t.GetAttrs() or {}
            tools.append({"name": name, "id": attrs.get("TOOLS_RegID"), "pass_through": attrs.get("TOOLB_PassThrough")})
        return _ok(where=where, tools=tools)
    if op == "add_tool":
        tool_id = p["tool_id"]
        if rt.index.fusion_tools and tool_id not in rt.index.fusion_tools:
            raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"Unknown Fusion tool id '{tool_id}'.",
                                       fix="Use fusion_catalog(query=...) to find the script ID (e.g. 'TextPlus', not 'Text+').")
        before = set(_tools(comp))
        comp.Lock()
        try:
            tool = comp.AddTool(tool_id, -32768, -32768) if p.get("x") is None else comp.AddTool(tool_id, p.get("x"), p.get("y", 0))
            if tool and p.get("name"):
                tool.SetAttrs({"TOOLS_Name": p["name"]})
        finally:
            comp.Unlock()
        after = _tools(comp)
        added = sorted(set(after) - before)
        _need(tool and added, E.VERIFY_FAILED, f"AddTool('{tool_id}') did not add a tool.")
        return _ok(where=where, added=added, verify={"status": "verified", "tools_after": len(after)})
    if op == "delete_tool":
        tool = _tool(comp, p["name"])
        payload = {"fusion_delete": p["name"], "where": where}
        rt.safety.require_confirmation(payload, p.get("confirm_token"), {"action": "delete Fusion tool", "tool": p["name"],
                                                                         "where": where})
        tool.Delete()
        ok = p["name"] not in _tools(comp)
        return _ok(deleted=p["name"], verify={"status": "verified" if ok else "silent_failure"})
    if op == "set_inputs":
        tool = _tool(comp, p["tool"])
        t = p.get("time")
        results = {}
        from .runtime import values_match  # local import to avoid a cycle
        # Value writes are made OUTSIDE comp.Lock(): community tests show values written under Lock() read back
        # correctly but may not reach the render (see quirk fusion-lock-render).
        for inp, value in (p.get("inputs") or {}).items():
            before = _input_value(tool, inp, t)
            _set_input(tool, inp, value, t)
            after = _input_value(tool, inp, t)
            status = "verified" if values_match(value, after) else (
                "silent_failure" if values_match(before, after) else "mismatch")
            results[inp] = {"status": status, "after": _jsonable(after)}
            if status != "verified":
                results[inp]["hint"] = ("Fusion ignores wrong types and misspelled IDs silently: check the input ID and "
                                        "type with fusion_call(op='list_inputs') (combo = 0-based index, point = [x, y], "
                                        "colour = one input per channel e.g. TopLeftRed).")
        bad = [k for k, v in results.items() if v["status"] != "verified"]
        return _ok(where=where, tool=p["tool"], verify=results, all_verified=not bad,
                   next="export_frame(handle=<item>) to confirm the change renders.")
    if op in ("get_inputs", "list_inputs"):
        tool = _tool(comp, p["tool"])
        if op == "get_inputs" and p.get("ids"):
            return _ok(tool=p["tool"], values={i: _jsonable(_input_value(tool, i, p.get("time"))) for i in p["ids"]})
        inputs = []
        raw = tool.GetInputList() or {}
        for inp in (raw.values() if isinstance(raw, dict) else raw):
            a = inp.GetAttrs() or {}
            inputs.append({"id": a.get("INPS_ID"), "name": a.get("INPS_Name"), "type": a.get("INPS_DataType")})
        return _ok(tool=p["tool"], **paginate(inputs, p.get("limit", 200), p.get("cursor", 0)))
    if op == "connect":
        dst = _tool(comp, p["target_tool"])
        src = _tool(comp, p["source_tool"]) if p.get("source_tool") else None
        ok = dst.ConnectInput(p["input"], src)
        readback = None
        try:  # Input.GetConnectedOutput() -> Output; its tool is the connected source
            out = getattr(dst, p["input"]).GetConnectedOutput()
            readback = (out.GetTool().GetAttrs() or {}).get("TOOLS_Name") if out else None
        except Exception:  # noqa: BLE001
            readback = "unverifiable"
        expected = p.get("source_tool")
        status = "unverifiable" if readback == "unverifiable" else ("verified" if readback == expected else "mismatch")
        return _ok(connected=bool(ok), input=p["input"], source=expected,
                   verify={"status": status, "connected_to": readback})
    if op == "set_text":
        tools = _tools(comp)
        name = p.get("tool") or next((n for n, t in tools.items() if (t.GetAttrs() or {}).get("TOOLS_RegID") == "TextPlus"), None)
        _need(name, E.NOT_FOUND, "No Text+ tool in this composition.", fix="fusion_call(op='add_tool', tool_id='TextPlus')")
        return fusion_op(rt, app, target, "set_inputs", {"tool": name, "inputs": {p.get("input", "StyledText"): p["text"]}})
    if op == "add_keyframes":
        tool = _tool(comp, p["tool"])
        inp = p["input"]
        modifier = p.get("modifier", "BezierSpline")  # PolyPath for point/position inputs
        # Documented convention: attach a spline/path modifier first, then set values at frames.
        if not tool.AddModifier(inp, modifier):
            try:
                tool[inp] = comp.PolyPath() if modifier == "PolyPath" else comp.BezierSpline()
            except Exception:  # noqa: BLE001
                pass
        for frame, value in sorted(((float(k), v) for k, v in (p.get("keys") or {}).items())):
            _set_input(tool, inp, value, frame)
        from .runtime import values_match
        check = {}
        for k, v in (p.get("keys") or {}).items():
            got = _input_value(tool, inp, float(k))
            check[str(k)] = {"after": _jsonable(got), "status": "verified" if values_match(v, got) else "mismatch"}
        return _ok(tool=p["tool"], input=inp, readback=check,
                   note="A new spline also keeps a key at the current frame; key interpolation type cannot be set by script.")
    if op == "set_attrs":
        tool = _tool(comp, p["tool"])
        tool.SetAttrs(p.get("attrs") or {})
        return _ok(tool=p["tool"], attrs=_jsonable({k: (tool.GetAttrs() or {}).get(k) for k in (p.get("attrs") or {})}))
    raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"Unknown fusion op '{op}'.",
                               fix="ops: list_tools, add_tool, delete_tool, set_inputs, get_inputs, list_inputs, connect, "
                                   "set_text, add_keyframes, set_attrs")


def _jsonable(v: Any) -> Any:
    if isinstance(v, (str, int, float, bool, type(None))):
        return v
    if isinstance(v, dict):
        return {str(k): _jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    return str(v)


def fusion_catalog(rt, app, query: str | None, tool_id: str | None, limit: int, cursor: int) -> dict[str, Any]:
    tools = rt.index.fusion_tools
    if tool_id:
        t = tools.get(tool_id)
        _need(t, E.NOT_FOUND, f"Unknown Fusion tool '{tool_id}'.", fix="Search with fusion_catalog(query=...).")
        return _ok(id=tool_id, **t)
    items = []
    for tid, t in tools.items():
        if query:
            q = query.lower()
            if q not in tid.lower() and q not in t["name"].lower() and q not in (t.get("category") or "").lower() \
                    and q not in t.get("summary", "").lower():
                continue
        items.append({"id": tid, "name": t["name"], "category": t.get("category"), "controls": len(t.get("controls", []))})
    if not tools and app is not None:  # no documentation index: fall back to the live registry
        items = live_fusion_registry(app)
    return _ok(source="Fusion Tool Reference (local)" if tools else "live registry", **paginate(items, limit, cursor))


def live_fusion_registry(app: Any) -> list[dict[str, Any]]:
    fusion = app.Fusion()
    out = []
    try:
        regs = fusion.GetRegList(getattr(fusion, "CT_Tool", 2)) or {}
        for r in (regs.values() if isinstance(regs, dict) else regs):
            a = r.GetAttrs() or {}
            out.append({"id": a.get("REGS_ID"), "name": a.get("REGS_Name"), "category": a.get("REGS_Category")})
    except Exception:  # noqa: BLE001
        pass
    return out

# ====================================================================================== effects (route D)


def effects_op(rt, app, action: str, p: dict[str, Any]) -> dict[str, Any]:
    if action == "list":
        media = p.get("media", "video")
        effects = app.GetEffectsList(media) or []
        rt.index.effects[media] = [dict(e) for e in effects]
        if p.get("query"):
            q = p["query"].lower()
            effects = [e for e in effects if q in str(e.get("name", "")).lower() or q in str(e.get("id", "")).lower()]
        return _ok(media=media, **paginate([dict(e) for e in effects], p.get("limit", 100), p.get("cursor", 0)))
    if action == "on_item":
        item, _ = _obj(rt, app, p["item"])
        out = {}
        for cat in p.get("categories", ["fusion", "ofx", "audio"]):
            fx = item.GetEffects(cat) or []
            out[cat] = [object_ref(f, "Effect", rt.handles, (p["item"], "GetEffects", (cat,), i)) | {"info": _jsonable(f.GetInfo())}
                        for i, f in enumerate(fx)]
        return _ok(item=p["item"], effects=out)
    if action == "add":
        item, _ = _obj(rt, app, p["item"])
        cat, eid = p["category"], p["effect_id"]
        before = len(item.GetEffects(cat) or [])
        res = rt.invoke_sync(app, p["item"], "AddEffect", [cat, eid], verify=False)
        after = item.GetEffects(cat) or []
        res["verify"] = {"status": "verified" if len(after) == before + 1 else "silent_failure",
                         "count_before": before, "count_after": len(after)}
        return res
    if action in ("params", "set_params"):
        target = {"effect": p["effect"]}
        comp, _ = comp_from(rt, app, target)
        tools = _tools(comp)
        tool = p.get("tool") or next(iter(tools), None)
        _need(tool, E.NOT_FOUND, "The effect composition has no tools.")
        if action == "params":
            return fusion_op(rt, app, target, "list_inputs", {"tool": tool, "limit": p.get("limit", 200)}) | {"tools": sorted(tools)}
        return fusion_op(rt, app, target, "set_inputs", {"tool": tool, "inputs": p.get("inputs", {}), "time": p.get("time")})
    if action == "enable":
        return rt.invoke_sync(app, p["effect"], "SetIsEnabled", [bool(p.get("enabled", True))])
    if action == "move":
        return rt.invoke_sync(app, p["effect"], "SetIndex", [int(p["index"])])
    if action == "remove":
        effects = [{"$handle": h} for h in p["effects"]]
        return rt.invoke_sync(app, p["item"], "DeleteEffects", [effects], confirm_token=p.get("confirm_token"))
    raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"Unknown effects action '{action}'.",
                               fix="actions: list, on_item, add, params, set_params, enable, move, remove")

# ====================================================================================== grade (routes A/E/F)


def _graph(rt, app, item_handle: str, layer: int | None) -> Any:
    item, _ = _obj(rt, app, item_handle)
    graph = item.GetNodeGraph(layer) if layer else item.GetNodeGraph()
    _need(graph, E.NOT_FOUND, "No node graph for this item.")
    return graph


def grade_op(rt, app, action: str, p: dict[str, Any]) -> dict[str, Any]:
    item_h = p.get("item")
    if action == "describe":
        item, kind = _obj(rt, app, item_h)
        graph = _graph(rt, app, item_h, p.get("layer"))
        n = int(graph.GetNumNodes() or 0)
        nodes = []
        for i in range(1, n + 1):
            node = {"index": i}
            for key, getter in (("label", "GetNodeLabel"), ("lut", "GetLUT"), ("color", "GetNodeColor"),
                                ("enabled", "GetNodeEnabled"), ("tools", "GetToolsInNode"), ("cache", "GetNodeCacheMode")):
                fn = getattr(graph, getter, None)
                if callable(fn):
                    try:
                        node[key] = _jsonable(fn(i))
                    except Exception:  # noqa: BLE001
                        pass
            try:
                node["cdl"] = _jsonable(item.GetCDL(i))
            except Exception:  # noqa: BLE001
                pass
            nodes.append(node)
        extra = {}
        for key, getter in (("auto_color", "GetAutoColorEnabled"), ("version", "GetCurrentVersion")):
            fn = getattr(item, getter, None)
            if callable(fn):
                try:
                    extra[key] = _jsonable(fn())
                except Exception:  # noqa: BLE001
                    pass
        return _ok(item=item_h, nodes=nodes, **extra)
    if action == "set_cdl":
        item, _ = _obj(rt, app, item_h)
        node = int(p.get("node", 1))
        cdl = {"NodeIndex": node, "Slope": _triple(p.get("slope", "1 1 1")), "Offset": _triple(p.get("offset", "0 0 0")),
               "Power": _triple(p.get("power", "1 1 1")), "Saturation": float(p.get("saturation", 1.0))}
        res = rt.invoke_sync(app, item_h, "SetCDL", [cdl], verify=False)
        try:
            after = item.GetCDL(node)
            from .runtime import values_match
            ok = all(values_match(_floats(cdl[k]), _floats(after.get(k))) for k in ("Slope", "Offset", "Power")) and \
                values_match(cdl["Saturation"], after.get("Saturation"))
            res["verify"] = {"status": "verified" if ok else "mismatch", "getter": "GetCDL", "after": _jsonable(after)}
        except Exception as exc:  # noqa: BLE001
            res["verify"] = {"status": "unverifiable", "reason": f"GetCDL failed: {exc}"[:200]}
        return res
    graph_handle = None
    if action in ("set_lut", "set_node", "apply_drx"):
        graph = _graph(rt, app, item_h, p.get("layer"))
        graph_handle = rt.handles.register(graph, "Graph", (item_h, "GetNodeGraph", (p["layer"],) if p.get("layer") else (), None))
    if action == "set_lut":
        return rt.invoke_sync(app, graph_handle, "SetLUT", [int(p.get("node", 1)), p["lut_path"]])
    if action == "set_node":
        node = int(p.get("node", 1))
        out = {"ok": True, "node": node, "changes": {}}
        for key, setter in (("label", "SetNodeLabel"), ("color", "SetNodeColor"), ("enabled", "SetNodeEnabled")):
            if key in p:
                out["changes"][key] = rt.invoke_sync(app, graph_handle, setter, [node, p[key]])
        return out
    if action == "apply_drx":
        args = [p["path"], int(p.get("grade_mode", 0)), bool(p.get("all_layers", False))]
        res = rt.invoke_sync(app, graph_handle, "ApplyGradeFromDRX", args, confirm_token=p.get("confirm_token"))
        res["readback"] = grade_op(rt, app, "describe", {"item": item_h, "layer": p.get("layer")})["nodes"]
        return res
    if action == "auto_color":
        res = rt.invoke_sync(app, item_h, "ApplyAutoColor", [])
        item, _ = _obj(rt, app, item_h)
        try:
            res["verify"] = {"status": "verified" if item.GetAutoColorEnabled() else "silent_failure",
                             "getter": "GetAutoColorEnabled"}
        except Exception as exc:  # noqa: BLE001
            res["verify"] = {"status": "unverifiable", "reason": str(exc)[:200]}
        return res
    if action == "copy_grades":
        targets = [{"$handle": h} for h in p["targets"]]
        return rt.invoke_sync(app, item_h, "CopyGrades", [targets], confirm_token=p.get("confirm_token"))
    if action == "grab_still":
        gallery = app.GetProjectManager().GetCurrentProject().GetGallery()
        album = gallery.GetCurrentStillAlbum()
        before = len(album.GetStills() or []) if album else None
        res = rt.invoke_sync(app, "timeline", "GrabStill", [], verify=False)
        after = len(album.GetStills() or []) if album else None
        res["verify"] = {"status": "verified" if before is not None and after == before + 1 else "unverifiable",
                         "stills_before": before, "stills_after": after}
        return res
    raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"Unknown grade action '{action}'.",
                               fix="actions: describe, set_cdl, set_lut, set_node, apply_drx, auto_color, copy_grades, grab_still")


def _triple(v: Any) -> str:
    if isinstance(v, (list, tuple)):
        return " ".join(str(float(x)) for x in v)
    return " ".join(str(float(x)) for x in str(v).split())


def _floats(v: Any) -> list[float]:
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return [float(x) for x in v]
    return [float(x) for x in str(v).replace(",", " ").split()]

# ====================================================================================== imports (routes A/E/F/G/H)


def import_op(rt, app, kind: str, p: dict[str, Any]) -> dict[str, Any]:
    if kind == "media":
        paths = [str(Path(x)) for x in p["paths"]]
        missing = [x for x in paths if not Path(x).exists()]
        _need(not missing, E.NOT_FOUND, f"Files not found: {missing[:5]}")
        pool, _ = _obj(rt, app, "pool")
        if p.get("folder"):
            folder, _ = _obj(rt, app, p["folder"])
            # the caller named this bin explicitly, so choosing it is part of the request (no separate confirmation)
            rt.invoke_sync(app, "pool", "SetCurrentFolder", [{"$handle": p["folder"]}], verify=False,
                           _pre_confirmed=True)
        res = rt.invoke_sync(app, "pool", "ImportMedia", [[{"FilePath": x} for x in paths]], verify=False)
        got = res.get("result") or []
        res["verify"] = {"status": "verified" if len(got) == len(paths) else "partial", "requested": len(paths), "imported": len(got)}
        return res
    if kind == "timeline":
        path = p["path"]
        _need(Path(path).exists(), E.NOT_FOUND, f"File not found: {path}")
        opts = {k: v for k, v in {"timelineName": p.get("name"), "importSourceClips": p.get("import_source_clips"),
                                   "sourceClipsPath": p.get("source_clips_path")}.items() if v is not None}
        res = rt.invoke_sync(app, "pool", "ImportTimelineFromFile", [path, opts] if opts else [path], verify=False)
        tl_ref = res.get("result")
        if isinstance(tl_ref, dict) and tl_ref.get("handle"):
            tl, _ = _obj(rt, app, tl_ref["handle"])
            counts = {t: sum(len(tl.GetItemListInTrack(t, i) or []) for i in range(1, int(tl.GetTrackCount(t) or 0) + 1))
                      for t in ("video", "audio", "subtitle")}
            res["verify"] = {"status": "verified" if sum(counts.values()) else "empty_timeline", "items": counts}
        else:
            res["verify"] = {"status": "reported_failure"}
        return res
    if kind == "subtitles":
        res = import_op(rt, app, "media", {"paths": [p["path"]], "folder": p.get("folder")})
        res["note"] = ("Imported into the Media Pool. Placing subtitle clips on a timeline through the API has crashed "
                       "Resolve 21.x builds (community report), so drag it onto a subtitle track in Resolve, or use "
                       "captions(mode='auto') to generate captions from audio.")
        return res
    if kind == "drx":
        return grade_op(rt, app, "apply_drx", p)
    if kind == "stills":
        gallery = app.GetProjectManager().GetCurrentProject().GetGallery()
        album = gallery.GetCurrentStillAlbum()
        _need(album, E.NOT_FOUND, "No current still album.")
        h = rt.handles.register(album, "GalleryStillAlbum", ("gallery", "GetCurrentStillAlbum", (), None))
        before = len(album.GetStills() or [])
        res = rt.invoke_sync(app, h, "ImportStills", [[str(x) for x in p["paths"]]], verify=False)
        after = len(album.GetStills() or [])
        res["verify"] = {"status": "verified" if after > before else "silent_failure", "before": before, "after": after}
        return res
    if kind in ("lut", "dctl"):
        src = Path(p["path"])
        _need(src.is_file(), E.NOT_FOUND, f"File not found: {src}")
        allowed = {".cube", ".3dl", ".dat", ".csp", ".ilut", ".olut", ".mga", ".m3d", ".vlt"} if kind == "lut" else {".dctl", ".dctle"}
        _need(src.suffix.lower() in allowed, E.BAD_ARGUMENTS, f"{src.suffix} is not a {kind} file ({sorted(allowed)}).")
        rt.safety.check_project(rt.current_project_name(app), "write")
        validate = getattr(app, "ValidateDCTL", None)  # Resolve.ValidateDCTL(dctlSource) -> error str | None
        if kind == "dctl" and src.suffix.lower() == ".dctl" and callable(validate) and not p.get("force"):
            err = validate(src.read_text(encoding="utf-8", errors="replace"))
            if err:  # checked before anything is copied
                raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"Resolve rejected this DCTL: {str(err)[:500]}",
                                           fix="Fix the code. One-line functions can be flagged wrongly; force=true installs anyway.")
        # SetLUT only resolves files under the master LUT folder (or configured LUT paths), not user folders.
        dest_dir = _resolve_support_dirs()["lut"] / NAMESPACE
        dest = dest_dir / src.name
        _need(p.get("overwrite") or not dest.exists(), E.BAD_ARGUMENTS, f"{dest} already exists.",
              fix="Rename the file, or pass overwrite=true to replace it.")
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
        except PermissionError as exc:
            raise E.ResolveStudioError(E.PATH_NOT_ALLOWED, f"Cannot write to the master LUT folder {dest_dir}.",
                                       fix=("Copy the file there once by hand (needs admin rights on some systems), or "
                                            "add its folder as a LUT path in Resolve's preferences.")) from exc
        project = app.GetProjectManager().GetCurrentProject()
        refreshed = bool(project.RefreshLUTList()) if project else False
        rel = f"{NAMESPACE}/{src.name}"
        rt.safety.audit({"tool": "import_assets", "kind": kind, "dest": str(dest)})
        return _ok(installed=str(dest), lut_path_for_set_lut=rel, refreshed=refreshed,
                   verify={"status": "verified" if dest.is_file() else "silent_failure"},
                   next="grade(action='set_lut', item=..., lut_path='%s')" % rel)
    if kind == "fusion_macro":
        src = Path(p["path"])
        _need(src.is_file() and src.suffix.lower() == ".setting", E.BAD_ARGUMENTS, "Expected an existing .setting file.")
        category = p.get("category", "Titles")
        _need(category in ("Titles", "Transitions", "Generators", "Effects"), E.BAD_ARGUMENTS,
              "category must be Titles, Transitions, Generators or Effects.")
        dest_dir = _resolve_support_dirs()["templates"] / category / NAMESPACE
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src.name
        _need(p.get("overwrite") or not dest.exists(), E.BAD_ARGUMENTS, f"{dest} already exists.",
              fix="Rename the file, or pass overwrite=true to replace it.")
        shutil.copy2(src, dest)
        rt.safety.audit({"tool": "import_assets", "kind": kind, "dest": str(dest)})
        return _ok(installed=str(dest), verify={"status": "verified" if dest.is_file() else "silent_failure"},
                   note="New templates appear in the Effects Library after Resolve rescans (restart Resolve if missing). "
                        f"Insert with titles(...) or call(handle='timeline', method='InsertFusionTitleIntoTimeline', args=['{src.stem}']).")
    if kind == "fusion_comp":
        item, _ = _obj(rt, app, p["item"])
        before = int(item.GetFusionCompCount() or 0)
        res = rt.invoke_sync(app, p["item"], "ImportFusionComp", [str(p["path"])], verify=False)
        after = int(item.GetFusionCompCount() or 0)
        res["verify"] = {"status": "verified" if after == before + 1 else "silent_failure", "before": before, "after": after}
        return res
    raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"Unknown import kind '{kind}'.",
                               fix="kinds: media, timeline, subtitles, drx, stills, lut, dctl, fusion_macro, fusion_comp")

# ====================================================================================== render (route A + verification)


def render_prepare(rt, app, p: dict[str, Any]) -> dict[str, Any]:
    target = Path(p.get("target_dir") or rt.config.subdir("renders"))
    rt.safety.check_write_path(target)
    target.mkdir(parents=True, exist_ok=True)
    steps = []
    if p.get("preset"):
        steps.append(rt.invoke_sync(app, "project", "LoadRenderPreset", [p["preset"]], verify=False))
    if p.get("format") and p.get("codec"):
        steps.append(rt.invoke_sync(app, "project", "SetCurrentRenderFormatAndCodec", [p["format"], p["codec"]], verify=False))
    settings: dict[str, Any] = {"TargetDir": str(target)}
    if p.get("name"):
        settings["CustomName"] = p["name"]
    if p.get("mark_in") is not None and p.get("mark_out") is not None:
        settings.update({"SelectAllFrames": False, "MarkIn": int(p["mark_in"]), "MarkOut": int(p["mark_out"])})
    settings.update(p.get("settings") or {})
    steps.append(rt.invoke_sync(app, "project", "SetRenderSettings", [settings], verify=False))
    job = rt.invoke_sync(app, "project", "AddRenderJob", [], verify=False)
    job_id = job.get("result")
    _need(job_id, E.CALL_FAILED, "AddRenderJob returned no job id.", fix="Check format/codec with render settings first.")
    project = app.GetProjectManager().GetCurrentProject()
    info = next((j for j in (project.GetRenderJobList() or []) if j.get("JobId") == job_id), None)
    return _ok(job_id=job_id, job=_jsonable(info), steps=[s.get("call") for s in steps],
               verify={"status": "verified" if info else "silent_failure"})


def render_job_status(app: Any, job_id: str) -> dict[str, Any]:
    project = app.GetProjectManager().GetCurrentProject()
    status = project.GetRenderJobStatus(job_id) or {}
    info = next((j for j in (project.GetRenderJobList() or []) if j.get("JobId") == job_id), None)
    return {"status": _jsonable(status), "job": _jsonable(info), "rendering": bool(project.IsRenderingInProgress())}


def verify_render_file(job: dict[str, Any] | None, expected_frames: int | None) -> dict[str, Any]:
    if not job:
        return {"status": "unverifiable", "reason": "job info missing"}
    path = Path(job.get("TargetDir", "")) / str(job.get("OutputFilename", ""))
    out: dict[str, Any] = {"path": str(path), "exists": path.is_file()}
    if not path.is_file():
        out["status"] = "missing"
        return out
    out["bytes"] = path.stat().st_size
    probe = ffprobe(path)
    out["probe"] = probe
    if expected_frames and probe.get("video_frames"):
        out["frames_match"] = abs(int(probe["video_frames"]) - int(expected_frames)) <= 1
    out["status"] = "verified" if out["bytes"] > 0 and out.get("frames_match", True) else "suspicious"
    return out


def ffprobe(path: Path) -> dict[str, Any]:
    exe = shutil.which("ffprobe")
    if not exe:
        return {"available": False}
    try:
        res = subprocess.run([exe, "-v", "error", "-count_frames", "-show_entries",
                              "format=duration:stream=codec_type,codec_name,width,height,nb_read_frames",
                              "-of", "json", str(path)], capture_output=True, text=True, timeout=120)
        data = json.loads(res.stdout or "{}")
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        return {"available": True, "error": str(exc)[:200]}
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    return {"available": True, "duration_s": float(data.get("format", {}).get("duration", 0) or 0),
            "video_codec": video.get("codec_name"), "width": video.get("width"), "height": video.get("height"),
            "video_frames": int(video["nb_read_frames"]) if str(video.get("nb_read_frames", "")).isdigit() else None,
            "streams": [s.get("codec_type") for s in streams]}

# ====================================================================================== frames (vision checks)


def export_frame_op(rt, app, p: dict[str, Any]) -> dict[str, Any]:
    handle = p.get("handle", "timeline")
    obj, kind = _obj(rt, app, handle)
    fmt = p.get("format", "png").lower()
    _need(fmt in ("png", "jpg"), E.BAD_ARGUMENTS, "format must be png or jpg.")
    out_dir = rt.config.subdir("frames")
    path = out_dir / f"{kind.lower()}_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}.{fmt}"
    rt.safety.check_write_path(path)
    if p.get("thumbnails"):
        frames = [int(f) if not isinstance(f, dict) else f for f in p["thumbnails"]]
        opts = {"outputType": "file", "filePath": str(path), "maxDimension": int(p.get("max_dimension", 1600))}
        res = obj.ExportThumbnails(frames, opts)
    elif kind == "PhotoAlbumItem":
        res = obj.ExportFrame({"outputType": "file", "filePath": str(path), "maxDimension": int(p.get("max_dimension", 1280))})
    else:
        opts = {"outputType": "file", "filePath": str(path), "maxDimension": int(p.get("max_dimension", 1280))}
        res = obj.ExportFrame(int(p.get("frame", 0)), opts)
    res = res or {}
    if not res.get("success") or not path.is_file():
        raise E.ResolveStudioError(E.CALL_FAILED, f"Frame export failed: {res.get('error') or 'no file written'}",
                                   fix="Check the frame offset (0-based from the start of the timeline/item).")
    return _ok(path=str(path), width=res.get("width"), height=res.get("height"), bytes=path.stat().st_size,
               _image_path=str(path))

# ====================================================================================== project backup


def backup_op(rt, app, action: str, p: dict[str, Any]) -> dict[str, Any]:
    folder = rt.config.subdir("backups")
    if action == "create":
        return _ok(**rt.backup_project(app, p.get("reason", "manual")))
    if action == "list":
        files = sorted(folder.glob("*.drp"), key=lambda f: f.stat().st_mtime, reverse=True)
        return _ok(folder=str(folder), backups=[{"file": f.name, "bytes": f.stat().st_size,
                                                  "modified": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(f.stat().st_mtime))}
                                                 for f in files[:100]])
    if action == "restore":
        path = folder / str(p.get("file") or "")
        _need(path.resolve().parent == folder.resolve(), E.PATH_NOT_ALLOWED, "Backups are restored by file name only.",
              fix="Use a name from project_backup(action='list').")
        _need(path.is_file(), E.NOT_FOUND, f"No backup named {p['file']}.")
        name = p.get("name") or f"{path.stem}_restored"
        res = rt.invoke_sync(app, "pm", "ImportProject", [str(path), name], confirm_token=p.get("confirm_token"))
        res["note"] = f"Imported as a NEW project '{name}'; the original project is untouched. Open it in Resolve to use it."
        return res
    raise E.ResolveStudioError(E.BAD_ARGUMENTS, f"Unknown backup action '{action}'.", fix="actions: create, list, restore")

# ====================================================================================== async jobs (21.1.1 non-blocking ops)

ASYNC_KINDS = {
    "transcribe": ("TranscribeAudio", "GetTranscribeAudioStatus"),
    "scene_cuts": ("DetectSceneCuts", "GetDetectSceneCutsStatus"),
    "smart_reframe": ("SmartReframe", "GetSmartReframeStatus"),
    "subtitles": ("CreateSubtitlesFromAudio", "GetCreateSubtitlesFromAudioStatus"),
    "slate": ("AnalyzeForSlate", "GetAnalyzeForSlateStatus"),
}


def job_status(rt, app, job_id: str) -> dict[str, Any]:
    job = rt.jobs.get(job_id)
    _need(job, E.NOT_FOUND, f"Unknown job '{job_id}'.")
    project = app.GetProjectManager().GetCurrentProject()
    getter = job.get("status_getter")
    status = _jsonable(getattr(project, getter)()) if getter else None
    job["last_status"] = status
    # JobStatus text is localised to Resolve's UI language: decide on CompletionPercentage / Error instead.
    done, failed = (True, False) if not getter else (False, False)
    if isinstance(status, dict):
        pct = status.get("CompletionPercentage")
        err = status.get("Error") or status.get("error")
        failed = bool(err)
        try:
            done = failed or (pct is not None and float(pct) >= 100)
        except (TypeError, ValueError):
            done = failed
    job["done"] = done
    return _ok(job_id=job_id, kind=job["kind"], status=status, done=done, failed=failed,
               elapsed_s=round(time.time() - job["started"], 1),
               note=("Resolve's status getters take no job id: they report the LATEST job of this kind, so run one "
                     "job per kind at a time."),
               next=job.get("after") if done and not failed else None)

# ====================================================================================== UI routes (opt-in, J/K)


def _foreground_is_resolve() -> bool:
    if platform.system() != "Windows":
        return False
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return False
        return Path(buf.value).name.lower() == "resolve.exe"
    finally:
        kernel32.CloseHandle(handle)


_VK = {**{chr(c): c for c in range(0x30, 0x3A)}, **{chr(c): c for c in range(0x41, 0x5B)},
       **{f"F{i}": 0x6F + i for i in range(1, 13)}, "SPACE": 0x20, "TAB": 0x09, "ESC": 0x1B, "ENTER": 0x0D,
       "LEFT": 0x25, "UP": 0x26, "RIGHT": 0x27, "DOWN": 0x28, "HOME": 0x24, "END": 0x23, "DELETE": 0x2E,
       "BACKSPACE": 0x08, "PAGEUP": 0x21, "PAGEDOWN": 0x22, ",": 0xBC, ".": 0xBE, "/": 0xBF, ";": 0xBA,
       "'": 0xDE, "[": 0xDB, "]": 0xDD, "-": 0xBD, "=": 0xBB, "`": 0xC0, "\\": 0xDC}
_MODS = {"CTRL": 0x11, "CONTROL": 0x11, "SHIFT": 0x10, "ALT": 0x12, "OPT": 0x12, "CMD": 0x11}


def parse_shortcut(combo: str) -> tuple[list[int], int]:
    parts = [x.strip().upper() for x in combo.replace("+", " + ").split("+") if x.strip()]
    _need(parts, E.BAD_ARGUMENTS, "Empty shortcut.")
    *mods, key = parts
    _need(all(m in _MODS for m in mods), E.BAD_ARGUMENTS, f"Unknown modifier in '{combo}'.")
    _need(key in _VK, E.BAD_ARGUMENTS, f"Unsupported key '{key}' in '{combo}'.")
    return [_MODS[m] for m in mods], _VK[key]


def send_shortcut(combo: str) -> None:
    """Press one shortcut (modifiers + one key). Never types text."""
    import ctypes
    mods, key = parse_shortcut(combo)
    user32 = ctypes.windll.user32
    for vk in mods:
        user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(key, 0, 0, 0)
    user32.keybd_event(key, 0, 2, 0)
    for vk in reversed(mods):
        user32.keybd_event(vk, 0, 2, 0)


def keyboard_catalog(rt, app) -> list[dict[str, Any]]:
    if rt.index.keyboard_catalog:
        return rt.index.keyboard_catalog
    preset = app.GetCurrentKeyboardPreset()
    path = Path(tempfile.gettempdir()) / f"rsmcp_keyboard_{uuid.uuid4().hex[:8]}"
    ok = app.ExportKeyboardPreset(preset, str(path))
    candidates = [path] + sorted(path.parent.glob(path.name + "*"))
    file = next((c for c in candidates if c.is_file()), None)
    if not ok or file is None:
        raise E.ResolveStudioError(E.CALL_FAILED, "ExportKeyboardPreset did not produce a file.",
                                   fix="Resolve 21.1+ Studio is required for keyboard preset export.")
    entries = parse_keyboard_export(file.read_text(encoding="utf-8", errors="replace"))
    try:
        file.unlink()
    except OSError:
        pass
    rt.index.keyboard_catalog = entries
    return entries


def parse_keyboard_export(text: str) -> list[dict[str, Any]]:
    """Best-effort parser: XML elements with command/shortcut attributes, or 'command<TAB>shortcut' lines."""
    entries: list[dict[str, Any]] = []
    stripped = text.lstrip()
    if stripped.startswith("<"):
        import xml.etree.ElementTree as ET
        try:
            root = ET.fromstring(stripped)
        except ET.ParseError:
            root = None
        if root is not None:
            for el in root.iter():
                a = {k.lower(): v for k, v in el.attrib.items()}
                cmd = a.get("command") or a.get("action") or a.get("name") or a.get("id")
                key = a.get("shortcut") or a.get("key") or a.get("keys") or a.get("sequence")
                if cmd and key:
                    entries.append({"command": cmd, "shortcut": key, "page": a.get("page") or a.get("context")})
            return entries
    for line in text.splitlines():
        if "\t" in line:
            parts = [x.strip() for x in line.split("\t") if x.strip()]
            if len(parts) >= 2:
                entries.append({"command": parts[0], "shortcut": parts[-1], "page": parts[1] if len(parts) > 2 else None})
    return entries


def uia_tree(depth: int = 3, limit: int = 300) -> dict[str, Any]:
    try:
        from pywinauto import Desktop  # type: ignore[import-not-found]
    except ImportError as exc:
        raise E.ResolveStudioError(E.FEATURE_DISABLED, "pywinauto is not installed.",
                                   fix="Install the optional extra: pip install 'resolve-studio-mcp[ui]'.") from exc
    wins = [w for w in Desktop(backend="uia").windows() if "DaVinci Resolve" in (w.window_text() or "")]
    _need(wins, E.NOT_FOUND, "No DaVinci Resolve window found.")
    out: list[dict[str, Any]] = []

    def walk(el, d):
        if len(out) >= limit or d > depth:
            return
        info = el.element_info
        out.append({"depth": d, "name": info.name, "type": info.control_type, "automation_id": info.automation_id})
        for child in el.children():
            walk(child, d + 1)

    walk(wins[0], 0)
    return _ok(window=wins[0].window_text(), elements=out, truncated=len(out) >= limit)


def encode_image(path: str) -> tuple[bytes, str]:
    data = Path(path).read_bytes()
    return data, ("png" if path.lower().endswith(".png") else "jpeg")


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


__all__ = ["fusion_op", "fusion_catalog", "effects_op", "grade_op", "import_op", "render_prepare", "render_job_status",
           "verify_render_file", "export_frame_op", "backup_op", "job_status", "ASYNC_KINDS", "keyboard_catalog",
           "parse_keyboard_export", "uia_tree", "send_shortcut", "parse_shortcut", "_foreground_is_resolve", "to_json"]

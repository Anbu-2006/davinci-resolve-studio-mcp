"""C2 to C4: ask the running Resolve. Reads only; the project must be MCP_TEST.

dir() of real objects against the API file, the lists (effects, formats, presets, ...) and the settings with their values now.
"""

from __future__ import annotations

from typing import Any

from .base import entry


def names_of(obj: Any) -> list[str]:
    """dir() only. Never hasattr: the bridge answers yes to every name."""
    return sorted(n for n in dir(obj) if not n.startswith("_"))


def ask(fn: Any, *args: Any) -> Any:
    try:
        return fn(*args)
    except Exception as exc:  # noqa: BLE001 - a list that does not answer is a fact, too
        return {"error": f"{type(exc).__name__}: {exc}"[:200]}


def collect(app: Any, project_name: str, has: Any) -> dict[str, Any]:
    """Everything that can be read. has('Class', 'Method') comes from the API file."""
    pm = app.GetProjectManager()
    p = pm.GetCurrentProject()
    if p is None or p.GetName() != project_name:
        raise SystemExit(f"Open the project {project_name} first.")
    pool, gallery = p.GetMediaPool(), p.GetGallery()
    root = pool.GetRootFolder()
    tl = p.GetCurrentTimeline()
    items = (tl.GetItemListInTrack("video", 1) or []) if tl else []
    clips, todo = list(root.GetClipList() or []), list(root.GetSubFolderList() or [])
    while todo and not clips:
        folder = todo.pop(0)
        clips, todo = list(folder.GetClipList() or []), todo + list(folder.GetSubFolderList() or [])
    objects = {
        "Resolve": app,
        "ProjectManager": pm,
        "Project": p,
        "MediaStorage": app.GetMediaStorage(),
        "MediaPool": pool,
        "Folder": root,
        "Gallery": gallery,
        "GalleryStillAlbum": gallery.GetCurrentStillAlbum() if gallery else None,
        "MediaPoolItem": clips[0] if clips else None,
        "Timeline": tl,
        "TimelineItem": items[0] if items else None,
        "Graph": items[0].GetNodeGraph() if items else None,
    }
    data: dict[str, Any] = {"version": app.GetVersionString(), "dir": {k: names_of(o) for k, o in objects.items() if o is not None}}
    wanted = {
        "effects_video": ("Resolve", "GetEffectsList", app, ("video",)),
        "effects_audio": ("Resolve", "GetEffectsList", app, ("audio",)),
        "effects_photo": ("Resolve", "GetEffectsList", app, ("photo",)),
        "render_formats": ("Project", "GetRenderFormats", p, ()),
        "audio_render_formats": ("Project", "GetAudioRenderFormats", p, ()),
        "render_presets": ("Project", "GetRenderPresetList", p, ()),
        "quick_export": ("Project", "GetQuickExportRenderPresets", p, ()),
        "photo_quick_export": ("Project", "GetPhotoQuickExportRenderPresets", p, ()),
        "fairlight_presets": ("Resolve", "GetFairlightPresets", app, ()),
        "keyboard_presets": ("Resolve", "GetKeyboardPresetList", app, ()),
        "layout_presets": ("Resolve", "GetLayoutPresetList", app, ()),
        "burn_in_presets": ("Resolve", "GetBurnInPresetList", app, ()),
        "preference_presets": ("Resolve", "GetUserPreferencesPresetList", app, ()),
        "project_setting_presets": ("Project", "GetProjectSettingsPresetList", p, ()),
        "extras": ("Resolve", "GetExtrasPackages", app, ()),
        "project_settings": ("Project", "GetSettings", p, ()),
    }
    if tl is not None:
        wanted["timeline_settings"] = ("Timeline", "GetSettings", tl, ())
        wanted["normalize_modes"] = ("Timeline", "GetNormalizeAudioModes", tl, ())
    if items:
        wanted["item_properties"] = ("TimelineItem", "GetProperties", items[0], ())
    if clips:
        wanted["clip_properties"] = ("MediaPoolItem", "GetClipProperty", clips[0], ())
    data["lists"] = {}
    for label, (cls, method, obj, args) in wanted.items():
        data["lists"][label] = ask(getattr(obj, method), *args) if has(cls, method) else {"error": "not in the API file"}
    formats = data["lists"].get("render_formats") or {}
    data["lists"]["render_codecs"] = {k: ask(p.GetRenderCodecs, v) for k, v in formats.items()} if "error" not in formats else {}
    audio = data["lists"].get("audio_render_formats") or {}
    data["lists"]["audio_render_codecs"] = (
        {k: ask(p.GetAudioRenderCodecs, v) for k, v in audio.items()} if isinstance(audio, dict) and "error" not in audio else {}
    )
    return data


def compare(data: dict[str, Any], index: Any) -> dict[str, dict[str, list[str]]]:
    """Per class: in the API file but not on the object, and the other way round."""
    out = {}
    for cls, seen in data["dir"].items():
        known = {m["name"] for m in index.classes.get(cls, {}).get("methods", [])}
        constants = set(index.classes.get(cls, {}).get("constants", []))
        out[cls] = {"only_in_file": sorted(known - set(seen)), "only_on_object": sorted(set(seen) - known - constants)}
    return out


def good(x: Any) -> bool:
    return bool(x) and not (isinstance(x, dict) and "error" in x)


def entries(data: dict[str, Any]) -> list[dict[str, Any]]:
    lists, out = data["lists"], []
    seen = {"documented": True, "discovered_live": True, "live_result": "untested", "tested_build": data["version"]}

    def add(kind: str, name: str, executor: str, template: str, source: str, **kw: Any) -> None:
        route = {"tier": 1, "via": "api", "executor": executor, "call_template": template, "risk": "additive", "verifier": "read back"}
        out.append(entry(kind, name, routes=[route], status=dict(seen), provenance={"source": source}, **kw))

    for media in ("video", "audio", "photo"):
        for e in lists[f"effects_{media}"] if good(lists.get(f"effects_{media}")) else []:
            name = f"{media}/{e.get('category', '')}/{e.get('id', '')}"
            call = f"clip_effects action=add category={e.get('category', '')} effect={e.get('id', '')}"
            page = {"video": ["edit"], "audio": ["fairlight"], "photo": ["photo"]}[media]
            add("effect", name, "clip_effects" if media == "video" else "call", call, f"GetEffectsList({media})", label=e.get("name", ""), page=page)
    for group, codecs in (("render_formats", "render_codecs"), ("audio_render_formats", "audio_render_codecs")):
        kind_name = "audio/" if group.startswith("audio") else ""
        for name, extension in (lists[group] if good(lists.get(group)) else {}).items():
            add("render_format", f"{kind_name}{extension}", "set_render", f"set_render format={extension}", group, label=name, page=["deliver"])
            for label, codec in (lists[codecs].get(name) if good(lists[codecs].get(name)) else {}).items():
                call = f"set_render format={extension} codec={codec}"
                add("render_codec", f"{kind_name}{extension}/{codec}", "set_render", call, codecs, label=label, page=["deliver"])
    presets = {
        "render_presets": ("render", "set_render preset="),
        "quick_export": ("quick_export", "render_timeline quick_export="),
        "photo_quick_export": ("photo_quick_export", "render_photos preset="),
        "fairlight_presets": ("fairlight", "edit_audio action=apply_preset preset="),
        "keyboard_presets": ("keyboard", "presets kind=keyboard action=load name="),
        "layout_presets": ("layout", "presets kind=layout action=load name="),
        "burn_in_presets": ("burn_in", "presets kind=burn_in action=export name="),
        "preference_presets": ("preferences", "presets kind=preferences action=load name="),
        "project_setting_presets": ("project_settings", "presets kind=project_settings action=load name="),
    }
    for group, (kind, call) in presets.items():
        for x in lists[group] if good(lists.get(group)) else []:
            name = x.get("Name") or x.get("name") or str(x) if isinstance(x, dict) else str(x)
            add("preset", f"{kind}/{name}", call.split()[0], call + name, group, label=name)
    settings = {
        "project_settings": ("Project", "set_project_settings settings={%s: ...}"),
        "timeline_settings": ("Timeline", "manage_timeline action=set_settings settings={%s: ...}"),
        "clip_properties": ("MediaPoolItem", "set_clip properties={%s: ...}"),
        "item_properties": ("TimelineItem", "set_item properties={%s: ...}"),
    }
    for group, (cls, call) in settings.items():
        for key, value in (lists[group] if good(lists.get(group)) else {}).items():
            params = [{"name": key, "type": type(value).__name__, "default": str(value)[:120]}]
            add("setting_key", f"{cls}:{key}", call.split()[0], call % key, group, label=key, params=params)
    return out

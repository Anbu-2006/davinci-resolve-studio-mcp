"""Phase 2 of 0.4.1: how each feature of docs/FEATURE_CATALOG.md can be driven. The best route, a fallback, the exact tool or file, and
what is still unknown. Order of preference: api > file > fusion > inside (a script in Resolve's menu) > outside (another program) > keys
> ui (mouse, v0.5.0) > person. 'info' = the chapter explains, there is nothing to drive.

    python tools/catalog/routes.py      # writes src/resolve_studio_mcp/data/feature_routes.json and docs/HOW_FEATURES_WORK.md

Phase 2 experiments (live, 2026-12-05, Resolve Studio 21.2.0.6, scratch timeline RSMCP_p2 probe) are in EXPERIMENTS; their files are in
.inventory/v41 (not in git). Phase 3 tests every row and writes the status with proof into data/coverage.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

# id | route | tool or call | fallback | still unknown
ROUTES = """
project.manager | api | project_manager, project_backup, list_projects | - | -
project.settings | api | set_project_settings, get_project_settings | presets kind=project_settings | keys that Resolve refuses silently (read back shows them)
project.timeline_settings | api | manage_timeline action=set_settings | - | -
project.preferences | api | presets kind=preferences (load a saved preset) | person | single preference keys have no setter (only presets)
project.presets | api | presets kind=project_settings | - | -
project.layout_presets | api | presets kind=layout | - | -
project.keyboard | api | presets kind=keyboard (export, import, list); keyboard_command | - | -
project.menus | ui | menu (Windows UI Automation, foreground) | keyboard_command | menus without a key need the window in front
project.camera_raw | api | set_clip (clip properties), set_project_settings | person | which raw keys answer per camera
project.performance | api | set_project_settings (cache, proxy keys); manage_media | - | generating optimized media has no API
project.color_management | api | set_project_settings (color science keys) | - | -
project.hdr | api | set_project_settings | person | HDR analysis has no API
project.sizing | api | set_project_settings, set_item (zoom, position, crop) | - | -
project.burn_in | api | presets kind=burn_in (export, load) | person | a new burn-in preset cannot be made by script
project.live | person | - | - | needs a live camera feed
project.stereo | api | sync_clips (join left and right) | person | -
project.variables | api | insert_element (titles with %variables) | - | -
project.control_panels | person | - | - | hardware
project.cloud | api | cloud_projects | person | needs a Blackmagic Cloud account
project.collab | person | - | - | needs a project server
project.workflow_integration | api | call, api_describe | - | -
project.extras | api | extras_packages | - | a download (asks the user)
project.dctl | api | luts (ValidateDCTL, EncryptDCTL), file_apply | - | -
project.tcp | person | - | - | hardware control
media.import | api | import_media, browse_storage | - | -
media.pool | api | manage_media, list_media, gather_clips | - | smart and power bins have no API
media.metadata | api | set_clip, get_clip | - | -
media.inspector | api | set_clip | - | -
media.sync | api | sync_clips | - | -
media.attributes | api | set_clip (properties), set_item | person | rotation flags of phone clips (rich42: checked in Phase 4)
media.conform | api | interchange | - | -
media.scene_detect | api | analyze_timeline (DetectSceneCuts) | outside: analyze | -
media.tape | person | - | - | hardware
media.transcribe | api | analyze_media (TranscribeAudio), set_clip (SetTranscription) | outside: analyze (faster-whisper) | Tamil quality (Phase 4)
media.ai_analysis | api | analyze_media | - | needs the AI Extras packages
media.clone | api | clone_media | - | -
media.multicam_clip | api | sync_clips (CreateMulticamClip) | - | -
photo.page | api | get_photos, manage_photos, set_photo, render_photos | - | -
photo.effects | api | clip_effects (photo items) | - | -
cut.page | api | timeline_edit, append_clips (same timeline model as the edit page) | keyboard_command | cut-page-only tools (source tape, smart insert) are UI
cut.trim | api | timeline_edit, set_item | - | -
cut.inspector | api | set_item, clip_effects | - | -
cut.quick_export | api | render_timeline (quick export presets) | - | -
edit.page | api | manage_timeline, get_timeline, list_timelines | - | -
edit.basics | api | append_clips, timeline_edit (insert, overwrite, fill) | - | replace and fit-to-fill are built from cuts and speed
edit.inspector | api | set_item, get_item | - | -
edit.modify | api | arrange_items, set_item | - | -
edit.blade | api | timeline_edit action=cut | keyboard_command (razor) | -
edit.ripple | api | arrange_items (ripple delete), timeline_edit (trim and close) | - | -
edit.roll | api | timeline_edit (trim both sides) | keyboard_command | -
edit.slip | api | set_item (source in and out) | keyboard_command | -
edit.slide | api | set_item (position of the clip and the neighbours' trims) | keyboard_command | -
edit.gaps | api | arrange_items action=close_gaps (DeleteGaps) | - | -
edit.silence | api | edit_audio (RippleDeleteSilence) | outside: analyze + plan_parts | -
edit.text_based | outside | analyze (words with times) + plan_parts + append_clips | person | Resolve's own text-based editing has no API
edit.markers | api | edit_markers, get_markers | - | -
edit.multicam | api | sync_clips, arrange_items (switch, flatten) | person | live angle cutting is UI
edit.compound | api | arrange_items (compound), timeline_edit | - | take selectors have no API
edit.audio | api | edit_audio, set_item (volume, fades) | - | -
edit.media_management | ui | - | - | the media management dialog has no API
edit.effects | api | clip_effects (add, on, off, order, copy) | fusion: the same ResolveFX as a node in the clip's Fusion composition (settings) | OFX effect settings have no API route: Effect.GetFusionComp gives nothing for OFX and opens windows that block the page API (Phase 2)
edit.copy_attributes | api | arrange_items / timeline_edit (CopyAttributes) | - | fusionEffects does not copy a clip's own Fusion composition (Phase 2)
edit.transitions | api | clip_effects action=add_transition (AddTransition, Get/SetProperty) | fusion: whip and zoom moves built in Fusion | -
edit.titles | api | place_title, insert_element, fusion_templates | - | -
edit.generators | api | insert_element, place_title kind=generator | - | -
edit.adjustment_clip | api | place_title kind=generator (Adjustment Clip) | - | grade and effects on it: as for any clip
edit.compositing | api | set_item (composite mode, opacity, zoom, position, crop) | fusion | -
edit.speed | api | set_item (SetSpeed: constant speed) | outside: retime_media (ramps, freeze, reverse) | speed ramps (retime curve) have no API
edit.subtitles | api | analyze_timeline (CreateSubtitlesFromAudio), import_media (.srt) | fusion: captions as titles (plan_parts captions) | putting an SRT on a subtitle track by script crashes Resolve (quirk srt-append-crash)
edit.keyframes | fusion | set_keys, animate, clip_zoom (Fusion keys) | - | edit-page keyframes: not in the .pyi or dir() of 21.2 (Phase 2)
edit.vfx_connect | person | - | - | hands clips to another VFX program: needs that program and a person in it
edit.stabilize | api | enhance_clips action=stabilize | person | -
edit.lens_correction | api | set_item (lens correction, dynamic zoom properties) | - | which properties answer
edit.smart_reframe | api | reframe_timeline, enhance_clips | - | -
edit.normalize | api | edit_audio action=normalize (NormalizeAudioLevel, 14 standards) | outside: ffmpeg loudnorm after the render | -
edit.timeline_export | api | interchange (export), export_frame, contact_sheet | - | -
fusion.page | fusion | edit_fusion, fusion_build, fusion_update, get_fusion | - | -
fusion.saver | fusion | edit_fusion (Saver) | - | -
fusion.macros | fusion | save_macro, install_fusion_template | - | -
fusion.viewers | ui | ui_look | - | viewers are a screen; frames come from export_frame
fusion.inspector | fusion | edit_fusion op=set_inputs, bulk_set, fusion_tools | - | -
fusion.keyframes | fusion | set_keys, animate, fusion_update | - | SetKeyFrames left handle after a manual spline edit (forum t=238689)
fusion.motion_paths | fusion | add_modifier (path), run_recipe | - | -
fusion.modifiers | fusion | add_modifier, fusion_call (SetExpression) | - | -
fusion.preferences | api | set_project_settings | person | -
fusion.processing | fusion | edit_fusion (inputs of each tool) | - | -
fusion.layers | fusion | edit_fusion, fusion_build | - | -
fusion.masks | file | edit_fusion op=set_polyline (the points by .setting and LoadSettings) | fusion: shapes (Rectangle, Ellipse) with set_inputs | -
fusion.paint | file | a .setting with a Paint node and a PolylineStroke (LoadSettings) | person | color inputs are Red/Green/Blue of the stroke; one stroke rendered (Phase 2)
fusion.tracker | ui | - | planar_track for flat surfaces | the point Tracker's TrackForward button does nothing from a script (Phase 2)
fusion.planar_tracker | file | planar_track (pattern by .setting, then SetReferenceTimeToNow and TrackToEnd; refuses an empty Track curve) | person | -
fusion.plugins | fusion | edit_fusion op=add_tool (ofx.com.blackmagicdesign.resolvefx.*) | - | -
fusion.3d | fusion | edit_fusion, fusion_build, run_recipe | - | -
fusion.camera_tracker | fusion | SetInput AutoTrack, DoSolve buttons (listed, not pressed yet) | person | -
fusion.particles | fusion | run_recipe (particles), fusion_build | - | -
fusion.optical_flow | fusion | edit_fusion | - | -
fusion.nodes_2d | fusion | edit_fusion, fusion_build | - | -
fusion.text | fusion | place_title, edit_fusion (Text+ inputs), animate (Follower) | - | -
fusion.mattes | fusion | edit_fusion (keyers) | - | -
fusion.deep | fusion | edit_fusion | - | -
fusion.io_meta | fusion | edit_fusion | - | -
fusion.krokodove | fusion | edit_fusion | - | -
fusion.vr | fusion | edit_fusion | - | -
fusion.tracking_nodes | fusion | as fusion.tracker and fusion.planar_tracker | - | -
fusion.layer_nodes | fusion | edit_fusion | - | -
color.page | api | get_grade, set_grade, open_page | - | -
color.auto | api | apply_grade (auto color, copy, DRX), set_grade (CDL) | - | -
color.raw | api | set_clip (raw properties) | person | -
color.primaries | api | set_grade (CDL: slope, offset, power, saturation) | file: grade_library (DRX made from CDL) | wheels beyond CDL (contrast, pivot, temperature) have no API
color.hdr_palette | ui | - | ui | no API
color.rgb_mixer | ui | - | ui | no API
color.curves | ui | - | ui; file: a LUT made outside (look_library) | no API
color.slice | ui | - | ui | no API
color.warper | ui | - | ui | no API
color.qualifiers | ui | - | ui | no API; a DRX from a grade made by hand can carry it (grade library)
color.windows | ui | - | ui | no API; a DRX from a grade made by hand can carry it
color.magic_mask | api | enhance_clips action=magic_mask | ui_screen (strokes) | the strokes that say what to mask are UI
color.tracker | ui | - | ui | window tracking has no API
color.gallery | api | gallery, grab_still | - | -
color.grade_management | api | apply_grade, grade_versions, color_groups | - | -
color.nodes | api | set_grade (node on/off, label, color, LUT), get_grade | - | adding nodes has no API
color.keyframes | api | keyframe_mode | person | grade keyframes have no API
color.luts | api | luts, set_grade (LUT), look_library | - | -
color.resolvefx | api | clip_effects (OFX on the clip) | fusion (settings) | color-page node effects have no API
color.sizing | api | set_item (zoom, pan, rotate) | - | -
color.motion_blur | ui | - | ui | noise reduction and motion blur palettes have no API
color.relight | fusion | edit_fusion op=add_tool (ofx ...resolvefx.Relight) | api: clip_effects (on, off) | settings in Fusion; render proof in Phase 3
color.depth_map | fusion | edit_fusion op=add_tool (ofx ...resolvefx.DepthMap) | api: clip_effects | -
color.face_refinement | ui | - | - | not in Resolve's effect list for clips nor a Fusion node in 21.2.0.6: a Color page node only
color.fx_blur | fusion | edit_fusion op=add_tool (ofx ...resolvefx.*) | api: clip_effects | -
color.fx_color | fusion | edit_fusion op=add_tool | api: clip_effects | -
color.fx_film | fusion | edit_fusion op=add_tool | api: clip_effects | -
color.fx_generate | fusion | edit_fusion op=add_tool | api: clip_effects | -
color.fx_key | fusion | edit_fusion op=add_tool | api: clip_effects | -
color.fx_light | fusion | edit_fusion op=add_tool (Glow: frame proof in Phase 2) | api: clip_effects | -
color.fx_ocio | api | clip_effects (OFX on the clip: on, off, order) | - | not a Fusion node in 21.2.0.6, so its settings have no route
color.fx_refine | fusion | edit_fusion op=add_tool | api: clip_effects | -
color.fx_revival | fusion | edit_fusion op=add_tool | api: clip_effects | -
color.fx_sharpen | fusion | edit_fusion op=add_tool | api: clip_effects | -
color.fx_stylize | fusion | edit_fusion op=add_tool | api: clip_effects (Mirrors: frame proof in Phase 2) | -
color.fx_temporal | fusion | edit_fusion op=add_tool | api: clip_effects | -
color.fx_texture | fusion | edit_fusion op=add_tool | api: clip_effects | -
color.fx_transform | fusion | edit_fusion op=add_tool | api: clip_effects | -
color.fx_warp | fusion | edit_fusion op=add_tool | api: clip_effects | -
fairlight.page | api | get_audio, open_page | - | -
fairlight.tracks | api | manage_tracks | person | buses and patching have no API
fairlight.record | person | - | - | recording needs a person at a microphone
fairlight.edit | api | timeline_edit, set_item (audio clips) | - | -
fairlight.inspector | api | set_item (volume, pan), edit_audio | - | -
fairlight.mixer | ui | - | ui | faders, track EQ and dynamics have no API
fairlight.eq | api | clip_effects category=audio (Fairlight FX EQ on a clip) | person | track EQ has no API; clip FX settings: unknown (Phase 3)
fairlight.dynamics | api | clip_effects category=audio (Fairlight FX dynamics on a clip) | person | settings: unknown (Phase 3)
fairlight.limiter | outside | master_audio (ffmpeg loudnorm, two passes, true-peak ceiling, picture copied) | edit_audio action=normalize; clip_effects (Fairlight FX Limiter) | render presets do not store a normalize setting (Phase 2)
fairlight.automation | outside | audio_premix (a ducked music file) | person | automation has no API
fairlight.groups | ui | - | - | no API
fairlight.fx | api | clip_effects category=audio | - | settings of Fairlight FX: unknown (Phase 3)
fairlight.voice_isolation | api | edit_audio action=voice_isolation | - | -
fairlight.dialogue_leveler | api | clip_effects category=audio (Dialogue Leveler) | person | settings: unknown
fairlight.ai_assistant | ui | - | - | no API
fairlight.ducking | outside | audio_premix | person | Resolve's ducker has no API
fairlight.meters | outside | measure_audio, audio_view | - | -
fairlight.immersive | ui | - | - | no API
fairlight.presets | api | get_audio, ApplyFairlightPresetToCurrentTimeline (call) | - | this project has no Fairlight presets (Phase 2); what they store is unknown
fairlight.normalize | api | edit_audio action=normalize, measure_audio | - | -
fairlight.speech | api | generate_speech | - | needs the AI Extras package
deliver.page | api | render_timeline, set_render, render_jobs | - | -
deliver.dcp | api | set_render (format) | person | needs a licence for some packages
deliver.tape | person | - | - | hardware
deliver.photo | api | render_photos | - | -
deliver.quick_export | api | render_timeline (quick export presets) | - | -
ai.features | api | analyze_media, analyze_timeline, enhance_clips, edit_audio, generate_speech | person | per feature, in ai_feature entries
reference.new21 | info | - | - | -
reference.manual_other | info | - | - | -
""".strip()

ORDER = ("api", "file", "fusion", "inside", "outside", "keys", "ui", "person", "info")

EXPERIMENTS = [
    (
        "2.1",
        "Trackers",
        "Tracker: 31 button inputs (TrackForward, TrackReverse, StopTracking, AddIntelliTrack...). SetInput('TrackForward', 1) does nothing from a script: time stays 0, the tracked center stays. PlanarTracker (Dimension.PlanarTracker): pattern polygon written by .setting and LoadSettings, then SetInput SetReferenceTimeToNow and TrackToEnd: 298 keys in under 10 s, Resolve alive. A fresh PlanarTracker's Track input is a spline with one key; the forum crash needs an empty one (checked before the press). CameraTracker: AutoTrack, DoSolve and 38 more buttons listed, not pressed.",
    ),
    (
        "2.2",
        "Files",
        "PolylineMask: 4 points written in a .setting, LoadSettings, read back exactly with GetBezierPolyline. Paint: a Paint node plus a PolylineStroke modifier by .setting and LoadSettings; the stroke's colour inputs are Red, Green, Blue, Alpha; the red line rendered (frame proof). comp.Execute from outside runs late, not at once. Render presets: built-in ones cannot be exported; a saved one exports to <folder>/<name>.xml (the path is taken as a folder); it holds data levels (RecordDataLevel) but no audio normalize key. Fairlight presets: none in MCP_TEST. DRX: two exports with one CDL value changed differ in a compressed binary grade body (zstd): a grade library route (export once, apply anywhere), not a format to write.",
    ),
    (
        "2.3",
        "Effect settings",
        "OFX through AddEffect: add, list, switch, order and copy work (Mirrors: frame changed 3.6); Effect.GetFusionComp gives nothing for OFX and opened floating windows that blocked the page API and ExportFrame until closed (new trap). The same ResolveFX as a node in the clip's Fusion composition (AddTool ofx.com.blackmagicdesign.resolvefx.Glow): 102 inputs, SetInput brightness 0.5 to 2.0 read back, frame changed 13.2 and 6.2. Fusion-category effects: GetFusionComp gives the node tree. CopyAttributes videoPlugins copies OFX effects; fusionEffects does not copy a clip's own composition.",
    ),
    (
        "2.4",
        "Edit-page keyframes",
        "No AddKeyframe or other keyframe method in the 21.2 .pyi (only Get/SetKeyframeMode) and none in dir() of a live Timeline or TimelineItem. Route: Fusion keys (set_keys, animate, clip_zoom).",
    ),
]


def rows() -> list[dict[str, Any]]:
    out = []
    for line in ROUTES.splitlines():
        fid, route, call, fallback, unknown = (p.strip() for p in line.split("|"))
        out.append({"id": fid, "route": route, "call": call, "fallback": fallback, "unknown": unknown})
    return out


def check(routes: list[dict[str, Any]]) -> list[str]:
    """Every feature has exactly one route, every route word is known, and every tool named exists."""
    from resolve_studio_mcp import registry

    tools = set(registry.load_all())
    features = {f["id"] for f in json.loads((ROOT / "src/resolve_studio_mcp/data/feature_catalog.json").read_text(encoding="utf-8"))["features"]}
    ids = [r["id"] for r in routes]
    problems = [f"no route: {f}" for f in sorted(features - set(ids))] + [f"not a feature: {i}" for i in sorted(set(ids) - features)]
    problems += [f"twice: {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    problems += [f"route word: {r['id']} {r['route']}" for r in routes if r["route"] not in ORDER]
    import re

    for r in routes:
        for word in re.findall(r"(?<![.\w])[a-z]+_[a-z_]+\b", r["call"] + " " + r["fallback"]):  # feature ids (after a dot) are not tools
            if (
                word not in tools
                and not word.startswith(("ofx", "srt"))
                and word
                not in (
                    "close_gaps",
                    "add_transition",
                    "add_tool",
                    "set_inputs",
                    "set_polyline",
                    "set_settings",
                    "voice_isolation",
                    "magic_mask",
                    "project_settings",
                    "burn_in",
                )
            ):
                problems.append(f"unknown tool in {r['id']}: {word}")
    return problems


def main() -> int:
    routes = rows()
    problems = check(routes)
    if problems:
        print("\n".join(problems))
        return 1
    data = {
        "build": "21.2.0.6",
        "made_by": "tools/catalog/routes.py",
        "order": ORDER,
        "experiments": [dict(zip(("step", "what", "found"), e, strict=True)) for e in EXPERIMENTS],
        "routes": routes,
    }
    (ROOT / "src/resolve_studio_mcp/data/feature_routes.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=0), encoding="utf-8", newline="\n"
    )
    feats = {f["id"]: f for f in json.loads((ROOT / "src/resolve_studio_mcp/data/feature_catalog.json").read_text(encoding="utf-8"))["features"]}
    count = {k: sum(r["route"] == k for r in routes) for k in ORDER}
    md = [
        "# How each feature can be driven",
        "",
        "<!-- made by tools/catalog/routes.py; do not edit by hand -->",
        "",
        "For every feature of [FEATURE_CATALOG](FEATURE_CATALOG.md): the best route, a fallback, the exact tool or file, and what is still",
        "unknown. Order of preference: api > file > fusion > inside > outside > keys > ui > person. **A route here is a plan, not a result**:",
        "Phase 3 tests every row live and writes the status with proof (docs/COVERAGE_MATRIX.md).",
        "",
        "| Route | Features |",
        "|---|---|",
        *[f"| {k} | {n} |" for k, n in count.items()],
        "",
        "## What the Phase 2 experiments found (live, 21.2.0.6)",
        "",
        *[f"- **{s} {w}.** {t}" for s, w, t in EXPERIMENTS],
        "",
        "Research with sources: [RESEARCH_21x_SCRIPTING](RESEARCH_21x_SCRIPTING.md).",
        "",
        "## Every feature",
        "",
        "| Feature | Page | Route | Tool or call | Fallback | Still unknown |",
        "|---|---|---|---|---|---|",
    ]
    for r in routes:
        f = feats[r["id"]]
        md.append(f"| {f['name']} (`{r['id']}`) | {f['page']} | {r['route']} | {r['call']} | {r['fallback']} | {r['unknown']} |")
    (ROOT / "docs/HOW_FEATURES_WORK.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    print(count)
    return 0


if __name__ == "__main__":
    sys.exit(main())

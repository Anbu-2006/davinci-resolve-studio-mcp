"""Every tool, every action, on the fake Resolve. Wrong method names, argument counts, types or constants fail here."""

from __future__ import annotations

import json
import typing
from pathlib import Path
from typing import Any, Literal

import pytest

from resolve_studio_mcp import registry
from resolve_studio_mcp.toolsets import advanced, color, fusion

I, P = "<item>", "<photo>"  # replaced by real handles
CASES: list[tuple[str, dict[str, Any]]] = [
    ("status", {}),
    *[("vision_selftest", {"size": s}) for s in ("s", "m", "l")],
    ("confirm_selftest", {"code": "", "size": "s"}),
    ("client_diag", {}),
    ("slow_echo", {"seconds": 1}),
    ("slow_echo", {"seconds": 1, "background": True}),
    ("diag_payload", {"kind": "text", "size": 2000}),
    ("diag_payload", {"kind": "images", "size": 2}),
    ("diag_payload", {"kind": "resource_link"}),
    ("diag_payload", {"kind": "embedded_resource"}),
    ("guide", {}),
    ("guide", {"topic": "color"}),
    ("guide", {"topic": "quirks"}),
    ("capabilities", {"query": "add marker"}),
    ("state_snapshot", {"items": True}),
    *[("find", {"kind": k}) for k in ("clips", "bins", "timelines", "items", "markers")],
    ("batch", {"calls": [{"object_path": "timeline", "method": "SetName", "args": ["B1"]}, {"object_path": "timeline", "method": "GetName"}]}),
    *[("timeline_versions", {"action": a}) for a in ("list", "snapshot")],
    ("export_execution_report", {}),
    ("export_execution_report", {"format": "json"}),
    ("activate_toolset", {"toolset": "vision"}),
    ("activate_toolset", {"profile": "motion"}),
    *[
        ("place_title", {"kind": k, "name": "Text+" if k == "fusion_title" else "Solid Color", "track": "new", "start": "10", "duration_frames": 20})
        for k in ("fusion_title", "title", "fusion_composition", "generator", "fusion_generator")
    ],
    ("async_jobs", {"job": "transcribe"}),
    ("get_page", {}),
    ("open_page", {"page": "color"}),
    ("list_projects", {"details": True}),
    ("list_projects", {"what": "databases"}),
    ("list_projects", {"what": "backups"}),
    *[
        ("project_manager", {"action": a, **kw})
        for a, kw in {
            "create": {"name": "MCP_TEST2"},
            "load": {"name": "Client film"},
            "save": {},
            "close": {},
            "rename": {"name": "MCP_TEST2"},
            "export": {"file_path": "<tmp>/p.drp"},
            "import": {"file_path": "<file>", "name": "MCP_TEST2"},
            "archive": {"file_path": "<tmp>/p.dra"},
            "restore": {"file_path": "<file>", "name": "MCP_TEST2"},
            "delete": {"name": "Client film", "confirm": True},
            "create_folder": {"name": "f"},
            "delete_folder": {"name": "f", "confirm": True},
            "open_folder": {"name": "f"},
            "parent_folder": {},
            "root_folder": {},
            "set_database": {"database": {"DbType": "Disk", "DbName": "x"}, "confirm": True},
        }.items()
    ],
    ("project_backup", {}),
    ("get_project_settings", {"contains": "resolution"}),
    ("set_project_settings", {"settings": {"timelineResolutionWidth": "1280"}}),
    ("keyframe_mode", {}),
    ("keyframe_mode", {"mode": "color"}),
    # media
    ("browse_storage", {}),
    ("browse_storage", {"path": "C:/x"}),
    ("list_media", {"properties": ["Type"]}),
    ("list_media", {"folder": "Master/Day 1"}),
    ("list_media", {"selected_only": True}),
    ("import_media", {"paths": ["<file>"], "folder": "Day 1"}),
    ("import_media", {"ranges": [{"media": "<file>", "startFrame": 0, "endFrame": 23}]}),
    ("import_media", {"sequence": {"FilePath": "C:/s.%04d.exr", "StartIndex": 1, "EndIndex": 9}}),
    ("import_media", {"bin_file": "<file>"}),
    (
        "get_clip",
        {
            "clip": "A.mov",
            "include": ["properties", "metadata", "third_party", "markers", "marks", "flags", "audio_mapping", "transcription", "mattes"],
        },
    ),
    (
        "set_clip",
        {
            "clip": "A.mov",
            "name": "A2.mov",
            "properties": {"Comments": "x"},
            "metadata": {"Scene": "1"},
            "third_party_metadata": {"k": "v"},
            "clip_color": "Orange",
            "add_flags": ["Red"],
            "clear_flags": True,
            "mark_in": 1,
            "mark_out": 9,
            "clear_marks": True,
            "audio_mapping": "{}",
            "transcription": {"language": "en", "segments": []},
        },
    ),
    ("set_clip", {"clip": "A.mov", "clip_color": ""}),
    *[
        ("manage_media", {"action": a, "confirm": True, **kw})
        for a, kw in {
            "create_bin": {"name": "New", "target": "root"},
            "rename_bin": {"bins": ["Day 1"], "name": "Day One"},
            "delete_bins": {"bins": ["Day 1"]},
            "move_bins": {"bins": ["Day 1"], "target": "root"},
            "open_bin": {"bins": ["Day 1"]},
            "export_bin": {"bins": ["Day 1"], "path": "<tmp>/b.drb"},
            "refresh": {},
            "move_clips": {"clips": ["A.mov"], "target": "Day 1"},
            "delete_clips": {"clips": ["B.mov"]},
            "select": {"clips": ["A.mov"]},
            "relink": {"clips": ["A.mov"], "path": "C:/x"},
            "unlink": {"clips": ["A.mov"]},
            "replace": {"clips": ["A.mov"], "path": "<file>"},
            "replace_keep_subclip": {"clips": ["A.mov"], "path": "<file>"},
            "link_proxy": {"clips": ["A.mov"], "path": "<file>"},
            "unlink_proxy": {"clips": ["A.mov"]},
            "link_full_resolution": {"clips": ["A.mov"], "path": "<file>"},
            "monitor_growing": {"clips": ["A.mov"]},
            "add_mattes": {"clips": ["A.mov"], "paths": ["<file>"]},
            "delete_mattes": {"clips": ["A.mov"], "paths": ["m"]},
            "add_timeline_mattes": {"paths": ["<file>"]},
            "export_metadata": {"path": "<tmp>/m.csv"},
        }.items()
    ],
    ("get_markers", {}),
    ("get_markers", {"custom_data": "x"}),
    ("edit_markers", {"action": "add", "markers": [{"frame": 5, "custom_data": "x"}]}),
    *[
        ("edit_markers", {"action": a, "confirm": True, **kw})
        for a, kw in {"delete_frames": {"frames": [5]}, "delete_color": {"color": "All"}, "delete_custom_data": {"custom_data": "x"}}.items()
    ],
    ("sync_clips", {"action": "sync_audio", "clips": ["A.mov", "sound.wav"], "sync_by": "waveform"}),
    ("sync_clips", {"action": "create_stereo", "clips": ["A.mov", "B.mov"]}),
    ("sync_clips", {"action": "create_multicam", "clips": ["A.mov", "B.mov"], "name": "MC"}),
    *[
        ("analyze_media", {"op": o, "clip": "A.mov", "wait_seconds": 1, "confirm": True})
        for o in ("transcribe", "clear_transcription", "classify_audio", "clear_classification", "intellisearch", "slate", "remove_motion_blur")
    ],
    ("analyze_media", {"op": "transcribe", "folder": "Day 1", "wait_seconds": 1}),
    # edit
    ("list_timelines", {}),
    ("get_timeline", {"settings_contain": "*"}),
    *[
        ("manage_timeline", {"action": a, "confirm": True, **kw})
        for a, kw in {
            "create": {"name": "T1", "timecode": "01:00:00:00"},
            "create_from_clips": {"name": "T2", "clips": [{"clip": "A.mov", "in_frame": 0, "out_frame": 24}]},
            "duplicate": {"name": "T3"},
            "rename": {"name": "Main2"},
            "delete": {"timeline": "Main"},
            "switch": {"timeline": "Main"},
            "enable": {},
            "disable": {},
            "set_start_timecode": {"timecode": "02:00:00:00"},
            "set_settings": {"settings": {"timelineResolutionWidth": "1080"}},
            "set_output_blanking": {"settings": {"Top": 10, "Bottom": 10}},
            "convert_to_stereo": {},
            "set_marks": {"mark_in": 1, "mark_out": 5},
            "clear_marks": {},
        }.items()
    ],
    (
        "append_clips",
        {"clips": [{"clip": "A.mov", "in_frame": 0, "out_frame": 24}, {"clip": "B.mov", "in_frame": 10, "out_frame": 20}], "new_timeline": "Rough"},
    ),
    ("append_clips", {"clips": [{"clip": "sound.wav", "media": "audio"}]}),
    *[
        ("manage_tracks", {"action": a, "track_type": "audio", "index": 1, "confirm": True, **kw})
        for a, kw in {
            "add": {"name": "Music", "audio_format": "stereo"},
            "rename": {"name": "Voice"},
            "lock": {},
            "unlock": {},
            "enable": {},
            "disable": {},
            "delete": {},
        }.items()
    ],
    (
        "get_item",
        {"item": I, "include": ["properties", "timing", "speed", "fades", "effects", "flags", "takes", "audio", "cache", "stereo", "linked"]},
    ),
    (
        "set_item",
        {
            "items": [I],
            "name": "n",
            "enabled": False,
            "properties": {"ZoomX": 1.5, "CompositeMode": "screen"},
            "speed_percent": 50,
            "fade_in": 5,
            "fade_out": 5,
            "trim_start": 3,
            "trim_end": 3,
            "start_frame": 100,
            "track": 1,
            "clip_color": "Blue",
            "add_flags": ["Red"],
            "clear_flags": True,
            "color_cache": True,
            "fusion_cache": "on",
            "output_blanking": {"Top": 1},
            "burn_in_preset": "x",
        },
    ),
    ("set_item", {"items": ["selected"], "clip_color": "", "output_blanking": {}}),
    *[
        ("arrange_items", {"action": a, "items": [I], "confirm": True, **kw})
        for a, kw in {
            "delete": {},
            "ripple_delete": {},
            "delete_gaps": {},
            "link": {},
            "unlink": {},
            "move": {"start_frame": 500},
            "compound_clip": {"name": "c"},
            "decompose": {"options": {"linked": True}},
            "fusion_clip": {},
            "copy_attributes": {"targets": [I], "options": {"opacity": True, "colorCorrection": True}},
            "auto_align": {"options": {"by": "timecode"}},
            "add_take": {"clip": "B.mov"},
            "select_take": {"take": 1},
            "delete_take": {"take": 1},
            "finalize_take": {},
            "update_sidecar": {},
            "flatten_multicam": {},
            "multicam_smart_switch": {},
        }.items()
    ],
    *[
        ("insert_element", {"kind": k, "name": "X", **kw})
        for k, kw in {
            "title": {},
            "fusion_title": {"text": "Hi", "style": {"Size": 0.1}, "timecode": "01:00:01:00"},
            "generator": {},
            "fusion_generator": {},
            "ofx_generator": {},
            "fusion_composition": {},
        }.items()
    ],
    ("playhead", {"timecode": "01:00:01:00"}),
    ("timeline_edit", {"action": "split", "frame": 10}),
    ("timeline_edit", {"action": "insert", "frame": 10, "clip": "B.mov", "in_frame": 0, "out_frame": 12}),
    ("timeline_edit", {"action": "overwrite", "frame": 10, "clip": "B.mov", "in_frame": 0, "out_frame": 12, "media": "video", "confirm": True}),
    ("timeline_edit", {"action": "ripple_trim", "item": I, "by": 5, "confirm": True}),
    ("timeline_edit", {"action": "fit_to_fill", "frame": 900, "clip": "B.mov", "in_frame": 0, "out_frame": 48, "length": 24, "media": "video"}),
    ("gather_clips", {"where": {"Type": "Audio"}}),
    ("routes", {}),
    ("fusion_call", {"method": "GetKeyFrames", "tool_name": "MediaIn1", "item": I}),
    ("perform", {"operation": "split", "frame": 10, "confirm": True}),
    ("perform", {"operation": "close_gaps", "confirm": True}),
    ("perform", {"operation": "ripple_delete", "items": [I], "confirm": True}),
    ("perform", {"operation": "undo", "confirm": True}),
    ("perform_read", {"feature": "edit.blade"}),
    ("perform_write", {"feature": "edit.blade", "args": {"frame": 10}, "confirm": True}),
    ("acquire_find", {}),
    ("acquire_find", {"query": "model", "trust": "curated"}),
    ("acquire_status", {"action": "list"}),
    ("acquire_status", {"action": "item", "item": "package.whisper_large_v3"}),
    ("acquire_status", {"action": "ledger"}),
    ("acquire_status", {"action": "quarantine"}),
    ("acquire_fetch", {"item": "package.whisper_large_v3"}),
    ("acquire_install", {"item": "package.whisper_large_v3", "confirm": True}),
    ("acquire_uninstall", {"item": "package.whisper_large_v3", "confirm": True}),
    ("gather_clips", {"where": {"Type": "Audio"}, "target": "Day 1"}),
    ("clip_effects", {"action": "available", "query": "glow"}),
    ("clip_effects", {"action": "add", "effect": "glow.id", "item": I}),
    ("clip_effects", {"action": "list", "item": I}),
    ("clip_effects", {"action": "add_transition", "item": I, "effect": "Cross Dissolve", "category": "simple", "duration": 12}),
    *[("analyze_timeline", {"op": o, "wait_seconds": 1}) for o in ("scene_cuts", "dolby_vision")],
    (
        "analyze_timeline",
        {
            "op": "subtitles",
            "language": "english",
            "preset": "netflix",
            "chars_per_line": 32,
            "line_break": "double",
            "gap_frames": 2,
            "wait_seconds": 1,
        },
    ),
    ("reframe_timeline", {"wait_seconds": 5}),
    ("reframe_timeline", {"smart_reframe": False}),
    ("interchange", {"action": "import", "path": "<file>", "name": "Imported"}),
    ("interchange", {"action": "import_into_current", "path": "<file>"}),
    *[
        ("interchange", {"action": "export", "format": f})
        for f in (
            "drt",
            "otio",
            "fcpxml",
            "xml",
            "aaf",
            "edl",
            "ale",
            "ale_cdl",
            "csv",
            "tab",
            "hdr10_a",
            "hdr10_b",
            "fcpxml_1_8",
            "fcpxml_1_9",
            "dolby_vision_2_9",
            "dolby_vision_4_0",
            "dolby_vision_5_1",
        )
    ],
    # color
    ("get_grade", {"item": I}),
    ("get_grade", {"item": P}),
    ("get_grade", {"scope": "timeline"}),
    (
        "set_grade",
        {"item": I, "slope": [1.1, 1, 0.9], "saturation": 1.2, "lut": "x.cube", "label": "Look", "enabled": False, "color": "Teal", "cache": "on"},
    ),
    ("set_grade", {"item": P, "offset": [0.01, 0, 0]}),
    *[
        ("apply_grade", {"action": a, "item": I, "confirm": True, **kw})
        for a, kw in {
            "drx": {"path": "<file>", "keyframes": "start_frames"},
            "copy": {"targets": [I], "acknowledge_trap": True},
            "auto_color": {},
            "auto_color_on": {},
            "auto_color_off": {},
            "clear_auto_color": {},
            "reset": {},
            "reset_node_colors": {},
            "arri_cdl_lut": {},
        }.items()
    ],
    *[
        ("grade_versions", {"action": a, "item": I, "name": "Version 1", "new_name": "v2", "confirm": True})
        for a in ("list", "add", "load", "rename", "delete")
    ],
    ("grade_versions", {"action": "list", "item": P}),
    ("file_apply", {"path": "<cube>", "item": I, "confirm": True}),
    ("file_apply", {"path": "<file>", "kind": "grade", "item": I, "confirm": True}),
    ("file_apply", {"path": "<file>", "kind": "comp", "item": I, "confirm": True}),
    ("file_apply", {"path": "<file>", "kind": "render_preset", "name": "x", "confirm": True}),
    ("file_apply", {"path": "<file>", "kind": "project_settings_preset", "name": "x", "confirm": True}),
    ("file_apply", {"path": "<file>", "kind": "layout_preset", "name": "x", "confirm": True}),
    ("grade_library", {"action": "list"}),
    ("grade_library", {"action": "build", "item": I, "confirm": True}),
    ("color_groups", {}),
    ("color_groups", {"action": "create", "name": "G"}),
    *[
        ("gallery", {"action": a, "confirm": True, **kw})
        for a, kw in {
            "list": {},
            "stills": {},
            "create_album": {"name": "N", "album_type": "powergrades"},
            "rename_album": {"name": "R"},
            "open_album": {"album": 1},
            "grab": {},
            "grab_all": {},
            "import": {"paths": ["<file>"]},
        }.items()
    ],
    *[
        ("luts", {"action": a, "item": I, "confirm": True, **kw})
        for a, kw in {
            "refresh": {},
            "list": {},
            "install": {"path": "<cube>"},
            "validate_dctl": {"source": "float3 x"},
            "encrypt_dctl": {"path": "<file>"},
            "export_from_grade": {"path": "<tmp>/g.cube"},
        }.items()
    ],
    *[("enhance_clips", {"op": o, "items": [I], "wait_seconds": 1}) for o in ("stabilize", "smart_reframe", "magic_mask", "regenerate_magic_mask")],
    # fusion
    ("get_fusion", {"item": I}),
    ("get_fusion", {"item": P}),
    ("get_fusion", {"item": "page"}),
    *[
        ("fusion_comps", {"action": a, "item": I, "name": "Composition 1", "new_name": "c2", "confirm": True, **kw})
        for a, kw in {"add": {}, "import": {"path": "<file>"}, "export": {"path": "<tmp>/c.comp"}, "load": {}, "rename": {}, "delete": {}}.items()
    ],
    ("edit_fusion", {"op": "add_tool", "item": I, "tool_id": "TextPlus", "new_name": "T"}),
    ("fusion_tools", {"query": "text"}),
    ("fusion_action", {"op": "list", "query": "comp"}),
    ("fusion_action", {"op": "run", "action": "AddTool", "args": {"id": "Glow"}, "item": I}),
    ("fusion_tools", {"tool_id": "TextPlus"}),
    ("install_fusion_template", {"path": "<setting>", "confirm": True}),
    ("run_fusion_script", {"code": "x=1", "confirm": True}),
    # fairlight
    ("get_audio", {}),
    ("measure_audio", {"item": I}),
    ("edit_audio", {"action": "voice_isolation", "items": [I], "amount": 60}),
    ("edit_audio", {"action": "voice_isolation", "track": 1}),
    ("edit_audio", {"action": "normalize", "items": [I], "mode": "EBU R128", "target_loudness": -23.0}),
    ("edit_audio", {"action": "remove_silence", "items": [I], "threshold_db": -35, "confirm": True}),
    ("edit_audio", {"action": "channel_mapping", "items": [I], "mapping": "{}"}),
    ("edit_audio", {"action": "apply_preset", "preset": "x", "confirm": True}),
    ("insert_audio_at_playhead", {"path": "<file>"}),
    ("generate_speech", {"text": "hello", "voice": "v"}),
    # render
    *[
        ("get_render_info", {"what": w, "format": "mp4", "codec": "H264"})
        for w in ("queue", "options", "formats", "codecs", "resolutions", "photo_presets")
    ],
    ("get_render_info", {"what": "formats", "audio_only": True}),
    (
        "set_render",
        {
            "preset": "H.264 Master",
            "format": "mp4",
            "codec": "H264",
            "file_name": "x",
            "mode": "single_clip",
            "mark_in": 86400,
            "mark_out": 86500,
            "settings": {"FormatWidth": 1920},
        },
    ),
    ("set_render", {"folder": "<tmp>/r"}),
    *[("render_jobs", {"action": a, "confirm": True}) for a in ("stop", "delete_all", "workstations")],
    ("render_timeline", {"format": "mp4", "codec": "H264", "file_name": "a", "wait_seconds": 10}),
    ("render_timeline", {"quick_export": "YouTube", "wait_seconds": 10}),
    # vision
    ("export_current_frame", {}),
    ("export_frame", {"timecode": "01:00:02:00"}),
    ("export_frame", {"target": I, "frame": 3}),
    ("export_frame", {"target": P}),
    ("contact_sheet", {"frames": [0, 24]}),
    ("clip_thumbnail", {}),
    ("grab_still", {"label": "x"}),
    ("grab_still", {"all_clips": True}),
    # photo
    ("get_photos", {}),
    ("get_photos", {"photo": P}),
    *[
        ("manage_photos", {"action": a, "confirm": True, **kw})
        for a, kw in {
            "create_album": {"name": "N", "clips": ["A.mov"]},
            "open_album": {},
            "rename_album": {"name": "R"},
            "add_photos": {"clips": ["A.mov"]},
            "remove_photos": {"photos": [P]},
            "grab_still": {},
            "grab_all_stills": {},
            "delete_album": {},
        }.items()
    ],
    (
        "set_photo",
        {
            "photos": [P],
            "name": "n",
            "rating": 5,
            "properties": {"CropRatio": "16X9", "Pan": 3.0},
            "clip_color": "Pink",
            "add_flags": ["Red"],
            "clear_flags": True,
            "burn_in_preset": "b",
        },
    ),
    ("photo_sheet", {"photos": [1]}),
    ("render_photos", {"action": "settings", "settings": {"Format": "JPEG"}}),
    ("render_photos", {"action": "quick_export", "preset": "p", "file_name": "f"}),
    # advanced
    ("api_describe", {}),
    ("api_describe", {"object": "Timeline"}),
    ("api_describe", {"object": "Timeline.AddMarker"}),
    ("call", {"object_path": "project.GetMediaPool.GetRootFolder", "method": "GetName"}),
    ("call", {"object_path": "timeline", "method": "SetName", "args": ["x"]}),
    ("call", {"object_path": "timeline.GetItemListInTrack(video,1)[0]", "method": "GetName"}),
    *[
        ("presets", {"kind": k, "action": a, "name": "H.264 Master", "file_path": "<file>" if a == "import" else "<tmp>/x.preset", "confirm": True})
        for k, t in advanced.PRESETS.items()
        for a in t
    ],
    ("presets", {"kind": "render", "action": "quick_export_on", "name": "n"}),
    *[("extras_packages", {"action": a, "name": "n", "confirm": True}) for a in ("list", "install", "uninstall")],
    *[
        (
            "cloud_projects",
            {"action": a, "settings": {"projectName": "MCP_TEST", "projectMediaPath": "C:/x", "syncMode": "none"}, "path": "C:/x", "confirm": True},
        )
        for a in ("load", "create", "import", "restore")
    ],
    *[("clone_media", {"action": a, "source": "D:/", "targets": ["<tmp>/copy"], "confirm": True}) for a in ("start", "status", "stop")],
    *[
        ("resolve_system", {"action": a, "path": "C:/x", "confirm": True})
        for a in ("version", "high_priority_on", "high_priority_off", "reveal", "reset_intellisearch")
    ],
    ("keyboard_command", {"action": "list", "query": "split"}),
    ("menu", {"action": "list", "path": ["Trim"]}),
    ("ui_locate", {"query": "Play"}),
    ("run_inside", {"action": "status"}),
    ("run_inside", {"action": "install", "confirm": True}),
    ("run_inside", {"action": "remove", "confirm": True}),
    ("ui_look", {}),
    ("ui_look", {"region": "full"}),
    ("ui_screen", {"action": "click", "x": 0.5, "y": 0.5, "confirm": True}),
    ("ui_screen", {"action": "double_click", "x": 0.5, "y": 0.5, "confirm": True}),
    ("ui_screen", {"action": "drag", "x": 0.5, "y": 0.5, "x2": 0.6, "y2": 0.6, "confirm": True}),
    ("ui_screen", {"action": "scroll", "x": 0.5, "y": 0.5, "amount": 2, "confirm": True}),
    ("ui_screen", {"action": "type", "text": "hello", "confirm": True}),
    ("ui_screen", {"action": "key", "text": "Ctrl+Z", "confirm": True}),
    ("ui_screen", {"action": "more", "confirm": True}),
    ("menu", {"action": "choose", "path": ["Trim", "Razor"], "confirm": True}),
    ("menu", {"action": "undo", "times": 2, "confirm": True}),
]
ELSEWHERE = {
    ("run_inside", "run"),
    ("file_apply", "auto"),
    ("file_apply", "lut"),
    ("file_apply", "dctl"),
    ("file_apply", "cdl"),
    ("file_apply", "macro"),
    ("file_apply", "template"),
    ("file_apply", "fairlight_preset"),
    ("grade_library", "apply"),
    ("timeline_versions", "diff"),
    ("timeline_versions", "rollback"),
    ("edit_markers", "set_custom_data"),
    ("clip_effects", "enable"),
    ("clip_effects", "disable"),
    ("clip_effects", "reorder"),
    ("clip_effects", "remove"),
    ("color_groups", "list"),
    ("color_groups", "rename"),
    ("color_groups", "delete"),
    ("color_groups", "assign"),
    ("color_groups", "remove"),
    ("gallery", "export"),
    ("gallery", "label"),
    ("gallery", "delete"),
    ("render_jobs", "add"),
    ("render_jobs", "start"),
    ("render_jobs", "delete"),
    ("render_jobs", "set_workstation"),
    ("edit_fusion", "delete_tool"),
    ("edit_fusion", "rename_tool"),
    ("edit_fusion", "set_inputs"),
    ("edit_fusion", "connect"),
    ("edit_fusion", "disconnect"),
    ("edit_fusion", "keyframes"),
    ("edit_fusion", "set_polyline"),
    ("keyboard_command", "press"),
    ("presets", "quick_export_off"),
}


# tested in test_editplan.py, test_media.py and test_planparts.py; the check below looks for every action there
IN_OTHER_FILES = {
    "color_dctl",
    "self_test",
    "build_catalog",
    "insert_ograf_or_lottie",
    "render_alpha_overlay",
    "audio_master_ffmpeg",
    "apply_drx_safe",
    "vision_inspect_frame",
    "vision_beat_strip",
    "vision_segment_audit",
    "vision_capture_viewport",
    "vision_title_bbox",
    "cloud_watch",
    "resolve_by_uid",
    "safe_duplicate_timeline",
    "course",
    "certify",
    "handover",
    "start_here",
    "memory",
    "tutorial_search",
    "tutorial_read",
    "techniques",
    "plan_edit",
    "quality_gate",
    "critique_edit",
    "understand_footage",
    "agent_view",
    "ui_read",
    "ui_act_write",
    "screen_now",
    "what_changed",
    "live_eyes",
    "watch",
    "edit_file",
    "resolve_app",
    "start_resolve",
    "asset_search",
    "asset_preview",
    "asset_import",
    "asset_login",
    "asset_credits",
    "install_font",
    "install_lut",
    "generate_asset",
    "learn",
    "run_recipe",
    "gemini_watch",
    "preview_animation",
    "audit_motion",
    "cut_review",
    "audio_view",
    "scopes",
    "safe_zone",
    "compare",
    "start_preview_render",
    "watch_render",
    "set_keys",
    "fusion_build",
    "fusion_update",
    "fusion_export_spec",
    "animate",
    "add_modifier",
    "bulk_set",
    "node_layout",
    "duplicate_tool",
    "save_macro",
    "begin_work_session",
    "end_work_session",
    "plan_parts",
    "analyze",
    "fetch_media",
    "stock",
    "render_overlay",
    "audio_premix",
    "retime_media",
    "brief",
    "edit_job",
    "external_render",
    "render_in_place",
    "edit_plan",
    "review",
    "fusion_templates",
    "clip_zoom",
    "look_library",
    "planar_track",
    "master_audio",
    "check_guards",
    "files",
    "files_change",
    "jobs",
    "media_tool",
    "transcribe",
    "packages",
    "deliver",
    "workbench_status",
    "stop_all",
    "audit",
    "approvals",
    "helpers",
}


def fill(value: Any, b: Any, files: dict[str, str]) -> Any:
    if isinstance(value, dict):
        return {k: fill(v, b, files) for k, v in value.items()}
    if isinstance(value, list):
        return [fill(v, b, files) for v in value]
    if value == I:
        return b.item()
    if value == P:
        return b.photo()
    if isinstance(value, str):
        for mark, path in files.items():
            value = value.replace(mark, path)
    return value


@pytest.mark.parametrize("name,args", CASES, ids=[f"{n}-{i}" for i, (n, _) in enumerate(CASES)])
def test_tool(name: str, args: dict[str, Any], box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, index: Any) -> None:
    for f in ("media.mov", "look.cube", "title.setting"):
        (tmp_path / f).write_text("x")
    monkeypatch.setattr(color, "lut_folder", lambda: tmp_path / "LUT")
    monkeypatch.setattr(fusion, "template_folder", lambda: tmp_path / "Templates")
    b = box(projects=["*"], enable_network=name.startswith("acquire_"))
    if name == "render_timeline":
        b.yes()  # a final render needs the person's yes
    if name in ("fusion_tools", "api_describe", "call", "batch") and not index.available:
        pytest.skip("needs Resolve's own documentation")
    files = {
        "<file>": str(tmp_path / "media.mov"),
        "<cube>": str(tmp_path / "look.cube"),
        "<setting>": str(tmp_path / "title.setting"),
        "<tmp>": str(tmp_path),
    }
    data = b.call(name, **fill(args, b, files))
    assert data["ok"], data


def test_every_action_is_tried(specs: dict[str, registry.ToolSpec]) -> None:
    others = "".join(
        (Path(__file__).parent / f).read_text(encoding="utf-8")
        for f in (
            "test_editplan.py",
            "test_media.py",
            "test_planparts.py",
            "test_external.py",
            "test_loop.py",
            "test_sessions.py",
            "test_motion.py",
            "test_eyes.py",
            "test_manual.py",
            "test_assets.py",
            "test_guards.py",
            "test_workbench.py",
            "test_media_recipes.py",
            "test_packages_mgr.py",
            "test_killswitch.py",
            "test_approvals.py",
            "test_helpers.py",
            "test_editfile.py",
            "test_wincap.py",
            "test_agentview.py",
            "test_footage.py",
            "test_critique.py",
            "test_planner.py",
            "test_tutorials.py",
            "test_handover.py",
            "test_background.py",
            "test_watchdogs.py",
            "test_vision_pro.py",
            "test_pro_media.py",
            "test_selftest.py",
            "test_catalogtool.py",
            "test_dctl.py",
        )
    )
    tried: dict[str, set[str]] = {}
    for name, args in CASES:
        tried.setdefault(name, set()).update(str(args[k]) for k in ("action", "op", "kind", "what", "job") if k in args)
    missing = []
    for name, spec in specs.items():
        if name in IN_OTHER_FILES:
            action = registry.signature_without_ctx(spec.fn)[0].parameters.get("action")
            for o in typing.get_args(action.annotation) if action is not None else ():
                if f'"{o}"' not in others:
                    missing.append((name, o))
            assert f'"{name}"' in others, name
            continue
        if name not in tried:
            missing.append(name)
        for p in registry.signature_without_ctx(spec.fn)[0].parameters.values():
            if p.name in ("action", "op", "kind") and typing.get_origin(p.annotation) is Literal:
                missing += [(name, o) for o in typing.get_args(p.annotation) if o and o not in tried.get(name, ()) and (name, o) not in ELSEWHERE]
    assert not missing


def test_marker_custom_data(box: Any) -> None:
    b = box()
    b.call("edit_markers", action="add", markers=[{"frame": 3, "custom_data": "a"}])
    assert b.call("edit_markers", action="set_custom_data", frames=[3], custom_data="z")["custom_data"] == "z"


def test_effects_on_and_off(box: Any) -> None:
    b = box()
    h = b.item()
    b.call("clip_effects", action="add", item=h, effect="glow.id")
    assert b.call("clip_effects", action="disable", item=h)["verify"]["status"] == "verified"
    assert b.call("clip_effects", action="enable", item=h)["verify"]["status"] == "verified"
    assert b.call("clip_effects", action="reorder", item=h, new_order=1)["verify"]["status"] == "verified"
    assert b.code("clip_effects", action="remove", item=h) == "CONFIRMATION_REQUIRED"
    assert b.call("clip_effects", action="remove", item=h, confirm=True)["verify"] == "verified"


def test_color_groups(box: Any) -> None:
    b = box()
    h = b.item()
    b.call("color_groups", action="create", name="G")
    assert b.call("color_groups", action="rename", name="G", new_name="H")["verify"]["status"] == "verified"
    assert b.call("color_groups", action="assign", name="H", items=[h])["ok"]
    assert b.call("get_grade", item=h, scope="group_pre")["nodes"]
    assert b.call("color_groups", action="remove", items=[h])["ok"]
    assert b.call("color_groups", action="delete", name="H", confirm=True)["groups"] == []


def test_gallery_stills(box: Any) -> None:
    b = box()
    b.call("gallery", action="grab")
    assert b.call("gallery", action="label", stills=[1], name="hero")["stills"][0]["label"] == "hero"
    assert len(b.call("gallery", action="export", stills=[1])["files"]) == 1
    b.app.gallery_visible = False
    assert b.code("gallery", action="export", stills=[1], name="again") == "CALL_FAILED"
    assert b.call("gallery", action="delete", stills=[1], confirm=True)["stills_now"] == 0


def test_fusion_building(box: Any, index: Any) -> None:
    b = box()
    h = b.item()
    b.call("edit_fusion", op="add_tool", item=h, tool_id="TextPlus", new_name="T")
    b.call("edit_fusion", op="add_tool", item=h, tool_id="Merge", new_name="M")
    assert b.call("edit_fusion", op="set_inputs", item=h, tool_name="T", inputs={"Size": 0.2})["all_verified"]
    res = b.call("edit_fusion", op="set_inputs", item=h, tool_name="T", inputs={"Misspelled": 1})["results"]
    assert res["Misspelled"]["status"] == "silent_failure"
    assert b.call("edit_fusion", op="connect", item=h, tool_name="M", input_id="Foreground", source_tool="T")["verify"] == "verified"
    assert b.call("edit_fusion", op="disconnect", item=h, tool_name="M", input_id="Foreground")["connected_to"] is None
    assert (
        b.call("edit_fusion", op="keyframes", item=h, tool_name="T", input_id="Size", keys={"0": 1, "24": 2})["keys"]["24.0"]["status"] == "verified"
    )
    assert b.call("get_fusion", item=h, tool_name="T", inputs=["Size"])["values"]["Size"] == 1  # the curve wins over the fixed value
    assert b.call("edit_fusion", op="rename_tool", item=h, tool_name="M", new_name="M2")["renamed"]
    assert b.code("edit_fusion", op="delete_tool", item=h, tool_name="M2") == "CONFIRMATION_REQUIRED"
    assert b.call("edit_fusion", op="delete_tool", item=h, tool_name="M2", confirm=True)["deleted"]
    if index.available:
        assert b.code("edit_fusion", op="add_tool", item=h, tool_id="Text+") == "BAD_ARGUMENTS"


def test_render_queue(box: Any) -> None:
    b = box()
    b.call("set_render", folder=str(b.tmp / "r"), file_name="one")
    job = b.call("render_jobs", action="add")["job_id"]
    assert b.call("render_jobs", action="start", job_ids=[job])["started"]
    assert b.code("render_jobs", action="start", job_ids=[job]) == "CONFIRMATION_REQUIRED"  # the file is there now
    assert b.code("render_jobs", action="delete", job_ids=[job]) == "CONFIRMATION_REQUIRED"
    assert b.call("render_jobs", action="delete", job_ids=[job], confirm=True)["jobs_left"] == 0
    assert b.call("presets", kind="render", action="quick_export_off", name="n")["ok"]


def test_keys_and_menus(box: Any, no_real_screen: Any) -> None:
    b, w = box(), no_real_screen
    w.in_front = False
    assert b.code("keyboard_command", action="press", shortcut="Ctrl+B") == "CONFIRMATION_REQUIRED"
    assert b.code("keyboard_command", action="press", shortcut="Ctrl+B", confirm=True) == "UI_NOT_FOREGROUND" and w.log == []
    w.in_front = True
    assert b.call("keyboard_command", action="press", shortcut="Ctrl+B", confirm=True)["ok"] and w.log == ["Ctrl+B"]
    assert b.code("keyboard_command", action="press", shortcut="Ctrl+Banana", confirm=True) == "BAD_ARGUMENTS"
    for keys in ("Ctrl+Q", "ctrl + q", "Alt+F4"):
        assert b.code("keyboard_command", action="press", shortcut=keys, confirm=True) == "FEATURE_DISABLED", keys
    for path in (["DaVinci Resolve", "Quit DaVinci Resolve"], ["File", "Delete Project\u2026"], ["x", "Reset Preferences"]):
        assert b.code("menu", action="choose", path=path, confirm=True) == "FEATURE_DISABLED", path
    w.open_dialog = "Preferences"
    assert b.code("menu", action="choose", path=["Trim", "Razor"], confirm=True) == "RESOLVE_BUSY"
    w.open_dialog = ""
    assert b.code("menu", action="choose", path=["Trim", "Razor"]) == "CONFIRMATION_REQUIRED"
    lane = b.app.project.current.tracks["video"][0]

    def cut() -> None:
        lane[0].frames -= 1

    w.on_choose = cut
    done = b.call("menu", action="choose", path=["Trim", "Razor"], confirm=True)
    assert done["timeline_changed"] and done["verify"] == "verified", done
    w.on_choose = None
    assert b.call("menu", action="choose", path=["Trim", "Razor"], confirm=True)["verify"] == "unverifiable"
    b.app.project.rendering = 99
    b.app.broken["render_stuck"] = "yes"
    assert b.code("menu", action="choose", path=["Trim", "Razor"], confirm=True) == "RESOLVE_BUSY"


def test_shortcut_texts() -> None:
    from resolve_studio_mcp import screen

    assert screen.parse("Ctrl+Shift+B") == ([0x11, 0x10], 0x42) and screen.parse("Return") == ([], 0x0D)
    assert screen.parse("Ctrl++") == ([0x11, 0x10], 0xBB) and screen.parse("Numpad+Enter") == ([], 0x0D) and screen.parse("Numpad++") == ([], 0x6B)
    assert screen.parse("Ctrl+,") == ([0x11], 0xBC) and screen.parse("Numpad+5") == ([], 0x65) and screen.parse("Del") == ([], 0x2E)
    rows = screen.parse_keys("# note\nresolveQuit := Ctrl+Q\neditCut := Ctrl+X | Shift+Del\nnone := \n#off := F1\n")
    assert rows[1] == {"command": "editCut", "shortcuts": ["Ctrl+X", "Shift+Del"]} and rows[2]["shortcuts"] == [] and len(rows) == 3


def test_listing_shortcuts_needs_no_token_and_pressing_shows_the_key(box: Any) -> None:
    b = box()
    listed = b.envelope("keyboard_command", action="list", timeline=b.tl())
    assert listed["ok"] and "confirm_token" not in listed, listed
    plan = b.envelope("keyboard_command", action="press", shortcut="Ctrl+B", timeline=b.tl())
    assert plan["destructive"] and "Ctrl+B" in str(plan["result"]["plan"])


def test_fusion_actions(box: Any) -> None:
    b = box()
    item = b.item()
    b.call("fusion_comps", action="add", item=item)
    made = b.call("fusion_action", op="run", action="AddTool", args={"id": "Glow"}, item=item)
    assert made["verify"] == "verified" and made["added"], made
    assert b.code("fusion_action", op="run", action="Comp_Undo", item=item) == "CONFIRMATION_REQUIRED"
    gone = b.call("fusion_action", op="run", action="Comp_Undo", item=item, confirm=True)
    assert gone["removed"] == made["added"]
    assert b.call("fusion_action", op="run", action="View_Show", item=item)["verify"] == "unverifiable"
    assert b.code("fusion_action", op="run", action="Comp_Motion_Blur", item=item) == "CALL_FAILED"
    assert b.code("fusion_action", op="run", action="Nothing", item=item) == "NOT_FOUND"
    for bad in ("App_Quit", "RunScript", "Comp_Save", "License_Deactivate"):
        assert b.code("fusion_action", op="run", action=bad, item=item) == "FEATURE_DISABLED", bad
    assert b.code("fusion_action", op="run", action="AddTool", args={"id": ["x"]}, item=item) == "BAD_ARGUMENTS"


def test_a_command_without_a_key_borrows_one(box: Any, no_real_screen: Any) -> None:
    b, w = box(), no_real_screen
    mine = dict(b.app.key_presets)
    done = b.call("keyboard_command", action="press", command="markflagclearall", confirm=True)
    assert done["ok"] and done["key_was_borrowed"] and w.log == ["Ctrl+Alt+Shift+F11"], done  # F12 is in use
    assert b.app.key_presets == mine and b.app.keys_now == "Mine"
    assert not b.call("keyboard_command", action="press", command="editBladeRazor", confirm=True)["key_was_borrowed"]
    assert b.code("keyboard_command", action="press", command="resolveQuit", confirm=True) == "FEATURE_DISABLED"
    plan = b.envelope("keyboard_command", action="press", command="markFlagClearAll", timeline=b.tl())
    assert plan["destructive"] and b.app.key_presets == mine  # a dry run borrows nothing


def test_the_preset_comes_back_after_a_failure_or_a_crash(box: Any, no_real_screen: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp.toolsets import ui

    b, w = box(), no_real_screen
    mine = dict(b.app.key_presets)

    def broken(self: Any, combo: str) -> None:
        raise RuntimeError("the key sender failed")

    with monkeypatch.context() as m:
        m.setattr(w, "press", broken)
        assert not b.call("keyboard_command", action="press", command="markFlagClearAll", confirm=True)["ok"]
    assert b.app.key_presets == mine and b.app.keys_now == "Mine"
    # the program stopped between the change and the way back
    note = b.config.data_subdir("ui") / "keyboard_preset_to_restore.json"
    note.write_text('{"preset": "Mine"}', encoding="utf-8")
    b.app.key_presets[ui.TEMPORARY], b.app.keys_now = "x", ui.TEMPORARY
    assert b.call("keyboard_command", action="press", shortcut="Ctrl+B", confirm=True)["ok"]
    assert b.app.key_presets == mine and b.app.keys_now == "Mine" and not note.exists()


def test_a_key_that_resolve_does_not_take_is_never_pressed(box: Any, no_real_screen: Any) -> None:
    b, w = box(), no_real_screen
    b.app.ImportKeyboardPreset = lambda path, name=None: True  # says yes, does nothing
    assert b.code("keyboard_command", action="press", command="markFlagClearAll", confirm=True) == "CALL_FAILED" and w.log == []
    assert b.app.keys_now == "Mine"


def test_a_command_that_adds_a_marker_is_verified(box: Any, no_real_screen: Any) -> None:
    b, w = box(), no_real_screen
    tl = b.app.project.current
    w.on_choose = lambda: tl.AddMarker(7, "Blue", "x", "", 1)
    assert b.call("menu", action="choose", path=["Mark", "Add Marker"], confirm=True)["verify"] == "verified"


def test_file_apply_finds_the_way(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp.toolsets import color, files

    monkeypatch.setattr(color, "lut_folder", lambda: tmp_path / "LUT")
    monkeypatch.setattr(files, "template_folder", lambda: tmp_path / "Templates" / "Edit")
    b = box()
    item = b.item()
    cdl = tmp_path / "a.cdl"
    cdl.write_text(
        '<ColorDecisionList xmlns="urn:ASC:CDL:v1.2"><ColorDecision><ColorCorrection><SOPNode><Slope>1.1 1 0.9</Slope><Offset>0.01 0 0</Offset>'
        "<Power>1 1 1</Power></SOPNode><SatNode><Saturation>1.2</Saturation></SatNode></ColorCorrection></ColorDecision></ColorDecisionList>"
    )
    res = b.call("file_apply", path=str(cdl), item=item)
    assert res["kind"] == "cdl" and res["values"]["slope"] == [1.1, 1.0, 0.9] and res["results"]["cdl"]["status"] == "verified", res
    for bad in ("not xml", "<a/>", '<!DOCTYPE a [<!ENTITY x "y">]><a><Slope>1 1 1</Slope></a>', "<a><Slope>1 x 1</Slope></a>"):
        cdl.write_text(bad)
        assert b.code("file_apply", path=str(cdl), item=item) == "BAD_ARGUMENTS", bad
    lut = tmp_path / "l.cube"
    lut.write_text("x")
    assert b.code("file_apply", path=str(lut), item=item) == "CONFIRMATION_REQUIRED" and not (tmp_path / "LUT").exists()
    assert b.call("file_apply", path=str(lut), item=item, confirm=True)["results"]["lut"]["status"] == "verified"
    bundle = tmp_path / "t.drfx"
    bundle.write_bytes(b"zip")
    b.call("file_apply", path=str(bundle), confirm=True)
    assert (tmp_path / "Templates" / "t.drfx").is_file()
    macro = tmp_path / "m.setting"
    macro.write_text("{ Tools = { x = FuScript { } } }")
    assert b.code("file_apply", path=str(macro), item=item, confirm=True) == "FEATURE_DISABLED"
    macro.write_text("{ Tools = { Glow1 = Glow { } } }")
    done = b.call("file_apply", path=str(macro), item=item, confirm=True)
    assert done["ok"], done
    assert done["verify"] == "verified" and done["added"] == ["Glow1"] and Path(done["backup"]).is_file(), done
    assert b.code("file_apply", path=str(macro), item=item, confirm=True) == "BAD_ARGUMENTS"  # the name is taken now
    assert b.code("file_apply", path=str(tmp_path / "none.cube")) == "NOT_FOUND"
    odd = tmp_path / "x.xyz"
    odd.write_text("x")
    assert b.code("file_apply", path=str(odd)) == "BAD_ARGUMENTS"
    assert b.code("file_apply", kind="fairlight_preset", name="nope") == "NOT_FOUND"


def test_grade_library_puts_the_grade_back(box: Any) -> None:
    b = box()
    item = b.item()
    assert b.code("grade_library", action="apply", name="warm", item=item) == "NOT_FOUND"
    made = b.call("grade_library", action="build", item=item, confirm=True)
    assert made["verify"] == "verified" and len(made["made"]) == 7, made
    assert b.app.project.current.tracks["video"][0][0].versions[0] == ["Version 1"] and b.app.gallery.current.stills == []
    assert b.call("grade_library", action="list")["grades"]["warm"]["file_is_there"]
    assert b.call("grade_library", action="apply", name="warm", item=item, confirm=True)["applied"] == "warm"
    b.app.gallery_visible = False
    assert b.call("grade_library", action="build", item=item, confirm=True)["verify"] == "mismatch"


@pytest.mark.parametrize("modern", [False, True])
def test_project_database_actions_keep_their_contract(box: Any, modern: bool) -> None:
    from resolve_studio_mcp.index import CapabilityIndex

    b = box()
    b.rt._index = CapabilityIndex({})  # Simulate both builds without depending on the machine's stubs.
    absent = (
        ("GetCurrentDatabase", "GetDatabaseList", "SetCurrentDatabase")
        if modern
        else ("GetCurrentProjectLibrary", "GetProjectLibraryList", "SetCurrentProjectLibrary")
    )
    b.app.missing.update(f"ProjectManager.{name}" for name in absent)
    before = {"DbType": "Disk", "DbName": "Scratch"}
    listed = b.call("list_projects", what="databases")
    assert listed["current"] == before and listed["databases"] == [before]
    getters = ("GetCurrentProjectLibrary", "GetProjectLibraryList") if modern else ("GetCurrentDatabase", "GetDatabaseList")
    calls = {name for name, _ in b.app.log}
    assert {f"ProjectManager.{getter}" for getter in getters} <= calls
    assert not {f"ProjectManager.{method}" for method in absent} & calls
    target = {"DbType": "PostgreSQL", "DbName": "Fixture", "IpAddress": "127.0.0.1"}
    arguments = {"action": "set_database", "database": target}
    assert b.code("project_manager", **arguments) == "CONFIRMATION_REQUIRED"
    assert not any(name.startswith("ProjectManager.SetCurrent") for name, _ in b.app.log)
    assert b.call("project_manager", confirm=True, **arguments)["database"] == target
    method = "SetCurrentProjectLibrary" if modern else "SetCurrentDatabase"
    assert [name for name, _ in b.app.log if name.startswith("ProjectManager.SetCurrent")] == [f"ProjectManager.{method}"]
    if modern:
        assert b.code("project_manager", action="set_database", database={"DbType": "Cloud", "DbName": "Fixture"}) == "BAD_ARGUMENTS"


def test_an_imported_timeline_gets_a_free_name(box: Any, tmp_path: Path) -> None:
    b = box()
    (tmp_path / "Main.otio").write_text("x")
    (tmp_path / "cut.fcpxml").mkdir()
    (tmp_path / "cut.fcpxml" / "Info.fcpxml").write_text("x")
    taken = b.app.project.current.name
    (tmp_path / f"{taken}.otio").write_text("x")
    assert b.call("interchange", action="import", path=str(tmp_path / f"{taken}.otio"))["timeline"]["name"] == f"{taken} 2"
    assert b.call("interchange", action="import", path=str(tmp_path / "cut.fcpxml"))["timeline"]["name"] == "cut"
    (tmp_path / "empty.fcpxml").mkdir()
    assert b.code("interchange", action="import", path=str(tmp_path / "empty.fcpxml")) == "NOT_FOUND"


@pytest.mark.parametrize("version, protects_settings", [("21.2.0.6", False), ("21.2.1.6", True), ("21.3.0", True), ("unknown", False)])
@pytest.mark.parametrize("suffix", [".otio", ".drt"])
def test_timeline_import_preserves_project_settings_when_supported(
    box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: str, protects_settings: bool, suffix: str
) -> None:
    b = box()
    monkeypatch.setattr(b.app, "GetVersionString", lambda: version)
    pool = b.app.project.GetMediaPool()
    original = pool.ImportTimelineFromFile
    options = []

    def capture(path: str, opts: dict[str, Any] | None = None) -> Any:
        options.append(opts)
        return original(path, opts)

    monkeypatch.setattr(pool, "ImportTimelineFromFile", capture)
    source = tmp_path / f"RSMCP_import{suffix}"
    source.write_text("fixture")
    assert b.call("interchange", action="import", path=str(source), import_source_clips=False)["verify"] == "verified"
    expected = {"timelineName": "RSMCP_import", "importSourceClips": False} if suffix == ".otio" else {}
    if protects_settings:
        expected["setProjectSettings"] = False
    assert options == [expected or None]


def test_import_of_a_composition_asks_and_keeps_the_old_one(box: Any, tmp_path: Path) -> None:
    b = box()
    item = b.item()
    (tmp_path / "x.comp").write_text("{ Tools = ordered() { Blur1 = Blur { } } }")
    b.call("fusion_comps", action="add", item=item)
    assert b.code("fusion_comps", action="import", item=item, path=str(tmp_path / "x.comp")) == "CONFIRMATION_REQUIRED"
    done = b.call("fusion_comps", action="import", item=item, path=str(tmp_path / "x.comp"), confirm=True)
    assert done["verify"] == "verified" and Path(done["replaced_one_saved_at"]).is_file(), done


def test_fusion_text_files() -> None:
    from resolve_studio_mcp import settingfile
    from resolve_studio_mcp.errors import ResolveError

    comp = '{ Version = "x }", Prefs = { Tools = { Not = Me { } } }, Tools = ordered() { MediaIn1 = MediaIn { A = "a } b", }, MediaOut1 = MediaOut { } }, Views = { } }'
    macro = '{ Tools = ordered() { RS = Blur { Inputs = { S = Input { Value = 1, }, }, }, }, ActiveTool = "RS" }'
    assert settingfile.names(comp) == ["MediaIn1", "MediaOut1"] and settingfile.names(macro) == ["RS"]
    whole, new = settingfile.merge(comp, macro)
    assert new == ["RS"] and settingfile.names(whole) == ["MediaIn1", "MediaOut1", "RS"] and whole.endswith("Views = { } }")
    for bad in ("", "no braces", "{ Tools = {", "{ Views = { } }", "{ A = [[ never closed }"):
        with pytest.raises(ResolveError):
            settingfile.names(bad)
    with pytest.raises(ResolveError):
        settingfile.merge(comp, "{ Tools = { MediaIn1 = MediaIn { } } }")
    with pytest.raises(ResolveError):
        settingfile.merge(comp, "{ Tools = { } }")


def test_screen_actions_have_limits(box: Any, no_real_screen: Any) -> None:
    from resolve_studio_mcp.toolsets import ui

    b, w = box(), no_real_screen
    assert b.code("ui_screen", action="click", x=0.5, y=0.5) == "CONFIRMATION_REQUIRED" and w.log == []
    done = b.call("ui_screen", action="click", x=0.5, y=0.5, confirm=True)
    assert done["actions_left"] == ui.BUDGET - 1 and done["picture_changed"] > 0.5 and done["_images"]
    for keys in ("Ctrl+Q", "Alt+F4"):
        assert b.code("ui_screen", action="key", text=keys, confirm=True) == "FEATURE_DISABLED"
    for bad in ({"action": "type"}, {"action": "key"}, {"action": "scroll"}):
        assert b.code("ui_screen", confirm=True, **bad) == "BAD_ARGUMENTS"
    w.open_dialog = "Delete project?"
    assert b.code("ui_screen", action="click", x=0.5, y=0.5, confirm=True) == "RESOLVE_BUSY"
    w.open_dialog = ""
    w.in_front = False
    assert b.code("ui_screen", action="click", x=0.5, y=0.5, confirm=True) == "UI_NOT_FOREGROUND"
    w.in_front = True
    n = len(w.log)
    for _ in range(ui.BUDGET):
        last = b.call("ui_screen", action="scroll", x=0.5, y=0.5, amount=1, confirm=True)
        if not last["ok"]:
            break
    assert last["error"]["code"] == "FEATURE_DISABLED" and len(w.log) - n == ui.BUDGET - 1
    assert b.call("ui_look")["ok"]  # looking costs nothing
    assert b.code("ui_screen", action="more") == "CONFIRMATION_REQUIRED"
    assert b.call("ui_screen", action="more", confirm=True)["left"] == ui.BUDGET
    assert b.call("ui_screen", action="click", x=0.5, y=0.5, confirm=True)["ok"]


def test_fusion_call(box: Any) -> None:
    b = box()
    b.call("fusion_comps", action="add", item=b.item())
    b.call("edit_fusion", op="add_tool", tool_id="Transform", tool_name="Move", item=b.item())
    on = {"tool_name": "Move", "input_id": "Size", "item": b.item()}
    done = b.call("fusion_call", method="SetExpression", args=["sin(time/10)*0.5 + Transform1.Size"], **on)
    assert done["verify"] == "verified" and b.call("fusion_call", method="GetExpression", **on)["result"] == done["expression"], done
    assert b.call("fusion_call", method="SetExpression", args=[""], **on)["expression"] is None
    assert b.call("fusion_call", method="AddModifier", tool_name="Move", args=["Size", "Shake"], item=b.item())["added"] == ["Shake1"]
    for bad in (
        ":os.execute('calc')",
        "os.execute(1)",
        "app(1)",
        "comp.Execute(1)",
        "bmd.x(1)",
        "'a'",
        "a;b",
        "a[1]",
        "require(x)",
        "{1}",
        "x" * 500,
        "self.x",
        "Transform1.SaveSettings(1)",
    ):
        assert b.code("fusion_call", method="SetExpression", args=[bad], **on) == "BAD_ARGUMENTS", bad
    for m in ("Execute", "RunScript", "SaveAs", "Export", "Delete", "DoAction", "SetPrefs", "__class__"):
        assert b.code("fusion_call", method=m, item=b.item()) == "FEATURE_DISABLED", m
        assert b.code("fusion_call", method=m, tool_name="Move", item=b.item()) == "FEATURE_DISABLED", m
    assert b.code("fusion_call", method="GetExpression", tool_name="Move", input_id="Nope", item=b.item()) == "NOT_FOUND"
    assert b.code("fusion_call", method="GetExpression", input_id="Size", item=b.item()) == "BAD_ARGUMENTS"


def test_adding_a_loader_never_opens_a_window(box: Any) -> None:
    b = box()
    b.call("fusion_comps", action="add", item=b.item())
    assert b.call("edit_fusion", op="add_tool", tool_id="Loader", item=b.item())["added"] == ["Loader1"]
    assert b.call("edit_fusion", op="add_tool", tool_id="Blur", item=b.item())["ok"]  # it is unlocked again


def test_status_works_without_an_open_page(box: Any) -> None:
    """Resolve says None for the page while a window is open."""
    import asyncio

    import jsonschema

    b = box()
    b.app.page = None
    out = b.raw("status")
    tools = {t.name: t for t in asyncio.run(b.server.list_tools())}
    jsonschema.validate(out.structuredContent, tools["status"].outputSchema)
    jsonschema.validate(b.raw("state_snapshot").structuredContent, tools["state_snapshot"].outputSchema)


def load_dispatch(b: Any) -> Any:
    """The script as it would run inside Resolve."""
    from resolve_studio_mcp import dispatch

    space: dict[str, Any] = {"__name__": "dispatch"}
    exec(compile(dispatch.script_text(b.config), "rsmcp_dispatch", "exec"), space)  # noqa: S102 - our own file
    return space


def test_jobs_inside_resolve(box: Any, no_real_screen: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp import dispatch

    monkeypatch.setattr(dispatch, "scripts_folder", lambda: tmp_path / "Scripts")
    b, w = box(), no_real_screen
    assert b.code("run_inside", action="run") == "NOT_FOUND"
    assert b.code("run_inside", action="install") == "CONFIRMATION_REQUIRED" and not (tmp_path / "Scripts").exists()
    assert b.call("run_inside", action="install", confirm=True)["verify"] == "verified"
    space = load_dispatch(b)
    w.on_choose = lambda: space["main"](b.app)
    done = b.call("run_inside", action="run", confirm=True)
    assert done["ok"] and done["result"]["project"] == "MCP_TEST" and w.log[-1] == ("Workspace", "Scripts", "rsmcp_dispatch"), done
    b.call("fusion_comps", action="add", item=b.item())
    done = b.call("run_inside", action="run", job="fusion_action", args={"action": "AddTool", "values": {"id": "Glow"}}, confirm=True)
    assert done["result"]["added"], done
    for bad in ("License_Deactivate", "RunScript", ""):
        res = b.call("run_inside", action="run", job="fusion_action", args={"action": bad}, confirm=True)
        assert not res["ok"] and "not allowed" in res["error"]["message"], bad


def test_a_new_script_is_found_the_second_time(box: Any, no_real_screen: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp import dispatch
    from resolve_studio_mcp.errors import ResolveError

    monkeypatch.setattr(dispatch, "scripts_folder", lambda: tmp_path / "Scripts")
    monkeypatch.setattr("resolve_studio_mcp.toolsets.ui.time.sleep", lambda s: None)
    b, w, tries = box(), no_real_screen, []
    b.call("run_inside", action="install", confirm=True)
    space = load_dispatch(b)

    def choose() -> None:
        tries.append(1)
        if len(tries) == 1:
            raise ResolveError("NOT_FOUND", "There is no menu item.")
        space["main"](b.app)

    w.on_choose = choose
    assert b.call("run_inside", action="run", confirm=True)["ok"] and len(tries) == 2


def test_forged_old_and_foreign_jobs_are_refused(box: Any, tmp_path: Path) -> None:
    import time

    from resolve_studio_mcp import dispatch
    from resolve_studio_mcp.errors import ResolveError

    b = box()
    space = load_dispatch(b)
    place = dispatch.folder(b.config)
    secret = dispatch.key(b.config)

    def attempt(change: Any, **kw: Any) -> str:
        job_id = dispatch.put_job(b.config, kw.get("job", "ping"), {}, kw.get("project", "MCP_TEST"))
        f = place / "jobs" / f"{job_id}.json"
        data = json.loads(f.read_text(encoding="utf-8"))
        f.write_text(change(data) if change else json.dumps(data), encoding="utf-8")
        space["main"](b.app)
        assert not list((place / "jobs").glob("*.json"))  # a job is used up, also a bad one
        try:
            dispatch.answer(b.config, job_id, 0.3)
        except ResolveError as exc:
            return exc.message
        return "done"

    def edit(**values: Any) -> Any:
        def change(d: dict[str, Any]) -> str:
            d["body"].update(values)
            return json.dumps(d)

        return change

    def resign(**values: Any) -> Any:
        def change(d: dict[str, Any]) -> str:
            d["body"].update(values)
            d["sig"] = dispatch.signature(secret, d["body"])
            return json.dumps(d)

        return change

    assert attempt(None) == "done"
    assert "signature" in attempt(edit(job="page_tools"))
    assert "signature" in attempt(lambda d: json.dumps({**d, "sig": "0" * 64}))
    assert "too old" in attempt(resign(expires=time.time() - 60)) and "too old" in attempt(resign(expires=time.time() + 9999))
    assert "another project" in attempt(None, project="Client film")
    assert "no such job" in attempt(resign(job="system"))
    assert "failed" in attempt(lambda d: "not json") and "too large" in attempt(lambda d: json.dumps(d) + " " * 30000)
    space["main"](b.app)  # nothing waits: nothing happens
    answer = place / "done" / "a.json"
    answer.write_text(json.dumps({"body": {"ok": True, "result": {}}, "sig": "x"}), encoding="utf-8")
    with pytest.raises(ResolveError, match="signature"):
        dispatch.answer(b.config, "a", 0.3)


def test_screen_tools_are_off_without_permission(box: Any, no_real_screen: Any) -> None:
    b = box(enable_ui=False, enable_ui_look=False)
    for name in ("menu", "keyboard_command", "ui_locate", "ui_look", "ui_screen"):
        assert name not in b.server.specs, name


def test_dangerous_places_are_named() -> None:
    from resolve_studio_mcp import screen

    for bad in ("Delete", "Delete Project", "Overwrite", "Quit DaVinci Resolve", "Don't Save", "Reset All Grades and Nodes", "Deactivate License"):
        assert screen.DANGER.search(bad), bad
    for good in ("Play", "Lift", "Magic Mask", "Add Node", "Undeleted"):
        assert not screen.DANGER.search(good), good


def test_looking_and_a_dry_run_do_not_change_the_page(box: Any, no_real_screen: Any) -> None:
    b = box()
    b.app.page = "color"
    assert b.call("ui_look")["page"] == "color" and b.app.page == "color"  # looking never changes the page
    assert b.envelope("menu", action="list", path=["Edit"], page="edit", timeline=b.tl())["error"]["fix"].startswith("Open it first")
    assert b.app.page == "color"
    assert b.call("menu", action="choose", path=["Edit", "Razor"], page="edit", confirm=True)["ok"] and b.app.page == "edit"


@pytest.mark.parametrize("name", ["Cross Dissolve", "Glitch", "Smooth Cut"])
def test_a_transition_finds_its_own_category(name: str, box: Any) -> None:
    """Resolve refuses a transition with another category: the default never worked."""
    b = box()
    d = b.call("clip_effects", action="add_transition", item=b.item(), effect=name, duration=12)
    assert d["ok"] and d["transition"], d
    b.app.log.clear()
    assert b.code("clip_effects", action="add_transition", item=b.item(), effect="Glitch", category="audio") == "CALL_FAILED"


def test_a_file_that_is_in_the_pool_already_is_found_again(box: Any, tmp_path: Path) -> None:
    b, f = box(), tmp_path / "beat.wav"
    f.write_text("x")
    one = b.call("import_media", paths=[str(f)])
    again = b.call("import_media", paths=[str(f)])
    assert one["imported"] and not one["already_there"]
    assert again["imported"] == [] and again["not_imported"] == [] and again["already_there"][0]["handle"] == one["imported"][0]["handle"]


def test_hdr_files_are_named_at_import_with_the_fix(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Live 2026-12-16: iPhone HLG clips came out blown out in a Rec.709 timeline and nothing said why.
    from resolve_studio_mcp import mediacheck

    b, phone, plain = box(), tmp_path / "IMG_2182.mov", tmp_path / "intro.mp4"
    phone.write_text("x")
    plain.write_text("x")
    monkeypatch.setattr(mediacheck, "hdr_transfer", lambda p: "HLG" if p.name == "IMG_2182.mov" else None)
    out = b.call("import_media", paths=[str(phone), str(plain)])
    assert out["hdr_footage"] == [{"file": "IMG_2182.mov", "hdr": "HLG"}]
    assert "Input Color Space" in out["hdr_advice"] and "Rec.2100 HLG" in out["hdr_advice"]
    monkeypatch.setattr(mediacheck, "hdr_transfer", lambda p: None)
    assert "hdr_footage" not in b.call("import_media", paths=[str(plain)])


def test_a_fusion_script_that_runs_late_is_waited_for(box: Any) -> None:
    b = box()
    item = b.item()
    b.call("fusion_comps", action="add", item=item)
    d = b.call("run_fusion_script", code='comp:AddTool("Blur")', item=item, confirm=True)
    assert any(x.startswith("Blur") for x in d["tools"]), d


def test_resolve_21_2_1_bin_rename_decompose_and_remote_render(box: Any) -> None:
    """The methods Resolve 21.2.1 added, each read back."""
    b = box()
    out = b.call("manage_media", action="rename_bin", bins=["Day 1"], name="Day One")
    assert out["before"] == "Day 1" and out["name"]["status"] == "verified", out
    b.call("manage_media", action="create_bin", name="Taken", target="root")
    assert b.code("manage_media", action="rename_bin", bins=["Day One"], name="Taken") == "NAME_TAKEN"
    assert b.code("manage_media", action="rename_bin", bins=["Day One", "Taken"], name="X") == "BAD_ARGUMENTS"

    tl = b.app.project.current
    compound = tl.tracks["video"][0][0]
    clips_before = len(tl.tracks["video"][0])
    assert b.code("arrange_items", action="decompose", items=[f"ti:{compound.uid}"], timeline=b.tl()) == "CONFIRMATION_REQUIRED"
    out = b.call("arrange_items", action="decompose", items=[f"ti:{compound.uid}"], timeline=b.tl(), confirm=True)
    assert out["verify"] == "verified" and len(tl.tracks["video"][0]) == clips_before + 1, out
    assert ("TimelineItem.DecomposeInPlace", (False,)) in b.app.log

    b.call("set_render", folder=str(b.tmp / "r"), file_name="one")
    job = b.call("render_jobs", action="add")["job_id"]
    assert b.call("render_jobs", action="workstations")["workstations"] == ["render-node-1"]
    assert b.code("render_jobs", action="set_workstation", job_ids=[job], workstation="nobody") == "NOT_FOUND"
    assert b.code("render_jobs", action="set_workstation", job_ids=["no-such-job"], workstation="*") == "NOT_FOUND"
    out = b.call("render_jobs", action="set_workstation", job_ids=[job], workstation="render-node-1", confirm=True)
    assert out["set"][job]["status"] == "verified", out
    assert b.call("render_jobs", action="workstations")["jobs"][job] == "render-node-1"


def test_ui_look_sees_resolve_while_other_windows_are_in_front(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    # Live 2026-12-16: ui_look refused with UI_NOT_FOREGROUND whenever the person worked in another window.
    from PIL import Image

    from .fake_resolve import FakeWindow

    b = box()
    FakeWindow.in_front = False
    out = b.call("ui_look", region="timeline")
    assert out["ok"] and "background" in out["captured"], out
    FakeWindow.in_front, FakeWindow.over = True, ["Microsoft Edge"]
    assert "background" in b.call("ui_look")["captured"]
    FakeWindow.over = []
    assert b.call("ui_look")["captured"] == "front window"
    FakeWindow.in_front = False
    monkeypatch.setattr("resolve_studio_mcp.wincap.capture", lambda h: Image.new("RGB", (1600, 900), (0, 0, 0)))
    assert b.code("ui_look") == "UI_NOT_FOREGROUND"
    FakeWindow.in_front = True

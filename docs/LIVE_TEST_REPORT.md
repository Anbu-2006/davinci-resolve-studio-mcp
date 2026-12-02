# LIVE_TEST_REPORT

- Date: 2026-12-03 02:20
- Resolve: DaVinci Resolve Studio 21.2.0.6
- Python: 3.12.13
- System: Windows-11-10.0.26300-SP0
- Tools tried: 42 of 90

Counted by the script: PASS 52, FAIL 0, ERROR 0, N/A 0

| Test | Tool | Result | ms | Why |
|---|---|---|---|---|
| open timelines | state_snapshot | PASS | 108 |  |
| search | find | PASS | 27 |  |
| names of methods | capabilities | PASS | 25 |  |
| title templates | fusion_templates | PASS | 3 |  |
| looks | look_library | PASS | 2 |  |
| plan schema | edit_plan | PASS | 11 |  |
| connected to Studio | status | PASS | 12 |  |
| guide | guide | PASS | 3 |  |
| page | get_page | PASS | 2 |  |
| projects | list_projects | PASS | 29 |  |
| project settings | get_project_settings | PASS | 4 |  |
| drives | browse_storage | PASS | 11 |  |
| media pool | list_media | PASS | 60 |  |
| timelines | list_timelines | PASS | 27 |  |
| render options | get_render_info | PASS | 21 |  |
| formats | get_render_info | PASS | 7 |  |
| effects list | clip_effects | PASS | 7 |  |
| gallery | gallery | PASS | 28 |  |
| color groups | color_groups | PASS | 15 |  |
| photo albums | get_photos | PASS | 7 |  |
| backup | project_backup | PASS | 763 |  |
| new bin | manage_media | PASS | 78 |  |
| import | import_media | PASS | 73 |  |
| clip metadata | set_clip | PASS | 28 |  |
| rough cut | append_clips | PASS | 636 |  |
| timeline | get_timeline | PASS | 84 |  |
| markers | edit_markers | PASS | 320 |  |
| delete marker asks first | edit_markers | PASS | 282 |  |
| zoom | set_item | PASS | 303 |  |
| speed | set_item | PASS | 88 |  |
| CDL | set_grade | PASS | 49 |  |
| node label | set_grade | PASS | 60 |  |
| Fusion comp | fusion_comps | PASS | 62 |  |
| Fusion tool | edit_fusion | PASS | 63 |  |
| Fusion input | edit_fusion | PASS | 41 |  |
| effect | clip_effects | PASS | 84 |  |
| title | insert_element | PASS | 217 |  |
| picture of the viewer | export_current_frame | PASS | 147 |  |
| picture of a frame | export_frame | PASS | 237 |  |
| contact sheet | contact_sheet | PASS | 476 |  |
| export OTIO | interchange | PASS | 35 |  |
| vertical copy | reframe_timeline | PASS | 1812 |  |
| zoom with keyframes | clip_zoom | PASS | 446 |  |
| review pictures | review | PASS | 525 |  |
| snapshot | timeline_versions | PASS | 59 |  |
| report | export_execution_report | PASS | 2 |  |
| plan: dry run | edit_plan | PASS | 35 |  |
| plan: ten clips applied, original untouched | edit_plan | PASS | 1600 |  |
| other project is protected | project_manager | PASS | 2 | {"code": "PROJECT_NOT_ALLOWED", "message": "Project '__does_not_exist__' may not be changed (allowed: MCP_TEST).", "fix": "Add the project name to RESOLVE_STUDIO_MCP_PROJECTS and restart the server, o |
| render | render_timeline | PASS | 46026 |  |
| render goes on | render_timeline | PASS | 5251 |  |
| rendered file is there | render_timeline | PASS | 0 | {"status": "verified", "file": "~\\Documents\\resolve-studio-mcp\\renders\\rsmcp_021921.mp4", "bytes": 12069720, "media": {"seconds": 156.18, "video": "h264", "size": "1920x1080", "fps" |

## Measured behaviour

| What | Found |
|---|---|
| SetPosition with a plain number | ok=False null |
| SetPosition with {'startFrame'} | ok=True true |
| MoveItems with items and a position | ok=True true |
| append over an existing clip | ok=True [] |
| append over an existing clip: clips before and after | [3, 3] |
| ExportFrame at 0 | ok=True null |
| ExportFrame at the absolute start frame | ok=False null |
| SetProperties when keyframes exist | ok=True [] |
| ExportCurrentFrameAsStill | ok=True null |
| export for the import test | ok=True null |
| ImportTimelineFromFile with a name that exists | ok=False null |
| length of frames 0 to 24 (24 = our reading of endFrame is right) | "verified" |

## Tools not tried in this run (NOT RUN)

clip_thumbnail, grab_still, api_describe, call, presets, extras_packages, cloud_projects, clone_media, resolve_system, get_grade, apply_grade, grade_versions, luts, enhance_clips, async_jobs, open_page, set_project_settings, keyframe_mode, manage_timeline, manage_tracks, get_item, arrange_items, playhead, analyze_timeline, get_audio, measure_audio, edit_audio, insert_audio_at_playhead, generate_speech, get_fusion, fusion_tools, install_fusion_template, analyze, render_overlay, audio_premix, get_clip, get_markers, sync_clips, analyze_media, manage_photos, set_photo, photo_sheet, render_photos, set_render, render_jobs, plan_parts, batch, activate_toolset

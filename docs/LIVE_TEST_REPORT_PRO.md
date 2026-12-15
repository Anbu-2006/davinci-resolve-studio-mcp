# LIVE_TEST_REPORT_PRO (pro upgrade run, integration_test.py --write --render)

- Date: 2026-12-15 04:02
- Resolve: DaVinci Resolve Studio 21.2.1.7
- Python: 3.12.13
- System: Windows-11-10.0.26300-SP0
- Tools tried: 93 of 206

Counted by the script: PASS 165, FAIL 6, ERROR 1, N/A 0

| Test | Tool | Result | Read back | ms | Why |
|---|---|---|---|---|---|
| open timelines | state_snapshot | PASS |  | 109 |  |
| search | find | PASS |  | 24 |  |
| names of methods | capabilities | PASS |  | 2825 |  |
| title templates | fusion_templates | PASS |  | 3 |  |
| looks | look_library | PASS |  | 2 |  |
| plan schema | edit_plan | PASS |  | 10 |  |
| connected to Studio | status | PASS |  | 14 |  |
| guide | guide | PASS |  | 53 |  |
| page | get_page | PASS |  | 2 |  |
| projects | list_projects | PASS |  | 21 |  |
| project settings | get_project_settings | PASS |  | 4 |  |
| drives | browse_storage | PASS |  | 10 |  |
| media pool | list_media | PASS |  | 59 |  |
| timelines | list_timelines | PASS |  | 16 |  |
| render options | get_render_info | PASS |  | 404 |  |
| formats | get_render_info | PASS |  | 7 |  |
| effects list | clip_effects | PASS |  | 17 |  |
| gallery | gallery | PASS |  | 28 |  |
| color groups | color_groups | PASS |  | 15 |  |
| photo albums | get_photos | PASS |  | 7 |  |
| backup | project_backup | PASS |  | 347 |  |
| new bin | manage_media | PASS |  | 48 |  |
| import | import_media | PASS |  | 86 |  |
| clip metadata | set_clip | PASS | verified | 30 |  |
| rough cut | append_clips | PASS | verified | 690 |  |
| timeline | get_timeline | PASS |  | 82 |  |
| markers | edit_markers | PASS | verified | 260 |  |
| delete marker asks first | edit_markers | PASS | verified | 322 |  |
| zoom | set_item | PASS | verified | 249 |  |
| speed | set_item | PASS | verified | 81 |  |
| CDL | set_grade | PASS | verified | 53 |  |
| node label | set_grade | PASS | verified | 59 |  |
| Fusion comp | fusion_comps | PASS | verified | 80 |  |
| Fusion tool | edit_fusion | PASS |  | 60 |  |
| Fusion input | edit_fusion | PASS | verified | 43 |  |
| effect | clip_effects | PASS | verified | 125 |  |
| title | insert_element | PASS | verified | 242 |  |
| picture of the viewer | export_current_frame | PASS |  | 134 |  |
| picture of a frame | export_frame | PASS |  | 1384 |  |
| contact sheet | contact_sheet | PASS |  | 3125 |  |
| export OTIO | interchange | PASS |  | 51 |  |
| vertical copy | reframe_timeline | PASS | verified | 1169 |  |
| zoom with keyframes | clip_zoom | PASS | verified | 4094 |  |
| review pictures | review | ERROR |  | 239 | RuntimeError: Tool review has an output schema but did not return structured content |
| snapshot | timeline_versions | PASS |  | 49 |  |
| report | export_execution_report | PASS |  | 3 |  |
| plan: dry run | edit_plan | PASS |  | 23 |  |
| plan: ten clips applied, original untouched | edit_plan | PASS | verified | 1159 |  |
| other project is protected | project_manager | PASS |  | 3 | {"code": "PROJECT_NOT_ALLOWED", "message": "Project '__does_not_exist__' may not be changed (allowed: MCP_TEST).", "fix": "Add the project name to RESOLVE_STUDIO_MCP_PROJECTS and restart the server, o |
| pro: one frame with ROI (ExportFrame) | vision_inspect_frame | PASS |  | 991 |  |
| pro: beat strip (ExportThumbnails) | vision_beat_strip | PASS |  | 1280 |  |
| pro: find by unique id | resolve_by_uid | PASS |  | 10 |  |
| pro: safe copy | safe_duplicate_timeline | PASS | verified | 1837 |  |
| pro: a taken name gets _v2 (no dialog) | safe_duplicate_timeline | PASS | verified | 732 |  |
| pro: remove the copy it made | manage_timeline | PASS |  | 764 |  |
| pro: remove the copy it made | manage_timeline | PASS |  | 1458 |  |
| pro: OGraf placed with an exact range | insert_ograf_or_lottie | FAIL |  | 410 | {"code": "CALL_FAILED", "message": "Resolve did not import RSMCP-live-title.ograf.", "fix": "Check that this Resolve can read the file type (21.1.2+).", "retryable": false, "what": "Resolve did not im |
| pro: ProRes 4444 overlay placed | insert_ograf_or_lottie | FAIL |  | 76 | {"code": "CALL_FAILED", "message": "Resolve did not import RSMCP_alpha_overlay.mov.", "fix": "Check that this Resolve can read the file type (21.1.2+).", "retryable": false, "what": "Resolve did not i |
| pro: ffmpeg master at -14 LUFS, -1 dBTP | audio_master_ffmpeg | PASS |  | 770 |  |
| pro: segment audit (preview render) | vision_segment_audit | PASS |  | 25133 |  |
| pro: audited preview has a constant frame rate | vision_segment_audit | PASS |  | 0 |  |
| open page media | open_page | PASS |  | 377 |  |
| open page cut | open_page | PASS |  | 385 |  |
| open page edit | open_page | PASS |  | 171 |  |
| open page fusion | open_page | PASS |  | 733 |  |
| open page color | open_page | PASS |  | 1231 |  |
| open page fairlight | open_page | PASS |  | 372 |  |
| open page deliver | open_page | PASS |  | 81 |  |
| open page before | open_page | PASS |  | 4 |  |
| API: list | api_describe | PASS |  | 2 |  |
| API: one class | api_describe | PASS |  | 2 |  |
| API: one method | api_describe | PASS |  | 195 |  |
| Fusion tools: search | fusion_tools | PASS |  | 3 |  |
| Fusion tools: one | fusion_tools | PASS |  | 2 |  |
| system version | resolve_system | PASS |  | 68 |  |
| extras: list | extras_packages | PASS |  | 7 |  |
| copy status | clone_media | PASS |  | 7 |  |
| keyframe mode: read | keyframe_mode | PASS |  | 68 |  |
| presets: list layout | presets | PASS |  | 7 |  |
| presets: list keyboard | presets | PASS |  | 8 |  |
| presets: list preferences | presets | PASS |  | 8 |  |
| presets: list burn_in | presets | PASS |  | 6 |  |
| presets: list render | presets | PASS |  | 4 |  |
| presets: list project_settings | presets | PASS |  | 10 |  |
| job status transcribe | async_jobs | PASS |  | 7 |  |
| job status slate | async_jobs | PASS |  | 7 |  |
| job status scene_cuts | async_jobs | PASS |  | 8 |  |
| job status smart_reframe | async_jobs | PASS |  | 8 |  |
| job status subtitles | async_jobs | PASS |  | 9 |  |
| load a toolset | activate_toolset | PASS |  | 3 |  |
| bin | manage_media | PASS |  | 51 |  |
| import four files | import_media | PASS |  | 134 |  |
| clip details | get_clip | PASS |  | 57 |  |
| clip markers | get_markers | PASS |  | 4 |  |
| timeline with four clips | append_clips | PASS | verified | 725 |  |
| read four clips | get_timeline | PASS |  | 24 |  |
| project setting, same value | set_project_settings | PASS | verified | 263 |  |
| keyframe mode, same value | keyframe_mode | PASS | verified | 38 |  |
| timeline rename | manage_timeline | PASS | verified | 115 |  |
| timeline disable | manage_timeline | PASS | verified | 385 |  |
| timeline enable | manage_timeline | PASS | verified | 83 |  |
| timeline set_marks | manage_timeline | PASS |  | 293 |  |
| timeline clear_marks | manage_timeline | PASS |  | 83 |  |
| timeline duplicate | manage_timeline | PASS | verified | 576 |  |
| timeline switch | manage_timeline | PASS |  | 184 |  |
| timeline create | manage_timeline | PASS |  | 343 |  |
| playhead read | playhead | PASS |  | 11 |  |
| playhead move | playhead | PASS |  | 11 |  |
| track add | manage_tracks | PASS |  | 335 |  |
| track rename | manage_tracks | PASS |  | 277 |  |
| track lock | manage_tracks | PASS |  | 100 |  |
| track unlock | manage_tracks | PASS |  | 67 |  |
| track disable | manage_tracks | PASS |  | 80 |  |
| track enable | manage_tracks | PASS |  | 70 |  |
| track delete | manage_tracks | PASS |  | 99 |  |
| clip on the timeline | get_item | PASS |  | 268 |  |
| unlink | arrange_items | PASS |  | 299 |  |
| link | arrange_items | PASS |  | 95 |  |
| add take | arrange_items | PASS |  | 82 |  |
| select take | arrange_items | PASS |  | 74 |  |
| finalize take | arrange_items | PASS |  | 65 |  |
| copy attributes | arrange_items | PASS |  | 388 |  |
| compound clip | arrange_items | PASS |  | 291 |  |
| Fusion clip | arrange_items | PASS |  | 328 |  |
| delete gaps | arrange_items | PASS |  | 248 |  |
| batch reads | batch | PASS |  | 14 |  |
| call | call | PASS |  | 19 |  |
| grade: read | get_grade | PASS |  | 43 |  |
| grade: timeline | get_grade | PASS |  | 9 |  |
| grade version list | grade_versions | PASS |  | 12 |  |
| grade version add | grade_versions | PASS |  | 66 |  |
| grade version load | grade_versions | PASS |  | 75 |  |
| grade version rename | grade_versions | PASS |  | 62 |  |
| grade version back | grade_versions | PASS |  | 57 |  |
| grade version delete | grade_versions | PASS |  | 62 |  |
| grade auto_color | apply_grade | PASS |  | 3554 |  |
| grade auto_color_off | apply_grade | PASS | verified | 69 |  |
| grade auto_color_on | apply_grade | PASS | verified | 59 |  |
| grade clear_auto_color | apply_grade | PASS |  | 67 |  |
| grade reset_node_colors | apply_grade | PASS |  | 76 |  |
| grade reset | apply_grade | PASS |  | 78 |  |
| grade copy is refused first | apply_grade | PASS |  | 37 | {"code": "TRAP", "message": "Known problem 'copy-grades-replaces': CopyGrades replaces the whole grade of every target clip and keeps no version of the old one.", "fix": "Read the known limitation, an |
| LUTs: list | luts | PASS |  | 73 |  |
| LUTs: refresh | luts | PASS |  | 188 |  |
| LUT from grade | luts | PASS |  | 169 |  |
| grab still | grab_still | PASS | verified | 142 |  |
| clip thumbnail | clip_thumbnail | PASS |  | 12 |  |
| stabilize | enhance_clips | PASS |  | 355 |  |
| Fusion: read | get_fusion | PASS |  | 5 |  |
| sound: read | get_audio | PASS |  | 28 |  |
| sound: measure | measure_audio | PASS |  | 22 |  |
| sound: normalize | edit_audio | PASS |  | 84 |  |
| sound: voice isolation | edit_audio | PASS | verified | 1256 |  |
| sync: 3D needs videos | sync_clips | PASS |  | 31 | {"code": "CALL_FAILED", "message": "The 3D clip was not created.", "fix": "Give two videos, left and right, of the same size and length. Sounds do not work.", "retryable": false, "what": "The 3D clip  |
| sound at the playhead (known problem) | insert_audio_at_playhead | FAIL |  | 17 | {"code": "CALL_FAILED", "message": "Resolve refused Project.InsertAudioToCurrentTrackAtPlayhead (it returned False).", "fix": "Check the arguments, the open page, and that the track or clip is not loc |
| music under voice | audio_premix | PASS | verified | 807 |  |
| analysis: probe | analyze | PASS |  | 85 |  |
| analysis: silence | analyze | PASS |  | 1079 |  |
| analysis: loudness | analyze | PASS |  | 1052 |  |
| pieces of a plan | plan_parts | PASS |  | 19 |  |
| sound classification | analyze_media | PASS |  | 1780 |  |
| scene cuts | analyze_timeline | PASS |  | 1171 |  |
| photo album | manage_photos | PASS |  | 117 |  |
| photo: rating | set_photo | PASS | verified | 68 |  |
| photo: sheet | photo_sheet | PASS |  | 50 |  |
| photo: export settings | render_photos | FAIL |  | 25 | {"code": "CALL_FAILED", "message": "Resolve refused Project.SetPhotoRenderSettings (it returned False).", "fix": "Check the arguments, the open page, and that the track or clip is not locked.", "retry |
| photo album: delete | manage_photos | PASS |  | 107 |  |
| render settings | set_render | PASS |  | 216 |  |
| render queue: add | render_jobs | PASS |  | 148 |  |
| render queue: delete | render_jobs | PASS |  | 33 |  |
| render | render_timeline | FAIL |  | 2106 | {"code": "NOT_APPROVED", "message": "The user did not approve: another question is still open.", "fix": "Change it as the user wants, and ask again.", "retryable": false, "what": "The user did not app |
| rendered file is there | render_timeline | FAIL |  | 0 | {} |

## Measured behaviour

| What | Found |
|---|---|
| SetPosition with a plain number | ok=False null |
| SetPosition with {'startFrame'} | ok=True false |
| MoveItems with items and a position | ok=True false |
| append over an existing clip | ok=True ["added 'rsmcp_test.mov' on video1 at -17895--17870", "added 'rsmcp_test.mov' on audio1 at -17895--17870"] |
| append over an existing clip: clips before and after | [3, 4] |
| ExportFrame at 0 | ok=True null |
| ExportFrame at the absolute start frame | ok=False null |
| SetProperties when keyframes exist | ok=True [] |
| ExportCurrentFrameAsStill | ok=True null |
| export for the import test | ok=True null |
| ImportTimelineFromFile with a name that exists | ok=False null |
| length of frames 0 to 24 (24 = our reading of endFrame is right) | "verified" |

## Tools not tried in this run (NOT RUN)

acquire_find, acquire_status, acquire_install, acquire_uninstall, asset_credits, install_font, install_lut, generate_asset, retime_media, master_audio, external_render, check_guards, critique_edit, quality_gate, vision_selftest, confirm_selftest, client_diag, start_here, timeline_edit, gather_clips, render_in_place, planar_track, fusion_action, fusion_call, place_title, preview_animation, audit_motion, cut_review, audio_view, scopes, safe_zone, compare, start_preview_render, watch_render, routes, perform, perform_read, perform_write, file_apply, grade_library, edit_file, brief, edit_job, learn, run_recipe, set_keys, fusion_build, fusion_update, fusion_export_spec, animate, add_modifier, bulk_set, node_layout, duplicate_tool, save_macro, apply_drx_safe, begin_work_session, end_work_session, vision_title_bbox, files, files_change, jobs, media_tool, transcribe, packages, deliver, workbench_status, stop_all, audit, approvals, helpers, resolve_app, understand_footage, plan_edit, techniques, memory, handover, course, certify

## Tools left out on purpose (NOT RUN)

| Tool | Why |
|---|---|
| cloud_watch | sends a preview to Google Gemini: needs the person's own key, ALLOW_CLOUD_UPLOAD and their agreement |
| vision_capture_viewport | needs Resolve as the front window; the test never brings it to the front |
| render_alpha_overlay | needs HyperFrames, Remotion, Manim or Blender installed (live_pro reports N/A when missing) |
| cloud_projects | would change projects in the Blackmagic Cloud |
| generate_speech | needs a voice package that is downloaded first |
| render_overlay | needs HyperFrames and --screen |
| install_fusion_template | writes into your own template folder; only with --screen, and the file is removed again |
| run_fusion_script | free scripts are off; only with --screen |
| keyboard_command | key presses are off; only with --screen |
| start_resolve | only with --network |
| fetch_media | the network is off; only with --network |
| stock | the network is off; only with --network |

## Pro upgrade follow-up (same day, after fixes, DaVinci Resolve Studio 21.2.1.7, MCP_TEST)

The two placement FAILs and the review ERROR above were fixed (GAP 65-69) and tried again live on the same RSMCP timeline:

| Test | Tool | Result | Read back |
|---|---|---|---|
| OGraf package placed with an exact range (frame 180, 24 frames, video 2) | insert_ograf_or_lottie | PASS | verified; the graphic is visible in the timeline frame |
| ProRes 4444 overlay placed (frame 240, 12 frames, video 3), alpha mode Premultiplied | insert_ograf_or_lottie | PASS | verified; alpha mode verified |
| A taken spot is refused before any import | insert_ograf_or_lottie | PASS | WOULD_OVERLAP |
| review frames through the official MCP Python client | review | PASS | 1 picture, no schema error |

The final `render` rows above need the person's yes in the approval window (another question was still open); the AI never
answers it (R5). `vision_segment_audit` rendered and audited its preview without that question (a 3-30 s preview, not a final render).

## Full self-test, 2026-12-15 (DaVinci Resolve Studio 21.2.1.7, MCP_TEST)

`scripts/integration_test.py --write --render` (what `self_test` runs), seventh and last run after the fixes of GAP 70-75:

| Result | Count |
|---|---|
| PASS | 287 |
| FAIL | 2 (Resolve quirks: InsertAudioToCurrentTrackAtPlayhead and SetPhotoRenderSettings answer False) |
| N/A | 2 (the footage analysis waits for free memory: job + 2 GB spare, by design; plan_edit needs it) |
| NEEDS_PERSON | 3 (the render and the work session wait for the person's approval) |

Tools: 207 registered; 169 tried live; 17 left out on purpose (uploads, installs into the person's folders, the kill switch,
restarting Resolve, the test itself; each with its reason in the report); 22 switched off by the settings of the run (keys,
menus and the screen need ENABLE_UI with Resolve in front; downloads and tutorials need ENABLE_NETWORK).
Two runs ended Resolve on the way and were fixed or recorded: planar tracking a title (now refused) and a second H.264 preview
render out of memory (quirk h264-preview-out-of-memory).


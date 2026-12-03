# LIVE_TEST_REPORT

- Date: 2026-12-04 01:18
- Resolve: DaVinci Resolve Studio 21.2.0.6
- Python: 3.12.13
- System: Windows-11-10.0.26300-SP0
- Tools tried: 111 of 113

Counted by the script: PASS 215, FAIL 2, ERROR 0, N/A 0

| Test | Tool | Result | Read back | ms | Why |
|---|---|---|---|---|---|
| open timelines | state_snapshot | PASS |  | 119 |  |
| search | find | PASS |  | 105 |  |
| names of methods | capabilities | PASS |  | 500 |  |
| title templates | fusion_templates | PASS |  | 3 |  |
| looks | look_library | PASS |  | 3 |  |
| plan schema | edit_plan | PASS |  | 11 |  |
| connected to Studio | status | PASS |  | 12 |  |
| guide | guide | PASS |  | 4 |  |
| page | get_page | PASS |  | 3 |  |
| projects | list_projects | PASS |  | 23 |  |
| project settings | get_project_settings | PASS |  | 5 |  |
| drives | browse_storage | PASS |  | 13 |  |
| media pool | list_media | PASS |  | 184 |  |
| timelines | list_timelines | PASS |  | 27 |  |
| render options | get_render_info | PASS |  | 164 |  |
| formats | get_render_info | PASS |  | 9 |  |
| effects list | clip_effects | PASS |  | 9 |  |
| gallery | gallery | PASS |  | 33 |  |
| color groups | color_groups | PASS |  | 15 |  |
| photo albums | get_photos | PASS |  | 9 |  |
| backup | project_backup | PASS |  | 1218 |  |
| new bin | manage_media | PASS |  | 90 |  |
| import | import_media | PASS |  | 103 |  |
| clip metadata | set_clip | PASS | verified | 39 |  |
| rough cut | append_clips | PASS | verified | 807 |  |
| timeline | get_timeline | PASS |  | 97 |  |
| markers | edit_markers | PASS | verified | 338 |  |
| delete marker asks first | edit_markers | PASS | verified | 394 |  |
| zoom | set_item | PASS | verified | 329 |  |
| speed | set_item | PASS | verified | 96 |  |
| CDL | set_grade | PASS | verified | 61 |  |
| node label | set_grade | PASS | verified | 78 |  |
| Fusion comp | fusion_comps | PASS |  | 75 |  |
| Fusion tool | edit_fusion | PASS |  | 61 |  |
| Fusion input | edit_fusion | PASS | verified | 42 |  |
| effect | clip_effects | PASS | verified | 91 |  |
| title | insert_element | PASS | verified | 252 |  |
| picture of the viewer | export_current_frame | PASS |  | 146 |  |
| picture of a frame | export_frame | PASS |  | 236 |  |
| contact sheet | contact_sheet | PASS |  | 366 |  |
| export OTIO | interchange | PASS |  | 30 |  |
| vertical copy | reframe_timeline | PASS | verified | 2050 |  |
| zoom with keyframes | clip_zoom | PASS | verified | 457 |  |
| review pictures | review | PASS |  | 229 |  |
| snapshot | timeline_versions | PASS |  | 50 |  |
| report | export_execution_report | PASS |  | 3 |  |
| plan: dry run | edit_plan | PASS |  | 30 |  |
| plan: ten clips applied, original untouched | edit_plan | PASS | verified | 1733 |  |
| other project is protected | project_manager | PASS |  | 2 | {"code": "PROJECT_NOT_ALLOWED", "message": "Project '__does_not_exist__' may not be changed (allowed: MCP_TEST).", "fix": "Add the project name to RESOLVE_STUDIO_MCP_PROJECTS and restart the server, o |
| open page media | open_page | PASS |  | 247 |  |
| open page cut | open_page | PASS |  | 169 |  |
| open page edit | open_page | PASS |  | 176 |  |
| open page fusion | open_page | PASS |  | 1200 |  |
| open page color | open_page | PASS |  | 111 |  |
| open page fairlight | open_page | PASS |  | 92 |  |
| open page deliver | open_page | PASS |  | 131 |  |
| open page before | open_page | PASS |  | 95 |  |
| API: list | api_describe | PASS |  | 1 |  |
| API: one class | api_describe | PASS |  | 2 |  |
| API: one method | api_describe | PASS |  | 4 |  |
| Fusion tools: search | fusion_tools | PASS |  | 2 |  |
| Fusion tools: one | fusion_tools | PASS |  | 1 |  |
| system version | resolve_system | PASS |  | 39 |  |
| extras: list | extras_packages | PASS |  | 7 |  |
| copy status | clone_media | PASS |  | 7 |  |
| keyframe mode: read | keyframe_mode | PASS |  | 6 |  |
| presets: list layout | presets | PASS |  | 6 |  |
| presets: list keyboard | presets | PASS |  | 6 |  |
| presets: list preferences | presets | PASS |  | 6 |  |
| presets: list burn_in | presets | PASS |  | 169 |  |
| presets: list render | presets | PASS |  | 238 |  |
| presets: list project_settings | presets | PASS |  | 8 |  |
| job status transcribe | async_jobs | PASS |  | 6 |  |
| job status slate | async_jobs | PASS |  | 9 |  |
| job status scene_cuts | async_jobs | PASS |  | 7 |  |
| job status smart_reframe | async_jobs | PASS |  | 46 |  |
| job status subtitles | async_jobs | PASS |  | 19 |  |
| load a toolset | activate_toolset | PASS |  | 3 |  |
| bin | manage_media | PASS |  | 76 |  |
| import four files | import_media | PASS |  | 419 |  |
| clip details | get_clip | PASS |  | 60 |  |
| clip markers | get_markers | PASS |  | 3 |  |
| timeline with four clips | append_clips | PASS | verified | 634 |  |
| read four clips | get_timeline | PASS |  | 14 |  |
| project setting, same value | set_project_settings | PASS | verified | 323 |  |
| keyframe mode, same value | keyframe_mode | PASS | verified | 14 |  |
| timeline rename | manage_timeline | PASS | verified | 118 |  |
| timeline disable | manage_timeline | PASS | verified | 411 |  |
| timeline enable | manage_timeline | PASS | verified | 67 |  |
| timeline set_marks | manage_timeline | PASS |  | 360 |  |
| timeline clear_marks | manage_timeline | PASS |  | 89 |  |
| timeline duplicate | manage_timeline | PASS |  | 733 |  |
| timeline switch | manage_timeline | PASS |  | 7 |  |
| timeline create | manage_timeline | PASS |  | 434 |  |
| playhead read | playhead | PASS |  | 8 |  |
| playhead move | playhead | PASS |  | 12 |  |
| track add | manage_tracks | PASS |  | 357 |  |
| track rename | manage_tracks | PASS |  | 280 |  |
| track lock | manage_tracks | PASS |  | 65 |  |
| track unlock | manage_tracks | PASS |  | 71 |  |
| track disable | manage_tracks | PASS |  | 70 |  |
| track enable | manage_tracks | PASS |  | 76 |  |
| track delete | manage_tracks | PASS |  | 109 |  |
| clip on the timeline | get_item | PASS |  | 326 |  |
| unlink | arrange_items | PASS |  | 309 |  |
| link | arrange_items | PASS |  | 72 |  |
| add take | arrange_items | PASS |  | 90 |  |
| select take | arrange_items | PASS |  | 83 |  |
| finalize take | arrange_items | PASS |  | 63 |  |
| copy attributes | arrange_items | PASS |  | 540 |  |
| compound clip | arrange_items | PASS |  | 322 |  |
| Fusion clip | arrange_items | PASS |  | 361 |  |
| delete gaps | arrange_items | PASS |  | 278 |  |
| batch reads | batch | PASS |  | 9 |  |
| call | call | PASS |  | 8 |  |
| grade: read | get_grade | PASS |  | 46 |  |
| grade: timeline | get_grade | PASS |  | 8 |  |
| grade version list | grade_versions | PASS |  | 11 |  |
| grade version add | grade_versions | PASS |  | 59 |  |
| grade version load | grade_versions | PASS |  | 63 |  |
| grade version rename | grade_versions | PASS |  | 58 |  |
| grade version back | grade_versions | PASS |  | 56 |  |
| grade version delete | grade_versions | PASS |  | 57 |  |
| grade auto_color | apply_grade | PASS |  | 240 |  |
| grade auto_color_off | apply_grade | PASS | verified | 59 |  |
| grade auto_color_on | apply_grade | PASS | verified | 65 |  |
| grade clear_auto_color | apply_grade | PASS |  | 63 |  |
| grade reset_node_colors | apply_grade | PASS |  | 58 |  |
| grade reset | apply_grade | PASS |  | 67 |  |
| grade copy is refused first | apply_grade | PASS |  | 36 | {"code": "TRAP", "message": "Known problem 'copy-grades-replaces': CopyGrades replaces the whole grade of every target clip and keeps no version of the old one.", "fix": "Read the known limitation, an |
| LUTs: list | luts | PASS |  | 12 |  |
| LUTs: refresh | luts | PASS |  | 8 |  |
| LUT from grade | luts | PASS |  | 268 |  |
| grab still | grab_still | PASS | verified | 133 |  |
| clip thumbnail | clip_thumbnail | PASS |  | 11 |  |
| stabilize | enhance_clips | PASS |  | 534 |  |
| Fusion: read | get_fusion | PASS |  | 3 |  |
| sound: read | get_audio | PASS |  | 24 |  |
| sound: measure | measure_audio | PASS |  | 16 |  |
| sound: normalize | edit_audio | PASS |  | 80 |  |
| sound: voice isolation | edit_audio | PASS | verified | 254 |  |
| sync: 3D needs videos | sync_clips | PASS |  | 27 | {"code": "CALL_FAILED", "message": "The 3D clip was not created.", "fix": "Give two videos, left and right, of the same size and length. Sounds do not work.", "retryable": false} |
| sound at the playhead (known problem) | insert_audio_at_playhead | FAIL |  | 14 | {"code": "CALL_FAILED", "message": "Resolve refused Project.InsertAudioToCurrentTrackAtPlayhead (it returned False).", "fix": "Check the arguments, the open page, and that the track or clip is not loc |
| music under voice | audio_premix | PASS | verified | 729 |  |
| analysis: probe | analyze | PASS |  | 63 |  |
| analysis: silence | analyze | PASS |  | 3 |  |
| analysis: loudness | analyze | PASS |  | 4 |  |
| pieces of a plan | plan_parts | PASS |  | 22 |  |
| sound classification | analyze_media | PASS |  | 422 |  |
| scene cuts | analyze_timeline | PASS |  | 1162 |  |
| photo album | manage_photos | PASS |  | 107 |  |
| photo: rating | set_photo | PASS | verified | 68 |  |
| photo: sheet | photo_sheet | PASS |  | 45 |  |
| photo: export settings | render_photos | FAIL |  | 19 | {"code": "CALL_FAILED", "message": "Resolve refused Project.SetPhotoRenderSettings (it returned False).", "fix": "Check the arguments, the open page, and that the track or clip is not locked.", "retry |
| photo album: delete | manage_photos | PASS |  | 97 |  |
| render settings | set_render | PASS |  | 344 |  |
| render queue: add | render_jobs | PASS |  | 198 |  |
| render queue: delete | render_jobs | PASS |  | 42 |  |
| render | render_timeline | PASS | verified | 3127 |  |
| rendered file is there | render_timeline | PASS |  | 0 | {"status": "verified", "file": "~\\Documents\\resolve-studio-mcp\\renders\\rsmcp_011640.mp4", "bytes": 14394257, "media": {"seconds": 8.0, "video": "h264", "size": "1920x1080", "fps": " |
| open ways | routes | PASS |  | 212 |  |
| way: scripts - split | perform | PASS | verified | 481 |  |
| split: the two pieces meet | perform | PASS |  | 0 |  |
| way: keys - undo back to the snapshot | perform | PASS | verified | 3083 |  |
| undo: one clip again | perform | PASS |  | 0 |  |
| way: scripts built from parts - insert | timeline_edit | PASS | verified | 441 |  |
| insert: length | timeline_edit | PASS |  | 0 |  |
| collect clips by rule | gather_clips | PASS |  | 454 |  |
| way: scripts cannot cut a title, the razor key does | perform | PASS | verified | 1513 |  |
| way: file - build the grade files | grade_library | PASS | verified | 3069 |  |
| way: file - grade | grade_library | PASS | unverifiable | 371 |  |
| grade file black_white: picture difference 299.63 | grade_library | PASS |  | 0 |  |
| way: file - CDL | file_apply | PASS | verified | 67 |  |
| CDL file: picture difference 185.44 | file_apply | PASS |  | 0 |  |
| log LUTs | look_library | PASS | verified | 2466 |  |
| way: file - S-Log3 LUT | set_grade | PASS | verified | 62 |  |
| S-Log3 to Rec.709: picture difference 32.19 | set_grade | PASS |  | 0 |  |
| way: Fusion macro file | file_apply | PASS | verified | 98 |  |
| way: Fusion expression | fusion_call | PASS | verified | 92 |  |
| way: Fusion script | run_fusion_script | PASS |  | 1268 |  |
| template: the file is in Resolve's folder | install_fusion_template | PASS |  | 0 |  |
| brief: create | brief | PASS |  | 21 |  |
| brief: the AI alone cannot approve | brief | PASS |  | 0 |  |
| edit job: status | edit_job | PASS |  | 10 |  |
| edit job: nothing happens without the approval | edit_job | PASS |  | 0 |  |
| way: menu - razor | menu | PASS | verified | 1909 |  |
| menu razor: cut | menu | PASS |  | 0 |  |
| way: menu - undo | menu | PASS | verified | 1721 |  |
| way: key - razor | keyboard_command | PASS | verified | 1152 |  |
| key razor: cut | keyboard_command | PASS |  | 0 |  |
| install the script | run_inside | PASS | verified | 43 |  |
| way: signed job inside Resolve | run_inside | PASS | verified | 2285 |  |
| Fusion page action | fusion_action | PASS |  | 212 |  |
| look at the window | ui_look | PASS |  | 1531 |  |
| find parts by name | ui_locate | PASS |  | 1825 |  |
| way: screen - a key | ui_screen | PASS | verified | 1441 |  |
| way: screen - undo | ui_screen | PASS | verified | 1486 |  |
| way: outside - title (pil) | external_render | PASS | verified | 0 |  |
| title over the picture: picture difference 4.3 | external_render | PASS |  | 0 |  |
| second version | external_render | PASS | verified | 0 |  |
| way: outside - replace the version | manage_media | PASS |  | 85 |  |
| second version in the same place: picture difference 12.92 | external_render | PASS |  | 0 |  |
| transparent lower third | render_overlay | PASS | verified | 0 |  |
| way: outside - ffmpeg | external_render | PASS | verified | 0 |  |
| way: outside - hyperframes | external_render | PASS | verified | 0 |  |
| way: outside - blender | external_render | PASS | verified | 0 |  |
| way: outside - manim | external_render | PASS | verified | 0 |  |
| speed ramp (frames counted) | retime_media | PASS | verified | 0 |  |
| render in place | render_in_place | PASS | verified | 0 |  |
| render in place looks the same: picture difference 1.41 | render_in_place | PASS |  | 0 |  |
| start Resolve: says that it runs already | start_resolve | PASS |  | 204 |  |
| download: refused without the rights | fetch_media | PASS |  | 0 |  |
| download: refused from this computer's own network | fetch_media | PASS |  | 0 |  |
| download: file and licence | fetch_media | PASS |  | 0 |  |
| licence list | stock | PASS |  | 21 |  |
| credits | stock | PASS |  | 22 |  |
| stock: refused without a key | stock | PASS |  | 0 |  |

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

## Pictures before and after

The number is the mean difference of the exported frames (0 to 765).

![before and after](live_routes.jpg)

| What | Difference |
|---|---|
| grade file black_white | 299.63 |
| CDL file | 185.44 |
| S-Log3 to Rec.709 | 32.19 |
| title over the picture | 4.3 |
| second version in the same place | 12.92 |
| render in place looks the same | 1.41 |

## Tools not tried in this run (NOT RUN)

none

## Tools left out on purpose (NOT RUN)

| Tool | Why |
|---|---|
| cloud_projects | would change projects in the Blackmagic Cloud |
| generate_speech | needs a voice package that is downloaded first |

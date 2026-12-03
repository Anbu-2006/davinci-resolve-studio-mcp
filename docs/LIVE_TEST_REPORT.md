# LIVE_TEST_REPORT

- Date: 2026-12-03 23:45
- Resolve: DaVinci Resolve Studio 21.2.0.6
- Python: 3.12.13
- System: Windows-11-10.0.26300-SP0
- Tools tried: 104 of 110

Counted by the script: PASS 205, FAIL 1, ERROR 0, N/A 0

| Test | Tool | Result | Read back | ms | Why |
|---|---|---|---|---|---|
| open timelines | state_snapshot | PASS |  | 203 |  |
| search | find | PASS |  | 146 |  |
| names of methods | capabilities | PASS |  | 714 |  |
| title templates | fusion_templates | PASS |  | 3 |  |
| looks | look_library | PASS |  | 5 |  |
| plan schema | edit_plan | PASS |  | 14 |  |
| connected to Studio | status | PASS |  | 18 |  |
| guide | guide | PASS |  | 5 |  |
| page | get_page | PASS |  | 3 |  |
| projects | list_projects | PASS |  | 22 |  |
| project settings | get_project_settings | PASS |  | 6 |  |
| drives | browse_storage | PASS |  | 14 |  |
| media pool | list_media | PASS |  | 232 |  |
| timelines | list_timelines | PASS |  | 35 |  |
| render options | get_render_info | PASS |  | 469 |  |
| formats | get_render_info | PASS |  | 8 |  |
| effects list | clip_effects | PASS |  | 9 |  |
| gallery | gallery | PASS |  | 33 |  |
| color groups | color_groups | PASS |  | 18 |  |
| photo albums | get_photos | PASS |  | 10 |  |
| backup | project_backup | PASS |  | 808 |  |
| new bin | manage_media | PASS |  | 69 |  |
| import | import_media | PASS |  | 108 |  |
| clip metadata | set_clip | PASS | verified | 37 |  |
| rough cut | append_clips | PASS | verified | 643 |  |
| timeline | get_timeline | PASS |  | 67 |  |
| markers | edit_markers | PASS | verified | 397 |  |
| delete marker asks first | edit_markers | PASS | verified | 275 |  |
| zoom | set_item | PASS | verified | 295 |  |
| speed | set_item | PASS | verified | 94 |  |
| CDL | set_grade | PASS | verified | 70 |  |
| node label | set_grade | PASS | verified | 75 |  |
| Fusion comp | fusion_comps | PASS |  | 79 |  |
| Fusion tool | edit_fusion | PASS |  | 73 |  |
| Fusion input | edit_fusion | PASS | verified | 60 |  |
| effect | clip_effects | PASS | verified | 108 |  |
| title | insert_element | PASS | verified | 246 |  |
| picture of the viewer | export_current_frame | PASS |  | 192 |  |
| picture of a frame | export_frame | PASS |  | 145 |  |
| contact sheet | contact_sheet | PASS |  | 233 |  |
| export OTIO | interchange | PASS |  | 45 |  |
| vertical copy | reframe_timeline | PASS | verified | 1773 |  |
| zoom with keyframes | clip_zoom | PASS | verified | 422 |  |
| review pictures | review | PASS |  | 236 |  |
| snapshot | timeline_versions | PASS |  | 93 |  |
| report | export_execution_report | PASS |  | 4 |  |
| plan: dry run | edit_plan | PASS |  | 54 |  |
| plan: ten clips applied, original untouched | edit_plan | PASS | verified | 1714 |  |
| other project is protected | project_manager | PASS |  | 4 | {"code": "PROJECT_NOT_ALLOWED", "message": "Project '__does_not_exist__' may not be changed (allowed: MCP_TEST).", "fix": "Add the project name to RESOLVE_STUDIO_MCP_PROJECTS and restart the server, o |
| open page media | open_page | PASS |  | 378 |  |
| open page cut | open_page | PASS |  | 251 |  |
| open page edit | open_page | PASS |  | 95 |  |
| open page fusion | open_page | PASS |  | 1701 |  |
| open page color | open_page | PASS |  | 235 |  |
| open page fairlight | open_page | PASS |  | 475 |  |
| open page deliver | open_page | PASS |  | 113 |  |
| open page before | open_page | PASS |  | 86 |  |
| API: list | api_describe | PASS |  | 3 |  |
| API: one class | api_describe | PASS |  | 3 |  |
| API: one method | api_describe | PASS |  | 8 |  |
| Fusion tools: search | fusion_tools | PASS |  | 3 |  |
| Fusion tools: one | fusion_tools | PASS |  | 2 |  |
| system version | resolve_system | PASS |  | 34 |  |
| extras: list | extras_packages | PASS |  | 9 |  |
| copy status | clone_media | PASS |  | 10 |  |
| keyframe mode: read | keyframe_mode | PASS |  | 9 |  |
| presets: list layout | presets | PASS |  | 8 |  |
| presets: list keyboard | presets | PASS |  | 8 |  |
| presets: list preferences | presets | PASS |  | 7 |  |
| presets: list burn_in | presets | PASS |  | 281 |  |
| presets: list render | presets | PASS |  | 5 |  |
| presets: list project_settings | presets | PASS |  | 9 |  |
| job status transcribe | async_jobs | PASS |  | 8 |  |
| job status slate | async_jobs | PASS |  | 8 |  |
| job status scene_cuts | async_jobs | PASS |  | 10 |  |
| job status smart_reframe | async_jobs | PASS |  | 63 |  |
| job status subtitles | async_jobs | PASS |  | 9 |  |
| load a toolset | activate_toolset | PASS |  | 3 |  |
| bin | manage_media | PASS |  | 75 |  |
| import four files | import_media | PASS |  | 401 |  |
| clip details | get_clip | PASS |  | 78 |  |
| clip markers | get_markers | PASS |  | 5 |  |
| timeline with four clips | append_clips | PASS | verified | 547 |  |
| read four clips | get_timeline | PASS |  | 26 |  |
| project setting, same value | set_project_settings | PASS | verified | 435 |  |
| keyframe mode, same value | keyframe_mode | PASS | verified | 21 |  |
| timeline rename | manage_timeline | PASS | verified | 163 |  |
| timeline disable | manage_timeline | PASS | verified | 439 |  |
| timeline enable | manage_timeline | PASS | verified | 98 |  |
| timeline set_marks | manage_timeline | PASS |  | 317 |  |
| timeline clear_marks | manage_timeline | PASS |  | 123 |  |
| timeline duplicate | manage_timeline | PASS |  | 656 |  |
| timeline switch | manage_timeline | PASS |  | 11 |  |
| timeline create | manage_timeline | PASS |  | 1197 |  |
| playhead read | playhead | PASS |  | 11 |  |
| playhead move | playhead | PASS |  | 11 |  |
| track add | manage_tracks | PASS |  | 346 |  |
| track rename | manage_tracks | PASS |  | 358 |  |
| track lock | manage_tracks | PASS |  | 117 |  |
| track unlock | manage_tracks | PASS |  | 97 |  |
| track disable | manage_tracks | PASS |  | 106 |  |
| track enable | manage_tracks | PASS |  | 107 |  |
| track delete | manage_tracks | PASS |  | 118 |  |
| clip on the timeline | get_item | PASS |  | 376 |  |
| unlink | arrange_items | PASS |  | 363 |  |
| link | arrange_items | PASS |  | 131 |  |
| add take | arrange_items | PASS |  | 123 |  |
| select take | arrange_items | PASS |  | 143 |  |
| finalize take | arrange_items | PASS |  | 98 |  |
| copy attributes | arrange_items | PASS |  | 461 |  |
| compound clip | arrange_items | PASS |  | 290 |  |
| Fusion clip | arrange_items | PASS |  | 405 |  |
| delete gaps | arrange_items | PASS |  | 307 |  |
| batch reads | batch | PASS |  | 18 |  |
| call | call | PASS |  | 18 |  |
| grade: read | get_grade | PASS |  | 58 |  |
| grade: timeline | get_grade | PASS |  | 11 |  |
| grade version list | grade_versions | PASS |  | 18 |  |
| grade version add | grade_versions | PASS |  | 93 |  |
| grade version load | grade_versions | PASS |  | 89 |  |
| grade version rename | grade_versions | PASS |  | 107 |  |
| grade version back | grade_versions | PASS |  | 84 |  |
| grade version delete | grade_versions | PASS |  | 91 |  |
| grade auto_color | apply_grade | PASS |  | 1481 |  |
| grade auto_color_off | apply_grade | PASS | verified | 87 |  |
| grade auto_color_on | apply_grade | PASS | verified | 85 |  |
| grade clear_auto_color | apply_grade | PASS |  | 88 |  |
| grade reset_node_colors | apply_grade | PASS |  | 86 |  |
| grade reset | apply_grade | PASS |  | 102 |  |
| grade copy is refused first | apply_grade | PASS |  | 63 | {"code": "TRAP", "message": "Known problem 'copy-grades-replaces': CopyGrades replaces the whole grade of every target clip and keeps no version of the old one.", "fix": "Read the known limitation, an |
| LUTs: list | luts | PASS |  | 26 |  |
| LUTs: refresh | luts | PASS |  | 10 |  |
| LUT from grade | luts | PASS |  | 204 |  |
| grab still | grab_still | PASS | verified | 171 |  |
| clip thumbnail | clip_thumbnail | PASS |  | 15 |  |
| stabilize | enhance_clips | PASS |  | 427 |  |
| Fusion: read | get_fusion | PASS |  | 5 |  |
| sound: read | get_audio | PASS |  | 29 |  |
| sound: measure | measure_audio | PASS |  | 21 |  |
| sound: normalize | edit_audio | PASS |  | 101 |  |
| sound: voice isolation | edit_audio | PASS | verified | 631 |  |
| sync: 3D needs videos | sync_clips | PASS |  | 43 | {"code": "CALL_FAILED", "message": "The 3D clip was not created.", "fix": "Give two videos, left and right, of the same size and length. Sounds do not work.", "retryable": false} |
| sound at the playhead (known problem) | insert_audio_at_playhead | FAIL |  | 27 | {"code": "CALL_FAILED", "message": "Resolve refused Project.InsertAudioToCurrentTrackAtPlayhead (it returned False).", "fix": "Check the arguments, the open page, and that the track or clip is not loc |
| music under voice | audio_premix | PASS | verified | 824 |  |
| analysis: probe | analyze | PASS |  | 75 |  |
| analysis: silence | analyze | PASS |  | 5 |  |
| analysis: loudness | analyze | PASS |  | 5 |  |
| pieces of a plan | plan_parts | PASS |  | 18 |  |
| sound classification | analyze_media | PASS |  | 846 |  |
| scene cuts | analyze_timeline | PASS |  | 1220 |  |
| photo album | manage_photos | PASS |  | 143 |  |
| photo: rating | set_photo | PASS | verified | 85 |  |
| photo: sheet | photo_sheet | PASS |  | 67 |  |
| photo album: delete | manage_photos | PASS |  | 215 |  |
| render settings | set_render | PASS |  | 277 |  |
| render queue: add | render_jobs | PASS |  | 159 |  |
| render queue: delete | render_jobs | PASS |  | 47 |  |
| render | render_timeline | PASS | verified | 3321 |  |
| rendered file is there | render_timeline | PASS |  | 0 | {"status": "verified", "file": "~\\Documents\\resolve-studio-mcp\\renders\\rsmcp_234425.mp4", "bytes": 14414280, "media": {"seconds": 8.0, "video": "h264", "size": "1920x1080", "fps": " |
| open ways | routes | PASS |  | 255 |  |
| way: scripts - split | perform | PASS | verified | 481 |  |
| split: the two pieces meet | perform | PASS |  | 0 |  |
| way: keys - undo back to the snapshot | perform | PASS | verified | 3792 |  |
| undo: one clip again | perform | PASS |  | 0 |  |
| way: scripts built from parts - insert | timeline_edit | PASS | verified | 317 |  |
| insert: length | timeline_edit | PASS |  | 0 |  |
| collect clips by rule | gather_clips | PASS |  | 377 |  |
| way: scripts cannot cut a title, the razor key does | perform | PASS | verified | 1488 |  |
| way: file - build the grade files | grade_library | PASS | verified | 2729 |  |
| way: file - grade | grade_library | PASS | unverifiable | 239 |  |
| grade file black_white: picture difference 299.63 | grade_library | PASS |  | 0 |  |
| way: file - CDL | file_apply | PASS | verified | 55 |  |
| CDL file: picture difference 185.44 | file_apply | PASS |  | 0 |  |
| log LUTs | look_library | PASS | verified | 2518 |  |
| way: file - S-Log3 LUT | set_grade | PASS | verified | 64 |  |
| S-Log3 to Rec.709: picture difference 32.19 | set_grade | PASS |  | 0 |  |
| way: Fusion macro file | file_apply | PASS | verified | 103 |  |
| way: Fusion expression | fusion_call | PASS | verified | 93 |  |
| brief: create | brief | PASS |  | 27 |  |
| brief: the AI alone cannot approve | brief | PASS |  | 0 |  |
| edit job: status | edit_job | PASS |  | 11 |  |
| edit job: nothing happens without the approval | edit_job | PASS |  | 0 |  |
| way: menu - razor | menu | PASS | verified | 2027 |  |
| menu razor: cut | menu | PASS |  | 0 |  |
| way: menu - undo | menu | PASS | verified | 1678 |  |
| way: key - razor | keyboard_command | PASS | verified | 1101 |  |
| key razor: cut | keyboard_command | PASS |  | 0 |  |
| install the script | run_inside | PASS | verified | 48 |  |
| way: signed job inside Resolve | run_inside | PASS | verified | 2380 |  |
| Fusion page action | fusion_action | PASS |  | 165 |  |
| look at the window | ui_look | PASS |  | 1491 |  |
| find parts by name | ui_locate | PASS |  | 1728 |  |
| way: screen - a key | ui_screen | PASS | verified | 1437 |  |
| way: screen - undo | ui_screen | PASS | verified | 1429 |  |
| way: outside - title (pil) | external_render | PASS | verified | 0 |  |
| title over the picture: picture difference 4.3 | external_render | PASS |  | 0 |  |
| second version | external_render | PASS | verified | 0 |  |
| way: outside - replace the version | manage_media | PASS |  | 85 |  |
| second version in the same place: picture difference 12.92 | external_render | PASS |  | 0 |  |
| way: outside - ffmpeg | external_render | PASS | verified | 0 |  |
| way: outside - hyperframes | external_render | PASS | verified | 0 |  |
| way: outside - blender | external_render | PASS | verified | 0 |  |
| way: outside - manim | external_render | PASS | verified | 0 |  |
| speed ramp (frames counted) | retime_media | PASS | verified | 0 |  |
| render in place | render_in_place | PASS | verified | 0 |  |
| render in place looks the same: picture difference 1.41 | render_in_place | PASS |  | 0 |  |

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
| render_overlay | needs HyperFrames, which is not installed |
| render_photos | needs photos on the Photo page that a person chose |
| install_fusion_template | writes into your own template folder |
| start_resolve | Resolve is open already |
| fetch_media | the network is off |
| stock | the network is off |
| run_fusion_script | free scripts are off |

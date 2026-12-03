# LIVE_TEST_REPORT

- Date: 2026-12-03 18:56
- Resolve: DaVinci Resolve Studio 21.2.0.6
- Python: 3.12.13
- System: Windows-11-10.0.26300-SP0
- Tools tried: 101 of 107

Counted by the script: PASS 200, FAIL 1, ERROR 0, N/A 0

| Test | Tool | Result | Read back | ms | Why |
|---|---|---|---|---|---|
| open timelines | state_snapshot | PASS |  | 116 |  |
| search | find | PASS |  | 113 |  |
| names of methods | capabilities | PASS |  | 898 |  |
| title templates | fusion_templates | PASS |  | 4 |  |
| looks | look_library | PASS |  | 7 |  |
| plan schema | edit_plan | PASS |  | 19 |  |
| connected to Studio | status | PASS |  | 15 |  |
| guide | guide | PASS |  | 7 |  |
| page | get_page | PASS |  | 2 |  |
| projects | list_projects | PASS |  | 17 |  |
| project settings | get_project_settings | PASS |  | 6 |  |
| drives | browse_storage | PASS |  | 13 |  |
| media pool | list_media | PASS |  | 159 |  |
| timelines | list_timelines | PASS |  | 29 |  |
| render options | get_render_info | PASS |  | 23 |  |
| formats | get_render_info | PASS |  | 7 |  |
| effects list | clip_effects | PASS |  | 9 |  |
| gallery | gallery | PASS |  | 27 |  |
| color groups | color_groups | PASS |  | 13 |  |
| photo albums | get_photos | PASS |  | 7 |  |
| backup | project_backup | PASS |  | 770 |  |
| new bin | manage_media | PASS |  | 72 |  |
| import | import_media | PASS |  | 101 |  |
| clip metadata | set_clip | PASS | verified | 35 |  |
| rough cut | append_clips | PASS | verified | 1005 |  |
| timeline | get_timeline | PASS |  | 54 |  |
| markers | edit_markers | PASS | verified | 276 |  |
| delete marker asks first | edit_markers | PASS | verified | 321 |  |
| zoom | set_item | PASS | verified | 320 |  |
| speed | set_item | PASS | verified | 101 |  |
| CDL | set_grade | PASS | verified | 74 |  |
| node label | set_grade | PASS | verified | 79 |  |
| Fusion comp | fusion_comps | PASS |  | 95 |  |
| Fusion tool | edit_fusion | PASS |  | 97 |  |
| Fusion input | edit_fusion | PASS | verified | 67 |  |
| effect | clip_effects | PASS | verified | 112 |  |
| title | insert_element | PASS | verified | 260 |  |
| picture of the viewer | export_current_frame | PASS |  | 214 |  |
| picture of a frame | export_frame | PASS |  | 142 |  |
| contact sheet | contact_sheet | PASS |  | 243 |  |
| export OTIO | interchange | PASS |  | 44 |  |
| vertical copy | reframe_timeline | PASS | verified | 1540 |  |
| zoom with keyframes | clip_zoom | PASS | verified | 395 |  |
| review pictures | review | PASS |  | 244 |  |
| snapshot | timeline_versions | PASS |  | 86 |  |
| report | export_execution_report | PASS |  | 5 |  |
| plan: dry run | edit_plan | PASS |  | 59 |  |
| plan: ten clips applied, original untouched | edit_plan | PASS | verified | 1417 |  |
| other project is protected | project_manager | PASS |  | 4 | {"code": "PROJECT_NOT_ALLOWED", "message": "Project '__does_not_exist__' may not be changed (allowed: MCP_TEST).", "fix": "Add the project name to RESOLVE_STUDIO_MCP_PROJECTS and restart the server, o |
| open page media | open_page | PASS |  | 376 |  |
| open page cut | open_page | PASS |  | 262 |  |
| open page edit | open_page | PASS |  | 95 |  |
| open page fusion | open_page | PASS |  | 1675 |  |
| open page color | open_page | PASS |  | 241 |  |
| open page fairlight | open_page | PASS |  | 439 |  |
| open page deliver | open_page | PASS |  | 112 |  |
| open page before | open_page | PASS |  | 69 |  |
| API: list | api_describe | PASS |  | 2 |  |
| API: one class | api_describe | PASS |  | 3 |  |
| API: one method | api_describe | PASS |  | 14 |  |
| Fusion tools: search | fusion_tools | PASS |  | 2 |  |
| Fusion tools: one | fusion_tools | PASS |  | 2 |  |
| system version | resolve_system | PASS |  | 25 |  |
| extras: list | extras_packages | PASS |  | 8 |  |
| copy status | clone_media | PASS |  | 8 |  |
| keyframe mode: read | keyframe_mode | PASS |  | 7 |  |
| presets: list layout | presets | PASS |  | 8 |  |
| presets: list keyboard | presets | PASS |  | 242 |  |
| presets: list preferences | presets | PASS |  | 7 |  |
| presets: list burn_in | presets | PASS |  | 6 |  |
| presets: list render | presets | PASS |  | 4 |  |
| presets: list project_settings | presets | PASS |  | 9 |  |
| job status transcribe | async_jobs | PASS |  | 70 |  |
| job status slate | async_jobs | PASS |  | 9 |  |
| job status scene_cuts | async_jobs | PASS |  | 9 |  |
| job status smart_reframe | async_jobs | PASS |  | 9 |  |
| job status subtitles | async_jobs | PASS |  | 8 |  |
| load a toolset | activate_toolset | PASS |  | 4 |  |
| bin | manage_media | PASS |  | 96 |  |
| import four files | import_media | PASS |  | 390 |  |
| clip details | get_clip | PASS |  | 64 |  |
| clip markers | get_markers | PASS |  | 5 |  |
| timeline with four clips | append_clips | PASS | verified | 560 |  |
| read four clips | get_timeline | PASS |  | 23 |  |
| project setting, same value | set_project_settings | PASS | verified | 342 |  |
| keyframe mode, same value | keyframe_mode | PASS | verified | 19 |  |
| timeline rename | manage_timeline | PASS | verified | 116 |  |
| timeline disable | manage_timeline | PASS | verified | 426 |  |
| timeline enable | manage_timeline | PASS | verified | 87 |  |
| timeline set_marks | manage_timeline | PASS |  | 341 |  |
| timeline clear_marks | manage_timeline | PASS |  | 102 |  |
| timeline duplicate | manage_timeline | PASS |  | 615 |  |
| timeline switch | manage_timeline | PASS |  | 10 |  |
| timeline create | manage_timeline | PASS |  | 388 |  |
| playhead read | playhead | PASS |  | 11 |  |
| playhead move | playhead | PASS |  | 13 |  |
| track add | manage_tracks | PASS |  | 358 |  |
| track rename | manage_tracks | PASS |  | 295 |  |
| track lock | manage_tracks | PASS |  | 102 |  |
| track unlock | manage_tracks | PASS |  | 93 |  |
| track disable | manage_tracks | PASS |  | 87 |  |
| track enable | manage_tracks | PASS |  | 84 |  |
| track delete | manage_tracks | PASS |  | 126 |  |
| clip on the timeline | get_item | PASS |  | 335 |  |
| unlink | arrange_items | PASS |  | 326 |  |
| link | arrange_items | PASS |  | 104 |  |
| add take | arrange_items | PASS |  | 119 |  |
| select take | arrange_items | PASS |  | 98 |  |
| finalize take | arrange_items | PASS |  | 89 |  |
| copy attributes | arrange_items | PASS |  | 408 |  |
| compound clip | arrange_items | PASS |  | 271 |  |
| Fusion clip | arrange_items | PASS |  | 384 |  |
| delete gaps | arrange_items | PASS |  | 288 |  |
| batch reads | batch | PASS |  | 15 |  |
| call | call | PASS |  | 15 |  |
| grade: read | get_grade | PASS |  | 55 |  |
| grade: timeline | get_grade | PASS |  | 11 |  |
| grade version list | grade_versions | PASS |  | 17 |  |
| grade version add | grade_versions | PASS |  | 88 |  |
| grade version load | grade_versions | PASS |  | 84 |  |
| grade version rename | grade_versions | PASS |  | 73 |  |
| grade version back | grade_versions | PASS |  | 57 |  |
| grade version delete | grade_versions | PASS |  | 60 |  |
| grade auto_color | apply_grade | PASS |  | 1665 |  |
| grade auto_color_off | apply_grade | PASS | verified | 95 |  |
| grade auto_color_on | apply_grade | PASS | verified | 79 |  |
| grade clear_auto_color | apply_grade | PASS |  | 82 |  |
| grade reset_node_colors | apply_grade | PASS |  | 81 |  |
| grade reset | apply_grade | PASS |  | 84 |  |
| grade copy is refused first | apply_grade | PASS |  | 46 | {"code": "TRAP", "message": "Known problem 'copy-grades-replaces': CopyGrades replaces the whole grade of every target clip and keeps no version of the old one.", "fix": "Read the known limitation, an |
| LUTs: list | luts | PASS |  | 23 |  |
| LUTs: refresh | luts | PASS |  | 8 |  |
| LUT from grade | luts | PASS |  | 198 |  |
| grab still | grab_still | PASS | verified | 135 |  |
| clip thumbnail | clip_thumbnail | PASS |  | 11 |  |
| stabilize | enhance_clips | PASS |  | 389 |  |
| Fusion: read | get_fusion | PASS |  | 6 |  |
| sound: read | get_audio | PASS |  | 29 |  |
| sound: measure | measure_audio | PASS |  | 18 |  |
| sound: normalize | edit_audio | PASS |  | 89 |  |
| sound: voice isolation | edit_audio | PASS | verified | 372 |  |
| sync: 3D needs videos | sync_clips | PASS |  | 48 | {"code": "CALL_FAILED", "message": "The 3D clip was not created.", "fix": "Give two videos, left and right, of the same size and length. Sounds do not work.", "retryable": false} |
| sound at the playhead (known problem) | insert_audio_at_playhead | FAIL |  | 22 | {"code": "CALL_FAILED", "message": "Resolve refused Project.InsertAudioToCurrentTrackAtPlayhead (it returned False).", "fix": "Check the arguments, the open page, and that the track or clip is not loc |
| music under voice | audio_premix | PASS | verified | 1082 |  |
| analysis: probe | analyze | PASS |  | 96 |  |
| analysis: silence | analyze | PASS |  | 5 |  |
| analysis: loudness | analyze | PASS |  | 7 |  |
| pieces of a plan | plan_parts | PASS |  | 5 |  |
| sound classification | analyze_media | PASS |  | 967 |  |
| scene cuts | analyze_timeline | PASS |  | 1220 |  |
| photo album | manage_photos | PASS |  | 143 |  |
| photo: rating | set_photo | PASS | verified | 89 |  |
| photo: sheet | photo_sheet | PASS |  | 66 |  |
| photo album: delete | manage_photos | PASS |  | 133 |  |
| render settings | set_render | PASS |  | 261 |  |
| render queue: add | render_jobs | PASS |  | 156 |  |
| render queue: delete | render_jobs | PASS |  | 31 |  |
| render | render_timeline | PASS | verified | 3145 |  |
| rendered file is there | render_timeline | PASS |  | 0 | {"status": "verified", "file": "~\\Documents\\resolve-studio-mcp\\renders\\rsmcp_185454.mp4", "bytes": 14373828, "media": {"seconds": 8.0, "video": "h264", "size": "1920x1080", "fps": " |
| open ways | routes | PASS |  | 217 |  |
| way: scripts - split | perform | PASS | verified | 358 |  |
| split: the two pieces meet | perform | PASS |  | 0 |  |
| way: keys - undo back to the snapshot | perform | PASS | verified | 3273 |  |
| undo: one clip again | perform | PASS |  | 0 |  |
| way: scripts built from parts - insert | timeline_edit | PASS | verified | 295 |  |
| insert: length | timeline_edit | PASS |  | 0 |  |
| collect clips by rule | gather_clips | PASS |  | 236 |  |
| way: scripts cannot cut a title, the razor key does | perform | PASS | verified | 1440 |  |
| way: file - build the grade files | grade_library | PASS | verified | 2773 |  |
| way: file - grade | grade_library | PASS | unverifiable | 257 |  |
| grade file black_white: picture difference 299.63 | grade_library | PASS |  | 0 |  |
| way: file - CDL | file_apply | PASS | verified | 45 |  |
| CDL file: picture difference 185.44 | file_apply | PASS |  | 0 |  |
| log LUTs | look_library | PASS | verified | 2187 |  |
| way: file - S-Log3 LUT | set_grade | PASS | verified | 45 |  |
| S-Log3 to Rec.709: picture difference 32.19 | set_grade | PASS |  | 0 |  |
| way: Fusion macro file | file_apply | PASS | verified | 92 |  |
| way: menu - razor | menu | PASS | verified | 1977 |  |
| menu razor: cut | menu | PASS |  | 0 |  |
| way: menu - undo | menu | PASS | verified | 1671 |  |
| way: key - razor | keyboard_command | PASS | verified | 1105 |  |
| key razor: cut | keyboard_command | PASS |  | 0 |  |
| install the script | run_inside | PASS | verified | 22 |  |
| way: signed job inside Resolve | run_inside | PASS | verified | 2281 |  |
| Fusion page action | fusion_action | PASS |  | 139 |  |
| look at the window | ui_look | PASS |  | 1492 |  |
| find parts by name | ui_locate | PASS |  | 1689 |  |
| way: screen - a key | ui_screen | PASS | verified | 1386 |  |
| way: screen - undo | ui_screen | PASS | verified | 1397 |  |
| way: outside - title (pil) | external_render | PASS | verified | 0 |  |
| title over the picture: picture difference 4.3 | external_render | PASS |  | 0 |  |
| second version | external_render | PASS | verified | 0 |  |
| way: outside - replace the version | manage_media | PASS |  | 77 |  |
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

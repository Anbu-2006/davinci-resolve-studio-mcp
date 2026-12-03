# LIVE_TEST_REPORT

- Date: 2026-12-03 12:55
- Resolve: DaVinci Resolve Studio 21.2.0.6
- Python: 3.12.13
- System: Windows-11-10.0.26300-SP0
- Tools tried: 84 of 90

Counted by the script: PASS 157, FAIL 1, ERROR 0, N/A 0

| Test | Tool | Result | Read back | ms | Why |
|---|---|---|---|---|---|
| open timelines | state_snapshot | PASS |  | 156 |  |
| search | find | PASS |  | 64 |  |
| names of methods | capabilities | PASS |  | 26 |  |
| title templates | fusion_templates | PASS |  | 4 |  |
| looks | look_library | PASS |  | 2 |  |
| plan schema | edit_plan | PASS |  | 19 |  |
| connected to Studio | status | PASS |  | 13 |  |
| guide | guide | PASS |  | 114 |  |
| page | get_page | PASS |  | 2 |  |
| projects | list_projects | PASS |  | 20 |  |
| project settings | get_project_settings | PASS |  | 4 |  |
| drives | browse_storage | PASS |  | 12 |  |
| media pool | list_media | PASS |  | 107 |  |
| timelines | list_timelines | PASS |  | 44 |  |
| render options | get_render_info | PASS |  | 19 |  |
| formats | get_render_info | PASS |  | 8 |  |
| effects list | clip_effects | PASS |  | 10 |  |
| gallery | gallery | PASS |  | 38 |  |
| color groups | color_groups | PASS |  | 16 |  |
| photo albums | get_photos | PASS |  | 8 |  |
| backup | project_backup | PASS |  | 1089 |  |
| new bin | manage_media | PASS |  | 77 |  |
| import | import_media | PASS |  | 89 |  |
| clip metadata | set_clip | PASS | verified | 33 |  |
| rough cut | append_clips | PASS | verified | 964 |  |
| timeline | get_timeline | PASS |  | 74 |  |
| markers | edit_markers | PASS | verified | 279 |  |
| delete marker asks first | edit_markers | PASS | verified | 242 |  |
| zoom | set_item | PASS | verified | 272 |  |
| speed | set_item | PASS | verified | 74 |  |
| CDL | set_grade | PASS | verified | 54 |  |
| node label | set_grade | PASS | verified | 57 |  |
| Fusion comp | fusion_comps | PASS |  | 69 |  |
| Fusion tool | edit_fusion | PASS |  | 54 |  |
| Fusion input | edit_fusion | PASS | verified | 39 |  |
| effect | clip_effects | PASS | verified | 91 |  |
| title | insert_element | PASS | verified | 270 |  |
| picture of the viewer | export_current_frame | PASS |  | 177 |  |
| picture of a frame | export_frame | PASS |  | 154 |  |
| contact sheet | contact_sheet | PASS |  | 291 |  |
| export OTIO | interchange | PASS |  | 38 |  |
| vertical copy | reframe_timeline | PASS | verified | 1532 |  |
| zoom with keyframes | clip_zoom | PASS | verified | 371 |  |
| review pictures | review | PASS |  | 314 |  |
| snapshot | timeline_versions | PASS |  | 60 |  |
| report | export_execution_report | PASS |  | 4 |  |
| plan: dry run | edit_plan | PASS |  | 52 |  |
| plan: ten clips applied, original untouched | edit_plan | PASS | verified | 1324 |  |
| other project is protected | project_manager | PASS |  | 2 | {"code": "PROJECT_NOT_ALLOWED", "message": "Project '__does_not_exist__' may not be changed (allowed: MCP_TEST).", "fix": "Add the project name to RESOLVE_STUDIO_MCP_PROJECTS and restart the server, o |
| open page media | open_page | PASS |  | 336 |  |
| open page cut | open_page | PASS |  | 259 |  |
| open page edit | open_page | PASS |  | 92 |  |
| open page fusion | open_page | PASS |  | 1624 |  |
| open page color | open_page | PASS |  | 210 |  |
| open page fairlight | open_page | PASS |  | 394 |  |
| open page deliver | open_page | PASS |  | 108 |  |
| open page before | open_page | PASS |  | 63 |  |
| API: list | api_describe | PASS |  | 2 |  |
| API: one class | api_describe | PASS |  | 2 |  |
| API: one method | api_describe | PASS |  | 81 |  |
| Fusion tools: search | fusion_tools | PASS |  | 2 |  |
| Fusion tools: one | fusion_tools | PASS |  | 1 |  |
| system version | resolve_system | PASS |  | 207 |  |
| extras: list | extras_packages | PASS |  | 7 |  |
| copy status | clone_media | PASS |  | 6 |  |
| keyframe mode: read | keyframe_mode | PASS |  | 7 |  |
| presets: list layout | presets | PASS |  | 62 |  |
| presets: list keyboard | presets | PASS |  | 9 |  |
| presets: list preferences | presets | PASS |  | 8 |  |
| presets: list burn_in | presets | PASS |  | 7 |  |
| presets: list render | presets | PASS |  | 4 |  |
| presets: list project_settings | presets | PASS |  | 10 |  |
| job status transcribe | async_jobs | PASS |  | 7 |  |
| job status slate | async_jobs | PASS |  | 7 |  |
| job status scene_cuts | async_jobs | PASS |  | 7 |  |
| job status smart_reframe | async_jobs | PASS |  | 8 |  |
| job status subtitles | async_jobs | PASS |  | 8 |  |
| load a toolset | activate_toolset | PASS |  | 2 |  |
| bin | manage_media | PASS |  | 78 |  |
| import four files | import_media | PASS |  | 381 |  |
| clip details | get_clip | PASS |  | 60 |  |
| clip markers | get_markers | PASS |  | 3 |  |
| timeline with four clips | append_clips | PASS | verified | 522 |  |
| read four clips | get_timeline | PASS |  | 14 |  |
| project setting, same value | set_project_settings | PASS | verified | 318 |  |
| keyframe mode, same value | keyframe_mode | PASS | verified | 20 |  |
| timeline rename | manage_timeline | PASS | verified | 91 |  |
| timeline disable | manage_timeline | PASS | verified | 374 |  |
| timeline enable | manage_timeline | PASS | verified | 59 |  |
| timeline set_marks | manage_timeline | PASS |  | 287 |  |
| timeline clear_marks | manage_timeline | PASS |  | 70 |  |
| timeline duplicate | manage_timeline | PASS |  | 571 |  |
| timeline switch | manage_timeline | PASS |  | 9 |  |
| timeline create | manage_timeline | PASS |  | 330 |  |
| playhead read | playhead | PASS |  | 8 |  |
| playhead move | playhead | PASS |  | 8 |  |
| track add | manage_tracks | PASS |  | 309 |  |
| track rename | manage_tracks | PASS |  | 278 |  |
| track lock | manage_tracks | PASS |  | 90 |  |
| track unlock | manage_tracks | PASS |  | 54 |  |
| track disable | manage_tracks | PASS |  | 71 |  |
| track enable | manage_tracks | PASS |  | 58 |  |
| track delete | manage_tracks | PASS |  | 77 |  |
| clip on the timeline | get_item | PASS |  | 296 |  |
| unlink | arrange_items | PASS |  | 284 |  |
| link | arrange_items | PASS |  | 66 |  |
| add take | arrange_items | PASS |  | 69 |  |
| select take | arrange_items | PASS |  | 70 |  |
| finalize take | arrange_items | PASS |  | 71 |  |
| copy attributes | arrange_items | PASS |  | 388 |  |
| compound clip | arrange_items | PASS |  | 238 |  |
| Fusion clip | arrange_items | PASS |  | 333 |  |
| delete gaps | arrange_items | PASS |  | 254 |  |
| batch reads | batch | PASS |  | 9 |  |
| call | call | PASS |  | 12 |  |
| grade: read | get_grade | PASS |  | 44 |  |
| grade: timeline | get_grade | PASS |  | 8 |  |
| grade version list | grade_versions | PASS |  | 13 |  |
| grade version add | grade_versions | PASS |  | 64 |  |
| grade version load | grade_versions | PASS |  | 59 |  |
| grade version rename | grade_versions | PASS |  | 52 |  |
| grade version back | grade_versions | PASS |  | 47 |  |
| grade version delete | grade_versions | PASS |  | 55 |  |
| grade auto_color | apply_grade | PASS |  | 3593 |  |
| grade auto_color_off | apply_grade | PASS | verified | 54 |  |
| grade auto_color_on | apply_grade | PASS | verified | 49 |  |
| grade clear_auto_color | apply_grade | PASS |  | 54 |  |
| grade reset_node_colors | apply_grade | PASS |  | 54 |  |
| grade reset | apply_grade | PASS |  | 60 |  |
| grade copy is refused first | apply_grade | PASS |  | 32 | {"code": "TRAP", "message": "Known problem 'copy-grades-replaces': CopyGrades replaces the whole grade of every target clip and keeps no version of the old one.", "fix": "Read the known limitation, an |
| LUTs: list | luts | PASS |  | 11 |  |
| LUTs: refresh | luts | PASS |  | 7 |  |
| LUT from grade | luts | PASS |  | 163 |  |
| grab still | grab_still | PASS | verified | 133 |  |
| clip thumbnail | clip_thumbnail | PASS |  | 11 |  |
| stabilize | enhance_clips | PASS |  | 406 |  |
| Fusion: read | get_fusion | PASS |  | 4 |  |
| sound: read | get_audio | PASS |  | 22 |  |
| sound: measure | measure_audio | PASS |  | 28 |  |
| sound: normalize | edit_audio | PASS |  | 65 |  |
| sound: voice isolation | edit_audio | PASS | verified | 183 |  |
| sync: 3D needs videos | sync_clips | PASS |  | 32 | {"code": "CALL_FAILED", "message": "The 3D clip was not created.", "fix": "Give two videos, left and right, of the same size and length. Sounds do not work.", "retryable": false} |
| sound at the playhead (known problem) | insert_audio_at_playhead | FAIL |  | 14 | {"code": "CALL_FAILED", "message": "Resolve refused Project.InsertAudioToCurrentTrackAtPlayhead (it returned False).", "fix": "Check the arguments, the open page, and that the track or clip is not loc |
| music under voice | audio_premix | PASS | verified | 2229 |  |
| analysis: probe | analyze | PASS |  | 78 |  |
| analysis: silence | analyze | PASS |  | 17 |  |
| analysis: loudness | analyze | PASS |  | 13 |  |
| pieces of a plan | plan_parts | PASS |  | 4 |  |
| scene cuts | analyze_timeline | PASS |  | 2176 |  |
| photo album | manage_photos | PASS |  | 132 |  |
| photo: rating | set_photo | PASS | verified | 62 |  |
| photo: sheet | photo_sheet | PASS |  | 45 |  |
| photo album: delete | manage_photos | PASS |  | 97 |  |
| render settings | set_render | PASS |  | 270 |  |
| render queue: add | render_jobs | PASS |  | 166 |  |
| render queue: delete | render_jobs | PASS |  | 39 |  |
| render | render_timeline | PASS | verified | 4451 |  |
| rendered file is there | render_timeline | PASS |  | 0 | {"status": "verified", "file": "~\\Documents\\resolve-studio-mcp\\renders\\rsmcp_125513.mp4", "bytes": 14386163, "media": {"seconds": 8.0, "video": "h264", "size": "1920x1080", "fps": " |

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

analyze_media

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
| keyboard_command | key presses are off |
| run_fusion_script | free scripts are off |

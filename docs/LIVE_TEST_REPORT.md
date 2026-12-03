# LIVE_TEST_REPORT

- Date: 2026-12-03 13:08
- Resolve: DaVinci Resolve Studio 21.2.0.6
- Python: 3.12.13
- System: Windows-11-10.0.26300-SP0
- Tools tried: 85 of 90

Counted by the script: PASS 158, FAIL 1, ERROR 0, N/A 0

| Test | Tool | Result | Read back | ms | Why |
|---|---|---|---|---|---|
| open timelines | state_snapshot | PASS |  | 139 |  |
| search | find | PASS |  | 75 |  |
| names of methods | capabilities | PASS |  | 124 |  |
| title templates | fusion_templates | PASS |  | 3 |  |
| looks | look_library | PASS |  | 2 |  |
| plan schema | edit_plan | PASS |  | 10 |  |
| connected to Studio | status | PASS |  | 11 |  |
| guide | guide | PASS |  | 3 |  |
| page | get_page | PASS |  | 2 |  |
| projects | list_projects | PASS |  | 18 |  |
| project settings | get_project_settings | PASS |  | 4 |  |
| drives | browse_storage | PASS |  | 12 |  |
| media pool | list_media | PASS |  | 112 |  |
| timelines | list_timelines | PASS |  | 50 |  |
| render options | get_render_info | PASS |  | 247 |  |
| formats | get_render_info | PASS |  | 9 |  |
| effects list | clip_effects | PASS |  | 8 |  |
| gallery | gallery | PASS |  | 30 |  |
| color groups | color_groups | PASS |  | 14 |  |
| photo albums | get_photos | PASS |  | 8 |  |
| backup | project_backup | PASS |  | 1163 |  |
| new bin | manage_media | PASS |  | 54 |  |
| import | import_media | PASS |  | 91 |  |
| clip metadata | set_clip | PASS | verified | 32 |  |
| rough cut | append_clips | PASS | verified | 648 |  |
| timeline | get_timeline | PASS |  | 83 |  |
| markers | edit_markers | PASS | verified | 185 |  |
| delete marker asks first | edit_markers | PASS | verified | 264 |  |
| zoom | set_item | PASS | verified | 266 |  |
| speed | set_item | PASS | verified | 93 |  |
| CDL | set_grade | PASS | verified | 59 |  |
| node label | set_grade | PASS | verified | 71 |  |
| Fusion comp | fusion_comps | PASS |  | 75 |  |
| Fusion tool | edit_fusion | PASS |  | 53 |  |
| Fusion input | edit_fusion | PASS | verified | 44 |  |
| effect | clip_effects | PASS | verified | 69 |  |
| title | insert_element | PASS | verified | 229 |  |
| picture of the viewer | export_current_frame | PASS |  | 159 |  |
| picture of a frame | export_frame | PASS |  | 177 |  |
| contact sheet | contact_sheet | PASS |  | 336 |  |
| export OTIO | interchange | PASS |  | 34 |  |
| vertical copy | reframe_timeline | PASS | verified | 1645 |  |
| zoom with keyframes | clip_zoom | PASS | verified | 367 |  |
| review pictures | review | PASS |  | 296 |  |
| snapshot | timeline_versions | PASS |  | 52 |  |
| report | export_execution_report | PASS |  | 2 |  |
| plan: dry run | edit_plan | PASS |  | 55 |  |
| plan: ten clips applied, original untouched | edit_plan | PASS | verified | 1336 |  |
| other project is protected | project_manager | PASS |  | 3 | {"code": "PROJECT_NOT_ALLOWED", "message": "Project '__does_not_exist__' may not be changed (allowed: MCP_TEST).", "fix": "Add the project name to RESOLVE_STUDIO_MCP_PROJECTS and restart the server, o |
| open page media | open_page | PASS |  | 165 |  |
| open page cut | open_page | PASS |  | 80 |  |
| open page edit | open_page | PASS |  | 101 |  |
| open page fusion | open_page | PASS |  | 1174 |  |
| open page color | open_page | PASS |  | 95 |  |
| open page fairlight | open_page | PASS |  | 101 |  |
| open page deliver | open_page | PASS |  | 118 |  |
| open page before | open_page | PASS |  | 89 |  |
| API: list | api_describe | PASS |  | 2 |  |
| API: one class | api_describe | PASS |  | 2 |  |
| API: one method | api_describe | PASS |  | 3 |  |
| Fusion tools: search | fusion_tools | PASS |  | 2 |  |
| Fusion tools: one | fusion_tools | PASS |  | 2 |  |
| system version | resolve_system | PASS |  | 32 |  |
| extras: list | extras_packages | PASS |  | 7 |  |
| copy status | clone_media | PASS |  | 7 |  |
| keyframe mode: read | keyframe_mode | PASS |  | 6 |  |
| presets: list layout | presets | PASS |  | 7 |  |
| presets: list keyboard | presets | PASS |  | 6 |  |
| presets: list preferences | presets | PASS |  | 133 |  |
| presets: list burn_in | presets | PASS |  | 5 |  |
| presets: list render | presets | PASS |  | 3 |  |
| presets: list project_settings | presets | PASS |  | 33 |  |
| job status transcribe | async_jobs | PASS |  | 8 |  |
| job status slate | async_jobs | PASS |  | 6 |  |
| job status scene_cuts | async_jobs | PASS |  | 67 |  |
| job status smart_reframe | async_jobs | PASS |  | 7 |  |
| job status subtitles | async_jobs | PASS |  | 6 |  |
| load a toolset | activate_toolset | PASS |  | 2 |  |
| bin | manage_media | PASS |  | 50 |  |
| import four files | import_media | PASS |  | 351 |  |
| clip details | get_clip | PASS |  | 58 |  |
| clip markers | get_markers | PASS |  | 3 |  |
| timeline with four clips | append_clips | PASS | verified | 556 |  |
| read four clips | get_timeline | PASS |  | 13 |  |
| project setting, same value | set_project_settings | PASS | verified | 347 |  |
| keyframe mode, same value | keyframe_mode | PASS | verified | 14 |  |
| timeline rename | manage_timeline | PASS | verified | 95 |  |
| timeline disable | manage_timeline | PASS | verified | 382 |  |
| timeline enable | manage_timeline | PASS | verified | 64 |  |
| timeline set_marks | manage_timeline | PASS |  | 291 |  |
| timeline clear_marks | manage_timeline | PASS |  | 73 |  |
| timeline duplicate | manage_timeline | PASS |  | 545 |  |
| timeline switch | manage_timeline | PASS |  | 7 |  |
| timeline create | manage_timeline | PASS |  | 352 |  |
| playhead read | playhead | PASS |  | 8 |  |
| playhead move | playhead | PASS |  | 8 |  |
| track add | manage_tracks | PASS |  | 333 |  |
| track rename | manage_tracks | PASS |  | 274 |  |
| track lock | manage_tracks | PASS |  | 64 |  |
| track unlock | manage_tracks | PASS |  | 73 |  |
| track disable | manage_tracks | PASS |  | 67 |  |
| track enable | manage_tracks | PASS |  | 60 |  |
| track delete | manage_tracks | PASS |  | 82 |  |
| clip on the timeline | get_item | PASS |  | 255 |  |
| unlink | arrange_items | PASS |  | 289 |  |
| link | arrange_items | PASS |  | 69 |  |
| add take | arrange_items | PASS |  | 76 |  |
| select take | arrange_items | PASS |  | 69 |  |
| finalize take | arrange_items | PASS |  | 65 |  |
| copy attributes | arrange_items | PASS |  | 369 |  |
| compound clip | arrange_items | PASS |  | 245 |  |
| Fusion clip | arrange_items | PASS |  | 362 |  |
| delete gaps | arrange_items | PASS |  | 260 |  |
| batch reads | batch | PASS |  | 9 |  |
| call | call | PASS |  | 9 |  |
| grade: read | get_grade | PASS |  | 44 |  |
| grade: timeline | get_grade | PASS |  | 9 |  |
| grade version list | grade_versions | PASS |  | 11 |  |
| grade version add | grade_versions | PASS |  | 58 |  |
| grade version load | grade_versions | PASS |  | 59 |  |
| grade version rename | grade_versions | PASS |  | 60 |  |
| grade version back | grade_versions | PASS |  | 52 |  |
| grade version delete | grade_versions | PASS |  | 60 |  |
| grade auto_color | apply_grade | PASS |  | 216 |  |
| grade auto_color_off | apply_grade | PASS | verified | 62 |  |
| grade auto_color_on | apply_grade | PASS | verified | 51 |  |
| grade clear_auto_color | apply_grade | PASS |  | 59 |  |
| grade reset_node_colors | apply_grade | PASS |  | 59 |  |
| grade reset | apply_grade | PASS |  | 69 |  |
| grade copy is refused first | apply_grade | PASS |  | 33 | {"code": "TRAP", "message": "Known problem 'copy-grades-replaces': CopyGrades replaces the whole grade of every target clip and keeps no version of the old one.", "fix": "Read the known limitation, an |
| LUTs: list | luts | PASS |  | 10 |  |
| LUTs: refresh | luts | PASS |  | 8 |  |
| LUT from grade | luts | PASS |  | 190 |  |
| grab still | grab_still | PASS | verified | 129 |  |
| clip thumbnail | clip_thumbnail | PASS |  | 11 |  |
| stabilize | enhance_clips | PASS |  | 344 |  |
| Fusion: read | get_fusion | PASS |  | 4 |  |
| sound: read | get_audio | PASS |  | 22 |  |
| sound: measure | measure_audio | PASS |  | 17 |  |
| sound: normalize | edit_audio | PASS |  | 79 |  |
| sound: voice isolation | edit_audio | PASS | verified | 163 |  |
| sync: 3D needs videos | sync_clips | PASS |  | 28 | {"code": "CALL_FAILED", "message": "The 3D clip was not created.", "fix": "Give two videos, left and right, of the same size and length. Sounds do not work.", "retryable": false} |
| sound at the playhead (known problem) | insert_audio_at_playhead | FAIL |  | 14 | {"code": "CALL_FAILED", "message": "Resolve refused Project.InsertAudioToCurrentTrackAtPlayhead (it returned False).", "fix": "Check the arguments, the open page, and that the track or clip is not loc |
| music under voice | audio_premix | PASS | verified | 706 |  |
| analysis: probe | analyze | PASS |  | 59 |  |
| analysis: silence | analyze | PASS |  | 9 |  |
| analysis: loudness | analyze | PASS |  | 10 |  |
| pieces of a plan | plan_parts | PASS |  | 4 |  |
| sound classification | analyze_media | PASS |  | 1036 |  |
| scene cuts | analyze_timeline | PASS |  | 1150 |  |
| photo album | manage_photos | PASS |  | 129 |  |
| photo: rating | set_photo | PASS | verified | 65 |  |
| photo: sheet | photo_sheet | PASS |  | 51 |  |
| photo album: delete | manage_photos | PASS |  | 101 |  |
| render settings | set_render | PASS |  | 254 |  |
| render queue: add | render_jobs | PASS |  | 154 |  |
| render queue: delete | render_jobs | PASS |  | 34 |  |
| render | render_timeline | PASS | verified | 3195 |  |
| rendered file is there | render_timeline | PASS |  | 0 | {"status": "verified", "file": "~\\Documents\\resolve-studio-mcp\\renders\\rsmcp_130758.mp4", "bytes": 14421618, "media": {"seconds": 8.0, "video": "h264", "size": "1920x1080", "fps": " |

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
| keyboard_command | key presses are off |
| run_fusion_script | free scripts are off |

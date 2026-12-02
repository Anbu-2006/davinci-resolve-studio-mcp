# LIVE_TEST_REPORT

- Date: 2026-12-03 02:30
- Resolve: DaVinci Resolve Studio 21.2.0.6
- Python: 3.12.13
- System: Windows-11-10.0.26300-SP0
- Tools tried: 83 of 90

Counted by the script: PASS 155, FAIL 2, ERROR 0, N/A 0

| Test | Tool | Result | Read back | ms | Why |
|---|---|---|---|---|---|
| open timelines | state_snapshot | PASS |  | 127 |  |
| search | find | PASS |  | 49 |  |
| names of methods | capabilities | PASS |  | 24 |  |
| title templates | fusion_templates | PASS |  | 3 |  |
| looks | look_library | PASS |  | 2 |  |
| plan schema | edit_plan | PASS |  | 11 |  |
| connected to Studio | status | PASS |  | 13 |  |
| guide | guide | PASS |  | 4 |  |
| page | get_page | PASS |  | 3 |  |
| projects | list_projects | PASS |  | 20 |  |
| project settings | get_project_settings | PASS |  | 4 |  |
| drives | browse_storage | PASS |  | 13 |  |
| media pool | list_media | PASS |  | 87 |  |
| timelines | list_timelines | PASS |  | 37 |  |
| render options | get_render_info | PASS |  | 210 |  |
| formats | get_render_info | PASS |  | 8 |  |
| effects list | clip_effects | PASS |  | 7 |  |
| gallery | gallery | PASS |  | 28 |  |
| color groups | color_groups | PASS |  | 16 |  |
| photo albums | get_photos | PASS |  | 8 |  |
| backup | project_backup | PASS |  | 1015 |  |
| new bin | manage_media | PASS |  | 81 |  |
| import | import_media | PASS |  | 79 |  |
| clip metadata | set_clip | PASS | verified | 34 |  |
| rough cut | append_clips | PASS | verified | 628 |  |
| timeline | get_timeline | PASS |  | 83 |  |
| markers | edit_markers | PASS | verified | 290 |  |
| delete marker asks first | edit_markers | PASS | verified | 313 |  |
| zoom | set_item | PASS | verified | 300 |  |
| speed | set_item | PASS | verified | 106 |  |
| CDL | set_grade | PASS | verified | 51 |  |
| node label | set_grade | PASS | verified | 59 |  |
| Fusion comp | fusion_comps | PASS |  | 64 |  |
| Fusion tool | edit_fusion | PASS |  | 55 |  |
| Fusion input | edit_fusion | PASS | verified | 44 |  |
| effect | clip_effects | PASS | verified | 91 |  |
| title | insert_element | PASS | verified | 239 |  |
| picture of the viewer | export_current_frame | PASS |  | 146 |  |
| picture of a frame | export_frame | PASS |  | 282 |  |
| contact sheet | contact_sheet | PASS |  | 525 |  |
| export OTIO | interchange | PASS |  | 46 |  |
| vertical copy | reframe_timeline | PASS | verified | 1835 |  |
| zoom with keyframes | clip_zoom | PASS | verified | 431 |  |
| review pictures | review | PASS |  | 496 |  |
| snapshot | timeline_versions | PASS |  | 60 |  |
| report | export_execution_report | PASS |  | 3 |  |
| plan: dry run | edit_plan | PASS |  | 45 |  |
| plan: ten clips applied, original untouched | edit_plan | PASS | verified | 1769 |  |
| other project is protected | project_manager | PASS |  | 2 | {"code": "PROJECT_NOT_ALLOWED", "message": "Project '__does_not_exist__' may not be changed (allowed: MCP_TEST).", "fix": "Add the project name to RESOLVE_STUDIO_MCP_PROJECTS and restart the server, o |
| open page media | open_page | PASS |  | 164 |  |
| open page cut | open_page | PASS |  | 78 |  |
| open page edit | open_page | PASS |  | 103 |  |
| open page fusion | open_page | PASS |  | 1186 |  |
| open page color | open_page | PASS |  | 105 |  |
| open page fairlight | open_page | PASS |  | 82 |  |
| open page deliver | open_page | PASS |  | 116 |  |
| open page before | open_page | PASS |  | 64 |  |
| API: list | api_describe | PASS |  | 1 |  |
| API: one class | api_describe | PASS |  | 2 |  |
| API: one method | api_describe | PASS |  | 3 |  |
| Fusion tools: search | fusion_tools | PASS |  | 2 |  |
| Fusion tools: one | fusion_tools | PASS |  | 1 |  |
| system version | resolve_system | PASS |  | 26 |  |
| extras: list | extras_packages | PASS |  | 8 |  |
| copy status | clone_media | PASS |  | 9 |  |
| keyframe mode: read | keyframe_mode | PASS |  | 121 |  |
| presets: list layout | presets | PASS |  | 8 |  |
| presets: list keyboard | presets | PASS |  | 7 |  |
| presets: list preferences | presets | PASS |  | 6 |  |
| presets: list burn_in | presets | PASS |  | 6 |  |
| presets: list render | presets | PASS |  | 91 |  |
| presets: list project_settings | presets | PASS |  | 10 |  |
| job status transcribe | async_jobs | PASS |  | 7 |  |
| job status slate | async_jobs | PASS |  | 7 |  |
| job status scene_cuts | async_jobs | PASS |  | 7 |  |
| job status smart_reframe | async_jobs | PASS |  | 8 |  |
| job status subtitles | async_jobs | PASS |  | 8 |  |
| load a toolset | activate_toolset | PASS |  | 2 |  |
| bin | manage_media | PASS |  | 80 |  |
| import four files | import_media | PASS |  | 390 |  |
| clip details | get_clip | PASS |  | 54 |  |
| clip markers | get_markers | PASS |  | 8 |  |
| timeline with four clips | append_clips | PASS | verified | 575 |  |
| read four clips | get_timeline | PASS |  | 68 |  |
| project setting, same value | set_project_settings | PASS | verified | 304 |  |
| keyframe mode, same value | keyframe_mode | PASS | verified | 14 |  |
| timeline rename | manage_timeline | PASS | verified | 168 |  |
| timeline disable | manage_timeline | PASS | verified | 417 |  |
| timeline enable | manage_timeline | PASS | verified | 68 |  |
| timeline set_marks | manage_timeline | PASS |  | 306 |  |
| timeline clear_marks | manage_timeline | PASS |  | 86 |  |
| timeline duplicate | manage_timeline | PASS |  | 625 |  |
| timeline switch | manage_timeline | PASS |  | 7 |  |
| timeline create | manage_timeline | PASS |  | 343 |  |
| playhead read | playhead | PASS |  | 9 |  |
| playhead move | playhead | PASS |  | 11 |  |
| track add | manage_tracks | PASS |  | 358 |  |
| track rename | manage_tracks | PASS |  | 268 |  |
| track lock | manage_tracks | PASS |  | 64 |  |
| track unlock | manage_tracks | PASS |  | 67 |  |
| track disable | manage_tracks | PASS |  | 63 |  |
| track enable | manage_tracks | PASS |  | 60 |  |
| track delete | manage_tracks | PASS |  | 91 |  |
| clip on the timeline | get_item | PASS |  | 278 |  |
| unlink | arrange_items | PASS |  | 320 |  |
| link | arrange_items | PASS |  | 80 |  |
| add take | arrange_items | PASS |  | 77 |  |
| select take | arrange_items | PASS |  | 66 |  |
| finalize take | arrange_items | PASS |  | 60 |  |
| copy attributes | arrange_items | FAIL |  | 61 | {"code": "CALL_FAILED", "message": "Resolve refused TimelineItem.CopyAttributes (it returned False).", "fix": "Check the arguments, the open page, and that the track or clip is not locked.", "retryabl |
| compound clip | arrange_items | PASS |  | 301 |  |
| Fusion clip | arrange_items | PASS |  | 399 |  |
| delete gaps | arrange_items | PASS |  | 252 |  |
| batch reads | batch | PASS |  | 11 |  |
| call | call | PASS |  | 9 |  |
| grade: read | get_grade | PASS |  | 44 |  |
| grade: timeline | get_grade | PASS |  | 8 |  |
| grade version list | grade_versions | PASS |  | 11 |  |
| grade version add | grade_versions | PASS |  | 59 |  |
| grade version load | grade_versions | PASS |  | 57 |  |
| grade version rename | grade_versions | PASS |  | 58 |  |
| grade version back | grade_versions | PASS |  | 52 |  |
| grade version delete | grade_versions | PASS |  | 59 |  |
| grade auto_color | apply_grade | PASS |  | 365 |  |
| grade auto_color_off | apply_grade | PASS | verified | 56 |  |
| grade auto_color_on | apply_grade | PASS | verified | 61 |  |
| grade clear_auto_color | apply_grade | PASS |  | 61 |  |
| grade reset_node_colors | apply_grade | PASS |  | 62 |  |
| grade reset | apply_grade | PASS |  | 68 |  |
| grade copy is refused first | apply_grade | PASS |  | 34 | {"code": "TRAP", "message": "Known problem 'copy-grades-replaces': CopyGrades replaces the whole grade of every target clip and keeps no version of the old one.", "fix": "Read the known limitation, an |
| LUTs: list | luts | PASS |  | 11 |  |
| LUTs: refresh | luts | PASS |  | 7 |  |
| LUT from grade | luts | PASS |  | 209 |  |
| grab still | grab_still | PASS | verified | 163 |  |
| clip thumbnail | clip_thumbnail | PASS |  | 12 |  |
| stabilize | enhance_clips | PASS |  | 1396 |  |
| Fusion: read | get_fusion | PASS |  | 4 |  |
| sound: read | get_audio | PASS |  | 36 |  |
| sound: measure | measure_audio | PASS |  | 20 |  |
| sound: normalize | edit_audio | PASS |  | 62 |  |
| sound: voice isolation | edit_audio | PASS | verified | 366 |  |
| sync: 3D needs videos | sync_clips | PASS |  | 68 | {"code": "CALL_FAILED", "message": "The 3D clip was not created.", "fix": "Give two videos, left and right, of the same size and length. Sounds do not work.", "retryable": false} |
| sound at the playhead (known problem) | insert_audio_at_playhead | FAIL |  | 19 | {"code": "CALL_FAILED", "message": "Resolve refused Project.InsertAudioToCurrentTrackAtPlayhead (it returned False).", "fix": "Check the arguments, the open page, and that the track or clip is not loc |
| music under voice | audio_premix | PASS | verified | 758 |  |
| analysis: probe | analyze | PASS |  | 61 |  |
| analysis: silence | analyze | PASS |  | 2 |  |
| analysis: loudness | analyze | PASS |  | 2 |  |
| scene cuts | analyze_timeline | PASS |  | 3183 |  |
| photo album | manage_photos | PASS |  | 161 |  |
| photo: rating | set_photo | PASS | verified | 62 |  |
| photo: sheet | photo_sheet | PASS |  | 59 |  |
| photo album: delete | manage_photos | PASS |  | 134 |  |
| render settings | set_render | PASS |  | 247 |  |
| render queue: add | render_jobs | PASS |  | 164 |  |
| render queue: delete | render_jobs | PASS |  | 39 |  |
| render | render_timeline | PASS | verified | 9356 |  |
| rendered file is there | render_timeline | PASS |  | 0 | {"status": "verified", "file": "~\\Documents\\resolve-studio-mcp\\renders\\rsmcp_022954.mp4", "bytes": 14389466, "media": {"seconds": 8.0, "video": "h264", "size": "1920x1080", "fps": " |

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

analyze_media, plan_parts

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

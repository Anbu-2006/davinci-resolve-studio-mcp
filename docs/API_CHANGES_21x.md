# Scripting API changes in Resolve 21.1 to 21.2

<!-- made by tools/catalog/api_changes.py from the CHANGELOG.md and DaVinciResolveScript.pyi on this computer -->

Every method that Blackmagic's local `Developer/Scripting/CHANGELOG.md` names for 21.1, 21.1.1, 21.1.2 and 21.2, the class and line
where it is in `DaVinciResolveScript.pyi`, and which tools of this server call it (the same count as docs/API_COVERAGE.md). 21.2.1 is not installed.
'changelog line' counts the bullet lines of that version's 'Added' list.

| Version | Changelog line | Class | Method | .pyi line | Tools of this server that call it |
|---|---|---|---|---|---|
| 21.2 | 2 | Resolve | GetExtrasPackages | 2043 | extras_packages |
| 21.2 | 2 | Resolve | InstallExtrasPackage | 2046 | extras_packages |
| 21.2 | 2 | Resolve | UninstallExtrasPackage | 2049 | extras_packages |
| 21.2 | 3 | MediaPoolItem | ExportThumbnails | 2580 | contact_sheet, edit_job, review |
| 21.2 | 3 | Timeline | ExportThumbnails | 2757 | contact_sheet, edit_job, review |
| 21.2 | 3 | TimelineItem | ExportThumbnails | 2991 | contact_sheet, edit_job, review |
| 21.2 | 3 | PhotoAlbum | ExportThumbnails | 3471 | photo_sheet |
| 21.2 | 5 | TimelineItem | GetAutoColorEnabled | 3114 | apply_grade, get_grade |
| 21.2 | 5 | PhotoAlbumItem | GetAutoColorEnabled | 3564 | apply_grade, get_grade |
| 21.2 | 5 | TimelineItem | SetAutoColorEnabled | 3111 | apply_grade |
| 21.2 | 5 | PhotoAlbumItem | SetAutoColorEnabled | 3561 | apply_grade |
| 21.2 | 5 | TimelineItem | ApplyAutoColor | 3108 | apply_grade |
| 21.2 | 5 | PhotoAlbumItem | ApplyAutoColor | 3558 | apply_grade |
| 21.2 | 5 | TimelineItem | ClearAutoColor | 3117 | apply_grade |
| 21.2 | 5 | PhotoAlbumItem | ClearAutoColor | 3567 | apply_grade |
| 21.2 | 6 | TimelineItem | GetCDL | 3078 | get_grade, set_grade |
| 21.2 | 6 | PhotoAlbumItem | GetCDL | 3591 | get_grade, set_grade |
| 21.2 | 6 | Graph | GetNodeEnabled | 3408 | apply_grade, get_grade |
| 21.2 | 7 | Project | SetSettings | 2343 | manage_timeline, reframe_timeline, set_project_settings |
| 21.2 | 7 | Timeline | SetSettings | 2829 | manage_timeline, reframe_timeline, set_project_settings |
| 21.1.2 | 4 | Resolve | GetEffectsList | 2055 | clip_effects |
| 21.1.2 | 4 | TimelineItem | AddEffect | 2964 | clip_effects |
| 21.1.2 | 4 | PhotoAlbumItem | AddEffect | 3621 | clip_effects |
| 21.1.2 | 4 | TimelineItem | DeleteEffects | 2970 | clip_effects |
| 21.1.2 | 4 | PhotoAlbumItem | DeleteEffects | 3627 | clip_effects |
| 21.1.2 | 4 | TimelineItem | GetEffects | 2967 | add_modifier, animate, bulk_set and 15 more |
| 21.1.2 | 4 | PhotoAlbumItem | GetEffects | 3624 | add_modifier, animate, bulk_set and 15 more |
| 21.1.2 | 5 | Timeline | GetIsEnabled | 2697 | get_timeline |
| 21.1.2 | 5 | Effect | GetIsEnabled | 3261 | clip_effects, get_item |
| 21.1.2 | 5 | Timeline | SetIsEnabled | 2700 | add_modifier, animate, asset_import and 31 more |
| 21.1.2 | 5 | Effect | SetIsEnabled | 3264 | clip_effects |
| 21.1.2 | 5 | Effect | GetIndex | 3270 | clip_effects, get_item |
| 21.1.2 | 5 | Effect | SetIndex | 3273 | clip_effects |
| 21.1.2 | 5 | Effect | GetInfo | 3258 | clip_effects, get_item |
| 21.1.2 | 5 | Effect | GetFusionComp | 3267 | add_modifier, animate, bulk_set and 13 more |
| 21.1.2 | 6 | TimelineItem | CopyAttributes | 3120 | arrange_items, timeline_edit |
| 21.1.2 | 7 | TimelineItem | GetLeftOffset | 2937 | get_item, timeline_edit |
| 21.1.2 | 7 | TimelineItem | SetLeftOffset | 2943 | set_item, timeline_edit |
| 21.1.2 | 7 | TimelineItem | GetRightOffset | 2940 | get_item, timeline_edit |
| 21.1.2 | 7 | TimelineItem | SetRightOffset | 2946 | set_item, timeline_edit |
| 21.1.2 | 7 | TimelineItem | GetPosition | 3174 | get_item |
| 21.1.2 | 7 | TimelineItem | SetPosition | 3177 | fusion_templates, insert_element, place_title and 2 more |
| 21.1.2 | 7 | Timeline | MoveItems | 2790 | arrange_items, timeline_edit |
| 21.1.2 | 8 | Timeline | GetIsEnabled | 2697 | get_timeline |
| 21.1.2 | 8 | Effect | GetIsEnabled | 3261 | clip_effects, get_item |
| 21.1.2 | 8 | Timeline | SetIsEnabled | 2700 | add_modifier, animate, asset_import and 31 more |
| 21.1.2 | 8 | Effect | SetIsEnabled | 3264 | clip_effects |
| 21.1.2 | 8 | Timeline | DeleteGaps | 2784 | arrange_items |
| 21.1.2 | 8 | TimelineItem | RippleDeleteSilence | 3231 | edit_audio |
| 21.1.2 | 9 | TimelineItem | AnalyzeAudioLevels | 3090 | measure_audio |
| 21.1.2 | 10 | MediaPoolItem | SetTranscription | 2685 | set_clip |
| 21.1.2 | 12 | Graph | SetNodeLabel | 3393 | set_grade |
| 21.1.2 | 12 | Graph | GetNodeColor | 3396 | apply_grade, get_grade |
| 21.1.2 | 12 | Graph | SetNodeColor | 3399 | set_grade |
| 21.1.2 | 14 | MediaPoolItem | ExportFrame | 2577 | compare, cut_review, edit_job and 6 more |
| 21.1.2 | 14 | Timeline | ExportFrame | 2754 | compare, cut_review, edit_job and 6 more |
| 21.1.2 | 14 | TimelineItem | ExportFrame | 2988 | compare, cut_review, edit_job and 6 more |
| 21.1.2 | 14 | PhotoAlbumItem | ExportFrame | 3630 | compare, cut_review, edit_job and 6 more |
| 21.1.2 | 15 | MediaPoolItem | GetParentFolder | 2553 | get_clip, manage_timeline |
| 21.1.2 | 15 | Folder | GetParentFolder | 3282 | list_media |
| 21.1.2 | 17 | Resolve | GetKeyframeMode | 2115 | keyframe_mode |
| 21.1.2 | 17 | Resolve | SetKeyframeMode | 2118 | keyframe_mode |
| 21.1.2 | 18 | MediaPool | AppendToTimeline | 2460 | append_clips, render_in_place, timeline_edit |
| 21.1.2 | 19 | Project | RenderWithQuickExport | 2352 | edit_job, render_timeline, review and 1 more |
| 21.1.2 | 19 | ProjectManager | ArchiveProject | 2193 | project_manager |
| 21.1.1 | 1 | MediaPoolItem | TranscribeAudio | 2643 | analyze_media |
| 21.1.1 | 1 | Folder | TranscribeAudio | 3300 | analyze_media |
| 21.1.1 | 1 | MediaPoolItem | AnalyzeForSlate | 2679 | analyze_media |
| 21.1.1 | 1 | Folder | AnalyzeForSlate | 3318 | analyze_media |
| 21.1.1 | 1 | Timeline | CreateSubtitlesFromAudio | 2859 | analyze_timeline |
| 21.1.1 | 1 | Timeline | DetectSceneCuts | 2865 | analyze_timeline |
| 21.1.1 | 1 | TimelineItem | SmartReframe | 3150 | enhance_clips, reframe_timeline |
| 21.1.1 | 1 | Project | RenderWithQuickExport | 2352 | edit_job, render_timeline, review and 1 more |
| 21.1.1 | 2 | Graph | ApplyGradeFromDRX | 3414 | apply_grade, look_library |
| 21.1 | 4 | Resolve | LoadKeyboardPreset | 2100 | keyboard_command, menu, presets and 3 more |
| 21.1 | 4 | Resolve | DeleteKeyboardPreset | 2103 | keyboard_command, menu, presets and 3 more |
| 21.1 | 4 | Resolve | ImportKeyboardPreset | 2109 | keyboard_command, presets |
| 21.1 | 4 | Resolve | ExportKeyboardPreset | 2112 | keyboard_command, presets |
| 21.1 | 4 | Resolve | GetCurrentKeyboardPreset | 2106 | keyboard_command, menu, presets and 4 more |
| 21.1 | 4 | Resolve | GetKeyboardPresetList | 2097 | keyboard_command, menu, presets and 4 more |
| 21.1 | 5 | Project | SetProjectSettingsPreset | 2277 | presets |
| 21.1 | 5 | Project | DeleteProjectSettingsPreset | 2280 | presets |
| 21.1 | 5 | Project | ImportProjectSettingsPreset | 2292 | presets |
| 21.1 | 5 | Project | ExportProjectSettingsPreset | 2289 | presets |
| 21.1 | 5 | Project | UpdateProjectSettingsPreset | 2286 | presets |
| 21.1 | 5 | Project | GetProjectSettingsPresetList | 2274 | presets |
| 21.1 | 6 | Project | UpdateRenderPreset | 2310 | presets |
| 21.1 | 6 | Project | SetQuickExportEnabledForRenderPreset | 2313 | presets |
| 21.1 | 7 | Project | GetAudioRenderCodecs | 2376 | get_render_info |
| 21.1 | 7 | Project | GetAudioRenderFormats | 2370 | get_render_info |
| 21.1 | 8 | MediaPoolItem | GetTranscription | 2682 | get_clip |
| 21.1 | 9 | MediaPool | CreateMulticamClip | 2526 | sync_clips |
| 21.1 | 9 | TimelineItem | FlattenMulticam | 3222 | arrange_items |
| 21.1 | 9 | TimelineItem | PerformMulticamSmartSwitch | 3219 | arrange_items |
| 21.1 | 9 | Timeline | AutoAlignClips | 2796 | arrange_items |
| 21.1 | 11 | TimelineItem | GetFades | 3225 | get_item |
| 21.1 | 11 | TimelineItem | SetFades | 3228 | set_item |
| 21.1 | 11 | TimelineItem | GetSpeed | 3015 | get_item, timeline_edit |
| 21.1 | 11 | TimelineItem | SetSpeed | 3012 | set_item, timeline_edit |
| 21.1 | 11 | Timeline | GetOutputBlanking | 2898 | get_timeline |
| 21.1 | 11 | TimelineItem | GetOutputBlanking | 3210 | get_item |
| 21.1 | 11 | Timeline | SetOutputBlanking | 2895 | manage_timeline |
| 21.1 | 11 | TimelineItem | SetOutputBlanking | 3207 | set_item |
| 21.1 | 11 | TimelineItem | GetUseTimelineForOutputBlanking | 3216 | get_item |
| 21.1 | 11 | TimelineItem | SetUseTimelineForOutputBlanking | 3213 | set_item |
| 21.1 | 11 | TimelineItem | GetType | 2904 | edit_job, get_item, review |
| 21.1 | 12 | TimelineItem | AddTransition | 2907 | clip_effects |
| 21.1 | 13 | Timeline | GetOutputBlanking | 2898 | get_timeline |
| 21.1 | 13 | TimelineItem | GetOutputBlanking | 3210 | get_item |
| 21.1 | 13 | Timeline | SetOutputBlanking | 2895 | manage_timeline |
| 21.1 | 13 | TimelineItem | SetOutputBlanking | 3207 | set_item |
| 21.1 | 14 | Timeline | GetNormalizeAudioModes | 2799 | get_audio |
| 21.1 | 14 | Timeline | NormalizeAudioLevel | 2793 | edit_audio |
| 21.1 | 15 | MediaPoolItem | SetAudioMapping | 2658 | set_clip |
| 21.1 | 15 | TimelineItem | SetSourceAudioChannelMapping | 3183 | edit_audio |
| 21.1 | 16 | MediaStorage | StartCloneMedia | 3444 | clone_media |
| 21.1 | 16 | MediaStorage | StopCloneMedia | 3450 | clone_media |
| 21.1 | 16 | MediaStorage | GetCloneStatus | 3453 | clone_media |
| 21.1 | 16 | MediaStorage | SetCloneToolSettings | 3447 | clone_media |
| 21.1 | 17 | Resolve | ValidateDCTL | 2127 | luts |
| 21.1 | 17 | Resolve | EncryptDCTL | 2130 | luts |

121 methods; 121 used by this server, 0 not yet.

Changelog lines with no method name found in the .pyi (settings keys, notes or fixes): 21.2 line 1, 21.2 line 4, 21.1.2 line 1, 21.1.2 line 2, 21.1.2 line 3, 21.1.2 line 11, 21.1.2 line 13, 21.1.2 line 16, 21.1.1 line 3, 21.1 line 1, 21.1 line 2, 21.1 line 3, 21.1 line 10, 21.1 line 18.
These are notes (Python 2 dropped, the Fusion reference files, overloaded signatures), whole classes described in words (Photo Album,
Photo Album Item: their methods are in docs/API_COVERAGE.md), option keys (exportFrameOptions, AutoCaptionSettings, applyType,
transition properties through Get/SetProperty), fixes, and short cuts on `resolve` (GetCurrentProject and others).

Every method of the .pyi, not only the new ones: docs/API_COVERAGE.md.

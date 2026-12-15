# API coverage

Every method of the DaVinci Resolve Studio 21.2 scripting API, and the tool that uses it.
Made by `python -m resolve_studio_mcp.coverage`; do not edit by hand. 'Covered' means a tool can call it. It does not mean it was tested on a live Resolve.

| | Count |
|---|---|
| Methods in the API file | 539 |
| Covered by a tool | 534 |
| Not covered | 5 |
| Not supported (old methods no longer in the API file) | 23 |
| Tools | 208 |

## Resolve (45 of 50)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| GetProjectManager | covered | add_modifier, analyze, analyze_media and 133 more | safe | <=20.x |
| GetMediaStorage | covered | asset_import, batch, browse_storage and 7 more | safe | <=20.x |
| Fusion | covered | add_modifier, animate, bulk_set and 15 more | safe | 21.2 |
| GetCurrentProject | not covered | a short cut; the tools use the same method of the project | safe | <=20.x |
| GetCurrentTimeline | not covered | a short cut; the tools use the same method of the project | safe | <=20.x |
| GetMediaPool | not covered | a short cut; the tools use the same method of the project | safe | <=20.x |
| GetGallery | not covered | a short cut; the tools use the same method of the project | safe | <=20.x |
| OpenPage | covered | apply_grade, arrange_items, fusion_templates and 11 more | nav | <=20.x |
| GetCurrentPage | covered | apply_grade, arrange_items, capabilities and 22 more | safe | <=20.x |
| SetHighPriority | covered | resolve_system | write | <=20.x |
| GetVersion | covered | resolve_system | safe | <=20.x |
| GetVersionString | covered | capabilities, routes, state_snapshot and 2 more | safe | <=20.x |
| GetProductName | covered | capabilities, status | safe | <=20.x |
| IsStudio | covered | resolve_system | safe | <=20.x |
| GetExtrasPackages | covered | extras_packages | safe | 21.2 |
| InstallExtrasPackage | covered | extras_packages | destructive | 21.2 |
| UninstallExtrasPackage | covered | extras_packages | destructive | 21.2 |
| GetLayoutPresetList | covered | presets | safe | <=20.x |
| GetEffectsList | covered | clip_effects | safe | 21.1.2 |
| LoadLayoutPreset | covered | presets | write | <=20.x |
| UpdateLayoutPreset | covered | presets | write | <=20.x |
| ExportLayoutPreset | covered | presets | export | <=20.x |
| DeleteLayoutPreset | covered | presets | destructive | <=20.x |
| SaveLayoutPreset | covered | presets | write | <=20.x |
| ImportLayoutPreset | covered | presets | write | <=20.x |
| Quit | covered | resolve_app | destructive | <=20.x |
| ImportRenderPreset | covered | presets | write | <=20.x |
| ExportRenderPreset | covered | presets | export | <=20.x |
| GetBurnInPresetList | covered | presets | safe | <=20.x |
| DeleteBurnInPreset | covered | presets | destructive | <=20.x |
| ImportBurnInPreset | covered | presets | write | <=20.x |
| ExportBurnInPreset | covered | presets | export | <=20.x |
| GetKeyboardPresetList | covered | keyboard_command, menu, presets and 4 more | safe | <=20.x |
| LoadKeyboardPreset | covered | keyboard_command, menu, presets and 3 more | write | <=20.x |
| DeleteKeyboardPreset | covered | keyboard_command, menu, presets and 3 more | destructive | <=20.x |
| GetCurrentKeyboardPreset | covered | keyboard_command, menu, presets and 4 more | safe | <=20.x |
| ImportKeyboardPreset | covered | keyboard_command, presets | write | <=20.x |
| ExportKeyboardPreset | covered | keyboard_command, presets | export | <=20.x |
| GetKeyframeMode | covered | keyframe_mode | safe | <=20.x |
| SetKeyframeMode | covered | keyframe_mode | write | <=20.x |
| GetFairlightPresets | covered | file_apply, get_audio | safe | 20.2.2 |
| DisableBackgroundTasksForCurrentResolveSession | not covered | left out on purpose: cannot be undone without a restart | destructive | 21.0 |
| ValidateDCTL | covered | color_dctl, luts | safe | 21.1 |
| EncryptDCTL | covered | luts | export | 21.1 |
| GetUserPreferencesPresetList | covered | presets | safe | <=20.x |
| LoadUserPreferencesPreset | covered | presets | destructive | <=20.x |
| SaveUserPreferencesPreset | covered | presets | write | <=20.x |
| DeleteUserPreferencesPreset | covered | presets | destructive | <=20.x |
| ImportUserPreferencesPreset | covered | presets | write | <=20.x |
| ExportUserPreferencesPreset | covered | presets | export | <=20.x |

## ProjectManager (27 of 27)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| LoadProject | covered | project_manager | destructive | <=20.x |
| CreateProject | covered | project_manager | write | 20.2.2 |
| DeleteProject | covered | project_manager | destructive | <=20.x |
| SaveProject | covered | project_manager, resolve_app | write | <=20.x |
| GetCurrentProject | covered | add_modifier, analyze, analyze_media and 130 more | safe | <=20.x |
| CreateFolder | covered | project_manager | write | <=20.x |
| GetProjectListInCurrentFolder | covered | list_projects, project_manager | safe | <=20.x |
| GetFolderListInCurrentFolder | covered | list_projects, project_manager | safe | <=20.x |
| GotoRootFolder | covered | project_manager | nav | <=20.x |
| GotoParentFolder | covered | project_manager | nav | <=20.x |
| OpenFolder | covered | project_manager | nav | <=20.x |
| ImportProject | covered | project_manager | write | <=20.x |
| ExportProject | covered | project_manager | export | <=20.x |
| ArchiveProject | covered | project_manager | export | <=20.x |
| RestoreProject | covered | project_manager | write | <=20.x |
| GetProjectLastModifiedTime | covered | list_projects | safe | <=20.x |
| GetProjectAttributesInCurrentFolder | covered | list_projects | safe | <=20.x |
| CloseProject | covered | project_manager | destructive | <=20.x |
| GetCurrentFolder | covered | list_projects, project_manager | safe | <=20.x |
| DeleteFolder | covered | project_manager | destructive | <=20.x |
| GetCurrentProjectLibrary | covered | list_projects, project_manager | safe | 21.2.1 |
| GetProjectLibraryList | covered | list_projects | safe | 21.2.1 |
| SetCurrentProjectLibrary | covered | project_manager | destructive | 21.2.1 |
| LoadCloudProject | covered | cloud_projects | destructive | <=20.x |
| CreateCloudProject | covered | cloud_projects | destructive | <=20.x |
| ImportCloudProject | covered | cloud_projects | destructive | <=20.x |
| RestoreCloudProject | covered | cloud_projects | destructive | <=20.x |

## Project (71 of 71)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| GetMediaPool | covered | add_modifier, analyze, analyze_media and 66 more | safe | <=20.x |
| GetCurrentTimeline | covered | add_modifier, analyze_timeline, animate and 92 more | safe | <=20.x |
| SetCurrentTimeline | covered | append_clips, begin_work_session, edit_job and 7 more | nav | <=20.x |
| GetTimelineCount | covered | certify, course, list_timelines and 1 more | safe | <=20.x |
| GetTimelineByIndex | covered | certify, course, list_timelines and 1 more | safe | <=20.x |
| GetPhotoAlbumCount | covered | get_photos | safe | <=20.x |
| GetPhotoAlbumByIndex | covered | get_photos | safe | <=20.x |
| GetCurrentPhotoAlbum | covered | color_groups, get_photos, manage_photos and 1 more | safe | <=20.x |
| SetCurrentPhotoAlbum | covered | manage_photos | nav | <=20.x |
| GetGallery | covered | batch, call, gallery and 3 more | safe | <=20.x |
| GetName | covered | (used by every tool) | safe | <=20.x |
| SetName | covered | project_manager | write | 20.2 |
| GetProjectSettingsPresetList | covered | presets | safe | <=20.x |
| SetProjectSettingsPreset | covered | presets | destructive | <=20.x |
| DeleteProjectSettingsPreset | covered | presets | destructive | <=20.x |
| SaveCurrentProjectSettingsAsNewPreset | covered | presets | write | <=20.x |
| UpdateProjectSettingsPreset | covered | presets | write | <=20.x |
| ExportProjectSettingsPreset | covered | presets | export | <=20.x |
| ImportProjectSettingsPreset | covered | presets | write | <=20.x |
| GetRenderJobList | covered | edit_job, get_render_info, render_jobs and 6 more | safe | 21.2.1 |
| GetRenderPresetList | covered | get_render_info, presets | safe | <=20.x |
| LoadRenderPreset | covered | edit_job, presets, render_timeline and 4 more | write | <=20.x |
| SaveAsNewRenderPreset | covered | presets | write | <=20.x |
| DeleteRenderPreset | covered | presets | destructive | <=20.x |
| UpdateRenderPreset | covered | presets | write | 21.1 |
| SetQuickExportEnabledForRenderPreset | covered | presets | write | 21.1 |
| StartRendering | covered | edit_job, render_jobs, render_timeline and 3 more | write | <=20.x |
| StopRendering | covered | render_jobs | nav | <=20.x |
| IsRenderingInProgress | covered | edit_job, get_render_info, keyboard_command and 13 more | safe | <=20.x |
| AddRenderJob | covered | edit_job, render_jobs, render_timeline and 3 more | write | <=20.x |
| DeleteRenderJob | covered | edit_job, render_jobs, render_timeline and 3 more | destructive | <=20.x |
| SetRenderJobRemoteWorkstation | covered | render_jobs | destructive | 21.2.1 |
| GetRenderJobRemoteWorkstation | covered | render_jobs | safe | 21.2.1 |
| GetRemoteRenderingWorkstations | covered | render_jobs | safe | 21.2.1 |
| DeleteAllRenderJobs | covered | render_jobs | destructive | <=20.x |
| SetRenderSettings | covered | edit_job, render_timeline, review and 3 more | write | 21.0.4 |
| GetRenderResolutions | covered | get_render_info | safe | <=20.x |
| GetSettings | covered | asset_import, get_project_settings, manage_timeline and 3 more | safe | <=20.x |
| SetSettings | covered | manage_timeline, reframe_timeline, set_project_settings | write | 21.2 |
| GetRenderJobStatus | covered | edit_job, get_render_info, render_timeline and 4 more | safe | <=20.x |
| GetQuickExportRenderPresets | covered | get_render_info | safe | <=20.x |
| RenderWithQuickExport | covered | edit_job, render_timeline, review and 2 more | write | 21.1.1 |
| GetRenderWithQuickExportStatus | covered | edit_job, get_render_info, render_timeline and 3 more | safe | <=20.x |
| GetPhotoQuickExportRenderPresets | covered | get_render_info | safe | <=20.x |
| SetPhotoRenderSettings | covered | render_photos | write | <=20.x |
| RenderPhotosWithQuickExport | covered | render_photos | write | <=20.x |
| GetRenderFormats | covered | get_render_info | safe | <=20.x |
| GetAudioRenderFormats | covered | get_render_info | safe | 21.1 |
| GetRenderCodecs | covered | get_render_info | safe | <=20.x |
| GetAudioRenderCodecs | covered | get_render_info | safe | 21.1 |
| GetCurrentRenderFormatAndCodec | covered | edit_job, get_render_info, render_timeline and 4 more | safe | <=20.x |
| SetCurrentRenderFormatAndCodec | covered | edit_job, render_timeline, review and 3 more | write | <=20.x |
| GetTimelineFromUniqueId | covered | resolve_by_uid | safe | <=20.x |
| GetCurrentRenderMode | covered | get_render_info | safe | <=20.x |
| SetCurrentRenderMode | covered | edit_job, render_timeline, review and 3 more | write | <=20.x |
| RefreshLUTList | covered | color_dctl, look_library, luts | nav | <=20.x |
| GetUniqueId | covered | project_backup, resolve_system | safe | <=20.x |
| InsertAudioToCurrentTrackAtPlayhead | covered | insert_audio_at_playhead | write | <=20.x |
| LoadBurnInPreset | covered | presets | write | <=20.x |
| ExportCurrentFrameAsStill | covered | export_current_frame, vision_inspect_frame | safe | <=20.x |
| GetColorGroupsList | covered | color_groups | safe | <=20.x |
| AddColorGroup | covered | color_groups | write | <=20.x |
| DeleteColorGroup | covered | color_groups | destructive | <=20.x |
| ApplyFairlightPresetToCurrentTimeline | covered | edit_audio, file_apply | destructive | 20.2.2 |
| ResetIntellisearchAnalysis | covered | resolve_system | destructive | <=20.x |
| GenerateSpeech | covered | generate_speech | write | 21.0 |
| GetTranscribeAudioStatus | covered | analyze_media, analyze_timeline, async_jobs and 2 more | safe | <=20.x |
| GetAnalyzeForSlateStatus | covered | analyze_media, analyze_timeline, async_jobs and 2 more | safe | <=20.x |
| GetSmartReframeStatus | covered | analyze_media, analyze_timeline, async_jobs and 2 more | safe | <=20.x |
| GetDetectSceneCutsStatus | covered | analyze_media, analyze_timeline, async_jobs and 2 more | safe | <=20.x |
| GetCreateSubtitlesFromAudioStatus | covered | analyze_media, analyze_timeline, async_jobs and 2 more | safe | <=20.x |

## MediaPool (32 of 32)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| AddSubFolder | covered | asset_import, gather_clips, insert_ograf_or_lottie and 1 more | write | <=20.x |
| GetCurrentFolder | covered | analyze_media, gather_clips, import_media and 2 more | safe | <=20.x |
| RefreshFolders | covered | manage_media | nav | <=20.x |
| SetCurrentFolder | covered | asset_import, import_media, insert_ograf_or_lottie and 2 more | nav | <=20.x |
| GetRootFolder | covered | add_modifier, analyze, analyze_media and 58 more | safe | <=20.x |
| CreateTimelineFromClips | covered | manage_timeline | write | <=20.x |
| AppendToTimeline | covered | append_clips, insert_ograf_or_lottie, render_in_place and 1 more | write | <=20.x |
| CreateEmptyTimeline | covered | append_clips, begin_work_session, manage_timeline | write | <=20.x |
| ImportTimelineFromFile | covered | interchange, timeline_versions | write | 21.2.1 |
| DeleteTimelines | covered | certify, course, manage_timeline | destructive | <=20.x |
| CreateEmptyPhotoAlbum | covered | manage_photos | write | <=20.x |
| CreatePhotoAlbumFromPhotos | covered | manage_photos | write | <=20.x |
| DeletePhotoAlbums | covered | manage_photos | destructive | <=20.x |
| AddToPhotoAlbum | covered | manage_photos | write | <=20.x |
| ExportMetadata | covered | asset_credits, manage_media | export | <=20.x |
| DeleteClips | covered | manage_media | destructive | <=20.x |
| ImportFolderFromFile | covered | import_media | write | <=20.x |
| DeleteFolders | covered | manage_media | destructive | <=20.x |
| MoveClips | covered | gather_clips, manage_media | write | <=20.x |
| MoveFolders | covered | manage_media | write | <=20.x |
| GetClipMatteList | covered | get_clip | safe | <=20.x |
| GetTimelineMatteList | covered | list_media | safe | <=20.x |
| DeleteClipMattes | covered | manage_media | destructive | <=20.x |
| RelinkClips | covered | manage_media | write | <=20.x |
| UnlinkClips | covered | manage_media | destructive | <=20.x |
| ImportMedia | covered | import_media | write | <=20.x |
| GetUniqueId | covered | resolve_system | safe | <=20.x |
| CreateStereoClip | covered | sync_clips | write | <=20.x |
| CreateMulticamClip | covered | sync_clips | write | 21.1 |
| AutoSyncAudio | covered | sync_clips | write | <=20.x |
| GetSelectedClips | covered | add_modifier, analyze, analyze_media and 52 more | safe | 21.0.4 |
| SetSelectedClip | covered | manage_media | nav | <=20.x |

## MediaPoolItem (49 of 49)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| GetName | covered | import_media, list_media, manage_media and 1 more | safe | <=20.x |
| SetName | covered | set_clip | write | 20.2 |
| GetTimeline | covered | get_clip | safe | <=20.x |
| GetPhotoAlbum | covered | get_clip | safe | <=20.x |
| GetParentFolder | covered | get_clip, manage_timeline | safe | 21.1.2 |
| GetMetadata | covered | asset_import, gather_clips, get_clip | safe | <=20.x |
| SetMetadata | covered | asset_import, set_clip | write | <=20.x |
| GetThirdPartyMetadata | covered | asset_credits, asset_import, get_clip | safe | <=20.x |
| SetThirdPartyMetadata | covered | asset_import, set_clip | write | <=20.x |
| GetMediaId | covered | asset_credits, asset_import, get_clip | safe | <=20.x |
| AddMarker | covered | edit_markers | write | <=20.x |
| DeleteMarkersByColor | covered | edit_markers | destructive | <=20.x |
| ExportFrame | covered | compare, cut_review, edit_job and 8 more | safe | 21.1.2 |
| ExportThumbnails | covered | contact_sheet, edit_file, edit_job and 2 more | safe | 21.2 |
| DeleteMarkerAtFrame | covered | edit_markers | destructive | <=20.x |
| DeleteMarkerByCustomData | covered | edit_markers | destructive | <=20.x |
| GetMarkers | covered | edit_markers, get_clip, get_markers | safe | <=20.x |
| GetMarkerByCustomData | covered | get_markers | safe | <=20.x |
| UpdateMarkerCustomData | covered | edit_markers | write | <=20.x |
| GetMarkerCustomData | covered | edit_markers | safe | <=20.x |
| AddFlag | covered | set_clip | write | <=20.x |
| GetFlagList | covered | get_clip, set_clip | safe | <=20.x |
| ClearFlags | covered | set_clip | write | <=20.x |
| GetClipColor | covered | get_clip, set_clip | safe | <=20.x |
| SetClipColor | covered | asset_import, set_clip | write | <=20.x |
| ClearClipColor | covered | set_clip | write | <=20.x |
| LinkFullResolutionMedia | covered | manage_media | write | 20.0 |
| LinkProxyMedia | covered | manage_media | write | <=20.x |
| UnlinkProxyMedia | covered | manage_media | write | <=20.x |
| ReplaceClip | covered | manage_media | destructive | <=20.x |
| ReplaceClipPreserveSubClip | covered | manage_media | destructive | 20.0 |
| GetClipProperty | covered | analyze, append_clips, asset_credits and 19 more | safe | 21.2.1 |
| SetClipProperty | covered | insert_ograf_or_lottie, set_clip | write | <=20.x |
| GetUniqueId | covered | asset_credits, asset_import, critique_edit and 2 more | safe | <=20.x |
| TranscribeAudio | covered | analyze_media | write | 21.0 |
| ClearTranscription | covered | analyze_media | destructive | <=20.x |
| PerformAudioClassification | covered | analyze_media | write | 21.0 |
| ClearAudioClassification | covered | analyze_media | destructive | 21.0 |
| GetAudioMapping | covered | get_clip | safe | <=20.x |
| SetAudioMapping | covered | set_clip | write | 21.1 |
| GetMarkInOut | covered | get_clip, set_clip | safe | <=20.x |
| SetMarkInOut | covered | set_clip | write | <=20.x |
| ClearMarkInOut | covered | set_clip | write | <=20.x |
| MonitorGrowingFile | covered | manage_media | write | 20.0 |
| RemoveMotionBlur | covered | analyze_media | write | 21.0 |
| AnalyzeForIntellisearch | covered | analyze_media | write | 21.0 |
| AnalyzeForSlate | covered | analyze_media | write | 21.0 |
| GetTranscription | covered | get_clip | safe | 21.1 |
| SetTranscription | covered | set_clip | write | 21.1.2 |

## Timeline (71 of 71)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| GetName | covered | asset_credits, certify, course and 1 more | safe | <=20.x |
| SetName | covered | manage_timeline, timeline_versions | write | 20.2 |
| GetIsEnabled | covered | get_timeline | safe | 21.1.2 |
| SetIsEnabled | covered | add_modifier, animate, asset_import and 38 more | write | 21.1.2 |
| GetStartFrame | covered | analyze_timeline, audio_view, check_guards and 22 more | safe | <=20.x |
| GetEndFrame | covered | check_guards, critique_edit, cut_review and 12 more | safe | <=20.x |
| GetTrackCount | covered | analyze_timeline, append_clips, arrange_items and 19 more | safe | <=20.x |
| GetItemListInTrack | covered | analyze_timeline, append_clips, arrange_items and 18 more | safe | <=20.x |
| GetItemsByUniqueIds | covered | resolve_by_uid | safe | <=20.x |
| GetSelectedClips | covered | analyze_timeline, arrange_items, edit_audio and 2 more | safe | 21.0.4 |
| GetCurrentTimecode | covered | export_current_frame, export_frame, fusion_templates and 9 more | safe | <=20.x |
| SetCurrentTimecode | covered | fusion_templates, grade_library, insert_element and 4 more | nav | <=20.x |
| GetCurrentVideoItem | covered | add_modifier, analyze_timeline, animate and 50 more | safe | <=20.x |
| AddMarker | covered | edit_job, edit_markers, review | write | <=20.x |
| DeleteMarkersByColor | covered | edit_markers | destructive | <=20.x |
| DeleteMarkerAtFrame | covered | edit_file, edit_markers | destructive | <=20.x |
| DeleteMarkerByCustomData | covered | edit_markers | destructive | <=20.x |
| GetMarkers | covered | edit_file, edit_job, edit_markers and 4 more | safe | <=20.x |
| GetMarkerByCustomData | covered | get_markers | safe | <=20.x |
| UpdateMarkerCustomData | covered | edit_markers | write | <=20.x |
| GetMarkerCustomData | covered | edit_markers | safe | <=20.x |
| GetCurrentClipThumbnailImage | covered | clip_thumbnail | safe | <=20.x |
| ExportFrame | covered | compare, cut_review, edit_job and 8 more | safe | 21.1.2 |
| ExportThumbnails | covered | contact_sheet, edit_file, edit_job and 2 more | safe | 21.2 |
| AddTrack | covered | fusion_templates, insert_element, insert_ograf_or_lottie and 3 more | write | <=20.x |
| DeleteTrack | covered | manage_tracks, place_title | destructive | <=20.x |
| GetTrackSubType | covered | analyze_timeline, edit_audio, get_audio and 5 more | safe | <=20.x |
| SetTrackEnable | covered | edit_job, manage_tracks | write | <=20.x |
| GetIsTrackEnabled | covered | analyze_timeline, edit_audio, get_audio and 5 more | safe | <=20.x |
| SetTrackLock | covered | manage_tracks | write | <=20.x |
| GetIsTrackLocked | covered | analyze_timeline, edit_audio, get_audio and 5 more | safe | <=20.x |
| DeleteClips | covered | arrange_items, edit_file, place_title and 1 more | destructive | <=20.x |
| DeleteGaps | covered | arrange_items | destructive | 21.1.2 |
| SetClipsLinked | covered | arrange_items, timeline_edit | write | <=20.x |
| MoveItems | covered | arrange_items, timeline_edit | write | 21.1.2 |
| NormalizeAudioLevel | covered | edit_audio | write | 21.1 |
| AutoAlignClips | covered | arrange_items | write | 21.1 |
| GetNormalizeAudioModes | covered | get_audio | safe | 21.1 |
| GetTrackName | covered | analyze_timeline, edit_audio, get_audio and 6 more | safe | <=20.x |
| SetTrackName | covered | manage_tracks, place_title | write | <=20.x |
| DuplicateTimeline | covered | begin_work_session, manage_timeline, reframe_timeline and 1 more | write | <=20.x |
| GrabStill | covered | gallery, grab_still, grade_library and 1 more | write | <=20.x |
| GrabAllStills | covered | gallery, grab_still | write | <=20.x |
| CreateCompoundClip | covered | arrange_items | write | <=20.x |
| CreateFusionClip | covered | arrange_items | write | <=20.x |
| Export | covered | interchange | export | 21.1 |
| GetSettings | covered | analyze_timeline, append_clips, check_guards and 25 more | safe | <=20.x |
| SetSettings | covered | manage_timeline, reframe_timeline, set_project_settings | write | 21.2 |
| GetStartTimecode | covered | append_clips, compare, cut_review and 14 more | safe | <=20.x |
| SetStartTimecode | covered | manage_timeline | write | <=20.x |
| ImportIntoTimeline | covered | interchange | write | <=20.x |
| InsertGeneratorIntoTimeline | covered | insert_element, place_title | write | <=20.x |
| InsertFusionGeneratorIntoTimeline | covered | insert_element, place_title | write | <=20.x |
| InsertFusionCompositionIntoTimeline | covered | insert_element, place_title | write | <=20.x |
| InsertOFXGeneratorIntoTimeline | covered | insert_element | write | <=20.x |
| InsertTitleIntoTimeline | covered | insert_element, place_title | write | <=20.x |
| InsertFusionTitleIntoTimeline | covered | fusion_templates, insert_element, place_title | write | <=20.x |
| CreateSubtitlesFromAudio | covered | analyze_timeline | write | 21.1.1 |
| GetUniqueId | covered | critique_edit, get_timeline, quality_gate | safe | <=20.x |
| DetectSceneCuts | covered | analyze_timeline | write | 21.1.1 |
| ConvertTimelineToStereo | covered | manage_timeline | destructive | <=20.x |
| GetNodeGraph | covered | apply_drx_safe, apply_grade, color_dctl and 2 more | safe | <=20.x |
| AnalyzeDolbyVision | covered | analyze_timeline | write | <=20.x |
| GetMediaPoolItem | covered | get_timeline | safe | <=20.x |
| GetMarkInOut | covered | get_timeline, manage_timeline, place_title | safe | <=20.x |
| SetMarkInOut | covered | manage_timeline, place_title | write | <=20.x |
| ClearMarkInOut | covered | manage_timeline, place_title | write | <=20.x |
| GetVoiceIsolationState | covered | get_audio | safe | 20.1 |
| SetVoiceIsolationState | covered | edit_audio | write | 20.1 |
| SetOutputBlanking | covered | manage_timeline | write | 21.1 |
| GetOutputBlanking | covered | get_timeline | safe | 21.1 |

## TimelineItem (113 of 113)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| GetType | covered | edit_job, get_item, review | safe | 21.1 |
| AddTransition | covered | clip_effects | write | 21.1 |
| GetName | covered | analyze_timeline, apply_drx_safe, apply_grade and 11 more | safe | <=20.x |
| SetName | covered | set_item | write | 20.2 |
| GetStart | covered | analyze_timeline, arrange_items, check_guards and 20 more | safe | <=20.x |
| GetEnd | covered | analyze_timeline, arrange_items, check_guards and 18 more | safe | <=20.x |
| SetStart | covered | set_item, timeline_edit | destructive | 21.2.1 |
| SetEnd | covered | set_item, timeline_edit | destructive | 21.2.1 |
| GetSourceStartFrame | covered | audio_view, cut_review, edit_file and 2 more | safe | <=20.x |
| GetSourceEndFrame | covered | get_item | safe | <=20.x |
| GetSourceStartTime | covered | get_item | safe | <=20.x |
| GetSourceEndTime | covered | get_item | safe | <=20.x |
| GetDuration | covered | append_clips, clip_zoom, fusion_templates and 5 more | safe | <=20.x |
| GetLeftOffset | covered | get_item, timeline_edit | safe | <=20.x |
| GetRightOffset | covered | get_item, timeline_edit | safe | <=20.x |
| SetLeftOffset | covered | set_item, timeline_edit | write | <=20.x |
| SetRightOffset | covered | set_item, timeline_edit | write | <=20.x |
| GetFusionCompCount | covered | animate, clip_zoom, critique_edit and 5 more | safe | <=20.x |
| GetFusionCompNameList | covered | add_modifier, animate, bulk_set and 16 more | safe | <=20.x |
| GetFusionCompByIndex | covered | add_modifier, animate, bulk_set and 19 more | safe | <=20.x |
| GetFusionCompByName | covered | add_modifier, animate, bulk_set and 14 more | safe | <=20.x |
| AddFusionComp | covered | animate, clip_zoom, file_apply and 1 more | write | <=20.x |
| AddEffect | covered | clip_effects | write | 21.1.2 |
| GetEffects | covered | add_modifier, animate, bulk_set and 16 more | safe | 21.1.2 |
| DeleteEffects | covered | clip_effects | destructive | 21.1.2 |
| GetMediaPoolItem | covered | audio_view, check_guards, critique_edit and 5 more | safe | <=20.x |
| AddMarker | covered | edit_markers | write | <=20.x |
| DeleteMarkersByColor | covered | edit_markers | destructive | <=20.x |
| DeleteMarkerAtFrame | covered | edit_markers | destructive | <=20.x |
| DeleteMarkerByCustomData | covered | edit_markers | destructive | <=20.x |
| ExportFrame | covered | compare, cut_review, edit_job and 8 more | safe | 21.1.2 |
| ExportThumbnails | covered | contact_sheet, edit_file, edit_job and 2 more | safe | 21.2 |
| GetMarkers | covered | edit_markers, get_markers | safe | <=20.x |
| GetMarkerByCustomData | covered | get_markers | safe | <=20.x |
| UpdateMarkerCustomData | covered | edit_markers | write | <=20.x |
| GetMarkerCustomData | covered | edit_markers | safe | <=20.x |
| SetProperties | covered | set_item | write | <=20.x |
| GetProperties | covered | check_guards, clip_effects, critique_edit and 2 more | safe | <=20.x |
| SetSpeed | covered | set_item, timeline_edit | write | <=20.x |
| GetSpeed | covered | get_item, timeline_edit | safe | <=20.x |
| AddFlag | covered | set_item | write | <=20.x |
| GetFlagList | covered | get_item, set_item | safe | <=20.x |
| ClearFlags | covered | set_item | write | <=20.x |
| GetStereoConvergenceValues | covered | get_item | safe | <=20.x |
| GetStereoLeftFloatingWindowParams | covered | get_item | safe | <=20.x |
| GetStereoRightFloatingWindowParams | covered | get_item | safe | <=20.x |
| GetClipColor | covered | get_item, set_item | safe | <=20.x |
| SetClipColor | covered | set_item | write | <=20.x |
| ClearClipColor | covered | set_item | write | <=20.x |
| ImportFusionComp | covered | file_apply, fusion_comps | write | <=20.x |
| ExportFusionComp | covered | file_apply, fusion_comps | export | <=20.x |
| DeleteFusionCompByName | covered | file_apply, fusion_comps | destructive | <=20.x |
| LoadFusionCompByName | covered | file_apply, fusion_comps | write | <=20.x |
| RenameFusionCompByName | covered | file_apply, fusion_comps | write | <=20.x |
| RenameVersionByName | covered | grade_versions | write | <=20.x |
| DeleteVersionByName | covered | grade_library, grade_versions | destructive | <=20.x |
| LoadVersionByName | covered | grade_library, grade_versions | write | <=20.x |
| AddVersion | covered | grade_library, grade_versions | write | <=20.x |
| GetVersionNameList | covered | grade_versions | safe | <=20.x |
| SetCDL | covered | apply_drx_safe, set_grade | write | <=20.x |
| GetCDL | covered | apply_drx_safe, get_grade, set_grade | safe | 21.2 |
| AddTake | covered | arrange_items | write | <=20.x |
| GetSelectedTakeIndex | covered | arrange_items, get_item | safe | <=20.x |
| GetTakesCount | covered | arrange_items, get_item | safe | <=20.x |
| AnalyzeAudioLevels | covered | measure_audio | safe | 21.1.2 |
| GetTakeByIndex | covered | get_item | safe | <=20.x |
| DeleteTakeByIndex | covered | arrange_items | destructive | <=20.x |
| SelectTakeByIndex | covered | arrange_items | write | <=20.x |
| FinalizeTake | covered | arrange_items | destructive | <=20.x |
| DecomposeInPlace | covered | arrange_items | destructive | 21.2.1 |
| CopyGrades | covered | apply_grade | destructive | <=20.x |
| ApplyAutoColor | covered | apply_grade | write | 21.2 |
| SetAutoColorEnabled | covered | apply_grade | write | 21.2 |
| GetAutoColorEnabled | covered | apply_grade, get_grade | safe | 21.2 |
| ClearAutoColor | covered | apply_grade | write | 21.2 |
| CopyAttributes | covered | arrange_items, timeline_edit | write | 21.1.2 |
| GetClipEnabled | covered | get_item | safe | <=20.x |
| SetClipEnabled | covered | render_in_place, set_item | write | <=20.x |
| GetCurrentVersion | covered | get_grade, grade_library, grade_versions | safe | <=20.x |
| UpdateSidecar | covered | arrange_items | write | <=20.x |
| GetUniqueId | covered | arrange_items, get_item | safe | <=20.x |
| LoadBurnInPreset | covered | set_item | write | <=20.x |
| CreateMagicMask | covered | enhance_clips | write | <=20.x |
| RegenerateMagicMask | covered | enhance_clips | write | <=20.x |
| Stabilize | covered | enhance_clips | write | <=20.x |
| SmartReframe | covered | enhance_clips, reframe_timeline | write | 21.1.1 |
| GetNodeGraph | covered | apply_drx_safe, apply_grade, color_dctl and 5 more | safe | <=20.x |
| GetColorGroup | covered | apply_drx_safe, apply_grade, color_dctl and 2 more | safe | <=20.x |
| AssignToColorGroup | covered | color_groups | write | <=20.x |
| RemoveFromColorGroup | covered | color_groups | write | <=20.x |
| ExportLUT | covered | luts | export | <=20.x |
| GetLinkedItems | covered | arrange_items, get_item, timeline_edit | safe | <=20.x |
| GetTrackTypeAndIndex | covered | arrange_items, get_item, insert_element and 5 more | safe | <=20.x |
| GetPosition | covered | get_item | safe | <=20.x |
| SetPosition | covered | fusion_templates, insert_element, place_title and 2 more | write | <=20.x |
| GetSourceAudioChannelMapping | covered | get_item | safe | <=20.x |
| SetSourceAudioChannelMapping | covered | edit_audio | write | 21.1 |
| GetIsColorOutputCacheEnabled | covered | get_item | safe | <=20.x |
| GetIsFusionOutputCacheEnabled | covered | get_item | safe | <=20.x |
| SetColorOutputCache | covered | set_item | write | <=20.x |
| SetFusionOutputCache | covered | set_item | write | <=20.x |
| GetVoiceIsolationState | covered | get_item | safe | 20.1 |
| SetVoiceIsolationState | covered | edit_audio | write | 20.1 |
| ResetAllNodeColors | covered | apply_grade | write | 20.2 |
| SetOutputBlanking | covered | set_item | write | 21.1 |
| GetOutputBlanking | covered | get_item | safe | 21.1 |
| SetUseTimelineForOutputBlanking | covered | set_item | write | <=20.x |
| GetUseTimelineForOutputBlanking | covered | get_item | safe | <=20.x |
| PerformMulticamSmartSwitch | covered | arrange_items | write | 21.1 |
| FlattenMulticam | covered | arrange_items | destructive | 21.1 |
| GetFades | covered | get_item | safe | <=20.x |
| SetFades | covered | set_item | write | <=20.x |
| RippleDeleteSilence | covered | edit_audio | destructive | 21.1.2 |

## ColorGroup (6 of 6)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| GetName | covered | color_groups, get_grade | safe | <=20.x |
| SetName | covered | color_groups | write | 20.2 |
| GetClipsInTimeline | covered | color_groups | safe | <=20.x |
| GetPhotosInPhotoAlbum | covered | color_groups | safe | <=20.x |
| GetPreClipNodeGraph | covered | apply_drx_safe, apply_grade, color_dctl and 2 more | safe | <=20.x |
| GetPostClipNodeGraph | covered | apply_drx_safe, apply_grade, color_dctl and 2 more | safe | <=20.x |

## Effect (6 of 6)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| GetInfo | covered | clip_effects, get_item | safe | 21.1.2 |
| GetIsEnabled | covered | clip_effects, get_item | safe | 21.1.2 |
| SetIsEnabled | covered | clip_effects | write | 21.1.2 |
| GetFusionComp | covered | add_modifier, animate, bulk_set and 14 more | safe | 21.1.2 |
| GetIndex | covered | clip_effects, get_item | safe | 21.1.2 |
| SetIndex | covered | clip_effects | write | 21.1.2 |

## Folder (15 of 15)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| GetName | covered | asset_import, list_media, manage_media | safe | <=20.x |
| SetName | covered | manage_media | write | 21.2.1 |
| GetParentFolder | covered | list_media, manage_media | safe | 21.1.2 |
| GetSubFolderList | covered | asset_import, list_media, manage_media | safe | <=20.x |
| GetClipList | covered | asset_import, gather_clips, import_media and 3 more | safe | <=20.x |
| GetIsFolderStale | covered | manage_media | safe | <=20.x |
| GetUniqueId | covered | (names and handles in every answer) | safe | <=20.x |
| Export | covered | manage_media | export | 21.1 |
| TranscribeAudio | covered | analyze_media | write | 21.0 |
| ClearTranscription | covered | analyze_media | destructive | <=20.x |
| PerformAudioClassification | covered | analyze_media | write | 21.0 |
| ClearAudioClassification | covered | analyze_media | destructive | 21.0 |
| RemoveMotionBlur | covered | analyze_media | write | 21.0 |
| AnalyzeForIntellisearch | covered | analyze_media | write | 21.0 |
| AnalyzeForSlate | covered | analyze_media | write | 21.0 |

## Gallery (8 of 8)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| GetAlbumName | covered | gallery, grab_still | safe | <=20.x |
| SetAlbumName | covered | gallery | write | <=20.x |
| GetCurrentStillAlbum | covered | gallery, grab_still, grade_library and 1 more | safe | <=20.x |
| SetCurrentStillAlbum | covered | gallery | nav | <=20.x |
| CreateGalleryStillAlbum | covered | gallery | write | <=20.x |
| CreateGalleryPowerGradeAlbum | covered | gallery | write | <=20.x |
| GetGalleryStillAlbums | covered | gallery | safe | <=20.x |
| GetGalleryPowerGradeAlbums | covered | gallery | safe | <=20.x |

## GalleryStillAlbum (6 of 6)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| GetStills | covered | gallery, grab_still | safe | <=20.x |
| GetLabel | covered | gallery | safe | <=20.x |
| SetLabel | covered | gallery, grab_still | write | <=20.x |
| ImportStills | covered | gallery | write | <=20.x |
| ExportStills | covered | gallery, grade_library, look_library | export | <=20.x |
| DeleteStills | covered | gallery, grade_library | destructive | <=20.x |

## Graph (15 of 15)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| GetNumNodes | covered | apply_drx_safe, apply_grade, color_dctl and 6 more | safe | <=20.x |
| SetLUT | covered | color_dctl, set_grade | write | <=20.x |
| GetLUT | covered | apply_drx_safe, apply_grade, get_grade | safe | <=20.x |
| SetNodeCacheMode | covered | set_grade | write | <=20.x |
| GetNodeCacheMode | covered | apply_drx_safe, apply_grade, get_grade | safe | <=20.x |
| GetNodeLabel | covered | apply_drx_safe, apply_grade, get_grade | safe | <=20.x |
| SetNodeLabel | covered | set_grade | write | 21.1.2 |
| GetNodeColor | covered | apply_drx_safe, apply_grade, get_grade | safe | 21.1.2 |
| SetNodeColor | covered | set_grade | write | 21.1.2 |
| GetToolsInNode | covered | apply_drx_safe, apply_grade, get_grade | safe | <=20.x |
| SetNodeEnabled | covered | set_grade | write | <=20.x |
| GetNodeEnabled | covered | apply_drx_safe, apply_grade, get_grade | safe | 21.2 |
| ApplyArriCdlLut | covered | apply_grade | destructive | <=20.x |
| ApplyGradeFromDRX | covered | apply_drx_safe, apply_grade, look_library | destructive | 21.1.1 |
| ResetAllGrades | covered | apply_grade | destructive | <=20.x |

## MediaStorage (11 of 11)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| GetMountedVolumeList | covered | browse_storage | safe | <=20.x |
| GetSubFolderList | covered | browse_storage | safe | <=20.x |
| GetFileList | covered | browse_storage | safe | <=20.x |
| RevealInStorage | covered | resolve_system | nav | <=20.x |
| AddItemListToMediaPool | covered | asset_import, import_media, insert_ograf_or_lottie and 1 more | write | <=20.x |
| AddClipMattesToMediaPool | covered | manage_media | write | <=20.x |
| AddTimelineMattesToMediaPool | covered | manage_media | write | <=20.x |
| StartCloneMedia | covered | clone_media | write | 21.1 |
| SetCloneToolSettings | covered | clone_media | write | 21.1 |
| StopCloneMedia | covered | clone_media | nav | 21.1 |
| GetCloneStatus | covered | clone_media | safe | 21.1 |

## PhotoAlbum (11 of 11)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| GetName | covered | manage_photos | safe | <=20.x |
| SetName | covered | manage_photos | write | 20.2 |
| GetUniqueId | covered | get_photos | safe | <=20.x |
| GetPhotoList | covered | get_photos, manage_photos | safe | <=20.x |
| ExportThumbnails | covered | photo_sheet | safe | 21.2 |
| GetCurrentItem | covered | get_photos | safe | <=20.x |
| DeletePhotos | covered | manage_photos | destructive | <=20.x |
| GetNodeGraph | covered | get_photos | safe | <=20.x |
| GetMediaPoolItem | covered | get_photos | safe | <=20.x |
| GrabStill | covered | manage_photos | write | <=20.x |
| GrabAllStills | covered | manage_photos | write | <=20.x |

## PhotoAlbumItem (48 of 48)

| Method | Status | Tool | Kind | Since |
|---|---|---|---|---|
| GetName | covered | apply_grade, clip_effects, file_apply and 3 more | safe | <=20.x |
| SetName | covered | set_photo | write | 20.2 |
| GetUniqueId | covered | get_photos | safe | <=20.x |
| GetFusionCompCount | covered | animate, file_apply, fusion_comps and 1 more | safe | <=20.x |
| GetFusionCompNameList | covered | add_modifier, animate, bulk_set and 16 more | safe | <=20.x |
| GetFusionCompByIndex | covered | add_modifier, animate, bulk_set and 14 more | safe | <=20.x |
| GetFusionCompByName | covered | add_modifier, animate, bulk_set and 14 more | safe | <=20.x |
| AddFusionComp | covered | animate, file_apply, fusion_comps | write | <=20.x |
| DeleteFusionCompByName | covered | file_apply, fusion_comps | destructive | <=20.x |
| LoadFusionCompByName | covered | file_apply, fusion_comps | write | <=20.x |
| RenameFusionCompByName | covered | file_apply, fusion_comps | write | <=20.x |
| ImportFusionComp | covered | file_apply, fusion_comps | write | <=20.x |
| ExportFusionComp | covered | file_apply, fusion_comps | export | <=20.x |
| GetMediaPoolItem | covered | get_photos | safe | <=20.x |
| AddFlag | covered | set_photo | write | <=20.x |
| GetFlagList | covered | get_photos, set_photo | safe | <=20.x |
| ClearFlags | covered | set_photo | write | <=20.x |
| GetClipColor | covered | get_photos | safe | <=20.x |
| SetClipColor | covered | set_photo | write | <=20.x |
| ClearClipColor | covered | set_photo | write | <=20.x |
| CopyGrades | covered | apply_grade | destructive | <=20.x |
| ApplyAutoColor | covered | apply_grade | write | 21.2 |
| SetAutoColorEnabled | covered | apply_grade | write | 21.2 |
| GetAutoColorEnabled | covered | apply_grade, get_grade | safe | 21.2 |
| ClearAutoColor | covered | apply_grade | write | 21.2 |
| GetCurrentVersion | covered | get_grade, grade_versions | safe | <=20.x |
| RenameVersionByName | covered | grade_versions | write | <=20.x |
| DeleteVersionByName | covered | grade_versions | destructive | <=20.x |
| LoadVersionByName | covered | grade_versions | write | <=20.x |
| AddVersion | covered | grade_versions | write | <=20.x |
| GetVersionNameList | covered | grade_versions | safe | <=20.x |
| SetCDL | covered | apply_drx_safe, set_grade | write | <=20.x |
| GetCDL | covered | apply_drx_safe, get_grade, set_grade | safe | 21.2 |
| GetNodeGraph | covered | apply_drx_safe, apply_grade, color_dctl and 2 more | safe | <=20.x |
| ResetAllNodeColors | covered | apply_grade | write | 20.2 |
| ExportLUT | covered | luts | export | <=20.x |
| GetColorGroup | covered | apply_drx_safe, apply_grade, color_dctl and 2 more | safe | <=20.x |
| AssignToColorGroup | covered | color_groups | write | <=20.x |
| RemoveFromColorGroup | covered | color_groups | write | <=20.x |
| LoadBurnInPreset | covered | set_photo | write | <=20.x |
| GetRatings | covered | get_photos | safe | <=20.x |
| SetRatings | covered | set_photo | write | <=20.x |
| AddEffect | covered | clip_effects | write | 21.1.2 |
| GetEffects | covered | add_modifier, animate, bulk_set and 16 more | safe | 21.1.2 |
| DeleteEffects | covered | clip_effects | destructive | 21.1.2 |
| ExportFrame | covered | compare, cut_review, edit_job and 6 more | safe | 21.1.2 |
| GetProperties | covered | get_photos | safe | <=20.x |
| SetProperties | covered | set_photo | write | <=20.x |

## Not supported in this version

Old methods that Resolve's README lists as replaced and that are not in the API file any more:

AddItemsToMediaPool, GetClips, GetCurrentDatabase, GetDatabaseList, GetFiles, GetFlags, GetFoldersInCurrentFolder, GetFusionCompNames, GetItemsInTrack, GetMountedVolumes, GetPresetList, GetPresets, GetProjectsInCurrentFolder, GetProperty, GetRenderJobs, GetRenderPresets, GetSetting, GetSubFolders, GetVersionNames, SetCurrentDatabase, SetPreset, SetProperty, SetSetting

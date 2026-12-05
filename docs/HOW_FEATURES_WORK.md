# How each feature can be driven

<!-- made by tools/catalog/routes.py; do not edit by hand -->

For every feature of [FEATURE_CATALOG](FEATURE_CATALOG.md): the best route, a fallback, the exact tool or file, and what is still
unknown. Order of preference: api > file > fusion > inside > outside > keys > ui > person. **A route here is a plan, not a result**:
Phase 3 tests every row live and writes the status with proof (docs/COVERAGE_MATRIX.md).

| Route | Features |
|---|---|
| api | 96 |
| file | 3 |
| fusion | 42 |
| inside | 0 |
| outside | 5 |
| keys | 0 |
| ui | 3 |
| person | 22 |
| info | 2 |

## What the Phase 2 experiments found (live, 21.2.0.6)

- **2.1 Trackers.** Tracker: 31 button inputs (TrackForward, TrackReverse, StopTracking, AddIntelliTrack...). SetInput('TrackForward', 1) does nothing from a script: time stays 0, the tracked center stays. PlanarTracker (Dimension.PlanarTracker): pattern polygon written by .setting and LoadSettings, then SetInput SetReferenceTimeToNow and TrackToEnd: 298 keys in under 10 s, Resolve alive. A fresh PlanarTracker's Track input is a spline with one key; the forum crash needs an empty one (checked before the press). CameraTracker: AutoTrack, DoSolve and 38 more buttons listed, not pressed.
- **2.2 Files.** PolylineMask: 4 points written in a .setting, LoadSettings, read back exactly with GetBezierPolyline. Paint: a Paint node plus a PolylineStroke modifier by .setting and LoadSettings; the stroke's colour inputs are Red, Green, Blue, Alpha; the red line rendered (frame proof). comp.Execute from outside runs late, not at once. Render presets: built-in ones cannot be exported; a saved one exports to <folder>/<name>.xml (the path is taken as a folder); it holds data levels (RecordDataLevel) but no audio normalize key. Fairlight presets: none in MCP_TEST. DRX: two exports with one CDL value changed differ in a compressed binary grade body (zstd): a grade library route (export once, apply anywhere), not a format to write.
- **2.3 Effect settings.** OFX through AddEffect: add, list, switch, order and copy work (Mirrors: frame changed 3.6); Effect.GetFusionComp gives nothing for OFX and opened floating windows that blocked the page API and ExportFrame until closed (new trap). The same ResolveFX as a node in the clip's Fusion composition (AddTool ofx.com.blackmagicdesign.resolvefx.Glow): 102 inputs, SetInput brightness 0.5 to 2.0 read back, frame changed 13.2 and 6.2. Fusion-category effects: GetFusionComp gives the node tree. CopyAttributes videoPlugins copies OFX effects; fusionEffects does not copy a clip's own composition.
- **2.4 Edit-page keyframes.** No AddKeyframe or other keyframe method in the 21.2 .pyi (only Get/SetKeyframeMode) and none in dir() of a live Timeline or TimelineItem. Route: Fusion keys (set_keys, animate, clip_zoom).

Research with sources: [RESEARCH_21x_SCRIPTING](RESEARCH_21x_SCRIPTING.md).

## Every feature

| Feature | Page | Route | Tool or call | Fallback | Still unknown |
|---|---|---|---|---|---|
| Project manager and libraries (`project.manager`) | project | api | project_manager, project_backup, list_projects | - | - |
| Project settings (`project.settings`) | project | api | set_project_settings, get_project_settings | presets kind=project_settings | keys that Resolve refuses silently (read back shows them) |
| Timeline settings (`project.timeline_settings`) | project | api | manage_timeline action=set_settings | - | - |
| System and user preferences (`project.preferences`) | project | api | presets kind=preferences (load a saved preset) | person | single preference keys have no setter (only presets) |
| Project settings presets (`project.presets`) | project | api | presets kind=project_settings | - | - |
| Layout presets (`project.layout_presets`) | project | api | presets kind=layout | - | - |
| Keyboard presets and commands (`project.keyboard`) | project | api | presets kind=keyboard (export, import, list); keyboard_command | - | - |
| Menu commands (`project.menus`) | project | ui | menu (Windows UI Automation, foreground) | keyboard_command | menus without a key need the window in front |
| Camera raw settings (`project.camera_raw`) | project | api | set_clip (clip properties), set_project_settings | person | which raw keys answer per camera |
| Proxies, optimized media and render cache (`project.performance`) | project | api | set_project_settings (cache, proxy keys); manage_media | - | generating optimized media has no API |
| Color management and ACES (`project.color_management`) | project | api | set_project_settings (color science keys) | - | - |
| HDR setup and grading (`project.hdr`) | project | api | set_project_settings | person | HDR analysis has no API |
| Image sizing (`project.sizing`) | project | api | set_project_settings, set_item (zoom, position, crop) | - | - |
| Data burn-in (`project.burn_in`) | project | api | presets kind=burn_in (export, load) | person | a new burn-in preset cannot be made by script |
| Resolve Live (`project.live`) | project | person | - | - | needs a live camera feed |
| Stereoscopic 3D (`project.stereo`) | project | api | sync_clips (join left and right) | person | - |
| Variables and keywords (`project.variables`) | project | api | insert_element (titles with %variables) | - | - |
| Control panels (`project.control_panels`) | project | person | - | - | hardware |
| Blackmagic Cloud (`project.cloud`) | project | api | cloud_projects | person | needs a Blackmagic Cloud account |
| Collaboration and remote grading (`project.collab`) | project | person | - | - | needs a project server |
| Workflow integrations and scripts (`project.workflow_integration`) | project | api | call, api_describe | - | - |
| Extras download manager (`project.extras`) | project | api | extras_packages | - | a download (asks the user) |
| DCTL (`project.dctl`) | project | api | luts (ValidateDCTL, EncryptDCTL), file_apply | - | - |
| Transport control (`project.tcp`) | project | person | - | - | hardware control |
| Import media (`media.import`) | media | api | import_media, browse_storage | - | - |
| Media pool and bins (`media.pool`) | media | api | manage_media, list_media, gather_clips | - | smart and power bins have no API |
| Clip metadata (`media.metadata`) | media | api | set_clip, get_clip | - | - |
| Media page inspector (`media.inspector`) | media | api | set_clip | - | - |
| Sync audio and video (`media.sync`) | media | api | sync_clips | - | - |
| Clip attributes (`media.attributes`) | media | api | set_clip (properties), set_item | person | rotation flags of phone clips (rich42: checked in Phase 4) |
| Import and conform timelines (`media.conform`) | media | api | interchange | - | - |
| Scene cut detection (`media.scene_detect`) | media | api | analyze_timeline (DetectSceneCuts) | outside: analyze | - |
| Ingest from tape and film scanner (`media.tape`) | media | person | - | - | hardware |
| Transcription (`media.transcribe`) | media | api | analyze_media (TranscribeAudio), set_clip (SetTranscription) | outside: analyze (faster-whisper) | Tamil quality (Phase 4) |
| AI analysis of clips (`media.ai_analysis`) | media | api | analyze_media | - | needs the AI Extras packages |
| Clone media (`media.clone`) | media | api | clone_media | - | - |
| Multicam clips (`media.multicam_clip`) | media | api | sync_clips (CreateMulticamClip) | - | - |
| Photo page (`photo.page`) | photo | api | get_photos, manage_photos, set_photo, render_photos | - | - |
| Photo effects (`photo.effects`) | photo | api | clip_effects (photo items) | - | - |
| Cut page (`cut.page`) | cut | api | timeline_edit, append_clips (same timeline model as the edit page) | keyboard_command | cut-page-only tools (source tape, smart insert) are UI |
| Trimming in the cut page (`cut.trim`) | cut | api | timeline_edit, set_item | - | - |
| Cut page inspector and effects (`cut.inspector`) | cut | api | set_item, clip_effects | - | - |
| Quick export (`cut.quick_export`) | cut | api | render_timeline (quick export presets) | - | - |
| Edit page and timelines (`edit.page`) | edit | api | manage_timeline, get_timeline, list_timelines | - | - |
| Editing basics (`edit.basics`) | edit | api | append_clips, timeline_edit (insert, overwrite, fill) | - | replace and fit-to-fill are built from cuts and speed |
| Edit page inspector (`edit.inspector`) | edit | api | set_item, get_item | - | - |
| Modify clips in the timeline (`edit.modify`) | edit | api | arrange_items, set_item | - | - |
| Blade (split) (`edit.blade`) | edit | api | timeline_edit action=cut | keyboard_command (razor) | - |
| Ripple delete and ripple trim (`edit.ripple`) | edit | api | arrange_items (ripple delete), timeline_edit (trim and close) | - | - |
| Roll edit (`edit.roll`) | edit | api | timeline_edit (trim both sides) | keyboard_command | - |
| Slip (`edit.slip`) | edit | api | set_item (source in and out) | keyboard_command | - |
| Slide (`edit.slide`) | edit | api | set_item (position of the clip and the neighbours' trims) | keyboard_command | - |
| Delete gaps (`edit.gaps`) | edit | api | arrange_items action=close_gaps (DeleteGaps) | - | - |
| Remove silence (`edit.silence`) | edit | api | edit_audio (RippleDeleteSilence) | outside: analyze + plan_parts | - |
| Text-based editing (`edit.text_based`) | edit | outside | analyze (words with times) + plan_parts + append_clips | person | Resolve's own text-based editing has no API |
| Markers and flags (`edit.markers`) | edit | api | edit_markers, get_markers | - | - |
| Multicam editing (`edit.multicam`) | edit | api | sync_clips, arrange_items (switch, flatten) | person | live angle cutting is UI |
| Compound clips, nested timelines, take selectors (`edit.compound`) | edit | api | arrange_items (compound), timeline_edit | - | take selectors have no API |
| Audio in the edit page (`edit.audio`) | edit | api | edit_audio, set_item (volume, fades) | - | - |
| Media management (`edit.media_management`) | edit | person | - | - | the media management dialog has no API |
| Effects on clips (`edit.effects`) | edit | api | clip_effects (add, on, off, order, copy) | fusion: the same ResolveFX as a node in the clip's Fusion composition (settings) | OFX effect settings have no API route: Effect.GetFusionComp gives nothing for OFX and opens windows that block the page API (Phase 2) |
| Paste attributes (`edit.copy_attributes`) | edit | api | arrange_items / timeline_edit (CopyAttributes) | - | fusionEffects does not copy a clip's own Fusion composition (Phase 2) |
| Transitions (`edit.transitions`) | edit | api | clip_effects action=add_transition (AddTransition, Get/SetProperty) | fusion: whip and zoom moves built in Fusion | - |
| Titles (`edit.titles`) | edit | api | place_title, insert_element, fusion_templates | - | - |
| Generators and stills (`edit.generators`) | edit | api | insert_element, place_title kind=generator | - | - |
| Adjustment clip (`edit.adjustment_clip`) | edit | api | place_title kind=generator (Adjustment Clip) | - | grade and effects on it: as for any clip |
| Compositing and transforms (`edit.compositing`) | edit | api | set_item (composite mode, opacity, zoom, position, crop) | fusion | - |
| Speed and retime (`edit.speed`) | edit | api | set_item (SetSpeed: constant speed) | outside: retime_media (ramps, freeze, reverse) | speed ramps (retime curve) have no API |
| Subtitles and captions (`edit.subtitles`) | edit | api | analyze_timeline (CreateSubtitlesFromAudio), import_media (.srt) | fusion: captions as titles (plan_parts captions) | putting an SRT on a subtitle track by script crashes Resolve (quirk srt-append-crash) |
| Keyframes on the edit page (`edit.keyframes`) | edit | fusion | set_keys, animate, clip_zoom (Fusion keys) | - | edit-page keyframes: not in the .pyi or dir() of 21.2 (Phase 2) |
| VFX Connect (`edit.vfx_connect`) | edit | person | - | - | - |
| Stabilization (`edit.stabilize`) | edit | api | enhance_clips action=stabilize | person | - |
| Lens correction and dynamic zoom (`edit.lens_correction`) | edit | api | set_item (lens correction, dynamic zoom properties) | - | which properties answer |
| Smart reframe (`edit.smart_reframe`) | edit | api | reframe_timeline, enhance_clips | - | - |
| Normalize audio (`edit.normalize`) | edit | api | edit_audio action=normalize (NormalizeAudioLevel, 14 standards) | outside: ffmpeg loudnorm after the render | - |
| Timeline export (`edit.timeline_export`) | edit | api | interchange (export), export_frame, contact_sheet | - | - |
| Fusion page and node editor (`fusion.page`) | fusion | fusion | edit_fusion, fusion_build, fusion_update, get_fusion | - | - |
| Saver nodes (`fusion.saver`) | fusion | fusion | edit_fusion (Saver) | - | - |
| Groups, macros and templates (`fusion.macros`) | fusion | fusion | save_macro, install_fusion_template | - | - |
| Fusion viewers (`fusion.viewers`) | fusion | ui | ui_look | - | viewers are a screen; frames come from export_frame |
| Fusion inspector and inputs (`fusion.inspector`) | fusion | fusion | edit_fusion op=set_inputs, bulk_set, fusion_tools | - | - |
| Fusion keyframes and splines (`fusion.keyframes`) | fusion | fusion | set_keys, animate, fusion_update | - | SetKeyFrames left handle after a manual spline edit (forum t=238689) |
| Motion paths (`fusion.motion_paths`) | fusion | fusion | add_modifier (path), run_recipe | - | - |
| Modifiers, expressions, custom controls (`fusion.modifiers`) | fusion | fusion | add_modifier, fusion_call (SetExpression) | - | - |
| Fusion preferences (`fusion.preferences`) | fusion | api | set_project_settings | person | - |
| Image processing and color in Fusion (`fusion.processing`) | fusion | fusion | edit_fusion (inputs of each tool) | - | - |
| Compositing layers (`fusion.layers`) | fusion | fusion | edit_fusion, fusion_build | - | - |
| Rotoscoping with masks (`fusion.masks`) | fusion | file | file_apply / fusion_comps load: a .setting with Polyline points (LoadSettings) | fusion: shapes (Rectangle, Ellipse) with set_inputs | render proof in Phase 3 |
| Paint (`fusion.paint`) | fusion | file | a .setting with a Paint node and a PolylineStroke (LoadSettings) | person | color inputs are Red/Green/Blue of the stroke; one stroke rendered (Phase 2) |
| Tracker (`fusion.tracker`) | fusion | ui | - | fusion.planar_tracker | the point Tracker's TrackForward button does nothing from a script (Phase 2) |
| Planar tracker (`fusion.planar_tracker`) | fusion | file | pattern polygon by .setting (LoadSettings), then SetInput SetReferenceTimeToNow and TrackToEnd | person | the press crashes Resolve when the Track spline is empty (forum t=240533): check first |
| OpenFX, ResolveFX and Fuse plug-ins in Fusion (`fusion.plugins`) | fusion | fusion | edit_fusion op=add_tool (ofx.com.blackmagicdesign.resolvefx.*) | - | - |
| 3D compositing (`fusion.3d`) | fusion | fusion | edit_fusion, fusion_build, run_recipe | - | - |
| 3D camera tracking (`fusion.camera_tracker`) | fusion | fusion | SetInput AutoTrack, DoSolve buttons (listed, not pressed yet) | person | - |
| Particles (`fusion.particles`) | fusion | fusion | run_recipe (particles), fusion_build | - | - |
| Optical flow and stereo (`fusion.optical_flow`) | fusion | fusion | edit_fusion | - | - |
| 2D effect nodes (`fusion.nodes_2d`) | fusion | fusion | edit_fusion, fusion_build | - | - |
| Text+ and shapes (`fusion.text`) | fusion | fusion | place_title, edit_fusion (Text+ inputs), animate (Follower) | - | - |
| Keyers and mattes (`fusion.mattes`) | fusion | fusion | edit_fusion (keyers) | - | - |
| Deep image (`fusion.deep`) | fusion | fusion | edit_fusion | - | - |
| I/O, LUT, metadata, misc, position nodes (`fusion.io_meta`) | fusion | fusion | edit_fusion | - | - |
| Krokodove nodes (`fusion.krokodove`) | fusion | fusion | edit_fusion | - | - |
| VR nodes (`fusion.vr`) | fusion | fusion | edit_fusion | - | - |
| Tracking node reference (`fusion.tracking_nodes`) | fusion | fusion | as fusion.tracker and fusion.planar_tracker | - | - |
| Layer nodes (`fusion.layer_nodes`) | fusion | fusion | edit_fusion | - | - |
| Color page (`color.page`) | color | api | get_grade, set_grade, open_page | - | - |
| Automatic grading and imported grades (`color.auto`) | color | api | apply_grade (auto color, copy, DRX), set_grade (CDL) | - | - |
| Camera raw palette (`color.raw`) | color | api | set_clip (raw properties) | person | - |
| Primaries wheels and bars (`color.primaries`) | color | api | set_grade (CDL: slope, offset, power, saturation) | file: grade_library (DRX made from CDL) | wheels beyond CDL (contrast, pivot, temperature) have no API |
| HDR palette (`color.hdr_palette`) | color | person | - | ui | no API |
| RGB mixer (`color.rgb_mixer`) | color | person | - | ui | no API |
| Curves (`color.curves`) | color | person | - | ui; file: a LUT made outside (look_library) | no API |
| ColorSlice (`color.slice`) | color | person | - | ui | no API |
| Color warper (`color.warper`) | color | person | - | ui | no API |
| Qualifiers (`color.qualifiers`) | color | person | - | ui | no API; a DRX from a grade made by hand can carry it (grade library) |
| Power windows (`color.windows`) | color | person | - | ui | no API; a DRX from a grade made by hand can carry it |
| Magic mask (`color.magic_mask`) | color | api | enhance_clips action=magic_mask | ui_screen (strokes) | the strokes that say what to mask are UI |
| Window tracking (`color.tracker`) | color | person | - | ui | window tracking has no API |
| Gallery and stills (`color.gallery`) | color | api | gallery, grab_still | - | - |
| Grade management (`color.grade_management`) | color | api | apply_grade, grade_versions, color_groups | - | - |
| Node editing (`color.nodes`) | color | api | set_grade (node on/off, label, color, LUT), get_grade | - | adding nodes has no API |
| Keyframes on the color page (`color.keyframes`) | color | api | keyframe_mode | person | grade keyframes have no API |
| LUTs (`color.luts`) | color | api | luts, set_grade (LUT), look_library | - | - |
| ResolveFX and OpenFX on the color page (`color.resolvefx`) | color | api | clip_effects (OFX on the clip) | fusion (settings) | color-page node effects have no API |
| Sizing and stabilization (`color.sizing`) | color | api | set_item (zoom, pan, rotate) | - | - |
| Motion effects and blur palettes (`color.motion_blur`) | color | person | - | ui | noise reduction and motion blur palettes have no API |
| Relight (`color.relight`) | color | fusion | edit_fusion op=add_tool (ofx ...resolvefx.Relight) | api: clip_effects (on, off) | settings in Fusion; render proof in Phase 3 |
| Depth map (`color.depth_map`) | color | fusion | edit_fusion op=add_tool (ofx ...resolvefx.DepthMap) | api: clip_effects | - |
| Face refinement (`color.face_refinement`) | color | fusion | edit_fusion op=add_tool (ofx ...resolvefx.FaceRefinement) | api: clip_effects | needs face tracking inside the effect |
| ResolveFX blur family (`color.fx_blur`) | color | fusion | edit_fusion op=add_tool (ofx ...resolvefx.*) | api: clip_effects | - |
| ResolveFX color family (`color.fx_color`) | color | fusion | edit_fusion op=add_tool | api: clip_effects | - |
| ResolveFX film emulation (`color.fx_film`) | color | fusion | edit_fusion op=add_tool | api: clip_effects | - |
| ResolveFX generate (`color.fx_generate`) | color | fusion | edit_fusion op=add_tool | api: clip_effects | - |
| ResolveFX key (`color.fx_key`) | color | fusion | edit_fusion op=add_tool | api: clip_effects | - |
| ResolveFX light (`color.fx_light`) | color | fusion | edit_fusion op=add_tool (Glow: frame proof in Phase 2) | api: clip_effects | - |
| ResolveFX OpenColorIO (`color.fx_ocio`) | color | fusion | edit_fusion op=add_tool | api: clip_effects | - |
| ResolveFX refine (`color.fx_refine`) | color | fusion | edit_fusion op=add_tool | api: clip_effects | - |
| ResolveFX revival (`color.fx_revival`) | color | fusion | edit_fusion op=add_tool | api: clip_effects | - |
| ResolveFX sharpen (`color.fx_sharpen`) | color | fusion | edit_fusion op=add_tool | api: clip_effects | - |
| ResolveFX stylize (`color.fx_stylize`) | color | fusion | edit_fusion op=add_tool | api: clip_effects (Mirrors: frame proof in Phase 2) | - |
| ResolveFX temporal (`color.fx_temporal`) | color | fusion | edit_fusion op=add_tool | api: clip_effects | - |
| ResolveFX texture (`color.fx_texture`) | color | fusion | edit_fusion op=add_tool | api: clip_effects | - |
| ResolveFX transform (`color.fx_transform`) | color | fusion | edit_fusion op=add_tool | api: clip_effects | - |
| ResolveFX warp (`color.fx_warp`) | color | fusion | edit_fusion op=add_tool | api: clip_effects | - |
| Fairlight page (`fairlight.page`) | fairlight | api | get_audio, open_page | - | - |
| Tracks, buses and patching (`fairlight.tracks`) | fairlight | api | manage_tracks | person | buses and patching have no API |
| Recording and ADR (`fairlight.record`) | fairlight | person | - | - | recording needs a person at a microphone |
| Fairlight editing (`fairlight.edit`) | fairlight | api | timeline_edit, set_item (audio clips) | - | - |
| Fairlight inspector (`fairlight.inspector`) | fairlight | api | set_item (volume, pan), edit_audio | - | - |
| Mixer (`fairlight.mixer`) | fairlight | person | - | ui | faders, track EQ and dynamics have no API |
| EQ (`fairlight.eq`) | fairlight | api | clip_effects category=audio (Fairlight FX EQ on a clip) | person | track EQ has no API; clip FX settings: unknown (Phase 3) |
| Dynamics (`fairlight.dynamics`) | fairlight | api | clip_effects category=audio (Fairlight FX dynamics on a clip) | person | settings: unknown (Phase 3) |
| Limiter and loudness target (`fairlight.limiter`) | fairlight | outside | ffmpeg loudnorm and true-peak limit on the rendered file | api: edit_audio normalize; clip_effects (Fairlight FX Limiter) | render presets do not store a normalize setting (Phase 2) |
| Mix automation (`fairlight.automation`) | fairlight | outside | audio_premix (a ducked music file) | person | automation has no API |
| Track groups (`fairlight.groups`) | fairlight | person | - | - | no API |
| Fairlight FX and audio plug-ins (`fairlight.fx`) | fairlight | api | clip_effects category=audio | - | settings of Fairlight FX: unknown (Phase 3) |
| Voice isolation (`fairlight.voice_isolation`) | fairlight | api | edit_audio action=voice_isolation | - | - |
| Dialogue leveler (`fairlight.dialogue_leveler`) | fairlight | api | clip_effects category=audio (Dialogue Leveler) | person | settings: unknown |
| AI audio assistant (`fairlight.ai_assistant`) | fairlight | person | - | - | no API |
| Ducking (`fairlight.ducking`) | fairlight | outside | audio_premix | person | Resolve's ducker has no API |
| Meters and loudness (`fairlight.meters`) | fairlight | outside | measure_audio, audio_view | - | - |
| Immersive audio (`fairlight.immersive`) | fairlight | person | - | - | no API |
| Fairlight presets (`fairlight.presets`) | fairlight | api | get_audio, ApplyFairlightPresetToCurrentTimeline (call) | - | this project has no Fairlight presets (Phase 2); what they store is unknown |
| Clip normalize and audio analysis (`fairlight.normalize`) | fairlight | api | edit_audio action=normalize, measure_audio | - | - |
| AI speech generator (`fairlight.speech`) | fairlight | api | generate_speech | - | needs the AI Extras package |
| Deliver page and render queue (`deliver.page`) | deliver | api | render_timeline, set_render, render_jobs | - | - |
| DCP and IMF (`deliver.dcp`) | deliver | api | set_render (format) | person | needs a licence for some packages |
| Deliver to tape (`deliver.tape`) | deliver | person | - | - | hardware |
| Photo export (`deliver.photo`) | deliver | api | render_photos | - | - |
| Quick export presets (`deliver.quick_export`) | deliver | api | render_timeline (quick export presets) | - | - |
| AI features (New Features Guide) (`ai.features`) | ai | api | analyze_media, analyze_timeline, enhance_clips, edit_audio, generate_speech | person | per feature, in ai_feature entries |
| New Features Guide 21 headings (`reference.new21`) | reference | info | - | - | - |
| Manual parts that explain, not do (`reference.manual_other`) | reference | info | - | - | - |

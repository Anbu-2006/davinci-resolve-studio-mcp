# Coverage matrix: what an AI can reach in Resolve through this server

<!-- made by tools/catalog/reach.py from src/resolve_studio_mcp/data/coverage.json; do not edit by hand -->

Resolve Studio 21.2.0.6, tried live through this server's tools (an MCP client, as an AI app), on RSMCP timelines of MCP_TEST.
A 'reached' row has a read-back, and for anything you can see or hear a frame difference or a loudness measurement (rule R9).
173 of 173 features have a status.

| Status | Features |
|---|---|
| reached_api | 69 |
| reached_file | 7 |
| reached_fusion | 30 |
| reached_outside | 5 |
| reached_keys | 0 |
| ui_only | 14 |
| person_only | 8 |
| broken | 0 |
| not_tested | 40 |

| Page | reached_api | reached_file | reached_fusion | reached_outside | reached_keys | ui_only | person_only | broken | not_tested |
|---|---|---|---|---|---|---|---|---|---|
| ai | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| color | 11 | 4 | 15 | 0 | 0 | 6 | 0 | 0 | 3 |
| cut | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| deliver | 1 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 3 |
| edit | 25 | 0 | 1 | 1 | 0 | 1 | 1 | 0 | 4 |
| fairlight | 7 | 0 | 0 | 4 | 0 | 4 | 1 | 0 | 5 |
| fusion | 0 | 3 | 14 | 0 | 0 | 2 | 0 | 0 | 10 |
| media | 10 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 2 |
| photo | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| project | 10 | 0 | 0 | 0 | 0 | 1 | 4 | 0 | 9 |
| reference | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |

## Every feature

| Feature | Page | Route | Status | Proof | Build | Date | Note |
|---|---|---|---|---|---|---|---|
| Project manager and libraries (`project.manager`) | project | api | reached_api | project.manager@20261205-192600 | 21.2.0.6 | 2026-12-05 |  |
| Project settings (`project.settings`) | project | api | reached_api | project.settings@20261205-194537 | 21.2.0.6 | 2026-12-05 |  |
| Timeline settings (`project.timeline_settings`) | project | api | reached_api | project.timeline_settings@20261205-192602 | 21.2.0.6 | 2026-12-05 |  |
| System and user preferences (`project.preferences`) | project | api | not_tested |  | 21.2.0.6 | 2026-12-05 | listed ({'presets': []}); loading one is not tried: rule R3 keeps your preferences |
| Project settings presets (`project.presets`) | project | api | reached_api | project.presets@20261205-192602 | 21.2.0.6 | 2026-12-05 |  |
| Layout presets (`project.layout_presets`) | project | api | not_tested |  | 21.2.0.6 | 2026-12-05 | listed ({'presets': []}); loading one is not tried: rule R3 keeps your layouts |
| Keyboard presets and commands (`project.keyboard`) | project | api | reached_api | project.keyboard@20261205-194538 | 21.2.0.6 | 2026-12-05 |  |
| Menu commands (`project.menus`) | project | ui | ui_only |  | 21.2.0.6 | 2026-12-05 | menus without a key need the window in front |
| Camera raw settings (`project.camera_raw`) | project | api | not_tested |  | 21.2.0.6 | 2026-12-05 | no camera raw clip in MCP_TEST |
| Proxies, optimized media and render cache (`project.performance`) | project | api | not_tested |  | 21.2.0.6 | 2026-12-05 | cache and proxy keys are project settings (see project.settings); making optimized media has no API |
| Color management and ACES (`project.color_management`) | project | api | not_tested |  | 21.2.0.6 | 2026-12-05 | read only ({'colorScienceMode': 'davinciYRGB', 'colorSpaceTimeline': 'Rec.709 (Scene)', 'colorSpaceOutput': 'Rec.709 (Scene)'}); a switch of the color science f |
| HDR setup and grading (`project.hdr`) | project | api | not_tested |  | 21.2.0.6 | 2026-12-05 | needs an HDR timeline and monitor; the setting keys are written like other project settings |
| Image sizing (`project.sizing`) | project | api | reached_api | project.sizing@20261205-194538 | 21.2.0.6 | 2026-12-05 |  |
| Data burn-in (`project.burn_in`) | project | api | reached_api | project.burn_in@20261205-194155 | 21.2.0.6 | 2026-12-05 | presets listed; a new burn-in preset cannot be made by script |
| Resolve Live (`project.live`) | project | person | person_only |  | 21.2.0.6 | 2026-12-05 | needs a live camera feed |
| Stereoscopic 3D (`project.stereo`) | project | api | not_tested |  | 21.2.0.6 | 2026-12-05 | no left and right eye clips |
| Variables and keywords (`project.variables`) | project | api | not_tested |  | 21.2.0.6 | 2026-12-05 | a %variable in a title is not rendered in this test |
| Control panels (`project.control_panels`) | project | person | person_only |  | 21.2.0.6 | 2026-12-05 | hardware |
| Blackmagic Cloud (`project.cloud`) | project | api | not_tested |  | 21.2.0.6 | 2026-12-05 | needs a Blackmagic Cloud account |
| Collaboration and remote grading (`project.collab`) | project | person | person_only |  | 21.2.0.6 | 2026-12-05 | needs a project server |
| Workflow integrations and scripts (`project.workflow_integration`) | project | api | reached_api | project.workflow_integration@20261205-194155 | 21.2.0.6 | 2026-12-05 |  |
| Extras download manager (`project.extras`) | project | api | reached_api | project.extras@20261205-194155 | 21.2.0.6 | 2026-12-05 | listed; installing is a download that asks the user |
| DCTL (`project.dctl`) | project | api | reached_api | project.dctl@20261205-194155 | 21.2.0.6 | 2026-12-05 |  |
| Transport control (`project.tcp`) | project | person | person_only |  | 21.2.0.6 | 2026-12-05 | hardware control |
| Import media (`media.import`) | media | api | reached_api | media.import@20261205-194156 | 21.2.0.6 | 2026-12-05 |  |
| Media pool and bins (`media.pool`) | media | api | reached_api | media.pool@20261205-194156 | 21.2.0.6 | 2026-12-05 |  |
| Clip metadata (`media.metadata`) | media | api | reached_api | media.metadata@20261205-194156 | 21.2.0.6 | 2026-12-05 |  |
| Media page inspector (`media.inspector`) | media | api | reached_api | media.inspector@20261205-194156 | 21.2.0.6 | 2026-12-05 |  |
| Sync audio and video (`media.sync`) | media | api | not_tested |  | 21.2.0.6 | 2026-12-05 | no separate sound recording to sync |
| Clip attributes (`media.attributes`) | media | api | reached_api | media.attributes@20261205-194156 | 21.2.0.6 | 2026-12-05 | attributes read; the phone rotation is checked on rich42 in Phase 4 |
| Import and conform timelines (`media.conform`) | media | api | reached_api | media.conform@20261205-194158 | 21.2.0.6 | 2026-12-05 |  |
| Scene cut detection (`media.scene_detect`) | media | api | reached_api | media.scene_detect@20261205-225909 | 21.2.0.6 | 2026-12-05 | one continuous take: few or no cuts are right |
| Ingest from tape and film scanner (`media.tape`) | media | person | person_only |  | 21.2.0.6 | 2026-12-05 | hardware |
| Transcription (`media.transcribe`) | media | api | reached_api | media.transcribe@20261205-194202 | 21.2.0.6 | 2026-12-05 | the text of a Tamil talk is judged by the user in Phase 4 |
| AI analysis of clips (`media.ai_analysis`) | media | api | reached_api | media.ai_analysis@20261205-195404 | 21.2.0.6 | 2026-12-05 |  |
| Clone media (`media.clone`) | media | api | not_tested |  | 21.2.0.6 | 2026-12-05 | copies a camera card: needs the user's agreement and a card |
| Multicam clips (`media.multicam_clip`) | media | api | reached_api | media.multicam_clip@20261205-194538 | 21.2.0.6 | 2026-12-05 |  |
| Photo page (`photo.page`) | photo | api | reached_api | photo.page@20261205-195117 | 21.2.0.6 | 2026-12-05 |  |
| Photo effects (`photo.effects`) | photo | api | not_tested |  | 21.2.0.6 | 2026-12-05 | needs a photo on the Photo page (the sweep skipped photo effects for the same reason) |
| Cut page (`cut.page`) | cut | api | reached_api | cut.page@20261205-225911 | 21.2.0.6 | 2026-12-05 |  |
| Trimming in the cut page (`cut.trim`) | cut | api | reached_api | cut.trim@20261205-225914 | 21.2.0.6 | 2026-12-05 |  |
| Cut page inspector and effects (`cut.inspector`) | cut | api | reached_api | cut.inspector@20261205-225916 | 21.2.0.6 | 2026-12-05 |  |
| Quick export (`cut.quick_export`) | cut | api | not_tested |  | 21.2.0.6 | 2026-12-05 | a render: needs the user's approval (Phase 5) |
| Edit page and timelines (`edit.page`) | edit | api | reached_api | edit.page@20261205-194538 | 21.2.0.6 | 2026-12-05 |  |
| Editing basics (`edit.basics`) | edit | api | reached_api | edit.basics@20261205-194540 | 21.2.0.6 | 2026-12-05 |  |
| Edit page inspector (`edit.inspector`) | edit | api | reached_api | edit.inspector@20261205-192440 | 21.2.0.6 | 2026-12-05 |  |
| Modify clips in the timeline (`edit.modify`) | edit | api | reached_api | edit.modify@20261205-194542 | 21.2.0.6 | 2026-12-05 |  |
| Blade (split) (`edit.blade`) | edit | api | reached_api | edit.blade@20261205-194543 | 21.2.0.6 | 2026-12-05 |  |
| Ripple delete and ripple trim (`edit.ripple`) | edit | api | reached_api | edit.ripple@20261205-194558 | 21.2.0.6 | 2026-12-05 |  |
| Roll edit (`edit.roll`) | edit | api | not_tested |  | 21.2.0.6 | 2026-12-05 | no single call: built from trims of two clips (edit.ripple, edit.blade are reached) |
| Slip (`edit.slip`) | edit | api | not_tested |  | 21.2.0.6 | 2026-12-05 | no single call: Get/SetLeftOffset and RightOffset exist (21.1.2) but slip is not tested |
| Slide (`edit.slide`) | edit | api | not_tested |  | 21.2.0.6 | 2026-12-05 | no single call: built from the clip's position and its neighbours' trims |
| Delete gaps (`edit.gaps`) | edit | api | reached_api | edit.gaps@20261205-225534 | 21.2.0.6 | 2026-12-05 |  |
| Remove silence (`edit.silence`) | edit | api | reached_api | edit.silence@20261205-194602 | 21.2.0.6 | 2026-12-05 |  |
| Text-based editing (`edit.text_based`) | edit | outside | reached_outside | 0.4.0: analyze (word times) + plan_parts cuts built a cut without the pauses (test_planparts, LIVE_TEST_REPORT) | 21.2.0.6 | 2026-12-05 |  |
| Markers and flags (`edit.markers`) | edit | api | reached_api | edit.markers@20261205-194603 | 21.2.0.6 | 2026-12-05 |  |
| Multicam editing (`edit.multicam`) | edit | api | not_tested |  | 21.2.0.6 | 2026-12-05 | a multicam clip is made (media.multicam_clip); switching angles on a timeline is not tested |
| Compound clips, nested timelines, take selectors (`edit.compound`) | edit | api | reached_api | edit.compound@20261205-194605 | 21.2.0.6 | 2026-12-05 |  |
| Audio in the edit page (`edit.audio`) | edit | api | reached_api | edit.audio@20261205-194606 | 21.2.0.6 | 2026-12-05 |  |
| Media management (`edit.media_management`) | edit | ui | ui_only |  | 21.2.0.6 | 2026-12-05 | the media management dialog has no API |
| Effects on clips (`edit.effects`) | edit | api | reached_api | edit.effects@20261205-194608 | 21.2.0.6 | 2026-12-05 |  |
| Paste attributes (`edit.copy_attributes`) | edit | api | reached_api | edit.copy_attributes@20261205-194610 | 21.2.0.6 | 2026-12-05 |  |
| Transitions (`edit.transitions`) | edit | api | reached_api | edit.transitions@20261205-194612 | 21.2.0.6 | 2026-12-05 |  |
| Titles (`edit.titles`) | edit | api | reached_api | edit.titles@20261205-194630 | 21.2.0.6 | 2026-12-05 |  |
| Generators and stills (`edit.generators`) | edit | api | reached_api | edit.generators@20261205-194632 | 21.2.0.6 | 2026-12-05 |  |
| Adjustment clip (`edit.adjustment_clip`) | edit | api | reached_api | edit.adjustment_clip@20261205-194635 | 21.2.0.6 | 2026-12-05 | placed; what it changes is the grade or effect on it |
| Compositing and transforms (`edit.compositing`) | edit | api | reached_api | edit.compositing@20261205-194637 | 21.2.0.6 | 2026-12-05 |  |
| Speed and retime (`edit.speed`) | edit | api | reached_api | edit.speed@20261205-194638 | 21.2.0.6 | 2026-12-05 | constant speed; ramps go through retime_media |
| Subtitles and captions (`edit.subtitles`) | edit | api | reached_api | edit.subtitles@20261205-195356 | 21.2.0.6 | 2026-12-05 |  |
| Keyframes on the edit page (`edit.keyframes`) | edit | fusion | reached_fusion | edit.keyframes@20261205-194640 | 21.2.0.6 | 2026-12-05 |  |
| VFX Connect (`edit.vfx_connect`) | edit | person | person_only |  | 21.2.0.6 | 2026-12-05 | hands clips to another VFX program: needs that program and a person in it |
| Stabilization (`edit.stabilize`) | edit | api | reached_api | edit.stabilize@20261205-195232 | 21.2.0.6 | 2026-12-05 |  |
| Lens correction and dynamic zoom (`edit.lens_correction`) | edit | api | reached_api | edit.lens_correction@20261205-194642 | 21.2.0.6 | 2026-12-05 |  |
| Smart reframe (`edit.smart_reframe`) | edit | api | reached_api | edit.smart_reframe@20261205-195249 | 21.2.0.6 | 2026-12-05 |  |
| Normalize audio (`edit.normalize`) | edit | api | reached_api | edit.normalize@20261205-230035 | 21.2.0.6 | 2026-12-05 |  |
| Timeline export (`edit.timeline_export`) | edit | api | reached_api | edit.timeline_export@20261205-194644 | 21.2.0.6 | 2026-12-05 |  |
| Fusion page and node editor (`fusion.page`) | fusion | fusion | reached_fusion | fusion.page@20261205-192444 | 21.2.0.6 | 2026-12-05 |  |
| Saver nodes (`fusion.saver`) | fusion | fusion | reached_fusion | fusion.saver@20261205-195041 | 21.2.0.6 | 2026-12-05 | added and read back; a Saver writes files only when the composition is rendered |
| Groups, macros and templates (`fusion.macros`) | fusion | fusion | reached_fusion | fusion.macros@20261205-195009 | 21.2.0.6 | 2026-12-05 |  |
| Fusion viewers (`fusion.viewers`) | fusion | ui | ui_only |  | 21.2.0.6 | 2026-12-05 | viewers are a screen; frames come from export_frame |
| Fusion inspector and inputs (`fusion.inspector`) | fusion | fusion | reached_fusion | fusion.inspector@20261205-194659 | 21.2.0.6 | 2026-12-05 |  |
| Fusion keyframes and splines (`fusion.keyframes`) | fusion | fusion | reached_fusion | fusion.keyframes@20261205-195012 | 21.2.0.6 | 2026-12-05 |  |
| Motion paths (`fusion.motion_paths`) | fusion | fusion | reached_fusion | fusion.motion_paths@20261205-195013 | 21.2.0.6 | 2026-12-05 |  |
| Modifiers, expressions, custom controls (`fusion.modifiers`) | fusion | fusion | reached_fusion | fusion.modifiers@20261205-195015 | 21.2.0.6 | 2026-12-05 |  |
| Fusion preferences (`fusion.preferences`) | fusion | api | not_tested |  | 21.2.0.6 | 2026-12-05 | Fusion preferences are not project settings this server writes |
| Image processing and color in Fusion (`fusion.processing`) | fusion | fusion | reached_fusion | fusion.processing@20261205-194701 | 21.2.0.6 | 2026-12-05 |  |
| Compositing layers (`fusion.layers`) | fusion | fusion | not_tested |  | 21.2.0.6 | 2026-12-05 | Merge is used in the masks and title tests; no separate picture test |
| Rotoscoping with masks (`fusion.masks`) | fusion | file | reached_file | fusion.masks@20261205-195017 | 21.2.0.6 | 2026-12-05 |  |
| Paint (`fusion.paint`) | fusion | file | reached_file | 0.4.1 Phase 2: a Paint node with a PolylineStroke loaded from a .setting file rendered a red line (frame difference 0.297, .inventory/v41/paint4_side.png) | 21.2.0.6 | 2026-12-05 | no MCP tool writes strokes yet (v0.5.0) |
| Tracker (`fusion.tracker`) | fusion | ui | ui_only |  | 21.2.0.6 | 2026-12-05 | the point Tracker's TrackForward button does nothing from a script (Phase 2) |
| Planar tracker (`fusion.planar_tracker`) | fusion | file | reached_file | fusion.planar_tracker@20261205-195020 | 21.2.0.6 | 2026-12-05 |  |
| OpenFX, ResolveFX and Fuse plug-ins in Fusion (`fusion.plugins`) | fusion | fusion | reached_fusion | fusion.plugins@20261205-194703 | 21.2.0.6 | 2026-12-05 |  |
| 3D compositing (`fusion.3d`) | fusion | fusion | reached_fusion | LIVE_TEST_REPORT 2026-12-04: recipe F (3D logo) built, frames looked at | 21.2.0.6 | 2026-12-05 | 16 of 16 recipes live |
| 3D camera tracking (`fusion.camera_tracker`) | fusion | fusion | not_tested |  | 21.2.0.6 | 2026-12-05 | its 40 buttons are listed (Phase 2); a camera solve takes minutes and was not pressed |
| Particles (`fusion.particles`) | fusion | fusion | reached_fusion | LIVE_TEST_REPORT 2026-12-04: recipe of particles (pEmitter, pRender), frames looked at | 21.2.0.6 | 2026-12-05 |  |
| Optical flow and stereo (`fusion.optical_flow`) | fusion | fusion | not_tested |  | 21.2.0.6 | 2026-12-05 | an optical flow analysis takes long; every node was added and read back in the sweep |
| 2D effect nodes (`fusion.nodes_2d`) | fusion | fusion | reached_fusion | fusion.nodes_2d@20261205-194706 | 21.2.0.6 | 2026-12-05 |  |
| Text+ and shapes (`fusion.text`) | fusion | fusion | reached_fusion | fusion.text@20261205-195043 | 21.2.0.6 | 2026-12-05 |  |
| Keyers and mattes (`fusion.mattes`) | fusion | fusion | reached_fusion | fusion.mattes@20261205-195045 | 21.2.0.6 | 2026-12-05 |  |
| Deep image (`fusion.deep`) | fusion | fusion | not_tested |  | 21.2.0.6 | 2026-12-05 | deep nodes need deep images; every node was added and read back in the sweep (536 of 536) |
| I/O, LUT, metadata, misc, position nodes (`fusion.io_meta`) | fusion | fusion | not_tested |  | 21.2.0.6 | 2026-12-05 | loaders, savers and metadata nodes need files; every node was added and read back in the sweep |
| Krokodove nodes (`fusion.krokodove`) | fusion | fusion | not_tested |  | 21.2.0.6 | 2026-12-05 | every node was added and read back in the sweep; no picture test per node |
| VR nodes (`fusion.vr`) | fusion | fusion | not_tested |  | 21.2.0.6 | 2026-12-05 | needs 360 footage; every node was added and read back in the sweep |
| Tracking node reference (`fusion.tracking_nodes`) | fusion | fusion | not_tested |  | 21.2.0.6 | 2026-12-05 | see fusion.planar_tracker (reached) and fusion.tracker (ui only) |
| Layer nodes (`fusion.layer_nodes`) | fusion | fusion | not_tested |  | 21.2.0.6 | 2026-12-05 | every node was added and read back in the sweep; no picture test per node |
| Color page (`color.page`) | color | api | reached_api | color.page@20261205-195047 | 21.2.0.6 | 2026-12-05 |  |
| Automatic grading and imported grades (`color.auto`) | color | api | reached_api | color.auto@20261205-195522 | 21.2.0.6 | 2026-12-05 |  |
| Camera raw palette (`color.raw`) | color | api | not_tested |  | 21.2.0.6 | 2026-12-05 | no camera raw clip (BRAW, R3D, ARRI) in MCP_TEST |
| Primaries wheels and bars (`color.primaries`) | color | api | reached_api | color.primaries@20261205-195048 | 21.2.0.6 | 2026-12-05 |  |
| HDR palette (`color.hdr_palette`) | color | ui | ui_only |  | 21.2.0.6 | 2026-12-05 | no API |
| RGB mixer (`color.rgb_mixer`) | color | file | reached_file | color_dctl@20261215-live | 21.2.1.7 | 2026-12-15 | color_dctl writes it as a DCTL on a node (Resolve has no script call for the palette itself); no API |
| Curves (`color.curves`) | color | file | reached_file | color_dctl@20261215-live | 21.2.1.7 | 2026-12-15 | color_dctl writes it as a DCTL on a node (Resolve has no script call for the palette itself); no API |
| ColorSlice (`color.slice`) | color | ui | ui_only |  | 21.2.0.6 | 2026-12-05 | no API |
| Color warper (`color.warper`) | color | ui | ui_only |  | 21.2.0.6 | 2026-12-05 | no API |
| Qualifiers (`color.qualifiers`) | color | file | reached_file | color_dctl@20261215-live | 21.2.1.7 | 2026-12-15 | color_dctl writes it as a DCTL on a node (Resolve has no script call for the palette itself); no API; a DRX from a grade made by hand can carry it (grade librar |
| Power windows (`color.windows`) | color | file | reached_file | color_dctl@20261215-live | 21.2.1.7 | 2026-12-15 | color_dctl writes it as a DCTL on a node (Resolve has no script call for the palette itself); no API; a DRX from a grade made by hand can carry it |
| Magic mask (`color.magic_mask`) | color | api | reached_api | color.magic_mask@20261205-195301 | 21.2.0.6 | 2026-12-05 | Resolve finds the person by itself; strokes to choose what to mask are UI |
| Window tracking (`color.tracker`) | color | ui | ui_only |  | 21.2.0.6 | 2026-12-05 | window tracking has no API |
| Gallery and stills (`color.gallery`) | color | api | reached_api | color.gallery@20261205-230111 | 21.2.0.6 | 2026-12-05 |  |
| Grade management (`color.grade_management`) | color | api | reached_api | color.grade_management@20261205-195050 | 21.2.0.6 | 2026-12-05 |  |
| Node editing (`color.nodes`) | color | api | reached_api | color.nodes@20261205-195051 | 21.2.0.6 | 2026-12-05 |  |
| Keyframes on the color page (`color.keyframes`) | color | api | reached_api | color.keyframes@20261205-195103 | 21.2.0.6 | 2026-12-05 | the mode is read and set; grade keyframes themselves have no API |
| LUTs (`color.luts`) | color | api | reached_api | color.luts@20261205-230131 | 21.2.0.6 | 2026-12-05 |  |
| ResolveFX and OpenFX on the color page (`color.resolvefx`) | color | api | reached_api | color.resolvefx@20261205-195105 | 21.2.0.6 | 2026-12-05 |  |
| Sizing and stabilization (`color.sizing`) | color | api | reached_api | color.sizing@20261205-195107 | 21.2.0.6 | 2026-12-05 |  |
| Motion effects and blur palettes (`color.motion_blur`) | color | ui | ui_only |  | 21.2.0.6 | 2026-12-05 | noise reduction and motion blur palettes have no API |
| Relight (`color.relight`) | color | fusion | reached_fusion | color.relight@20261205-195025 | 21.2.0.6 | 2026-12-05 |  |
| Depth map (`color.depth_map`) | color | fusion | reached_fusion | color.depth_map@20261205-195029 | 21.2.0.6 | 2026-12-05 |  |
| Face refinement (`color.face_refinement`) | color | ui | ui_only |  | 21.2.0.6 | 2026-12-05 | not in Resolve's effect list for clips nor a Fusion node in 21.2.0.6: a Color page node only |
| ResolveFX blur family (`color.fx_blur`) | color | fusion | reached_fusion | color.fx_blur@20261205-194708 | 21.2.0.6 | 2026-12-05 |  |
| ResolveFX color family (`color.fx_color`) | color | fusion | reached_fusion | color.fx_color@20261205-194916 | 21.2.0.6 | 2026-12-05 |  |
| ResolveFX film emulation (`color.fx_film`) | color | fusion | reached_fusion | color.fx_film@20261205-194815 | 21.2.0.6 | 2026-12-05 |  |
| ResolveFX generate (`color.fx_generate`) | color | fusion | reached_fusion | color.fx_generate@20261205-194817 | 21.2.0.6 | 2026-12-05 |  |
| ResolveFX key (`color.fx_key`) | color | fusion | not_tested |  | 21.2.0.6 | 2026-12-05 | ofx.com.blackmagicdesign.resolvefx.OFXLumaKeyer added, its inputs set and read back; a key changes only the alpha channel, which this frame test cannot see |
| ResolveFX light (`color.fx_light`) | color | fusion | reached_fusion | color.fx_light@20261205-192449 | 21.2.0.6 | 2026-12-05 |  |
| ResolveFX OpenColorIO (`color.fx_ocio`) | color | api | not_tested |  | 21.2.0.6 | 2026-12-05 | OCIO CDL Transform added and listed, but its default changes nothing visible (0.0) and its settings have no API |
| ResolveFX refine (`color.fx_refine`) | color | fusion | reached_fusion | color.fx_refine@20261205-194824 | 21.2.0.6 | 2026-12-05 |  |
| ResolveFX revival (`color.fx_revival`) | color | fusion | reached_fusion | color.fx_revival@20261205-194826 | 21.2.0.6 | 2026-12-05 |  |
| ResolveFX sharpen (`color.fx_sharpen`) | color | fusion | reached_fusion | color.fx_sharpen@20261205-194710 | 21.2.0.6 | 2026-12-05 |  |
| ResolveFX stylize (`color.fx_stylize`) | color | fusion | reached_fusion | color.fx_stylize@20261205-194829 | 21.2.0.6 | 2026-12-05 |  |
| ResolveFX temporal (`color.fx_temporal`) | color | fusion | reached_fusion | color.fx_temporal@20261205-194831 | 21.2.0.6 | 2026-12-05 |  |
| ResolveFX texture (`color.fx_texture`) | color | fusion | reached_fusion | color.fx_texture@20261205-194833 | 21.2.0.6 | 2026-12-05 |  |
| ResolveFX transform (`color.fx_transform`) | color | fusion | reached_fusion | color.fx_transform@20261205-194921 | 21.2.0.6 | 2026-12-05 |  |
| ResolveFX warp (`color.fx_warp`) | color | fusion | reached_fusion | color.fx_warp@20261205-194715 | 21.2.0.6 | 2026-12-05 |  |
| Fairlight page (`fairlight.page`) | fairlight | api | reached_api | fairlight.page@20261205-195107 | 21.2.0.6 | 2026-12-05 |  |
| Tracks, buses and patching (`fairlight.tracks`) | fairlight | api | reached_api | fairlight.tracks@20261205-225918 | 21.2.0.6 | 2026-12-05 | buses and patching have no API |
| Recording and ADR (`fairlight.record`) | fairlight | person | person_only |  | 21.2.0.6 | 2026-12-05 | recording needs a person at a microphone |
| Fairlight editing (`fairlight.edit`) | fairlight | api | reached_api | fairlight.edit@20261205-225921 | 21.2.0.6 | 2026-12-05 |  |
| Fairlight inspector (`fairlight.inspector`) | fairlight | api | reached_api | fairlight.inspector@20261205-230036 | 21.2.0.6 | 2026-12-05 |  |
| Mixer (`fairlight.mixer`) | fairlight | ui | ui_only |  | 21.2.0.6 | 2026-12-05 | faders, track EQ and dynamics have no API |
| EQ (`fairlight.eq`) | fairlight | api | not_tested |  | 21.2.0.6 | 2026-12-05 | Fairlight EQ added to the clip and listed; its settings have no API and its default changes nothing to measure |
| Dynamics (`fairlight.dynamics`) | fairlight | api | not_tested |  | 21.2.0.6 | 2026-12-05 | Multiband Compressor added to the clip and listed; its settings have no API and its default changes nothing to measure |
| Limiter and loudness target (`fairlight.limiter`) | fairlight | outside | reached_outside | fairlight.limiter@20261205-225739 | 21.2.0.6 | 2026-12-05 | the source file is only read |
| Mix automation (`fairlight.automation`) | fairlight | outside | reached_outside | 0.4.0: audio_premix made a ducked music file, measured (LIVE_TEST_REPORT) | 21.2.0.6 | 2026-12-05 |  |
| Track groups (`fairlight.groups`) | fairlight | ui | ui_only |  | 21.2.0.6 | 2026-12-05 | no API |
| Fairlight FX and audio plug-ins (`fairlight.fx`) | fairlight | api | reached_api | fairlight.fx@20261205-195108 | 21.2.0.6 | 2026-12-05 | added and listed; its settings have no API |
| Voice isolation (`fairlight.voice_isolation`) | fairlight | api | reached_api | fairlight.voice_isolation@20261205-195220 | 21.2.0.6 | 2026-12-05 |  |
| Dialogue leveler (`fairlight.dialogue_leveler`) | fairlight | api | not_tested |  | 21.2.0.6 | 2026-12-05 | Dialogue Processor added to the clip and listed; its settings have no API and its default changes nothing to measure |
| AI audio assistant (`fairlight.ai_assistant`) | fairlight | ui | ui_only |  | 21.2.0.6 | 2026-12-05 | no API |
| Ducking (`fairlight.ducking`) | fairlight | outside | reached_outside | 0.4.0: audio_premix sidechain ducking, measured (LIVE_TEST_REPORT) | 21.2.0.6 | 2026-12-05 |  |
| Meters and loudness (`fairlight.meters`) | fairlight | outside | reached_outside | fairlight.meters@20261205-195108 | 21.2.0.6 | 2026-12-05 |  |
| Immersive audio (`fairlight.immersive`) | fairlight | ui | ui_only |  | 21.2.0.6 | 2026-12-05 | no API |
| Fairlight presets (`fairlight.presets`) | fairlight | api | not_tested |  | 21.2.0.6 | 2026-12-05 | no Fairlight preset in MCP_TEST to apply ({}) |
| Clip normalize and audio analysis (`fairlight.normalize`) | fairlight | api | reached_api | fairlight.normalize@20261205-230040 | 21.2.0.6 | 2026-12-05 |  |
| AI speech generator (`fairlight.speech`) | fairlight | api | not_tested |  | 21.2.0.6 | 2026-12-05 | Resolve answered: Required Package, 'AI Speech Generator' is not Installed. |
| Deliver page and render queue (`deliver.page`) | deliver | api | reached_api | deliver.page@20261205-195110 | 21.2.0.6 | 2026-12-05 | settings set and read back; a final render needs the user's approval (Phase 5) |
| DCP and IMF (`deliver.dcp`) | deliver | api | not_tested |  | 21.2.0.6 | 2026-12-05 | DCP and IMF are listed as render formats; a package render needs the user's approval and a full render |
| Deliver to tape (`deliver.tape`) | deliver | person | person_only |  | 21.2.0.6 | 2026-12-05 | hardware |
| Photo export (`deliver.photo`) | deliver | api | not_tested |  | 21.2.0.6 | 2026-12-05 | needs a photo album |
| Quick export presets (`deliver.quick_export`) | deliver | api | not_tested |  | 21.2.0.6 | 2026-12-05 | a render: needs the user's approval (Phase 5) |
| AI features (New Features Guide) (`ai.features`) | ai | api | reached_api | ai.features@20261205-195529 | 21.2.0.6 | 2026-12-05 | 7 of 7 AI features reached in their own rows |
| New Features Guide 21 headings (`reference.new21`) | reference | info | not_tested |  | 21.2.0.6 | 2026-12-05 | the chapter only explains: nothing to drive |
| Manual parts that explain, not do (`reference.manual_other`) | reference | info | not_tested |  | 21.2.0.6 | 2026-12-05 | the chapter only explains: nothing to drive |

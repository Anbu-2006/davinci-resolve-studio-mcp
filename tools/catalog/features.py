"""Phase 1 of 0.4.1: the feature catalog. One row per thing an editor uses in Resolve Studio 21.2, written here in our own words, and every
entry of the local catalog (tools/catalog/build.py: live lists, Fusion registry, keyboard, menus, manual and New Features Guide headings)
attached to one row. Writes src/resolve_studio_mcp/data/feature_catalog.json and docs/FEATURE_CATALOG.md.

    python tools/catalog/features.py

Manual headings stay on this computer (Blackmagic's text): in git they are only counted, by chapter page. Live-listed items (effect,
template, tool and preset names) are names of things in Resolve and are listed.
"""

from __future__ import annotations

import collections
import glob
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BUILD = "21.2.0.6"

# id | page | name | what it does | when a pro editor uses it | manual chapter pages | catalog id prefixes it covers
# Manual chapter pages are the first page of each chapter in the 21.2 Reference Manual (tools/catalog/build.py reads them).
ROWS = """
project.manager | project | Project manager and libraries | Create, open, import, export, archive projects and libraries | start of every job; hand-off; backups | 72,4222 | api_method:ProjectManager.
project.settings | project | Project settings | Resolution, frame rate, color science, audio, captions, image scaling for the project | before the first edit; delivery specs | 136 | setting_key:project/
project.timeline_settings | project | Timeline settings | Per-timeline resolution, frame rate, mismatch scaling, output blanking | vertical copies, mixed formats | | setting_key:timeline/
project.preferences | project | System and user preferences | GPU, memory, cache, autosave, UI and editing defaults | set once per machine | 94 | preset:preferences/
project.presets | project | Project settings presets | Save and load whole project setups | repeat jobs with the same spec | | preset:project_settings/
project.layout_presets | project | Layout presets | Save and load window layouts | per task or per screen | | preset:layout/
project.keyboard | project | Keyboard presets and commands | Shortcuts for every command; presets per editor | speed in daily editing | | keyboard_command:,preset:keyboard/
project.menus | project | Menu commands | Every command in the menus of every page | the commands that have no other way in | 4336 | menu_item:
project.camera_raw | project | Camera raw settings | Decode settings for BRAW, R3D, ARRI, Sony and other raw | raw footage from cinema cameras | 165 | setting_key:clip/
project.performance | project | Proxies, optimized media and render cache | Lighter media for smooth playback; cache of effects | slow machine, heavy codecs, 4K and up | 191 |
project.color_management | project | Color management and ACES | Color science, input/output transforms, data levels | mixed cameras, HDR, broadcast | 219 |
project.hdr | project | HDR setup and grading | HDR10, HLG, Dolby Vision setup and analysis | HDR deliverables | 252 |
project.sizing | project | Image sizing | Resolution independence, scaling filters, input sizing | mixed resolutions, reframing | 283 |
project.burn_in | project | Data burn-in | Timecode, names and text burned into the picture | review copies, dailies | 298 | preset:burn_in/
project.live | project | Resolve Live | Grading a live camera feed on set | on-set grading | 303 |
project.stereo | project | Stereoscopic 3D | Left and right eye workflows | 3D films | 311 |
project.variables | project | Variables and keywords | %name style fields in titles, burn-in and render names | automatic naming | 334 |
project.control_panels | project | Control panels | Setup of Blackmagic editing and grading panels | colorists with hardware | 129 |
project.cloud | project | Blackmagic Cloud | Cloud project server, storage, presentations, organizations, live sync | remote teams | 4171,4181,4193,4204,4215 |
project.collab | project | Collaboration and remote grading | Several people on one project; remote grading and monitoring | teams, remote clients | 4242,4256 |
project.workflow_integration | project | Workflow integrations and scripts | Plug-ins and scripts that drive Resolve (this server is one) | automation | 4317 | api_method:,native_mcp_tool:
project.extras | project | Extras download manager | Install and remove optional packages (AI models, templates) | first setup of AI tools | |
project.dctl | project | DCTL | Write, check and encrypt color transform programs | custom looks and tools | 4327 |
project.tcp | project | Transport control | Control playback from other devices | broadcast and machine rooms | 4333 |
media.import | media | Import media | Bring files and folders into the media pool | start of every edit | 342,360 | api_method:MediaStorage.
media.pool | media | Media pool and bins | Folders, smart bins, power bins, sorting, clip colors | organizing a project | 360 | api_method:MediaPool.,api_method:Folder.
media.metadata | media | Clip metadata | Names, scene, take, keywords, comments, flags | searching and organizing | 405 | api_method:MediaPoolItem.
media.inspector | media | Media page inspector | Clip attributes: video, audio, timecode, name | fixing clip properties before editing | 427 |
media.sync | media | Sync audio and video | Sync by timecode or waveform | dual-system sound | 441 |
media.attributes | media | Clip attributes | Rotation, pixel aspect, audio channel mapping, field order | camera quirks such as phone rotation | 448 |
media.conform | media | Import and conform timelines | AAF, XML, EDL, OTIO from other editors | round trips with Premiere, Avid, FCP | 463 |
media.scene_detect | media | Scene cut detection | Find cuts in a flat file | re-editing a finished master | 532 |
media.tape | media | Ingest from tape and film scanner | Capture from decks and the Cintel scanner | archive work | 541,548 |
media.transcribe | media | Transcription | Speech to text for clips; text in the inspector | finding lines, text-based editing, captions | |
media.ai_analysis | media | AI analysis of clips | IntelliSearch, slate reading, audio classification, motion-blur removal | big shoots, search | |
media.clone | media | Clone media | Copy camera cards with checksums | on-set data handling | |
media.multicam_clip | media | Multicam clips | Make one angle-switchable clip from several cameras | interviews, events | 1035 |
photo.page | photo | Photo page | Albums, editing, effects, tethered capture and export of stills | photographers | 571,581,587,595,624,629 | api_method:PhotoAlbum,api_method:Photo
photo.effects | photo | Photo effects | Resolve FX and Fusion effects for stills | retouching stills | 618 | effect:photo/
cut.page | cut | Cut page | Fast editing: source tape, sync bin, smart insert, close-up | fast turnarounds, social clips | 635,653,676 |
cut.trim | cut | Trimming in the cut page | Trim with the dual timeline | fast trims | 715 |
cut.inspector | cut | Cut page inspector and effects | Transform, crop, audio, effects from the cut page | quick fixes | 733,756 |
cut.quick_export | cut | Quick export | One-click export to files and sites | social posting | 788 |
edit.page | edit | Edit page and timelines | Timelines, tracks, viewers, playback | every edit | 792,836,862 |
edit.basics | edit | Editing basics | Insert, overwrite, replace, fit to fill, place on top, append | building the cut | 887,966 | api_method:Timeline.
edit.inspector | edit | Edit page inspector | Transform, crop, composite, speed, stabilization, lens correction, audio of a clip | most clip changes | 918 | api_method:TimelineItem.
edit.modify | edit | Modify clips in the timeline | Move, link, disable, color, swap, replace clips | shaping the cut | 941 |
edit.blade | edit | Blade (split) | Cut a clip in two at the playhead | removing parts, cutting on the beat | |
edit.ripple | edit | Ripple delete and ripple trim | Remove or trim and close the gap | tightening speech | 1060 |
edit.roll | edit | Roll edit | Move the cut point between two clips | timing a cut | 1060 |
edit.slip | edit | Slip | Change what part of the source a clip shows, same place and length | picking the best moment | 1060 |
edit.slide | edit | Slide | Move a clip between its neighbours, keeping the cut length | rhythm fixes | 1060 |
edit.gaps | edit | Delete gaps | Close every empty space on a track | after pulls and lifts | |
edit.silence | edit | Remove silence | Cut pauses out of speech automatically | talking-head clips, podcasts | |
edit.text_based | edit | Text-based editing | Edit by deleting words in a transcript | interviews, vlogs | 994 |
edit.markers | edit | Markers and flags | Notes, colors and durations on clips and timelines | notes, beat marks, review | 1010 | api_method:Timeline.AddMarker
edit.multicam | edit | Multicam editing | Switch angles live or by smart switch, flatten | interviews, events | 1035 |
edit.compound | edit | Compound clips, nested timelines, take selectors | Group clips; alternative takes | complex sequences | 1049 |
edit.audio | edit | Audio in the edit page | Levels, fades, crossfades, audio effects, normalize | dialogue clean-up during the cut | 1091 |
edit.media_management | edit | Media management | Copy, move, trim media of a project | archives, hand-offs | 1135 |
edit.effects | edit | Effects on clips | Add, copy, reorder, enable ResolveFX, OpenFX and Fusion effects | looks and fixes on the edit page | 1143 | effect:video/ofx/,effect:video/fusion/,effect:template/,effect:audio/
edit.copy_attributes | edit | Paste attributes | Copy video and audio settings from one clip to others | matching many clips | |
edit.transitions | edit | Transitions | Dissolves, wipes, Fusion transitions, audio crossfades, with duration and alignment | joining shots | 1157 | transition:
edit.titles | edit | Titles | Text, Text+, Fusion titles and templates | names, hooks, captions | 1175 | title:
edit.generators | edit | Generators and stills | Solid colors, bars, noise, Fusion generators, stills | backgrounds, fillers | 1175 | generator:
edit.adjustment_clip | edit | Adjustment clip | Effects and grade on everything below | one look over many clips | 1175 |
edit.compositing | edit | Compositing and transforms | Composite modes, opacity, picture in picture, crop, keying in the timeline | layering, face cams | 1198 |
edit.speed | edit | Speed and retime | Constant speed, freeze, reverse, retime curve, speed ramps, frame interpolation | slow motion, ramps on walks | 1215 |
edit.subtitles | edit | Subtitles and captions | Subtitle tracks, styling, import, export, captions from audio | social video, accessibility | 1227 |
edit.keyframes | edit | Keyframes on the edit page | Animate inspector values over time with easing | zooms, moves, fades on the edit page | 1249 |
edit.vfx_connect | edit | VFX Connect | Send clips to and from other effect apps | VFX hand-offs | 1270 |
edit.stabilize | edit | Stabilization | Remove camera shake (edit inspector or color page) | handheld shots | 3497 |
edit.lens_correction | edit | Lens correction and dynamic zoom | Distortion fix; slow pan and zoom over a clip | wide lenses; Ken Burns moves | |
edit.smart_reframe | edit | Smart reframe | AI reframing for other aspect ratios | 16:9 to 9:16 | |
edit.normalize | edit | Normalize audio | Set clips to a loudness target | even dialogue level | |
edit.timeline_export | edit | Timeline export | AAF, XML, EDL, OTIO, DRT, thumbnails of a timeline | hand-offs, reviews | 4159 |
fusion.page | fusion | Fusion page and node editor | Node graph compositing on a clip | motion graphics, VFX | 1278,1284,1331,1379 | fusion_tool:,fusion_action:
fusion.saver | fusion | Saver nodes | Render a composition to files from Fusion | plates, intermediates | 1357 |
fusion.macros | fusion | Groups, macros and templates | Package node trees as reusable tools and Edit page templates | house graphics | 1426 |
fusion.viewers | fusion | Fusion viewers | 2D and 3D viewers, overlays, guides | judging a composition | 1450 |
fusion.inspector | fusion | Fusion inspector and inputs | Every parameter of every node | all Fusion work | 1493 | fusion_input:
fusion.keyframes | fusion | Fusion keyframes and splines | Keyframes editor, spline editor, curve handles, easing | eased motion, overshoot | 1518,1535 |
fusion.motion_paths | fusion | Motion paths | Animate position along a path | moving labels, route lines | 1563 |
fusion.modifiers | fusion | Modifiers, expressions, custom controls | Calculations, expressions, perturb, follower | text cascades, linked values | 1581,2991 |
fusion.preferences | fusion | Fusion preferences | Frame format, flow, defaults | per project setup | 1593 |
fusion.processing | fusion | Image processing and color in Fusion | Bit depth, proxies, linear workflow, channels | quality compositing | 1640,1651,1664 |
fusion.layers | fusion | Compositing layers | Merge, multi-merge, layer order | every composite | 1700 |
fusion.masks | fusion | Rotoscoping with masks | Polygon, B-spline, ellipse, rectangle, wand masks | isolating objects | 1724,2462 |
fusion.paint | fusion | Paint | Clone, erase, paint strokes | clean-up, wire removal | 1746,2637 |
fusion.tracker | fusion | Tracker | Point tracking, stabilizing, match moving | labels that follow a drawer | 1773 |
fusion.planar_tracker | fusion | Planar tracker | Track flat surfaces; corner pin | screen replacement, signs | 1807 |
fusion.plugins | fusion | OpenFX, ResolveFX and Fuse plug-ins in Fusion | Use plug-in effects as nodes | effects inside a composite | 1814,2354 |
fusion.3d | fusion | 3D compositing | 3D scenes, cameras, lights, materials, USD | 3D titles, set extension | 1819,1912,2027,2046,2081,2886 |
fusion.camera_tracker | fusion | 3D camera tracking | Solve a camera from footage | 3D inserts | 1872 |
fusion.particles | fusion | Particles | Particle systems | sparks, dust, logo dissolve | 1890,2646 |
fusion.optical_flow | fusion | Optical flow and stereo | Motion vectors, retiming, stereo tools | smooth retimes, 3D | 1899,2617,2770 |
fusion.nodes_2d | fusion | 2D effect nodes | Blur, color, composite, effect, film, filter, generator, transform, warp nodes | everyday compositing | 2108,2133,2207,2271,2309,2327,2346,2349,2356,2858,2960 |
fusion.text | fusion | Text+ and shapes | Text with styling, character animation; vector shapes | titles, lower thirds, callouts | 2728 |
fusion.mattes | fusion | Keyers and mattes | Delta keyer, Ultra keyer, luma, chroma, matte control | green screen | 2503 |
fusion.deep | fusion | Deep image | Deep pixel compositing | high-end VFX | 2226,2255 |
fusion.io_meta | fusion | I/O, LUT, metadata, misc, position nodes | Loaders, LUTs, metadata, position passes | pipelines | 2406,2453,2571,2579,2704,2722 |
fusion.krokodove | fusion | Krokodove nodes | Extra generators and effects bundled since 19 | motion design | 2433 |
fusion.vr | fusion | VR nodes | 360 video tools | VR | 2947,4264 |
fusion.tracking_nodes | fusion | Tracking node reference | Every tracking node and its inputs | tracking details | 2803 |
fusion.layer_nodes | fusion | Layer nodes | Layer-based compositing nodes | layered designs | 2439 |
color.page | color | Color page | Viewer, nodes, timeline, lightbox, scopes | every grade | 3033,3045,3063,3105 |
color.auto | color | Automatic grading and imported grades | Auto color, shot match, CDL, DRX grades, ColorTrace | quick balance, matching clips | 3121,3466 |
color.raw | color | Camera raw palette | Raw decode per clip | raw grading | 3135 |
color.primaries | color | Primaries wheels and bars | Lift, gamma, gain, offset, contrast, saturation, temperature, tint | first balance of every clip | 3141 |
color.hdr_palette | color | HDR palette | Zone-based wheels | modern grading | 3160 |
color.rgb_mixer | color | RGB mixer | Channel mixing | fixing color casts, monochrome | 3183 |
color.curves | color | Curves | Custom, hue vs hue/sat/lum, lum vs sat, sat vs sat | contrast shaping, skin, skies | 3189 |
color.slice | color | ColorSlice | Subtractive color by six hues | modern color design | 3209 |
color.warper | color | Color warper | Mesh warp of hue and saturation | precise color design | 3216 |
color.qualifiers | color | Qualifiers | HSL, RGB, luma, 3D keys | change one color only | 3238 |
color.windows | color | Power windows | Shape masks: circle, linear, polygon, curve, gradient | vignettes, faces, skies | 3265 |
color.magic_mask | color | Magic mask | AI masks of people, faces, objects | isolate a person | 3280 |
color.tracker | color | Window tracking | Track windows over time | masks that follow motion | 3307 |
color.gallery | color | Gallery and stills | Stills, power grades, comparing | look matching | 3332 |
color.grade_management | color | Grade management | Copy, append, versions, groups | consistent grading | 3349 |
color.nodes | color | Node editing | Serial, parallel, layer nodes, keys, mattes, channel splitting | structured grades | 3384,3406,3409,3416,3439 |
color.keyframes | color | Keyframes on the color page | Animate a grade | changing light | 3452 |
color.luts | color | LUTs | Apply and manage LUTs | camera logs, looks | 3476 |
color.resolvefx | color | ResolveFX and OpenFX on the color page | Plug-in effects in the node tree | beauty, glow, film look | 3486,3525 | effect:video/ofx/Resolve FX/
color.sizing | color | Sizing and stabilization | Input, output, node sizing; stabilizer | reframing and steadying | 3497 |
color.motion_blur | color | Motion effects and blur palettes | Noise reduction, motion blur, blur, sharpen, mist | clean images | 3512 |
color.relight | color | Relight | AI virtual light sources | lift faces, mood | |
color.depth_map | color | Depth map | AI depth matte | background blur, haze | |
color.face_refinement | color | Face refinement | Skin, eyes, lips retouch on a tracked face | interviews, beauty | |
color.fx_blur | color | ResolveFX blur family | Box, directional, lens, radial, zoom, CineFocus | depth and focus effects | 3528 | effect:video/ofx/Resolve FX/Resolve FX Blur/
color.fx_color | color | ResolveFX color family | ACES, compressor, contrast pop, dehaze, false color | technical and creative color | 3540 | effect:video/ofx/Resolve FX/Resolve FX Color/
color.fx_film | color | ResolveFX film emulation | Film look creator, grain, halation, flicker | film looks | 3553 | effect:video/ofx/Resolve FX/Resolve FX Film Emulation/
color.fx_generate | color | ResolveFX generate | Color generator, palette, grid | guides, fills | 3569 | effect:video/ofx/Resolve FX/Resolve FX Generate/
color.fx_key | color | ResolveFX key | 3D, HSL, luma keyers | keys inside effects | 3571 | effect:video/ofx/Resolve FX/Resolve FX Key/
color.fx_light | color | ResolveFX light | Glow, aperture diffraction, haze, lens flare, light rays | glow and light design | 3584 | effect:video/ofx/Resolve FX/Resolve FX Light/
color.fx_ocio | color | ResolveFX OpenColorIO | OCIO transforms | VFX pipelines | 3599 | effect:video/ofx/Resolve FX/Resolve FX OpenColorIO/
color.fx_refine | color | ResolveFX refine | Beauty, blemish removal, face refinement, relight, depth map | portrait work | 3602 | effect:video/ofx/Resolve FX/Resolve FX Refine/
color.fx_revival | color | ResolveFX revival | Dust busting, dead pixels, deband, deflicker, patch replacer | restoration | 3633 | effect:video/ofx/Resolve FX/Resolve FX Revival/
color.fx_sharpen | color | ResolveFX sharpen | Sharpen, sharpen edges, soften | crisp detail | 3653 | effect:video/ofx/Resolve FX/Resolve FX Sharpen/
color.fx_stylize | color | ResolveFX stylize | Abstraction, blanking fill, drop shadow, edge detect, mirrors, vignette | creative looks | 3658 | effect:video/ofx/Resolve FX/Resolve FX Stylize/
color.fx_temporal | color | ResolveFX temporal | Motion blur, trails, smear | motion feel | 3680 | effect:video/ofx/Resolve FX/Resolve FX Temporal/
color.fx_texture | color | ResolveFX texture | Analog damage, noise, JPEG damage | retro looks | 3684 | effect:video/ofx/Resolve FX/Resolve FX Texture/
color.fx_transform | color | ResolveFX transform | PanoMap, picture in picture, transform | layout effects | 3694 | effect:video/ofx/Resolve FX/Resolve FX Transform/
color.fx_warp | color | ResolveFX warp | Dent, lens distortion, ripples, warper, face warper | fixes and fun | 3736 | effect:video/ofx/Resolve FX/Resolve FX Warp/
fairlight.page | fairlight | Fairlight page | Tracks, mixer, meters, timeline for sound | finishing sound | 3746,3822 |
fairlight.tracks | fairlight | Tracks, buses and patching | Track formats, buses, sends, patching | mix structure | 3800 |
fairlight.record | fairlight | Recording and ADR | Record voice, ADR cue lists | voice-over, dialogue replacement | 3831,3841 |
fairlight.edit | fairlight | Fairlight editing | Range edits, fades, clip gain on the Fairlight timeline | sound editing | 3851 |
fairlight.inspector | fairlight | Fairlight inspector | Clip and track settings | sound fixes | 3907 |
fairlight.mixer | fairlight | Mixer | Faders, pan, EQ, dynamics per track | the mix | 3927 |
fairlight.eq | fairlight | EQ | Track and clip equalizer | dialogue clarity, music shaping | 3927 |
fairlight.dynamics | fairlight | Dynamics | Compressor, expander, gate, limiter on tracks | level control | 3927 |
fairlight.limiter | fairlight | Limiter and loudness target | Peak and true-peak limiting; loudness to a target | -14 LUFS, -1 dBTP deliveries | |
fairlight.automation | fairlight | Mix automation | Record and edit fader, pan and plug-in moves | ducking, rides | 3972 |
fairlight.groups | fairlight | Track groups | Link tracks for mixing | dialogue stems | 3995 |
fairlight.fx | fairlight | Fairlight FX and audio plug-ins | De-esser, dialogue leveler, voice isolation, reverb, noise reduction, VST | dialogue clean-up, effects | 4000,4012 | effect:audio/
fairlight.voice_isolation | fairlight | Voice isolation | AI removal of background noise from speech | noisy locations | |
fairlight.dialogue_leveler | fairlight | Dialogue leveler | Even out speech levels | interviews | |
fairlight.ai_assistant | fairlight | AI audio assistant | Automatic mix of dialogue, music and effects to a target | quick finished mix | |
fairlight.ducking | fairlight | Ducking | Music lowered under speech (sidechain or automation) | music beds | |
fairlight.meters | fairlight | Meters and loudness | Peak, loudness and phase meters | delivery checks | 4049,4062 |
fairlight.immersive | fairlight | Immersive audio | Dolby Atmos, 3D panning | immersive mixes | 4064 |
fairlight.presets | fairlight | Fairlight presets | Saved track and bus setups | repeat mixes | | preset:fairlight/
fairlight.normalize | fairlight | Clip normalize and audio analysis | Measure and set clip loudness | even levels | |
fairlight.speech | fairlight | AI speech generator | Text to speech | temp voice-over | |
deliver.page | deliver | Deliver page and render queue | Render settings, presets, queue | every export | 4089,4094,4103 | render_format:,render_codec:,preset:render/,setting_key:render/
deliver.dcp | deliver | DCP and IMF | Cinema and streaming packages | festivals, platforms | 4136 |
deliver.tape | deliver | Deliver to tape | Layback to decks | broadcast | 4151 |
deliver.photo | deliver | Photo export | Render stills | photographers | | preset:photo_quick_export/
deliver.quick_export | deliver | Quick export presets | One-click exports | social posting | | preset:quick_export/
ai.features | ai | AI features (New Features Guide) | IntelliSearch, speech, AI tools named in the 21 guide | as listed | | ai_feature:
reference.new21 | reference | New Features Guide 21 headings | Every heading of the guide, counted | reading what is new | | feature:new21/
reference.manual_other | reference | Manual parts that explain, not do | Interface tours, theory, reference lists | learning | 3,10,12,13,53,4337,4263,4269 |
""".strip()


# Setting keys are named after the option table of the API they belong to: which feature each table is for.
TABLES = """
ProjectSettings Project: ResolutionInfo > project.settings
TimelineSettings Timeline: OutputBlanking > project.timeline_settings
TimelineItemProperties TimelineItem: > edit.inspector
TimelineItemPosition > edit.modify
RenderJobInfo RenderSettings RenderJobStatus Render: > deliver.page
QuickExportRenderSettings QuickExportRenderStatus > deliver.quick_export
PhotoRenderSettings PhotoQuickExportRenderSettings > deliver.photo
PhotoAlbumItemProperties > photo.page
CopyAttributesOptions > edit.copy_attributes
MulticamOptions SmartSwitchSettings AutoAlignOptions > edit.multicam
SpeechSettings > fairlight.speech
AAFImportOptions ImportOptions CreateTimelineClipInfo ImportClipInfo > media.conform
DeblurOptions SlateAnalysisStatus > media.ai_analysis
ExportFrameOptions ExportFrameResult ExportThumbnailsOptions ExportThumbnailsResult ThumbnailData ThumbnailFrame > edit.timeline_export
AppendClipInfo MarkInOut > edit.basics
AutoCaptionSettings CreateSubtitlesFromAudioStatus > edit.subtitles
ExtrasPackageInfo > project.extras
TranscribeAudioStatus TranscriptionSegment TranscriptionWord Transcription > media.transcribe
CDL > color.auto
CloudSettings > project.cloud
MarkerInfo > edit.markers
RemoveSilenceOptions > edit.silence
SmartReframeStatus > edit.smart_reframe
TransitionOptions > edit.transitions
AudioSyncSettings > media.sync
FloatingWindowParams > project.workflow_integration
NormalizeAudioOptions AudioLevelsInfo > edit.normalize
ProjectAttributes DatabaseInfo ProjectSettingsPresetInfo VersionInfo > project.manager
SpeedOptions > edit.speed
DetectSceneCutsStatus > media.scene_detect
CloneStatus CloneToolSettings > media.clone
EffectInfo > edit.effects
EncryptDCTLOptions > project.dctl
MediaStorageItemInfo > media.import
MediaPoolItem: > media.metadata
TakeInfo CompoundClipOptions > edit.compound
FadeInfo > edit.audio
VoiceIsolationState > fairlight.voice_isolation
"""


def table_owners() -> list[tuple[str, str]]:
    out = []
    for line in TABLES.strip().splitlines():
        names, owner = line.split(">")
        for n in names.split():
            out.append(("setting_key:" + (n if n.endswith(":") else n + "."), owner.strip()))
    return out


def rows() -> list[dict[str, Any]]:
    out = []
    for line in ROWS.splitlines():
        parts = [p.strip() for p in line.split("|")]
        fid, page, name, what, when, chapters, covers = parts + [""] * (7 - len(parts))
        out.append(
            {
                "id": fid,
                "page": page,
                "name": name,
                "what": what,
                "when": when,
                "manual_chapter_pages": [int(x) for x in chapters.split(",") if x],
                "covers": [x for x in covers.split(",") if x],
                "source": "manual" if chapters else "live" if covers else "manual",
                "build": BUILD,
            }
        )
    return out


def catalog() -> list[dict[str, Any]]:
    db = glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "resolve-studio-mcp", "catalog", f"{BUILD}-*.sqlite"))
    if not db:
        raise SystemExit("No local catalog: run python tools/catalog/build.py --live first.")
    con = sqlite3.connect(db[0])
    return [json.loads(d) for (d,) in con.execute("select data from entries order by id")]


def chapter_starts() -> list[int]:
    outline = json.loads((ROOT / ".inventory" / BUILD / "manual_outline.json").read_text(encoding="utf-8"))
    return sorted({r["page"] for r in outline if r["depth"] == 1})


def attach(features: list[dict[str, Any]], entries: list[dict[str, Any]]) -> tuple[dict[str, list[str]], list[str]]:
    """Every catalog entry goes to one feature: by the longest id prefix in 'covers', else (manual headings) by chapter."""
    starts = chapter_starts()
    by_chapter = {p: f["id"] for f in features for p in f["manual_chapter_pages"]}
    prefixes = sorted([*((p, f["id"]) for f in features for p in f["covers"]), *table_owners()], key=lambda x: -len(x[0]))
    got: dict[str, list[str]] = collections.defaultdict(list)
    loose = []
    for e in entries:
        eid = e["id"]
        owner = next((fid for p, fid in prefixes if eid.startswith(p)), None)
        if owner is None and eid.startswith(("feature:manual/", "ai_feature:manual/")):
            page = int(eid.split("/")[1].lstrip("p") or 0)
            chapter = max((s for s in starts if s <= page), default=0)
            owner = by_chapter.get(chapter)
        if owner is None:
            loose.append(eid)
        else:
            got[owner].append(eid)
    return got, loose


def listed(eid: str) -> bool:
    """Names of things in Resolve go into git; headings of Blackmagic's books are only counted."""
    return not eid.startswith(("feature:", "ai_feature:"))


def main() -> int:
    features = rows()
    ids = [f["id"] for f in features]
    dup = [i for i, n in collections.Counter(ids).items() if n > 1]
    if dup:
        raise SystemExit(f"Duplicate feature ids: {dup}")
    entries = catalog()
    got, loose = attach(features, entries)
    kinds = collections.Counter(e["kind"] for e in entries)
    for f in features:
        mine = got.get(f["id"], [])
        f["items"] = {k: n for k, n in sorted(collections.Counter(next(e["kind"] for e in [{"kind": x.split(":")[0]}]) for x in mine).items())}
        f["item_ids"] = [x for x in mine if listed(x)]
    pages = collections.Counter(f["page"] for f in features)
    items_by_page: dict[str, int] = collections.Counter()
    for f in features:
        items_by_page[f["page"]] += sum(f["items"].values())
    data = {
        "build": BUILD,
        "made_by": "tools/catalog/features.py",
        "counts": {
            "features": len(features),
            "catalog_entries": len(entries),
            "attached": len(entries) - len(loose),
            "loose": len(loose),
            "by_kind": dict(sorted(kinds.items())),
        },
        "pages": {p: {"features": pages[p], "items": items_by_page[p]} for p in sorted(pages)},
        "features": features,
        "loose": loose[:200],
    }
    target = ROOT / "src" / "resolve_studio_mcp" / "data" / "feature_catalog.json"
    target.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")  # ships in the package: compact
    (ROOT / "docs" / "FEATURE_CATALOG.md").write_text(markdown(data), encoding="utf-8", newline="\n")
    print(json.dumps(data["counts"], indent=1))
    print("pages:", data["pages"])
    if loose:
        print("loose:", loose[:20])
    return 0


def markdown(data: dict[str, Any]) -> str:
    c = data["counts"]
    out = [
        "# Feature catalog of DaVinci Resolve Studio 21.2",
        "",
        "<!-- made by tools/catalog/features.py; do not edit by hand -->",
        "",
        f"Resolve {data['build']}. {c['features']} features an editor uses, written in our own words, and the {c['catalog_entries']} entries of",
        "the live catalog (every effect, template, Fusion tool and input, Fusion action, setting, preset, render format and codec, keyboard",
        "command, menu item and API method that the running Resolve lists, plus every heading of the Reference Manual and the New Features",
        f"Guide) attached to them: {c['attached']} attached, {c['loose']} not attached. The full list with every name:",
        "`src/resolve_studio_mcp/data/feature_catalog.json`. Manual headings are Blackmagic's text, so in git they are only counted.",
        "",
        "Sources: live = listed by the running Resolve; manual = a chapter of the Reference Manual (page given); forum and web facts are in",
        "docs/HOW_FEATURES_WORK.md with their links.",
        "",
        "## Counts per page",
        "",
        "| Page | Features | Catalog entries |",
        "|---|---|---|",
    ]
    for p, v in data["pages"].items():
        out.append(f"| {p} | {v['features']} | {v['items']} |")
    out += ["", "## Counts per kind of entry", "", "| Kind | Entries |", "|---|---|"]
    out += [f"| {k} | {n} |" for k, n in c["by_kind"].items()]
    out += [
        "",
        "## Features",
        "",
        "| Id | Page | Feature | What it does | When a pro editor uses it | Manual pages | Entries |",
        "|---|---|---|---|---|---|---|",
    ]
    for f in data["features"]:
        n = ", ".join(f"{k} {v}" for k, v in f["items"].items())
        out.append(f"| {f['id']} | {f['page']} | {f['name']} | {f['what']} | {f['when']} | {', '.join(map(str, f['manual_chapter_pages']))} | {n} |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.exit(main())

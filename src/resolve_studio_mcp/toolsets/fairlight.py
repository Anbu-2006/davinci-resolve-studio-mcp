"""fairlight: audio tracks, voice isolation, loudness, silence, speech."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from ..engine import Ctx
from ..errors import need
from ..registry import tool
from .common import Confirm, ItemRef, ItemRefs, TimelineRef, missing, pick, refuse_text
from .edit import track_summary


@tool("fairlight")
def get_audio(c: Ctx, timeline: TimelineRef = "current") -> dict[str, Any]:
    """Audio overview of a timeline: tracks with format and voice isolation, loudness modes, and saved Fairlight presets."""
    tl = c.timeline(timeline)
    tracks = track_summary(c, tl, ["audio"], True)["audio"]
    if c.supported(tl, "Timeline", "GetVoiceIsolationState"):
        for t in tracks:
            t["voice_isolation"] = c.json(c.api(tl, "Timeline.GetVoiceIsolationState", t["index"]))
    return {
        "timeline": c.ref(tl, "Timeline"),
        "tracks": tracks,
        "normalize_modes": c.api(tl, "Timeline.GetNormalizeAudioModes"),
        "fairlight_presets": c.api(c.app, "Resolve.GetFairlightPresets"),
    }


@tool("fairlight")
def measure_audio(
    c: Ctx, item: ItemRef = "current", standard: Annotated[str, Field(description="A mode from get_audio, e.g. 'EBU R128'")] = "EBU R128"
) -> dict[str, Any]:
    """Measure the loudness (LUFS) and true peak of an audio clip. -100 means nothing was measured."""
    return {"levels": c.json(c.api(c.item(item), "TimelineItem.AnalyzeAudioLevels", standard)), "standard": standard}


@tool("fairlight", destructive=True, timeout=180)
def edit_audio(
    c: Ctx,
    action: Literal["voice_isolation", "normalize", "remove_silence", "channel_mapping", "apply_preset"],
    items: ItemRefs = [],
    track: Annotated[int, Field(description="voice_isolation: an audio track instead of clips")] = 0,  # noqa: B006
    enabled: bool = True,
    amount: Annotated[int, Field(ge=0, le=100)] = 100,
    mode: Annotated[str, Field(description="normalize: a mode from get_audio")] = "",
    target_level: float | None = None,
    target_loudness: float | None = None,
    set_level: Literal["relative", "independent"] = "relative",
    threshold_db: float | None = None,
    minimum_frames: int | None = None,
    pre_frames: int | None = None,
    post_frames: int | None = None,
    crossfade: bool | None = None,
    mapping: Annotated[str, Field(description="channel_mapping: JSON text as in get_item include=['audio']")] = "",
    preset: str = "",
    timeline: TimelineRef = "current",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Change sound: voice isolation on clips or a track (Studio), loudness normalization, cut out silence, clip channel mapping, or
    apply a saved Fairlight preset to the timeline. remove_silence and apply_preset need the user's agreement. Volume and pan: use set_item.
    Mixer, EQ, dynamics, buses and automation have no script access: save them as a Fairlight preset in Resolve and apply it here."""
    tl = c.timeline(timeline)
    if action == "apply_preset":
        missing(preset=preset)
        c.ask("replace the timeline's mix with a Fairlight preset", preset=preset, timeline=tl.GetName())
        return {"applied": c.api(c.project, "Project.ApplyFairlightPresetToCurrentTimeline", preset)}
    if action == "voice_isolation" and track:
        return {"track": track, "verify": c.put(tl, "Timeline.SetVoiceIsolationState", track, {"isEnabled": enabled, "amount": amount})}
    missing(items=items)
    its = c.items(items)
    if action == "voice_isolation":
        return {
            "items": [
                {
                    **(c.ref(i, "TimelineItem") or {}),
                    "verify": c.put(i, "TimelineItem.SetVoiceIsolationState", {"isEnabled": enabled, "amount": amount}, getter_args=()),
                }
                for i in its
            ]
        }
    if action == "normalize":
        if target_loudness is not None and not mode:
            # Resolve's default mode is 'Sample Peak Program': it sets peaks and ignores targetLoudness (live 21.2.0.6: asked -14 LUFS,
            # the clip came out at -21.4). A loudness target means a loudness mode.
            mode = "ITU-R BS.1770-4"
        opts = pick(
            normalizationMode=mode or None,
            targetLevel=target_level,
            targetLoudness=target_loudness,
            setLevelMode=c.enum(set_level, "NORMALIZE_AUDIO_SET_LEVEL_"),
        )
        return {
            "normalized": c.api(tl, "Timeline.NormalizeAudioLevel", its, opts),
            "clips": len(its),
            "mode": mode or "Sample Peak Program",
            "next": "Measure with measure_audio.",
        }
    if action == "channel_mapping":
        missing(mapping=mapping)
        return {"items": [{"set": c.api(i, "TimelineItem.SetSourceAudioChannelMapping", mapping)} for i in its]}
    c.ask("cut silent parts out of clips and close the gaps", clips=[c.api(i, "TimelineItem.GetName") for i in its], threshold_db=threshold_db)
    opts = pick(threshold=threshold_db, minimumToStrip=minimum_frames, preHead=pre_frames, postTail=post_frames, crossFadeAudio=crossfade)
    return {
        "results": [c.api(i, "TimelineItem.RippleDeleteSilence", opts or None, allow_false=True) for i in its],
        "tracks": track_summary(c, tl, ["video", "audio"], False),
    }


@tool("fairlight", write=True)
def insert_audio_at_playhead(
    c: Ctx,
    path: str,
    start_sample: int = 0,
    duration_samples: Annotated[int, Field(description="How much to insert, in samples (48000 = one second at 48 kHz)", gt=0)] = 480000,
) -> dict[str, Any]:
    """Put a sound file on the selected audio track at the playhead. Resolve 21.2.0.6 refused this in every test: use import_media and
    append_clips with media='audio' instead."""
    need(Path(path).is_file(), "NOT_FOUND", f"There is no file {path}.")
    return {"inserted": c.api(c.project, "Project.InsertAudioToCurrentTrackAtPlayhead", path, start_sample, duration_samples)}


@tool("fairlight", write=True, timeout=900)
def generate_speech(
    c: Ctx,
    text: Annotated[str, Field(max_length=5000, description="Long text is cut into parts of at most 350 characters at the ends of sentences")],
    voice: Annotated[str, Field(description="A built-in voice model name as shown in Resolve")] = "",
    timecode: Annotated[str, Field(description="Put it on the timeline here")] = "",
    add_to_timeline: bool = False,
    consent_file: Annotated[str, Field(description="Needed for a custom (cloned) voice: the written consent of the person whose voice it is")] = "",
    options: Annotated[
        dict[str, Any] | None, Field(description="More SpeechSettings fields: Speed, Pitch, Variation, CustomVoiceFile, AudioTrack ...")
    ] = None,
) -> dict[str, Any]:
    """Make spoken audio from text with Resolve's AI Speech Generator (Studio, needs its Extras package). Long text is made in parts of
    at most 350 characters. A custom voice is only used with a consent file of the person. Every part goes into the licence ledger as AI-made."""
    from .. import assets, generators

    custom = (options or {}).get("CustomVoiceFile")
    if custom:
        need(consent_file and Path(consent_file).expanduser().is_file(), "NOT_APPROVED", "A custom voice needs the written consent of the person whose voice it is.",
             "Give consent_file: a file with their signed consent.")  # fmt: skip
    parts = generators.chunks(text)
    need(parts, "BAD_ARGUMENTS", "The text is empty.")
    c.changing("make spoken audio", parts=len(parts), voice=voice or "default", custom_voice=bool(custom))
    clips = []
    ledger = assets.Ledger(c.rt.config)
    for n, part in enumerate(parts):
        settings = {"TextInput": part, **pick(VoiceModel=voice or None), "AddToTimeline": add_to_timeline, **(options or {})}
        made = c.api(c.project, "Project.GenerateSpeech", settings, timecode if (timecode and n == 0) else None)
        refuse_text(made)
        m = need(made, "CALL_FAILED", "No speech was generated.", "Install the AI Speech Generator under DaVinci Resolve > Extras.")
        path = str(c.api(m, "MediaPoolItem.GetClipProperty", "File Path") or "")
        if path:
            ai = {"model": "Resolve AI Speech Generator", "model_id": "resolve-speech", "model_license": "DaVinci Resolve Studio licence", "version": None, "seed": None,
                  "prompt": part, "tool": "generate_speech", "voice": voice or "default", "custom_voice": bool(custom)}  # fmt: skip
            ledger.add(
                assets.Ledger.record(
                    file=path, kind="audio", provider="ai", license="ai-generated", title=part[:60], ai=ai, consent_file=consent_file or None
                )
            )
        clips.append(c.ref(m, "MediaPoolItem"))
    return {"clip": clips[0], "clips": clips, "parts": len(parts)}

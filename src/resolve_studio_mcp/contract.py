"""The editor's contract (v0.5.0 Phase 7.1): twelve lines that hold for every edit, each with the tool that checks it (R23).

ONE source. learn('contract') is the primary copy; the server instructions and the router skill carry the same lines, and a test
fails when they disagree.
"""

from __future__ import annotations

CONTRACT: tuple[tuple[str, str], ...] = (
    ("Plan before you build: story beats with the full per-beat template", "plan_edit, quality_gate (beat template)"),
    ("Hook within the first 3 s", "critique_edit (hook)"),
    ("Every beat has a visual change", "quality_gate (beat template, pacing band)"),
    ("No static hold over the genre limit without motion (a push-in or punch-in)", "quality_gate (pacing band)"),
    ("Captions on for speech, and they pass the caption gate (machine captions in any language: the person proofreads)", "check_guards (captions)"),
    ("Text and faces inside the platform's safe area", "safe_zone, quality_gate (safe areas)"),
    ("White balance and shot match on every clip; one look", "scopes, compare"),
    ("Music ducked under speech", "audio_view"),
    ("Loudness -14 LUFS integrated, -1 dBTP, unless the brief says otherwise", "review (action=checks)"),
    ("An end card", "quality_gate (feature budget)"),
    ("Critique before done: a rubric written first, the three weakest moments fixed", "critique_edit"),
    ("Evidence before 'done': frames, loudness, budget, pacing, gates, critique", "quality_gate (evidence pack)"),
)


def lines() -> list[str]:
    return [f"{n}. {rule}. Check: {tools}." for n, (rule, tools) in enumerate(CONTRACT, 1)]


def markdown() -> str:
    return "\n".join(
        ["# The editor's contract", "", "These hold for every edit. Each line names the tool that checks it.", "", *[f"- {x}" for x in lines()], ""]
    )


def compact() -> str:
    """For the server instructions: short, one line per rule."""
    return "Editor's contract (learn topic='contract'): " + " ".join(f"({n}) {rule}." for n, (rule, _) in enumerate(CONTRACT, 1))

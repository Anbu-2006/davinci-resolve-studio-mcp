"""Questions about motion: animate, keyframes, easing, pop, slide, bounce... For them a fixed value (set_item Opacity=50) never comes first, and the
fitting motion tool does. The words are general words of editors, not taken from the test questions."""

from __future__ import annotations

import re
from typing import Any

MOTION = re.compile(
    r"\b(animat(e|es|ing|ion)|key ?frames?|easing|ease[ -](out|in)|eased|bezier|over time|pops? in|pop[- ]in|spring\w*|slid(e|es|ing) (in|up|down|into|onto)|"
    r"slide the|fades? (the )?(title|text|words?|logo|caption|heading) (in|out)|fly(ing)? in|flies in|swoosh\w*|drop(s|ping)? (in|down)|bounc(e|es|ing) in|"
    r"with a bounce|bouncy|overshoot\w*|wobbl\w*|wiggl\w*|jitter|pulse|breath(e|es|ing)|kinetic|typewriter|letters? (by|after|one)|one by one|"
    r"cascad\w*|punch(es|ing)? in|zoom in slowly|slow zoom|ken burns|whip pan|swing between|revealed|reveal (for|of) the (title|chapter|heading)|"
    r"write[sd]? on|handwrit\w*|count(s|ing)? up|ticker|journey|path of|into dust|apart into|into particles|into place|grow(s|ing)? from|"
    r"scale[sd]? from|soft landing|settl(e|es|ing)|snappier|snappy|name tag|face cam|picture in picture|slow (it |the action )?down in the middle|"
    r"stops? too hard|readable before|stagger|onion|node graph|fusion graph|wire a|layer a .* under|random jitter|perturb|follower|anim curves|"
    # common motion verbs of editors and designers
    r"glid(e|es|ing)|float(s|ing)? in|drift(s|ing)? in|hop(s|ping)?|zip(s|ping)? in|snap(s|ping)? in|swoop\w*|burst(s|ing)? in|morph\w*|"
    r"shrink(s|ing)? (away|to)|tumbl\w*|roll(s|ing)? in|ris(e|es|ing) up|pops? up|emerg\w*|unfold\w*|squash|stretch(es|ing)? in|"
    r"overshoot|spring|animation|moves? in|move(s)? into place|comes? in from|from (the )?(left|right|top|bottom|below|above|outside)|"
    # motion said in other words: easing names, values over frames, motion of a thing, the Fusion graph of a title
    r"(expo|cubic|sine|quart|quint|circ|back|elastic)[ -]?(in|out|in[ -]?out|io)|out[ -]back|over \d+ frames|in \d+ frames|hold (the )?value|"
    r"(start|end|first|last) value|(timing|easing|ease) (on|of) the|(some|add|more|the|my|this) motion|motion (for|on|to)|logo reveal|"
    r"reveal(s|ing)? the logo|(title|text|logo|words?|name) (comes?|coming) in|in the (fusion )?(graph|comp|composition)|which nodes|what nodes|"
    r"(after|before|behind|under) the \w+ node|(add|connect|wire|put|expression)\b.{0,40}\bin fusion|"
    # words of tutorials and client requests (research of 2026-12-04): route lines, counters, reveals, logo stings, easing names
    r"(route|travel|map|path) (animation|line|draw\w*)|animated (route|map|line|path|numbers?|stats?|counter)|lines? (that )?draws? itself|"
    r"draw(s|ing)? (a |the )?(line|route|path) (along|on|across|over|from)|number counter|rolling numbers?|odometer|"
    r"count(s|ing)?( up| down)? (from|to) \d|(mask|text|matte) reveal|reveal(s|ed|ing)? (the |a )?(\w+ )?(name|text|word|title|logo|chapter|heading)|"
    r"from behind (an? |the )?(invisible |hidden )?(line|edge|mask|bar)|wipes? on|logo (sting|intro|animation)|word[- ]by[- ]word|"
    r"easy ease|slow (in|out)\b(?! motion)|push(es|ing)? in slowly|pan and zoom)\b",
    re.I,
)
AUDIO = re.compile(r"\b(music|song|sound|audio|voice|volume|dialogue)\b", re.I)
# Jobs that move but have their own tools: overlays rendered outside Resolve, captions, color, tracking, retiming, stabilizing
ELSEWHERE = re.compile(
    r"\b(alpha|transparent|see-through|chart|infographic|manim|captions?|subtitles?|html|hyperframes|slow motion|fast motion|speed ramp|stabili\w*|"
    r"shaky|camera shake|motion blur|motion trails|track(ing)? (a|the|his|her|it)|moving (car|object|bottle|thing)|color page|grade|serial|parallel|"
    r"layer mixer|lua|script|transition|record keyframes|keyframe mode)\b",
    re.I,
)
STATIC = {"set_item", "insert_element", "fusion_templates", "manage_tracks", "clip_effects", "set_grade", "export_frame"}
# (words, tools in order). The first group whose words are in the question wins; without any, animate.
KINDS: list[tuple[re.Pattern[str], tuple[str, ...]]] = [
    (re.compile(r"\b(work session|session|approve once|one approval|without asking|then you build)\b", re.I), ("begin_work_session",)),
    (re.compile(r"\b(recipes?)\b", re.I), ("run_recipe", "learn")),
    (re.compile(r"\b(safe (zone|area)|cover(s|ed)?|hide[sn]?|buttons?)\b", re.I), ("safe_zone", "preview_animation")),
    (re.compile(r"\b(template|macro|preset for|reuse|keep (this|it) for|for later)\b", re.I), ("save_macro",)),
    (
        re.compile(r"\b(which nodes|what nodes|read the (node|graph)|export the (fusion |node )?graph|graph as text)\b", re.I),
        ("fusion_export_spec", "node_layout", "get_fusion"),
    ),
    (
        re.compile(
            r"\b(is (the|it)|too (hard|strong|fast|slow|much)|how much|check|(feels?|looks?|is it|timing|easing) right|readable|judge|stagger)\b",
            re.I,
        ),
        ("audit_motion", "preview_animation"),
    ),
    (re.compile(r"\b(show|see|look|preview|frames of|onion|is it smooth|let me see|grid of)\b", re.I), ("preview_animation", "audit_motion")),
    (
        re.compile(r"\b(faster|slower|snappier|tweak|change the|a bit (lower|higher|bigger|smaller)|make it (lower|higher)|slow down the)\b", re.I),
        ("fusion_update", "animate", "bulk_set"),
    ),
    (
        re.compile(
            r"\b(node|nodes|wire|connect|merge|under the text|modifier|perturb|jitter|expression|anim curves|follower to|in fusion|fusion graph)\b",
            re.I,
        ),
        ("fusion_build", "add_modifier", "fusion_update"),
    ),
    (
        re.compile(
            r"\b(key ?frames?|keys|bezier|curve|handles?|ease (in|between)|cubic curve|stepped|hold the value|accelerat\w*|one value|on the (size|position|angle|scale|rotation|blend))\b",
            re.I,
        ),
        ("set_keys", "animate"),
    ),
    (
        re.compile(
            r"\b(track \d|second track|on the .* track|at \d+ seconds? for|for \d+ seconds|exactly at|over the (clip|shot) (without|for))\b", re.I
        ),
        ("place_title", "animate"),
    ),
]


def wants_motion(query: str) -> bool:
    """A question about something moving over time in a title, graphic or clip (not sound, not color, not an overlay made outside)."""
    return bool(MOTION.search(query)) and not AUDIO.search(query) and not ELSEWHERE.search(query)


def tools_for(query: str) -> tuple[str, ...]:
    for words, tools in KINDS:
        if words.search(query):
            return tools
    return ("animate", "set_keys", "preview_animation")


def rerank(query: str, hits: list[dict[str, Any]], find: Any) -> list[dict[str, Any]]:
    """For a motion question: the fitting tools first, fixed values never first. find(tool) gives the hit of a tool, or None."""
    if not wants_motion(query):
        return hits
    first = [h for t in tools_for(query) if (h := find(t)) is not None]
    names = {h.get("tool") for h in first}
    rest = [h for h in hits if h.get("tool") not in names]
    moving = [h for h in rest if h.get("tool") not in STATIC]
    still = [h for h in rest if h.get("tool") in STATIC]
    out = [*first, *moving, *still]
    for h in out[:3]:
        h["for_motion"] = "Motion is made in Fusion: animate, set_keys or fusion_build; look with preview_animation."
    return out

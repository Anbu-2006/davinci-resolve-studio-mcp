"""Search by meaning of words, without a network: BM25 over fields with different weights, word stems, and editor synonyms.

Entries: everyday tasks (data/tasks.json), this server's tools, Resolve features, API methods, Fusion tools and documents.
"""

from __future__ import annotations

import inspect
import json
import math
import re
import typing
from collections import Counter
from functools import cache
from importlib import resources
from typing import Any

WEIGHTS = {"name": 3.0, "say": 2.0, "text": 1.0}
# A task answers "how do I", so it goes first when it fits about as well as the others.
KIND = {"task": 1.6, "tool": 1.35, "feature": 0.85, "method": 0.8, "fusion_tool": 0.75, "doc": 0.55, "catalog": 0.5}
STOP = frozenset(
    [
        "a",
        "an",
        "the",
        "of",
        "to",
        "in",
        "on",
        "at",
        "for",
        "from",
        "with",
        "by",
        "is",
        "are",
        "be",
        "it",
        "its",
        "this",
        "that",
        "these",
        "those",
        "my",
        "your",
        "our",
        "me",
        "i",
        "we",
        "you",
        "he",
        "she",
        "they",
        "them",
        "and",
        "or",
        "but",
        "so",
        "as",
        "can",
        "could",
        "would",
        "should",
        "please",
        "want",
        "need",
        "how",
        "do",
        "does",
        "did",
        "what",
        "which",
        "when",
        "some",
        "any",
        "all",
        "into",
        "out",
        "up",
        "down",
        "more",
        "very",
        "just",
        "make",
        "made",
        "let",
        "get",
        "put",
        "give",
        "have",
        "has",
        "will",
        "there",
        "here",
        "then",
        "than",
        "also",
        "video",
        "clip",
        "clips",
        "shot",
    ]
)
WEAK_SHARE = 0.7
# Words that say little about what is wanted: they count, but less.
WEAK = frozenset(
    [
        "add",
        "remove",
        "delete",
        "show",
        "set",
        "change",
        "new",
        "open",
        "start",
        "stop",
        "find",
        "list",
        "look",
        "use",
        "take",
        "load",
        "save",
        "read",
        "write",
        "first",
        "second",
        "third",
        "last",
        "one",
        "two",
        "three",
        "left",
        "right",
        "top",
        "bottom",
        "all",
        "every",
        "other",
        "another",
        "same",
        "whole",
        "good",
        "best",
        "now",
        "file",
        "picture",
        "project",
        "timeline",
        "resolve",
        "film",
        "footage",
        "sound",
        "time",
    ]
)
KEEP = frozenset(["up", "out", "down", "all"])  # 'zoom out', 'all clips': only dropped when nothing else is left
# Words an editor uses for the same thing. The first word of a line stands for the line.
SYNONYMS = """
blade razor slice split chop splice sever scissor
vertical portrait 9:16 reel tiktok
square 1:1
subtitle caption cc srt vtt
title text word lettering heading typography font typeface
duck sidechain
loud volume loudness quiet lufs gain amplitude
noise noisy hum hiss rumble buzz crackle
um uh filler umm ah stutter stammer
silence pause silent quietness deadair
music song soundtrack tune melody score jingle
beat rhythm bpm tempo downbeat
color colour grade hue tint chroma
export render deliver output encode transcode bounce
undo revert rollback restore backtrack
stabilize stabilise shaky shake wobbly jitter judder handheld gimbal
speed slow slowmo fast retime timelapse hyperlapse timewarp
zoom punch scale enlarge magnify
greenscreen keying chromakey bluescreen
transition dissolve crossfade wipe morph
effect fx plugin filter vfx ofx
marker bookmark note annotation
bin folder directory
import ingest load
delete remove erase trash discard
picture image frame screenshot still snapshot
voice voiceover narration speech dialogue dialog narrator
person people face subject human
lut cube lookup
match same consistent equalise harmonize
compound nest precompose precomp
proxy optimized lowres
backup archive
transcript transcribe transcription
youtube yt
thumbnail cover poster
logo watermark bug brand
intro opener
outro closing ending endcard
vignette corner darken
blur defocus soften bokeh
sharpen crisp sharpness clarity
brightness exposure luminance lightness brighten
dark underexposed dim
contrast punchy punchier
saturation vibrance vivid
warm orange tungsten
cool cold bluish
skin complexion
sky clouds
cinematic filmic movie film
vintage retro nostalgic
monochrome bw grayscale greyscale
grain texture gritty
glow bloom halation
shadow dropshadow
border outline stroke
overlay superimpose
opacity transparent transparency translucent alpha
crop trimframe cutoff
rotate tilt spin
flip mirror
resize resolution dimension
framerate fps
4k uhd
hd 1080p fullhd
landscape widescreen 16:9
reverse backward rewind
freeze hold
fade ramp
gap hole blank
track layer lane
timeline sequence
footage rush
interview talkinghead podcast
broll cutaway
angle camera cam
multicam multicamera
sync synchronize align
microphone mic lavalier
echo reverb roomtone
eq equalizer
compressor limiter
stereo panning
mono monaural
mix mixdown premix
mp4 h264 avc
h265 hevc
prores quicktime mov
wav aiff pcm
mp3 aac
preset template
project document
save store
rename retitle
duplicate copy clone
find search locate lookfor
replace swap substitute
relink reconnect offline
missing lost
metadata tag keyword
rating star
review qa inspect
mistake error problem
check verify validate
compare difference diff
preview show
fix repair correct
animate animation keyframe
callout arrow pointer
progress countdown
lowerthird chyron nametag
credit attribution
license licence rights
stock royaltyfree
download fetch
upload publish
trailer teaser promo
highlight recap
montage compilation
assemble stringout
tighten condense
trim shorten
extend lengthen
scene shotchange
mask rotoscope matte
node graph
stream broadcast
card sd
tape vtr
premiere adobe
finalcut fcp
avid mediacomposer
aaf omf
edl cmx
otio opentimelineio
xml fcpxml
drp projectfile
drx stillgrade
cdl asc
aces colorscience
hdr dolby
log slog clog vlog
raw braw r3d
gallery powergrade
"""
_WORD = re.compile(r"[a-z]+|[0-9]+(?::[0-9]+)?")


@cache
def synonym_roots() -> dict[str, str]:
    out: dict[str, str] = {}
    for line in SYNONYMS.strip().splitlines():
        words = [stem(w) for w in line.split()]
        for w in words:
            out.setdefault(w, words[0])
    return out


def stem(word: str) -> str:
    """Cut common endings, so that 'stabilizing', 'stabilized' and 'stabilize' meet."""
    for end in ("ations", "ation", "ings", "ing", "ies", "ied", "ers", "ed", "es", "er", "ly", "s", "e"):
        if word.endswith(end) and len(word) - len(end) >= 3:
            word = word[: -len(end)]
            break
    return word[:-1] if len(word) > 3 and word[-1] == word[-2] else word


def words(text: str) -> list[str]:
    """Plain stems. CamelCase is split first: 'GetCurrentTimeline' -> get current timeline."""
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text or "").lower().replace("_", " ").replace("-", " ")
    return [stem(w) for w in _WORD.findall(text)]


_STOP = frozenset(stem(w) for w in STOP)
_WEAK = frozenset(stem(w) for w in WEAK)


def query_words(text: str) -> list[str]:
    all_words = words(text)
    return [w for w in all_words if w not in _STOP] or [w for w in all_words if w in {stem(x) for x in KEEP}] or all_words


class Entry:
    __slots__ = ("kind", "key", "hit", "count", "length", "phrases")

    def __init__(self, kind: str, key: str, hit: dict[str, Any], name: str = "", say: tuple[str, ...] = (), text: str = "") -> None:
        self.kind, self.key, self.hit = kind, key, hit
        count: Counter[str] = Counter()
        synonyms = synonym_roots()
        for part, value in (("name", name), ("say", " ".join(say)), ("text", text)):
            for w in words(value):
                if w not in _STOP:
                    count[w] += WEIGHTS[part]
        for w, n in list(count.items()):
            root = synonyms.get(w)
            if root and root != w:
                count["~" + root] = max(count["~" + root], n)
            elif root:
                count["~" + w] = max(count["~" + w], n)
        self.count, self.length = count, sum(count.values())
        self.phrases = [set(query_words(p)) for p in (name, *say) if p]


class Search:
    """BM25. A query word also matches its synonyms, for 60 % of the points."""

    def __init__(self, entries: list[Entry]) -> None:
        self.entries = entries
        self.places: dict[str, list[int]] = {}
        for n, e in enumerate(entries):
            for w in e.count:
                self.places.setdefault(w, []).append(n)
        self.mean = sum(e.length for e in entries) / max(1, len(entries))

    def _idf(self, word: str) -> float:
        n = len(self.places.get(word, ()))
        return math.log(1 + (len(self.entries) - n + 0.5) / (n + 0.5))

    def find(self, query: str, limit: int, kinds: tuple[str, ...]) -> list[tuple[float, Entry]]:
        wanted = list(dict.fromkeys(query_words(query)))
        synonyms = synonym_roots()
        points: dict[int, float] = {}
        covered: dict[int, set[str]] = {}
        for w in wanted:
            for term, share in ((w, 1.0), ("~" + synonyms[w] if w in synonyms else "", 0.6)):
                if not term:
                    continue
                idf = self._idf(term) * (WEAK_SHARE if w in _WEAK else 1.0)
                for n in self.places.get(term, ()):
                    e = self.entries[n]
                    if e.kind not in kinds or (share < 1 and w in e.count):
                        continue
                    f = e.count[term]
                    points[n] = points.get(n, 0.0) + share * idf * f * 2.2 / (f + 1.2 * (0.6 + 0.4 * e.length / self.mean))
                    covered.setdefault(n, set()).add(w)
        goal = set(wanted)
        out = []
        for n, p in points.items():
            e = self.entries[n]
            part = sum(WEAK_SHARE if w in _WEAK else 1.0 for w in covered[n]) / max(0.1, sum(WEAK_SHARE if w in _WEAK else 1.0 for w in wanted))
            exact = 1.35 if any(ph and ph <= goal for ph in e.phrases) else 1.0  # a whole phrase of the entry is in the question
            out.append((p * (0.4 + 0.6 * part) * exact * KIND[e.kind], e))
        out.sort(key=lambda x: (-x[0], ":photo/" in x[1].key, x[1].key))  # the Photo page has copies of the video effects
        return out[:limit]


@cache
def tasks() -> list[dict[str, Any]]:
    return json.loads(resources.files("resolve_studio_mcp.data").joinpath("tasks.json").read_text(encoding="utf-8"))["tasks"]


def where(toolsets: tuple[str, ...], at_start: tuple[str, ...]) -> str:
    """How to load a tool that is not there at the start ('' = it is there)."""
    return "" if any(t in at_start for t in toolsets) else f"activate_toolset toolset={toolsets[0]}"


def task_entries(specs: dict[str, Any], at_start: tuple[str, ...]) -> list[Entry]:
    out = []
    for t in tasks():
        spec = specs.get(t["tool"])
        hit = {
            "type": "task",
            "id": f"task:{t['id']}",
            "task": t["what"],
            "possible": t["can"],
            "tool": t["tool"],
            "call": f"{t['tool']}({', '.join(f'{k}={json.dumps(v)}' for k, v in t['args'].items())})",
        }
        if t.get("how"):
            hit["how"] = t["how"]
        if spec is not None and (load := where(spec.toolsets, at_start)):
            hit["load_first"] = load
        out.append(Entry("task", t["id"], hit, t["what"], tuple(t["say"]), t.get("how", "")))
    return out


def tool_entries(specs: dict[str, Any], at_start: tuple[str, ...]) -> list[Entry]:
    from .docpages import notes

    out = []
    for s in specs.values():
        doc = " ".join((s.fn.__doc__ or "").split())
        actions: list[str] = []
        hints = typing.get_type_hints(s.fn)
        for name in ("action", "op", "kind", "what"):
            if name in inspect.signature(s.fn).parameters:
                actions = [str(x) for x in typing.get_args(hints.get(name))]
                break
        hit: dict[str, Any] = {"type": "tool", "id": f"tool:{s.name}", "tool": s.name, "what": doc.split(". ")[0][:160]}
        if actions:
            hit["actions"] = actions
        if load := where(s.toolsets, at_start):
            hit["load_first"] = load
        note = notes("tools").get(s.name, {})
        out.append(Entry("tool", s.name, hit, s.name, (*actions, *note.get("say", ())), f"{doc} {note.get('when', '')}"))
    return out

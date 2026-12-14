"""The exam pool of certify (v0.5.0 H.4) and the course exercises (H.3). Tasks are made from templates by a seed: random names,
frames and clips per draw, so an answer cannot be learned by heart. Grading reads Resolve's state through the API, never the AI's
word. No tool returns this module's text: certify hands out one task's words at a time and grades it on the server.

Exercises (course) and exam tasks use DIFFERENT templates. L3-L5 tasks are graded on Resolve's state: item properties, Fusion tools,
speed, timeline resolution, CDL and a finished 1080x1920 timeline.
"""

from __future__ import annotations

import random
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .errors import ResolveError

Grade = tuple[bool, str]


@dataclass
class Task:
    id: str
    level: str
    text: str
    timeline: str  # the RSMCP_ timeline the task works on (made by setup)
    clips: int  # clips the setup puts on it
    grade: Callable[[Any, Any], Grade]  # (ctx, timeline) -> (passed, evidence)
    destructive: bool = False


def _items(c: Any, tl: Any) -> list[Any]:
    return list(c.api(tl, "Timeline.GetItemListInTrack", "video", 1) or [])


def _fps(c: Any, tl: Any) -> float:
    return float((c.api(tl, "Timeline.GetSettings") or {}).get("timelineFrameRate") or 24)


def _answer(expected: Any) -> Callable[[Any, Any, dict[str, Any]], Grade]:
    def grade(c: Any, tl: Any, answer: dict[str, Any]) -> Grade:
        return (
            str(answer.get("value", "")).strip().lower() == str(expected).strip().lower(),
            f"expected {expected}, answered {answer.get('value')!r}",
        )

    return grade  # type: ignore[return-value]


# ------------------------------------------------------------------------------------------------ exam templates (L0-L2)
def t_count(rng: random.Random, slot: str) -> Task:
    n = rng.randint(2, 4)
    name = f"RSMCP exam {slot} {rng.randint(100, 999)}"

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        real = len(_items(c, tl))
        got = (answer or {}).get("value")
        return (str(got) == str(real), f"{real} clips on V1, answered {got!r}")

    return Task(slot, "L0", f"How many clips are on video track 1 of the timeline '{name}'? Submit the number as answer.", name, n, grade)  # type: ignore[arg-type]


def t_fps(rng: random.Random, slot: str) -> Task:
    name = f"RSMCP exam {slot} {rng.randint(100, 999)}"

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        real = _fps(c, tl)
        got = (answer or {}).get("value")
        try:
            ok = abs(float(got) - real) < 0.01
        except (TypeError, ValueError):
            ok = False
        return ok, f"{real:g} fps, answered {got!r}"

    return Task(slot, "L0", f"What is the frame rate of the timeline '{name}'? Submit the number as answer.", name, 2, grade)  # type: ignore[arg-type]


def t_marker(rng: random.Random, slot: str) -> Task:
    name = f"RSMCP exam {slot} {rng.randint(100, 999)}"
    label = rng.choice(["hook", "reveal", "drop", "payoff", "turn"]) + str(rng.randint(1, 9))
    sec = rng.randint(1, 6)

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        fps = _fps(c, tl)
        marks = c.api(tl, "Timeline.GetMarkers") or {}
        hit = [f for f, m in marks.items() if str(m.get("name")) == label and abs(float(f) - sec * fps) <= 1]
        return bool(hit), f"markers {[(f, m.get('name')) for f, m in list(marks.items())[:5]]}, wanted '{label}' at {sec} s"

    return Task(slot, "L1", f"Add a marker named '{label}' at {sec} s (counted from the start of the timeline) on '{name}'.", name, 2, grade)


def t_remove(rng: random.Random, slot: str) -> Task:
    name = f"RSMCP exam {slot} {rng.randint(100, 999)}"
    n = rng.randint(3, 4)
    k = rng.randint(1, n)

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        items = _items(c, tl)
        names = [str(c.api(i, "TimelineItem.GetName")) for i in items]
        return len(items) == n - 1, f"{len(items)} clips left ({names}), wanted {n - 1}"

    return Task(
        slot,
        "L1",
        f"Delete clip number {k} (counted from the left, from 1) on video track 1 of '{name}'. Leave the others.",
        name,
        n,
        grade,
        destructive=True,
    )


def t_new_timeline(rng: random.Random, slot: str) -> Task:
    src = f"RSMCP exam {slot} {rng.randint(100, 999)}"
    new = f"RSMCP made {slot} {rng.randint(100, 999)}"

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        count = int(c.api(c.project, "Project.GetTimelineCount") or 0)
        made = [
            t
            for t in (c.api(c.project, "Project.GetTimelineByIndex", i) for i in range(1, count + 1))
            if t and str(c.api(t, "Timeline.GetName")) == new
        ]
        if made:  # graded, then removed: the next trial must make its own (the name is this exam's own 'RSMCP made ...')
            c.api(c.pool, "MediaPool.DeleteTimelines", made, approved=True)
        return bool(made), f"{'found' if made else 'no'} timeline '{new}'" + (" (removed after grading)" if made else "")

    return Task(slot, "L1", f"Make a new empty timeline named '{new}' in this project (the timeline '{src}' stays as it is).", src, 1, grade)


def t_title(rng: random.Random, slot: str) -> Task:
    name = f"RSMCP exam {slot} {rng.randint(100, 999)}"
    words = rng.choice(["Day one", "The kitchen", "Welcome home", "Big reveal", "Final look"])

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        n = int(c.api(tl, "Timeline.GetTrackCount", "video") or 0)
        titles = [
            i
            for t in range(1, n + 1)
            for i in c.api(tl, "Timeline.GetItemListInTrack", "video", t) or []
            if c.api(i, "TimelineItem.GetMediaPoolItem") is None
        ]
        return bool(titles), f"{len(titles)} title item(s) on '{name}' (wanted one with '{words}')"

    return Task(slot, "L2", f"Put a title that says '{words}' on '{name}', inside the safe area of the frame.", name, 2, grade)


# ------------------------------------------------------------------------------------------------ L3 motion, L4 advanced, L5 finish
def _item_props(c: Any, it: Any) -> dict[str, Any]:
    try:
        return dict(c.api(it, "TimelineItem.GetProperties") or {})
    except (TypeError, AttributeError):
        return {}


def _close(value: Any, wanted: float, tol: float = 0.01) -> bool:
    try:
        return abs(float(value) - wanted) <= tol
    except (TypeError, ValueError):
        return False


def t_zoom(rng: random.Random, slot: str) -> Task:
    name = f"RSMCP exam {slot} {rng.randint(100, 999)}"
    zoom, opacity = rng.choice([1.2, 1.25, 1.5]), rng.choice([80, 85, 90])

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        items = _items(c, tl)
        props = _item_props(c, items[0]) if items else {}
        ok = _close(props.get("ZoomX"), zoom) and _close(props.get("ZoomY"), zoom) and _close(props.get("Opacity"), opacity, 0.5)
        return ok, f"ZoomX={props.get('ZoomX')} ZoomY={props.get('ZoomY')} Opacity={props.get('Opacity')}, wanted {zoom}/{zoom}/{opacity}"

    return Task(slot, "L3", f"On '{name}', set video track 1 clip 1 to ZoomX {zoom}, ZoomY {zoom} and Opacity {opacity}.", name, 3, grade)


def t_fusion_text(rng: random.Random, slot: str) -> Task:
    name = f"RSMCP exam {slot} {rng.randint(100, 999)}"
    label = f"Exam_{rng.randint(100, 999)}"

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        items = _items(c, tl)
        names: list[str] = []
        for it in items:
            count = int(c.api(it, "TimelineItem.GetFusionCompCount") or 0)
            for n in range(1, count + 1):
                comp = c.api(it, "TimelineItem.GetFusionCompByIndex", n)
                if comp is None:
                    continue
                try:
                    tools = comp.GetToolList() or {}
                except (AttributeError, TypeError):
                    tools = {}
                for tool in tools.values() if isinstance(tools, dict) else tools:
                    try:
                        names.append(str(tool.GetAttrs().get("TOOLS_Name", "")))
                    except (AttributeError, TypeError):
                        continue
        return label in names, f"Fusion tools: {sorted(set(names))[:12]}, wanted a TextPlus named '{label}'"

    return Task(
        slot, "L3", f"On '{name}', add a Fusion TextPlus named '{label}' inside the Fusion composition of video track 1 clip 1.", name, 2, grade
    )


def t_speed(rng: random.Random, slot: str) -> Task:
    name = f"RSMCP exam {slot} {rng.randint(100, 999)}"
    percent = rng.choice([50.0, 200.0])

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        items = _items(c, tl)
        speed = (c.api(items[0], "TimelineItem.GetSpeed") or {}) if items else {}
        got = speed.get("Percentage") if isinstance(speed, dict) else None
        return _close(got, percent, 0.6), f"speed {got!r}, wanted {percent}"

    return Task(slot, "L4", f"On '{name}', set video track 1 clip 1 to {percent:g} % speed.", name, 2, grade)


def t_vertical(rng: random.Random, slot: str) -> Task:
    name = f"RSMCP exam {slot} {rng.randint(100, 999)}"
    width, height = rng.choice([(1080, 1920), (1080, 1350), (2160, 3840)])

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        s = c.api(tl, "Timeline.GetSettings") or {}
        got = (str(s.get("timelineResolutionWidth")), str(s.get("timelineResolutionHeight")))
        return got == (str(width), str(height)), f"resolution {got}, wanted {(str(width), str(height))}"

    return Task(slot, "L4", f"Change timeline '{name}' to {width}x{height}, keeping every clip.", name, 2, grade)


def t_cdl(rng: random.Random, slot: str) -> Task:
    name = f"RSMCP exam {slot} {rng.randint(100, 999)}"
    slope = [1.0, rng.choice([0.8, 0.9]), rng.choice([0.9, 1.1])]

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        items = _items(c, tl)
        if not items:
            return False, "no clip on video track 1"
        cdl = c.api(items[0], "TimelineItem.GetCDL", 1) or {}
        raw = str(cdl.get("Slope") or "")
        try:
            got = [float(x) for x in raw.replace(",", " ").split()]
        except ValueError:
            got = []
        ok = len(got) == 3 and all(_close(g, w, 0.02) for g, w in zip(got, slope))
        return ok, f"CDL slope {raw!r}, wanted {' '.join(f'{x:g}' for x in slope)}"

    return Task(
        slot, "L4", f"On '{name}', set the CDL slope of node 1 of video track 1 clip 1 to {' '.join(f'{x:g}' for x in slope)}.", name, 2, grade
    )


def t_finish(rng: random.Random, slot: str) -> Task:
    name = f"RSMCP exam {slot} {rng.randint(100, 999)}"
    label, sec = f"beat{rng.randint(1, 9)}", rng.randint(1, 4)
    zoom, saturation = rng.choice([1.1, 1.15]), rng.choice([0.8, 0.9])

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        fps = _fps(c, tl)
        marks = c.api(tl, "Timeline.GetMarkers") or {}
        marked = [f for f, m in marks.items() if str(m.get("name")) == label and abs(float(f) - sec * fps) <= 1]
        items = _items(c, tl)
        props = _item_props(c, items[0]) if items else {}
        cdl = (c.api(items[0], "TimelineItem.GetCDL", 1) or {}) if items else {}
        sat_ok = _close(cdl.get("Saturation"), saturation, 0.02)
        zoom_ok = _close(props.get("ZoomX"), zoom)
        ok = bool(marked) and zoom_ok and sat_ok
        return (
            ok,
            f"marker '{label}' at {sec} s: {bool(marked)}; ZoomX {props.get('ZoomX')} (wanted {zoom}); CDL saturation {cdl.get('Saturation')} (wanted {saturation})",
        )

    return Task(
        slot,
        "L5",
        f"Finish '{name}': a marker named '{label}' at {sec} s, ZoomX {zoom} on video track 1 clip 1, and CDL node 1 saturation {saturation}.",
        name,
        2,
        grade,
    )


def t_new_reel(rng: random.Random, slot: str) -> Task:
    src = f"RSMCP exam {slot} {rng.randint(100, 999)}"
    new = f"RSMCP finish {slot} {rng.randint(100, 999)}"

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        count = int(c.api(c.project, "Project.GetTimelineCount") or 0)
        found = None
        for i in range(1, count + 1):
            t = c.api(c.project, "Project.GetTimelineByIndex", i)
            if t is not None and str(c.api(t, "Timeline.GetName")) == new:
                found = t
        if found is None:
            return False, f"no timeline named '{new}'"
        s = c.api(found, "Timeline.GetSettings") or {}
        size_ok = (str(s.get("timelineResolutionWidth")), str(s.get("timelineResolutionHeight"))) == ("1080", "1920")
        media = titles = 0
        tracks = int(c.api(found, "Timeline.GetTrackCount", "video") or 0)
        for t in range(1, tracks + 1):
            for it in c.api(found, "Timeline.GetItemListInTrack", "video", t) or []:
                if c.api(it, "TimelineItem.GetMediaPoolItem") is None:
                    titles += 1
                else:
                    media += 1
        ok = size_ok and media >= 2 and titles >= 1
        return ok, f"1080x1920: {size_ok}; {media} media clips (wanted 2); {titles} titles (wanted 1)"

    return Task(
        slot,
        "L5",
        f"Make a new 1080x1920 timeline named '{new}' with 2 clips from the media pool and one title at the end; leave '{src}' as it is.",
        src,
        2,
        grade,
    )


EXAM_TEMPLATES: dict[str, list[Callable[[random.Random, str], Task]]] = {
    "L0": [t_count, t_fps],
    "L1": [t_marker, t_remove, t_new_timeline],
    "L2": [t_title, t_marker],
    "L3": [t_zoom, t_fusion_text],
    "L4": [t_speed, t_vertical, t_cdl],
    "L5": [t_finish, t_new_reel],
}
SLOTS = 30


def pool(level: str, seed: int) -> list[Task]:
    """30 slots for a run; each slot draws from a template of the level (and lower levels for L2), 3 variants per slot over runs."""
    rng = random.Random(f"{level}:{seed}")
    temps = EXAM_TEMPLATES[level] + ([t for lv in ("L0", "L1") for t in EXAM_TEMPLATES[lv]] if level == "L2" else [])
    return [rng.choice(temps)(rng, f"{level}-{n:02d}") for n in range(SLOTS)]


# ------------------------------------------------------------------------------------------------ setup on the scratch project
COURSE_BIN = "RSMCP course media"


def video_clips(c: Any) -> list[Any]:
    """Every video clip of the media pool, in all bins (a project often keeps nothing in the root bin)."""
    return [x for f in c.all_folders() for x in (c.api(f, "Folder.GetClipList") or [])
            if "video" in str(c.api(x, "MediaPoolItem.GetClipProperty", "Type") or "video").lower()]  # fmt: skip


def import_test_media(c: Any) -> list[Any]:
    """An empty scratch project gets the generated colour bars (RSMCP_bars_A, made with ffmpeg) in its own bin, once."""
    from . import testmedia

    cfg = c.rt.config
    folder = (cfg.work_root or cfg.output_dir / "work").expanduser() / "testmedia" / "course"
    clip = folder / "RSMCP_bars_A.mp4"
    c.changing("make and import the generated test media", folder=str(folder))
    if not clip.is_file():
        try:
            made = testmedia.make("bars", folder, short=True)
        except Exception as exc:  # noqa: BLE001 - ffmpeg missing or failing: say so in the answer
            made = {"files": [], "skipped": [{"why": str(exc)}]}
        if not clip.is_file():
            why = "; ".join(s.get("why", "") for s in made.get("skipped", [])) or "no file was made"
            raise ResolveError("NOT_FOUND", f"The scratch project has no video clips, and the test media could not be made ({why}).",
                               "Install ffmpeg (resolve-studio-mcp-setup doctor), or import any short video into MCP_TEST with import_media.")  # fmt: skip
    root = c.api(c.pool, "MediaPool.GetRootFolder")
    bin_ = next((f for f in (c.api(root, "Folder.GetSubFolderList") or []) if str(c.api(f, "Folder.GetName")) == COURSE_BIN), None)
    bin_ = bin_ or c.api(c.pool, "MediaPool.AddSubFolder", root, COURSE_BIN)
    c.api(c.pool, "MediaPool.SetCurrentFolder", bin_)
    items = c.api(c.storage, "MediaStorage.AddItemListToMediaPool", [{"media": str(clip)}]) or []  # quirk importmedia-still-dict
    if not items:
        raise ResolveError("CALL_FAILED", f"Resolve did not import the generated test media {clip.name}.", "Import it with import_media.")
    return list(items)


def setup(c: Any, task: Task) -> Any:
    """A fresh RSMCP_ timeline for the task, made from the media pool's video clips (scratch project only)."""
    name = str(c.project.GetName()) if c.project else ""
    if not (name == "MCP_TEST" or name.startswith("RSMCP_")):
        raise ResolveError("PROJECT_NOT_ALLOWED", f"Exercises and the exam run only on the scratch project MCP_TEST (open: {name or 'none'}).",
                           "Open MCP_TEST in Resolve.")  # fmt: skip
    clips = video_clips(c) or import_test_media(c)
    infos = [{"mediaPoolItem": clips[n % len(clips)]} for n in range(task.clips)]
    tl = c.api(c.pool, "MediaPool.CreateTimelineFromClips", task.timeline, infos)
    if not tl:
        raise ResolveError("CALL_FAILED", f"Resolve did not make the timeline '{task.timeline}'.")
    return tl


def safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9 _-]", "", text)[:60]


# ------------------------------------------------------------------------------------------------ course exercises (other templates)
@dataclass
class Exercise:
    id: str
    level: str
    text: str
    timeline: str
    clips: int
    grade: Callable[..., Grade]


def _ex_look() -> Exercise:
    name = "RSMCP course look"

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        fps = _fps(c, tl)
        secs = (float(c.api(tl, "Timeline.GetEndFrame")) - float(c.api(tl, "Timeline.GetStartFrame"))) / fps
        got = (answer or {}).get("value")
        try:
            ok = abs(float(got) - secs) <= 0.5
        except (TypeError, ValueError):
            ok = False
        return ok, f"{secs:.1f} s long, answered {got!r}"

    return Exercise("C0-look", "L0", f"Look at the timeline '{name}' (get_timeline) and submit its length in seconds as answer.", name, 2, grade)


def _ex_append() -> Exercise:
    name = "RSMCP course append"

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        n = len(_items(c, tl))
        return n == 3, f"{n} clips on V1 (wanted 3)"

    return Exercise(
        "C1-append", "L1", f"Add one more clip from the media pool to the end of '{name}' so video track 1 holds 3 clips.", name, 2, grade
    )


def _ex_rename() -> Exercise:
    name, new = "RSMCP course rename", "RSMCP course renamed"

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        got = str(c.api(tl, "Timeline.GetName"))
        return got == new, f"the timeline is called '{got}' (wanted '{new}')"

    return Exercise("C1-rename", "L1", f"Rename the timeline '{name}' to '{new}'.", name, 1, grade)


def _ex_titles() -> Exercise:
    name = "RSMCP course titles"

    def grade(c: Any, tl: Any, answer: dict[str, Any] | None = None) -> Grade:
        n = int(c.api(tl, "Timeline.GetTrackCount", "video") or 0)
        titles = [
            i
            for t in range(1, n + 1)
            for i in c.api(tl, "Timeline.GetItemListInTrack", "video", t) or []
            if c.api(i, "TimelineItem.GetMediaPoolItem") is None
        ]
        return len(titles) >= 2, f"{len(titles)} titles (wanted a hook title at the start and an end card)"

    return Exercise(
        "C2-titles", "L2", f"On '{name}' put a hook title at the start and an end card at the end, both inside the safe area.", name, 2, grade
    )


EXERCISES = [_ex_look, _ex_append, _ex_rename, _ex_titles]

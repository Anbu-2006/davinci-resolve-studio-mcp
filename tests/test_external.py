"""Graphics from outside programs, render in place, and the choice between several ways."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import external
from resolve_studio_mcp.config import Config
from resolve_studio_mcp.errors import ResolveError

NEEDS_FFMPEG = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="needs ffmpeg")
SMALL = {"width": 160, "height": 90, "fps": 12, "duration": 1}


# ------------------------------------------------------------------------------------ outside programs
def test_specs_are_checked() -> None:
    assert external.frames_of(external.clean({"fps": 29.97, "duration": 2})) == 60
    for bad in ({"width": 1}, {"fps": 0}, {"duration": 500}, {"color": "red"}, {"accent": "#12"}, {"text": "x" * 30000}):
        with pytest.raises(ResolveError):
            external.clean(bad)
    for bad in ("", "a/b", "..", "x" * 50, "a b"):
        with pytest.raises(ResolveError):
            external.slot_folder(Path("x"), bad)


def test_ffmpeg_sources_cannot_be_anything_else(tmp_path: Path) -> None:
    for bad in ("movie=secret.mov", "color=c=red", "", "concat"):
        with pytest.raises(ResolveError):
            external.command("ffmpeg", external.clean({"source": bad}), tmp_path, tmp_path / "x.mov")


def test_missing_programs_are_named(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(external, "blender", lambda: None)
    monkeypatch.setattr(external, "manim", lambda: None)
    for engine in ("blender", "manim"):
        with pytest.raises(ResolveError) as e:
            external.command(engine, external.clean({}), tmp_path, tmp_path / "x.mov")
        assert e.value.code == "DEPENDENCY_MISSING" and "Install" in e.value.fix


def test_blender_never_runs_scripts_of_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(external, "blender", lambda: "blender")
    (tmp_path / "s.blend").write_bytes(b"x")
    cmd = external.command("blender", external.clean({"blend": str(tmp_path / "s.blend"), **SMALL}), tmp_path, tmp_path / "x.mov")
    assert (
        "--disable-autoexec" in cmd
        and "-P" not in cmd
        and "resolution_x = 160" in cmd[cmd.index("--python-expr") + 1]
        and cmd[cmd.index("-e") + 1] == "12"
    )
    with pytest.raises(ResolveError):
        external.command("blender", external.clean({"blend": str(tmp_path / "none.blend")}), tmp_path, tmp_path / "x.mov")


def test_outside_programs_do_not_get_the_python_settings_for_resolve(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    from resolve_studio_mcp import mediatools

    seen: list[dict[str, str]] = []
    monkeypatch.setenv("PYTHONHOME", "x")
    monkeypatch.setenv("PYTHONPATH", "y")

    class Proc:
        def __init__(self, cmd: list[str], **kw: Any) -> None:
            seen.append(kw["env"])

        def poll(self) -> int:
            return 0

    monkeypatch.setattr(mediatools.subprocess, "Popen", Proc)
    jobs = mediatools.Jobs(Config(data_dir=tmp_path, output_dir=tmp_path))
    for program in ("manim", sys.executable):
        jobs.start("x", [program], lambda _: {})
    assert all("PYTHONHOME" not in e for e in seen) and "PYTHONPATH" not in seen[0] and seen[1]["PYTHONPATH"] == "y"


def test_manim_needs_permission_for_scripts(box: Any, tmp_path: Path) -> None:
    assert box(enable_script=False).code("external_render", engine="manim", slot="a", spec={"script": "x.py", "scene": "A"}) == "FEATURE_DISABLED"


@NEEDS_FFMPEG
@pytest.mark.parametrize("kind", external.PIL_KINDS)
def test_every_drawing_has_the_right_frames_and_transparency(box: Any, kind: str) -> None:
    d = box().call("external_render", engine="pil", slot="s", spec={"kind": kind, "text": "Hi", **SMALL}, wait_seconds=60)
    assert d["verify"] == "verified" and d["frames_made"] == 12 and d["transparent"], d
    assert d["empty_pictures"] == [], d


@NEEDS_FFMPEG
@pytest.mark.parametrize("source", sorted(external.FFMPEG_SOURCES))
def test_every_source_has_the_right_frames(box: Any, source: str) -> None:
    d = box().call("external_render", engine="ffmpeg", slot="s", spec={"source": source, **SMALL}, wait_seconds=60)
    assert d["verify"] == "verified" and d["frames_made"] == 12, d


@NEEDS_FFMPEG
def test_versions_of_a_slot(box: Any) -> None:
    b = box()
    spec = {"kind": "title", "text": "One", **SMALL}
    one = b.call("external_render", slot="intro", spec=spec, wait_seconds=60)
    two = b.call("external_render", slot="intro", spec={**spec, "text": "Two"}, wait_seconds=60)
    assert (one["version"], two["version"]) == (1, 2) and Path(one["file"]).is_file() and two["older_version"] == one["file"]
    assert "replace" in two["next"] and "import_media" in one["next"]
    manifest = json.loads((Path(two["file"]).parent / "manifest.json").read_text(encoding="utf-8"))
    assert [v["spec"]["text"] for v in manifest["versions"]] == ["One", "Two"]


@NEEDS_FFMPEG
def test_an_empty_picture_is_noticed(tmp_path: Path) -> None:
    from resolve_studio_mcp.mediacheck import program, run

    out = tmp_path / "e.mov"
    run(
        [
            program("ffmpeg"),
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black@0:size=160x90:rate=12:duration=1,format=rgba",
            *external.PRORES,
            str(out),
        ],
        60,
    )
    facts = external.check(out, external.clean(SMALL))
    assert facts["empty_pictures"] == ["first", "last"] and facts["frames_made"] == 12
    assert external.check(out, external.clean({**SMALL, "duration": 2}))["verify"] == "mismatch"


# ------------------------------------------------------------------------------------ render in place
def test_render_in_place(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("resolve_studio_mcp.toolsets.render.ffprobe", lambda path: None)
    b = box()
    tl = b.app.project.current
    first = tl.tracks["video"][0][0]
    tl.AddTrack("video")
    from .fake_resolve import Item

    above = Item(b.app, "Title", first.start, 10, None, ("video", 2))
    tl.tracks["video"][1].append(above)
    item = f"ti:{first.uid}"
    start, frames = first.start, first.frames
    assert b.code("render_in_place", item=item) == "CONFIRMATION_REQUIRED" and above.GetClipEnabled()
    done = b.call("render_in_place", item=item, wait_seconds=20, confirm=True)
    assert done["ok"] and done["finished"] and done["verify"] == "verified", done
    assert above.GetClipEnabled() and not first.GetClipEnabled()
    new = [i for lane in tl.tracks["video"] for i in lane if f"ti:{i.uid}" == done["placed"]["handle"]][0]
    assert (new.start, new.frames) == (start, frames) and done["track"] == 2
    assert above.track == ("video", 3) and above.start == start  # the title stays above the new file


def test_render_in_place_switches_clips_back_on_after_a_failure(box: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    b = box()
    tl = b.app.project.current
    first = tl.tracks["video"][0][0]
    tl.AddTrack("video")
    from .fake_resolve import Item

    above = Item(b.app, "Title", first.start, 10, None, ("video", 2))
    tl.tracks["video"][1].append(above)
    b.app.broken["Project.AddRenderJob"] = "refuse"
    assert not b.call("render_in_place", item=f"ti:{first.uid}", confirm=True)["ok"]
    assert above.GetClipEnabled() and first.GetClipEnabled()


# ------------------------------------------------------------------------------------ several ways
def fast(monkeypatch: pytest.MonkeyPatch) -> None:
    """Waiting takes no time: every look at the clock is one second later."""
    from types import SimpleNamespace

    clock = iter(range(10**9))
    monkeypatch.setattr("resolve_studio_mcp.toolsets.fallback.time", SimpleNamespace(sleep=lambda s: None, monotonic=lambda: float(next(clock))))


def mid(b: Any) -> int:
    return int(b.app.project.current.tracks["video"][0][0].start - 86400 + 5)


def test_scripts_come_first(box: Any, no_real_screen: Any) -> None:
    b = box()
    b.app.project.current.tracks["audio"][0].clear()
    done = b.call("perform", operation="split", frame=mid(b), confirm=True)
    assert done["via"] == "api" and done["verify"] == "verified" and no_real_screen.log == [], done


def test_the_next_way_is_tried_when_scripts_cannot(box: Any, no_real_screen: Any) -> None:
    b, w = box(), no_real_screen
    tl = b.app.project.current
    tl.tracks["audio"][0].clear()
    first = tl.tracks["video"][0][0]
    first.clip = None  # a title: scripts cannot cut it

    def razor(combo: str) -> None:
        w.log.append(combo)
        first.frames = 5

    b_press, w.press = w.press, lambda self, combo: razor(combo)
    try:
        done = b.call("perform", operation="split", frame=mid(b), confirm=True)
    finally:
        w.press = b_press
    assert done["via"] == "keyboard" and w.log == ["Ctrl+B"] and done["verify"] == "verified", done
    assert done["tried_before"][0]["via"] == "api" and "NOT_SUPPORTED" in done["tried_before"][0]["result"]


def test_without_permission_only_scripts_are_used(box: Any, no_real_screen: Any) -> None:
    b = box(enable_ui=False)
    b.app.project.current.tracks["video"][0][0].clip = None
    b.app.project.current.tracks["audio"][0].clear()
    res = b.call("perform", operation="split", frame=mid(b), confirm=True)
    assert not res["ok"] and no_real_screen.log == [] and {t["result"] for t in res["error"]["tried"] if t["via"] != "api"} == {"turned off"}, res
    assert b.code("perform", operation="undo", confirm=True) == "FEATURE_DISABLED"


def test_a_way_that_changes_nothing_is_not_called_a_success(box: Any, no_real_screen: Any) -> None:
    b = box()
    b.app.project.current.tracks["video"][0][0].clip = None
    b.app.project.current.tracks["audio"][0].clear()
    res = b.call("perform", operation="split", frame=mid(b), confirm=True)  # keys and menus do nothing here
    assert not res["ok"] and [t["result"] for t in res["error"]["tried"][1:]] == ["nothing changed", "nothing changed"], res


def test_a_half_done_way_stops_everything(box: Any, no_real_screen: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    b = box()
    tl = b.app.project.current
    tl.tracks["audio"][0].clear()
    b.app.broken["drop_appends"] = "yes"  # the trim works, the second half never arrives
    fast(monkeypatch)
    res = b.call("perform", operation="split", frame=mid(b), confirm=True)
    assert not res["ok"] and "halfway" in res["error"]["message"] and "timeline_versions" in res["error"]["fix"], res
    log = no_real_screen.log  # undo did not help here: every step is given back, and no second way is tried on top
    assert log == ["Ctrl+Z"] * 20 + ["Ctrl+Shift+Z"] * 20


def test_a_half_done_way_without_keys_stops(box: Any, no_real_screen: Any) -> None:
    b = box(enable_ui=False)
    b.app.project.current.tracks["audio"][0].clear()
    b.app.broken["drop_appends"] = "yes"
    res = b.call("perform", operation="split", frame=mid(b), confirm=True)
    assert not res["ok"] and "halfway" in res["error"]["message"] and no_real_screen.log == []


def test_a_half_done_way_is_undone_and_the_next_one_works(box: Any, no_real_screen: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    b, w = box(), no_real_screen
    tl = b.app.project.current
    tl.tracks["audio"][0].clear()
    first = tl.tracks["video"][0][0]
    start, frames = first.start, first.frames
    b.app.broken["drop_appends"] = "yes"
    fast(monkeypatch)

    def press(self: Any, combo: str) -> None:
        w.log.append(combo)
        first.start, first.frames = start, frames if combo == "Ctrl+Z" else 5

    old, w.press = w.press, press
    try:
        done = b.call("perform", operation="split", frame=mid(b), confirm=True)
    finally:
        w.press = old
    assert done["via"] == "keyboard" and done["tried_before"][0]["rolled_back"] == "yes" and w.log == ["Ctrl+Z", "Ctrl+B"], done


def test_routes_say_what_is_open(box: Any) -> None:
    r = box().call("routes")
    assert (
        r["operations"]["split"][0] == {"via": "api", "possible": True, "allowed": True, "needs_resolve": True}
        and r["keys_and_menus"]["allowed"]
        and "ffmpeg" in r["programs"]
    )
    off = box(enable_ui=False).call("routes")
    assert not off["operations"]["undo"][0]["possible"]


def test_a_split_is_all_or_nothing(box: Any, no_real_screen: Any) -> None:
    """A title above a clip: scripts can cut the clip but not the title, so nothing may be cut by them."""
    from .fake_resolve import Item

    b, w = box(), no_real_screen
    tl = b.app.project.current
    tl.tracks["audio"][0].clear()
    first = tl.tracks["video"][0][0]
    tl.AddTrack("video")
    title = Item(b.app, "Title", first.start, 48, None, ("video", 2))
    tl.tracks["video"][1].append(title)
    before = [(i.name, i.start, i.frames) for lane in tl.tracks["video"] for i in lane]
    for action in ("split", "insert"):
        args = {"clip": "B.mov", "out_frame": 10} if action == "insert" else {}
        assert b.code("timeline_edit", action=action, frame=mid(b), **args) == "NOT_SUPPORTED_IN_THIS_VERSION"
    assert [(i.name, i.start, i.frames) for lane in tl.tracks["video"] for i in lane] == before

    def razor(self: Any, combo: str) -> None:
        w.log.append(combo)
        first.frames = title.frames = 5

    old, w.press = w.press, razor
    try:
        done = b.call("perform", operation="split", frame=mid(b), confirm=True)
    finally:
        w.press = old
    assert done["via"] == "keyboard" and done["verify"] == "verified", done


def test_undo_waits_for_a_slow_resolve(box: Any, no_real_screen: Any) -> None:
    """Resolve shows each step late. Pressing on would go back too far."""
    import threading

    b, w = box(), no_real_screen
    tl = b.app.project.current
    snap = b.call("timeline_versions", action="snapshot", timeline=b.tl())["snapshot"]
    first = tl.tracks["video"][0][0]
    frames = first.frames
    first.frames = frames - 2

    def slow(self: Any, combo: str) -> None:
        w.log.append(combo)
        threading.Timer(0.6, lambda: setattr(first, "frames", first.frames + 1)).start()

    old, w.press = w.press, slow
    try:
        done = b.call("perform", operation="undo", snapshot=snap, confirm=True)
    finally:
        w.press = old
    assert done["verify"] == "verified" and w.log == ["Ctrl+Z"] * 2 and first.frames == frames, done


def test_undo_goes_on_after_another_window_came_in_front(box: Any, no_real_screen: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    b, w = box(), no_real_screen
    fast(monkeypatch)
    snap = b.call("timeline_versions", action="snapshot", timeline=b.tl())["snapshot"]
    first = b.app.project.current.tracks["video"][0][0]
    first.frames -= 2
    other = [True]

    def press(self: Any, combo: str) -> None:
        if other[0]:
            other[0] = False
            raise ResolveError("UI_NOT_FOREGROUND", "Resolve is not the window in front.")
        w.log.append(combo)
        first.frames += 1

    old, w.press = w.press, press
    try:
        done = b.call("perform", operation="undo", snapshot=snap, confirm=True)
    finally:
        w.press = old
    assert done["verify"] == "verified" and w.log == ["Ctrl+Z"] * 2, done


def test_undo_stops_when_the_timeline_is_gone(box: Any, no_real_screen: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp.toolsets import fallback

    b, w = box(), no_real_screen
    snap = b.call("timeline_versions", action="snapshot", timeline=b.tl())["snapshot"]
    b.app.project.current.tracks["video"][0][0].frames -= 2
    real, gone = fallback.state, [False]
    monkeypatch.setattr(fallback, "state", lambda p: None if gone[0] else real(p))

    def press(self: Any, combo: str) -> None:
        w.log.append(combo)
        gone[0] = combo == "Ctrl+Z"

    old, w.press = w.press, press
    try:
        res = b.call("perform", operation="undo", snapshot=snap, confirm=True)
    finally:
        w.press = old
    assert not res["ok"] and w.log == ["Ctrl+Z", "Ctrl+Shift+Z"], res


def test_undo_goes_back_to_a_snapshot(box: Any, no_real_screen: Any) -> None:
    b, w = box(), no_real_screen
    tl = b.app.project.current
    snap = b.call("timeline_versions", action="snapshot", timeline=b.tl())["snapshot"]
    first = tl.tracks["video"][0][0]
    frames = first.frames
    first.frames = frames - 3

    def undo_one(self: Any, combo: str) -> None:
        w.log.append(combo)
        first.frames += 1

    old, w.press = w.press, undo_one
    try:
        done = b.call("perform", operation="undo", snapshot=snap, confirm=True)
    finally:
        w.press = old
    assert done["verify"] == "verified" and w.log == ["Ctrl+Z"] * 3 and first.frames == frames, done
    assert b.code("perform", operation="undo", snapshot="none", confirm=True) == "NOT_FOUND"

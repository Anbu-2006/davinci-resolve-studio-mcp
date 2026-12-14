"""Phase 6: the planner at any depth, the per-beat template, budgets counted on the timeline, pacing bands, the quality gate and
"done" only with evidence. Generated media only (R33): the walkthrough set stands in for the user's footage (change order 1)."""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import editfile, footage, planner, testmedia

from .test_critique import bad_timeline
from .test_guards import LOOPING_TAMIL

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


@pytest.fixture(scope="module")
def report(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    d = tmp_path_factory.mktemp("plan")
    testmedia.make("walkthrough", d / "media", short=True)
    files = [str(p) for p in sorted((d / "media").iterdir()) if p.suffix.lower() in footage.VIDEO + footage.AUDIO]
    out = d / "work" / "footage_reports" / "walk"
    footage.understand(
        {
            "files": files,
            "source_dir": str(d / "media"),
            "out_dir": str(out),
            "cache_dir": str(d / "data" / "footage_cache"),
            "ffmpeg": shutil.which("ffmpeg"),
            "ffprobe": shutil.which("ffprobe"),
        }
    )
    return {"work": d / "work", "data": d / "data", "json": json.loads((out / "footage.json").read_text(encoding="utf-8"))}


def beat(**change: Any) -> dict[str, Any]:
    b = {"id": "b1", "shots": [{"clip": "c1", "dur_s": 1.5}], "cut": "hard", "text": {"copy": "Day 1", "style": "bold", "position": "upper_third"},
         "motion": "recipe:n", "sfx": "whoosh", "music": "duck", "grade": "match", "captions": "on"}  # fmt: skip
    b.update(change)
    return {k: v for k, v in b.items() if v is not None}


def test_a_complete_beat_passes_and_each_missing_field_is_named() -> None:
    assert planner.check_beats([beat()]) == []
    for field in planner.FIELDS:
        probs = planner.check_beats([beat(**{field: None})])
        assert probs and probs[0]["where"] == f"beats[0] (b1).{field}", field
    assert planner.check_beats([beat(sfx="none")])[0]["message"].endswith("without a reason.")
    assert planner.check_beats([beat(sfx="none: a quiet moment")]) == []
    assert "cannot be none" in planner.check_beats([beat(cut="none: x y z")])[0]["message"]
    assert "safe area" in planner.check_beats([beat(text={"copy": "x", "style": "b", "position": "bottom"})])[0]["message"]
    assert planner.check_beats([beat(murch={"gave_up": "3d_space"})])[0]["where"].endswith(".murch")
    assert planner.check_beats([]) and planner.check_beats([beat(cut="smash")])


def test_budgets_grow_with_depth_and_need_reasons() -> None:
    sizes = [len(planner.budget(d)) for d in planner.DEPTHS]
    assert sizes == sorted(sizes) and sizes[0] < sizes[-1]
    rows = {r["feature"]: r for r in planner.budget_rows("standard", {"captions": 1, "titles": 1, "loudness_pass": 1, "motion_events": 1})}
    assert not rows["motion_events"]["ok"] and not rows["music_ducking"]["ok"]  # short, and not countable without a reason
    rows = {
        r["feature"]: r for r in planner.budget_rows("standard", {"motion_events": 1}, {"motion_events": "a calm interview: one push-in is enough"})
    }
    assert rows["motion_events"]["ok"] and rows["motion_events"]["reason"]


def test_a_too_slow_timeline_fails_the_pacing_band() -> None:
    from resolve_studio_mcp import critique

    slow = critique.pacing([], 20.0)
    g = planner.pacing_gate(slow, "shortform", None, False)
    assert not g["pass"] and "outside" in g["why"] and "static hold" in g["why"] and g["band_from"].endswith("(proposal)")
    quick = critique.pacing([1.5, 3.0, 4.5, 6.0, 7.5, 9.0, 10.5, 12.0], 14.0)
    assert planner.pacing_gate(quick, "shortform", None, False)["pass"]
    ref = planner.pacing_gate(quick, "shortform", {"cuts_per_minute": 10}, False)
    assert not ref["pass"] and ref["band"] == [8.5, 11.5]  # the reference wins, +-15 %


@needs_ffmpeg
@pytest.mark.parametrize("depth", planner.DEPTHS)
def test_plan_edit_makes_a_plan_and_an_edit_file_at_every_depth(box: Any, report: dict[str, Any], depth: str) -> None:
    b = box()
    b.rt.config.work_root = report["work"]
    b.rt.config.data_dir = report["data"]
    out = b.call("plan_edit", footage="walk", goal="A tour of the house in 15 seconds", depth=depth, target_seconds=15, name=f"walk_{depth}")
    assert out["ok"] and len(out["_images"]) == 1, out  # the storyboard
    spec = editfile.parse((report["work"] / "edits" / f"walk_{depth}.yaml").read_text(encoding="utf-8"))
    _, problems = editfile.validate(spec)
    assert [p for p in problems if p.level == "error"] == [] and planner.check_beats(spec["beats"]) == []
    assert (
        len(spec["beats"]) == min(planner.BEATS_BY_DEPTH[depth], len([x for x in spec["clips"] if x["id"] != "bed"]))
        and spec["timeline"]["height"] == 1920
    )
    md = (report["work"] / "edits" / f"walk_{depth}_EDIT_PLAN.md").read_text(encoding="utf-8")
    assert "## Every effect and why" in md and "how it is checked" in md
    assert set(out["features"]) == set(planner.DEPTH_FEATURES[depth])
    if depth in ("pro", "agency"):
        assert "speed_ramp" in out["hand_steps"]


def test_storyboard_uses_only_generated_jpegs_from_its_cache(tmp_path: Path) -> None:
    from PIL import Image

    cache = tmp_path / "cache"
    frames = cache / "keyframes"
    frames.mkdir(parents=True)
    approved = frames / "RSMCP_clip_s000.jpg"
    Image.new("RGB", (30, 20), "green").save(approved)
    other = tmp_path / "other"
    other.mkdir()
    out = tmp_path / "board.jpg"
    plan = {"spec": {"clips": [{"id": "c1", "media": "clip1", "src": "0s-1s"}]}, "beats": [beat(role="hook", at_s=0)]}
    shot = {"start_s": 0, "end_s": 1, "keyframes": [str(other / approved.name)]}
    report = {"files": [{"clip_id": "clip1", "shots": [shot]}]}
    assert planner.storyboard(plan, report, out, cache) is None and not out.exists()
    shot["keyframes"] = [str(approved)]
    assert planner.storyboard(plan, report, out, cache) == out and out.is_file()


def test_every_plan_route_is_a_real_tool(specs: dict[str, Any]) -> None:
    for f, line in planner.FEATURE_LINES.items():
        assert line["route"] in specs or line["route"].startswith("a hand step"), f


def test_the_gate_catches_the_bad_timeline_and_never_says_done_without_evidence(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    b = box()
    bad_timeline(b, tmp_path, monkeypatch)
    srt = tmp_path / "RSMCP_captions_ta_loops.srt"
    srt.write_text(LOOPING_TAMIL, encoding="utf-8")
    out = b.call("quality_gate", timeline=b.tl(), depth="standard", target_seconds=40, captions_file=str(srt), language="ta")
    g = {r["gate"]: r for r in out["gates"]}
    assert out["done"] is False and out["answer"] == "not done" and len(out["_images"]) == 1
    assert g["format"]["pass"] is False and g["length"]["pass"] is False and g["captions"]["pass"] is False  # the three problems
    assert "machine captions: the person proofreads them before they count" in g["captions"]["evidence"]  # every language
    assert g["feature budget"]["pass"] is False and g["pacing band"]["pass"] is False
    assert "loudness readout" in " ".join(out["not_done_because"])  # no render: no evidence pack
    assert all(r["evidence_id"].startswith("E") for r in out["gates"])


def test_a_timeline_short_of_its_budget_is_refused_until_explained(box: Any) -> None:
    b = box()
    out = b.call("quality_gate", timeline=b.tl(), depth="quick", video_type="other")
    rows = {r["feature"]: r for r in out["budget"]}
    assert not rows["captions"]["ok"] and {r["gate"]: r for r in out["gates"]}["feature budget"]["pass"] is False
    why = {
        "captions": "a silent mood film: no words to caption",
        "loudness_pass": "checked on the render in the next step",
        "titles": "the pictures carry it: no text on purpose",
    }
    again = b.call("quality_gate", timeline=b.tl(), depth="quick", video_type="other", reasons=why)
    assert {r["gate"]: r for r in again["gates"]}["feature budget"]["pass"] is True and again["done"] is False


@needs_ffmpeg
def test_a_plan_with_a_missing_beat_field_fails_the_gate(box: Any, report: dict[str, Any]) -> None:
    b = box()
    b.rt.config.work_root = report["work"]
    b.call("plan_edit", footage="walk", goal="A tour of the house", depth="standard", target_seconds=12, name="gate")
    f = report["work"] / "edits" / "gate.yaml"
    spec = editfile.parse(f.read_text(encoding="utf-8"))
    broken = copy.deepcopy(spec)
    broken["beats"][1].pop("sfx")
    (report["work"] / "edits" / "gate_broken.yaml").write_text(editfile.dump(broken), encoding="utf-8")
    out = b.call("quality_gate", timeline=b.tl(), depth="standard", edit_file="work:edits/gate_broken.yaml")
    g = {r["gate"]: r for r in out["gates"]}
    assert g["beat template"]["pass"] is False and ".sfx" in g["beat template"]["evidence"][0]
    assert g["plan implemented"]["pass"] is False  # this timeline was not made from the file


def test_every_platform_fact_has_a_source_and_a_date() -> None:
    specs = planner.data("platform_specs.yaml")
    for group in ("safe_areas", "facts"):
        for key, row in specs[group].items():
            assert row.get("verified_on") and ("source_url" in row) and (row.get("source") or row.get("note")), f"{group}.{key}"
            assert (
                row["source_url"]
                or "house rule" in str(row.get("source", "")) + str(row.get("note", ""))
                or "user's list" in str(row.get("source", ""))
            ), key
    assert planner.stale_specs("2026-12-08") == []
    assert len(planner.stale_specs("2027-06-01")) == sum(len(specs[g]) for g in ("safe_areas", "facts"))  # older than 90 days: flagged
    assert specs["facts"]["shorts_max_seconds"]["value"] == 180  # not the 60 s some skill packs still say


def test_playbooks_are_complete_and_agree_with_the_pacing_bands(box: Any) -> None:
    books = planner.playbooks()
    assert {"interior_walkthrough", "shortform", "talking_head", "music_video", "ad", "tutorial", "longform", "cinematic", "motion_graphics"} <= set(
        books
    )
    bands = planner.data("playbooks/pacing.yaml")["genres"]
    for pid, p in books.items():
        assert p["status"] == "proposal" and p["example"] and p["pitfalls"], pid
        for b in p["beats"]:
            assert all(b.get(f) for f in planner.FIELDS), (pid, b["id"])  # the per-beat template, every field
        lo, hi = p["targets"]["cuts_per_minute"]
        glo, ghi = bands[p["video_type"]]["cuts_per_minute"]
        assert glo <= lo <= hi <= ghi, pid  # inside its genre band
    page = box().call("learn", topic="playbook-interior-walkthrough")["markdown"]
    assert "## Beat template" in page and "J-cuts" in page and "end card 1.5-2.5 s" in page


def test_the_training_index_holds_links_only(box: Any) -> None:
    idx = planner.training_index()
    assert idx["page"].startswith("https://www.blackmagicdesign.com/") and len(idx["books"]) >= 5
    raw = (Path(planner.__file__).parent / "data" / "training_index.yaml").read_text(encoding="utf-8")
    assert ".pdf" not in raw.lower() and len(raw) < 4000  # never the books themselves
    out = box().call("learn", topic="training")
    assert out["page"] == idx["page"] and "yourself" in out["note"]

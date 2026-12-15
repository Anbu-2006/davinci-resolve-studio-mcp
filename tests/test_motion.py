"""Keys with easing, node graphs from a description, and the ready animations, on the stand-in."""

from __future__ import annotations

from typing import Any

import pytest

from resolve_studio_mcp import ease, fusiongraph, motion

from .test_sessions import one, work


def title(box: Any, **kw: Any) -> tuple[Any, dict[str, Any], Any, str]:
    """(box, session, Fusion composition, its handle) of a new title."""
    b = box()
    s = work(b)
    out = one(b, "place_title", s, **{"text": "HELLO", "track": "new", "start": "10", "duration_frames": 72, "style": {"Size": 0.1}, **kw})
    return b, s, b.app.project.current.tracks["video"][-1][0].comps["Composition 1"], out["comp"]


# ------------------------------------------------------------------------------------ keys
def test_keys_with_easing(box: Any) -> None:
    b, s, comp, fc = title(box)
    comp.CurrentTime = 33.0  # Fusion leaves a key here
    out = one(b, "set_keys", s, comp=fc, tool_name="Template", input_id="Size", keys=[[0, 0, "out_back(0.08)"], [12, 0.1]])
    sp = comp.FindTool("Template").links["Size"]
    assert out["verification"] == "verified" and sorted(sp.keys) == [0.0, 12.0] and out["handles"] == "verified"
    assert out["pieces"][""][0]["ease"] == "overshoot" and out["pieces"][""][0]["overshoot_percent"] == pytest.approx(8, abs=0.5)
    assert out["picture"]["status"] == "verified" and out["undo"]["keys_before"] == {}
    out = one(b, "set_keys", s, comp=fc, tool_name="Template", input_id="Size", keys=[[40, 0.2, "linear"], [50, 0.1]], replace=False)
    assert sorted(sp.keys) == [0.0, 12.0, 40.0, 50.0] and len(out["undo"]["keys_before"][""]) == 2
    assert "overshoot" in {p["ease"] for p in out["pieces"][""]}  # the old handles stay
    one(b, "set_keys", s, comp=fc, tool_name="Template", input_id="Size", keys=[[0, 0.3]])
    assert sorted(sp.keys) == [0.0]


def test_keys_of_a_point(box: Any) -> None:
    b, s, comp, fc = title(box)
    out = one(b, "set_keys", s, comp=fc, tool_name="Template", input_id="Center", keys=[[0, [0.5, -0.2], "cubic_out"], [10, [0.5, 0.5]]])
    path = comp.FindTool("Template").links["Center"]
    assert out["verification"] == "verified" and path.ID == "XYPath" and sorted(path.links["Y"].keys) == [0.0, 10.0]
    assert comp.FindTool("Template").GetInput("Center", 10)[2] == 0.5 and out["pieces"]["Y"][0]["ease"] == "ease_out"


def test_dropped_handles_are_written_again(box: Any) -> None:
    b, s, comp, fc = title(box)
    comp.deaf = True  # the Spline editor has locked the curve
    out = one(b, "set_keys", s, comp=fc, tool_name="Template", input_id="Size", keys=[[0, 0, "cubic_out"], [12, 0.1]])
    assert out["verification"] == "verified" and "second try" in " ".join(out["warnings"]) and not comp.locked
    log = (b.config.data_dir / "logs" / "audit.jsonl").read_text(encoding="utf-8")
    assert "spline-handles-dropped" in log


@pytest.mark.parametrize(
    "bad",
    [
        {"input_id": "Misspelled"},
        {"tool_name": "Nobody"},
        {"keys": []},
        {"keys": [[0, 0, "out_bak"], [5, 1]]},
        {"keys": [[0, [0, 1]], [5, 1]]},
        {"keys": [[0, 0], [0, 1]]},
    ],
)
def test_wrong_keys_change_nothing(box: Any, bad: dict[str, Any]) -> None:
    b, s, comp, fc = title(box)
    n = len(comp.tools)
    out = one(b, "set_keys", s, **{"comp": fc, "tool_name": "Template", "input_id": "Size", "keys": [[0, 0], [5, 1]], **bad})
    assert out["error"]["code"] in ("BAD_ARGUMENTS", "NOT_FOUND") and len(comp.tools) == n


def test_keys_never_replace_a_modifier(box: Any) -> None:
    b, s, comp, fc = title(box)
    assert one(
        b, "add_modifier", s, comp=fc, tool_name="Template", input_id="StyledText", modifier="Follower", settings={"Delay": 2, "Text": "HELLO"}
    )["ok"]
    assert "driven by" in one(b, "set_keys", s, comp=fc, tool_name="Template", input_id="StyledText", keys=[[0, 1], [2, 3]])["error"]["message"]


# ------------------------------------------------------------------------------------ graphs
GRAPH: dict[str, Any] = {
    "nodes": [
        {"name": "glow_BG", "type": "Background", "inputs": {"TopLeftAlpha": 0.4, "TopLeftRed": 1}},
        {"name": "top_MRG", "type": "Merge"},
        {"name": "cam_XF", "type": "Transform", "inputs": {"Angle": 5}},
    ],
    "connections": [
        {"from": "glow_BG", "to": "top_MRG", "input": "Background"},
        {"from": "Template", "to": "top_MRG", "input": "Foreground"},
        {"from": "top_MRG", "to": "cam_XF", "input": "Input"},
    ],
    "keys": [{"node": "cam_XF", "input": "Size", "keys": [[0, 1.2, "cubic_out"], [10, 1]]}],
    "output": "cam_XF",
}


def test_a_graph_in_one_call(box: Any) -> None:
    b, s, comp, fc = title(box)
    out = one(b, "fusion_build", s, comp=fc, spec=GRAPH)
    assert out["verification"] == "verified" and {"glow_BG", "top_MRG", "cam_XF"} <= set(out["added"]) and out["picture"]["status"] == "verified"
    assert comp.FindTool("MediaOut1").links["Input"].Name == "cam_XF" and comp.FindTool("top_MRG").links["Foreground"].Name == "Template"
    assert len({t.pos for t in comp.tools if t.Name in ("glow_BG", "top_MRG", "cam_XF")}) == 3  # each has its own place
    assert len(comp.history) >= 1
    n = len(comp.tools)
    comp.DoAction("Comp_Undo", {})
    assert len(comp.tools) == n - 4  # one step back takes the whole graph


def test_the_dry_run_shows_everything(box: Any) -> None:
    b = box()
    made = b.call("place_title", text="A", track="new", start="10", duration_frames=72)
    plan = b.envelope("fusion_build", comp=made["comp"], spec=GRAPH, timeline=b.tl())["result"]["plan"]
    assert (
        plan["new_nodes"] == 3
        and "AddTool Merge named top_MRG" in plan["steps"]
        and "BezierSpline" in plan["setting"]
        and 'SourceOp = "Template"' in plan["setting"]
    )
    assert len(b.app.project.current.tracks["video"][-1][0].comps["Composition 1"].tools) == 2


@pytest.mark.parametrize(
    "change",
    [
        {"nodes": [{"name": "a b", "type": "Blur"}]},
        {"nodes": [{"name": "TEMPLATE", "type": "Blur"}]},
        {"nodes": [{"name": "x", "type": "RunCommand"}]},
        {"nodes": [{"name": "x", "type": "Saver"}]},
        {"nodes": [{"name": "x"}]},
        {"nodes": [{"name": "x", "type": "Blur", "color": 1}]},
        {"connections": [{"from": "Nobody", "to": "Template", "input": "Input"}]},
        {"connections": [{"from": "Template", "to": "Template", "input": "Input"}]},
        {"keys": [{"node": "Template", "input": "Size", "keys": [[0, 1, "wobble"], [1, 2]]}]},
        {"modifiers": [{"node": "Nobody", "input": "Size", "type": "Shake"}]},
        {"output": "Nobody"},
        {"remove": ["Nobody"]},
        {"tools": []},
        {
            "nodes": [{"name": "a1", "type": "Blur"}, {"name": "a2", "type": "Blur"}],
            "connections": [{"from": "a1", "to": "a2", "input": "Input"}, {"from": "a2", "to": "a1", "input": "Input"}],
        },
        {"nodes": [{"name": "Template", "inputs": {"Size": {"expr": "os.execute('x')"}}}]},
    ],
)
def test_wrong_graphs_change_nothing(box: Any, change: dict[str, Any]) -> None:
    b, s, comp, fc = title(box)
    b.config.enable_script = False
    before = [(t.Name, dict(t.links)) for t in comp.tools]
    out = one(b, "fusion_build", s, comp=fc, spec=change)
    assert not out["ok"] and out["error"]["code"] in ("BAD_ARGUMENTS", "NOT_FOUND", "FEATURE_DISABLED"), out
    assert [(t.Name, dict(t.links)) for t in comp.tools] == before


def test_what_does_not_read_back_is_taken_back(box: Any) -> None:
    b, s, comp, fc = title(box)
    n = len(comp.tools)
    out = one(b, "fusion_build", s, comp=fc, spec={"nodes": [{"name": "x", "type": "Blur", "inputs": {"Misspelled": 3}}], "output": "Template"})
    assert (
        out["error"]["code"] == "CALL_FAILED"
        and "Misspelled" in out["error"]["message"]
        and "taken back" in out["error"]["fix"]
        and len(comp.tools) == n
    )
    assert one(b, "set_keys", s, comp=fc, tool_name="Template", input_id="Size", keys=[[0, 0], [5, 0.1]])["ok"]  # the session goes on


def test_wrong_types_say_what_is_meant(box: Any, index: Any) -> None:
    if not index.available:
        pytest.skip("needs Resolve's own documentation")
    b, s, _, fc = title(box)
    err = one(b, "fusion_build", s, comp=fc, spec={"nodes": [{"name": "x", "type": "Backgroud"}]})["error"]
    assert "Did you mean Background" in err["message"]
    assert (
        fusiongraph.kind is not None and one(b, "fusion_build", s, comp=fc, spec={"nodes": [{"name": "x", "type": "Text+"}]})["ok"]
    )  # the shown name works, too
    out = one(b, "fusion_build", s, comp=fc, spec={"nodes": [{"name": "Template", "inputs": {"Siez": 0.2}}]})
    assert "Did you mean Size" in " ".join(out["warnings"]) and not out["ok"]


def test_update_writes_only_what_is_different(box: Any) -> None:
    b, s, comp, fc = title(box)
    one(b, "fusion_build", s, comp=fc, spec=GRAPH)
    out = one(b, "fusion_update", s, comp=fc, spec={"nodes": [{"name": "cam_XF", "inputs": {"Angle": 5}}], "keys": GRAPH["keys"]})
    assert out["ok"] and out["keys_already_right"] == 1 and not out["results"]["inputs"] and not out["added"]
    out = one(b, "fusion_update", s, comp=fc, spec={"nodes": [{"name": "cam_XF", "inputs": {"Angle": 9}}]})
    assert out["results"]["inputs"]["cam_XF"]["Angle"]["status"] == "verified" and comp.FindTool("cam_XF").vals["Angle"] == 9
    assert one(b, "fusion_update", s, comp=fc, spec={"remove": ["glow_BG"]})["error"]["code"] == "CONFIRMATION_REQUIRED"


def test_many_inputs_layout_and_copies(box: Any) -> None:
    b, s, comp, fc = title(box)
    one(b, "fusion_build", s, comp=fc, spec=GRAPH)
    assert (
        one(b, "bulk_set", s, comp=fc, values={"Template": {"Size": 0.2, "Red1": 0.5}, "cam_XF": {"Angle": {"expr": "time*2"}}})["verification"]
        == "verified"
    )
    assert comp.FindTool("cam_XF").expressions["Angle"] == "time*2"
    rows = {r["name"]: r for r in b.call("node_layout", comp=fc)["tools"]}
    assert (
        rows["top_MRG"]["from"] == {"Background": "glow_BG", "Foreground": "Template"}
        and rows["MediaOut1"]["column"] > rows["cam_XF"]["column"] > rows["top_MRG"]["column"]
    )
    assert (
        one(b, "add_modifier", s, comp=fc, tool_name="cam_XF", input_id="Center", modifier="Perturb Point", settings={"Strength": 0.2}, name="shaky")[
            "ok"
        ]
        and comp.FindTool("shaky").ID == "PerturbPoint"
    )
    assert one(b, "add_modifier", s, comp=fc, tool_name="Template", input_id="Angle", modifier="Expression", settings={"expr": "sin(time/10)"})["ok"]
    assert one(b, "add_modifier", s, comp=fc, tool_name="Template", input_id="Opacity1", modifier="BezierSpline")["verify"] == "verified"
    assert not one(b, "add_modifier", s, comp=fc, tool_name="Template", input_id="Misspelled", modifier="Shake")["ok"]


def test_export_copy_and_macro(box: Any) -> None:
    b, s, comp, fc = title(box)
    one(b, "fusion_build", s, comp=fc, spec=GRAPH)
    spec = b.call("fusion_export_spec", comp=fc)["spec"]
    assert {"cam_XF", "top_MRG", "glow_BG", "Template"} <= {n["name"] for n in spec["nodes"]} and spec["output"] == "cam_XF"
    key = next(k for k in spec["keys"] if k["node"] == "cam_XF")
    assert key["keys"][0][2] == pytest.approx(list(ease.CURVES["cubic_out"]), abs=1e-3)
    out = one(b, "duplicate_tool", s, comp=fc, tool_name="cam_XF", new_name="cam2_XF")
    assert (
        out["ok"] and comp.FindTool("cam2_XF").links["Input"].Name == "top_MRG" and sorted(comp.FindTool("cam2_XF").links["Size"].keys) == [0.0, 10.0]
    )
    made = b.call(
        "save_macro",
        comp=fc,
        name="Test One",
        publish=[{"tool": "Template", "input": "StyledText", "label": "Words"}],
        timeline=s["open_timeline"]["handle"],
    )
    from pathlib import Path

    text = Path(made["file"]).read_text(encoding="utf-8")
    assert (
        "MacroOperator" in text
        and "RH = {" in text
        and 'Name = "Words"' in text
        and "MediaOut" not in text
        and Path(made["file"]).name == "RSMCP Test One.setting"
    )
    assert b.code("save_macro", comp=fc, name="x", tools=["Nobody"], timeline=s["open_timeline"]["handle"]) == "NOT_FOUND"
    assert b.code("save_macro", comp=fc, name="x", install_as="Titles", timeline=s["open_timeline"]["handle"]) == "CONFIRMATION_REQUIRED"


# ------------------------------------------------------------------------------------ ready animations
EXTRA: dict[str, dict[str, Any]] = {
    "lower_third": {"text": "Ada", "role": "Maths"},
    "count_up": {"amount": 250, "text": "n1 km"},
    "whip": {"direction": "out"},
    "fly_in": {"direction": "left"},
    "mask_reveal": {"direction": "down"},
}


@pytest.mark.parametrize("preset", list(motion.PRESETS))
def test_every_animation(box: Any, preset: str) -> None:
    b, s, comp, fc = title(box)
    plan = b.call("animate", comp=fc, preset=preset, only_spec=True, timeline=s["open_timeline"]["handle"], **EXTRA.get(preset, {}))
    out = one(b, "animate", s, comp=fc, preset=preset, **EXTRA.get(preset, {}))
    assert out["ok"] and out["verification"] in ("verified", "unverifiable", "mismatch"), out
    built = {k: r["status"] for part in out["results"].values() for k, r in part.items() if isinstance(r, dict) and "status" in r}
    assert all(v in ("verified", "unverifiable") for v in built.values()), built
    assert out["spec"]["nodes"] == plan["spec"]["nodes"] if "spec" in plan else True
    # the same description, built again by hand, is the same thing
    assert all(set(k) <= {"node", "input", "keys"} for k in out["spec"]["keys"])


@pytest.mark.parametrize(
    ("preset", "frame"), [("pop", 0), ("fade_in", 0), ("slide_left", 2), ("fly_in", 1), ("camera_settle", 0), ("loop_pingpong", 24)]
)
def test_an_animation_is_visible(box: Any, preset: str, frame: int) -> None:
    b, s, _, fc = title(box, style={"Size": 0.25})
    out = one(b, "animate", s, comp=fc, preset=preset)
    assert out["picture"]["status"] == "verified" and out["verification"] == "verified"


def test_pop_goes_too_far_and_comes_back(box: Any) -> None:
    b, s, comp, fc = title(box, style={"Size": 0.2})
    out = one(b, "animate", s, comp=fc, preset="pop", duration=10, amount=0.15)
    t = comp.FindTool("Template")
    seen = [t.GetInput("Size", f / 4) for f in range(60)]
    assert max(seen) == pytest.approx(0.2 * 1.15, abs=0.002) and t.GetInput("Size", 10) == pytest.approx(0.2) and t.GetInput("Size", 0) == 0
    assert out["curves"]["Template.Size"][""][0]["ease"] == "overshoot"
    again = one(b, "animate", s, comp=fc, preset="pop", duration=8)  # snappier: the same keys are replaced
    assert again["ok"] and sorted(t.links["Size"].keys) == [0.0, 8.0] and t.GetInput("Size", 8) == pytest.approx(0.2)


def test_two_animations_after_each_other(box: Any) -> None:
    b, s, comp, fc = title(box)
    one(b, "animate", s, comp=fc, preset="fade_in")
    one(b, "animate", s, comp=fc, preset="slide_up")
    one(b, "animate", s, comp=fc, preset="slide_up")
    names = {t.Name for t in comp.tools}
    assert {"fade_MRG", "slide_XF", "slide_XF2"} <= names and comp.FindTool("slide_XF2").links["Input"].Name == "slide_XF"


def test_a_clip_without_composition_gets_one(box: Any) -> None:
    b = box()
    b.app.project.current.tracks["video"][0][0].comps.clear()
    out = b.call("animate", comp=b.item(), preset="punch_in", start=5)
    assert out["ok"] and out["comp"].endswith("Composition 1") and "punch_XF" in out["added"]


def test_animations_say_what_is_missing(box: Any) -> None:
    b, s, _, fc = title(box)
    assert one(b, "animate", s, comp=fc, preset="lower_third")["error"]["code"] == "BAD_ARGUMENTS"
    assert one(b, "animate", s, comp=fc, preset="pop", ease_name="wobbly")["error"]["code"] == "BAD_ARGUMENTS"
    assert one(b, "animate", s, comp=fc, preset="whip", direction="up")["error"]["code"] == "BAD_ARGUMENTS"
    assert one(b, "animate", s, comp=fc, preset="moonwalk")["error"]["code"] == "BAD_ARGUMENTS"
    assert one(b, "animate", s, comp=fc, preset="pop", tool_name="Nobody")["error"]["code"] == "NOT_FOUND"


def clip_comp(b: Any, handle: str) -> Any:
    clip = next(i for track in b.app.project.current.tracks["video"] for i in track if f"ti:{i.uid}" == handle)
    return next(iter(clip.comps.values()))


def test_planar_track_follows_a_flat_area(box: Any) -> None:
    """Live on 21.2.0.6: a pattern written by file, then SetReferenceTimeToNow and TrackToEnd, gave one key per frame (0.4.1, Phase 2)."""
    b = box()
    h = b.item()
    pattern = [[-0.15, 0.1], [0.15, 0.1], [0.15, -0.1], [-0.15, -0.1]]
    r = b.call("planar_track", item=h, pattern=pattern, reference_frame=10)
    comp = clip_comp(b, h)
    assert r["verify"] == "verified" and r["keys"] == r["expected"] == comp.length - 10 and r["frames"] == [10.0, comp.length - 1.0]
    assert r["pattern"] == pattern
    tracker = comp.FindTool(r["tool"])
    assert tracker.links["Background"] is not None and comp.FindTool("MediaOut1").links["Input"].ID != "Dimension.PlanarTracker"  # a branch
    assert b.call("planar_track", item=h, pattern=pattern, tool_name=r["tool"], direction="both")["keys"] == comp.length


def test_planar_track_never_presses_with_an_empty_curve(box: Any) -> None:
    """A track button pressed while the Track curve has no key crashes Resolve (forum t=240533): the tool stops before the press."""
    b = box()
    h = b.item()
    pattern = [[-0.1, 0.1], [0.1, 0.1], [0.1, -0.1]]
    name = b.call("planar_track", item=h, pattern=pattern)["tool"]
    comp = clip_comp(b, h)
    comp.FindTool(name).links["Track"].keys = {}  # as after pasting a broken tracker
    assert b.code("planar_track", item=h, pattern=pattern, tool_name=name) == "KNOWN_CRASH"
    assert b.code("planar_track", item=h, pattern=pattern[:2]) == "BAD_ARGUMENTS"
    assert b.code("planar_track", item=h, pattern=pattern, reference_frame=10_000) == "BAD_ARGUMENTS"


def test_shape_points_go_in_by_file(box: Any) -> None:
    """Fusion has no call that writes polyline points; the settings file does (mask, pattern, paint stroke)."""
    b = box()
    h = b.item()
    b.call("edit_fusion", op="add_tool", item=h, tool_id="PolylineMask", new_name="Mask")
    pts = [[-0.2, 0.1], [0.2, 0.1], [0.2, -0.1], [-0.2, -0.1]]
    r = b.call("edit_fusion", op="set_polyline", item=h, tool_name="Mask", points=pts)
    assert r["verify"] == "verified" and r["input"] == "Polyline" and r["points"] == pts
    assert b.code("edit_fusion", op="set_polyline", item=h, tool_name="Mask", points=[[0.1, 0.1]]) == "BAD_ARGUMENTS"
    assert b.code("edit_fusion", op="set_polyline", item=h, tool_name="Mask", points=[[9, 9], [0, 0]]) == "BAD_ARGUMENTS"


def test_settings_text_keeps_its_braces() -> None:
    from resolve_studio_mcp import polyline

    text = '{\n\tTools = ordered() {\n\t\tP = Dimension.PlanarTracker {\n\t\t\tInputs = {\n\t\t\t\t["Pattern.Polygon"] = Input {\n\t\t\t\t\tValue = Polyline {\n\t\t\t\t\t},\n\t\t\t\t},\n\t\t\t\tTrack = Input { SourceOp = "PTrack", Source = "Value", },\n\t\t\t},\n\t\t},\n\t\tPTrack = BezierSpline { KeyFrames = { [0] = { 0 } } }\n\t}\n}'
    new = polyline.replace_input(text, "P", "Pattern.Polygon", polyline.polyline_text([[0, 0], [0.1, 0], [0, 0.1]], True))
    assert new.count("{") == new.count("}") and "X = 0.100000" in new and 'SourceOp = "PTrack"' in new and "PTrack = BezierSpline" in new
    added = polyline.replace_input(
        "{ Tools = ordered() { M = PolylineMask { CtrlWZoom = false, }, } }", "M", "Polyline", polyline.polyline_text([[0, 0], [1, 1]], False)
    )
    assert "Inputs = {" in added and added.count("{") == added.count("}")


def test_points_are_read_next_to_other_keys() -> None:
    """Live 21.2.0.6: a polyline comes back with Closed next to the numbered points; reading it failed with INTERNAL (0.4.1 Phase 3)."""
    from resolve_studio_mcp import polyline

    got = {"Closed": True, "1": {"X": -0.1, "Y": 0.1}, "2": {"X": 0.1, "Y": 0.1}, "10": {"X": 0.0, "Y": -0.1}, "__ctor": "Polyline"}
    assert polyline.points_of(got) == [[-0.1, 0.1], [0.1, 0.1], [0.0, -0.1]]


def test_a_title_goes_in_from_the_color_page(box: Any) -> None:
    """Measured on 21.2.1.7: on the Color page the playhead stops one frame short of the end, so the insert opens the Edit page."""
    b = box()
    b.app.page = "color"
    made = b.call("place_title", text="A", track="new", start="10", duration_frames=72)
    assert made["position"]["status"] == "verified" and made["other_clips"]["unchanged"] is True
    assert b.app.page == "edit"


def test_a_title_is_never_planar_tracked_and_its_handle_works_as_comp(box: Any) -> None:
    """Live on 21.2.1.7: planar_track on a Text+ title (no footage) ended Resolve. And fusion_call took the fc: handle only as item,
    while animate and set_keys take it as comp: now both are understood."""
    b = box()
    made = b.call("place_title", text="A", track="new", start="10", duration_frames=72)
    pattern = [[-0.1, 0.1], [0.1, 0.1], [0.1, -0.1]]
    assert b.code("planar_track", item=made["comp"], pattern=pattern, timeline=b.tl()) == "BAD_ARGUMENTS"
    tools = b.app.project.current.tracks["video"][-1][0].comps["Composition 1"].tools
    assert not any("PlanarTracker" in str(t.ID) for t in tools)  # refused before anything was added
    assert b.call("fusion_call", method="GetControlPageNames", tool_name="Template", comp=made["comp"], timeline=b.tl())  # fc: as comp

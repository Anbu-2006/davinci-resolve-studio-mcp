"""color_dctl: curves, RGB mixer, qualifier and window corrections written as a DCTL (what Resolve's scripts cannot set)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import dctl
from resolve_studio_mcp.errors import ResolveError


def code(**kw: Any) -> str:
    return dctl.make(**kw)["code"]


def refused(**kw: Any) -> str:
    with pytest.raises(ResolveError) as exc:
        dctl.make(**kw)
    return exc.value.code


def test_the_curve_goes_through_every_point_never_swings_past_them_and_keeps_highlights() -> None:
    pts = [[0.0, 0.0], [0.25, 0.18], [0.5, 0.5], [0.75, 0.85], [1.0, 1.0]]
    assert all(abs(dctl.curve_value(pts, x) - y) < 1e-9 for x, y in pts)
    values = [dctl.curve_value(pts, i / 200) for i in range(201)]
    assert all(a <= b + 1e-12 for a, b in zip(values, values[1:]))  # rising points, rising curve: no overshoot
    flat = [[0.0, 0.2], [0.5, 0.2], [1.0, 0.9]]
    assert all(abs(dctl.curve_value(flat, i / 100) - 0.2) < 1e-9 for i in range(51))  # a flat part stays flat
    assert dctl.curve_value(pts, 1.5) > 1.0  # above 1 the last slope goes on: highlights are not clipped


def test_every_kind_makes_one_transform_with_only_numbers_from_the_request() -> None:
    made = [
        code(kind="curves", curves={"master": [[0, 0], [0.5, 0.6], [1, 1]], "blue": [[0, 0.05], [1, 0.95]]}),
        code(kind="mixer", matrix=[[1, 0, 0], [0, 1, 0], [0, 0.2, 0.8]]),
        code(kind="qualifier", key={"hue_center": 30, "hue_width": 40}, inside={"saturation": 1.2}),
        code(kind="window", window={"shape": "ellipse", "center": [0.5, 0.5], "size": [0.5, 0.6]}, outside={"exposure": -1}),
        code(kind="window", window={"shape": "linear", "angle": 90}, inside={"gain": [1, 0.9, 0.8]}),
        code(kind="window", window={"shape": "rectangle"}, show_key=True),
    ]
    for c in made:
        assert c.count("transform(int p_Width") == 1 and "make_float3" in c and "_fmodf" not in c
    assert "rs_master(p_R)" in made[0] and "rs_blue(" in made[0] and "rs_red(" not in made[0]
    assert "return make_float3(k, k, k);" in made[5]
    a, b = dctl.make(kind="mixer", matrix=[[1, 0, 0], [0, 1, 0], [0, 0, 1]]), dctl.make(kind="mixer", matrix=[[1, 0, 0], [0, 1, 0], [0, 0, 1]])
    assert a["name"] == b["name"] and a["name"].startswith("rsmcp_mixer_")  # the same settings give the same file


def test_wrong_settings_are_refused_before_anything_is_made() -> None:
    assert refused(kind="curves", curves={"luma": [[0, 0], [1, 1]]}) == "BAD_ARGUMENTS"
    assert refused(kind="curves", curves={"master": [[0.5, 0], [0.2, 1]]}) == "BAD_ARGUMENTS"  # x must grow
    assert refused(kind="curves", curves={"master": [[0, "0); return make_float3(1,1,1); //"]]}) == "BAD_ARGUMENTS"  # text is no number
    assert refused(kind="mixer", matrix=[[1, 0], [0, 1]]) == "BAD_ARGUMENTS"
    assert refused(kind="qualifier", key={"hue_center": 30}, inside={}) == "BAD_ARGUMENTS"  # nothing would change
    assert refused(kind="qualifier", key={"colour": 3}, inside={"saturation": 2}) == "BAD_ARGUMENTS"
    assert refused(kind="window", window={"shape": "star"}, inside={"exposure": 1}) == "BAD_ARGUMENTS"
    assert refused(kind="window", window={"shape": "ellipse"}, inside={"exposure": 99}) == "BAD_ARGUMENTS"
    assert refused(kind="hsl") == "BAD_ARGUMENTS"


def test_a_hue_turn_keeps_grey_grey() -> None:
    for angle in (0, 33, -120, 180):
        m = dctl.hue_matrix(angle)
        assert all(abs(sum(row) - 1) < 1e-9 for row in m)
    assert [v for row in dctl.hue_matrix(0) for v in row] == pytest.approx([1, 0, 0, 0, 1, 0, 0, 0, 1])


def test_the_tool_asks_first_then_installs_applies_and_reads_back(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp.toolsets import color

    monkeypatch.setattr(color, "lut_folder", lambda: tmp_path / "LUT")  # never Resolve's real LUT folder in a test
    b = box()
    args = {"kind": "window", "item": b.item(), "window": {"shape": "ellipse", "size": [0.4, 0.4]}, "outside": {"exposure": -1}, "timeline": b.tl()}
    assert b.code("color_dctl", **args) == "CONFIRMATION_REQUIRED" and not (tmp_path / "LUT").exists()  # nothing unasked
    out = b.call("color_dctl", confirm=True, **args)
    written = list((tmp_path / "LUT" / color.NAMESPACE).glob("rsmcp_window_*.dctl"))
    assert len(written) == 1 and "transform(" in written[0].read_text(encoding="utf-8")
    assert out["lut"]["status"] == "verified" and out["lut"]["now"].endswith(written[0].name)
    assert out["verify"] in ("verified", "unverifiable", "mismatch") and "difference" in out["picture"]
    assert (
        b.code("color_dctl", kind="mixer", item=b.item(), node=9, matrix=[[1, 0, 0], [0, 1, 0], [0, 0, 1]], timeline=b.tl(), confirm=True)
        == "NOT_FOUND"
    )

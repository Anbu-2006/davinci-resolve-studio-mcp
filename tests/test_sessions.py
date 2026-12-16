"""Work sessions, exact titles, and all-or-nothing steps on the stand-in."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import approval, frames


def work(b: Any, scope: str = "variant", answer: str = "yes", **kw: Any) -> dict[str, Any]:
    asked: list[str] = []

    def window(title: str, text: str) -> tuple[str, str]:
        asked.append(text)
        return answer, approval.IN_WINDOW

    b.rt.window = window
    args = {"timelines": [b.tl()] if scope == "variant" else [], "scope": scope, **kw}
    out = b.call("begin_work_session", **args)
    # The window answers on its own thread; on a busy CI machine (windows-3.10 on GitHub) that took longer than 10 quick repeats.
    # Repeat the same call, as the error says, until the answer is there or a minute has passed.
    end = time.monotonic() + 60
    while (out.get("error") or {}).get("code") == "WAITING_APPROVAL" and time.monotonic() < end:
        time.sleep(0.2)
        out = b.call("begin_work_session", **args)
    out["_asked"] = asked
    return out


def one(b: Any, name: str, s: dict[str, Any], /, **args: Any) -> dict[str, Any]:
    """One call inside the session. No dry run, no token."""
    data = b.envelope(name, session=s["session"], **args)
    return {**data, **(data.get("result") or {})}


def v1(tl: Any) -> list[Any]:
    return [(i.name, i.start, i.frames) for i in tl.tracks["video"][0]]


# ------------------------------------------------------------------------------------ place_title
@pytest.mark.parametrize(
    ("track", "start", "length", "where"),
    [("free", "48", 72, 2), ("new", "00:00:02:00", 24, 2), ("free", "01:00:01:00", 300, 2), ("new", "0", 10, 2)],
)
def test_a_title_is_exact_and_nothing_else_moves(box: Any, track: str, start: str, length: int, where: int) -> None:
    b = box()
    tl = b.app.project.current
    before, marks = v1(tl), tl.GetMarkInOut()
    out = b.call("place_title", text="HELLO", style={"Size": 0.15}, track=track, start=start, duration_frames=length)
    assert out["ok"] and v1(tl) == before and tl.GetMarkInOut() == marks
    assert out["track"] == f"V{where}" and out["frames"] == length and out["other_clips"]["unchanged"]
    assert out["item"]["handle"].startswith("ti:") and out["comp"].startswith("fc:") and out["tools"]["Template"] == "TextPlus"
    assert out["text"]["StyledText"]["status"] == "verified" and out["picture"]["status"] == "verified"
    if track == "new":
        assert tl.GetTrackName("video", where) == "RSMCP_titles" and out["new_track"] == where


def test_marks_of_the_user_come_back(box: Any) -> None:
    b = box()
    tl = b.app.project.current
    tl.SetMarkInOut(3, 9)
    b.call("place_title", text="x", start="5", duration_frames=12)
    assert tl.GetMarkInOut()["video"] == {"in": 3, "out": 9}


def test_a_place_that_is_taken_is_refused(box: Any) -> None:
    b = box()
    b.call("place_title", text="a", track="new", start="0", duration_frames=50)
    for bad in (
        {"track": "2", "start": "40"},
        {"track": "9"},
        {"track": "up"},
        {"start": "soon"},
        {"kind": "generator", "name": "Solid Color", "text": "x"},
    ):
        assert b.code("place_title", **{"text": "b", "duration_frames": 20, **bad}) in ("BAD_ARGUMENTS", "NOT_FOUND"), bad


def test_a_title_fits_into_a_box(box: Any) -> None:
    b = box()
    out = b.call("place_title", text="FIT", track="new", start="10", duration_frames=40, fit_box=[0.1, 0.1, 0.5, 0.4])
    assert out["fit"]["verify"] == "verified" and out["fit"]["box"][2] <= 0.51


def test_pictures_prove_the_change(box: Any) -> None:
    from PIL import Image

    a, b = Image.new("RGB", (100, 50)), Image.new("RGB", (100, 50))
    b.paste((255, 255, 255), (20, 10, 40, 20))
    assert frames.difference(a, a) == 0 and (frames.difference(a, b) or 0) > 5 and frames.difference(a, None) is None
    assert frames.box_of_change(a, b) == (0.2, 0.6, 0.4, 0.8) and frames.box_of_change(a, a) is None


# ------------------------------------------------------------------------------------ sessions
def test_one_yes_then_one_call_each(box: Any) -> None:
    b = box()
    original = b.app.project.current
    before = v1(original)
    s = work(b)
    assert len(s["_asked"]) == 1 and "NEW COPY" in s["_asked"][0] and s["open_timeline"]["name"].endswith("AI v1")
    out = one(b, "place_title", s, text="HI", track="new", start="10", duration_frames=30)
    assert out["ok"] and out["verification"] == "verified" and len(s["_asked"]) == 1
    out = one(b, "edit_fusion", s, op="set_inputs", item=out["comp"], tool_name="Template", inputs={"Size": 0.3})
    assert out["all_verified"]
    end = b.call("end_work_session", session=s["session"])
    assert end["changes_made"] == 2 and end["by_tool"] == {"place_title": 1, "edit_fusion": 1} and end["snapshots"]
    assert any("added" in x for x in next(iter(end["changes"].values()))) and v1(original) == before and len(original.tracks["video"]) == 1
    rows = [json.loads(x) for x in Path(end["journal"]).read_text(encoding="utf-8").splitlines()]
    assert [r["event"] for r in rows] == ["begin", "op", "op", "end"] and rows[1]["undo"]["delete_item"].startswith("ti:")
    assert one(b, "place_title", s, text="late")["error"]["code"] == "SESSION_ENDED"


@pytest.mark.parametrize(("answer", "code"), [("no", "NOT_APPROVED"), ("cannot", "CONFIRMATION_REQUIRED")])
def test_without_a_yes_nothing_starts(box: Any, answer: str, code: str) -> None:
    b = box()
    out = work(b, answer=answer)
    assert out["error"]["code"] == code and not b.rt.sessions.active() and len(b.app.project.timelines) == 1


def test_only_work_timelines_of_the_test_project(box: Any) -> None:
    b = box()
    b.rt.window = lambda *a: ("yes", "")
    assert b.code("begin_work_session", timelines=[b.tl()], scope="scratch") == "BAD_ARGUMENTS"  # not a scratch timeline
    assert b.code("begin_work_session", timelines=[], scope="variant") == "BAD_ARGUMENTS"
    assert box(session_projects=["Other"]).code("begin_work_session", scope="scratch") == "PROJECT_NOT_ALLOWED"
    assert box(readonly=True).code("begin_work_session", scope="scratch") in ("READONLY", "UNKNOWN_TOOL")
    made = b.call("begin_work_session", scope="scratch")
    assert made["open_timeline"]["name"] == "RSMCP work 1"


def test_a_session_never_covers_dangerous_things(box: Any) -> None:
    b = box().yes()
    s = work(b)
    item = one(b, "place_title", s, text="HI", track="new", start="10", duration_frames=30)
    # destructive actions of tools that a session covers
    out = one(b, "edit_fusion", s, op="delete_tool", item=item["comp"], tool_name="Template")
    assert out["error"]["code"] == "CONFIRMATION_REQUIRED" and not out.get("confirm_token")
    # tools that take no session at all
    for tool, args in {
        "arrange_items": {"action": "delete", "items": [item["item"]["handle"]]},
        "render_timeline": {},
        "set_project_settings": {"settings": {"a": "1"}},
        "project_manager": {"action": "delete", "name": "x"},
        "keyboard_command": {"command": "x"},
        "run_inside": {"action": "run"},
        "install_fusion_template": {"path": "x"},
        "manage_media": {"action": "delete"},
    }.items():
        res = b.envelope(tool, session=s["session"], **args)
        assert not res["ok"] and res["error"]["code"] == "BAD_ARGUMENTS", tool
    # another timeline
    other = f"tl:{b.app.project.timelines[0].uid}"
    assert one(b, "place_title", s, text="x", timeline=other)["error"]["code"] == "WRONG_TIMELINE"


def test_a_change_from_outside_ends_the_session(box: Any) -> None:
    b = box()
    s = work(b)
    item = one(b, "place_title", s, text="HI", track="new", start="10", duration_frames=30)
    comp = b.app.project.current.tracks["video"][1][0].comps["Composition 1"]
    comp.AddTool("Blur")  # somebody else
    out = one(b, "edit_fusion", s, op="set_inputs", item=item["comp"], tool_name="Template", inputs={"Size": 0.3})
    assert out["error"]["code"] == "PLAN_MISMATCH" and comp.FindTool("Template").vals["Size"] == 0.08
    assert one(b, "place_title", s, text="x")["error"]["code"] == "SESSION_ENDED"
    s = work(b)
    b.app.project.current.AddMarker(5, "Red", "by hand", "", 1)
    assert one(b, "place_title", s, text="x")["error"]["code"] == "PLAN_MISMATCH"


def test_limits_of_a_session(box: Any) -> None:
    b = box()
    s = work(b, max_ops=1)
    assert one(b, "place_title", s, text="a", track="new", duration_frames=10)["ok"]
    assert one(b, "place_title", s, text="b")["error"]["code"] == "SESSION_ENDED"
    s = work(b)
    b.rt.sessions.get(s["session"]).ends = time.time() - 1
    assert one(b, "place_title", s, text="b")["error"]["code"] == "SESSION_ENDED"
    assert one(b, "place_title", {"session": "ws-nothing"}, text="b")["error"]["code"] == "SESSION_ENDED"
    assert (
        b.envelope("place_title", text="x", dry_run=False, timeline=b.tl())["error"]["code"] == "CONFIRMATION_REQUIRED"
    )  # without session as before


# ------------------------------------------------------------------------------------ batch
def steps(size: Any = 0.2, tool: str = "Template") -> list[dict[str, Any]]:
    return [
        {"tool": "place_title", "args": {"text": "A", "track": "new", "start": "10", "duration_frames": 30}},
        {"tool": "edit_fusion", "args": {"op": "set_inputs", "item": {"$result": [0, "comp"]}, "tool_name": tool, "inputs": {"Size": size}}},
    ]


def test_many_steps_in_one_call(box: Any) -> None:
    b = box()
    s = work(b)
    out = one(b, "batch", s, ops=steps(), atomic=True)
    assert (
        out["done"] == 2
        and not out["failed_calls"]
        and b.app.project.current.tracks["video"][1][0].comps["Composition 1"].FindTool("Template").vals["Size"] == 0.2
    )
    assert b.call("end_work_session", session=s["session"])["changes_made"] == 1


def test_all_or_nothing(box: Any) -> None:
    b = box()
    s = work(b)
    tl = b.app.project.current
    before = (v1(tl), len(tl.tracks["video"]))
    out = one(b, "batch", s, ops=steps(tool="No such tool"), atomic=True)
    assert out["status"] == "partial" and out["taken_back"]["status"] == "verified" and out["failed_calls"] == [1]
    assert (v1(tl), len(tl.tracks["video"])) == before
    out = one(b, "batch", s, ops=steps(tool="No such tool"))
    assert out["done"] == 1 and len(tl.tracks["video"]) == before[1] + 1  # without atomic the first step stays


def test_a_fusion_step_is_taken_back(box: Any) -> None:
    b = box()
    s = work(b)
    made = one(b, "place_title", s, text="A", track="new", start="10", duration_frames=30)
    comp = b.app.project.current.tracks["video"][1][0].comps["Composition 1"]
    ops = [
        {"tool": "edit_fusion", "args": {"op": "add_tool", "item": made["comp"], "tool_id": "Blur"}},
        {"tool": "edit_fusion", "args": {"op": "connect", "item": made["comp"], "tool_name": "No", "input_id": "Input", "source_tool": "Template"}},
    ]
    out = one(b, "batch", s, ops=ops, atomic=True)
    assert out["taken_back"]["status"] == "verified" and not [t for t in comp.tools if t.ID == "Blur"]
    assert "no Fusion tool named" in out["results"][-1]["error"]["message"]  # and not: somebody else changed it
    assert one(b, "edit_fusion", s, op="add_tool", item=made["comp"], tool_id="Blur")["ok"]  # the session goes on


def test_steps_are_checked_before_the_first_one_runs(box: Any) -> None:
    b = box().yes()
    s = work(b)
    n = len(b.app.project.current.tracks["video"])
    for bad in (
        {"tool": "render_timeline"},
        {"tool": "nothing"},
        {"tool": "place_title", "args": {"colour": 1}},
        {"tool": "place_title", "args": {"duration_frames": "long"}},
        {"tool": "batch", "args": {}},
        {"args": {}},
        {"tool": "edit_fusion", "args": {}},
    ):
        assert one(b, "batch", s, ops=[steps()[0], bad])["error"]["code"] == "BAD_ARGUMENTS", bad
    assert len(b.app.project.current.tracks["video"]) == n
    plan = b.envelope("batch", ops=steps(), timeline=s["open_timeline"]["handle"])
    assert plan["confirm_token"] and len(plan["result"]["plan"]["steps"]) == 2  # without a session: one dry run for all


# ------------------------------------------------------------------------------------ handles and toolsets
def test_current_is_a_guess(box: Any) -> None:
    b = box()
    assert "handle" in b.call("edit_fusion", op="add_tool", tool_id="Blur")["error"]["message"]
    assert "playhead" in " ".join(b.call("get_fusion", item="current")["warnings"])
    got = b.call("get_fusion", item=b.item())
    assert got["comp"] == f"fc:{b.item()[3:]}:Composition 1" and b.call("get_fusion", item=got["comp"])["tools"] == got["tools"]
    assert b.code("get_fusion", item=f"fc:{b.item()[3:]}:Gone") == "NOT_FOUND"
    assert b.call("fusion_comps", action="add", item=b.item())["comp"].endswith(":Composition 2")


def test_several_toolsets_in_one_call(box: Any) -> None:
    b = box(toolsets=("core", "edit"))
    out = b.call("activate_toolset", profile="motion")
    assert {"fusion", "vision", "overlay", "analysis"} == set(out["toolsets"]) and {"edit_fusion", "contact_sheet", "render_overlay"} <= set(
        out["new_tools"]
    )
    assert b.call("activate_toolset", toolset="color,render")["toolsets"] == ["color", "render"]
    assert "get_audio" in b.call("activate_toolset", toolsets=["fairlight"])["new_tools"]
    assert b.code("activate_toolset") == "BAD_ARGUMENTS" and b.code("activate_toolset", toolset="kitchen") == "BAD_ARGUMENTS"


def test_an_unexpected_error_closes_the_undo_group(box: Any, monkeypatch: Any) -> None:
    """If Fusion itself breaks in the middle of a batch, no undo group of Fusion is left open."""
    b = box()
    s = work(b)
    made = one(b, "place_title", s, text="A", track="new", start="10", duration_frames=30)
    comp = b.app.project.current.tracks["video"][1][0].comps["Composition 1"]

    def broken(*a: Any, **k: Any) -> Any:
        raise RuntimeError("the bridge broke")

    monkeypatch.setattr(comp, "AddTool", broken)
    out = one(b, "batch", s, ops=[{"tool": "edit_fusion", "args": {"op": "add_tool", "item": made["comp"], "tool_id": "Blur"}}], atomic=True)
    assert not out["ok"] and comp.group == []


def test_a_work_session_survives_a_server_restart(box: Any) -> None:
    """2.3: 0.4.1 lost a work session that lived only in the server's memory; now a new server continues it by its id."""
    from resolve_studio_mcp.sessions import Sessions

    b = box().yes()
    s = b.call("begin_work_session", timelines=[b.tl()])
    sid = s["session"]
    fresh = Sessions(b.rt.sessions.folder)  # what a restarted server has: only the folder
    again = fresh.get(sid)
    assert again.id == sid and again.project and not again.closed
    again.usable()
    assert Sessions(b.rt.sessions.folder).load("ws-not-a-real-id") is None

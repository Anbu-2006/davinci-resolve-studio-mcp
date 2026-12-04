"""How many calls one pop-in title needs now (14 with version 0.3.0, see docs/BASELINE.md)."""

from __future__ import annotations

from typing import Any

from resolve_studio_mcp import approval

from .test_sessions import v1


def test_the_pop_in_title_takes_at_most_six_calls(box: Any) -> None:
    b = box(toolsets=("core", "edit", "fusion", "vision"))
    asked: list[str] = []
    b.rt.window = lambda title, text: (asked.append(text), ("yes", approval.IN_WINDOW))[1]
    calls: list[str] = []

    def call(name: str, **args: Any) -> dict[str, Any]:
        calls.append(name)
        return dict(b.envelope(name, **args))

    original = b.app.project.current
    before = v1(original)
    now = call("status")["result"]["resolve"]["timeline"]["handle"]
    s = call("begin_work_session", timelines=[now])["result"]
    t = call("place_title", session=s["session"], text="HELLO", track="new", start="00:00:02:00", duration_frames=72, style={"Size": 0.15})["result"]
    a = call("animate", session=s["session"], comp=t["comp"], preset="pop", duration=12, amount=0.08)
    look = call("contact_sheet", target=s["open_timeline"]["handle"], frames=[48, 52, 56, 60, 90])
    end = call("end_work_session", session=s["session"])
    assert len(calls) <= 6 and len(asked) == 1 and look["ok"] and len(look["_images"]) == 1
    assert a["verification"] == "verified" and a["result"]["curves"]["Template.Size"][""][0]["overshoot_percent"] == 8.0
    assert t["track"] == "V2" and t["start_frame"] == 48 and t["frames"] == 72 and end["result"]["changes_made"] == 2
    assert v1(original) == before and v1(b.app.project.current) == before and len(original.tracks["video"]) == 1

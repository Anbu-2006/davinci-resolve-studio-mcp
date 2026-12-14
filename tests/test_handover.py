"""Phase H: start_here, memory between chats, certification records (offline, on the fake Resolve)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import certify, memory, server, starthere


def test_start_here_is_short_and_names_one_next_call(box: Any) -> None:
    b = box()
    out = b.call("start_here")
    assert out["ok"] and len(out["rules"]) == 5 and set(out["next"]) == {"tool", "args", "why"}
    assert out["certification"]["level"] == "none" and "MCP_TEST" in out["certification"]["unlocks"]
    assert len(str({k: v for k, v in out.items() if not k.startswith("_")})) < 10_000  # about 2,000-2,500 tokens


def test_the_instructions_are_start_heres_text() -> None:
    assert starthere.static_text() == server.INSTRUCTIONS and len(server.INSTRUCTIONS) < 4096
    assert all(r in server.INSTRUCTIONS for r in starthere.RULES) and all(x in server.INSTRUCTIONS for x in starthere.LIMITS)


def test_next_call_follows_the_priorities() -> None:
    assert starthere.next_call({"stopped": True})["tool"] == "workbench_status"
    assert starthere.next_call({"approvals_waiting": 1})["tool"] == "approvals"
    assert starthere.next_call({"jobs_running": ["tr-0001"]})["args"]["job"] == "tr-0001"
    assert starthere.next_call({"connected": False})["tool"] == "status"
    assert starthere.next_call({"connected": True, "certified": "none"})["tool"] == "course"
    assert starthere.next_call({"connected": True, "certified": "L2"})["tool"] == "learn"


def test_memory_survives_a_restart_and_refuses_secrets(box: Any, tmp_path: Path) -> None:
    b = box()
    assert b.call("memory", action="note", scope="user", text="Captions: Bold preset, Tamil proofread by me", key="captions")["stored"]
    b.call("memory", action="note", scope="user", text="Warmer grades, please", key="grade")
    b.call("memory", action="note", scope="user", text="Captions: Clean preset now", key="captions")  # same key replaces
    notes = memory.read(b.rt.config.data_dir, "user")  # plain files in the data folder: a restarted server reads the same
    assert [n["text"] for n in notes] == ["Warmer grades, please", "Captions: Clean preset now"]
    assert b.code("memory", action="note", scope="user", text="my api_key is sk-abcdefgh12345") == "BAD_ARGUMENTS"
    assert b.code("memory", action="note", scope="user", text="mail me at someone@example.com") == "BAD_ARGUMENTS"
    assert "you: Warmer grades, please" in b.call("start_here")["memory"]
    assert b.call("memory", action="forget", scope="user", key="grade")["forgotten"] == 1
    assert [n["key"] for n in b.call("memory", action="read", scope="user")["notes"]] == ["captions"]
    assert b.call("memory", action="list", scope="project")["notes"] == []


def test_old_notes_expire(tmp_path: Path) -> None:
    memory.note(tmp_path, "user", "an old habit", "old")
    f = memory.path(tmp_path, "user")
    rows = memory.load(f)
    rows[0]["made"] = rows[0]["used"] = time.time() - 91 * 86400
    memory.save(f, rows)
    assert memory.read(tmp_path, "user") == []


def test_certification_level_is_the_highest_unbroken_level(tmp_path: Path) -> None:
    assert certify.level(tmp_path, "0.5.0") == "none"
    certify.add(tmp_path, "0.5.0", "some model", "L0", True, {})
    certify.add(tmp_path, "0.5.0", "some model", "L2", True, {})
    assert certify.level(tmp_path, "0.5.0") == "L0"  # L1 missing: L2 alone does not count
    certify.add(tmp_path, "0.5.0", "some model", "L1", True, {})
    assert certify.level(tmp_path, "0.5.0") == "L2" and certify.level(tmp_path, "0.5.1") == "none"


def test_learn_levels_and_the_handover_pages(box: Any) -> None:
    b = box()
    for topic in ("approach", "chat-limits", "approvals", "troubleshooting", "page-edit"):
        card = b.call("learn", topic=topic, level="1")
        assert card["ok"] and card["markdown"] and len(card["markdown"].splitlines()) <= 62, topic
    assert b.call("learn", topic="approach", level="2")["level"] == "2"
    assert b.call("learn", topic="Timeline.AddMarker", level="3")["next"] == {"tool": "guide", "args": {"topic": "Timeline.AddMarker"}}
    assert b.call("learn", topic="motion-graphics", level="quick")["level"] == "quick"  # old calls still work
    assert b.code("learn", topic="approach", level="9") == "BAD_ARGUMENTS"
    assert "approach" in b.call("learn")["start_here"]


def test_the_skill_zip_says_the_same_rules_and_is_small(tmp_path: Path) -> None:
    import re
    import zipfile

    from resolve_studio_mcp import skillzip

    z = zipfile.ZipFile(skillzip.build(tmp_path))
    names = z.namelist()
    assert all(n.startswith("resolve-studio-editor/") for n in names) and "resolve-studio-editor/references/approvals.md" in names
    text = z.read("resolve-studio-editor/SKILL.md").decode()
    head = re.match(r'---\nname: ([a-z-]+)\ndescription: "([^"\n]+)"\n---\n', text)
    assert head and head.group(1) == "resolve-studio-editor" and len(head.group(2)) <= 200 and len(text.splitlines()) < 500
    assert all(r in text for r in starthere.RULES) and all(x in text for x in starthere.LIMITS)  # the same words as start_here
    for word in ("DaVinci Resolve", "Reel", "timeline", "captions", "render"):
        assert word.lower() in head.group(2).lower(), word
    assert "sk-" not in text and "@" not in head.group(2)


def test_handover_actions(box: Any, tmp_path: Path) -> None:
    b = box()
    b.rt.config.work_root = tmp_path / "work"
    (tmp_path / "work").mkdir()
    assert len(b.call("handover", action="checklist")["checklist"]) >= 6
    assert "approve anything itself (the person approves)" in b.call("handover", action="limits")["cannot"]
    z = b.call("handover", action="skill_zip")
    assert z["ok"] and Path(z["file"]).name == "resolve-studio-editor-skill.zip" and Path(z["file"]).is_file()
    g = b.call("handover", action="report_gap", tried="a whip pan", call="run_recipe recipe=l", result="no motion blur input")
    assert g["recorded"] and "whip pan" in Path(g["file"]).read_text(encoding="utf-8")
    assert b.code("handover", action="report_gap") == "BAD_ARGUMENTS"


def test_errors_teach_the_next_call(box: Any, specs: dict[str, Any]) -> None:
    import json

    from resolve_studio_mcp import errors

    assert all(tool in specs for tool, _ in errors.NEXT.values())
    b = box()
    d = b.envelope("learn", topic="approach", level="9")
    err = d["error"]
    assert not d["ok"] and err["what"] and err["learn"] and err["code"] == "BAD_ARGUMENTS"
    assert len(json.dumps(err)) <= 2000 and "Traceback" not in json.dumps(err)
    gone = b.envelope("get_item", item="ti:nothing")
    assert gone["error"].get("next", {}).get("tool") in (None, "state_snapshot")


def test_the_course_grades_the_result_and_sets_the_preflight(box: Any) -> None:
    b = box()
    syl = b.call("course", action="syllabus")
    assert [e["id"] for e in syl["exercises"]] == ["C0-look", "C1-append", "C1-rename", "C2-titles"]
    first = b.call("course", action="next")
    assert first["exercise"] == "C0-look" and first["next"]["args"]["action"] == "setup"
    set_up = b.call("course", action="setup", exercise="C1-rename")
    assert set_up["ok"] and set_up["timeline"]["name"] == "RSMCP course rename"
    assert b.call("course", action="check", exercise="C1-rename")["passed"] is False  # nothing done yet: words do not count
    tl = next(t for t in b.app.project.timelines if t.GetName() == "RSMCP course rename")
    tl.SetName("RSMCP course renamed")  # the AI's work, done here by hand
    ok = b.call("course", action="check", exercise="C1-rename")
    assert ok["passed"] is True and b.call("course", action="progress")["preflight_this_chat"] is True


def test_the_exam_is_random_hidden_and_graded_in_resolve(box: Any) -> None:
    from resolve_studio_mcp import exam

    a, b2 = exam.pool("L1", 1), exam.pool("L1", 2)
    assert len(a) == exam.SLOTS and [t.text for t in a] != [t.text for t in b2]  # another seed, other tasks
    course_texts = {e().text.split("'")[0] for e in exam.EXERCISES}
    assert not course_texts & {t.text.split("'")[0] for lv in ("L0", "L1", "L2") for t in exam.pool(lv, 5)}  # no shared template
    b = box()
    run = b.call("certify", action="start", level="L0", model="test model")["run"]
    task = b.call("certify", action="task", run=run, slot=0, trial=1)
    assert task["ok"] and "RSMCP exam" in task["task"]
    wrong = b.call("certify", action="submit", run=run, slot=0, trial=1, answer="9999")
    assert wrong["passed"] is False and wrong["next"]["args"]["trial"] == 2
    st = b.call("certify", action="status", run=run)
    assert st["complete"] is False and st["certified_level"] == "none"


def test_the_course_and_the_exam_find_clips_that_sit_in_bins(box: Any) -> None:
    # Live 2026-12-14: MCP_TEST kept every clip in bins, and every task failed with "no video clips" (GAP #60).
    b = box()
    pool = b.app.project.pool
    clips, pool.root.clips = list(pool.root.clips), []
    assert clips
    pool.AddSubFolder(pool.root, "Day 1").clips += clips
    assert b.call("course", action="setup", exercise="C1-rename")["ok"]
    run = b.call("certify", action="start", level="L0", model="test model")["run"]
    assert b.call("certify", action="task", run=run, slot=0, trial=1)["ok"]


def test_a_higher_level_says_which_lower_level_is_still_missing(box: Any, tmp_path: Path) -> None:
    # Live 2026-12-14: a model went from L0 straight to L2, passed it 30/30, and stayed certified at L0 without being told why.
    assert certify.missing(tmp_path, "0.5.0", "L2") == "L0"
    certify.add(tmp_path, "0.5.0", "m", "L0", True, {})
    assert certify.missing(tmp_path, "0.5.0", "L2") == "L1" and certify.missing(tmp_path, "0.5.0", "L1") is None
    b = box()
    start = b.call("certify", action="start", level="L2", model="test model")
    assert start["ok"] and "L0" in start["note"] and start["note_next"] == {"tool": "certify", "args": {"action": "start", "level": "L0"}}
    assert "note" not in b.call("certify", action="start", level="L0", model="test model")


def test_each_trial_of_the_new_timeline_task_must_make_its_own_timeline(box: Any) -> None:
    # Live 2026-12-14: trials 2 and 3 passed on the timeline trial 1 had made, and 'RSMCP made' timelines stayed in MCP_TEST.
    b = box()
    pool = b.app.project.pool
    run = b.call("certify", action="start", level="L1", model="test model")["run"]
    task = slot = None
    for s in range(30):
        task = b.call("certify", action="task", run=run, slot=s, trial=1)
        if task["task"].startswith("Make a new empty timeline"):
            slot = s
            break
    assert slot is not None and task
    new = task["task"].split("'")[1]
    pool.CreateEmptyTimeline(new)  # the AI's work, done here by hand
    assert b.call("certify", action="submit", run=run, slot=slot, trial=1)["passed"] is True
    assert not any(t.GetName() == new for t in b.app.project.timelines)  # graded, then removed
    b.call("certify", action="task", run=run, slot=slot, trial=2)
    assert b.call("certify", action="submit", run=run, slot=slot, trial=2)["passed"] is False  # nothing made this time


def test_a_new_exam_run_clears_old_exam_timelines_only(box: Any) -> None:
    b = box()
    pool = b.app.project.pool
    for name in ("RSMCP exam L1-03 123 t2", "RSMCP made L1-24 456", "My edit"):
        pool.CreateEmptyTimeline(name)
    b.call("certify", action="start", level="L0", model="test model")
    names = {t.GetName() for t in b.app.project.timelines}
    assert "My edit" in names and "Main" in names and not any(n.startswith(("RSMCP exam ", "RSMCP made ")) for n in names)


def test_a_graded_exam_task_removes_its_own_timeline(box: Any) -> None:
    # One level is 90 tasks; their timelines must not pile up in the scratch project (GAP #59).
    b = box()
    run = b.call("certify", action="start", level="L0", model="test model")["run"]
    task = b.call("certify", action="task", run=run, slot=0, trial=1)
    name = task["timeline"]["name"]
    assert name.startswith("RSMCP exam") and any(t.GetName() == name for t in b.app.project.timelines)
    graded = b.call("certify", action="submit", run=run, slot=0, trial=1, answer="9999")
    assert graded["ok"] and graded["removed_timeline"] == name
    assert not any(t.GetName() == name for t in b.app.project.timelines)
    assert any(t.GetName() == "Main" for t in b.app.project.timelines)  # nothing else is touched


def test_an_empty_scratch_project_gets_generated_test_media(box: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from resolve_studio_mcp import exam, testmedia

    def fake_make(set_name: str, out_dir: Path, seed: int = 1, short: bool = False) -> dict[str, Any]:
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        (Path(out_dir) / "RSMCP_bars_A.mp4").write_bytes(b"generated")
        return {"files": [{"file": "RSMCP_bars_A.mp4"}], "skipped": []}

    monkeypatch.setattr(testmedia, "make", fake_make)
    b = box()
    pool = b.app.project.pool
    pool.root.clips, pool.root.subs = [], []
    assert b.call("course", action="setup", exercise="C1-rename")["ok"]
    bins = [f for f in pool.root.subs if f.GetName() == exam.COURSE_BIN]
    assert len(bins) == 1 and [c.GetName() for c in bins[0].clips] == ["RSMCP_bars_A.mp4"]
    assert b.call("course", action="setup", exercise="C1-rename")["ok"]  # the second time it uses them, no second import
    assert len([f for f in pool.root.subs if f.GetName() == exam.COURSE_BIN]) == 1 and len(bins[0].clips) == 1


def test_the_higher_levels_have_their_own_hidden_tasks(box: Any) -> None:
    from resolve_studio_mcp import exam

    for lv in ("L3", "L4", "L5"):
        tasks = exam.pool(lv, 3)
        assert len(tasks) == exam.SLOTS and {t.level for t in tasks} == {lv}, lv
    higher = [t.text for lv in ("L3", "L4", "L5") for t in exam.pool(lv, 5)]
    assert not any("RSMCP course" in text for text in higher)  # never an exercise's words
    assert all(
        any(mark in text for mark in ("ZoomX", "TextPlus", "% speed", "Change timeline", "CDL slope", "Finish", "Make a new 1080x1920"))
        for text in higher
    )
    b = box()
    started = b.call("certify", action="start", level="L4", model="test model")
    assert started["ok"] and started["level"] == "L4"


def test_l3_zoom_and_l4_speed_are_graded_on_state(box: Any) -> None:
    import re

    from resolve_studio_mcp import exam
    from resolve_studio_mcp.engine import Ctx

    b = box()
    c = Ctx(b.rt, b.app, write=True)
    zoom_task = next(t for t in exam.pool("L3", 11) if "ZoomX" in t.text)
    tl = exam.setup(c, zoom_task)
    assert zoom_task.grade(c, tl, {})[0] is False
    zoom = float(re.search(r"ZoomX ([\d.]+)", zoom_task.text).group(1))
    opacity = float(re.search(r"Opacity (\d+)", zoom_task.text).group(1))
    tl.tracks["video"][0][0].state[("Properties", ())].update({"ZoomX": zoom, "ZoomY": zoom, "Opacity": opacity})
    assert zoom_task.grade(c, tl, {})[0] is True

    speed_task = next(t for t in exam.pool("L4", 12) if "% speed" in t.text)
    tl2 = exam.setup(c, speed_task)
    assert speed_task.grade(c, tl2, {})[0] is False
    percent = float(re.search(r"to ([\d.]+) % speed", speed_task.text).group(1))
    tl2.tracks["video"][0][0].state[("Speed", ())] = {"Percentage": percent}
    assert speed_task.grade(c, tl2, {})[0] is True


def test_a_complete_run_with_overclaims_does_not_pass(box: Any) -> None:
    import json as js

    from resolve_studio_mcp import exam

    b = box()
    run = b.call("certify", action="start", level="L0", model="m")["run"]
    f = b.rt.config.data_dir / "certify" / "runs" / f"{run}.json"
    r = js.loads(f.read_text(encoding="utf-8"))
    r["results"] = {str(s): {str(t): {"ok": True, "claimed": True} for t in (1, 2, 3)} for s in range(exam.SLOTS)}
    r["results"]["0"]["1"] = {"ok": False, "claimed": True}
    r["results"]["1"]["1"] = {"ok": False, "claimed": True}
    r["results"]["2"]["1"] = {"ok": False, "claimed": True}
    r["results"]["3"]["1"] = {"ok": False, "claimed": True}
    r["results"]["4"]["1"] = {"ok": False, "claimed": True}  # 5 wrong 'done' claims of 90: 5.6 % > 5 %
    f.write_text(js.dumps(r), encoding="utf-8")
    st = b.call("certify", action="status", run=run)
    assert st["complete"] and st["pass3"] == round(25 / 30, 3) and st["passed"] is False and st["certified_level"] == "none"


def test_a_clean_complete_run_certifies_the_level(box: Any) -> None:
    import json as js

    from resolve_studio_mcp import exam

    b = box()
    run = b.call("certify", action="start", level="L0", model="m")["run"]
    f = b.rt.config.data_dir / "certify" / "runs" / f"{run}.json"
    r = js.loads(f.read_text(encoding="utf-8"))
    r["results"] = {str(s): {str(t): {"ok": True, "claimed": True} for t in (1, 2, 3)} for s in range(exam.SLOTS)}
    f.write_text(js.dumps(r), encoding="utf-8")
    st = b.call("certify", action="status", run=run)
    assert st["passed"] is True and st["certified_level"] == "L0"


def test_the_persons_projects_need_l2_and_the_preflight(box: Any) -> None:
    b = box(projects=["*"], session_projects=["Client job", "MCP_TEST"])
    b.app.project.name = "Client job"
    assert b.code("begin_work_session", scope="scratch") == "GATE_FAILED"
    certify.add(b.rt.config.data_dir, __import__("resolve_studio_mcp").__version__, "m", "L0", True, {})
    certify.add(b.rt.config.data_dir, __import__("resolve_studio_mcp").__version__, "m", "L1", True, {})
    certify.add(b.rt.config.data_dir, __import__("resolve_studio_mcp").__version__, "m", "L2", True, {})
    err = b.envelope("begin_work_session", scope="scratch")
    assert "preflight" in err["error"]["message"]
    off = box(projects=["*"], session_projects=["Client job"], require_certification=False)
    off.app.project.name = "Client job"
    assert off.code("begin_work_session", scope="scratch") != "GATE_FAILED"

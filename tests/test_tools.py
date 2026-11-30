"""Routes, workflows, knowledge and the MCP server itself."""
import asyncio
import contextlib
import io
import json
import re
import unittest
from pathlib import Path

from resolve_studio_mcp import errors as E
from resolve_studio_mcp import knowledge, livetest, routes, server, workflows

from .fake_resolve import Clip, Item
from .test_core import Base


class RouteTests(Base):
    def setUp(self):
        super().setUp()
        self.item = Item("shot")
        self.app.pm.project.cur.video.append(self.item)
        self.h = self.rt.handles.register(self.item, "TimelineItem")
        self.t = {"item": self.h}

    def fusion(self, op, **p):
        return routes.fusion_op(self.rt, self.app, self.t, op, p)

    def test_fusion_add_set_connect(self):
        self.fusion("add_tool", tool_id="TextPlus", name="T")
        res = self.fusion("set_inputs", tool="T", inputs={"Size": 0.2})
        self.assertTrue(res["all_verified"])
        self.assertEqual(self.fusion("add_keyframes", tool="T", input="Size", keys={"0": 1, "9": 2})["readback"]["9"]["status"],
                         "verified")
        self.item.comps[0].AddTool("Merge")
        res = self.fusion("connect", target_tool="Merge1", input="Foreground", source_tool="T")
        self.assertEqual(res["verify"]["status"], "verified")

    def test_fusion_silent_failure(self):
        self.fusion("add_tool", tool_id="TextPlus", name="T")
        self.item.comps[0].tools[0].ignore.add("Sizzle")
        res = self.fusion("set_inputs", tool="T", inputs={"Sizzle": 1})
        self.assertEqual(res["verify"]["Sizzle"]["status"], "silent_failure")

    def test_fusion_bad_id_and_delete_needs_token(self):
        self.code(E.BAD_ARGUMENTS, self.fusion, "add_tool", tool_id="Text+")
        self.fusion("add_tool", tool_id="TextPlus", name="T")
        self.confirmed(lambda tok: self.fusion("delete_tool", name="T", confirm_token=tok))
        self.assertEqual(self.item.comps[0].tools, [])

    def test_effects(self):
        res = routes.effects_op(self.rt, self.app, "add", {"item": self.h, "category": "fusion", "effect_id": "Blur"})
        self.assertEqual(res["verify"]["status"], "verified")
        routes.effects_op(self.rt, self.app, "add", {"item": self.h, "category": "ofx", "effect_id": "x.Glow"})
        fx = routes.effects_op(self.rt, self.app, "on_item", {"item": self.h})["effects"]
        self.code(E.NOT_FOUND, routes.effects_op, self.rt, self.app, "params", {"effect": fx["ofx"][0]["handle"]})
        self.confirmed(lambda t: routes.effects_op(self.rt, self.app, "remove", {
            "item": self.h, "effects": [fx["fusion"][0]["handle"]], "confirm_token": t}))
        self.assertEqual(len(self.item.fx), 1)

    def test_grade(self):
        res = routes.grade_op(self.rt, self.app, "set_cdl", {"item": self.h, "slope": [1.1, 1, 0.9]})
        self.assertEqual(res["verify"]["status"], "verified")
        res = routes.grade_op(self.rt, self.app, "set_node", {"item": self.h, "node": 1, "label": "Look"})
        self.assertEqual(res["changes"]["label"]["verify"]["status"], "verified")
        self.confirmed(lambda t: routes.grade_op(self.rt, self.app, "apply_drx", {
            "item": self.h, "path": "look.drx", "confirm_token": t}))

    def test_import_media_into_bin(self):
        f = self.rt.config.subdir("in") / "a.mov"
        f.write_text("x")
        res = routes.import_op(self.rt, self.app, "media", {"paths": [str(f)], "folder": "root_folder"})
        self.assertEqual(res["verify"]["status"], "verified")
        self.code(E.NOT_FOUND, routes.import_op, self.rt, self.app, "media", {"paths": ["missing.mov"]})

    def test_lut_and_bad_dctl(self):
        real = routes._resolve_support_dirs
        routes._resolve_support_dirs = lambda: {"lut": self.rt.config.subdir("lut"), "templates": self.rt.config.subdir("tpl")}
        self.addCleanup(setattr, routes, "_resolve_support_dirs", real)
        self.app.pm.project.RefreshLUTList = lambda: True
        src = self.rt.config.subdir("in")
        (src / "a.cube").write_text("x")
        (src / "a.dctl").write_text("bad")
        (src / "t.setting").write_text("x")
        res = routes.import_op(self.rt, self.app, "lut", {"path": str(src / "a.cube")})
        self.assertEqual(res["lut_path_for_set_lut"], "resolve-studio-mcp/a.cube")
        self.app.dctl_error = "line 1"
        self.code(E.BAD_ARGUMENTS, routes.import_op, self.rt, self.app, "dctl", {"path": str(src / "a.dctl")})
        self.code(E.BAD_ARGUMENTS, routes.import_op, self.rt, self.app, "lut", {"path": str(src / "a.cube")})  # no overwrite
        self.assertFalse((self.rt.config.subdir("lut") / "resolve-studio-mcp" / "a.dctl").exists())
        routes.import_op(self.rt, self.app, "fusion_macro", {"path": str(src / "t.setting")})

    def test_render_flow(self):
        prep = routes.render_prepare(self.rt, self.app, {"name": "x"})
        self.assertEqual(prep["verify"]["status"], "verified")
        self.confirmed(lambda t: server._render(self.rt, self.app, "start", {"job_ids": ["j1"], "confirm_token": t}))
        self.assertEqual(self.app.pm.project.started, [["j1"]])
        self.assertEqual(server._render(self.rt, self.app, "verify", {"job_id": "j1"})["file"]["status"], "missing")

    def test_export_timeline(self):
        res = server._render(self.rt, self.app, "export_timeline", {"format": "otio"})
        self.assertEqual(res["verify"]["status"], "verified")
        self.code(E.BAD_ARGUMENTS, server._render, self.rt, self.app, "export_timeline", {"format": "doc"})

    def test_backup_restore_stays_in_folder(self):
        routes.backup_op(self.rt, self.app, "create", {})
        name = routes.backup_op(self.rt, self.app, "list", {})["backups"][0]["file"]
        self.confirmed(lambda t: routes.backup_op(self.rt, self.app, "restore", {"file": name, "confirm_token": t}))
        self.assertEqual(len(self.app.pm.imported), 1)
        outside = self.rt.config.output_dir / "evil.drp"
        outside.write_text("x")
        self.code(E.PATH_NOT_ALLOWED, routes.backup_op, self.rt, self.app, "restore", {"file": "../evil.drp"})

    def test_keyboard(self):
        self.assertEqual(routes.parse_shortcut("ctrl+shift+b"), ([0x11, 0x10], 0x42))
        self.code(E.BAD_ARGUMENTS, routes.parse_shortcut, "ctrl+banana")
        self.assertEqual(routes.parse_keyboard_export("Blade\tCtrl+B")[0]["command"], "Blade")
        self.code(E.FEATURE_DISABLED, server._command, self.rt, self.app, "run", {"shortcut": "ctrl+b"})


class WorkflowTests(Base):
    def setUp(self):
        super().setUp()
        self.clip = Clip("A.mov")
        self.app.pm.project.pool.root.clips.append(self.clip)
        self.ch = self.rt.handles.register(self.clip, "MediaPoolItem")
        self.cuts = [{"clip": "A.mov", "in": 0, "out": 48}, {"clip": self.ch, "in": 100, "out": 124}]

    def wf(self, name, /, **p):
        return workflows.WORKFLOWS[name](self.rt, self.app, p)

    def test_every_workflow_dry_run_changes_nothing(self):
        item = Item("i")
        self.app.pm.project.cur.video.append(item)
        h = self.rt.handles.register(item, "TimelineItem")
        cases = {"rough_cut": {"cuts": self.cuts}, "markers_bulk": {"markers": [{"frame": 1}]}, "titles": {"text": "x"},
                 "captions": {}, "multicam": {"action": "create", "clips": [self.ch, "A.mov"]},
                 "audio_cleanup": {"action": "ripple_delete_silence", "item": h}, "ai_ops": {"op": "scene_cuts"},
                 "social_reformat": {}}
        self.assertEqual(set(cases), set(workflows.WORKFLOWS))
        for name, p in cases.items():
            self.assertTrue(self.wf(name, **p)["dry_run"], name)
        pr = self.app.pm.project
        self.assertEqual((len(pr.timelines), pr.cur.markers, len(pr.cur.video), item.silence_calls, self.rt.jobs), (1, {}, 1, 0, {}))

    def test_rough_cut(self):
        res = self.wf("rough_cut", cuts=self.cuts, name="RC", dry_run=False)
        self.assertEqual(res["verify"], {"status": "verified", "expected_frames": 72, "timeline_frames": 72, "video_items": 2})

    def test_rough_cut_detects_dropped_clips(self):
        self.app.pm.project.pool.drop_append = True
        self.assertEqual(self.wf("rough_cut", cuts=self.cuts, name="RC", dry_run=False)["verify"]["status"], "mismatch")

    def test_rough_cut_bad_range_and_name(self):
        self.code(E.BAD_ARGUMENTS, self.wf, "rough_cut", cuts=[{"clip": self.ch, "in": 9, "out": 9}])
        self.code(E.NOT_FOUND, self.wf, "rough_cut", cuts=[{"clip": "none", "in": 0, "out": 9}])
        self.code(E.CALL_FAILED, self.wf, "rough_cut", cuts=self.cuts, name="Main", dry_run=False)

    def test_markers(self):
        res = self.wf("markers_bulk", markers=[{"frame": 5}, {"frame": 9}], dry_run=False)
        self.assertEqual(res["verify"]["status"], "verified")
        res = self.confirmed(lambda t: self.wf("markers_bulk", action="delete", markers=[5], dry_run=False, confirm_token=t))
        self.assertEqual(res["verify"]["status"], "verified")
        self.assertEqual(list(self.app.pm.project.cur.markers), [9])

    def test_titles(self):
        res = self.wf("titles", text="Hello", timecode="01:00:02:00", dry_run=False)
        self.assertEqual(res["text"]["StyledText"]["status"], "verified")
        self.assertEqual(self.app.pm.project.cur.tc, "01:00:02:00")

    def test_audio(self):
        item = Item("a")
        self.app.pm.project.cur.video.append(item)
        h = self.rt.handles.register(item, "TimelineItem")
        self.wf("audio_cleanup", action="analyze", item=h)
        self.confirmed(lambda t: self.wf("audio_cleanup", action="ripple_delete_silence", item=h, dry_run=False, confirm_token=t))
        self.assertEqual(item.silence_calls, 1)

    def test_ai_jobs(self):
        start = lambda: self.wf("ai_ops", op="transcribe", target=self.ch, dry_run=False)  # noqa: E731
        job = start()["job_id"]
        self.code(E.RESOLVE_BUSY, start)
        self.app.pm.project.status = {"JobStatus": "Concluso", "CompletionPercentage": 100, "Error": ""}
        self.assertTrue(routes.job_status(self.rt, self.app, job)["done"])
        start()

    def test_ai_error_string_is_failure(self):
        self.clip.transcribe_result = "Package missing"
        self.code(E.CALL_FAILED, self.wf, "ai_ops", op="transcribe", target=self.ch, dry_run=False)
        self.assertEqual(self.rt.jobs, {})

    def test_slate_uses_constant(self):
        self.wf("ai_ops", op="slate", target=self.ch, dry_run=False)
        self.assertEqual(self.clip.slate, 3.0)

    def test_social_reformat(self):
        main = self.app.pm.project.cur
        main.video += [Item("1"), Item("2")]
        res = self.wf("social_reformat", dry_run=False)
        new = self.app.pm.project.cur
        self.assertIsNot(new, main)
        self.assertEqual(new.settings["timelineResolutionHeight"], "1920")
        self.assertEqual(main.settings, {"useCustomSettings": "0"})
        self.assertEqual((len(res["smart_reframe_jobs"]), len(res["pending_items"])), (1, 1))


class KnowledgeTests(Base):
    def test_pages_recipes_quirks(self):
        self.assertTrue({"media", "cut", "edit", "fusion", "color", "fairlight", "deliver", "photo", "ai"} <= set(knowledge.pages()))
        ids = [q["id"] for q in knowledge.quirks()]
        self.assertEqual(len(ids), len(set(ids)))
        for name in list(knowledge.pages()) + list(knowledge.recipes()):
            self.assertIn("markdown", knowledge.lookup(self.rt.index, name), name)

    def test_lookups(self):
        for topic, key in (("", "pages"), ("quirks", "quirks"), ("docs", "sections"), ("scripting#markers", "text"),
                           ("Timeline", "methods"), ("Timeline.AddMarker", "method"), ("ClipInfo", "typed_dict"),
                           ("TextPlus", "fusion_tool")):
            self.assertIn(key, knowledge.lookup(self.rt.index, topic), topic)

    def test_every_mapped_feature_explains_itself(self):
        for f in self.rt.index.map["features"]:
            self.assertTrue(knowledge.lookup(self.rt.index, f["feature"]).get("topic"), f["feature"])

    def test_guides_only_name_real_tools_and_quirks(self):
        tools = {t.name for t in asyncio.run(server.mcp.list_tools())}
        ids = {q["id"] for q in knowledge.quirks()}
        for name, md in {**knowledge.pages(), **knowledge.recipes()}.items():
            for used in re.findall(r"`(\w+)\(\w+=", md):
                self.assertIn(used, tools, f"{name}: {used}")
            for line in re.findall(r"guide\('quirks'\): ([^.]*)\.", md):
                for q in line.replace("\n", " ").split(","):
                    self.assertIn(q.strip(), ids, name)


class ServerTests(Base):
    def setUp(self):
        super().setUp()
        old = server.STATE._rt
        server.STATE._rt = self.rt
        self.addCleanup(setattr, server.STATE, "_rt", old)
        self.item = Item("shot")
        self.app.pm.project.cur.video.append(self.item)
        self.clip = Clip("A.mov")
        self.app.pm.project.pool.root.clips.append(self.clip)
        self.h = self.rt.handles.register(self.item, "TimelineItem")

    def tool(self, name, **args):
        out = asyncio.run(server.mcp.call_tool(name, args))
        content = out[0] if isinstance(out, tuple) else out
        return content, json.loads(next(c.text for c in content if c.type == "text"))

    def test_every_tool_answers(self):
        cases = {
            "status": {}, "capabilities": {"query": "marker"}, "api_describe": {"target": "Timeline.AddMarker"},
            "call": {"handle": "timeline", "method": "GetName"},
            "batch": {"calls": [{"handle": "timeline", "method": "GetName"}]}, "state_snapshot": {"depth": 2},
            "find": {"kind": "items"}, "fusion_catalog": {"query": "text"},
            "fusion_call": {"op": "list_tools", "target": {"item": self.h}}, "effects": {"action": "list"},
            "grade": {"action": "describe", "params": {"item": self.h}},
            "import_assets": {"kind": "media", "params": {"paths": []}},
            "render_and_verify": {"action": "prepare", "params": {}}, "export_frame": {}, "project_backup": {},
            "async_jobs": {}, "guide": {"topic": "color"}, "rough_cut": {"cuts": [{"clip": "A.mov", "in": 0, "out": 5}]},
            "markers_bulk": {"action": "list"}, "titles": {"text": "x"}, "captions": {},
            "multicam": {"action": "create", "clips": ["A.mov", "A.mov"]}, "audio_cleanup": {"action": "modes"},
            "ai_ops": {"op": "scene_cuts"}, "social_reformat": {}}
        names = {t.name for t in asyncio.run(server.mcp.list_tools())}
        self.assertEqual(names - set(cases), {"command"})
        for name, args in cases.items():
            _, data = self.tool(name, **args)
            self.assertTrue(data.get("ok"), f"{name}: {data}")

    def test_command_and_script_are_off(self):
        self.assertEqual(self.tool("command")[1]["error"]["code"], E.FEATURE_DISABLED)
        self.assertNotIn("script", {t.name for t in asyncio.run(server.mcp.list_tools())})

    def test_export_frame_returns_picture(self):
        content, _ = self.tool("export_frame")
        self.assertIn("image", [c.type for c in content])

    def test_errors_are_data(self):
        _, data = self.tool("call", handle="nope", method="GetName")
        self.assertEqual(data["error"]["code"], E.HANDLE_UNKNOWN)

    def test_find_every_kind(self):
        for kind in ("clips", "folders", "timelines", "items", "markers", "render_jobs", "render_presets", "color_groups",
                     "projects"):
            self.assertTrue(self.tool("find", kind=kind)[1]["ok"], kind)

    def test_annotations_and_descriptions(self):
        for t in asyncio.run(server.mcp.list_tools()):
            self.assertIsNotNone(t.annotations, t.name)
            self.assertGreater(len(t.description or ""), 60, t.name)

    def test_script_tool_confirms_and_backs_up(self):
        self.confirmed(lambda t: server._script(self.rt, self.app, "result = project.GetName()", t))
        self.assertEqual(len(self.app.pm.exports), 1)

    def test_resources_and_prompts(self):
        for uri in ("resolve-studio://overview", "resolve-studio://quirks", "resolve-studio://pages/edit",
                    "resolve-studio://recipes/captions", "resolve-studio://api/Timeline"):
            self.assertTrue(asyncio.run(server.mcp.read_resource(uri)), uri)
        self.assertEqual(len(asyncio.run(server.mcp.list_prompts())), 3)


class HarnessTests(Base):
    """The live-test program, run against the fake."""

    def harness(self, project):
        self.app.pm.project.name = project
        h = livetest.Harness(False, [], self.rt)
        media = self.rt.config.subdir("in") / "t.mov"
        media.write_text("x")
        h._media = lambda: media
        return h

    def test_all_groups_pass(self):
        h = self.harness(livetest.PROJECT)
        for g in ("g0", "g1", "g2", "g3", "g4", "g5", "g6"):
            getattr(h, g)()
        bad = [(r["test"], r["result"], r.get("error")) for r in h.results if r["result"] != "PASS"]
        self.assertEqual([b[0] for b in bad], ["index loaded"], bad)  # the synthetic index is small on purpose
        self.assertIn("Totals (computed)", h.report().read_text(encoding="utf-8"))

    def test_refuses_other_projects(self):
        h = self.harness("Client film")
        for g in ("g2", "g4", "g5"):
            getattr(h, g)()
        pr = self.app.pm.project
        self.assertEqual((len(pr.timelines), pr.cur.markers, pr.pool.root.clips), (1, {}, []))

    def test_needs_yes(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(livetest.main([]), 2)


class RepoTests(unittest.TestCase):
    def test_no_vendor_files(self):
        root = Path(__file__).parents[1]
        bad = [p for p in root.rglob("*") if ".venv" not in p.parts and (
            p.suffix.lower() in (".dll", ".drp", ".mcpb") or p.name == "DaVinciResolveScript.pyi")]
        self.assertEqual(bad, [])

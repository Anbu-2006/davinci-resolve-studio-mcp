"""Core engine: index, validation, handles, safety, connection."""
import tempfile
import time
import unittest
from pathlib import Path

from resolve_studio_mcp import errors as E
from resolve_studio_mcp import indexer
from resolve_studio_mcp.config import Config
from resolve_studio_mcp.connection import Connection
from resolve_studio_mcp.validation import bind_arguments, validate_call

from .fake_resolve import App, Clip, Timeline, make_runtime


class Base(unittest.TestCase):
    def setUp(self):
        self.rt, self.app = make_runtime()
        self.addCleanup(self.rt.conn.shutdown)

    def code(self, code, fn, *a, **k):
        with self.assertRaises(E.ResolveStudioError) as cm:
            fn(*a, **k)
        self.assertEqual(cm.exception.code, code, cm.exception.message)
        return cm.exception

    def call(self, *a, **k):
        return self.rt.invoke_sync(self.app, *a, **k)

    def confirmed(self, fn):
        token = self.code(E.CONFIRMATION_REQUIRED, fn, None).extra["confirm_token"]
        return fn(token)


class IndexTests(Base):
    def test_literal_alias_values(self):
        self.assertEqual(self.rt.index.literals["TrackType"], ["video", "audio", "subtitle"])
        self.code(E.BAD_ARGUMENTS, validate_call, self.rt.index, "Timeline", "GetTrackCount", ["vidio"])

    def test_docs_and_mentions(self):
        self.assertIn("scripting#markers", self.rt.index.method("Timeline", "AddMarker")["readme_sections"])
        self.assertTrue(any(h["type"] == "doc" for h in self.rt.index.search("DCTL small program")))

    def test_added_version_and_fusion(self):
        self.assertEqual(self.rt.index.method("Timeline", "DetectSceneCuts")["added_in"], "21.2")
        self.assertEqual(self.rt.index.fusion_tools["TextPlus"]["controls"][0]["ids"], ["Size"])

    def test_old_index_is_rebuilt(self):
        self.assertEqual(self.rt.index.data["format"], indexer.INDEX_FORMAT)

    def test_risk(self):
        for name, risk in (("GetName", "safe"), ("SetName", "write"), ("DeleteClips", "destructive"),
                           ("StartRendering", "destructive"), ("RippleDeleteSilence", "destructive")):
            self.assertEqual(indexer.classify_risk(name), risk)


class ValidationTests(Base):
    def test_arity_and_type(self):
        self.code(E.BAD_ARGUMENTS, validate_call, self.rt.index, "Timeline", "SetName", [])
        self.code(E.BAD_ARGUMENTS, validate_call, self.rt.index, "Timeline", "SetName", ["a", "b"])
        self.code(E.BAD_ARGUMENTS, validate_call, self.rt.index, "Timeline", "SetName", [5])

    def test_handle_and_const_pass(self):
        validate_call(self.rt.index, "Project", "SetCurrentTimeline", [{"$handle": "timeline"}])
        validate_call(self.rt.index, "Timeline", "Export", ["f", {"$const": "EXPORT_OTIO"}, {"$const": "EXPORT_NONE"}])
        self.code(E.BAD_ARGUMENTS, validate_call, self.rt.index, "Project", "SetCurrentTimeline", ["text"])

    def test_kwargs(self):
        m = self.rt.index.method("Timeline", "AddMarker")
        self.assertEqual(bind_arguments(m, [1], {"color": "Red"}), [1, "Red"])
        self.code(E.BAD_ARGUMENTS, bind_arguments, m, [1], {"nope": 1})


class HandleTests(Base):
    def test_relocates_after_stale_object(self):
        h = self.rt.handles.register(self.app.pm.project.cur, "Timeline")
        self.rt.handles._entries[h].obj = object()
        self.assertIs(self.rt.handles.get(h, self.app)[0], self.app.pm.project.cur)

    def test_deleted_is_stale(self):
        h = self.rt.handles.register(Timeline("gone"), "Timeline")
        self.rt.handles._entries[h].obj = object()
        self.code(E.HANDLE_STALE, self.rt.handles.get, h, self.app)

    def test_unknown(self):
        self.code(E.HANDLE_UNKNOWN, self.rt.handles.get, "tl:none", self.app)


class InvokeTests(Base):
    def test_verified(self):
        self.assertEqual(self.call("timeline", "SetName", ["New"])["verify"]["status"], "verified")

    def test_silent_failure(self):
        self.app.pm.project.cur.drop_name = True
        self.assertEqual(self.call("timeline", "SetName", ["New"])["verify"]["status"], "silent_failure")

    def test_unknown_and_undocumented(self):
        self.code(E.METHOD_UNKNOWN, self.call, "timeline", "NoSuch")
        self.code(E.UNDOCUMENTED_BLOCKED, self.call, "timeline", "GetMarkers")

    def test_destructive_needs_token_and_makes_backup(self):
        def go(tok):
            return self.call("project", "DeleteAllRenderJobs", [], confirm_token=tok)
        self.code(E.CONFIRMATION_REQUIRED, go, None)
        self.assertEqual(self.app.pm.project.jobs_deleted, 0)
        res = self.confirmed(go)
        self.assertEqual(self.app.pm.project.jobs_deleted, 1)
        self.assertTrue(Path(res["backup"]["path"]).is_file())

    def test_no_backup_means_no_action(self):
        self.app.pm.ExportProject = lambda *a: False
        self.code(E.CALL_FAILED, self.confirmed, lambda t: self.call("project", "DeleteAllRenderJobs", [], confirm_token=t))
        self.assertEqual(self.app.pm.project.jobs_deleted, 0)

    def test_token_is_single_use_and_bound_to_request(self):
        tok = self.code(E.CONFIRMATION_REQUIRED, self.call, "pm", "DeleteProject", ["A"]).extra["confirm_token"]
        self.code(E.TOKEN_INVALID, self.call, "pm", "DeleteProject", ["B"], confirm_token=tok)
        self.code(E.TOKEN_INVALID, self.call, "pm", "DeleteProject", ["A"], confirm_token=tok)
        self.assertEqual(self.app.pm.deleted, [])

    def test_token_expires(self):
        self.rt.config.token_ttl = -1
        tok = self.code(E.CONFIRMATION_REQUIRED, self.call, "pm", "DeleteProject", ["A"]).extra["confirm_token"]
        self.code(E.TOKEN_INVALID, self.call, "pm", "DeleteProject", ["A"], confirm_token=tok)

    def test_project_allowlist(self):
        self.rt.config.projects = ["OTHER"]
        self.code(E.PROJECT_NOT_ALLOWED, self.call, "timeline", "SetName", ["x"])
        self.call("timeline", "GetName")

    def test_write_path_allowlist(self):
        bad = "C:/Windows/x.otio" if Path("C:/").exists() else "/etc/x.otio"
        self.code(E.PATH_NOT_ALLOWED, self.call, "timeline", "Export",
                  [bad, {"$const": "EXPORT_OTIO"}, {"$const": "EXPORT_NONE"}])

    def test_bad_const(self):
        self.code(E.BAD_ARGUMENTS, self.call, "timeline", "Export",
                  [str(self.rt.config.output_dir / "a"), {"$const": "NOPE"}, {"$const": "EXPORT_NONE"}])

    def test_srt_append_refused(self):
        clip = Clip("subs.srt")
        clip.type = "Subtitle"
        self.app.pm.project.pool.root.clips.append(clip)
        h = self.rt.handles.register(clip, "MediaPoolItem")
        self.code(E.BAD_ARGUMENTS, self.call, "pool", "AppendToTimeline", [[{"mediaPoolItem": {"$handle": h}}]])
        self.assertEqual(self.app.pm.project.cur.video, [])

    def test_dry_run_touches_nothing(self):
        self.assertTrue(self.call("pm", "DeleteProject", ["A"], preview_only=True)["dry_run"])
        self.assertEqual(self.app.pm.deleted, [])


class BatchTests(Base):
    def batch(self, calls, tok=None, dry=False):
        return self.rt.batch_sync(self.app, calls, True, tok, dry)

    def test_ref(self):
        out = self.batch([{"handle": "pool", "method": "CreateEmptyTimeline", "args": ["B"]},
                          {"handle": "$ref:0.result", "method": "SetName", "args": ["C"]}])
        self.assertTrue(out["ok"], out)
        self.assertEqual(self.app.pm.project.timelines[-1].name, "C")

    def test_one_token_one_backup(self):
        calls = [{"handle": "pm", "method": "DeleteProject", "args": [n]} for n in "AB"]
        self.confirmed(lambda t: self.batch(calls, t))
        self.assertEqual((self.app.pm.deleted, len(self.app.pm.exports)), (["A", "B"], 1))

    def test_changing_kwargs_after_approval_is_refused(self):
        tok = self.code(E.CONFIRMATION_REQUIRED, self.batch,
                        [{"handle": "pm", "method": "DeleteProject", "kwargs": {"name": "A"}}]).extra["confirm_token"]
        self.code(E.TOKEN_INVALID, self.batch, [{"handle": "pm", "method": "DeleteProject", "kwargs": {"name": "B"}}], tok)
        self.assertEqual(self.app.pm.deleted, [])

    def test_stops_on_error(self):
        out = self.batch([{"handle": "timeline", "method": "Nope"}, {"handle": "timeline", "method": "SetName", "args": ["Z"]}])
        self.assertFalse(out["ok"])
        self.assertEqual(self.app.pm.project.cur.name, "Main")


class ConnectionTests(unittest.TestCase):
    def conn(self, factory, **k):
        c = Connection(Config(output_dir=Path(tempfile.mkdtemp()), **k), factory)
        self.addCleanup(c.shutdown)
        return c

    def test_not_studio(self):
        with self.assertRaises(E.ResolveStudioError) as cm:
            self.conn(lambda: App(product="DaVinci Resolve")).call(lambda a: 1)
        self.assertEqual(cm.exception.code, E.NOT_STUDIO)

    def test_unreachable(self):
        with self.assertRaises(E.ResolveStudioError) as cm:
            self.conn(lambda: None).call(lambda a: 1)
        self.assertIn(cm.exception.code, (E.RESOLVE_NOT_RUNNING, E.SCRIPTING_UNAVAILABLE))

    def test_timeout_marks_busy_then_recovers(self):
        c = self.conn(App)
        with self.assertRaises(E.ResolveStudioError) as cm:
            c.call(lambda a: time.sleep(0.6), timeout=0.1)
        self.assertEqual(cm.exception.code, E.TIMEOUT)
        with self.assertRaises(E.ResolveStudioError) as cm:
            c.call(lambda a: 1)
        self.assertEqual(cm.exception.code, E.RESOLVE_BUSY)
        time.sleep(0.8)
        self.assertEqual(c.call(lambda a: 1), 1)

    def test_launch_is_off(self):
        with self.assertRaises(E.ResolveStudioError) as cm:
            self.conn(App).launch()
        self.assertEqual(cm.exception.code, E.FEATURE_DISABLED)

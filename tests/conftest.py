from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import engine, registry, server
from resolve_studio_mcp.config import TOOLSETS, Config
from resolve_studio_mcp.engine import Runtime
from resolve_studio_mcp.index import CapabilityIndex
from resolve_studio_mcp.indexer import source_stamp

from .fake_resolve import SHAPE, App

engine.SETTLE_SECONDS = 0.0  # the stand-in has no late values unless a test makes one: read again without waiting


@pytest.fixture(scope="session")
def index(tmp_path_factory: pytest.TempPathFactory) -> CapabilityIndex:
    """Resolve's real API file if it is on this PC (then every argument type is checked too), otherwise an empty index."""
    return CapabilityIndex.load(tmp_path_factory.mktemp("index")) if source_stamp() else CapabilityIndex({})


@pytest.fixture(scope="session")
def documented_api_methods(index: CapabilityIndex) -> set[str]:
    """Installed declarations plus documented, guarded calls for alternate Resolve versions."""
    if not index.available:
        return {f"{cls}.{method}" for cls, methods in SHAPE.items() if not cls.startswith("_") for method in methods}
    declared = {f"{cls}.{m['name']}" for cls, info in index.classes.items() for m in info.get("methods", [])}
    legacy = {f"ProjectManager.{m}" for m in ("GetCurrentDatabase", "GetDatabaseList", "SetCurrentDatabase")}
    modern = {f"ProjectManager.{m}" for m in ("GetCurrentProjectLibrary", "GetProjectLibraryList", "SetCurrentProjectLibrary")}
    assert legacy <= declared or modern <= declared, ("Incomplete project library API", sorted(declared & (legacy | modern)))
    compatible = legacy | modern  # pre-21.2.1 and 21.2.1+ have different library methods
    if "TimelineItem.SetRightOffset" in declared and not modern <= declared:
        compatible.add("TimelineItem.SetEnd")  # generated titles on older builds use the source-offset fallback
    return declared | compatible


class Box:
    """A server on a fake Resolve. call() returns the answer as a dict."""

    def __init__(self, tmp: Path, index: CapabilityIndex, app: App | None = None, **cfg: Any) -> None:
        self.app = app or App()
        options: dict[str, Any] = {
            "projects": ["MCP_TEST"],
            "toolsets": TOOLSETS,
            "enable_script": True,
            "enable_ui": True,
            "enable_ui_look": True,
            "enable_diag": True,
            "call_timeout": 20.0,
            **cfg,
        }
        self.config = Config(output_dir=tmp / "out", data_dir=tmp / "data", allowed_dirs=[tmp], **options)
        self.rt = Runtime(self.config, index, lambda: self.app)
        self.rt.window = lambda title, text: ("cannot", "")  # tests never open a real window
        self.server = server.build(self.config, self.rt)
        self.tmp = tmp

    def raw(self, name: str, /, **args: Any) -> Any:
        return asyncio.run(self.server.call_tool(name, args))

    def envelope(self, name: str, /, **args: Any) -> dict[str, Any]:
        """The answer exactly as an AI app gets it."""
        out = self.raw(name, **args)
        data = json.loads(next(c.text for c in out.content if c.type == "text"))
        assert bool(out.isError) == (not data["ok"]), "isError must match ok"
        data["_images"] = [c for c in out.content if c.type == "image"]
        data["_links"] = [c for c in out.content if c.type == "resource_link"]
        return data

    def yes(self) -> Box:
        """The person at the computer says yes in the approval window (for final renders and work sessions)."""
        from resolve_studio_mcp import approval

        self.rt.window = lambda title, text: ("yes", approval.IN_WINDOW)
        return self

    def tl(self) -> str:
        return f"tl:{self.app.project.current.uid}" if self.app.project and self.app.project.current else ""

    def title(self) -> str:
        """A Text+ above the first clip; its handle."""
        tl = self.app.project.current
        tl.tc = "01:10:00:00"  # at the end, so that nothing is cut
        it = tl.InsertFusionTitleIntoTimeline("Text+")
        tl.tc = "01:00:00:00"
        tl.tracks["video"][0].remove(it)
        tl.AddTrack("video")
        it.start, it.track = tl.GetStartFrame() + 500, ("video", len(tl.tracks["video"]))
        tl.tracks["video"][-1].append(it)
        return f"ti:{it.uid}"

    def full(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Add the timeline handle, as an AI would."""
        spec = self.server.specs.get(name)
        if spec and spec.write and spec.on_timeline:
            which = args.get("timeline", "current")
            if which == "current":
                args = {**args, "timeline": self.tl()}
            elif not which.startswith("tl:") and which:
                args = {**args, "timeline": next((f"tl:{t.uid}" for t in self.app.project.timelines if t.name == which), which)}
            if not args["timeline"]:
                args.pop("timeline")
        return args

    def call(self, name: str, /, **args: Any) -> dict[str, Any]:
        """Dry run, then the real run with its token; the result is flattened. confirm=True stands for the user's agreement."""
        agreed = args.pop("confirm", False)
        args = self.full(name, args)
        data = self.envelope(name, **args)
        for _ in range(3):
            token = data.get("confirm_token")
            if not token:
                break
            if data.get("destructive") and not agreed:
                preview = data.get("result", {}).get("plan") or data.get("error", {}).get("preview")
                data = {
                    **data,
                    "ok": False,
                    "needs_confirm": True,
                    "error": {"code": "CONFIRMATION_REQUIRED", "message": "asked", "fix": "Ask the user.", "preview": preview},
                }
                break
            data = self.envelope(name, **args, dry_run=False, confirm_token=token)
        outer = {k: v for k, v in data.items() if k != "result"}
        inner = data.get("result")
        return {**outer, **inner, "_status": data.get("status")} if isinstance(inner, dict) else {**outer, "result": inner}

    def code(self, name: str, /, **args: Any) -> str:
        data = self.call(name, **args)
        assert not data["ok"], data
        err = data["error"]
        assert err["message"] and err["fix"] and err["fix"].strip().endswith(".") and "\n" not in err["fix"], err
        return err["code"]

    def changes(self) -> list[str]:
        """Calls that changed or wrote something, without the automatic save and backup."""
        from resolve_studio_mcp.indexer import classify_risk

        return [
            n
            for n, _ in self.app.log
            if classify_risk(n.split(".")[1]) not in ("safe", "nav")
            and n not in ("ProjectManager.SaveProject", "ProjectManager.ExportProject", "Timeline.Export")
        ]

    def item(self, n: int = 0) -> str:
        return self.call("get_timeline")["tracks"]["video"][0]["items"][n]["handle"]

    def photo(self) -> str:
        return self.call("get_photos", album="current")["items"][0]["handle"]


@pytest.fixture(autouse=True)
def no_real_screen(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """No test may press a key or click on this computer."""
    from resolve_studio_mcp import screen

    from .fake_resolve import FakeWindow

    FakeWindow.open_dialog, FakeWindow.in_front, FakeWindow.log, FakeWindow.on_choose = "", True, [], None
    monkeypatch.setattr(screen, "Window", FakeWindow)
    monkeypatch.setattr("resolve_studio_mcp.wincap.capture", FakeWindow.picture)  # never a picture of this computer's screen
    monkeypatch.setattr("resolve_studio_mcp.screencap.foreground", lambda: 0)  # DXGI capture never sees a front Resolve in tests
    monkeypatch.setattr("resolve_studio_mcp.dispatch.scripts_folder", lambda: tmp_path / "ResolveScripts")
    return FakeWindow


@pytest.fixture
def box(tmp_path: Path, index: CapabilityIndex) -> Any:
    made: list[Box] = []

    def make(app: App | None = None, **cfg: Any) -> Box:
        while len(made) > 3:  # tests that make a server per case: close the old ones, or hundreds of threads stay open
            old = made.pop(0)
            old.rt.conn.shutdown()
            old.rt.journal.close()
        made.append(Box(tmp_path, index, app, **cfg))
        return made[-1]

    yield make
    for b in made:
        b.rt.conn.shutdown()
        b.rt.journal.close()


@pytest.fixture(scope="session")
def specs() -> dict[str, registry.ToolSpec]:
    return registry.load_all()

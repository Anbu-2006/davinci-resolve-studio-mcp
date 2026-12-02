from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import registry, server
from resolve_studio_mcp.config import TOOLSETS, Config
from resolve_studio_mcp.engine import Runtime
from resolve_studio_mcp.index import CapabilityIndex
from resolve_studio_mcp.indexer import source_stamp

from .fake_resolve import App


@pytest.fixture(scope="session")
def index(tmp_path_factory: pytest.TempPathFactory) -> CapabilityIndex:
    """Resolve's real API file if it is on this PC (then every argument type is checked too), otherwise an empty index."""
    return CapabilityIndex.load(tmp_path_factory.mktemp("index")) if source_stamp() else CapabilityIndex({})


class Box:
    """A server on a fake Resolve. call() returns the answer as a dict."""

    def __init__(self, tmp: Path, index: CapabilityIndex, app: App | None = None, **cfg: Any) -> None:
        self.app = app or App()
        options: dict[str, Any] = {
            "projects": ["MCP_TEST"],
            "toolsets": TOOLSETS,
            "allow_raw": True,
            "enable_script": True,
            "enable_ui": True,
            "call_timeout": 20.0,
            **cfg,
        }
        self.config = Config(output_dir=tmp / "out", data_dir=tmp / "data", allowed_dirs=[tmp], **options)
        self.rt = Runtime(self.config, index, lambda: self.app)
        self.server = server.build(self.config, self.rt)
        self.tmp = tmp

    def raw(self, name: str, /, **args: Any) -> Any:
        return asyncio.run(self.server.call_tool(name, args))

    def call(self, name: str, /, **args: Any) -> dict[str, Any]:
        out = self.raw(name, **args)
        data = json.loads(next(c.text for c in out.content if c.type == "text"))
        data["_images"] = [c for c in out.content if c.type == "image"]
        return data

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
            if classify_risk(n.split(".")[1]) not in ("safe", "nav") and n not in ("ProjectManager.SaveProject", "ProjectManager.ExportProject")
        ]

    def item(self, n: int = 0) -> str:
        return self.call("get_timeline")["tracks"]["video"][0]["items"][n]["handle"]

    def photo(self) -> str:
        return self.call("get_photos", album="current")["items"][0]["handle"]


@pytest.fixture
def box(tmp_path: Path, index: CapabilityIndex) -> Any:
    made: list[Box] = []

    def make(app: App | None = None, **cfg: Any) -> Box:
        made.append(Box(tmp_path, index, app, **cfg))
        return made[-1]

    yield make
    for b in made:
        b.rt.conn.shutdown()


@pytest.fixture(scope="session")
def specs() -> dict[str, registry.ToolSpec]:
    return registry.load_all()

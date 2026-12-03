"""C5, second half: the inputs of Fusion tools that the written reference does not describe.

Each tool is added to a scratch composition on a clip of MCP_TEST, its inputs are read, and it is deleted again. One call per tool with
its own time limit; the result is saved after every tool, so a run that was stopped goes on where it was.

    python tools/catalog/fusion_inputs.py            # only tools without a description
    python tools/catalog/fusion_inputs.py --all      # every tool
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from base import ROOT  # noqa: E402

from resolve_studio_mcp.config import Config  # noqa: E402
from resolve_studio_mcp.connection import Connection  # noqa: E402
from resolve_studio_mcp.errors import ResolveError  # noqa: E402

PROJECT = os.environ.get("RSMCP_LIVETEST_PROJECT", "MCP_TEST")
COMP = "RSMCP catalog"
SECONDS = 25.0
FACTS = {
    "INPS_ID": "id",
    "INPS_Name": "name",
    "INPS_DataType": "type",
    "INPID_InputControl": "control",
    "INPN_MinAllowed": "min",
    "INPN_MaxAllowed": "max",
    "INPN_MinScale": "soft_min",
    "INPN_MaxScale": "soft_max",
    "INPB_Integer": "integer",
    "INPN_Default": "default",
    "INPS_DefaultText": "default_text",
}
# These open a file window or wait for something outside; they are not added.
SKIP = {"Loader": "opens a file window", "Saver": "opens a file window", "MediaIn": "belongs to the clip", "MediaOut": "belongs to the clip"}


def scratch(app: Any) -> Any:
    """The composition RSMCP catalog on the first clip of the open timeline, made if it is not there."""
    p = app.GetProjectManager().GetCurrentProject()
    if p is None or p.GetName() != PROJECT:
        raise SystemExit(f"Open the project {PROJECT} first.")
    tl = p.GetCurrentTimeline()
    if tl is None or not tl.GetName().startswith("RSMCP"):
        raise SystemExit("Open a timeline whose name starts with RSMCP first.")
    item = tl.GetItemListInTrack("video", 1)[0]
    names = list(item.GetFusionCompNameList() or [])
    if COMP not in names:
        before = set(names)
        item.AddFusionComp()
        new = next(n for n in item.GetFusionCompNameList() if n not in before)
        item.RenameFusionCompByName(new, COMP)
    return item.GetFusionCompByName(COMP)


def tools_in(comp: Any) -> dict[str, Any]:
    return {t.GetAttrs()["TOOLS_Name"]: t for t in (comp.GetToolList(False) or {}).values()}


def read_tool(app: Any, tool_id: str) -> dict[str, Any]:
    comp = scratch(app)
    before = set(tools_in(comp))
    tool = comp.AddTool(tool_id, -32768, -32768)
    try:
        if tool is None:
            return {"added": False}
        inputs = []
        for i in (tool.GetInputList() or {}).values():
            a = i.GetAttrs() or {}
            row = {name: a[key] for key, name in FACTS.items() if key in a and isinstance(a[key], (str, int, float, bool))}
            if row.get("id"):
                inputs.append(row)
        return {"added": True, "name": tool.GetAttrs().get("TOOLS_Name", ""), "inputs": inputs}
    finally:
        for name, t in tools_in(comp).items():  # some tools bring helpers with them
            if name not in before:
                t.Delete()


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--all", action="store_true", help="every tool, also those with a description")
    ap.add_argument("--limit", type=int, default=0, help="at most this many tools in this run")
    args = ap.parse_args()
    conn = Connection(Config.from_env())
    try:
        version = conn.call(lambda app: app.GetVersionString(), "version", 30)
        folder = ROOT / ".inventory" / version
        diff = json.loads((folder / "fusion_diff.json").read_text(encoding="utf-8"))
        wanted = list(diff["only_in_resolve"])
        if args.all:
            import tempfile

            from resolve_studio_mcp.index import CapabilityIndex

            wanted += sorted(CapabilityIndex.load(Path(tempfile.mkdtemp()) / "index").fusion_tools)
        file = folder / "fusion_inputs.json"
        done: dict[str, Any] = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
        todo = [t for t in wanted if t not in done and t not in SKIP]
        start = set(conn.call(lambda app: tools_in(scratch(app)), "scratch", 40))
        for n, tool_id in enumerate(todo[: args.limit or None], 1):
            try:
                done[tool_id] = conn.call(lambda app, t=tool_id: read_tool(app, t), tool_id, SECONDS)
            except ResolveError as exc:
                done[tool_id] = {"added": False, "error": f"{exc.code}: {exc}"[:160]}
                if exc.code in ("TIMEOUT", "RESOLVE_BUSY", "RESOLVE_NOT_RUNNING"):
                    print(f"stopped at {tool_id}: {exc.code}")
                    file.write_text(json.dumps(done, indent=1), encoding="utf-8")
                    return 1
            except Exception as exc:  # noqa: BLE001 - one tool must not stop the rest
                done[tool_id] = {"added": False, "error": f"{type(exc).__name__}: {exc}"[:160]}
            file.write_text(json.dumps(done, indent=1), encoding="utf-8")
            if n % 25 == 0:
                print(f"{n} of {len(todo)}")
        left = set(conn.call(lambda app: tools_in(scratch(app)), "scratch", 40))
        added = [t for t in done.values() if t.get("added")]
        print(f"tools read: {len(added)}, not added: {len(done) - len(added)}, inputs: {sum(len(t['inputs']) for t in added)}")
        print("scratch composition is as before:", left == start, sorted(left - start)[:5])
        print("not added:", [f"{k} ({v.get('error', 'Fusion said no')})" for k, v in done.items() if not v.get("added")][:30])
    finally:
        conn.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

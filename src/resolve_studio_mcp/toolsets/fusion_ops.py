"""Reading and writing Fusion compositions. Fusion objects are not part of Resolve's API file, so they are checked here."""

from __future__ import annotations

from typing import Any

from ..engine import Ctx, same
from ..errors import ResolveError, need
from ..safety import SCRIPT_INPUTS


def tools_of(comp: Any) -> dict[str, Any]:
    raw = comp.GetToolList(False) or {}
    out = {}
    for t in raw.values() if isinstance(raw, dict) else raw:
        attrs = t.GetAttrs() or {}
        out[attrs.get("TOOLS_Name") or str(t)] = t
    return out


def tool_named(comp: Any, name: str) -> Any:
    tools = tools_of(comp)
    need(name in tools, "NOT_FOUND", f"There is no Fusion tool named '{name}'. Tools here: {sorted(tools)[:40]}.")
    return tools[name]


def reg_id(tool: Any) -> str | None:
    return (tool.GetAttrs() or {}).get("TOOLS_RegID")


def plain(v: Any) -> Any:
    if isinstance(v, (str, int, float, bool, type(None))):
        return v
    if isinstance(v, dict):
        return {str(k): plain(x) for k, x in v.items()}
    return [plain(x) for x in v] if isinstance(v, (list, tuple)) else str(v)


def same_value(want: Any, got: Any) -> bool:
    """Like same(), but a point written as [x, y] comes back as {1: x, 2: y, 3: 0}."""
    if isinstance(want, (list, tuple)) and isinstance(got, dict) and len(want) in (2, 3):
        flat = {int(k): v for k, v in got.items() if str(k) in "123"}
        return all(n in flat and same(v, flat[n]) for n, v in enumerate(want, 1))
    return same(want, got)


def read_input(tool: Any, input_id: str, time: float | None = None) -> Any:
    return tool.GetInput(input_id, time) if time is not None else tool.GetInput(input_id)


def write_input(tool: Any, input_id: str, value: Any, time: float | None = None) -> None:
    """SetInput, or item syntax for ids with dots. Never inside comp.Lock(): such values may not reach the picture."""
    try:
        result = tool.SetInput(input_id, value, time) if time is not None else tool.SetInput(input_id, value)
        if result is not False:
            return
    except Exception:  # noqa: BLE001
        if "." not in input_id:
            raise
    if time is None:
        tool[input_id] = value
    else:
        tool[input_id][time] = value


def set_inputs(c: Ctx, tool: Any, inputs: dict[str, Any], time: float | None = None) -> dict[str, Any]:
    """Write inputs one by one and read each back (Fusion ignores wrong ids and types without an error)."""
    blocked = [i for i in inputs if SCRIPT_INPUTS.search(i)]
    if blocked and not c.rt.config.enable_script:
        raise ResolveError(
            "FEATURE_DISABLED",
            f"These inputs can run code: {blocked}.",
            "Leave them out, or set RESOLVE_STUDIO_MCP_ENABLE_SCRIPT=1 and restart the server.",
        )
    out: dict[str, Any] = {}
    for input_id, value in inputs.items():
        before = read_input(tool, input_id, time)
        try:
            write_input(tool, input_id, value, time)
        except Exception as exc:  # noqa: BLE001
            out[input_id] = {"status": "refused", "reason": str(exc)[:200]}
            continue
        after = read_input(tool, input_id, time)
        if same_value(value, after):
            out[input_id] = {"status": "verified"}
        else:
            out[input_id] = {"status": "silent_failure" if same(before, after) else "mismatch", "now": plain(after)}
    return out


def set_title_text(c: Ctx, item: Any, text: str, style: dict[str, Any]) -> dict[str, Any]:
    comp = need(c.api(item, "TimelineItem.GetFusionCompByIndex", 1), "NOT_FOUND", "This title has no Fusion composition.")
    tool = next((t for t in tools_of(comp).values() if reg_id(t) == "TextPlus"), None)
    need(tool, "NOT_FOUND", "This title has no Text+ tool.", "Look inside it with get_fusion and change it with edit_fusion.")
    return set_inputs(c, tool, {**({"StyledText": text} if text else {}), **style})

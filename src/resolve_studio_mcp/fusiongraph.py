"""Fusion graphs from a description: nodes, connections, keys with easing, modifiers. Checked first, built in one undo step, read back.

The idea of a node graph as plain data comes from axcel-blade/DaVinci-Resolve-MCP, samuelgursky/davinci-resolve-mcp and
legionsound/open-fusion-mcp (see LICENSING.md); this code is our own.

spec = {"nodes": [{"name", "type", "inputs"?, "position"?}], "connections": [{"from", "to", "input"}], "keys": [{"node", "input", "keys", "replace"?}],
        "modifiers": [{"node", "input", "type", "name"?, "settings"?}], "output": "node that goes to MediaOut", "layout": "auto"}
A node without type is one that is there already. An input value {"expr": "time/10"} is an expression, {"polyline": [[x, y], ...]} an open line.
"""

from __future__ import annotations

import difflib
import re
import sys
import time
from collections import OrderedDict
from typing import Any

from . import ease
from .engine import Ctx
from .errors import ResolveError, need
from .fusion_build import value as as_text
from .toolsets.fusion_ops import plain, read_input, reg_id, same_value, set_inputs, tools_of

NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,60}")
BLOCKED = ("RunCommand", "Saver", "ExporterFBX", "uExport")  # they run programs or write files
FILE_TOOLS = ("Loader", "SurfaceAlembicMesh", "SurfaceFBXMesh", "uLoader", "OGrafLoader")  # they open a file window unless the comp is locked
SPLINE = "BezierSpline"
MODIFIERS = {
    "follower": "StyledTextFollower",
    "anim curves": "LUTLookup",
    "animcurves": "LUTLookup",
    "perturb": "PerturbNumber",
    "perturb point": "PerturbPoint",
    "shake": "Shake",
    "formula": "KD_TextFormula",
    "expression": "Expression",
}
PARTS = {"nodes", "connections", "keys", "modifiers", "output", "layout", "remove"}
CURVE_TOOLS = ("BezierSpline", "CubicSpline", "NaturalCubicSpline", "BSpline", "XYPath", "PolyPath", "LUTBezier")
MERGE = ("Background", "Foreground", "EffectMask")


def named(tool: Any) -> str:
    return str((tool.GetAttrs() or {}).get("TOOLS_Name"))


def known_inputs(c: Ctx, tool_type: str) -> set[str]:
    info = c.rt.index.fusion_tools.get(tool_type) or {}
    return {i for row in info.get("controls", []) for i in row.get("ids", [])}


def suggestion(word: str, options: Any) -> str:
    near = difflib.get_close_matches(word, list(options), 1, 0.6)
    return f" Did you mean {near[0]}?" if near else ""


def is_modifier(tool_type: str) -> bool:
    return tool_type in MODIFIERS.values() or tool_type.startswith(
        ("Perturb", "Publish", "Switch", "KD_Text", "KD_Number", "TextScramble", "TextTimer", "TimeCode", "Calculation", "StyledTextCLS")
    )


def kind(c: Ctx, tool_type: str) -> str:
    """The script ID of a tool type; for a wrong one the error says what is probably meant."""
    tools = c.rt.index.fusion_tools
    t = MODIFIERS.get(tool_type.lower(), tool_type)
    if not tools or t in tools or is_modifier(t) or t.startswith(("ofx.", "Fuse.")):
        return t
    by_name = {str(v.get("name", "")).lower(): k for k, v in tools.items()}
    if t.lower() in by_name:
        return str(by_name[t.lower()])
    fusion = c.api(c.app, "Resolve.Fusion")
    if fusion and fusion.FindReg(t):
        return t
    raise ResolveError("BAD_ARGUMENTS", f"There is no Fusion tool '{tool_type}'.{suggestion(t, tools)}", "Search the ID with fusion_tools.")


# ------------------------------------------------------------------------------------ checking
def check(c: Ctx, comp: Any, spec: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """The spec in one clean form, and warnings. Errors are raised before anything is changed."""
    need(isinstance(spec, dict) and spec, "BAD_ARGUMENTS", "spec is empty.")
    wrong = sorted(set(spec) - PARTS)
    need(not wrong, "BAD_ARGUMENTS", f"spec has no part {', '.join(wrong)}.", f"Parts: {', '.join(sorted(PARTS))}.")
    have = {n: str(reg_id(t)) for n, t in tools_of(comp).items()}
    types = dict(have)
    lower = {n.lower(): n for n in have}
    warnings: list[str] = []
    out: dict[str, Any] = {
        "nodes": [],
        "connections": [],
        "keys": [],
        "modifiers": [],
        "output": spec.get("output") or "",
        "remove": list(spec.get("remove") or []),
    }

    def there(name: Any, part: str) -> None:
        need(name in types, "NOT_FOUND", f"{part}: there is no node {name}.{suggestion(str(name), types)}")

    for n in spec.get("nodes") or []:
        need(isinstance(n, dict) and NAME.fullmatch(str(n.get("name", ""))), "BAD_ARGUMENTS", f"A node needs a name of letters, digits and _: {n}")
        extra = sorted(set(n) - {"name", "type", "inputs", "position"})
        need(not extra, "BAD_ARGUMENTS", f"Node {n['name']} has no part {', '.join(extra)}.")
        name, row = n["name"], {"name": n["name"], "inputs": dict(n.get("inputs") or {}), "new": False}
        if n.get("type"):
            t = kind(c, str(n["type"]))
            need(t not in BLOCKED or c.rt.config.enable_script, "FEATURE_DISABLED", f"{t} runs programs or writes files.", "Leave it out.")
            if have.get(name) != t:  # the same name and type: that tool is only changed
                need(
                    name.lower() not in lower,
                    "BAD_ARGUMENTS",
                    f"There is already a tool named {lower.get(name.lower())}; big and small letters do not count.",
                    "Use another name.",
                )
                lower[name.lower()] = name
                row |= {"type": t, "new": True}
                if n.get("position"):
                    need(isinstance(n["position"], list) and len(n["position"]) == 2, "BAD_ARGUMENTS", f"position of {name} is [x, y].")
                    row["position"] = n["position"]
            types[name] = t
        else:
            there(name, "nodes (without a type it must be there already)")
        out["nodes"].append(row)
    for m in spec.get("modifiers") or []:
        need(
            isinstance(m, dict) and {"node", "input", "type"} <= set(m) <= {"node", "input", "type", "name", "settings"},
            "BAD_ARGUMENTS",
            f"A modifier needs node, input and type: {m}",
        )
        there(m["node"], "modifiers")
        name = m.get("name") or f"{m['node']}_{m['input']}_mod".replace(".", "_")
        need(NAME.fullmatch(name), "BAD_ARGUMENTS", f"A name has letters, digits and _: {name}")
        need(name in have or name.lower() not in lower, "BAD_ARGUMENTS", f"There is already a tool named {name}.")
        lower[name.lower()] = name
        types[name] = kind(c, str(m["type"]))
        out["modifiers"].append(
            {"node": m["node"], "input": m["input"], "type": types[name], "name": name, "settings": dict(m.get("settings") or {})}
        )
    for k in spec.get("connections") or []:
        need(isinstance(k, dict) and {"from", "to", "input"} <= set(k), "BAD_ARGUMENTS", f"A connection needs from, to and input: {k}")
        there(k["from"], "connections")
        there(k["to"], "connections")
        need(k["from"] != k["to"], "BAD_ARGUMENTS", f"{k['from']} is connected to itself.")
        if types[k["to"]] == "Merge" and k["input"] not in MERGE:
            warnings.append(f"The inputs of a Merge are Background (yellow), Foreground (green) and EffectMask (blue), not {k['input']}.")
        out["connections"].append({"from": k["from"], "to": k["to"], "input": k["input"]})
    for k in spec.get("keys") or []:
        need(isinstance(k, dict) and {"node", "input", "keys"} <= set(k), "BAD_ARGUMENTS", f"keys need node, input and keys: {k}")
        there(k["node"], "keys")
        curves(k["keys"])
        out["keys"].append({"node": k["node"], "input": k["input"], "keys": k["keys"], "replace": bool(k.get("replace", True))})
    if out["output"]:
        there(out["output"], "output")
        need("MediaOut" in types.values(), "NOT_FOUND", "This composition has no MediaOut.")
    for name in out["remove"]:
        need(name in have, "NOT_FOUND", f"remove: there is no tool {name}.")
    used = (
        [(n["name"], i) for n in out["nodes"] for i in n["inputs"]]
        + [(k["node"], k["input"]) for k in out["keys"]]
        + [(m["name"], i) for m in out["modifiers"] for i in m["settings"]]
    )
    for name, i in used:
        ids = known_inputs(c, types[name])
        near = difflib.get_close_matches(i, sorted(ids), 1, 0.75) if ids and i not in ids else []
        if near:
            warnings.append(
                f"{name} ({types[name]}): the reference has no input '{i}'. Did you mean {near[0]}? A wrong input is noticed and taken back."
            )
    no_circle(out)
    return out, warnings


def no_circle(spec: dict[str, Any]) -> None:
    feeds: dict[str, set[str]] = {}
    for k in spec["connections"]:
        feeds.setdefault(k["to"], set()).add(k["from"])

    def reaches(a: str, goal: str, seen: frozenset[str]) -> bool:
        return any(x == goal or (x not in seen and reaches(x, goal, seen | {x})) for x in feeds.get(a, ()))

    for n in feeds:
        need(not reaches(n, n, frozenset()), "BAD_ARGUMENTS", f"The connections run in a circle through {n}.")


def curves(keys: Any) -> list[dict[float, dict[Any, Any]]]:
    """One spline for a number, two (x and y) for a point."""
    need(isinstance(keys, list) and keys, "BAD_ARGUMENTS", "keys is a list: [[frame, value, ease], ...].")
    if any(isinstance(k, (list, tuple)) and len(k) > 1 and isinstance(k[1], (list, tuple)) for k in keys):
        good = all(isinstance(k, (list, tuple)) and len(k) in (2, 3) and isinstance(k[1], (list, tuple)) and len(k[1]) == 2 for k in keys)
        need(good, "BAD_ARGUMENTS", "Keys of a point are [frame, [x, y], ease].")
        return [ease.table([[k[0], k[1][n], *k[2:]] for k in keys]) for n in (0, 1)]
    return [ease.table(keys)]


# ------------------------------------------------------------------------------------ keys
def close_enough(a: dict[float, dict[Any, Any]], b: dict[float, dict[Any, Any]]) -> tuple[bool, bool]:
    """(frames and values are the same, handles are the same)"""
    fa, fb = sorted(a), sorted(b)
    if len(fa) != len(fb) or any(abs(x - y) > 0.01 for x, y in zip(fa, fb, strict=True)):
        return False, False
    top = max([abs(float(k[1])) for k in a.values()] + [1e-6])
    values = all(abs(float(a[x][1]) - float(b[y][1])) <= 1e-4 + 1e-4 * top for x, y in zip(fa, fb, strict=True))
    handles = True
    for n, (x, y) in enumerate(zip(fa, fb, strict=True)):
        for h, inner in (("LH", n > 0), ("RH", n < len(fa) - 1)):
            if inner and h in a[x]:
                got = b[y].get(h)
                if not got or abs(a[x][h][1] - got[1]) > 0.02 or abs(a[x][h][2] - got[2]) > 1e-3 + 2e-3 * top:
                    handles = False
    return values, handles


def driver(tool: Any, input_id: str) -> Any:
    """The tool or modifier that is connected to an input, or None."""
    inp = tool[input_id]
    out = inp.GetConnectedOutput() if inp is not None else None
    return out.GetTool() if out else None


def settled(look: Any, seconds: float = 0.6) -> tuple[bool, bool]:
    """Look again for a moment: Fusion can need a little time after a change."""
    end = time.monotonic() + seconds
    found = look()
    while not all(found) and time.monotonic() < end:
        time.sleep(0.1)
        found = look()
    return found  # type: ignore[no-any-return]


def write_spline(c: Ctx, comp: Any, tool: Any, input_id: str, table: dict[float, dict[Any, Any]], replace: bool) -> dict[str, Any]:
    """Put a curve on one number input and read it back, with its handles."""
    sp = driver(tool, input_id)
    if sp is not None and reg_id(sp) != SPLINE:
        need(
            reg_id(sp) in CURVE_TOOLS,
            "BAD_ARGUMENTS",
            f"{input_id} is driven by {reg_id(sp)}; keys would replace it.",
            "Put the keys on that modifier's own inputs.",
        )
        tool[input_id].ConnectTo(None)
        sp = None
    old = {} if sp is None or replace else dict(sp.GetKeyFrames() or {})
    if sp is None:
        need(
            tool.AddModifier(input_id, SPLINE),
            "BAD_ARGUMENTS",
            f"{input_id} cannot be animated.",
            "Is the input ID right? get_fusion lists the inputs.",
        )
        sp = need(driver(tool, input_id), "CALL_FAILED", f"Fusion put no curve on {input_id}.")
    want = dict(sorted({**old, **table}.items()))
    sp.SetKeyFrames(want, True)
    values, handles = settled(lambda: close_enough(want, sp.GetKeyFrames() or {}))
    if not (values and handles):  # the Spline editor can lock a curve, so that handles are dropped
        comp.Lock()
        try:
            sp.SetKeyFrames({-999.0: {1: next(iter(want.values()))[1]}, **want}, True)
            sp.SetKeyFrames(want, True)
        finally:
            comp.Unlock()
        values, handles = close_enough(want, sp.GetKeyFrames() or {})
        if values and handles:
            c.warnings.append(f"{input_id}: Fusion dropped the curve handles the first time; the second try with the composition locked worked.")
        c.rt.safety.audit(event="trap", trap="spline-handles-dropped", input=input_id, worked=values and handles)
    for f in [f for f in sp.GetKeyFrames() or {} if not any(abs(f - w) < 0.01 for w in want)]:  # the key that AddModifier leaves at the current frame
        sp.DeleteKeyFrames(f)
    values, handles = settled(lambda: close_enough(want, sp.GetKeyFrames() or {}))
    ks = sorted(want)
    spots = sorted({*ks, *((a + b) / 2 for a, b in zip(ks, ks[1:], strict=False))})[:12]
    top = max(abs(float(k[1])) for k in want.values()) + 1e-6
    off = max(abs(float(read_input(tool, input_id, f)) - ease.evaluate(want, f)) for f in spots)
    if off > 0.01 * top + 1e-4:  # Fusion may still be busy with the change
        time.sleep(0.3)
        off = max(abs(float(read_input(tool, input_id, f)) - ease.evaluate(want, f)) for f in spots)
    good = values and handles and off <= 0.01 * top + 1e-4
    return {
        "keys": len(want),
        "values": "verified" if values else "mismatch",
        "handles": "verified" if handles else "mismatch",
        "curve_error": round(off / top, 5),
        "spline": named(sp),
        "status": "verified" if good else "mismatch",
    }


def set_keys(c: Ctx, comp: Any, tool: Any, input_id: str, keys: list[Any], replace: bool = True) -> dict[str, Any]:
    tables = curves(keys)
    if tool[input_id] is None:
        raise ResolveError(
            "BAD_ARGUMENTS",
            f"{named(tool)} has no input '{input_id}'.{suggestion(input_id, known_inputs(c, str(reg_id(tool))))}",
            "get_fusion lists the inputs.",
        )
    if len(tables) == 1:
        return write_spline(c, comp, tool, input_id, tables[0], replace)
    path = driver(tool, input_id)
    if path is None or reg_id(path) != "XYPath":
        if path is not None:
            tool[input_id].ConnectTo(None)
        need(tool.AddModifier(input_id, "XYPath"), "BAD_ARGUMENTS", f"{input_id} is no point.", "Keys of a number are [frame, value, ease].")
        path = need(driver(tool, input_id), "CALL_FAILED", f"Fusion put no path on {input_id}.")
    x, y = (write_spline(c, comp, path, axis, t, replace) for axis, t in zip("XY", tables, strict=True))
    return {"x": x, "y": y, "status": "verified" if x["status"] == y["status"] == "verified" else "mismatch"}


def read_keys(tool: Any, input_id: str) -> dict[str, dict[float, dict[Any, Any]]]:
    """The curves on an input: {'': spline} for a number, {'X': ..., 'Y': ...} for a point. Empty if it is not animated."""
    d = driver(tool, input_id)
    if d is None:
        return {}
    if reg_id(d) == SPLINE:
        return {"": dict(d.GetKeyFrames() or {})}
    if reg_id(d) == "XYPath":
        axes = {a: driver(d, a) for a in "XY"}
        return {a: dict(s.GetKeyFrames() or {}) for a, s in axes.items() if s is not None and reg_id(s) == SPLINE}
    return {}


# ------------------------------------------------------------------------------------ building
def depth(spec: dict[str, Any]) -> dict[str, int]:
    """How far to the right a node belongs."""
    feeds: dict[str, set[str]] = {}
    for k in spec["connections"]:
        feeds.setdefault(k["to"], set()).add(k["from"])
    out: dict[str, int] = {}

    def of(n: str) -> int:
        if n not in out:
            out[n] = 1 + max((of(x) for x in feeds.get(n, ())), default=-1)
        return out[n]

    for n in spec["nodes"]:
        of(n["name"])
    return out


def steps(spec: dict[str, Any]) -> list[str]:
    """What will be done, in words, for the plan."""
    rows = ["SetActiveTool()"]
    rows += [f"AddTool {n['type']} named {n['name']}" for n in spec["nodes"] if n["new"]]
    rows += [f"{n['name']}.{i} = {v}" for n in spec["nodes"] for i, v in n["inputs"].items()]
    rows += [f"AddModifier {m['type']} named {m['name']} on {m['node']}.{m['input']}" for m in spec["modifiers"]]
    rows += [f"{m['name']}.{i} = {v}" for m in spec["modifiers"] for i, v in m["settings"].items()]
    rows += [f"connect {k['from']} to {k['to']}.{k['input']}" for k in spec["connections"]]
    rows += [f"{len(k['keys'])} keys on {k['node']}.{k['input']}" for k in spec["keys"]]
    rows += [f"connect {spec['output']} to MediaOut"] if spec["output"] else []
    return rows + [f"delete {n}" for n in spec["remove"]]


def put_inputs(c: Ctx, tool: Any, inputs: dict[str, Any], name: str) -> dict[str, Any]:
    from .toolsets.fusion import safe_expression

    out: dict[str, Any] = {}
    plain_values = {}
    for i, v in inputs.items():
        if isinstance(v, dict) and set(v) == {"expr"}:
            text = safe_expression(str(v["expr"]))
            need(tool[i] is not None, "BAD_ARGUMENTS", f"{name} has no input '{i}'.")
            tool[i].SetExpression(text)
            out[i] = {"status": "verified" if tool[i].GetExpression() == text else "mismatch"}
        elif isinstance(v, dict) and set(v) == {"polyline"}:
            points = {n: {"X": float(p[0]), "Y": float(p[1])} for n, p in enumerate(v["polyline"], 1)}
            tool[i] = points
            now = tool.GetInput(i)
            count = len([k for k in now if isinstance(k, (int, float))]) if isinstance(now, dict) else -1
            out[i] = {"status": "verified" if count == len(points) else "unverifiable" if count < 0 else "mismatch"}
        else:
            plain_values[i] = v
    return {**out, **(set_inputs(c, tool, plain_values) if plain_values else {})}


def build(c: Ctx, comp: Any, spec: dict[str, Any], group: Any) -> dict[str, Any]:
    """Do what a checked spec says, inside one undo group."""
    bad: list[str] = []
    res: dict[str, Any] = {"inputs": {}, "keys": {}, "connections": {}, "modifiers": {}}
    before = set(tools_of(comp))
    where, rows = depth(spec), dict[int, int]()
    with group:
        for n in spec["nodes"]:
            if not n["new"]:
                continue
            column = where[n["name"]]
            x, y = n.get("position") or (column, 2 + rows.get(column, 0))
            rows[column] = rows.get(column, 0) + 1
            comp.SetActiveTool(None)  # otherwise the new tool is connected to the active one
            if n["type"] in FILE_TOOLS:
                comp.Lock()
            try:
                tool = comp.AddTool(n["type"], False, x, y, False, False)
            finally:
                if n["type"] in FILE_TOOLS:
                    comp.Unlock()
            if tool:
                tool.SetAttrs({"TOOLB_NameSet": True, "TOOLS_Name": n["name"]})
            else:
                bad.append(f"Fusion did not add {n['type']}")
        tools = tools_of(comp)
        for n in spec["nodes"]:
            if n["name"] in tools and n["inputs"]:
                t = tools[n["name"]]
                todo = (
                    n["inputs"] if n["new"] else {i: v for i, v in n["inputs"].items() if isinstance(v, dict) or not same_value(v, read_input(t, i))}
                )
                if todo:
                    res["inputs"][n["name"]] = put_inputs(c, t, todo, n["name"])
        for m in spec["modifiers"]:
            owner = tools.get(m["node"])
            made = driver(owner, m["input"]) if owner is not None else None
            if owner is not None and (made is None or reg_id(made) != m["type"]):
                owner.AddModifier(m["input"], m["type"])
                made = driver(owner, m["input"])
            if made is None or reg_id(made) != m["type"]:
                bad.append(f"{m['node']}.{m['input']} takes no {m['type']}")
                continue
            made.SetAttrs({"TOOLB_NameSet": True, "TOOLS_Name": m["name"]})
            res["modifiers"][m["name"]] = {"type": reg_id(made), "status": "verified"}
            tools = tools_of(comp)
            if m["settings"] and m["name"] in tools:
                res["inputs"][m["name"]] = put_inputs(c, tools[m["name"]], m["settings"], m["name"])
        links = list(spec["connections"])
        if spec["output"]:
            links.append({"from": spec["output"], "to": next(n for n, t in tools.items() if reg_id(t) == "MediaOut"), "input": "Input"})
        for k in links:
            a, b = tools.get(k["from"]), tools.get(k["to"])
            if a is None or b is None:
                continue
            now = driver(b, k["input"])
            if now is None or named(now) != k["from"]:
                b.ConnectInput(k["input"], a)
                now = driver(b, k["input"])
            res["connections"][f"{k['from']} to {k['to']}.{k['input']}"] = {
                "status": "verified" if now is not None and named(now) == k["from"] else "mismatch"
            }
        for k in spec["keys"]:
            if k["node"] in tools:
                try:
                    res["keys"][f"{k['node']}.{k['input']}"] = set_keys(c, comp, tools[k["node"]], k["input"], k["keys"], k["replace"])
                except ResolveError as exc:
                    bad.append(f"keys on {k['node']}.{k['input']}: {exc.message}")
        for name in spec["remove"]:
            if name in tools:
                tools[name].Delete()
    for part, found in (("connection", res["connections"]), ("keys", res["keys"]), *((name, r) for name, r in res["inputs"].items())):
        bad += [
            f"{part} {i}: {r['status']}"
            + (f" (it is {r['now']} now)" if "now" in r else f" ({ {k: v for k, v in r.items() if k != 'status'} })" if part == "keys" else "")
            for i, r in found.items()
            if r["status"] not in ("verified", "unverifiable")
        ]
    after = {n: str(reg_id(t)) for n, t in tools_of(comp).items()}
    bad += [f"{n['name']} is not there" for n in spec["nodes"] if n["new"] and after.get(n["name"]) != n["type"]]
    return {"added": sorted(set(after) - before), "tools": after, "results": res, "problems": bad, "status": "verified" if not bad else "mismatch"}


def take_back(comp: Any, before: list[str]) -> bool:
    """Take the last undo step back and look whether only the old tools are left."""
    comp.DoAction("Comp_Undo", {})
    end = time.monotonic() + 3
    while sorted(tools_of(comp)) != before:
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


# ------------------------------------------------------------------------------------ text and export
def setting_text(spec: dict[str, Any]) -> str:
    """The same graph as .setting text, to read or to paste into Fusion."""
    links = {(k["to"], k["input"]): (k["from"], "Mask" if "Mask" in k["input"] else "Output") for k in spec["connections"]}
    splines: list[str] = []
    driven: dict[tuple[str, str], tuple[str, str]] = {}
    for k in spec["keys"]:
        base = f"{k['node']}{k['input']}".replace(".", "")
        tables = curves(k["keys"])
        if len(tables) == 1:
            splines.append(f"\t\t{base} = BezierSpline {{ KeyFrames = {{ {ease.setting_keys(tables[0])} }} }},")
        else:
            splines.append(
                f'\t\t{base} = XYPath {{ Inputs = {{ X = Input {{ SourceOp = "{base}X", Source = "Value" }}, Y = Input {{ SourceOp = "{base}Y", Source = "Value" }} }} }},'
            )
            splines += [
                f"\t\t{base}{axis} = BezierSpline {{ KeyFrames = {{ {ease.setting_keys(t)} }} }}," for axis, t in zip("XY", tables, strict=True)
            ]
        driven[(k["node"], k["input"])] = (base, "Value")
    for m in spec["modifiers"]:
        driven[(m["node"], m["input"])] = (m["name"], "StyledText" if m["type"] == "StyledTextFollower" else "Value")
    rows = []
    for n in [*(x for x in spec["nodes"] if x["new"]), *({"name": m["name"], "type": m["type"], "inputs": m["settings"]} for m in spec["modifiers"])]:
        inputs = []
        for i in dict.fromkeys([*n["inputs"], *(b for a, b in links if a == n["name"]), *(b for a, b in driven if a == n["name"])]):
            label = i if i.isidentifier() else f'["{i}"]'
            src = driven.get((n["name"], i)) or links.get((n["name"], i))
            if src:
                inputs.append(f'{label} = Input {{ SourceOp = "{src[0]}", Source = "{src[1]}" }}')
            elif isinstance(n["inputs"][i], dict):
                inputs.append(f"{label} = Input {{ Expression = {as_text(str(n['inputs'][i].get('expr', '')))} }}")
            else:
                inputs.append(f"{label} = Input {{ Value = {as_text(n['inputs'][i])} }}")
        rows.append(f"\t\t{n['name']} = {n['type']} {{ Inputs = {{ {', '.join(inputs)} }} }},")
    return "{\n\tTools = ordered() {\n" + "\n".join([*rows, *splines]) + "\n\t}\n}\n"


def simple(v: Any) -> Any:
    if not isinstance(v, dict):
        return plain(v)
    if v.get("__ctor") == "FuID":
        return v.get(1) or v.get("1")
    inner = {k: x for k, x in v.items() if not str(k).startswith("__")}
    if inner and set(inner) <= {1, 2, 3} and all(isinstance(x, (int, float)) for x in inner.values()):
        return [inner[k] for k in sorted(inner)][:2]
    return None


def saved(tool: Any) -> dict[str, Any]:
    """The tool's own settings. Resolve's library needs the name OrderedDict in the main module (as its reference says)."""
    main = sys.modules.get("__main__")
    if main is not None and "OrderedDict" not in vars(main):
        main.OrderedDict = OrderedDict  # type: ignore[attr-defined]
    return dict(((tool.SaveSettings() or {}).get("Tools") or {}).get(named(tool)) or {})


def export(comp: Any) -> dict[str, Any]:
    """A spec of what is in a composition now: only what is different from the defaults. Nothing is changed."""
    tools = tools_of(comp)
    types = {n: str(reg_id(t)) for n, t in tools.items()}
    nodes, links, keys, mods, notes = [], [], [], [], []
    for name, t in tools.items():
        if types[name] in CURVE_TOOLS:
            continue
        values: dict[str, Any] = {}
        for i, row in (saved(t).get("Inputs") or {}).items():
            src = row.get("SourceOp") if isinstance(row, dict) else None
            if not isinstance(row, dict) or str(i).startswith("__"):
                continue
            if src and types.get(src) in ("BezierSpline", "XYPath"):
                found = {a: as_keys(k) for a, k in read_keys(t, i).items()}
                if "" in found:
                    keys.append({"node": name, "input": i, "keys": found[""]})
                elif len(found) == 2 and [k[0] for k in found["X"]] == [k[0] for k in found["Y"]]:
                    keys.append({"node": name, "input": i, "keys": [[a[0], [a[1], b[1]], a[2]] for a, b in zip(found["X"], found["Y"], strict=True)]})
                else:
                    notes.append(f"{name}.{i} follows a path that cannot be written as keys")
            elif src and types.get(src) in CURVE_TOOLS:
                notes.append(f"{name}.{i} follows {types[src]}, which cannot be written as keys")
            elif src and src in types:
                if is_modifier(types[src]):
                    mods.append({"node": name, "input": i, "type": types[src], "name": src})
                else:
                    links.append({"from": src, "to": name, "input": i})
            elif row.get("Expression"):
                values[i] = {"expr": row["Expression"]}
            elif "Value" in row and (v := simple(row["Value"])) is not None:
                values[i] = v
        nodes.append({"name": name, "type": types[name], "inputs": values})
    by_name = {n["name"]: n for n in nodes}
    for m in mods:
        m["settings"] = by_name[m["name"]]["inputs"]
    media = next((n for n, t in types.items() if t == "MediaOut"), "")
    out = next((k["from"] for k in links if k["to"] == media and k["input"] == "Input"), "")
    spec = {
        "nodes": [n for n in nodes if n["name"] not in {m["name"] for m in mods}],
        "connections": [k for k in links if not (k["to"] == media and k["input"] == "Input")],
        "keys": keys,
        "modifiers": mods,
        "output": out,
    }
    return {"spec": spec, "notes": notes}


def as_keys(keys: dict[float, dict[Any, Any]]) -> list[list[Any]]:
    """[[frame, value, curve], ...] of a spline; the curve of each piece as four numbers."""
    ks = sorted(keys)
    out: list[list[Any]] = []
    for n, f in enumerate(ks):
        row: list[Any] = [f, keys[f][1], "linear"]
        if n < len(ks) - 1:
            d, dv = ks[n + 1] - f, float(keys[ks[n + 1]][1]) - float(keys[f][1])
            rh, lh = keys[f].get("RH"), keys[ks[n + 1]].get("LH")
            if rh and lh and abs(dv) > 1e-9 and 0 <= rh[1] / d <= 1 and -1 <= lh[1] / d <= 0:
                row[2] = [round(rh[1] / d, 5), round(rh[2] / dv, 5), round(1 + lh[1] / d, 5), round(1 + lh[2] / dv, 5)]
        out.append(row)
    return out

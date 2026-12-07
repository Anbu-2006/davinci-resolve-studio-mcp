"""fusion: animation with easing, node graphs from a description, ready animations."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Field

from .. import ease, frames, fusiongraph, motion
from .. import fusion_build as macros
from ..engine import Ctx
from ..errors import ResolveError, need
from ..registry import tool
from .common import Confirm, missing
from .fusion import clip_of, comp_of, undo_group
from .fusion_ops import read_input, reg_id, tool_named, tools_of

CompRef = Annotated[str, Field(description="Composition handle fc:... (from place_title or get_fusion), or the handle of its clip ti:...")]
Keys = Annotated[
    list[Any],
    Field(
        description=(
            "[[frame, value, ease], ...], frames from the start of the clip; a point is [frame, [x, y], ease]. The ease shapes the way to the NEXT key: "
            + ", ".join(ease.NAMES)
            + ", out_back(0.08) or a curve [x1, y1, x2, y2]"
        )
    ),
]


def moments(comp: Any, spec: dict[str, Any]) -> list[int]:
    """Frames of the clip where a change should show: the keys and the places between them."""
    at = sorted({int(round(float(f))) for k in spec["keys"] for f, *_ in k["keys"]})
    last = int((comp.GetAttrs() or {}).get("COMPN_GlobalEnd") or 0)
    for m in spec.get("modifiers", []):  # letter by letter: look in the middle of the letters, too
        if m["type"] == "StyledTextFollower":
            at += [int((at[-1] if at else 0) + float(m["settings"].get("Delay", 1)) * len(str(m["settings"].get("Text", ""))) / 2)]
    at = sorted({min(last, max(0, f)) for f in at})
    spots = {at[0], at[-1], *((a + b) // 2 for a, b in zip(at, at[1:], strict=False))} if at else {last // 2}
    return sorted(spots)[:5]


class Proof:
    """Pictures of a clip on the timeline before and after a change."""

    def __init__(self, c: Ctx, comp: str, on: list[int]) -> None:
        self.c, self.rows = c, []
        self.tl, self.first = None, 0
        if comp.startswith(("fc:", "ti:")) and c.pinned is not None:
            it, _ = clip_of(c, comp)
            self.tl, self.first = c.pinned, int(it.GetStart()) - int(c.pinned.GetStartFrame())
            self.on = on
            self.before = frames.shots(c, self.tl, [self.first + f for f in on])

    def after(self) -> dict[str, Any]:
        if self.tl is None:
            return {"status": "unverifiable", "why": "not on a timeline clip"}
        now = frames.shots(self.c, self.tl, [self.first + f for f in self.on])
        d = {f: frames.changed(self.before[self.first + f], now[self.first + f]) for f in self.on}
        known = [x for x in d.values() if x is not None]
        return {"changed_share_by_frame": d, "status": "unverifiable" if not known else "verified" if max(known) > frames.SEEN else "mismatch"}


@tool("fusion", write=True, timeout=90, session=True)
def set_keys(
    c: Ctx,
    comp: CompRef,
    tool_name: Annotated[str, Field(description="Tool in the composition, e.g. Template or Transform1")],
    input_id: Annotated[str, Field(description="What to animate, e.g. Size, Center, Angle, Blend, Opacity1, WriteLength")],
    keys: Keys,
    replace: Annotated[bool, Field(description="false: keep the other keys")] = True,
) -> dict[str, Any]:
    """Keyframes with easing: animate one input of a Fusion tool over time (pop, slide, fade, zoom, overshoot, bounce). Writes the curve with its
    handles, removes the extra key Fusion leaves, and reads frames, values, handles and the curve itself back. For ready animations use animate."""
    cp = comp_of(c, comp)
    t = tool_named(cp, tool_name)
    fusiongraph.curves(keys)
    c.changing("write keyframes", tool=tool_name, input=input_id, keys=keys)
    proof = Proof(c, comp, moments(cp, {"keys": [{"keys": keys}]}))
    old = {a: fusiongraph.as_keys(k) for a, k in fusiongraph.read_keys(t, input_id).items()}
    with undo_group(c, cp, "RSMCP set_keys"):
        out = fusiongraph.set_keys(c, cp, t, input_id, keys, replace)
    table = fusiongraph.read_keys(t, input_id)
    out["pieces"] = {a: ease.describe(k) for a, k in table.items()}
    out["picture"] = proof.after()
    out["undo"] = {"comp": next(iter(c.comps), comp), "tool": tool_name, "input": input_id, "keys_before": old}
    return out


def run_spec(c: Ctx, comp: str, spec: dict[str, Any], title: str, proof: bool = True) -> dict[str, Any]:
    """Check, plan, build, look. Anything that is not as written takes the whole graph back."""
    cp = comp_of(c, comp)
    clean, warnings = fusiongraph.check(c, cp, spec)
    c.warnings += warnings
    if clean["remove"]:
        c.ask("delete Fusion tools", tools=clean["remove"])
    plan = {
        "steps": fusiongraph.steps(clean),
        "new_nodes": sum(n["new"] for n in clean["nodes"]),
        "setting": fusiongraph.setting_text(clean)[:6000],
        "warnings": warnings,
    }
    if c.planning:
        c.changing(title, **plan)
    c.changing(title)
    before = sorted(tools_of(cp))
    look = Proof(c, comp, moments(cp, clean)) if proof else None
    inside = bool(c.groups)
    out = fusiongraph.build(c, cp, clean, undo_group(c, cp, f"RSMCP {title}"[:40]))
    if out["status"] != "verified" and not inside:  # inside a batch the batch takes everything back
        back = fusiongraph.take_back(cp, before)
        raise ResolveError(
            "CALL_FAILED",
            "The graph was not built as described: " + "; ".join(out["problems"][:6]),
            "Everything was taken back. Correct the spec." if back else "Not everything could be taken back: look with get_fusion.",
        )
    need(out["status"] == "verified", "CALL_FAILED", "The graph was not built as described: " + "; ".join(out["problems"][:6]))
    if look is not None:
        out["picture"] = look.after()
    out["comp"] = next(iter(c.comps), comp)
    out["undo"] = {"comp": out["comp"], "undo_step": f"RSMCP {title}"[:40], "added": out["added"]}
    out.pop("problems")
    return out


Spec = Annotated[
    dict[str, Any],
    Field(
        description=(
            "{nodes: [{name, type, inputs?, position?}], connections: [{from, to, input}], keys: [{node, input, keys: [[frame, value, ease]]}], modifiers: "
            "[{node, input, type, name?, settings?}], output: node for MediaOut}. A node without type is there already. {expr: 'time/10'} = expression. "
            "Merge inputs: Background, Foreground, EffectMask"
        )
    ),
]


@tool("fusion", write=True, timeout=120, session=True)
def fusion_build(c: Ctx, comp: CompRef, spec: Spec) -> dict[str, Any]:
    """Build a Fusion node graph from one description: nodes, connections, keyframes with easing, modifiers, all in one step. The dry run shows every
    step and the same graph as .setting text. Types and inputs are checked, with suggestions. Built as one undo step and read back; if anything is
    not as described, all of it is taken back."""
    return run_spec(c, comp, spec, "build a graph")


@tool("fusion", destructive=True, timeout=120, session=True)
def fusion_update(c: Ctx, comp: CompRef, spec: Spec, confirm: Confirm = False) -> dict[str, Any]:
    """Change a Fusion node graph: only what is different from the composition is written (inputs, connections, keys; new nodes are added). With
    remove: [names] tools are deleted, which needs a dry run."""
    cp = comp_of(c, comp)
    have = {n: str(reg_id(t)) for n, t in tools_of(cp).items()}
    todo = dict(spec)
    keep = []
    for k in spec.get("keys") or []:
        t = tools_of(cp).get(k.get("node"))
        if t is not None and t[k["input"]] is not None:
            want = fusiongraph.curves(k["keys"])
            now = list(fusiongraph.read_keys(t, k["input"]).values())
            if len(now) == len(want) and all(all(fusiongraph.close_enough(a, b)) for a, b in zip(want, now, strict=True)):
                continue
        keep.append(k)
    todo["keys"] = keep
    unchanged = len(spec.get("keys") or []) - len(keep)
    out = run_spec(c, comp, todo, "update a graph")
    return {**out, "keys_already_right": unchanged, "tools_before": sorted(have)}


@tool("fusion")
def fusion_export_spec(c: Ctx, comp: CompRef) -> dict[str, Any]:
    """Read a Fusion node graph as a description: nodes with changed inputs, connections, keyframes with their curves, modifiers. The same form that
    fusion_build and fusion_update take, so you can copy, change and build it again."""
    return fusiongraph.export(comp_of(c, comp))


def scene(c: Ctx, cp: Any, tool_name: str = "") -> motion.Scene:
    tools = tools_of(cp)
    types = {n: str(reg_id(t)) for n, t in tools.items()}
    media = next((t for n, t in tools.items() if types[n] == "MediaOut"), None)
    src = fusiongraph.driver(media, "Input") if media is not None else None
    out = fusiongraph.named(src) if src is not None else ""
    texts = [n for n, t in types.items() if t == "TextPlus"]
    text = tool_name or (texts[0] if len(texts) == 1 else next((n for n in texts if n == out), ""))
    if tool_name:
        need(tool_name in tools, "NOT_FOUND", f"There is no tool named '{tool_name}'. Tools here: {sorted(tools)[:30]}.")
        if types[tool_name] != "TextPlus":
            text = ""
    s = motion.Scene(types, tool_name if tool_name and types[tool_name] != "TextPlus" else out, text, taken={n.lower() for n in tools})
    a = cp.GetAttrs() or {}
    s.length = int(float(a.get("COMPN_GlobalEnd") or 0)) + 1
    if text:
        t = tools[text]
        last = s.length - 1
        size, center = read_input(t, "Size", last), read_input(t, "Center", last)
        s.size = float(size or 0.08)
        s.center = (float(center[1]), float(center[2])) if isinstance(center, dict) else (0.5, 0.5)
        s.words = str(read_input(t, "StyledText") or "")
    if c.pinned is not None:
        st = c.pinned.GetSettings() or {}
        try:
            s.aspect = float(st.get("timelineResolutionWidth") or 1920) / float(st.get("timelineResolutionHeight") or 1080)
        except (TypeError, ValueError):
            pass
    return s


@tool("fusion", write=True, timeout=120, session=True)
def animate(
    c: Ctx,
    comp: CompRef,
    preset: Annotated[Literal[tuple(motion.PRESETS)], Field(description="; ".join(f"{k}: {v[1]}" for k, v in motion.PRESETS.items()))],  # type: ignore[valid-type]
    start: Annotated[int, Field(ge=0, description="Frame from the start of the clip")] = 0,
    duration: Annotated[int, Field(ge=0, le=2000, description="Frames; 0 = the usual length")] = 0,
    ease_name: Annotated[str, Field(description="Ease, e.g. cubic_out, expo_out, out_back(0.1); empty = the usual one")] = "",
    amount: Annotated[float | None, Field(description="How much: overshoot, distance, zoom, goal of a count, strength")] = None,
    direction: Annotated[str, Field(description="fly_in, mask_reveal: up, down, left, right; whip: out, in")] = "",
    delay: Annotated[float | None, Field(description="Frames between letters or parts")] = None,
    end: Annotated[int | None, Field(description="fade_out, whip out, loop: last frame; empty = end of the clip")] = None,
    text: str = "",
    role: str = "",
    color: Annotated[list[float] | None, Field(description="[red, green, blue] from 0 to 1")] = None,
    points: Annotated[list[list[float]] | None, Field(description="route_draw: [[x, y], ...] from 0 to 1")] = None,
    tool_name: Annotated[str, Field(description="Animate this tool; empty = the Text+, or what goes into MediaOut")] = "",
    only_spec: Annotated[bool, Field(description="Only give the description, change nothing")] = False,
) -> dict[str, Any]:
    """Animate a title, graphic or clip with a ready motion: pop in with overshoot, fade, slide, fly in, drop and bounce, mask reveal, kinetic text
    (cascade, typewriter), count up, wiggle, loop, punch in zoom, whip pan, lower third, logo reveal, route line, particles. Easing included. Gives the
    description it built, so you can change it with fusion_update. On a clip without a composition one is added."""
    s = scene(c, comp_for(c, comp), tool_name)
    w = motion.Wish(start, duration, ease_name, amount, direction, text, role, color, points, delay, end)
    if ease_name:
        ease.parse(ease_name)
    spec = motion.spec_for(preset, s, w)
    if only_spec:
        return {"preset": preset, "spec": spec}
    out = run_spec(c, next(iter(c.comps), comp), spec, f"animate {preset}")
    cp = comp_of(c, out["comp"])
    tools = tools_of(cp)
    out["curves"] = {
        f"{k['node']}.{k['input']}": {a: ease.describe(v) for a, v in fusiongraph.read_keys(tools[k["node"]], k["input"]).items()}
        for k in spec["keys"]
        if k["node"] in tools
    }
    return {"preset": preset, "spec": spec, **out}


def comp_for(c: Ctx, comp: str) -> Any:
    """The composition; a clip without one gets an empty one first."""
    if comp.startswith("ti:"):
        it, kind = clip_of(c, comp)
        if not int(c.api(it, "TimelineItem|PhotoAlbumItem.GetFusionCompCount", kind=kind) or 0):
            c.changing("add a Fusion composition to the clip", clip=it.GetName())
            need(c.api(it, "TimelineItem|PhotoAlbumItem.AddFusionComp", kind=kind), "CALL_FAILED", "The composition was not added.")
    return comp_of(c, comp)


@tool("fusion", write=True, timeout=90, session=True)
def add_modifier(
    c: Ctx,
    comp: CompRef,
    tool_name: str,
    input_id: str,
    modifier: Annotated[
        str,
        Field(
            description="BezierSpline, XYPath, PolyPath, Follower, Anim Curves, Perturb, Perturb Point, Shake, Formula, Expression, or any ID from fusion_tools"
        ),
    ],
    settings: Annotated[dict[str, Any], Field(description="Inputs of the modifier. Expression: {expr: 'sin(time/10)'}")] = {},  # noqa: B006
    name: str = "",
) -> dict[str, Any]:
    """Add a modifier to an input of a Fusion tool: a curve, a path, letter by letter text (Follower), shaped timing (Anim Curves), random movement
    (Perturb, Shake), numbers in text (Formula), or a formula (Expression: numbers and math only)."""
    if modifier.lower() == "expression":
        need(set(settings) == {"expr"}, "BAD_ARGUMENTS", "Expression needs settings {expr: '...'}.")
        return run_spec(c, comp, {"nodes": [{"name": tool_name, "inputs": {input_id: {"expr": settings["expr"]}}}]}, "add an expression")
    if modifier in ("BezierSpline", "XYPath", "PolyPath"):
        cp = comp_of(c, comp)
        t = tool_named(cp, tool_name)
        need(t[input_id] is not None, "BAD_ARGUMENTS", f"{tool_name} has no input '{input_id}'.")
        c.changing(f"add {modifier}", tool=tool_name, input=input_id)
        with undo_group(c, cp, "RSMCP add_modifier"):
            t.AddModifier(input_id, modifier)
        made = fusiongraph.driver(t, input_id)
        return {
            "added": fusiongraph.named(made) if made is not None else None,
            "verify": "verified" if made is not None and reg_id(made) == modifier else "mismatch",
            "next": "Write the keys with set_keys.",
        }
    return run_spec(
        c,
        comp,
        {"modifiers": [{"node": tool_name, "input": input_id, "type": modifier, "settings": settings, **({"name": name} if name else {})}]},
        "add a modifier",
    )


@tool("fusion", write=True, timeout=90, session=True)
def bulk_set(
    c: Ctx, comp: CompRef, values: Annotated[dict[str, dict[str, Any]], Field(description="{tool: {input: value or {expr: '...'}}}")]
) -> dict[str, Any]:
    """Set many inputs and expressions of many Fusion tools in one undo step. Each one is read back; if one fails, all are taken back."""
    need(values, "BAD_ARGUMENTS", "values is empty.")
    return run_spec(c, comp, {"nodes": [{"name": n, "inputs": v} for n, v in values.items()]}, "set many inputs")


@tool("fusion")
def node_layout(c: Ctx, comp: CompRef) -> dict[str, Any]:
    """Node layout: which Fusion tool feeds which, from left to right, and what goes into MediaOut. Places of nodes are chosen when they are built
    (position in fusion_build; otherwise from left to right). This Resolve has no documented script command to move nodes that are there."""
    tools = tools_of(comp_of(c, comp))
    feeds = {
        n: {i: fusiongraph.named(d) for i in ("Input", "Background", "Foreground", "EffectMask") if (d := fusiongraph.driver(t, i)) is not None}
        for n, t in tools.items()
        if reg_id(t) not in fusiongraph.CURVE_TOOLS
    }
    level: dict[str, int] = {}

    def of(n: str) -> int:
        if n not in level:
            level[n] = 0
            level[n] = 1 + max((of(x) for x in feeds.get(n, {}).values() if x in feeds), default=-1)
        return level[n]

    return {"tools": [{"name": n, "type": reg_id(tools[n]), "column": of(n), "from": f} for n, f in sorted(feeds.items(), key=lambda x: of(x[0]))]}


@tool("fusion", write=True, timeout=60, session=True)
def duplicate_tool(c: Ctx, comp: CompRef, tool_name: str, new_name: str) -> dict[str, Any]:
    """Copy a Fusion tool with its settings, keys and expressions in the same composition. The copy is connected to the same inputs."""
    missing(tool_name=tool_name, new_name=new_name)
    cp = comp_of(c, comp)
    tool_named(cp, tool_name)
    found = fusiongraph.export(cp)["spec"]
    src = next((n for n in found["nodes"] if n["name"] == tool_name), None)
    need(src, "BAD_ARGUMENTS", f"{tool_name} is a modifier, not a tool.")
    spec = {
        "nodes": [{"name": new_name, "type": src["type"], "inputs": src["inputs"]}],
        "connections": [{**k, "to": new_name} for k in found["connections"] if k["to"] == tool_name],
        "keys": [{**k, "node": new_name} for k in found["keys"] if k["node"] == tool_name],
        "modifiers": [{**m, "node": new_name, "name": f"{new_name}_{m['input']}_mod"} for m in found["modifiers"] if m["node"] == tool_name],
    }
    return run_spec(c, comp, spec, "duplicate a tool", proof=False)


@tool("fusion", destructive=True)
def save_macro(
    c: Ctx,
    comp: CompRef,
    name: Annotated[str, Field(description="Name of the template; it is saved as 'RSMCP <name>'")],
    tools: Annotated[list[str], Field(description="Tools to save; empty = all that lead to MediaOut")] = [],  # noqa: B006
    publish: Annotated[list[dict[str, str]], Field(description="[{tool, input, label}]: controls for the Inspector, e.g. text and colors")] = [],  # noqa: B006
    install_as: Annotated[
        Literal["", "Titles", "Generators", "Effects", "Transitions"],
        Field(description="Also put it into your template folder (asks first; Resolve must be restarted)"),
    ] = "",
    confirm: Confirm = False,
) -> dict[str, Any]:
    """Save a Fusion graph as a reusable template (macro, .setting file) with its own controls, keys and easing included."""
    cp = comp_of(c, comp)
    full = fusiongraph.export(cp)["spec"]
    media = {"MediaOut", "MediaIn"}
    chosen = tools or [n["name"] for n in full["nodes"] if n["type"] not in media]
    nodes = [n for n in full["nodes"] if n["name"] in chosen and n["type"] not in media]
    absent = sorted(set(chosen) - {n["name"] for n in nodes})
    need(nodes and not absent, "NOT_FOUND", f"These tools cannot be saved: {absent or chosen}.")
    part = {
        "nodes": [{**n, "new": True} for n in nodes],
        "connections": [k for k in full["connections"] if k["from"] in chosen and k["to"] in chosen],
        "keys": [k for k in full["keys"] if k["node"] in chosen],
        "modifiers": [m for m in full["modifiers"] if m["node"] in chosen],
    }
    out = full["output"] if full["output"] in chosen else nodes[-1]["name"]
    m = macros.Macro(name)
    body = fusiongraph.setting_text(part)
    a, b = body.index("ordered() {") + len("ordered() {"), body.rindex("\t}\n}")
    m.tools = ["\n".join("\t\t" + x for x in body[a:b].strip("\n").split("\n"))]
    m.out = out
    for p in publish:
        need(p.get("tool") in chosen and p.get("input"), "BAD_ARGUMENTS", f"publish needs a saved tool and an input: {p}")
        m.control(p["tool"], p["input"], p.get("label") or p["input"])
    text = m.text()
    macros.check(text)
    path = c.rt.config.subdir("macros") / f"{macros.PREFIX}{name}.setting"
    if install_as:
        c.ask("save a template and copy it into your Resolve template folder", file=str(path), category=install_as)
    c.changing("save a template", file=str(path))
    c.rt.safety.check_write_path(path)
    path.write_text(text, encoding="utf-8", newline="\n")
    result: dict[str, Any] = {
        "file": str(path),
        "bytes": len(text),
        "tools": [n["name"] for n in nodes],
        "controls": [p.get("label") or p["input"] for p in publish],
        "verify": "verified",
    }
    if install_as:
        from .fusion import NAMESPACE, template_folder

        goal = template_folder() / install_as / NAMESPACE / path.name
        goal.parent.mkdir(parents=True, exist_ok=True)
        goal.write_text(text, encoding="utf-8", newline="\n")
        c.rt.safety.audit(event="install_template", path=str(goal))
        result |= {"installed": str(goal), "next": "Restart Resolve, then use it with place_title name='" + path.stem + "'."}
    return result

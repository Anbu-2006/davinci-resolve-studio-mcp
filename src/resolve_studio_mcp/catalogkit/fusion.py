"""C5, first half: Fusion tools. The running Resolve says which exist, the written reference on this computer says what they do.

Reads only: no tool is added to a composition here.
"""

from __future__ import annotations

from typing import Any

from .base import entry

# Class types seen on tools of the written reference; other types are file formats, views and other parts, not tools.
MIN_SHARE = 5  # a class type counts as "tools" if the reference has at least this many of it


def registry(app: Any) -> dict[str, dict[str, Any]]:
    """{script id: facts} of everything registered in Fusion."""
    fu = app.Fusion()
    out: dict[str, dict[str, Any]] = {}
    for reg in (fu.GetRegList() or {}).values():
        attrs = fu.GetRegAttrs(reg.ID)
        if isinstance(attrs, dict):
            out[str(reg.ID)] = {k: v for k, v in attrs.items() if isinstance(v, (str, int, float, bool))}
    return out


def tool_types(reg: dict[str, dict[str, Any]], reference: dict[str, Any]) -> set[Any]:
    """The class types that mean 'tool', learned from the tools the reference names."""
    count: dict[Any, int] = {}
    for tool_id in reference:
        if tool_id in reg:
            kind = reg[tool_id].get("REGI_ClassType")
            count[kind] = count.get(kind, 0) + 1
    return {k for k, n in count.items() if n >= MIN_SHARE}


def compare(reg: dict[str, dict[str, Any]], reference: dict[str, Any]) -> dict[str, Any]:
    kinds = tool_types(reg, reference)
    real = {k for k, a in reg.items() if a.get("REGI_ClassType") in kinds and not a.get("REGB_Hide")}
    return {
        "class_types_of_tools": sorted(str(k) for k in kinds),
        "tools_in_resolve": len(real),
        "tools_in_reference": len(reference),
        "in_both": len(real & set(reference)),
        "only_in_resolve": sorted(real - set(reference)),
        "only_in_reference": sorted(set(reference) - set(reg)),
        "in_reference_but_hidden": sorted(t for t in reference if reg.get(t, {}).get("REGB_Hide")),
    }


def live_inputs(read: dict[str, Any], version: str) -> list[dict[str, Any]]:
    """The inputs that fusion_inputs.py read from tools in a scratch composition."""
    out = []
    for tool_id, t in read.items():
        for i in t.get("inputs", []) if t.get("added") else []:
            out.append(
                entry(
                    "fusion_input",
                    f"{tool_id}.{i['id']}",
                    label=i.get("name", ""),
                    page=["fusion"],
                    params=[i],
                    routes=[
                        {
                            "tier": 2,
                            "via": "fusion",
                            "executor": "edit_fusion",
                            "call_template": f"edit_fusion op=set_inputs inputs={{{i['id']}: ...}}",
                            "risk": "additive",
                            "verifier": "read back",
                        }
                    ],
                    status={"documented": False, "discovered_live": True, "live_result": "untested", "tested_build": version},
                    provenance={"source": "read from the tool in a scratch composition", "tool": tool_id},
                )
            )
    return out


def entries(reg: dict[str, dict[str, Any]], reference: dict[str, Any], version: str) -> list[dict[str, Any]]:
    kinds, out = tool_types(reg, reference), []
    ids = {k for k, a in reg.items() if a.get("REGI_ClassType") in kinds and not a.get("REGB_Hide")} | set(reference)
    for tool_id in sorted(ids):
        seen, known = reg.get(tool_id), reference.get(tool_id, {})
        route = {
            "tier": 2,
            "via": "fusion",
            "executor": "edit_fusion",
            "call_template": f"edit_fusion op=add_tool tool_id={tool_id}",
            "risk": "additive",
            "verifier": "the tool is in the composition, then look at a frame",
        }
        out.append(
            entry(
                "fusion_tool",
                tool_id,
                label=known.get("name") or (seen or {}).get("REGS_Name") or tool_id,
                page=["fusion"],
                what=known.get("summary", ""),
                routes=[route] if seen else [],
                no_route_reason="" if seen else "The written reference names it, but the running Resolve does not have it.",
                workaround="" if seen else "Use a tool of the same category; see fusion_tools.",
                pitfalls=["The reference names limits for scripts; see fusion_tools."] if known.get("script_only_limits") else [],
                status={"documented": bool(known), "discovered_live": bool(seen), "live_result": "untested", "tested_build": version},
                provenance={
                    "source": "Fusion registry" if seen else "FusionToolReference.md",
                    "category": known.get("category") or (seen or {}).get("REGS_Category", ""),
                },
            )
        )
        for c in known.get("controls", []):
            for input_id in c.get("ids") or []:
                out.append(
                    entry(
                        "fusion_input",
                        f"{tool_id}.{input_id}",
                        label=c.get("label", ""),
                        page=["fusion"],
                        params=[{"id": input_id, "name": c.get("label", ""), "type": c.get("type", ""), "default": c.get("default", "")}],
                        routes=[{**route, "call_template": f"edit_fusion op=set_inputs inputs={{{input_id}: ...}}", "verifier": "read back"}]
                        if seen
                        else [],
                        no_route_reason="" if seen else "Its tool is not in the running Resolve.",
                        workaround="" if seen else "Use a tool of the same category; see fusion_tools.",
                        status={"documented": True, "live_result": "untested", "tested_build": version},
                        provenance={"source": "FusionToolReference.md", "tool": tool_id},
                    )
                )
    return out

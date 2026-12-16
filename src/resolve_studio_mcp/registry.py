"""Tool registry: the @tool decorator, toolset selection, and which Resolve methods each tool uses."""

from __future__ import annotations

import ast
import functools
import inspect
import re
import textwrap
import typing
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal

from pydantic import Field

from .config import TOOLSETS, Config

# Which tools are there from the start. Everything else keeps the toolset of its module and is loaded on demand.
# Default tools (core + edit) stay at most 40 (R24). Moved out in 0.5.0: the catch-alls call, batch and api_describe and
# export_execution_report (advanced), get_grade and set_grade (color), fusion_templates (fusion).
LAYOUT: dict[str, tuple[str, ...]] = {
    **dict.fromkeys(
        (
            "status",
            "guide",
            "capabilities",
            "state_snapshot",
            "find",
            "get_timeline",
            "async_jobs",
            "project_manager",
            "project_backup",
            "timeline_versions",
            "export_frame",
            "edit_plan",
            "brief",
            "edit_job",
            "activate_toolset",
            "open_page",
            "vision_selftest",
            "confirm_selftest",
            "slow_echo",
            "begin_work_session",
            "learn",
            "end_work_session",
        ),
        ("core",),
    ),
    **dict.fromkeys(
        (
            "manage_timeline",
            "append_clips",
            "get_item",
            "set_item",
            "arrange_items",
            "place_title",
            "clip_effects",
            "edit_markers",
            "analyze_timeline",
            "reframe_timeline",
            "edit_audio",
            "render_timeline",
            "import_media",
        ),
        ("edit",),
    ),
    "interchange": ("interchange",),
    **dict.fromkeys(
        (
            "get_page",
            "list_projects",
            "get_project_settings",
            "set_project_settings",
            "keyframe_mode",
            "list_timelines",
            "manage_tracks",
            "playhead",
            "get_markers",
        ),
        ("media",),
    ),
    "insert_element": ("media",),  # place_title does the same, exactly
    "list_media": ("media",),
    "get_clip": ("media",),
}

API_NAME = re.compile(r"^[A-Z]\w*(\|[A-Z]\w*)*\.[A-Z]\w+$")


@dataclass
class ToolSpec:
    name: str
    fn: Callable[..., Any]
    toolsets: tuple[str, ...]
    write: bool = False  # changes Resolve or writes files: hidden in read-only mode
    available_when_readonly: bool = False  # mixed tools with explicitly guarded read-only actions
    destructive: bool = False  # has actions that need the user's agreement
    gate: str | None = None  # Config attribute that must be true
    is_async: bool = False  # gets an AsyncCtx (progress, waiting) instead of a Ctx
    timeout: float | None = None
    title: str = ""
    methods: frozenset[str] = field(default_factory=frozenset)
    tokenless: bool = False  # makes its own plan and token (edit_plan) or changes only the server (activate_toolset)
    session: bool = False  # harmless and easy to take back: may run in one call inside a work session
    offline: bool = False  # also answers when Resolve is closed (what needs Resolve is then left out or said)

    @property
    def on_timeline(self) -> bool:
        """Can change a timeline, so it needs the timeline's handle."""
        if self.name in ("begin_work_session", "end_work_session"):  # they name their timelines themselves
            return False
        has = any(m.startswith(("Timeline.", "TimelineItem.", "Graph.", "Effect.")) for m in self.methods)
        params = inspect.signature(self.fn).parameters
        # a Fusion comp (fc:...) lives in a clip on a timeline; run_recipe reaches Resolve through the recipes, which the method scan
        # does not follow, so without this it asked for a timeline handle it had no parameter for (live run 2026-12-15)
        return self.write and (has or "timeline" in params or "comp" in params)


REGISTRY: dict[str, ToolSpec] = {}


def tool(
    *toolsets: str,
    write: bool = False,
    available_when_readonly: bool = False,
    destructive: bool = False,
    gate: str | None = None,
    timeout: float | None = None,
    title: str = "",
    tokenless: bool = False,
    session: bool = False,
    offline: bool = False,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def wrap(fn: Callable[..., Any]) -> Callable[..., Any]:
        name = fn.__name__
        if name in REGISTRY:
            raise ValueError(f"duplicate tool {name}")
        if not toolsets or not set(toolsets) <= set(TOOLSETS):
            raise ValueError(f"{name}: unknown toolset")
        if available_when_readonly and not (write or destructive):
            raise ValueError(f"{name}: available_when_readonly requires a write-capable tool")
        REGISTRY[name] = ToolSpec(
            name,
            fn,
            LAYOUT.get(name, toolsets),
            write or destructive,
            available_when_readonly,
            destructive,
            gate,
            inspect.iscoroutinefunction(fn),
            timeout,
            title or name.replace("_", " ").capitalize(),
            tokenless=tokenless,
            session=session,
            offline=offline,
        )
        return fn

    return wrap


def load_all() -> dict[str, ToolSpec]:
    """Import every toolset module (fills REGISTRY)."""
    from .toolsets import (  # noqa: F401
        acquire,
        advanced,
        assets,
        background,
        catalogtool,
        checks,
        client,
        color,
        core,
        edit,
        editing,
        eyes,
        fairlight,
        fallback,
        files,
        fusion,
        ingest,
        loop,
        manual,
        media,
        motion,
        photo,
        plan,
        planparts,
        precise,
        pro_media,
        render,
        selftest,
        session,
        templates,
        titles,
        ui,
        vision,
        vision_pro,
        workbench,
        workflow,
    )

    for spec in REGISTRY.values():
        if not spec.methods:
            spec.methods = api_methods(spec.fn)
    return REGISTRY


def selected(config: Config, has_method: Callable[[str, str], bool] | None = None) -> list[ToolSpec]:
    """Tools to offer: the toolset is on, read-only mode and gates allow it, and this Resolve has at least one of its methods."""
    out = []
    for spec in load_all().values():
        if not set(spec.toolsets) & set(config.toolsets):
            continue
        if spec.write and config.readonly and not spec.available_when_readonly:
            continue
        if spec.gate and not getattr(config, spec.gate):
            continue
        own = spec.methods - common_methods()
        if has_method and own and not any(has_method(*m.split(".")) for m in own):
            continue
        out.append(spec)
    return out


@functools.cache
def common_methods() -> frozenset[str]:
    """Methods the engine itself uses to find projects, timelines and clips; nearly every tool has them."""
    from .engine import Ctx

    found: set[str] = set()
    for name in ("pm", "project", "pool", "gallery", "storage", "timeline", "items", "item", "clips", "folder", "all_folders", "album"):
        member = getattr(Ctx, name)
        found |= api_methods(member.fget if isinstance(member, property) else member)
    return frozenset(found)


@functools.cache
def _names_in(fn: Callable[..., Any]) -> tuple[frozenset[str], frozenset[Callable[..., Any]]]:
    """('Class.Method' texts in a function, helper functions of this package it uses)."""
    from .engine import Ctx

    tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
    names: set[str] = set()
    helpers: set[Callable[..., Any]] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and API_NAME.match(node.value):
            classes, method = node.value.rsplit(".", 1)
            names.update(f"{c}.{method}" for c in classes.split("|"))
        elif isinstance(node, ast.Name):
            target = getattr(fn, "__globals__", {}).get(node.id)
            if inspect.isfunction(target) and target.__module__.startswith("resolve_studio_mcp"):
                helpers.add(target)
            elif isinstance(target, dict):  # tables such as {"action": "Class.Method"}
                for value in target.values():
                    for text in value if isinstance(value, tuple) else (value,):
                        if isinstance(text, str) and API_NAME.match(text):
                            classes, method = text.rsplit(".", 1)
                            names.update(f"{c}.{method}" for c in classes.split("|"))
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in ("c", "self"):
            target = inspect.getattr_static(Ctx, node.attr, None)
            target = target.fget if isinstance(target, property) else target
            if inspect.isfunction(target) and target.__name__ not in ("api", "put"):
                helpers.add(target)
    return frozenset(names), frozenset(helpers)


def api_methods(fn: Callable[..., Any]) -> frozenset[str]:
    """Every 'Class.Method' a tool can reach, found by reading its source and the helpers it uses."""
    seen: set[Callable[..., Any]] = set()
    todo: list[Callable[..., Any]] = [fn]
    out: set[str] = set()
    while todo:
        cur = todo.pop()
        if cur in seen:
            continue
        seen.add(cur)
        names, helpers = _names_in(cur)
        out |= names
        todo += helpers
    return frozenset(out)


TIMELINE = Annotated[str, Field(description="Handle (tl:...) of the timeline to change, from list_timelines or state_snapshot.")]
DRY_RUN = Annotated[bool, Field(description="true: only show the plan and get a confirm_token. false: do it, together with that token.")]
TOKEN = Annotated[str, Field(description="From the dry run of exactly this call. Works once, for five minutes.")]
TRAP = Annotated[bool, Field(description="Only if the user accepted the known problem named in the error TRAP.")]
FORMAT = Annotated[Literal["concise", "detailed"], Field(description="concise leaves out empty values and shortens long lists.")]
SESSION = Annotated[str, Field(description="Id from begin_work_session: the change runs at once, without a dry run.")]
IDEMPOTENCY = Annotated[
    str,
    Field(
        max_length=80,
        pattern=r"^[A-Za-z0-9._:-]*$",
        description="Any id for this change: a retry with the same id answers again without acting twice.",
    ),
]
CONTROL = ("dry_run", "confirm_token", "acknowledge_trap", "response_format", "session", "idempotency_key")


def signature_without_ctx(
    fn: Callable[..., Any], spec: ToolSpec | None = None, acknowledge: bool = False
) -> tuple[inspect.Signature, dict[str, Any]]:
    """The tool's parameters with real types, minus the context parameter, plus the ones every changing tool has."""
    hints = typing.get_type_hints(fn, include_extras=True)
    params = list(inspect.signature(fn).parameters.values())[1:]
    typed = [p.replace(annotation=hints.get(p.name, Any), kind=inspect.Parameter.KEYWORD_ONLY) for p in params if spec is None or p.name != "confirm"]
    if spec is not None:
        kw = inspect.Parameter.KEYWORD_ONLY
        if spec.on_timeline:
            typed = [p for p in typed if p.name != "timeline"]
            typed.append(inspect.Parameter("timeline", kw, default="", annotation=TIMELINE))
        if spec.write and not spec.tokenless:
            typed.append(inspect.Parameter("dry_run", kw, default=True, annotation=DRY_RUN))
            typed.append(inspect.Parameter("confirm_token", kw, default="", annotation=TOKEN))
            if spec.session:
                typed.append(inspect.Parameter("session", kw, default="", annotation=SESSION))
            if acknowledge:
                typed.append(inspect.Parameter("acknowledge_trap", kw, default=False, annotation=TRAP))
        if spec.write:
            typed.append(inspect.Parameter("idempotency_key", kw, default="", annotation=IDEMPOTENCY))
        if not spec.write:
            typed.append(inspect.Parameter("response_format", kw, default="detailed", annotation=FORMAT))
    return inspect.Signature(typed, return_annotation=Any), {p.name: p.annotation for p in typed}

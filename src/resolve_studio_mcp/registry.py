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
from typing import Any

from .config import TOOLSETS, Config

API_NAME = re.compile(r"^[A-Z]\w*(\|[A-Z]\w*)*\.[A-Z]\w+$")


@dataclass
class ToolSpec:
    name: str
    fn: Callable[..., Any]
    toolsets: tuple[str, ...]
    write: bool = False  # changes Resolve or writes files: hidden in read-only mode
    destructive: bool = False  # has actions that need confirm=true
    gate: str | None = None  # Config attribute that must be true
    is_async: bool = False  # gets an AsyncCtx (progress, waiting) instead of a Ctx
    timeout: float | None = None
    title: str = ""
    methods: frozenset[str] = field(default_factory=frozenset)


REGISTRY: dict[str, ToolSpec] = {}


def tool(
    *toolsets: str, write: bool = False, destructive: bool = False, gate: str | None = None, timeout: float | None = None, title: str = ""
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def wrap(fn: Callable[..., Any]) -> Callable[..., Any]:
        name = fn.__name__
        if name in REGISTRY:
            raise ValueError(f"duplicate tool {name}")
        if not toolsets or not set(toolsets) <= set(TOOLSETS):
            raise ValueError(f"{name}: unknown toolset")
        REGISTRY[name] = ToolSpec(
            name,
            fn,
            toolsets,
            write or destructive,
            destructive,
            gate,
            inspect.iscoroutinefunction(fn),
            timeout,
            title or name.replace("_", " ").capitalize(),
        )
        return fn

    return wrap


def load_all() -> dict[str, ToolSpec]:
    """Import every toolset module (fills REGISTRY)."""
    from .toolsets import advanced, color, core, edit, fairlight, fusion, media, photo, render, vision  # noqa: F401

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
        if spec.write and config.readonly:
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


def signature_without_ctx(fn: Callable[..., Any]) -> tuple[inspect.Signature, dict[str, Any]]:
    """The tool's parameters with real types, minus the first (context) parameter."""
    hints = typing.get_type_hints(fn, include_extras=True)
    params = list(inspect.signature(fn).parameters.values())[1:]
    typed = [p.replace(annotation=hints.get(p.name, Any), kind=inspect.Parameter.KEYWORD_ONLY) for p in params]
    return inspect.Signature(typed, return_annotation=Any), {p.name: p.annotation for p in typed}

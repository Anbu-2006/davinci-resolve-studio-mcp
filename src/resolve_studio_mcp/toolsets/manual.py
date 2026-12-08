"""core: the training manual, for every AI app (also those without skills): learn a topic, and run a recipe."""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

from .. import knowledge, motion_recipes
from ..engine import Ctx
from ..errors import need
from ..registry import tool
from .common import AsyncCtx


def manual() -> dict[str, str]:
    """Every page of the manual: skills and their reference files, by short and by full name."""
    out: dict[str, str] = {}
    for path, text in knowledge.skills().items():
        out[path] = text
        short = path.rsplit("/", 1)[-1].removesuffix(".md")
        out.setdefault(short, text)
    return out


def handover_pages() -> dict[str, str]:
    """How to approach any edit, the chat limits, approvals and troubleshooting (H.2)."""
    from importlib import resources

    folder = resources.files("resolve_studio_mcp").joinpath("data/handover")
    return {f.name.removesuffix(".md"): f.read_text(encoding="utf-8") for f in folder.iterdir() if f.name.endswith(".md")}


def resolve_page(name: str) -> str:
    """Resolve basics per page (media, cut, edit, fusion, color, fairlight, deliver ...)."""
    from importlib import resources

    f = resources.files("resolve_studio_mcp").joinpath(f"data/pages/{name}.md")
    need(
        f.is_file(), "NOT_FOUND", f"There is no page '{name}'.", "Pages: media, cut, edit, fusion, color, fairlight, deliver, photo, ai, interchange."
    )
    return f.read_text(encoding="utf-8")


def quick(text: str, lines: int = 30) -> str:
    """The start of a page, up to its first sections: enough to decide whether to read all of it."""
    body = text.split("---", 2)[-1] if text.startswith("---") else text
    rows = [r for r in body.strip().splitlines()]
    return "\n".join(rows[:lines]) + ("\n\n(more: level='full')" if len(rows) > lines else "")


@tool("core")
async def learn(
    a: AsyncCtx,
    topic: Annotated[
        str,
        Field(
            description="'' = list of topics; e.g. motion-graphics, easing, fusion-basics, node-cookbook, recipe-a-pop-reveal, motion-rubric, shortform-vertical"
        ),
    ] = "",
    level: Annotated[str, Field(description="1 (or quick) = a focused card; 2 (or full) = the whole page; 3 = the API detail")] = "1",
) -> dict[str, Any]:
    """The training manual: how to do motion graphics, easing, Fusion graphs, recipes A to P, the review rubric and how to edit each kind of video, as
    text. For AI apps without skills it is the same knowledge. Works without Resolve."""
    pages = manual()
    if not topic.strip():
        return {
            "topics": sorted(k for k in pages if "/" not in k),
            "start_here": [
                "approach",
                "contract",
                "chat-limits",
                "approvals",
                "troubleshooting",
                "playbooks",
                "motion-graphics",
                "easing",
                "fusion-basics",
                "node-cookbook",
                "motion-rubric",
                "resolve-studio",
            ],
            "recipes": [f"recipe-{r['id']}: {r['name']}" for r in motion_recipes.RECIPES],
        }
    key = topic.strip().lower().removesuffix(".md")
    lvl = {"quick": "1", "full": "2"}.get(level.strip().lower(), level.strip())
    need(lvl in ("1", "2", "3"), "BAD_ARGUMENTS", f"level is 1, 2 or 3 (or quick, full), not '{level}'.")
    if lvl == "3":
        return {"topic": key, "level": "3", "next": {"tool": "guide", "args": {"topic": topic}},
                "note": "Level 3 is the API detail: guide(topic) with a page, a feature or 'Class.Method'."}  # fmt: skip
    extra = handover_pages()
    if key.startswith("page-") or key in extra:
        text = extra.get(key) or resolve_page(key.removeprefix("page-"))
        more = {"next": f"learn topic='{key}' level=2"} if lvl == "1" and len(text.splitlines()) > 60 else {}
        return {"topic": key, "level": lvl, "markdown": text if lvl == "2" else quick(text, 60), "lines": len(text.splitlines()), **more}
    if key in ("playbooks", "playbook") or key.startswith("playbook-"):
        from .. import planner

        books = planner.playbooks()
        pid = key.removeprefix("playbook-").replace("-", "_")
        if pid in books:
            page = planner.playbook_md(pid)
            return {"topic": key, "level": "full", "markdown": page, "lines": len(page.splitlines())}
        return {"topic": "playbooks", "playbooks": {k: v["title"] for k, v in sorted(books.items())}, "next": "learn topic='playbook-<id>'"}
    if key in ("training", "training-index", "blackmagic-training"):
        from .. import planner

        idx = planner.training_index()
        return {"topic": "training", "page": idx["page"], "books": idx["books"], "rules": idx["rules"],
                "note": "Links only: download the books from Blackmagic's page yourself."}  # fmt: skip
    if key in ("contract", "editors-contract", "editor-contract"):
        from .. import contract

        return {"topic": "contract", "level": "full", "markdown": contract.markdown(), "lines": len(contract.CONTRACT)}
    found = pages.get(key) or pages.get(f"recipe-{key}") or next((v for k, v in pages.items() if k.startswith(f"recipe-{key}")), None)
    if found is None:
        import difflib

        near = difflib.get_close_matches(key, [k for k in pages if "/" not in k], 3, 0.5)
        need(
            False,
            "NOT_FOUND",
            f"There is no topic '{topic}'.",
            f"Did you mean {', '.join(near)}?" if near else "Call learn without a topic for the list.",
        )
    full = lvl == "2"
    return {"topic": key, "level": "full" if full else "quick", "markdown": found if full else quick(str(found)), "lines": str(found).count("\n") + 1}


@tool("fusion", write=True, timeout=120, session=True)
def run_recipe(
    c: Ctx,
    recipe: Annotated[str, Field(description="Letter or id, e.g. 'a' or 'a-pop-reveal'; learn topic='' lists them")],
    comp: Annotated[str, Field(description="Composition (fc:...) or clip (ti:...) handle")],
    params: Annotated[
        dict[str, Any],
        Field(description="Changes to the recipe's defaults: start, duration, ease_name, amount, direction, delay, text, role, color, points"),
    ] = {},  # noqa: B006
    only_spec: Annotated[bool, Field(description="Only give the description, change nothing")] = False,
) -> dict[str, Any]:
    """Run a recipe of the manual (A to P: pop, fly-in, kinetic text, write-on, logo reveal, 3D logo, particles, trackers, route, captions, whip,
    picture in picture, punch-in, lower third, speed ramp) on a title or clip: its animation with the recipe's timing, then what is left to do."""
    from .motion import animate

    r = need(motion_recipes.BY_ID.get(recipe.strip().lower()), "NOT_FOUND", f"There is no recipe '{recipe}'.", "learn without a topic lists them.")
    allowed = {"start", "duration", "ease_name", "amount", "direction", "delay", "end", "text", "role", "color", "points", "tool_name"}
    wrong = sorted(set(params) - allowed)
    need(not wrong, "BAD_ARGUMENTS", f"A recipe takes no {', '.join(wrong)}.", f"Use: {', '.join(sorted(allowed))}.")
    out = animate(c, comp, r["preset"], **{**r["params"], **params}, only_spec=only_spec)
    return {"recipe": f"{r['id'][0].upper()}: {r['name']}", **out, "then": r["also"], "checks": r["checks"], "should_show": r["preview"]}

"""build_catalog: the catalog behind capabilities (keys, menus, effects, Fusion tools, manual headings), on any install.

The builder ships with the server (resolve_studio_mcp.catalogkit). It runs as a background program that asks the running Resolve
(reads only, in the open project, which must be allowed) and writes <data folder>/catalog/<version>-<API file>.sqlite. Nothing of
it goes anywhere else.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import catalog, indexer
from ..connection import Absent
from ..engine import Ctx
from ..errors import need
from ..registry import tool
from .common import Wait

KIND = "catalog"


def state(c: Ctx) -> dict[str, Any]:
    idx = c.rt.index
    folder = idx.catalog_dir
    sha = indexer.stub_sha()
    path = catalog.find(folder, sha, idx.api_version) if folder is not None else None
    if path is None:
        return {
            "catalog": None,
            "why": "No catalog for this Resolve yet: capabilities finds tools, API methods and Fusion tools, but not every effect, "
            "key, menu item or manual heading.",
            "next": "build_catalog action=build (with MCP_TEST or another allowed project open).",
        }
    exact = path.name.endswith(f"-{sha[:12]}.sqlite")
    out: dict[str, Any] = {"catalog": path.name, "made_for": catalog.built_for(path), "this_resolve": idx.api_version or "unknown"}
    out |= catalog.summary(path)
    if not exact:
        out["note"] = "Made for an older build of this Resolve and used until a new one is built: build_catalog action=build."
    if "menus" not in out["built"]:
        out["menus"] = "No menu items: the menu walk needs Resolve in front, with the person's approval (scripts/inventory.py)."
    return out


def command(project: str, out: Path) -> list[str]:
    return [sys.executable, "-m", "resolve_studio_mcp.catalogkit.build", "--live", "--project", project, "--out", str(out)]


def finish(out_file: Path) -> Any:
    def read(printed: str) -> dict[str, Any]:
        if out_file.is_file():
            return json.loads(out_file.read_text(encoding="utf-8"))
        return {"built": False, "said": printed.strip().splitlines()[-8:]}

    return read


def wait_for(c: Ctx, job_id: str, wait_seconds: float) -> dict[str, Any]:
    job = c.rt.media.get(job_id)
    need(job.kind == KIND, "BAD_ARGUMENTS", f"{job_id} is not a catalog build.", "Use the job_id that build_catalog gave.")
    end = time.monotonic() + wait_seconds
    while not job.done():
        if time.monotonic() >= end:
            return {
                "finished": False,
                "job_id": job.id,
                "seconds": round(time.monotonic() - job.started),
                "next": "Still building (one to three minutes). Call build_catalog with this job_id.",
            }
        time.sleep(0.5)
    if job.error:
        raise job.error
    answer = dict(job.answer or {})
    if answer.get("built"):
        c.rt.index.reload_catalog()
        answer["next"] = "capabilities now searches the new catalog, e.g. capabilities(query='...', kinds=['keyboard_command'])."
    return {"finished": True, "job_id": job.id, **answer}


@tool("workbench", write=True, offline=True, timeout=60)  # status reads only files: it answers while Resolve is closed
def build_catalog(
    c: Ctx,
    action: Literal["status", "build"] = "status",
    job_id: Annotated[str, Field(description="Ask about a build that is already going")] = "",
    wait_seconds: Wait = 20,
) -> dict[str, Any]:
    """The local catalog that capabilities searches besides the tools: every effect, transition, title, generator, keyboard command,
    menu item, Fusion tool and manual heading of this computer's Resolve, each with its route or why there is none. status says which
    catalog is used and what is in it. build makes it again from the running Resolve as a background job of one to three minutes: it
    only reads (lists, the factory shortcut list, the Fusion registry, the PDF manual) and writes only the catalog file. Use it after a
    Resolve update or when capabilities does not know an effect or key."""
    if job_id:
        return wait_for(c, job_id, wait_seconds)
    if action == "status":
        return state(c)
    running = [j for j in c.rt.media.all.values() if j.kind == KIND and not j.done()]
    if running:
        return wait_for(c, running[0].id, wait_seconds)
    if isinstance(c.app, Absent):  # the build asks the running Resolve: say that it is closed, not 'no project'
        raise c.app.error
    project = c.project_name()
    need(project, "NO_PROJECT", "No project is open in Resolve.", "Open MCP_TEST or another allowed project first.")
    out = c.rt.config.data_subdir("catalog_builds") / f"{time.strftime('%Y%m%d_%H%M%S')}.json"
    c.changing("build the catalog of this Resolve (reads only; writes the catalog file)", project=project, catalog_folder=str(c.rt.index.catalog_dir))
    job = c.rt.media.start(KIND, command(project, out), finish(out))
    return wait_for(c, job.id, wait_seconds)

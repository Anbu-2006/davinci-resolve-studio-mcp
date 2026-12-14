"""acquire: find, pin, quarantine, inspect, install and uninstall outside assets (v0.5.0 Phase 9).

Opt-in toolset. No URL, package name or path comes from the AI: every item is a catalog row, every download is pinned and quarantined,
and every install is recorded with its rollback manifest. Programs and models go through the W.4 package manager.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
import uuid
from typing import Annotated, Any, Literal

from pydantic import Field

from .. import acquire
from ..engine import Ctx
from ..errors import need
from ..plans import PlanStop
from ..registry import tool
from .common import AsyncCtx


def _step(c: Any, what: str, **details: Any) -> None:
    """A file change: a dry run stops here; read-only mode refuses."""
    c.rt.safety.check_readonly()
    if c.planning:
        raise PlanStop(what, **details)


def _few(values: Any, limit: int = 40) -> Any:
    """Keep a large file list out of the chat result (R24); the ledger and fetch.json keep every row."""
    if not isinstance(values, list):
        return values
    return values[:limit] if len(values) <= limit else [*values[:limit], f"... and {len(values) - limit} more"]


def _small_record(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    if "added" in out:
        out["added"] = _few(out["added"])
        out["added_count"] = len(row.get("added") or [])
    if "removed" in out:
        out["removed"] = _few(out["removed"])
        out["removed_count"] = len(row.get("removed") or [])
    return out


def _small_status(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    fetched = dict(out.get("fetch") or {})
    if fetched:
        files = list(fetched.pop("files", []) or [])
        fetched["files"] = _few(files)
        fetched["file_count"] = len(files)
        out["fetch"] = fetched
    if out.get("installed_record"):
        out["installed_record"] = _small_record(out["installed_record"])
    return out


@tool("acquire", offline=True)
def acquire_find(
    c: Ctx,
    query: Annotated[str, Field(description="Ordinary words, e.g. 'free lut' or 'font for titles'")] = "",
    kind: Annotated[str, Field(description="Only this kind: lut, dctl, font, fusion_template, drfx, fuse, script, ofx, vst3, model, program")] = "",
    licence: Annotated[
        str, Field(description="Only this licence class: commercial_ok, attribution_required, copyleft, non_commercial, unknown")
    ] = "",
    trust: Annotated[str, Field(description="Only this trust tier: first_party, curated, community")] = "",
    limit: Annotated[int, Field(ge=1, le=50)] = 20,
) -> dict[str, Any]:
    """Search the shipped acquisition catalog only. These are suggestions with a source, version, licence class and trust; an item
    without a pinned SHA-256 cannot be fetched. Changes nothing and needs no network."""
    rows = acquire.find(query, kind, licence, trust, limit, c.rt.config.data_dir)
    return {
        "items": rows,
        "count": len(rows),
        "note": "Only catalog items can be fetched. Programs and models are installed by packages, not here.",
    }


@tool("acquire", offline=True)
def acquire_status(
    c: Ctx,
    action: Literal["list", "item", "ledger", "quarantine"] = "list",
    item: Annotated[str, Field(description="item: its catalog id")] = "",
) -> dict[str, Any]:
    """What was fetched or installed: one item with its quarantine facts, the install ledger, or the quarantine size. Read-only."""
    data_dir = c.rt.config.data_dir
    if action == "item":
        need(item, "BAD_ARGUMENTS", "action=item needs item.", "Use acquire_find first.")
        return _small_status(acquire.status(item, data_dir))
    if action == "ledger":
        rows = acquire.ledger(data_dir)
        return {"ledger": str(acquire.ledger_path(data_dir)), "rows": [_small_record(row) for row in rows[-20:]], "total": len(rows)}
    if action == "quarantine":
        folder = data_dir / "quarantine" / "acquire"
        files = [f for f in folder.rglob("*") if f.is_file()] if folder.is_dir() else []
        return {"folder": str(folder), "items": len({f.relative_to(folder).parts[0] for f in files}), "files": len(files),
                "mb": round(sum(f.stat().st_size for f in files) / 2**20, 1)}  # fmt: skip
    rows = acquire.ledger(data_dir)
    latest: dict[str, dict[str, Any]] = {}
    for row in rows:
        latest[row.get("id", "")] = row
    return {
        "installed": [row for row in latest.values() if row.get("event") == "installed"],
        "removed": [row for row in latest.values() if row.get("event") == "removed"],
        "note": "action=ledger shows every event; action=item shows one with its fetch checks.",
    }


@tool("acquire", write=True, gate="enable_network", timeout=120)
async def acquire_fetch(
    a: AsyncCtx,
    item: Annotated[str, Field(description="A catalog id from acquire_find")],
) -> dict[str, Any]:
    """Download one pinned catalog item into a fresh quarantine and inspect it as a background job: hash, archive safety, file types,
    code-like calls, Authenticode and Windows Defender. It never runs the download and never installs anything."""
    e = acquire.item(item)
    if e.get("manager"):
        return {"item": item, "done": False, "next": f"packages action=plan package={e['manager']['id']}",
                "why": "Programs and models install through the package manager."}  # fmt: skip
    acquire.require_pin(e)
    need(e["trust"] != "blocked", "LICENSE_BLOCKED", f"{item} comes from a blocked source.")
    size = int(e.get("download_mb") or 0)
    need(size > 0, "BAD_ARGUMENTS", f"{item} does not say its download size.")
    cfg = a.config
    await a.run(
        lambda c: _step(
            c, "download and inspect an outside item", item=item, source=e["source_url"], quarantine=str(acquire.quarantine(cfg.data_dir, item))
        ),
        write=True,
    )
    folder = cfg.data_dir / "worker" / "args"
    folder.mkdir(parents=True, exist_ok=True)
    result = acquire.quarantine(cfg.data_dir, item) / "fetch.json"
    plan = folder / f"acquire-{item}-{int(time.time())}-{uuid.uuid4().hex[:6]}.json"
    plan.write_text(json.dumps({"item": item, "data_dir": str(cfg.data_dir), "result": str(result)}), encoding="utf-8")
    argv = [sys.executable, "-I", "-m", "resolve_studio_mcp.acquire", "fetch", str(plan)]
    job = a.rt.jobq.submit(
        "acquire", argv, {"cls": "io", "disk_mb": max(size * 2, 10)}, "acquire.fetch", {"item": item}, [str(result)], "", "acquire_fetch"
    )
    return {"item": item, "job": a.rt.jobq.get(job), "next": f"jobs action=wait job={job}"}


def _approval_details(item: str, config: Any) -> dict[str, Any]:
    e = acquire.item(item)
    fetched = acquire.fetch_result(item, config.data_dir) or {}
    root_kind, root = acquire._root_for(e, config)
    return {
        "item": item,
        "title": e["title"],
        "source": e["source_url"],
        "version": e.get("version", ""),
        "sha256": e.get("sha256"),
        "licence": e["licence"],
        "trust": e["trust"],
        "defender": fetched.get("defender"),
        "signatures": fetched.get("signatures"),
        "destination": root_kind,
        "path": str(root),
        "admin": e["admin"],
        "restart": e["restart"],
        "verify": e["verify"],
    }


@tool("acquire", destructive=True, timeout=300)
async def acquire_install(
    a: AsyncCtx,
    item: Annotated[str, Field(description="A fetched catalog id")],
    project_use: Literal["commercial", "personal"] = "commercial",
    accept_unknown_licence: Annotated[bool, Field(description="Only after the person read the licence page and said yes")] = False,
) -> dict[str, Any]:
    """Install a fetched data asset after the pipeline checks, or tell where a program/model installs. Code, admin installs and any
    licence that is not commercial_ok need the person's live approval; data-only items use auto_approve_data_assets only when it is on."""
    e = acquire.item(item)
    if e.get("manager"):
        return {
            "item": item,
            "done": False,
            "next": f"packages action=plan package={e['manager']['id']}",
            "why": "Programs and models install through the package manager, with its own approval.",
        }
    need(e["trust"] != "blocked", "LICENSE_BLOCKED", f"{item} comes from a blocked source.")
    need(not e["admin"], "ADMIN_REQUIRED", f"{item} needs the Windows administrator helper, which is not built yet.",
         "Do not install it. Use the vendor's own installer only after the person agrees.")  # fmt: skip
    need(e["licence"]["class"] != "unknown" or accept_unknown_licence or project_use == "personal", "LICENSE_UNKNOWN",
         f"{item}'s licence is unknown.", "Read its licence page, then call again with accept_unknown_licence=true only if the person agrees.")  # fmt: skip
    need(not (e["licence"]["class"] == "non_commercial" and project_use == "commercial"), "LICENSE_BLOCKED",
         f"{item} is non-commercial and this is a commercial job.")  # fmt: skip
    fetched = acquire.fetch_result(item, a.config.data_dir)
    need(fetched is not None, "NOT_FOUND", f"{item} is not fetched.", f"Run acquire_fetch item={item} first.")
    data_only = e["kind"] in acquire.DATA_KINDS and not e["licence"].get("code", False)
    auto = bool(a.config.auto_approve_data_assets and data_only and e["licence"]["class"] == "commercial_ok")
    if not auto:
        from .workbench import require_approval

        await require_approval(a, "acquire_install", {"item": item, "project_use": project_use, "accept_unknown_licence": accept_unknown_licence},
                               f"Install {e['title']}", _approval_details(item, a.config))  # fmt: skip
    row = await asyncio.to_thread(acquire.install, item, a.config, project_use, auto)
    return {"item": item, "installed": _small_record(row), "verify": row["verify"], "restart": e["restart"], "next": e["verify"]}


@tool("acquire", destructive=True, timeout=180)
async def acquire_uninstall(
    a: AsyncCtx,
    item: Annotated[str, Field(description="An installed catalog id")],
) -> dict[str, Any]:
    """Remove only the files this server installed for one item, restore anything it backed up, and record the removal. Needs the
    person's approval. A package or model is removed with packages action=remove instead."""
    e = acquire.item(item)
    if e.get("manager"):
        return {"item": item, "done": False, "next": f"packages action=remove package={e['manager']['id']}"}
    need(acquire.installed(item, a.config.data_dir), "NOT_FOUND", f"{item} is not installed by this server.", "See acquire_status action=ledger.")
    from .workbench import require_approval

    await require_approval(a, "acquire_uninstall", {"item": item}, f"Remove {e['title']}", _approval_details(item, a.config))
    row = await asyncio.to_thread(acquire.uninstall, item, a.config)
    return {"item": item, **_small_record(row)}

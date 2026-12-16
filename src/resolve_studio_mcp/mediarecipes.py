"""Typed recipes instead of a shell (v0.5.0 W.3, R38). A recipe is a shipped YAML manifest (data/media_recipes/*.yaml): a runner, typed
parameters, a fixed argument template, a resource class and needs. The AI picks a recipe and gives parameters; it never writes a
command line or an ffmpeg filter.

Running: an argument list (shell=False) with the absolute program, whose sha256 is pinned on first use and checked before every
job (a swapped program is refused); never a .bat/.cmd; ffmpeg with -protocol_whitelist file,pipe; Python helpers as python -I.
"""

from __future__ import annotations

import hashlib
import json
import string
import sys
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

from . import mediacheck, paths
from .errors import ResolveError, need


@cache
def load() -> dict[str, dict[str, Any]]:
    folder = resources.files("resolve_studio_mcp.data").joinpath("media_recipes")
    out = {}
    for f in folder.iterdir():
        if f.name.endswith(".yaml"):
            r = yaml.safe_load(f.read_text(encoding="utf-8"))
            out[r["id"]] = r
    return dict(sorted(out.items()))


def describe(recipe: dict[str, Any]) -> dict[str, Any]:
    return {"recipe": recipe["id"], "what": recipe["title"], "class": recipe["class"], "params": recipe["params"]}


# ------------------------------------------------------------------------------------ pinned programs
def pinned(exe: Path, store: Path) -> str:
    """sha256 of a program; pinned on first use; a later change is refused (the person re-pins in workbench_status)."""
    if exe.suffix.lower() in (".bat", ".cmd"):
        raise ResolveError("PATH_NOT_ALLOWED", f"{exe.name} is a batch file: never run (BatBadBut).")
    data = json.loads(store.read_text(encoding="utf-8")) if store.is_file() else {}
    st = exe.stat()
    key = str(exe).lower()
    row = data.get(key)
    if row and row["size"] == st.st_size and row["mtime"] == st.st_mtime:
        return row["sha256"]
    h = hashlib.sha256()
    with exe.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    digest = h.hexdigest()
    if row and row["sha256"] != digest:
        raise ResolveError(
            "PATH_NOT_ALLOWED",
            f"{exe.name} changed since it was pinned (sha256 {row['sha256'][:12]} -> {digest[:12]}).",
            "If you updated it on purpose, re-pin it at the PC (workbench_status shows how); until then recipes that need it do not run.",
        )
    data[key] = {"sha256": digest, "size": st.st_size, "mtime": st.st_mtime}
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return digest


def program(name: str, store: Path) -> str:
    exe = Path(mediacheck.program(name)).resolve()
    pinned(exe, store)
    return str(exe)


# ------------------------------------------------------------------------------------ parameters
def check(recipe: dict[str, Any], given: dict[str, Any], roots: paths.Roots) -> dict[str, Any]:
    """Typed values for every parameter, or BAD_ARGUMENTS / PATH_NOT_ALLOWED naming the parameter."""
    spec = recipe["params"]
    extra = set(given) - set(spec)
    need(not extra, "BAD_ARGUMENTS", f"{recipe['id']} has no parameter {', '.join(sorted(extra))}.", f"Parameters: {', '.join(spec)}.")
    out: dict[str, Any] = {}
    for name, p in spec.items():
        if p["type"] == "path_out":
            continue
        v = given.get(name, p.get("default"))
        need(v is not None, "BAD_ARGUMENTS", f"{recipe['id']} needs {name}.")
        t = p["type"]
        if t == "path_in":
            src = roots.read(str(v))
            need(src.is_file(), "BAD_ARGUMENTS", f"{name} must be a file.")
            out[name], out["_src"] = str(src), src
        elif t == "enum":
            need(str(v) in [str(x) for x in p["values"]], "BAD_ARGUMENTS", f"{name} must be one of {p['values']}.")
            out[name] = str(v)
        elif t in ("int", "float"):
            try:
                num = int(v) if t == "int" else float(v)
            except (TypeError, ValueError) as e:
                raise ResolveError("BAD_ARGUMENTS", f"{name} must be a number.") from e
            need(p["min"] <= num <= p["max"], "BAD_ARGUMENTS", f"{name} must be from {p['min']} to {p['max']}.")
            out[name] = str(num)
        elif t == "points":
            out[name] = curve(name, v, p)
        else:
            raise ResolveError("INTERNAL", f"unknown parameter type {t} in {recipe['id']}")
    for name, p in spec.items():
        if p["type"] != "path_out":
            continue
        src = out.get("_src")
        fields = {k: v for k, v in out.items() if not k.startswith("_")} | ({"stem": src.stem[:60], "ext": src.suffix} if src else {})
        raw = str(given.get(name) or string.Formatter().vformat(p["default"], (), fields))
        need(
            Path(raw.split(":", 1)[-1]).suffix.lower() in p.get("suffix", [Path(raw).suffix]),
            "BAD_ARGUMENTS",
            f"{name} must end in {p.get('suffix')}.",
        )
        folder_raw = raw.rsplit("/", 1)[0] if "/" in raw.split(":", 1)[-1] else ""
        if folder_raw:
            make_folders(folder_raw, roots)
        target, _ = roots.write(raw, overwrite=True)
        target = paths.free_name(target)
        out[name], out["_out"] = str(target), target
    return out


def curve(name: str, given: Any, p: dict[str, Any]) -> str:
    """[[seconds, dB], ...] -> an ffmpeg gain expression built here from checked numbers only (the AI never writes ffmpeg).
    Straight lines in dB between the points; the first and last level hold before and after."""
    pts = given if isinstance(given, list) else []
    need(
        p["min_points"] <= len(pts) <= p["max_points"], "BAD_ARGUMENTS", f"{name} needs {p['min_points']} to {p['max_points']} points [seconds, dB]."
    )
    rows: list[tuple[float, float]] = []
    for pt in pts:
        need(isinstance(pt, (list, tuple)) and len(pt) == 2, "BAD_ARGUMENTS", f"Each point of {name} is [seconds, dB].")
        try:
            sec, db = float(pt[0]), float(pt[1])
        except (TypeError, ValueError) as e:
            raise ResolveError("BAD_ARGUMENTS", f"Each point of {name} is two numbers [seconds, dB].") from e
        need(0 <= sec <= p["seconds_max"], "BAD_ARGUMENTS", f"Seconds in {name} must be from 0 to {p['seconds_max']}.")
        need(p["db_min"] <= db <= p["db_max"], "BAD_ARGUMENTS", f"dB in {name} must be from {p['db_min']} to {p['db_max']}.")
        need(not rows or sec > rows[-1][0], "BAD_ARGUMENTS", f"The seconds in {name} must go up from point to point.")
        rows.append((sec, db))

    def n(x: float) -> str:
        return f"{x:.4f}"

    (t0, d0), (tn, dn) = rows[0], rows[-1]
    terms = [f"lt(t,{n(t0)})*({n(d0)})"]
    for (ta, da), (tb, db) in zip(rows, rows[1:]):
        terms.append(f"gte(t,{n(ta)})*lt(t,{n(tb)})*(({n(da)})+(({n(db)})-({n(da)}))*(t-{n(ta)})/({n(tb - ta)}))")
    terms.append(f"gte(t,{n(tn)})*({n(dn)})")
    return f"pow(10,({'+'.join(terms)})/20)"


def make_folders(raw: str, roots: paths.Roots) -> None:
    root, _, rel = raw.partition(":")
    here = f"{root}:"
    for part in paths.check_parts(rel):
        here = f"{here}{'' if here.endswith(':') else '/'}{part}"
        try:
            roots.read(here)
        except ResolveError:
            target, _ = roots.write(here)
            target.mkdir()


# ------------------------------------------------------------------------------------ the job
def build(recipe: dict[str, Any], values: dict[str, Any], config: Any) -> list[str]:
    store = config.data_dir / "pinned_programs.json"
    public = {k: v for k, v in values.items() if not k.startswith("_")}
    runner = recipe["runner"]
    from .testmedia.recipes import font

    public["font"] = font()  # SERVER-filled: the system font for drawtext (Windows ffmpeg has no font config), never from the AI
    if runner in ("ffmpeg", "ffprobe"):
        fill = [string.Formatter().vformat(str(x), (), public) for x in recipe["argv"]]
        head = [program(runner, store), "-hide_banner", "-nostdin"]
        return [*head, *(["-n"] if runner == "ffmpeg" else []), *fill]  # -n: never overwrite
    args = {**public, "action": recipe.get("action", "")}
    file = config.data_dir / "worker" / "args" / f"{recipe['id']}-{hashlib.sha1(json.dumps(args, sort_keys=True).encode()).hexdigest()[:10]}.json"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(args), encoding="utf-8")
    helper = "worker" if runner == "worker" else recipe["action"]
    return [sys.executable, "-I", "-m", "resolve_studio_mcp.recipe_helpers", helper, str(file)]


def submit(recipe_id: str, given: dict[str, Any], config: Any, jobq: Any, created_by: str = "") -> dict[str, Any]:
    recipes = load()
    need(recipe_id in recipes, "BAD_ARGUMENTS", f"There is no recipe {recipe_id}.", f"Recipes: {', '.join(recipes)}.")
    recipe = recipes[recipe_id]
    values = check(recipe, given, config.roots())
    argv = build(recipe, values, config)
    needs = {**recipe.get("needs", {}), "cls": recipe["class"]}
    outputs = [str(values["_out"])] if "_out" in values else []
    job = jobq.submit(recipe_id[:2], argv, needs, recipe_id, {k: v for k, v in values.items() if not k.startswith("_")}, outputs, "", created_by)
    return {"job": jobq.get(job), "next": "jobs action=wait job=" + job}

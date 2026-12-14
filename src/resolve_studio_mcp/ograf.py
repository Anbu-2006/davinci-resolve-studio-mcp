"""Checks and packaging for web graphics that Resolve places as clips (pro upgrade M3): EBU OGraf v1 and Lottie.

The rules come from Resolve's own developer documentation on this PC (Developer/OGraf HTML Templates: Resolve integration, manifest
reference, packaging): Resolve renders OGraf in non-real-time, so the manifest must say supportsNonRealTime=true, and the graphic must
implement goToTime() and setActionsSchedule() beside the OGraf actions; at most 20 schema properties and 10 custom actions; everything
inside the package (no fetches from the internet, no video or audio playback). A raw folder (<name>.ograf.json + script) or a .drfx
bundle is turned into a .ograf file (a ZIP) here, so it can be imported into the media pool and placed with an exact frame range
(the AppendToTimeline crash with frame ranges for OGraf and Lottie clips was fixed in Resolve 21.1.2).
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Any

from .errors import ResolveError

SCHEMA_URL = "https://ograf.ebu.io/v1/specification/json-schemas/graphics/schema.json"
METHODS = ("load", "dispose", "playAction", "stopAction", "updateAction")
NRT_METHODS = ("goToTime", "setActionsSchedule")
MAX_PROPERTIES, MAX_CUSTOM_ACTIONS = 20, 10
REMOTE = re.compile(
    r"""(?:\bfetch\s*\(|XMLHttpRequest|WebSocket\s*\(|EventSource\s*\(|navigator\.sendBeacon|import\s*\(\s*['"]https?:|from\s+['"]https?:|(?:src|href)\s*=\s*['"]https?:|url\(\s*['"]?https?:)"""
)
MEDIA = re.compile(
    r"""(?:<\s*(?:video|audio)\b|createElement\(\s*['"](?:video|audio)['"]|new\s+Audio\s*\(|\.play\(\s*\)\s*;?\s*//\s*media|HTMLMediaElement|getUserMedia)""",
    re.I,
)
LOTTIE_KEYS = ("v", "fr", "ip", "op", "w", "h", "layers")


def _read_zip_text(z: zipfile.ZipFile, name: str) -> str:
    return z.read(name).decode("utf-8", "replace")


def check_manifest(manifest: dict[str, Any], script: str) -> tuple[list[str], list[str]]:
    """(problems, warnings) of an OGraf manifest and its main script. Problems stop the import."""
    bad, warn = [], []
    if manifest.get("$schema") != SCHEMA_URL:
        bad.append(f"$schema must be {SCHEMA_URL}")
    gid = str(manifest.get("id") or "")
    if not gid or "/" in gid:
        bad.append("id is missing or has a '/'")
    if not str(manifest.get("name") or "").strip():
        bad.append("name is missing")
    if not str(manifest.get("main") or "").strip():
        bad.append("main (the script file) is missing")
    if manifest.get("supportsNonRealTime") is not True:
        bad.append("supportsNonRealTime must be true (Resolve renders OGraf frame by frame)")
    if manifest.get("supportsRealTime") is True:
        warn.append("supportsRealTime should be false for Resolve")
    step = manifest.get("stepCount", 1)
    if step not in (0, 1):
        bad.append("stepCount must be 0 (fire and forget) or 1 (play shows, stop hides) for a clip on a timeline")
    props = ((manifest.get("schema") or {}).get("properties") or {}) if isinstance(manifest.get("schema"), dict) else {}
    if len(props) > MAX_PROPERTIES:
        bad.append(f"schema has {len(props)} properties; Resolve shows at most {MAX_PROPERTIES}")
    if len(manifest.get("customActions") or []) > MAX_CUSTOM_ACTIONS:
        bad.append(f"more than {MAX_CUSTOM_ACTIONS} customActions")
    for req in manifest.get("renderRequirements") or []:
        if isinstance(req, dict) and req.get("accessToPublicInternet") is True:
            bad.append("renderRequirements asks for the public internet; a graphic must be self-contained")
    for m in (*METHODS, *NRT_METHODS):
        if not re.search(rf"\b{m}\s*\(", script):
            (bad if m in NRT_METHODS or m in ("load", "playAction", "stopAction") else warn).append(f"the script has no {m}()")
    if REMOTE.search(script):
        bad.append("the script loads something from the internet (fetch, a remote import or an http(s) source)")
    if MEDIA.search(script):
        bad.append("the script plays video or audio; OGraf graphics in Resolve must not")
    return bad, warn


def check_lottie(data: dict[str, Any]) -> tuple[list[str], list[str]]:
    bad, warn = [], []
    missing = [k for k in LOTTIE_KEYS if k not in data]
    if missing:
        bad.append(f"not a Lottie animation (missing {', '.join(missing)})")
    for a in data.get("assets") or []:
        if isinstance(a, dict) and re.match(r"https?:", str(a.get("u", "")) + str(a.get("p", ""))):
            bad.append(f"asset '{a.get('id')}' is loaded from the internet")
    if data.get("fr") and data.get("op") is not None and data.get("ip") is not None:
        warn.append(f"{(float(data['op']) - float(data['ip'])) / float(data['fr']):.2f} s at {float(data['fr']):g} fps")
    return bad, warn


def inspect(path: Path) -> dict[str, Any]:
    """What a package is and whether it may go into Resolve: kind, name, problems, warnings, and the manifest or Lottie facts."""
    if not path.exists():
        raise ResolveError("NOT_FOUND", f"There is no file or folder {path}.")
    name = path.name.lower()
    if path.is_dir() or name.endswith(".ograf.json"):
        folder = path if path.is_dir() else path.parent
        found = [path] if path.is_file() else sorted(folder.glob("*.ograf.json"))
        if not found:
            raise ResolveError("BAD_ARGUMENTS", f"{folder} has no .ograf.json manifest.")
        manifest = json.loads(found[0].read_text(encoding="utf-8"))
        script_file = folder / str(manifest.get("main") or "")
        script = script_file.read_text(encoding="utf-8", errors="replace") if script_file.is_file() else ""
        bad, warn = check_manifest(manifest, script)
        if not script_file.is_file():
            bad.append(f"main '{manifest.get('main')}' is not in the folder")
        return {"kind": "ograf_folder", "manifest": found[0], "id": manifest.get("id"), "name": manifest.get("name"), "problems": bad, "warnings": warn,
                "duration_s": (manifest.get("v_bmd") or {}).get("duration")}  # fmt: skip
    if name.endswith((".ograf", ".drfx")):
        with zipfile.ZipFile(path) as z:
            manifests = [
                n for n in z.namelist() if n.lower().endswith(".ograf.json") or n.lower().endswith("/ograf.json") or n.lower() == "ograf.json"
            ]
            if not manifests:
                raise ResolveError("BAD_ARGUMENTS", f"{path.name} has no OGraf manifest inside.")
            rows = []
            for m in manifests:
                manifest = json.loads(_read_zip_text(z, m))
                main = str(Path(m).parent / str(manifest.get("main") or "")).replace("\\", "/").lstrip("./")
                script = _read_zip_text(z, main) if main in z.namelist() else ""
                bad, warn = check_manifest(manifest, script)
                if main not in z.namelist():
                    bad.append(f"main '{manifest.get('main')}' is not in the package")
                rows.append({"manifest": m, "id": manifest.get("id"), "name": manifest.get("name"), "problems": bad, "warnings": warn,
                             "duration_s": (manifest.get("v_bmd") or {}).get("duration")})  # fmt: skip
        kind = "drfx" if name.endswith(".drfx") else "ograf"
        return {"kind": kind, "templates": rows, "problems": [p for r in rows for p in r["problems"]], "warnings": [w for r in rows for w in r["warnings"]],
                "name": rows[0]["name"], "id": rows[0]["id"], "duration_s": rows[0]["duration_s"]}  # fmt: skip
    if name.endswith(".lottie"):
        with zipfile.ZipFile(path) as z:
            anims = [n for n in z.namelist() if n.lower().startswith("animations/") and n.lower().endswith(".json")]
            if not anims:
                raise ResolveError("BAD_ARGUMENTS", f"{path.name} has no animations/*.json inside.")
            bad, warn = check_lottie(json.loads(_read_zip_text(z, anims[0])))
        return {"kind": "lottie", "problems": bad, "warnings": warn, "name": path.stem}
    if name.endswith(".json"):
        bad, warn = check_lottie(json.loads(path.read_text(encoding="utf-8")))
        return {"kind": "lottie_json", "problems": bad, "warnings": warn, "name": path.stem}
    if name.endswith((".mov", ".png", ".exr")) or path.is_dir():
        return {"kind": "alpha_video", "problems": [], "warnings": [], "name": path.stem}
    raise ResolveError(
        "BAD_ARGUMENTS",
        f"{path.suffix} is no OGraf, Lottie or alpha video package.",
        "Use .ograf, .ograf.json, .drfx, .lottie, Lottie .json or a .mov.",
    )


def pack_folder(manifest: Path, out_dir: Path) -> Path:
    """A raw OGraf folder as one .ograf ZIP (manifest and every file next to it), named after the manifest."""
    folder = manifest.parent
    base = manifest.name[: -len(".ograf.json")]
    out = out_dir / f"{base}.ograf"
    out_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file() and not f.name.startswith("."):
                z.write(f, f.relative_to(folder).as_posix())
    return out


def unpack_drfx(drfx: Path, out_dir: Path) -> list[Path]:
    """Every OGraf template inside a .drfx bundle as its own .ograf file (the bundle itself is a template folder, not a clip)."""
    out: list[Path] = []
    out_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(drfx) as z:
        names = z.namelist()
        for m in [n for n in names if n.lower().endswith(".ograf.json")]:
            manifest = json.loads(_read_zip_text(z, m))
            folder = str(Path(m).parent).replace("\\", "/")
            base = Path(m).name[: -len(".ograf.json")]
            main = (folder + "/" + str(manifest.get("main") or "")).lstrip("./")
            target = out_dir / f"{base}.ograf"
            with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zo:
                zo.writestr(f"{base}.ograf.json", z.read(m))
                if main in names:
                    zo.writestr(str(manifest.get("main")), z.read(main))
            out.append(target)
    return out

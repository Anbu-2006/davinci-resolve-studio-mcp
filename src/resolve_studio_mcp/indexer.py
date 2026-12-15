"""Build the local capability index from the user's own DaVinci Resolve installation.

Nothing from Blackmagic is shipped with this package. At install time (and whenever the Resolve
version changes) this module reads, from the user's machine:

* the scripting stub ``DaVinciResolveScript.pyi`` plus ``README.md`` and ``CHANGELOG.md``;
* the Fusion tool reference (``FusionToolReference.md`` / ``FusionTools.md``);
* the README files of the file-based routes (DCTL, LUT, Fuse, Fusion templates, OGraf, OpenFX,
  codec plugins, workflow integrations);
and writes a JSON index into the user's cache directory. Parsing is static: no file is executed,
imported or modified. Only the Python standard library is used.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import platform
import re
import sys
import time
from pathlib import Path
from typing import Any

INDEX_FORMAT = 6  # 6: added_in dates a method by bullets that name its own class (Folder.SetName = 21.2.1)

# ---------------------------------------------------------------------------------------------
# Install locations (overridable with environment variables)
# ---------------------------------------------------------------------------------------------


def default_paths() -> dict[str, Path]:
    """Return the documented Resolve locations for this OS (see Resolve's Scripting README)."""
    sysname = platform.system()
    env = os.environ
    if sysname == "Windows":
        program_data = Path(env.get("PROGRAMDATA", r"C:\ProgramData"))
        program_files = Path(env.get("PROGRAMFILES", r"C:\Program Files"))
        support = program_data / "Blackmagic Design" / "DaVinci Resolve" / "Support"
        app = program_files / "Blackmagic Design" / "DaVinci Resolve"
        developer = support / "Developer"
        lib = app / "fusionscript.dll"
    elif sysname == "Darwin":
        support = Path("/Library/Application Support/Blackmagic Design/DaVinci Resolve")
        app = Path("/Applications/DaVinci Resolve/DaVinci Resolve.app")
        developer = support / "Developer"
        lib = app / "Contents" / "Libraries" / "Fusion" / "fusionscript.so"
    else:
        support = Path("/opt/resolve")
        app = Path("/opt/resolve")
        developer = support / "Developer"
        lib = app / "libs" / "Fusion" / "fusionscript.so"
    paths = {
        "app": app,
        "developer": developer,
        "scripting": developer / "Scripting",
        "fusion_docs": developer / "Fusion",
        "lib": lib,
    }
    overrides = {
        "app": "RESOLVE_STUDIO_MCP_APP_DIR",
        "scripting": "RESOLVE_SCRIPT_API",
        "lib": "RESOLVE_SCRIPT_LIB",
        "developer": "RESOLVE_STUDIO_MCP_DEVELOPER_DIR",
    }
    for key, var in overrides.items():
        if env.get(var):
            paths[key] = Path(env[var])
    if env.get("RESOLVE_STUDIO_MCP_DEVELOPER_DIR"):
        paths["scripting"] = Path(env.get("RESOLVE_SCRIPT_API") or paths["developer"] / "Scripting")
        paths["fusion_docs"] = paths["developer"] / "Fusion"
    return paths


def cache_dir() -> Path:
    from .config import Config

    return Config.from_env().data_dir / "index"


def stub_sha(paths: dict[str, Path] | None = None) -> str:
    """Fingerprint of Resolve's API file; '' without one."""
    stub = (paths or default_paths())["scripting"] / "DaVinciResolveScript.pyi"
    return hashlib.sha256(stub.read_bytes()).hexdigest() if stub.is_file() else ""


def source_stamp(paths: dict[str, Path] | None = None) -> str:
    """Changes whenever Resolve's scripting stub changes, so an updated Resolve rebuilds the index."""
    stub = (paths or default_paths())["scripting"] / "DaVinciResolveScript.pyi"
    if not stub.is_file():
        return ""
    st = stub.stat()
    return f"{st.st_size}-{int(st.st_mtime)}"


# ---------------------------------------------------------------------------------------------
# Risk classification (our own policy, not Blackmagic data)
# ---------------------------------------------------------------------------------------------

# nav: moves the user's view or cursor, changes nothing in the project. export: writes a file, changes nothing in the project.
_NAV = {
    "OpenPage",
    "SetCurrentTimecode",
    "SetCurrentFolder",
    "SetCurrentTimeline",
    "SetCurrentPhotoAlbum",
    "SetCurrentStillAlbum",
    "SetSelectedClip",
    "RefreshFolders",
    "RefreshLUTList",
    "GotoRootFolder",
    "GotoParentFolder",
    "OpenFolder",
    "RevealInStorage",
    "StopRendering",
    "StopCloneMedia",
}
_EXPORT_PREFIX = ("Export", "Archive", "Encrypt")
_FRAME = {"ExportFrame", "ExportThumbnails", "ExportCurrentFrameAsStill"}  # pictures for the AI to look at: read-only
_WRITE_EXACT = {"RemoveMotionBlur", "RemoveFromColorGroup", "ClearMarkInOut", "ClearFlags", "ClearClipColor", "ClearAutoColor", "ResetAllNodeColors"}
_DESTRUCTIVE_PREFIX = (
    "Delete",
    "Clear",
    "Reset",
    "Remove",
    "Uninstall",
    "Unlink",
    "Replace",
    "Quit",
    "Close",
    "Flatten",
    "Finalize",
    "Purge",
    "RippleDelete",
)
_DESTRUCTIVE_EXACT = {
    "LoadProject",
    "SetCurrentDatabase",
    "SetCurrentProjectLibrary",
    "SetRenderJobRemoteWorkstation",
    "DecomposeInPlace",
    "SetStart",  # TimelineItem: extending can overwrite adjacent items.
    "SetEnd",
    "LoadCloudProject",
    "CreateCloudProject",
    "ImportCloudProject",
    "RestoreCloudProject",
    "ApplyGradeFromDRX",
    "ApplyArriCdlLut",
    "LoadUserPreferencesPreset",
    "SetProjectSettingsPreset",
    "InstallExtrasPackage",
    "ConvertTimelineToStereo",
    "ApplyFairlightPresetToCurrentTimeline",
    "DisableBackgroundTasksForCurrentResolveSession",
    "CopyGrades",
}
_SAFE_PREFIX = ("Get", "Is", "List", "Has", "Validate", "Search", "Describe")
_SAFE_EXACT = {"Fusion"}
_OVERRIDES = {"AnalyzeAudioLevels": "safe", "UnlinkProxyMedia": "write"}

# Studio-only per Blackmagic's "DaVinci Resolve 21.1 Studio and iPad Features" table (Desktop column)
# and the Scripting README ("Studio and AI Scripting APIs"). This is a curated fact list, not copied text.
STUDIO_ONLY = {
    "TranscribeAudio",
    "ClearTranscription",
    "SetTranscription",
    "CreateSubtitlesFromAudio",
    "DetectSceneCuts",
    "SmartReframe",
    "CreateMagicMask",
    "RegenerateMagicMask",
    "SetVoiceIsolationState",
    "AnalyzeForIntellisearch",
    "AnalyzeForSlate",
    "GenerateSpeech",
    "RemoveMotionBlur",
    "PerformAudioClassification",
    "PerformMulticamSmartSwitch",
    "AnalyzeDolbyVision",
    "GetExtrasPackages",
    "InstallExtrasPackage",
    "UninstallExtrasPackage",
    "ValidateDCTL",
    "EncryptDCTL",
}
NEEDS_EXTRAS = {"AnalyzeForIntellisearch", "AnalyzeForSlate", "GenerateSpeech"}
ASYNC_STATUS = {  # 21.1.1: non-blocking analysis/render APIs and their status getters
    "TranscribeAudio": "GetTranscribeAudioStatus",
    "AnalyzeForSlate": "GetAnalyzeForSlateStatus",
    "CreateSubtitlesFromAudio": "GetCreateSubtitlesFromAudioStatus",
    "DetectSceneCuts": "GetDetectSceneCutsStatus",
    "SmartReframe": "GetSmartReframeStatus",
    "RenderWithQuickExport": "GetRenderWithQuickExportStatus",
}


def classify_risk(name: str) -> str:
    """safe | nav | export | write | destructive"""
    if name in _OVERRIDES:
        return _OVERRIDES[name]
    if name in _FRAME or name in _SAFE_EXACT:
        return "safe"
    if name in _NAV:
        return "nav"
    if name in _WRITE_EXACT:
        return "write"
    if name in _DESTRUCTIVE_EXACT or name.startswith(_DESTRUCTIVE_PREFIX):
        return "destructive"
    if name.startswith(_SAFE_PREFIX):
        return "safe"
    if name.startswith(_EXPORT_PREFIX):
        return "export"
    return "write"


# ---------------------------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------------------------


def _unparse(node: ast.AST | None) -> str | None:
    return ast.unparse(node) if node is not None else None


def parse_pyi(text: str) -> dict[str, Any]:
    tree = ast.parse(text)
    classes: dict[str, Any] = {}
    typed_dicts: dict[str, Any] = {}
    aliases: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            bases = [ast.unparse(b) for b in node.bases]
            fields = []
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    fields.append({"name": item.target.id, "type": _unparse(item.annotation)})
            methods = []
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    args = item.args
                    defaults = [None] * (len(args.args) - len(args.defaults)) + list(args.defaults)
                    params = []
                    for a, d in zip(args.args, defaults):
                        if a.arg == "self":
                            continue
                        p = {"name": a.arg, "type": _unparse(a.annotation)}
                        if d is not None:
                            p["default"] = ast.unparse(d)
                            p["optional"] = True
                        params.append(p)
                    if args.vararg:
                        params.append({"name": "*" + args.vararg.arg, "type": _unparse(args.vararg.annotation), "optional": True})
                    sig = f"{item.name}({', '.join(p['name'] + ('?' if p.get('optional') else '') for p in params)})"
                    methods.append(
                        {
                            "name": item.name,
                            "params": params,
                            "returns": _unparse(item.returns),
                            "doc": ast.get_docstring(item) or "",
                            "signature": sig,
                        }
                    )
            if any("TypedDict" in b for b in bases):
                typed_dicts[node.name] = {"fields": fields, "doc": ast.get_docstring(node) or ""}
            else:
                classes[node.name] = {"doc": ast.get_docstring(node) or "", "constants": [f["name"] for f in fields], "methods": methods}
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            aliases[node.targets[0].id] = ast.unparse(node.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            # 'X: TypeAlias = Literal[...]' -> keep the value, not the word TypeAlias
            aliases[node.target.id] = _unparse(node.value if node.value is not None else node.annotation) or ""
    return {"classes": classes, "typed_dicts": typed_dicts, "aliases": aliases}


def parse_changelog(text: str) -> dict[str, dict[str, list[str]]]:
    """Return {version: {"Added": [...], "Addressed": [...], "Notes": [...]}}."""
    out: dict[str, dict[str, list[str]]] = {}
    version, section = None, None
    for line in text.splitlines():
        m = re.match(r"^##\s+([0-9][0-9.]*)\s*$", line)
        if m:
            version, section = m.group(1), None
            out[version] = {}
            continue
        m = re.match(r"^(Added|Addressed|Notes|Removed|Changed):\s*$", line.strip())
        if m and version:
            section = m.group(1)
            out[version].setdefault(section, [])
            continue
        if version and section and line.strip().startswith("- "):
            out[version][section].append(line.strip()[2:])
    return out


def _version_key(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split(".") if x.isdigit())


def added_versions(changelog: dict[str, dict[str, list[str]]], method_names: set[str], classes: dict[str, set[str]] | None = None) -> dict[str, str]:
    """Oldest changelog version whose "Added" bullets mention the method (by exact word): under the bare name for any bullet, and with
    `classes` (class -> its methods) also under "Class.Method" when the bullet names that class, and under "free:Name" when it names no
    class that has the method. See added_in."""
    found: dict[str, str] = {}
    classes = classes or {}
    for version in sorted(changelog, key=_version_key):
        for bullet in changelog[version].get("Added", []):
            words = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", bullet))
            # "Get/SetAutoColorEnabled" style shorthand
            for m in re.finditer(r"\bGet/Set([A-Z][A-Za-z0-9]+)", bullet):
                words.update({"Get" + m.group(1), "Set" + m.group(1)})
            for name in method_names & words:
                found.setdefault(name, version)
                owners = [cls for cls in classes if cls in words and name in classes[cls]]
                for cls in owners:
                    found.setdefault(f"{cls}.{name}", version)
                if not owners:
                    found.setdefault(f"free:{name}", version)
    return found


def added_in(added: dict[str, str], cls: str, name: str) -> str:
    """The version that added Class.Method. A bullet that names its class, or one that names no class with this method, dates it (the
    oldest of the two): 21.2.1's "Folder.SetName" is not dated by 20.2's "TimelineItem and MediaPoolItem support for SetName". When
    only bullets about other classes name it, the oldest of them is kept: possibly too new, so the tools take the fallback, never a call
    that fails."""
    own = [v for v in (added.get(f"{cls}.{name}"), added.get(f"free:{name}")) if v]
    return min(own, key=_version_key) if own else added.get(name) or "<=20.x"


def parse_readme_deprecated(text: str) -> set[str]:
    m = re.search(r"## Deprecated Resolve API Functions(.*?)(\n## |\Z)", text, re.S)
    if not m:
        return set()
    return set(re.findall(r"^([A-Z][A-Za-z]+)\(", m.group(1), re.M)) | set(re.findall(r"^[A-Za-z]+\.([A-Z][A-Za-z]+)\(", m.group(1), re.M))


def parse_fusion_reference(text: str, overview: str | None) -> dict[str, Any]:
    categories: dict[str, str] = {}
    if overview:
        for m in re.finditer(r"^- \*\*([^*]+)\*\* \([^)]*\): (.+)$", overview, re.M):
            for name in m.group(2).split(", "):
                categories[name.strip()] = m.group(1).strip()
    tools: dict[str, Any] = {}
    sections = re.split(r"^## ", text, flags=re.M)
    for sec in sections[1:]:
        head, _, body = sec.partition("\n")
        m = re.match(r"(.+?) \(`([A-Za-z0-9_.]+)`\)\s*$", head.strip())
        if not m:
            continue
        display, script_id = m.group(1).strip(), m.group(2)
        meta = re.search(r"^\*\*Category:\*\*\s*([^·\n]+)", body, re.M)
        short = re.search(r"\*\*Short name:\*\*\s*([^·\n]+)", body)
        controls = []
        in_table = False
        for line in body.splitlines():
            if line.startswith("| Control | ID |"):
                in_table = True
                continue
            if in_table:
                if not line.startswith("|"):
                    in_table = False
                    continue
                if line.startswith("|---"):
                    continue
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                if len(cells) >= 3:
                    ids = re.findall(r"`([^`]+)`", cells[1])
                    controls.append({"label": cells[0], "ids": ids, "type": cells[2], "default": cells[3] if len(cells) > 3 else ""})
        first_para = next((p.strip() for p in body.split("\n\n")[1:] if p.strip() and not p.startswith(("|", "**", "#"))), "")
        tools[script_id] = {
            "name": display,
            "category": (meta.group(1).strip() if meta else categories.get(display)),
            "short_name": short.group(1).strip() if short else None,
            "summary": first_para[:300],
            "controls": controls,
            "script_only_limits": "only be placed" in body or "cannot be set from a script" in body.lower(),
        }
    return {"tools": tools, "categories": sorted(set(categories.values()))}


FILE_ROUTES = {
    # route letter, developer sub-folder, README name, what it reaches
    "dctl": ("F", "DaVinciCTL", "README.txt", "Custom colour transforms / transitions as .dctl files in the LUT folder"),
    "lut": ("F", "LUT", "README.txt", "1D/3D LUT files (.cube etc.) in the master LUT folder"),
    "fuse": ("F", "Fusion Fuse", "Fuse Read Me.txt", "Lua Fusion tools (.fuse) loaded at startup"),
    "fusion_templates": ("G", "Fusion Templates", "README.txt", "Fusion macros / titles / transitions / generators (.setting)"),
    "ograf": ("H", "OGraf HTML Templates", "README.txt", "HTML graphics templates (OGraf) used by Fusion's OGrafLoader"),
    "openfx": ("D", "OpenFX", "README.txt", "OFX 1.4 plugin SDK (third-party effects)"),
    "codec_plugin": ("L", "CodecPlugin", "README.txt", "Encoder plugin SDK (Studio): render codecs, not an automation route"),
    "workflow_integrations": ("A", "Workflow Integrations", "README.txt", "Electron/JS plugins using the same scripting API (Studio)"),
}


def parse_doc_sections(text: str, source: str, max_chars: int = 12000) -> list[dict[str, Any]]:
    """Split a Markdown or plain-text README into titled sections (kept only in the local cache, never committed).

    Markdown: '#'..'####' headings. Plain text: a line followed by '---' or '===' underline, or an ALL-CAPS line.
    """
    lines = text.splitlines()
    heads: list[tuple[int, int, str]] = []  # (line index, level, title)
    for i, line in enumerate(lines):
        m = re.match(r"^(#{1,4})\s+(.+?)\s*#*\s*$", line)
        if m:
            heads.append((i, len(m.group(1)), m.group(2).strip()))
            continue
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if line.strip() and re.match(r"^\s*[-=]{3,}\s*$", nxt) and len(line.strip()) <= 80:
            heads.append((i, 2 if nxt.strip().startswith("-") else 1, line.strip()))
    sections = []
    if not heads:
        return [{"id": f"{source}#0", "title": source, "level": 1, "text": text[:max_chars]}] if text.strip() else []
    if heads[0][0] > 0 and "\n".join(lines[: heads[0][0]]).strip():
        sections.append(
            {"id": f"{source}#intro", "title": f"{source} (intro)", "level": 1, "text": "\n".join(lines[: heads[0][0]]).strip()[:max_chars]}
        )
    for n, (i, level, title) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        body = "\n".join(l for l in lines[i + 1 : end] if not re.match(r"^\s*[-=]{3,}\s*$", l)).strip()
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or str(n)
        sections.append({"id": f"{source}#{slug}", "title": title, "level": level, "text": body[:max_chars], "truncated": len(body) > max_chars})
    return sections


def method_mentions(sections: list[dict[str, Any]], names: set[str]) -> dict[str, list[str]]:
    """Map method name -> ids of doc sections that mention it as a call (Name( )."""
    out: dict[str, list[str]] = {}
    for s in sections:
        for name in set(re.findall(r"\b([A-Z][A-Za-z0-9]+)\s*\(", s["text"])) & names:
            out.setdefault(name, []).append(s["id"])
    return out


def build_docs(paths: dict[str, Path], readme_text: str) -> dict[str, Any]:
    docs: dict[str, Any] = {"scripting_readme": parse_doc_sections(readme_text, "scripting") if readme_text else []}
    for key, (_route, folder, readme, _what) in FILE_ROUTES.items():
        r = paths["developer"] / folder / readme
        if r.is_file():
            docs[key] = parse_doc_sections(r.read_text(encoding="utf-8", errors="replace"), key)
    ograf_docs = paths["developer"] / "OGraf HTML Templates" / "Documentation"
    if ograf_docs.is_dir():
        for md in sorted(ograf_docs.glob("*.md"))[:20]:
            docs.setdefault("ograf", []).extend(parse_doc_sections(md.read_text(encoding="utf-8", errors="replace"), f"ograf/{md.stem}"))
    ref = paths["fusion_docs"] / "FusionToolReference.md"
    if ref.is_file():  # only the general chapters (conventions, common controls); per-tool data is in fusion.tools
        secs = parse_doc_sections(ref.read_text(encoding="utf-8", errors="replace"), "fusion_reference")
        docs["fusion_reference"] = [s for s in secs if not re.search(r"\(`[^`]+`\)", s["title"])][:60]
    return docs


def describe_file_routes(developer: Path) -> dict[str, Any]:
    out = {}
    for key, (route, folder, readme, what) in FILE_ROUTES.items():
        d = developer / folder
        r = d / readme
        info: dict[str, Any] = {"route": route, "what": what, "present": d.is_dir()}
        if r.is_file():
            text = r.read_text(encoding="utf-8", errors="replace")
            info["readme_bytes"] = len(text)
            info["headings"] = [h.strip() for h in re.findall(r"^([A-Z][A-Za-z /&-]{3,60})\n[-=]{3,}", text, re.M)][:40]
        if d.is_dir():
            info["example_files"] = sorted(p.name for p in d.rglob("*") if p.is_file())[:50]
        out[key] = info
    return out


# ---------------------------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------------------------


def build_index(paths: dict[str, Path] | None = None) -> dict[str, Any]:
    paths = paths or default_paths()
    pyi_path = paths["scripting"] / "DaVinciResolveScript.pyi"
    if not pyi_path.is_file():
        raise FileNotFoundError(f"Resolve scripting stub not found: {pyi_path}")
    pyi_text = pyi_path.read_text(encoding="utf-8")
    api = parse_pyi(pyi_text)
    readme = paths["scripting"] / "README.md"
    changelog_p = paths["scripting"] / "CHANGELOG.md"
    readme_text = readme.read_text(encoding="utf-8", errors="replace") if readme.is_file() else ""
    changelog = parse_changelog(changelog_p.read_text(encoding="utf-8", errors="replace")) if changelog_p.is_file() else {}
    names = {m["name"] for c in api["classes"].values() for m in c["methods"]}
    added = added_versions(changelog, names, {cls: {m["name"] for m in info["methods"]} for cls, info in api["classes"].items()})
    deprecated = parse_readme_deprecated(readme_text)
    latest = max(changelog, key=_version_key) if changelog else None
    docs = build_docs(paths, readme_text)
    mentions = method_mentions(docs.get("scripting_readme", []), names)

    methods_flat = []
    for cls, info in api["classes"].items():
        for m in info["methods"]:
            name = m["name"]
            m["class"] = cls
            m["qualified"] = f"{cls}.{name}"
            m["added_in"] = added_in(added, cls, name)
            m["studio_only"] = name in STUDIO_ONLY or "Requires DaVinci Resolve Studio" in m["doc"]
            m["needs_extras"] = name in NEEDS_EXTRAS or "Extra" in m["doc"]
            m["risk"] = classify_risk(name)
            m["async_status"] = ASYNC_STATUS.get(name)
            m["deprecated_in_readme"] = name in deprecated
            m["readme_sections"] = mentions.get(name, [])[:8]
            methods_flat.append(m)

    fusion: dict[str, Any] = {}
    ref = paths["fusion_docs"] / "FusionToolReference.md"
    if ref.is_file():
        overview = paths["fusion_docs"] / "FusionTools.md"
        fusion = parse_fusion_reference(
            ref.read_text(encoding="utf-8", errors="replace"), overview.read_text(encoding="utf-8", errors="replace") if overview.is_file() else None
        )

    index = {
        "format": INDEX_FORMAT,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": {
            "stamp": source_stamp(paths),
            "pyi_sha256": hashlib.sha256(pyi_text.encode()).hexdigest(),
            "scripting_changelog_latest": latest,
            "platform": platform.system(),
        },
        "api": {"classes": api["classes"], "typed_dicts": api["typed_dicts"], "aliases": api["aliases"]},
        "changelog": changelog,
        "fusion": fusion,
        "file_routes": describe_file_routes(paths["developer"]),
        "docs": docs,
        "stats": {
            "doc_sections": sum(len(v) for v in docs.values()),
            "classes": len(api["classes"]),
            "methods": len(methods_flat),
            "typed_dicts": len(api["typed_dicts"]),
            "risk": {r: sum(1 for m in methods_flat if m["risk"] == r) for r in ("safe", "nav", "export", "write", "destructive")},
            "studio_only": sum(1 for m in methods_flat if m["studio_only"]),
            "added_by_version": {v: sum(1 for m in methods_flat if m["added_in"] == v) for v in sorted({m["added_in"] for m in methods_flat})},
            "fusion_tools": len(fusion.get("tools", {})),
            "fusion_controls": sum(len(t["controls"]) for t in fusion.get("tools", {}).values()),
        },
    }
    return index


def write_index(index: dict[str, Any], out_dir: Path | None = None) -> Path:
    out_dir = out_dir or cache_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "capabilities.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(index, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return path


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    out = Path(argv[0]) if argv else None
    index = build_index()
    path = write_index(index, out)
    print(json.dumps({"index": str(path), **index["stats"]}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

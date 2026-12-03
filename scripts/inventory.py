"""Read-only inventory of an installed DaVinci Resolve Studio.

    python scripts/inventory.py            # files and documentation only; Resolve is not touched
    python scripts/inventory.py --live     # also ask a running Resolve (project MCP_TEST must be open)
    python scripts/inventory.py --native "C:/path/to/native-mcp.exe"   # also list the tools of Blackmagic's own MCP server

Raw lists go to .inventory/ (ignored by git). Only counts and names written in our own words go to docs/. No program file is
opened, unpacked or decompiled.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from resolve_studio_mcp import coverage, indexer  # noqa: E402
from resolve_studio_mcp.index import CapabilityIndex  # noqa: E402

RAW = ROOT / ".inventory"
PD = Path(os.environ.get("PROGRAMDATA", "")) / "Blackmagic Design" / "DaVinci Resolve"
AD = Path(os.environ.get("APPDATA", "")) / "Blackmagic Design" / "DaVinci Resolve" / "Support"
PF = Path(os.environ.get("PROGRAMFILES", "")) / "Blackmagic Design" / "DaVinci Resolve"
FOLDERS = {
    "Fusion templates (all users)": PD / "Fusion" / "Templates",
    "Fusion templates (support)": PD / "Support" / "Fusion" / "Templates",
    "Fusion templates (yours)": AD / "Fusion" / "Templates",
    "Fusion templates (program)": PF / "Fusion" / "Templates",
    "Fusion scripts (all users)": PD / "Fusion" / "Scripts",
    "Fusion scripts (yours)": AD / "Fusion" / "Scripts",
    "LUTs": PD / "Support" / "LUT",
    "Developer documentation": PD / "Support" / "Developer",
}


def run(*cmd: str) -> str:
    exe = shutil.which(cmd[0])
    if not exe:
        return "not found"
    try:
        res = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
        return (res.stdout or res.stderr).strip().splitlines()[0] if (res.stdout or res.stderr).strip() else "no answer"
    except (OSError, subprocess.SubprocessError) as exc:
        return f"failed: {exc}"


def registered_pythons() -> list[str]:
    """Pythons that the Windows registry knows (Resolve uses these)."""
    if platform.system() != "Windows":
        return []
    import winreg

    out = []
    for hive, label in ((winreg.HKEY_LOCAL_MACHINE, "all users"), (winreg.HKEY_CURRENT_USER, "this user")):
        try:
            with winreg.OpenKey(hive, r"SOFTWARE\Python\PythonCore") as key:
                for i in range(winreg.QueryInfoKey(key)[0]):
                    name = winreg.EnumKey(key, i)
                    with winreg.OpenKey(key, name + r"\InstallPath") as sub:
                        out.append(
                            f"{name} ({label})" + ("" if (Path(winreg.QueryValue(sub, "")) / "python3.dll").is_file() else ", without python3.dll")
                        )
        except OSError:
            continue
    return out


def fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"


def environment() -> list[tuple[str, str]]:
    paths = indexer.default_paths()
    return [
        ("System", platform.platform()),
        ("Resolve program", "found" if paths["app"].exists() else "missing"),
        ("Scripting library (fusionscript)", "found" if paths["lib"].is_file() else "missing"),
        ("API file (.pyi)", "found" if (paths["scripting"] / "DaVinciResolveScript.pyi").is_file() else "missing"),
        ("API file fingerprint (SHA-256)", fingerprint(paths["scripting"] / "DaVinciResolveScript.pyi")),
        ("README.txt", "found" if (paths["scripting"] / "README.txt").is_file() else "not there since 21.1 (README.md instead)"),
        ("RESOLVE_SCRIPT_API", "set" if os.environ.get("RESOLVE_SCRIPT_API") else "not set (the server fills it in)"),
        ("RESOLVE_SCRIPT_LIB", "set" if os.environ.get("RESOLVE_SCRIPT_LIB") else "not set (the server fills it in)"),
        ("Pythons in the registry", ", ".join(registered_pythons()) or "none"),
        ("This Python", f"{platform.python_version()} {struct.calcsize('P') * 8}-bit"),
        ("ffmpeg", run("ffmpeg", "-version")),
        ("ffprobe", run("ffprobe", "-version")),
        ("Node.js", run("node", "--version")),
        ("git", run("git", "--version")),
        ("NVIDIA graphics", run("nvidia-smi", "--query-gpu=name", "--format=csv,noheader")),
    ]


def documents() -> tuple[CapabilityIndex, dict[str, list[str]]]:
    index = CapabilityIndex(indexer.build_index())
    new: dict[str, list[str]] = {}
    for cls, info in index.classes.items():
        for m in info["methods"]:
            if m["added_in"] in ("21.0", "21.0.4", "21.1", "21.1.1", "21.1.2", "21.2"):
                new.setdefault(m["added_in"], []).append(f"{cls}.{m['name']}")
    return index, new


def files() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for label, folder in FOLDERS.items():
        kinds: dict[str, int] = {}
        names = []
        bundles = {}
        for f in sorted(folder.rglob("*")) if folder.is_dir() else []:
            if f.is_file():
                kinds[f.suffix.lower() or "(none)"] = kinds.get(f.suffix.lower() or "(none)", 0) + 1
                names.append(str(f.relative_to(folder)))
                if f.suffix.lower() == ".drfx":  # a zip: names only, nothing is unpacked
                    try:
                        bundles[str(f.relative_to(folder))] = zipfile.ZipFile(f).namelist()
                    except (OSError, zipfile.BadZipFile):
                        pass
        out[label] = {"exists": folder.is_dir(), "kinds": kinds, "names": names, "bundles": bundles}
    return out


def live() -> dict[str, Any]:
    """Ask a running Resolve. Reads only."""
    from resolve_studio_mcp.config import Config
    from resolve_studio_mcp.connection import Connection

    def look(app: Any) -> dict[str, Any]:
        project = app.GetProjectManager().GetCurrentProject()
        if project is None or project.GetName() != os.environ.get("RSMCP_LIVETEST_PROJECT", "MCP_TEST"):
            raise SystemExit("Open the project MCP_TEST first.")
        formats = project.GetRenderFormats() or {}
        return {
            "version": app.GetVersionString(),
            "formats": {k: project.GetRenderCodecs(v) for k, v in formats.items()},
            "render_presets": project.GetRenderPresetList(),
            "quick_export": project.GetQuickExportRenderPresets(),
            "fairlight_presets": app.GetFairlightPresets(),
            "layouts": app.GetLayoutPresetList(),
            "keyboard": app.GetKeyboardPresetList(),
            "burn_in": app.GetBurnInPresetList(),
            "effects": {m: len(app.GetEffectsList(m) or []) for m in ("video", "audio", "photo")},
            "effects_list": {m: app.GetEffectsList(m) for m in ("video", "audio", "photo")},
        }

    conn = Connection(Config.from_env())
    try:
        return conn.call(look, "inventory", 120)
    finally:
        conn.shutdown()


# What each tool of Blackmagic's server does, in our own words. Their texts stay in .inventory/ and never go into docs/.
NATIVE_IN_OUR_WORDS = {
    "launch_resolve": "Starts Resolve and waits up to a minute for it.",
    "get_resolve_status": "Says whether Resolve is open and answers.",
    "get_whats_new": "Shows the list of changes between versions.",
    "get_scripting_api": "Gives the API file, whole or in part.",
    "search_scripting_api": "Searches the API file with a pattern.",
    "run_script": "Runs a Python script for Resolve with limited rights.",
    "run_script_unsafe": "Runs a Python script with full rights on this computer.",
    "get_scripting_docs": "Gives the developer documents, whole or by section.",
    "list_luts": "Lists the LUT and DCTL files.",
    "read_dctl": "Shows the text of a DCTL file.",
    "write_dctl": "Checks a DCTL and saves it in the server's own LUT folder.",
    "delete_lut_file": "Deletes a LUT or DCTL from the server's own LUT folder.",
    "generate_lut": "Makes a 3D LUT from a Python formula.",
    "list_extras_packages": "Lists the optional downloads and whether they are installed.",
    "install_extras_package": "Downloads optional packages; they can be several gigabytes.",
    "describe_grade": "Reads what is inside the nodes of a grade.",
    "get_image": "Gives one graded frame as a picture.",
    "get_thumbnails": "Gives many small frames in one picture.",
}


async def native(exe: str) -> dict[str, Any]:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async with stdio_client(StdioServerParameters(command=exe, args=[])) as (r, w), ClientSession(r, w) as s:
        info = await s.initialize()
        out: dict[str, Any] = {"server": f"{info.serverInfo.name} {info.serverInfo.version}"}
        for kind, ask in (("tools", s.list_tools), ("prompts", s.list_prompts), ("resources", s.list_resources)):
            try:
                out[kind] = [x.name for x in getattr(await ask(), kind)]
            except Exception:  # noqa: BLE001 - the server does not offer this kind
                out[kind] = None
        return out


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--native", metavar="PROGRAM")
    args = ap.parse_args()
    RAW.mkdir(exist_ok=True)
    today = time.strftime("%Y-%m-%d")
    env = environment()
    (ROOT / "docs" / "INSTALL_MAP.md").write_text(
        "\n".join(
            [
                "# Install map",
                "",
                f"Made by `python scripts/inventory.py` on {today}. Source of each line: the program or file named in it.",
                "",
                "| What | Found |",
                "|---|---|",
                *[f"| {a} | {b} |" for a, b in env],
                "",
                "Resolve running, project open, External scripting = Local: "
                + ("checked, see INVENTORY_SUMMARY.md" if args.live else "NOT CHECKED (run with --live)"),
                "Which python3.dll Resolve loads: "
                "NOT CHECKED (needs a running Resolve; look at its loaded modules in Task Manager or Process Explorer)",
                "",
            ]
        ),
        encoding="utf-8",
        newline="\n",
    )
    index, new = documents()
    found = files()
    (RAW / "files.json").write_text(json.dumps(found, indent=1), encoding="utf-8")
    (RAW / "new_methods.json").write_text(json.dumps(new, indent=1), encoding="utf-8")
    s = coverage.summary(index)
    lines = [
        "# Inventory summary",
        "",
        f"Made by `python scripts/inventory.py` on {today}. All numbers are counted by the script. Raw lists stay in `.inventory/` and are not in git.",
        "",
        "## Documentation (source: the local .pyi, README.md and CHANGELOG.md)",
        "",
        "| Class | Methods |",
        "|---|---|",
        *[f"| {c} | {len(i['methods'])} |" for c, i in index.classes.items() if i["methods"]],
        f"| **All** | **{s['methods']}** |",
        "",
    ]
    for v in ("21.1", "21.1.1", "21.1.2", "21.2"):
        lines += [f"**Named as new in {v}** by the local CHANGELOG ({len(new.get(v, []))}): " + ", ".join(sorted(new.get(v, []))), ""]
    lines += [
        f"Fusion tools in the local Fusion reference: {index.data['stats']['fusion_tools']}, with {index.data['stats']['fusion_controls']} inputs.",
        "",
        "## Files (names only; source: the folders themselves)",
        "",
        "| Folder | Files | Kinds |",
        "|---|---|---|",
    ]
    lines += [
        f"| {k} | {len(v['names'])} | {', '.join(f'{e} {n}' for e, n in sorted(v['kinds'].items(), key=lambda x: -x[1])[:6]) if v['exists'] else 'no such folder'} |"
        for k, v in found.items()
    ]
    lines += ["", "## Running Resolve", ""]
    if args.live:
        data = live()
        (RAW / "live.json").write_text(json.dumps(data, indent=1, default=str), encoding="utf-8")
        lines += [
            f"- Resolve {data['version']}",
            f"- Render formats: {len(data['formats'])}, codecs: {sum(len(c or {}) for c in data['formats'].values())}",
            f"- Render presets: {len(data['render_presets'] or [])}, Quick Export presets: {len(data['quick_export'] or [])}",
            f"- Effects: {data['effects']}",
        ]
    else:
        lines += ["NOT RUN. Needs a licensed Resolve with the project MCP_TEST open: `python scripts/inventory.py --live`."]
    (ROOT / "docs" / "INVENTORY_SUMMARY.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    out = ["# Blackmagic's own MCP server", ""]
    if args.native:
        data = asyncio.run(native(args.native))
        (RAW / "native.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
        counted = {k: "not offered" if data[k] is None else str(len(data[k])) for k in ("tools", "prompts", "resources")}
        out += [
            f"Asked as an ordinary MCP client on {today}. Server: {data['server']}.",
            "",
            f"Tools: {counted['tools']}. Prompts: {counted['prompts']}. Resources: {counted['resources']}.",
            "",
            "| Tool | What it does (our words) |",
            "|---|---|",
            *[f"| {n} | {NATIVE_IN_OUR_WORDS.get(n, 'New: not described here yet.')} |" for n in data["tools"] or []],
        ]
    else:
        out += [
            "NOT RUN. In Resolve open File > Setup AI Assistants, note the program path, and run",
            '`python scripts/inventory.py --native "<path>"`. Until then it is open whether it has 14 or 18 tools.',
        ]
    (ROOT / "docs" / "NATIVE_MCP_TOOLS.md").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print("docs/INSTALL_MAP.md, docs/INVENTORY_SUMMARY.md and docs/NATIVE_MCP_TOOLS.md written; raw lists in", RAW)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Build the one-click extension for the Claude desktop app: dist/resolve-studio-mcp-<version>.mcpb

    python scripts/build_mcpb.py
    python scripts/build_mcpb.py --out dist/candidate/resolve-studio-mcp-0.5.0.mcpb
    python scripts/build_mcpb.py --verify dist/candidate/resolve-studio-mcp-0.5.0.mcpb

A .mcpb file is a zip. It holds the manifest, the icon, the launcher of the plugin and this project's own source. On the first start the
launcher makes an environment with the Python that Resolve uses, too, and installs the packages (needs internet once). An explicit --out
path must be new, to avoid overwriting an existing candidate. --verify checks every member against the current source.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def contents() -> dict[str, Path]:
    files = {"manifest.json": ROOT / "mcpb" / "manifest.json", "icon.png": ROOT / "mcpb" / "icon.png"}
    files["launch.py"] = ROOT / "plugins" / "resolve-studio" / "launch.py"
    for name in ("pyproject.toml", "README.md", "LICENSE", "NOTICE"):
        files[name] = ROOT / name
    for f in sorted((ROOT / "src").rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            files[f.relative_to(ROOT).as_posix()] = f
    return files


def build(out: Path | None = None, *, overwrite: bool = True) -> Path:
    version = json.loads((ROOT / "mcpb" / "manifest.json").read_text(encoding="utf-8"))["version"]
    out = out or ROOT / "dist" / f"resolve-studio-mcp-{version}.mcpb"
    out.parent.mkdir(parents=True, exist_ok=True)
    mode = "w" if overwrite else "x"
    with zipfile.ZipFile(out, mode, zipfile.ZIP_DEFLATED) as z:
        for name, path in contents().items():
            z.write(path, name)
    return out


def verify(bundle: Path) -> list[str]:
    expected = contents()
    problems: list[str] = []
    try:
        with zipfile.ZipFile(bundle) as archive:
            names = archive.namelist()
            actual = set(names)
            duplicates = sorted(name for name in actual if names.count(name) > 1)
            problems.extend(f"duplicate: {name}" for name in duplicates)
            problems.extend(f"missing: {name}" for name in sorted(set(expected) - actual))
            problems.extend(f"unexpected: {name}" for name in sorted(actual - set(expected)))
            for name in sorted(set(expected) & actual):
                if archive.read(name) != expected[name].read_bytes():
                    problems.append(f"different: {name}")
    except (OSError, zipfile.BadZipFile) as exc:
        problems.append(f"cannot read bundle: {exc}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build or verify the Resolve Studio Claude desktop extension")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--out", type=Path, help="write to a new path instead of the default dist path")
    output.add_argument("--verify", type=Path, help="verify a bundle against the current source files")
    args = parser.parse_args(argv)
    if args.verify is not None:
        problems = verify(args.verify)
        if problems:
            print("verification failed:", *problems, sep="\n- ")
            return 1
        digest = hashlib.sha256(args.verify.read_bytes()).hexdigest()
        print(f"verified {len(contents())} entries; SHA-256 {digest}")
        return 0
    if args.out is not None and args.out.exists():
        parser.error(f"output already exists: {args.out}")
    made = build(args.out, overwrite=args.out is None)
    print(made, made.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

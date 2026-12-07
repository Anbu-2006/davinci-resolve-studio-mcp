"""Named roots and ONE path validator (v0.5.0 W.1). Every tool that touches a file goes through here.

The AI writes paths as root:relative/path (footage:Day1/A001.MOV, work:testmedia/walkthrough). An absolute path is accepted only when
it resolves inside a root. Roots come only from the person's settings (environment / extension settings), never from a tool.

Refused, always: \\\\?\\ and \\\\.\\ device paths, UNC (\\\\server\\share), any colon except the drive letter's (alternate data streams),
reserved names (CON, NUL, COM1 ... also with an extension), a trailing dot or space, control characters, bad UTF-8 / surrogates, and
any escape from the root. Paths are resolved with realpath(strict=True) and compared with commonpath + normcase, never startswith
(CVE-2025-53110). If resolving fails the path is REFUSED; the parent is never checked instead (CVE-2025-53109).
Writes: never through a link or junction, never to a hard-linked file, always name.tmp then os.replace, never overwrite.
"""

from __future__ import annotations

import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from .errors import ResolveError

RESERVED = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$", *(f"COM{i}" for i in range(10)), *(f"LPT{i}" for i in range(10)),
            "COM¹", "COM²", "COM³", "LPT¹", "LPT²", "LPT³"}  # fmt: skip
CONTROL = re.compile(r"[\x00-\x1f\x7f]")
ROOT_NAME = re.compile(r"^([a-z][a-z_]{1,15}):(.*)$", re.S)
FILE_ATTRIBUTE_REPARSE_POINT = 0x400


@dataclass(frozen=True)
class Root:
    name: str
    path: Path
    writable: bool  # footage is read-only; delivery is copy-only (writable, never overwritten)


def refuse(message: str, fix: str = "Use root:relative/path inside one of the roots that status lists.") -> ResolveError:
    return ResolveError("PATH_NOT_ALLOWED", message, fix)


def check_text(raw: str) -> None:
    """Checks on the text itself, before anything touches the disk."""
    if not isinstance(raw, str) or not raw.strip():
        raise refuse("The path is empty.")
    try:
        raw.encode("utf-8")
    except UnicodeEncodeError as e:  # lone surrogates
        raise refuse("The path is not valid text (a broken character).") from e
    if CONTROL.search(raw):
        raise refuse("The path contains control characters.")
    if raw.startswith(("\\\\?\\", "\\\\.\\", "//?/", "//./")):
        raise refuse("Device paths (\\\\?\\ or \\\\.\\) are not allowed.")
    if raw.startswith(("\\\\", "//")):
        raise refuse("Network paths (\\\\server\\share) are not allowed.")


def check_parts(rel: str) -> list[str]:
    parts = [p for p in re.split(r"[\\/]+", rel) if p not in ("", ".")]
    for p in parts:
        if p == "..":
            raise refuse("'..' is not allowed: stay inside the root.")
        if ":" in p:
            raise refuse(f"'{p}': a colon inside a name (alternate data stream) is not allowed.")
        if p != p.rstrip(" ."):
            raise refuse(f"'{p}': a name may not end with a dot or a space.")
        if p.split(".")[0].upper() in RESERVED:
            raise refuse(f"'{p}': a reserved Windows name (CON, NUL, COM1 ...) is not allowed.")
    return parts


def is_link(p: Path) -> bool:
    """A symbolic link or a junction (both are reparse points on Windows)."""
    try:
        st = p.lstat()
    except OSError:
        return False
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT)


def inside(child: Path, parent: Path) -> bool:
    try:
        a, b = os.path.normcase(str(child)), os.path.normcase(str(parent))
        return os.path.commonpath([a, b]) == b
    except ValueError:  # another drive, or one relative and one absolute
        return False


class Roots:
    def __init__(self, roots: list[Root]) -> None:
        self.roots: dict[str, list[Root]] = {}
        for r in roots:
            real = Path(os.path.realpath(r.path))
            self.roots.setdefault(r.name, []).append(Root(r.name, real, r.writable))

    def describe(self) -> list[dict[str, object]]:
        return [{"root": r.name, "path": str(r.path), "mode": "read/write" if r.writable else "read-only"} for rs in self.roots.values() for r in rs]

    def _candidates(self, raw: str) -> list[tuple[Root, list[str]]]:
        check_text(raw)
        m = ROOT_NAME.match(raw)
        if m and len(m.group(1)) > 1:  # "c:" is a drive, not a root
            name, rel = m.group(1), m.group(2)
            if name not in self.roots:
                raise refuse(f"There is no root '{name}'.", f"Roots: {', '.join(sorted(self.roots))}.")
            parts = check_parts(rel)
            return [(r, parts) for r in self.roots[name]]
        p = Path(raw)
        if not p.is_absolute():
            raise refuse("Write paths as root:relative/path (for example work:testmedia/walkthrough).")
        drive_rest = str(p)[len(p.drive) :]
        check_parts(drive_rest)
        out = []
        for rs in self.roots.values():
            for r in rs:
                try:
                    rel = os.path.relpath(os.path.realpath(p, strict=False), r.path)
                except ValueError:
                    continue
                if not rel.startswith(".."):
                    out.append((r, check_parts(rel)))
        if not out:
            raise refuse(f"{raw} is not inside any root.")
        return out

    def read(self, raw: str) -> Path:
        """An existing file or folder inside a root."""
        for r, parts in self._candidates(raw):
            target = r.path.joinpath(*parts)
            try:
                real = Path(os.path.realpath(target, strict=True))
            except OSError:
                continue
            if inside(real, r.path):
                return real
            raise refuse(f"{raw} leads outside its root (through a link or junction).")
        raise ResolveError("NOT_FOUND", f"There is no {raw}.", "List the folder with files action=list.")

    def write(self, raw: str, overwrite: bool = False) -> tuple[Path, Root]:
        """A new file's path inside a writable root: the folder must exist (resolved strictly), the name must be new."""
        last_error: ResolveError | None = None
        for r, parts in self._candidates(raw):
            if not r.writable:
                last_error = refuse(f"The root '{r.name}' is read-only.", "Write to work:, outputs: or delivery:.")
                continue
            if not parts:
                raise refuse("Give a file name, not only a root.")
            folder = r.path.joinpath(*parts[:-1])
            try:
                real_folder = Path(os.path.realpath(folder, strict=True))
            except OSError:
                last_error = ResolveError("NOT_FOUND", f"The folder for {raw} does not exist.", "Make it first: files_change action=mkdir.")
                continue
            if not inside(real_folder, r.path):
                raise refuse(f"{raw} leads outside its root (through a link or junction).")
            target = real_folder / parts[-1]
            if is_link(target):
                raise refuse(f"{raw} is a link or junction: writing through it is not allowed.")
            if target.exists():
                if target.is_file() and target.stat().st_nlink > 1:
                    raise refuse(f"{raw} is a hard-linked file: writing to it could change another file.")
                if not overwrite:
                    raise ResolveError("BAD_ARGUMENTS", f"{raw} already exists.", "Use on_conflict=rename, or another name.")
            return target, r
        raise last_error or refuse(f"{raw} cannot be written.")


def free_name(target: Path) -> Path:
    """name.ext, else name (2).ext, name (3).ext ... (never overwrite)."""
    if not target.exists():
        return target
    n = 2
    while (candidate := target.with_name(f"{target.stem} ({n}){target.suffix}")).exists():
        n += 1
    return candidate


def write_bytes(target: Path, data: bytes) -> Path:
    """name.tmp, then os.replace onto a name that does not exist yet."""
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_bytes(data)
    if target.exists():
        tmp.unlink(missing_ok=True)
        raise ResolveError("BAD_ARGUMENTS", f"{target.name} appeared while writing.", "Try again.")
    os.replace(tmp, target)
    return target

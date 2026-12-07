"""W.1: the one path validator. Every Windows trap from the change order: junction, symlink, 8.3 name, ADS, NUL.txt, trailing dot,
another drive, UNC, \\\\?\\, hard link, '..', and never overwrite."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from resolve_studio_mcp import paths
from resolve_studio_mcp.errors import ResolveError


@pytest.fixture()
def roots(tmp_path: Path) -> paths.Roots:
    for d in ("footage", "work", "outside"):
        (tmp_path / d).mkdir()
    (tmp_path / "footage" / "A001.MOV").write_bytes(b"clip")
    (tmp_path / "work" / "notes.txt").write_text("hi", encoding="utf-8")
    (tmp_path / "outside" / "secret.txt").write_text("no", encoding="utf-8")
    return paths.Roots([paths.Root("footage", tmp_path / "footage", False), paths.Root("work", tmp_path / "work", True)])


def code(fn, *a) -> str:
    with pytest.raises(ResolveError) as e:
        fn(*a)
    return e.value.code


def test_root_paths_and_absolute_paths_inside_a_root(roots: paths.Roots, tmp_path: Path) -> None:
    assert roots.read("footage:A001.MOV").name == "A001.MOV"
    assert roots.read(str(tmp_path / "work" / "notes.txt")).name == "notes.txt"
    assert code(roots.read, str(tmp_path / "outside" / "secret.txt")) == "PATH_NOT_ALLOWED"
    assert code(roots.read, "nope:x") == "PATH_NOT_ALLOWED"
    assert code(roots.read, "relative/path.txt") == "PATH_NOT_ALLOWED"


@pytest.mark.parametrize(
    "bad",
    ["work:../outside/secret.txt", "work:a/../../outside/secret.txt", "\\\\server\\share\\x.mov", "//server/share/x.mov",
     "\\\\?\\C:\\Windows\\win.ini", "\\\\.\\PhysicalDrive0", "work:notes.txt:hidden", "work:NUL.txt", "work:con", "work:COM1.log",
     "work:name.", "work:name ", "work:a\x07b.txt", "work:bad\ud800.txt", ""],
)  # fmt: skip
def test_every_trap_is_refused(roots: paths.Roots, bad: str) -> None:
    assert code(roots.read, bad) in ("PATH_NOT_ALLOWED", "NOT_FOUND")
    assert code(roots.write, bad) in ("PATH_NOT_ALLOWED", "NOT_FOUND")


def test_another_drive_is_refused(roots: paths.Roots) -> None:
    other = "Z:\\x.mov" if not str(Path.cwd()).upper().startswith("Z:") else "Y:\\x.mov"
    assert code(roots.read, other) == "PATH_NOT_ALLOWED"


def test_a_junction_out_of_the_root_is_refused(roots: paths.Roots, tmp_path: Path) -> None:
    if os.name != "nt":
        pytest.skip("junctions are Windows")
    link = tmp_path / "work" / "jump"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(tmp_path / "outside")], capture_output=True, check=True)
    assert code(roots.read, "work:jump/secret.txt") == "PATH_NOT_ALLOWED"
    assert code(roots.write, "work:jump/new.txt") == "PATH_NOT_ALLOWED"
    assert code(roots.write, "work:jump") == "PATH_NOT_ALLOWED"  # writing onto the junction itself


def test_a_symlink_out_of_the_root_is_refused(roots: paths.Roots, tmp_path: Path) -> None:
    link = tmp_path / "work" / "secret_link.txt"
    try:
        link.symlink_to(tmp_path / "outside" / "secret.txt")
    except OSError:
        pytest.skip("symlinks need Developer Mode or admin on Windows")
    assert code(roots.read, "work:secret_link.txt") == "PATH_NOT_ALLOWED"
    assert code(roots.write, "work:secret_link.txt") == "PATH_NOT_ALLOWED"


def test_a_hard_linked_file_is_not_written(roots: paths.Roots, tmp_path: Path) -> None:
    os.link(tmp_path / "outside" / "secret.txt", tmp_path / "work" / "hard.txt")
    assert code(roots.write, "work:hard.txt", True) == "PATH_NOT_ALLOWED"


def test_an_8_3_short_name_stays_inside(roots: paths.Roots, tmp_path: Path) -> None:
    if os.name != "nt":
        pytest.skip("8.3 names are Windows")
    import ctypes

    long_dir = tmp_path / "work" / "a folder with a long name"
    long_dir.mkdir()
    (long_dir / "f.txt").write_text("x", encoding="utf-8")
    buf = ctypes.create_unicode_buffer(400)
    n = ctypes.windll.kernel32.GetShortPathNameW(str(long_dir), buf, 400)
    if not n or buf.value == str(long_dir):
        pytest.skip("8.3 names are off on this drive")
    assert roots.read(str(Path(buf.value) / "f.txt")).name == "f.txt"


def test_footage_is_read_only_and_nothing_is_overwritten(roots: paths.Roots, tmp_path: Path) -> None:
    assert code(roots.write, "footage:new.txt") == "PATH_NOT_ALLOWED"
    assert code(roots.write, "work:notes.txt") == "BAD_ARGUMENTS"
    target, root = roots.write("work:new.txt")
    assert root.name == "work" and not target.exists()
    paths.write_bytes(target, b"data")
    assert target.read_bytes() == b"data" and not target.with_name("new.txt.tmp").exists()
    assert paths.free_name(target).name == "new (2).txt"
    assert code(roots.write, "work:missing_folder/x.txt") == "NOT_FOUND"

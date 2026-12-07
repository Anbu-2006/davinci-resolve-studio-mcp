"""W.4: the catalog-only package manager. Pinned entries with licences, allow-listed hosts only, resumable downloads checked by
sha256, adopted models checked against their published hashes, and every install asks the person."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import packages as pkgs
from resolve_studio_mcp.errors import ResolveError


def test_every_catalog_entry_is_pinned_with_a_licence_class() -> None:
    cat = pkgs.catalog()
    for pid, e in cat["packages"].items():
        assert e["licence"]["class"] in ("commercial_ok", "attribution_required", "copyleft", "non_commercial", "unknown", "blocked"), pid
        if e["kind"] == "hf_model":
            assert len(e["commit"]) == 40 and all(len(f["sha256"]) == 64 for f in e["files"])
        if e["kind"] == "pip_wheels":
            assert all(len(w["sha256"]) == 64 and w["size"] > 0 and pkgs.allowed(w["url"]) for w in e["wheels"])
    assert not pkgs.allowed("http://files.pythonhosted.org/x.whl") and not pkgs.allowed("https://evil.example/x.whl")
    with pytest.raises(ResolveError):
        pkgs.entry("anything-the-ai-types")


def test_model_files_are_checked_against_the_pin(tmp_path: Path) -> None:
    data = b'{"a": 1}'
    e = {"files": [{"path": "config.json", "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                    "git_oid": hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()}], "format_note": ""}  # fmt: skip
    (tmp_path / "config.json").write_bytes(data)
    pkgs.check_model_files(tmp_path, e)
    (tmp_path / "config.json").write_bytes(b'{"a": 2}')
    with pytest.raises(ResolveError):
        pkgs.check_model_files(tmp_path, e)
    pick = {"files": [{"path": "w.bin", "size": 4, "sha256": hashlib.sha256(b"\x80\x04xx").hexdigest()}], "format_note": ""}
    (tmp_path / "w.bin").write_bytes(b"\x80\x04xx")
    with pytest.raises(ResolveError) as err:
        pkgs.check_model_files(tmp_path, pick)
    assert "pickle" in err.value.message


def test_an_adopted_copy_is_hash_checked_and_ledgered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = b"model bytes"
    snap = tmp_path / "hub" / "models--x--y" / "snapshots" / ("c" * 40)
    snap.mkdir(parents=True)
    (snap / "model.bin").write_bytes(data)
    fake = {"kind": "hf_model", "title": "t", "repo": "x/y", "commit": "c" * 40, "licence": {"spdx": "MIT", "class": "commercial_ok"},
            "download_mb": 1, "disk_mb": 1, "files": [{"path": "model.bin", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}],
            "format_note": "not pickle"}  # fmt: skip
    monkeypatch.setattr(pkgs, "catalog", lambda: {"hosts": ["huggingface.co"], "packages": {"m": fake}})
    monkeypatch.setenv("HF_HOME", str(tmp_path))
    assert pkgs.plan("m", tmp_path / "data", False)["download_mb"] == 0
    out = pkgs.install("m", tmp_path / "data", "python")
    assert out["verify"] == "verified" and pkgs.status("m", tmp_path / "data")["installed"]
    assert json.loads((tmp_path / "data" / "ledger.jsonl").read_text(encoding="utf-8").splitlines()[-1])["event"] == "adopted"


def test_a_download_with_the_wrong_hash_is_thrown_away(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import io

    class Answer(io.BytesIO):
        status = 200

        def geturl(self) -> str:
            return "https://files.pythonhosted.org/x.whl"

        def __enter__(self) -> Any:
            return self

        def __exit__(self, *a: Any) -> None:
            pass

    monkeypatch.setattr(pkgs.urllib.request, "urlopen", lambda req, timeout=0: Answer(b"tampered"))
    with pytest.raises(ResolveError):
        pkgs.download("https://files.pythonhosted.org/x.whl", tmp_path / "x.whl", 8, "0" * 64)
    assert not (tmp_path / "x.whl").exists()


def test_the_tool_lists_plans_and_asks_before_installing(box: Any) -> None:
    b = box()
    ids = [r["id"] for r in b.call("packages", action="list")["packages"]]
    assert {"whisper_large_v3", "cuda12_libs"} <= set(ids)
    plan = b.call("packages", action="plan", package="cuda12_libs")["plan"]
    assert plan["licence"]["spdx"] == "LicenseRef-NVIDIA-Proprietary" and plan["approval"].startswith("The person")
    dry = b.envelope("packages", action="install", package="whisper_large_v3")
    assert dry.get("confirm_token") or (dry.get("result") or {}).get("confirm_token")
    assert b.rt.jobq.list() == []  # nothing queued by a dry run
    token = dry.get("confirm_token") or dry["result"]["confirm_token"]
    waiting = b.envelope("packages", action="install", package="whisper_large_v3", dry_run=False, confirm_token=token)
    assert waiting["error"]["code"] == "WAITING_APPROVAL" and b.rt.jobq.list() == []  # never blocks, nothing queued
    req = waiting["error"]["request"]["request"]
    assert b.call("approvals", action="status", request=req)["request"]["state"] in ("waiting", "refused", "expired", "unreachable")


def test_an_install_runs_only_after_the_person_approved_exactly_it(box: Any) -> None:
    import time

    b = box()
    b.rt.jobq.start_worker = False  # nothing is downloaded in tests: the job is only queued
    b.rt.window = lambda title, text: ("yes", "ok")  # the person's click in the PC window
    first = b.envelope("packages", action="install", package="whisper_large_v3", dry_run=True)
    w = b.envelope(
        "packages",
        action="install",
        package="whisper_large_v3",
        dry_run=False,
        confirm_token=first.get("confirm_token") or first["result"]["confirm_token"],
    )
    assert w["error"]["code"] == "WAITING_APPROVAL"
    req = w["error"]["request"]["request"]
    for _ in range(50):
        if b.call("approvals", action="status", request=req)["request"]["state"] == "approved":
            break
        time.sleep(0.1)
    again = b.call("packages", action="install", package="whisper_large_v3")  # the same call again (new dry run + token inside call)
    assert again["job"]["state"] == "queued"
    b.rt.jobq.cancel(again["job"]["id"])
    other = b.envelope("packages", action="install", package="cuda12_libs", dry_run=False, confirm_token="x")
    assert other["error"]["code"] in ("WAITING_APPROVAL", "TOKEN_INVALID", "DEPENDENCY_MISSING")  # never covered by another approval
    listed = b.call("approvals", action="list")["requests"]
    assert any(r["request"] == req and r["state"] == "used" for r in listed)


def test_verify_remove_and_gc_actions(box: Any, tmp_path: Path) -> None:
    b = box()
    assert b.call("packages", action="verify", package="cuda12_libs")["verify"] in ("unverifiable", "verified")
    assert b.code("packages", action="remove", package="faster_whisper_env") in ("BAD_ARGUMENTS",)  # not installed by this server
    assert b.call("packages", action="gc")["verify"] == "verified"


def test_a_download_cut_by_a_server_kill_resumes_where_it_stopped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """W.10: the faked big download (the 3 GB model is the same code path; the size here is 48 MB to keep the test fast)."""
    import hashlib
    import io

    data = bytes(range(256)) * (48 * 4096)
    pin = hashlib.sha256(data).hexdigest()
    asked: list[str] = []

    class Stream(io.BytesIO):
        def __init__(self, body: bytes, status: int, die_after: int | None) -> None:
            super().__init__(body)
            self.status, self.die_after, self.sent = status, die_after, 0

        def read(self, n: int | None = -1) -> bytes:
            if self.die_after is not None and self.sent >= self.die_after:
                raise ConnectionResetError("the server was killed")
            got = super().read(n)
            self.sent += len(got)
            return got

        def geturl(self) -> str:
            return "https://huggingface.co/x/model.bin"

        def __enter__(self) -> Any:
            return self

        def __exit__(self, *a: Any) -> None:
            pass

    def urlopen(req: Any, timeout: int = 0) -> Stream:
        rng = req.headers.get("Range", "")
        asked.append(rng)
        if not rng:
            return Stream(data, 200, die_after=len(data) // 3)  # dies a third of the way
        start = int(rng.split("=")[1].rstrip("-"))
        return Stream(data[start:], 206, die_after=None)

    monkeypatch.setattr(pkgs.urllib.request, "urlopen", urlopen)
    dest = tmp_path / "quarantine" / "model.bin"
    with pytest.raises(ConnectionResetError):
        pkgs.download("https://huggingface.co/x/model.bin", dest, len(data), pin)
    part = dest.stat().st_size
    assert 0 < part < len(data)  # the part stays for the resume
    pkgs.download("https://huggingface.co/x/model.bin", dest, len(data), pin)  # after the restart
    assert asked == ["", f"bytes={part}-"] and pkgs.sha256(dest) == pin  # only the rest was asked for, and the hash matches

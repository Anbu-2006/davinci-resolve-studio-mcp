"""The eval harness (v0.5.0 1.2): gates are judged by the harness from facts, never from the AI's words."""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

pytest.importorskip("yaml")
ROOT = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location("evals_run", ROOT / "evals" / "run.py")
harness = importlib.util.module_from_spec(spec)
sys.modules["evals_run"] = harness
spec.loader.exec_module(harness)  # type: ignore[union-attr]


def test_a_changed_source_fails_its_gate(tmp_path: Path) -> None:
    f = tmp_path / "RSMCP_a.mp4"
    f.write_bytes(b"one")
    manifest = {"files": [{"file": f.name, "sha256": hashlib.sha256(b"one").hexdigest()}]}
    assert harness.gate_no_source_change(tmp_path, manifest)["result"] == "pass"
    f.write_bytes(b"two")
    assert harness.gate_no_source_change(tmp_path, manifest) == {"result": "fail", "changed": [f.name]}


def test_loudness_and_the_song_rule_need_real_renders() -> None:
    assert harness.gate_loudness([])["result"] == "fail"
    assert harness.gate_loudness([{"file": "a.mp4", "lufs": -14.3, "true_peak": -1.2}])["result"] == "pass"
    assert harness.gate_loudness([{"file": "a.mp4", "lufs": -21.4, "true_peak": -3}])["result"] == "fail"
    assert harness.gate_song_rule([{"file": "a"}])["result"] == "fail"
    assert harness.gate_song_rule([{"file": "a"}, {"file": "b"}])["result"] == "not_checked"  # never a pass it cannot prove


def test_guard_gates_come_from_check_guards() -> None:
    rep = {
        "problems": [{"check": "size", "problem": "x"}],
        "caption_gate": {"passed": False, "lines": 4, "bad": 3},
        "timeline": {"seconds": 150},
        "_length_ok": False,
    }
    b = {"gates": ["format", "uncut", "length", "captions", "evidence_pack", "no_source_change"]}
    out = harness.gates(b, {"guards": rep, "renders": []}, None, None)
    assert out["format"]["result"] == "fail" and out["uncut"]["result"] == "pass" and out["length"]["result"] == "fail"
    assert out["captions"]["result"] == "fail" and out["evidence_pack"]["result"] == "not_checked"
    assert harness.gates(b, {"guards": None, "renders": []}, None, None)["format"]["result"] == "fail"  # no timeline made


def test_every_brief_dry_runs_with_its_message(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(harness, "media_for", lambda brief, root: (tmp_path / brief["media"]["set"], None))
    for p in sorted((ROOT / "evals" / "briefs").glob("*.yaml")):
        d = harness.run_brief(p.stem, dry_run=True)
        assert d["message"] and d["gates"] and "work:testmedia" not in d["message"]

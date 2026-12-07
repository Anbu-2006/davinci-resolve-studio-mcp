"""Phase 5.2 / R27: the licence avoid-list. The server never imports a non-commercial or copyleft model or library."""

from __future__ import annotations

from pathlib import Path

from resolve_studio_mcp import licencecheck


def test_the_server_and_its_catalog_are_clean() -> None:
    src = Path(licencecheck.__file__).parent
    assert licencecheck.scan_paths([src]) == [], "a module on the avoid-list is imported"
    assert licencecheck.scan_catalog() == []


def test_a_test_import_from_the_avoid_list_is_blocked(tmp_path: Path) -> None:
    bad = tmp_path / "bad.py"
    bad.write_text(
        "import ultralytics\nfrom insightface.app import FaceAnalysis\nimport importlib\nimportlib.import_module('madmom.features')\n"
        "from rfdetr import RFDETRXLarge, RFDETRMedium\n",
        encoding="utf-8",
    )
    hits = licencecheck.scan_paths([bad])
    assert {h["what"] for h in hits} == {"ultralytics", "insightface.app", "madmom.features", "RFDETRXLarge"}
    assert licencecheck.main([str(bad)]) == 1
    ok = tmp_path / "ok.py"
    ok.write_text("from rfdetr import RFDETRMedium\nimport scenedetect\n", encoding="utf-8")
    assert licencecheck.scan_paths([ok]) == []  # RF-DETR N/S/M/L are Apache-2.0


def test_a_catalog_entry_that_is_not_commercial_ok_is_blocked() -> None:
    cat = {"packages": {"q": {"licence": {"class": "non_commercial"}}, "y": {"licence": {"class": "commercial_ok"}, "repo": "x/ultralytics"}}}
    assert {h["where"] for h in licencecheck.scan_catalog(cat)} == {"catalog:q", "catalog:y"}

"""Feature cards (Phase 8): one per catalog feature, a valid ordered ladder, chat hand-off words, and one generated route table."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from resolve_studio_mcp import cards
from resolve_studio_mcp.errors import ResolveError
from tests.evals import gap_queries

ROOT = Path(__file__).parents[1]
RUNG_FIELDS = {
    "background",
    "moves_real_cursor",
    "needs_focus",
    "risk",
    "approval",
    "verify",
}


def builder() -> Any:
    spec = importlib.util.spec_from_file_location("feature_card_builder", ROOT / "tools/catalog/cards.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_catalog_feature_has_one_complete_card() -> None:
    catalog = json.loads((ROOT / "src/resolve_studio_mcp/data/feature_catalog.json").read_text(encoding="utf-8"))
    expected = {feature["id"] for feature in catalog["features"]}
    assert len(expected) >= 173
    found = cards.all_cards()
    assert set(found) == expected
    assert len(found) == len(expected)
    for card in found.values():
        assert card["id"] in expected and card["title"]
        assert card["page"] and card["edition"] == "studio"
        assert isinstance(card["chat_ok"], bool)
        assert (not card["chat_ok"]) == bool(card["chat_why"])
        assert card["hand_off_text"].startswith(("This step needs you at the PC:", "If the background route fails"))
        assert set(card["last_live"]) == {"date", "build", "result"}
        assert card["routes"] and card["routes"][-1]["rung"] == "hand_off"
        for route in card["routes"]:
            assert route["rung"] in cards.LADDER
            assert set(route) >= RUNG_FIELDS
            assert route["risk"] in {"undo", "snapshot", "irreversible"}
            assert route["approval"] in {"none", "session", "per_action"}
            assert route["verify"] in {"api_diff", "frame_diff", "file_diff", "ocr_value", "region_diff", "loudness"}
            assert isinstance(route["background"], bool)
            assert isinstance(route["moves_real_cursor"], bool)
            assert isinstance(route["needs_focus"], bool)
            assert route["success_rate"] in (None, 0.0, 0.8, 1.0)


def test_every_card_matches_the_shipped_schema() -> None:
    schema = json.loads((ROOT / "src/resolve_studio_mcp/schemas/feature_card.v1.json").read_text(encoding="utf-8"))
    for card in cards.all_cards().values():
        jsonschema.validate(card, schema)


def test_a_non_default_route_order_must_say_why() -> None:
    for card in cards.all_cards().values():
        order = [cards.LADDER.index(route["rung"]) for route in card["routes"]]
        if order != sorted(order):
            assert card["ladder_override"], f"{card['id']} is out of ladder order without a reason"


def test_chat_ok_means_a_background_route_exists() -> None:
    for card in cards.all_cards().values():
        expected = any(route["background"] and not route["needs_focus"] and route["rung"] != "hand_off" for route in card["routes"])
        assert card["chat_ok"] is expected, card["id"]
        if not expected:
            assert "PC" in card["hand_off_text"]


def test_find_by_id_title_and_an_editor_word() -> None:
    assert cards.find("edit.blade")["title"] == "Blade (split)"
    assert cards.find("Blade (split)")["id"] == "edit.blade"
    assert cards.find("EDIT.BLADE")["id"] == "edit.blade"
    words = next(alias for alias in cards.find("edit.blade")["aliases"] if len(alias) > 3)
    assert cards.find(words)["id"] == "edit.blade"


def test_find_says_when_a_word_fits_more_than_one_card() -> None:
    by_title: dict[str, list[str]] = {}
    for card in cards.all_cards().values():
        by_title.setdefault(card["title"].lower(), []).append(card["id"])
    repeated = next((title for title, ids in by_title.items() if len(ids) > 1), "")
    if repeated:
        with pytest.raises(ResolveError) as bad:
            cards.find(repeated)
        assert bad.value.code == "AMBIGUOUS"
    with pytest.raises(ResolveError) as bad:
        cards.find("there is no feature named this")
    assert bad.value.code == "NOT_FOUND"


def test_climb_honours_background_and_the_ceiling() -> None:
    card = cards.all_cards()["edit.blade"]
    plan = cards.climb(card, max_rung="api")
    assert [route["rung"] for route in plan["tries"]] == ["api"]
    assert plan["tries"][0]["moves_real_cursor"] is False
    assert plan["skipped"] and plan["may_need_person"] is True
    assert plan["asks_person_now"] is False
    assert plan["hand_off"] == card["hand_off_text"]

    higher = cards.climb(card, max_rung="burst_key", background_only=False)
    assert any(route["rung"] == "burst_key" for route in higher["tries"])
    assert higher["tries"][0]["rung"] == "api"

    with pytest.raises(ResolveError) as bad:
        cards.climb(card, max_rung="teleport")
    assert bad.value.code == "BAD_ARGUMENTS"


def test_a_card_with_no_background_route_asks_the_person_now() -> None:
    card = next(card for card in cards.all_cards().values() if not card["chat_ok"])
    plan = cards.climb(card)
    assert plan["tries"] == []
    assert plan["asks_person_now"] is True
    assert plan["may_need_person"] is True
    assert plan["hand_off"].startswith("This step needs you at the PC:")


def test_gap_feature_questions_are_plentiful_and_the_held_out_part_clears_the_floor() -> None:
    rows = gap_queries.rows()
    assert len(rows) >= 150
    assert sum(row["held_out"] for row in rows) / len(rows) >= 0.30
    assert {row["card"] for row in rows} == {gap["id"] for gap in cards.acceptance_gaps()}
    held = gap_queries.score(True)
    assert held["top1"] >= 0.80 and held["top5"] >= 0.95, held


def test_summary_and_acceptance_gaps_are_counted_not_guessed() -> None:
    summary = cards.summary()
    assert summary["features"] == len(cards.all_cards()) >= 173
    assert summary["chat_ok"] + summary["needs_person"] == summary["features"]
    assert sum(summary["best_rung"].values()) == summary["features"]
    assert sum(summary["live"].values()) == summary["features"]
    gaps = cards.acceptance_gaps()
    for gap in gaps:
        card = cards.find(gap["id"])
        assert not any(route["success_rate"] == 1.0 for route in card["routes"])
        assert card["last_live"]["result"] not in {"ui_only", "person_only"}


def test_perform_read_plans_without_changing_anything(box: Any) -> None:
    b = box()
    out = b.call("perform_read", feature="Blade (split)", max_rung="api")
    assert out["feature"] == "edit.blade" and out["operation"] == "split"
    assert [route["rung"] for route in out["tries"]] == ["api"]
    assert out["next"].startswith("perform_write(")
    assert b.changes() == []


def test_every_card_is_reachable_with_one_read_plan_from_the_default_tools(box: Any) -> None:
    b = box(toolsets=("core", "edit"))
    for card in cards.all_cards().values():
        out = b.call("perform_read", feature=card["id"])
        assert out["feature"] == card["id"] and out["chat_ok"] is card["chat_ok"]
        assert out["tries"] or out["asks_person_now"]
        assert out["hand_off"] == card["hand_off_text"]


def test_routes_returns_the_card_ladder_for_one_feature(box: Any) -> None:
    b = box(toolsets=("core", "edit"))
    out = b.call("routes", feature="edit.blade")
    assert out["feature_cards"]["features"] >= 150
    assert out["feature_cards"]["ladder"] == list(cards.LADDER)
    assert out["feature_card"]["feature"] == "edit.blade"
    assert out["feature_card"]["tries"][0]["rung"] == "api"


def test_perform_write_makes_a_marker_from_in_out_marks(box: Any) -> None:
    b = box()
    tl = b.app.project.current
    tl.SetMarkInOut(12, 30)
    out = b.call("perform_write", feature="edit.markers", args={}, timeline=b.tl(), max_rung="api", confirm=True)
    assert out["via"] == "api" and out["verify"] == "verified", out
    marks = tl.GetMarkers()
    assert int(marks[12]["duration"]) == 18


def test_perform_write_sets_a_constant_speed_and_reads_it_back(box: Any) -> None:
    b = box()
    tl = b.app.project.current
    item = tl.tracks["video"][0][0]
    out = b.call(
        "perform_write", feature="edit.speed", args={"items": [f"ti:{item.uid}"], "speed": 50}, timeline=b.tl(), max_rung="api", confirm=True
    )
    assert out["verify"] == "verified" and out["result"]["read_back"][item.name] == 50, out
    assert tl.tracks["video"][0][0].GetSpeed()["Percentage"] == 50


def test_perform_write_rolls_the_cut_between_two_clips(box: Any) -> None:
    b = box()
    tl = b.app.project.current
    frame = int(tl.tracks["video"][0][0].start - 86400 + 5)
    split = b.call("perform_write", feature="edit.blade", args={"frame": frame}, timeline=b.tl(), max_rung="api", confirm=True)
    assert split["verify"] == "verified", split
    lane = sorted((i.GetStart(), i.GetEnd(), i) for i in tl.tracks["video"][0])
    left, right = next((a, b2) for a, b2 in zip(lane, lane[1:]) if a[1] == b2[0])
    out = b.call("perform_write", feature="edit.roll", args={"frame": left[1] - 86400, "by": 5}, timeline=b.tl(), max_rung="api", confirm=True)
    assert out["via"] == "api" and out["verify"] == "verified", out
    assert left[2].GetStart() == left[0] and left[2].GetEnd() == left[1] + 5
    assert right[2].GetStart() == right[0] + 5 and right[2].GetEnd() == right[1]


def test_perform_write_climbs_the_cards_api_route_and_verifies(box: Any) -> None:
    b = box()
    tl = b.app.project.current
    tl.tracks["audio"][0].clear()
    frame = int(tl.tracks["video"][0][0].start - 86400 + 5)
    out = b.call("perform_write", feature="edit.blade", args={"frame": frame}, max_rung="api", confirm=True)
    assert out["feature"] == "edit.blade" and out["via"] == "api" and out["verify"] == "verified", out
    assert out["chat_ok"] is True and out["hand_off"]


def test_perform_write_hands_a_non_scriptable_feature_to_the_person(box: Any) -> None:
    b = box()
    out = b.call("perform_write", feature="project.live", confirm=True)
    assert out["needs_person"] is True and out["done"] is False
    assert out["hand_off"].startswith("This step needs you at the PC:")
    assert lines_changed(b) == []


def lines_changed(box: Any) -> list[str]:
    return [change for change in box.changes() if change not in {"Project.Save", "ProjectManager.LoadProject"}]


def test_capabilities_and_guide_read_the_same_card(box: Any, index: Any) -> None:
    b = box()
    if not index.available:
        pytest.skip("needs Resolve's local feature map")
    by_feature = b.call("capabilities", query="blade", kinds=["feature"], limit=100)
    row = next(row for row in by_feature["results"] if row.get("what") == "Blade (split)")
    assert row["feature_card"]["id"] == "edit.blade"
    assert row["feature_card"]["chat_ok"] is True
    guide = b.call("guide", topic="Blade (split)")
    assert guide["feature_card"]["id"] == "edit.blade" and guide["source"] == "feature card"
    browsed = b.call("capabilities", kinds=["feature"], limit=10)
    assert browsed["results"][0]["id"].startswith("card:")


def test_feature_routes_is_generated_from_the_cards_and_the_ci_check_agrees() -> None:
    assert builder().differences() == []
    scripts = ROOT / "tools" / "catalog" / "cards.py"
    done = subprocess.run([sys.executable, str(scripts), "--check"], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr


def test_card_coverage_document_matches_the_cards_and_claims_no_proofless_pass() -> None:
    scripts = ROOT / "tools" / "catalog" / "coverage.py"
    done = subprocess.run([sys.executable, str(scripts), "--check"], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr
    doc = (ROOT / "docs" / "COVERAGE_CARDS.md").read_text(encoding="utf-8")
    assert f"{len(cards.all_cards())} features." in doc and "Acceptance 11" in doc and "## Matrix" in doc

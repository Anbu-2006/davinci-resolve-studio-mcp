"""Phase 7.6-7.11: tutorials (network gated, metadata only, nothing kept) and technique cards (own words, credit, replays)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import media_worker, techniques


class FakeYDL:
    """Stands in for yt-dlp: no network in tests."""

    def __init__(self, options: dict[str, Any]) -> None:
        self.o = options

    def __enter__(self) -> FakeYDL:
        return self

    def __exit__(self, *a: Any) -> None:
        return None

    def extract_info(self, url: str, download: bool = False) -> dict[str, Any]:
        if url.startswith("ytsearch"):
            return {"entries": [{"id": "abc", "title": "Whip pan in Resolve", "channel": "Some Channel", "duration": 300, "upload_date": "20260101"}]}
        folder = Path(self.o["outtmpl"]).parent
        (folder / "abc.en.vtt").write_text(
            "WEBVTT\n\n1\n00:00:01.000 --> 00:00:02.000\nAdd a <c>directional</c> blur\n\n2\n00:00:02.000 --> 00:00:03.000\nAdd a directional blur\n",
            encoding="utf-8",
        )
        return {
            "id": "abc",
            "title": "Whip pan",
            "channel": "Some Channel",
            "webpage_url": "https://www.youtube.com/watch?v=abc",
            "duration": 300,
            "subtitles": {"en": [{}]},
        }


@pytest.fixture
def ydl(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = type("yt_dlp", (), {"YoutubeDL": FakeYDL})
    monkeypatch.setattr(media_worker, "need", lambda module, package: fake)


def test_search_is_metadata_only(ydl: None) -> None:
    out = media_worker.search({"query": "whip pan", "max": 3})
    assert out["results"][0]["link"] == "https://www.youtube.com/watch?v=abc" and out["results"][0]["channel"] == "Some Channel"


def test_captions_are_read_and_nothing_is_kept(ydl: None, tmp_path: Path) -> None:
    out = media_worker.captions({"url": "https://www.youtube.com/watch?v=abc", "folder": str(tmp_path), "language": "en"})
    assert out["captions"] == "official" and out["lines"] == ["Add a directional blur"]  # tags gone, repeats merged
    assert list(tmp_path.iterdir()) == []  # analysis only


def test_the_tutorial_tools_are_off_without_the_network(box: Any) -> None:
    b = box()
    assert b.code("tutorial_search", query="whip pan") == "FEATURE_DISABLED"
    assert b.code("tutorial_read", link="https://www.youtube.com/watch?v=abc") == "FEATURE_DISABLED"


def test_blackmagic_training_gives_links_only(box: Any) -> None:
    b = box(enable_network=True)
    out = b.call("tutorial_search", query="color nodes", sources="blackmagic_training")
    assert out["ok"] and all(r["link"].startswith("https://www.blackmagicdesign.com/") for r in out["results"])
    assert any("Colorist" in r["title"] for r in out["results"])


CARD = {
    "title": "Whip pan transition",
    "goal": "Hide a cut between two shots with a fast sideways blur",
    "steps": [{"do": "Add a directional blur that peaks at the cut", "page": "fusion", "route": "run_recipe", "values": {"recipe": "l"}}],
    "look": "a fast horizontal smear across the cut",
    "source": {"link": "https://www.youtube.com/watch?v=abc", "channel": "Some Channel"},
    "resolve_version": "20",
}


def test_a_card_needs_credit_and_own_words(tmp_path: Path) -> None:
    with pytest.raises(Exception, match="source"):
        techniques.save(tmp_path, {**CARD, "source": {}})
    long_quote = '"' + "word " * 60 + '"'
    with pytest.raises(Exception, match="own words"):
        techniques.save(tmp_path, {**CARD, "goal": long_quote})


@pytest.mark.parametrize("cid", ["two/parts", "two\\parts", "NUL", "con", "leading space", 42])
def test_card_ids_are_single_portable_components(tmp_path: Path, cid: Any) -> None:
    from resolve_studio_mcp.errors import ResolveError

    with pytest.raises(ResolveError, match="lowercase slug"):
        techniques.save(tmp_path, {**CARD, "id": cid})
    assert not (tmp_path / "techniques").exists()


def test_card_paths_reject_link_targets(tmp_path: Path) -> None:
    from resolve_studio_mcp.errors import ResolveError

    original = techniques.save(tmp_path, CARD)
    alias = tmp_path / "techniques" / "alias.json"
    try:
        alias.symlink_to(alias.with_name(f"{original['id']}.json"))
    except OSError:
        pytest.skip("creating links requires OS permission")
    with pytest.raises(ResolveError, match="link"):
        techniques.get(tmp_path, "alias")
    assert [card["id"] for card in techniques.listing(tmp_path, all_states=True)] == [original["id"]]


def test_replays_then_the_persons_approval_then_a_signed_card(box: Any) -> None:
    import json
    import time

    b = box()
    saved = b.call("techniques", action="save", card=CARD)
    cid = saved["card"]["id"]
    assert saved["card"]["state"] == "draft" and b.call("techniques", action="list")["techniques"] == []  # only signed by default
    states = []
    for n in range(3):
        r = b.call("techniques", action="replay", technique=cid, ok=True, evidence=f"frame rsmcp_{n}.jpg shows the smear")
        states.append((r["card"]["state"], r["card"]["recipe"]))
    assert states == [("reproduced", "quarantined"), ("reproduced", "quarantined"), ("tested", "trusted")]
    assert b.code("techniques", action="approve", technique=cid) == "WAITING_APPROVAL"  # never served before the person approves
    b.rt.window = lambda title, text: ("yes", "ok")
    w = b.call("techniques", action="approve", technique=cid)
    req = w["error"]["request"]["request"]
    for _ in range(50):
        if b.call("approvals", action="status", request=req)["request"]["state"] == "approved":
            break
        time.sleep(0.1)
    signed = b.call("techniques", action="approve", technique=cid)
    assert signed["card"]["state"] == "signed" and b.call("techniques", action="list")["techniques"][0]["credit"] == "Some Channel"
    f = b.rt.config.data_dir / "techniques" / f"{cid}.json"
    forged = json.loads(f.read_text(encoding="utf-8"))
    forged["look"] = "something else"  # changed after signing: the signature no longer matches
    f.write_text(json.dumps(forged), encoding="utf-8")
    assert b.call("techniques", action="list")["techniques"] == []
    assert b.call("techniques", action="get", technique=cid)["card"]["state"] == "forged"


def test_two_failures_demote_a_card(tmp_path: Path) -> None:
    c = techniques.save(tmp_path, CARD)
    for _ in range(3):
        techniques.record_replay(tmp_path, c["id"], True, "frame shows the smear", "b1")
    techniques.record_replay(tmp_path, c["id"], False, "no smear this time", "b1")
    out = techniques.record_replay(tmp_path, c["id"], False, "no smear again", "b1")
    assert out["state"] == "draft" and out["recipe"] == "quarantined"

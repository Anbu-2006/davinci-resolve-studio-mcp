"""Phase 6: the licence ledger v2, every licence rule, every provider (answers written from each provider's documented response shape),
rate limits, the Freesound login, the asset tools, installers, generators and the licence check at the final render. No network."""

from __future__ import annotations

import io
import json
import struct
import zipfile
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from resolve_studio_mcp import approval, assets, generators
from resolve_studio_mcp.errors import ResolveError
from resolve_studio_mcp.toolsets import assets as tools

# ------------------------------------------------------------------------------------ provider answers (documented shapes)
ANSWERS: dict[str, Any] = {
    "api.pexels.com/videos/search": {"page": 1, "per_page": 12, "total_results": 1, "videos": [
        {"id": 7, "width": 1920, "height": 1080, "url": "https://www.pexels.com/video/sea-waves-7/", "image": "https://images.pexels.com/videos/7/p.jpeg", "duration": 9,
         "user": {"id": 1, "name": "Bo", "url": "https://www.pexels.com/@bo"},
         "video_files": [{"id": 1, "quality": "sd", "file_type": "video/mp4", "width": 640, "height": 360, "fps": 25, "link": "https://videos.pexels.com/s.mp4"},
                         {"id": 2, "quality": "hd", "file_type": "video/mp4", "width": 1920, "height": 1080, "fps": 25, "link": "https://videos.pexels.com/l.mp4"}]}]},
    "api.pexels.com/v1/search": {"page": 1, "photos": [
        {"id": 11, "width": 4000, "height": 3000, "url": "https://www.pexels.com/photo/beach-11/", "photographer": "Al", "photographer_url": "https://www.pexels.com/@al",
         "alt": "A beach", "src": {"original": "https://images.pexels.com/photos/11/o.jpeg", "large": "https://images.pexels.com/photos/11/l.jpeg", "medium": "https://images.pexels.com/photos/11/m.jpeg"}}]},
    "pixabay.com/api/videos/": {"total": 1, "totalHits": 1, "hits": [
        {"id": 8, "pageURL": "https://pixabay.com/videos/wood-8/", "type": "film", "tags": "wood, tree", "duration": 5, "user_id": 3, "user": "Cy",
         "videos": {"large": {"url": "", "width": 0}, "medium": {"url": "https://cdn.pixabay.com/m.mp4", "width": 1920, "height": 1080, "thumbnail": "https://cdn.pixabay.com/t.jpg"},
                    "small": {"url": "https://cdn.pixabay.com/s.mp4", "width": 1280, "height": 720}}}]},
    "pixabay.com/api/": {"total": 1, "totalHits": 1, "hits": [
        {"id": 12, "pageURL": "https://pixabay.com/photos/cat-12/", "type": "photo", "tags": "cat", "previewURL": "https://cdn.pixabay.com/p.jpg",
         "webformatURL": "https://pixabay.com/get/w.jpg", "largeImageURL": "https://pixabay.com/get/l.jpg", "imageWidth": 1280, "imageHeight": 853, "user_id": 4, "user": "Ed"}]},
    "freesound.org/apiv2/search/": {"count": 2, "results": [
        {"id": 9, "name": "rain.wav", "username": "Di", "license": "http://creativecommons.org/licenses/by-nc/4.0/", "duration": 3, "url": "https://freesound.org/people/Di/sounds/9/",
         "previews": {"preview-hq-mp3": "https://cdn.freesound.org/p9.mp3"}, "images": {"waveform_m": "https://cdn.freesound.org/w9.png"}},
        {"id": 10, "name": "wind.wav", "username": "Di", "license": "https://creativecommons.org/licenses/by/4.0/", "duration": 3,
         "previews": {"preview-hq-mp3": "https://cdn.freesound.org/p10.mp3"}},
        {"id": 13, "name": "door.wav", "username": "Fa", "license": "http://creativecommons.org/publicdomain/zero/1.0/", "duration": 1,
         "previews": {"preview-hq-mp3": "https://cdn.freesound.org/p13.mp3"}}]},
    "api.coverr.co/videos": {"page": 0, "pages": 1, "page_size": 12, "total": 2, "hits": [
        {"id": "S1Yb", "title": "Morning city", "poster": "https://storage.coverr.co/p/S1Yb", "thumbnail": "https://storage.coverr.co/t/S1Yb", "is_vertical": False,
         "duration": 11.6, "max_width": 2048, "max_height": 1152, "aspect_ratio": "16:9",
         "urls": {"mp4": "https://storage.coverr.co/videos/S1Yb", "mp4_preview": "https://storage.coverr.co/videos/S1Yb/preview", "mp4_download": "https://storage.coverr.co/videos/S1Yb?download"}},
        {"id": "P2", "title": "Premium", "is_premium": True, "urls": {"mp4": "https://storage.coverr.co/videos/P2"}}]},
    "api.unsplash.com/search/photos": {"total": 1, "results": [
        {"id": "u1", "width": 5000, "height": 3333, "description": "Mountains", "urls": {"full": "https://images.unsplash.com/u1-full", "regular": "https://images.unsplash.com/u1-r",
         "small": "https://images.unsplash.com/u1-s"}, "links": {"html": "https://unsplash.com/photos/u1", "download_location": "https://api.unsplash.com/photos/u1/download?ixid=1"},
         "user": {"name": "Gi Lee", "username": "gilee", "links": {"html": "https://unsplash.com/@gilee"}}}]},
    "api.unsplash.com/photos/u1/download": {"url": "https://images.unsplash.com/u1-full?ixid=1"},
    "api.github.com/repos/google/fonts/contents/ofl/archivoblack": [
        {"name": "ArchivoBlack-Regular.ttf", "type": "file", "download_url": "https://raw.githubusercontent.com/google/fonts/main/ofl/archivoblack/ArchivoBlack-Regular.ttf"},
        {"name": "OFL.txt", "type": "file", "download_url": "https://raw.githubusercontent.com/google/fonts/main/ofl/archivoblack/OFL.txt"},
        {"name": "METADATA.pb", "type": "file", "download_url": "https://raw.githubusercontent.com/google/fonts/main/ofl/archivoblack/METADATA.pb"}],
    "api.github.com/repos/google/fonts/contents/ofl/inter": [{"name": "Inter[opsz,wght].ttf", "type": "file", "download_url": "https://raw.githubusercontent.com/x/Inter.ttf"}],
}  # fmt: skip


def ttf(family: str = "Archivo Black", style: str = "Regular", variable: bool = False) -> bytes:
    """A tiny font file with a name table (and an fvar table for a variable font)."""
    recs = [(1, family), (2, style), (4, f"{family} {style}")]
    strings, records = b"", b""
    for nid, s in recs:
        raw = s.encode("utf-16-be")
        records += struct.pack(">HHHHHH", 3, 1, 0x409, nid, len(raw), len(strings))
        strings += raw
    tables = {"name": struct.pack(">HHH", 0, len(recs), 6 + 12 * len(recs)) + records + strings, **({"fvar": b"\0" * 16} if variable else {})}
    head = b"\x00\x01\x00\x00" + struct.pack(">HHHH", len(tables), 0, 0, 0)
    at, folder, body = 12 + 16 * len(tables), b"", b""
    for tag, data in tables.items():
        folder += tag.encode() + struct.pack(">III", 0, at + len(body), len(data))
        body += data
    return head + folder + body


def png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (64, 36), (30, 120, 200)).save(out, "PNG")
    return out.getvalue()


class FakeWeb(assets.Web):
    def __init__(self) -> None:
        self.seen: list[tuple[str, str, dict[str, str]]] = []

    def get_json(self, url: str, hosts: tuple[str, ...], headers: dict[str, str] | None = None) -> Any:
        from resolve_studio_mcp import mediatools

        mediatools.check_host(url, hosts)
        self.seen.append(("GET", url, headers or {}))
        key = url.split("://")[1].split("?")[0]
        if key not in ANSWERS:
            raise ResolveError("CALL_FAILED", f"{key} answered: 404")
        return ANSWERS[key]

    def post_form(self, url: str, hosts: tuple[str, ...], form: dict[str, str]) -> Any:
        self.seen.append(("POST", url, dict(form)))
        return {"access_token": "acc-" + form["grant_type"], "refresh_token": "ref-1", "expires_in": 86400}

    def ping(self, url: str, hosts: tuple[str, ...], headers: dict[str, str]) -> bool:
        from resolve_studio_mcp import mediatools

        mediatools.check_host(url, hosts)
        self.seen.append(("PATCH", url, headers))
        return True

    def download(self, url: str, dest: Path, hosts: tuple[str, ...], headers: dict[str, str] | None = None) -> Path:
        from resolve_studio_mcp import mediatools

        mediatools.check_host(url, hosts)
        self.seen.append(("DOWNLOAD", url, headers or {}))
        dest.parent.mkdir(parents=True, exist_ok=True)
        name = url.split("?")[0]
        body = (
            ttf()
            if name.endswith(".ttf")
            else b"Copyright: SIL Open Font License"
            if name.endswith(".txt")
            else b'designer: "Omnibus-Type"'
            if name.endswith(".pb")
            else png()
        )
        dest.write_bytes(body)
        return dest


@pytest.fixture
def web(monkeypatch: pytest.MonkeyPatch) -> FakeWeb:
    w = FakeWeb()
    monkeypatch.setattr(assets, "WEB", w)
    monkeypatch.setattr(tools, "normalise", lambda src, kind, fps: (src, {"changed": False}))
    monkeypatch.setattr(assets.Secrets, "memory", {})
    for p in ("PEXELS", "PIXABAY", "FREESOUND", "COVERR", "UNSPLASH"):
        monkeypatch.setenv(f"RESOLVE_STUDIO_MCP_{p}_KEY", f"key-{p.lower()}")
    monkeypatch.setenv("RESOLVE_STUDIO_MCP_FREESOUND_CLIENT_ID", "cid-1")
    return w


def yes(b: Any, answer: str = "yes") -> list[str]:
    asked: list[str] = []
    b.rt.window = lambda title, text: (asked.append(text), (answer, approval.IN_WINDOW))[1]
    return asked


# ------------------------------------------------------------------------------------ licence rules
@pytest.mark.parametrize(
    ("license", "use", "level"),
    [
        ("own", "commercial", "ok"), ("cc0", "commercial", "ok"), ("cc-by", "commercial", "credit"), ("cc-by-sa", "commercial", "credit"),
        ("cc-by-nc", "commercial", "blocked"), ("cc-by-nc", "personal", "credit"), ("pexels", "commercial", "ok"), ("pixabay", "commercial", "ok"),
        ("unsplash", "commercial", "credit"), ("coverr", "commercial", "credit"), ("coverr", "personal", "credit"), ("licensed", "commercial", "review"),
        ("permission", "commercial", "review"), ("ofl", "commercial", "ok"), ("public-domain", "commercial", "ok"), ("client", "commercial", "ok"),
    ],
)  # fmt: skip
def test_every_licence_rule(license: str, use: str, level: str) -> None:
    assert assets.judge({"license": license}, use).level == level


def test_proof_content_id_and_colours(tmp_path: Path) -> None:
    proof = tmp_path / "invoice.pdf"
    proof.write_text("paid")
    assert assets.judge({"license": "licensed", "proof_file": str(proof)}).level == "ok"
    assert assets.judge({"license": "own", "restrictions": ["content_id_registered"]}).level == "review"
    assert {v: assets.Verdict(v).color for v in ("ok", "credit", "review", "blocked")} == {
        "ok": "Green",
        "credit": "Yellow",
        "review": "Orange",
        "blocked": "Orange",
    }


@pytest.mark.parametrize(
    ("model", "use", "region", "level"),
    [("kokoro", "commercial", "", "ok"), ("flux-schnell", "commercial", "", "ok"), ("wan-2.2", "commercial", "", "ok"), ("flux-dev", "commercial", "", "blocked"),
     ("flux-dev", "personal", "", "ok"), ("musicgen", "commercial", "", "blocked"), ("piper-lessac", "commercial", "", "blocked"), ("sd-3.5", "commercial", "", "review"),
     ("hunyuan-video", "personal", "EU", "blocked"), ("hunyuan-video", "personal", "uk", "blocked"), ("hunyuan-video", "personal", "US", "review"), ("ace-step", "commercial", "", "review")],
)  # fmt: skip
def test_every_model_rule(model: str, use: str, region: str, level: str) -> None:
    assert assets.judge({"license": "ai-generated", "ai": {"model_id": model}}, use, region).level == level


def test_cc_kinds() -> None:
    assert [assets.cc_kind(x) for x in ("http://creativecommons.org/publicdomain/zero/1.0/", "Attribution NonCommercial", "https://creativecommons.org/licenses/by-sa/4.0/",
                                         "Creative Commons Attribution license (reuse allowed)")] == ["cc0", "cc-by-nc", "cc-by-sa", "cc-by"]  # fmt: skip


# ------------------------------------------------------------------------------------ the ledger
def test_a_record_has_every_field_and_the_old_ledger_moves(box: Any, tmp_path: Path) -> None:
    b = box()
    f = tmp_path / "a.mp4"
    f.write_bytes(b"x" * 10)
    r = assets.Ledger.record(file=str(f), license="cc-by", author="Ann", source_url="https://example.com/a")
    assert set(assets.FIELDS) <= set(r) and r["bytes"] == 10 and r["credit_needed"] and "Ann" in r["attribution"] and r["credit_code"].startswith("C")
    with pytest.raises(ResolveError):
        assets.Ledger.record(file=str(f), license="own", restrictions=["sell_it"])
    ledger = assets.Ledger(b.config)
    ledger.path.parent.mkdir(parents=True, exist_ok=True)
    ledger.path.write_text(
        json.dumps(
            [
                {
                    "file": str(f),
                    "sha256": "abc",
                    "license": "cc-by",
                    "source_url": "https://e.com",
                    "author": "Bo",
                    "attribution": "A by Bo",
                    "added": "2026-01-01 10:00",
                }
            ]
        )
    )
    rows = ledger.assets()
    assert rows[0]["migrated_from"] == 1 and rows[0]["attribution"] == "A by Bo" and ledger.path.with_name("ledger.v1.json").is_file()
    assert json.loads(ledger.path.read_text())["version"] == 2
    again = ledger.add(assets.Ledger.record(file=str(f), license="own"))
    assert len(ledger.assets()) == 1 and again["asset_id"] == rows[0]["asset_id"]
    assert ledger.project_use("MCP_TEST") == "commercial"


# ------------------------------------------------------------------------------------ rate limits
@pytest.mark.parametrize(("provider", "most", "seconds"), [("pexels", 200, 3600), ("pixabay", 100, 60), ("freesound", 60, 60), ("coverr", 50, 3600)])
def test_rate_limits(box: Any, provider: str, most: int, seconds: int) -> None:
    now = [1000.0]
    limits = assets.Limits(box().config, clock=lambda: now[0])
    for _ in range(most):
        limits.take(provider)
    with pytest.raises(ResolveError) as e:
        limits.take(provider)
    assert e.value.code == "RATE_LIMITED" and 0 < e.value.extra["wait_seconds"] <= seconds + 1
    now[0] += seconds + 1
    limits.take(provider)


def test_monthly_and_daily_limits_and_no_bulk_download(box: Any) -> None:
    now = [0.0]
    limits = assets.Limits(box().config, clock=lambda: now[0])
    for _ in range(2000):
        now[0] += 61 / 60  # under 60 a minute
        limits.take("freesound")
    with pytest.raises(ResolveError):
        limits.take("freesound")
    for _ in range(assets.DOWNLOADS_PER_DAY):
        limits.take("pexels", "download")
    with pytest.raises(ResolveError):
        limits.take("pexels", "download")


# ------------------------------------------------------------------------------------ providers
@pytest.mark.parametrize(
    ("provider", "kind", "first", "header"),
    [("pexels", "video", "pexels:video:7", ("Authorization", "key-pexels")), ("pexels", "photo", "pexels:photo:11", ("Authorization", "key-pexels")),
     ("pixabay", "video", "pixabay:video:8", None), ("pixabay", "photo", "pixabay:photo:12", None), ("freesound", "audio", "freesound:audio:9", ("Authorization", "Token key-freesound")),
     ("coverr", "video", "coverr:video:S1Yb", ("x-api-key", "key-coverr")), ("unsplash", "photo", "unsplash:photo:u1", ("Authorization", "Client-ID key-unsplash"))],
)  # fmt: skip
def test_every_provider(
    box: Any, web: FakeWeb, monkeypatch: pytest.MonkeyPatch, provider: str, kind: str, first: str, header: tuple[str, str] | None
) -> None:
    b = box()
    if provider == "unsplash":
        with pytest.raises(ResolveError) as e:
            assets.search(b.config, provider, kind, "q", web=web)
        assert e.value.code == "FEATURE_DISABLED"
        monkeypatch.setenv("RESOLVE_STUDIO_MCP_UNSPLASH_OK", "1")
    hits = assets.search(b.config, provider, kind, "the sea", orientation="portrait", web=web)
    assert hits[0]["id"] == first and hits[0]["original"].startswith("https://") and hits[0]["license"] in assets.LICENSES
    method, url, headers = web.seen[-1]
    if header:
        assert headers[header[0]] == header[1]
    if provider == "pixabay":
        assert "key=key-pixabay" in url
        assert not any("key-pixabay" in p.name for p in (b.config.data_dir / "cache").iterdir())
    if provider == "coverr":
        assert len(hits) == 1 and "urls=true" in url  # the premium video is left out
    n = len(web.seen)
    assets.search(b.config, provider, kind, "the sea", orientation="portrait", web=web)
    assert len(web.seen) == n  # kept for 24 hours


def test_shapes_and_credit_lines() -> None:
    fs = assets.shape("freesound", "audio", ANSWERS["freesound.org/apiv2/search/"]["results"][0])
    assert fs and fs["license"] == "cc-by-nc" and fs["preview"].endswith(".mp3") and "/download/" in fs["original"]
    un = assets.shape("unsplash", "photo", ANSWERS["api.unsplash.com/search/photos"]["results"][0])
    line = assets.credit_line({**un, "provider": "unsplash", "author_url": un["author_url"]})
    assert "utm_source=resolve_studio_mcp&utm_medium=referral" in line and line.startswith("Photo by Gi Lee")
    text = assets.credits_text([{**assets.Ledger.record(license="cc-by", author="Ann", title="Rain"), "provider": "freesound"}])
    assert "Rain" in text and "Freesound" in text


# ------------------------------------------------------------------------------------ Freesound login
def test_freesound_login_keeps_the_token_in_the_secret_store(box: Any, web: FakeWeb) -> None:
    b = box(enable_network=True)
    start = b.call("asset_login", action="start")
    assert "client_id=cid-1" in start["open_this"] and "response_type=code" in start["open_this"]
    assert b.call("asset_login", action="finish", code="abc")["logged_in"]
    assert assets.Secrets.memory == {"freesound_refresh": "ref-1"} and web.seen[-1][2]["grant_type"] == "authorization_code"
    assert b.call("asset_login", action="status")["logged_in"]
    assets.FreesoundLogin.access = {}
    assert assets.FreesoundLogin(b.config, web).token() == "acc-refresh_token"
    assert b.call("asset_login", action="logout")["logged_in"] is False and not assets.Secrets.memory


# ------------------------------------------------------------------------------------ the tools
def test_search_gives_one_sheet_with_badges(box: Any, web: FakeWeb) -> None:
    b = box(enable_network=True)
    d = b.envelope("asset_search", query="rain", kind="audio")
    assert d["ok"] and len(d["_images"]) == 1
    rows = d["result"]["results"]
    assert [r["verdict"] for r in rows] == ["blocked", "credit", "ok"] and rows[0]["clip_color"] == "Orange"
    assert "Freesound" in d["result"]["provider_credit"]["freesound"]
    v = b.envelope("asset_search", query="sea", kind="video")
    assert {r["provider"] for r in v["result"]["results"]} == {"pexels", "pixabay", "coverr"} and v["result"]["results"][2]["verdict"] == "credit"
    assert box().code("asset_search", query="x") == "FEATURE_DISABLED"


def test_preview_of_a_photo(box: Any, web: FakeWeb) -> None:
    b = box(enable_network=True)
    b.call("asset_search", query="beach", kind="photo", providers=["pexels"])
    d = b.envelope("asset_preview", id="pexels:photo:11")
    assert d["ok"] and len(d["_images"]) == 1 and d["result"]["verdict"] == "ok"
    assert b.code("asset_preview", id="pexels:photo:99") == "NOT_FOUND"


def test_import_with_licence_tags_and_ledger(box: Any, web: FakeWeb) -> None:
    b = box(enable_network=True)
    b.call("asset_search", query="beach", kind="photo", providers=["pexels"])
    plan = b.envelope("asset_import", id="pexels:photo:11")
    assert plan["confirm_token"] and not any(s[0] == "DOWNLOAD" and "o.jpeg" in s[1] for s in web.seen)  # the dry run downloads nothing
    d = b.call("asset_import", id="pexels:photo:11")
    assert d["ok"] and d["verification"] == "verified" and d["verdict"] == "ok", d.get("error")
    rb = d["readback"]
    assert (
        rb["metadata"]["status"] == rb["third_party"]["status"] == rb["clip_color"]["status"] == "verified" and rb["clip_color"]["color"] == "Green"
    )
    rec = assets.Ledger(b.config).get(d["asset_id"])
    assert rec["provider"] == "pexels" and rec["resolve"]["bin"] == "AI Assets/photo/pexels" and rec["resolve"]["media_pool_id"] and rec["project"]
    root = b.app.project.pool.root
    made = next(f for f in root.subs if f.name == "AI Assets")
    assert made.subs[0].name == "photo" and made.subs[0].subs[0].name == "pexels"


def test_import_refuses_and_asks(box: Any, web: FakeWeb, monkeypatch: pytest.MonkeyPatch) -> None:
    b = box(enable_network=True)
    b.call("asset_search", query="rain", kind="audio")
    assert b.code("asset_import", id="freesound:audio:9") == "LICENSE_BLOCKED"
    assert b.call("asset_import", id="freesound:audio:10")["verdict"] == "credit"
    assert b.code("asset_import", id="freesound:audio:10", original=True) == "NOT_APPROVED"  # nobody logged in
    monkeypatch.setenv("RESOLVE_STUDIO_MCP_UNSPLASH_OK", "1")
    b.call("asset_search", query="mountain", kind="photo", providers=["unsplash"])
    asked = yes(b, "no")
    assert b.code("asset_import", id="unsplash:photo:u1") == "NOT_APPROVED" and "Gi Lee" in asked[0]
    yes(b)
    d = b.call("asset_import", id="unsplash:photo:u1")
    assert d["ok"] and any("photos/u1/download" in s[1] for s in web.seen) and "utm_source" in d["credit"]


def test_credits_and_the_final_render(box: Any, web: FakeWeb) -> None:
    b = box(enable_network=True)
    b.call("asset_search", query="rain", kind="audio")
    d = b.call("asset_import", id="freesound:audio:9", project_use="personal")  # non-commercial, fine in a personal film
    assert d["ok"]
    clip = d["clip"]["handle"]
    tl = b.tl()
    assert b.call("append_clips", clips=[{"clip": clip}], timeline=tl)["ok"]
    check = b.call("asset_credits", action="check", timeline=tl)
    assert check["project_use"] == "personal" and check["final_render_allowed"] and check["assets"][0]["license"] == "cc-by-nc"
    out = b.call("asset_credits", action="deliver", timeline=tl)
    assert "rain" in Path(out["files"]["credits"]).read_text(encoding="utf-8") and Path(out["files"]["metadata_csv"]).is_file()
    assert "cc-by-nc" in Path(out["files"]["report"]).read_text(encoding="utf-8")
    assert assets.Ledger(b.config).get(d["asset_id"])["used_in"]
    assert not b.call("asset_credits", action="check", timeline=tl, project_use="commercial")["final_render_allowed"]
    assert b.code("render_timeline", timeline=tl) == "LICENSE_BLOCKED"
    assert b.call("asset_credits", action="list")["total"] == 1


def test_install_lut(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp.toolsets import color

    monkeypatch.setattr(color, "lut_folder", lambda: tmp_path / "LUT")
    good = tmp_path / "s3.cube"
    good.write_text('TITLE "S-Log3 to 709"\nLUT_3D_SIZE 2\n' + "0 0 0\n" * 8)
    bad = tmp_path / "bad.cube"
    bad.write_text("LUT_3D_SIZE 2\n" + "0 0 0\n" * 7)
    b = box()
    assert b.code("install_lut", path=str(bad), confirm=True) == "BAD_ARGUMENTS"
    assert b.call("install_lut", path=str(good))["needs_confirm"]
    d = b.call("install_lut", path=str(good), input_space="S-Log3", output_space="Rec.709", confirm=True)
    assert d["copy"]["status"] == "verified" and d["checked"]["size"] == 2 and (tmp_path / "LUT" / "resolve-studio-mcp" / "s3.cube").is_file()
    rec = assets.Ledger(b.config).get(d["asset_id"])
    assert rec["kind"] == "lut" and rec["lut"]["input_space"] == "S-Log3"
    assert b.code("install_lut", url="https://example.com/a.cube", confirm=True) == "FEATURE_DISABLED"


def test_install_template_checks_the_package(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from resolve_studio_mcp.toolsets import fusion

    monkeypatch.setattr(fusion, "template_folder", lambda: tmp_path / "Templates")
    pack = tmp_path / "pack.drfx"
    with zipfile.ZipFile(pack, "w") as z:
        z.writestr("Edit/Titles/Pop.setting", "{ Tools = {} }")
        z.writestr("Fuses/Glow.fuse", "-- code")
    b = box()
    assert b.code("install_fusion_template", path=str(pack), confirm=True) == "NOT_APPROVED"
    d = b.call("install_fusion_template", path=str(pack), allow_code=True, confirm=True)
    assert (
        d["installed"]["status"] == "verified" and d["templates"] == ["Pop"] and d["code"] == ["Fuses/Glow.fuse"] or d["code"] == ["Fuses\\Glow.fuse"]
    )
    evil = tmp_path / "evil.drfx"
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("../../x.setting", "{}")
    assert b.code("install_fusion_template", path=str(evil), confirm=True) == "BAD_ARGUMENTS"
    lua = tmp_path / "Lua.setting"
    lua.write_text("{ Tools = { A = { Expression = \"os.execute('calc')\" } } }")
    assert b.code("install_fusion_template", path=str(lua), confirm=True) == "NOT_APPROVED"


def test_install_font(box: Any, web: FakeWeb, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    put: list[Path] = []
    monkeypatch.setattr(tools, "put_font", lambda src: (put.append(src), src)[1])
    monkeypatch.setattr(tools, "remove_font", lambda p: put.remove(p))
    fonts: dict[str, Any] = {}
    monkeypatch.setattr(tools, "fusion_fonts", lambda c, scan=False: fonts)
    b = box(enable_network=True)
    assert b.call("install_font", family="Archivo Black")["needs_confirm"]
    fonts["Archivo Black"] = {"Regular": "x"}
    d = b.call("install_font", family="Archivo Black", confirm=True)
    assert d["license"] == "ofl" and d["designer"] == "Omnibus-Type" and d["in_fusion"]["status"] == "verified" and len(put) == 1
    rec = assets.Ledger(b.config).get(d["installed"][0]["asset_id"])
    assert rec["kind"] == "font" and rec["license_snapshot_sha256"] and rec["family"] == "Archivo Black"
    assert b.call("install_font", family="Archivo Black", action="check")["in_fusion"]
    assert b.code("install_font", family="Inter", confirm=True) == "NOT_SUPPORTED_IN_THIS_VERSION"  # variable only
    assert b.code("install_font", family="Nope Sans", confirm=True) == "NOT_FOUND"
    assert b.call("install_font", family="Archivo Black", action="uninstall", confirm=True)["removed"] and not put


def test_font_names_and_variable_fonts(tmp_path: Path) -> None:
    f = tmp_path / "a.ttf"
    f.write_bytes(ttf("Big Shoulders", "Bold"))
    assert tools.font_names(f) == {"family": "Big Shoulders", "style": "Bold", "full": "Big Shoulders Bold", "variable": False}
    f.write_bytes(ttf(variable=True))
    assert tools.font_names(f)["variable"]


def test_generate_asset_rules(box: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    b = box()
    assert b.code("generate_asset", engine="flux-dev", prompt="x") == "LICENSE_BLOCKED"
    assert b.code("generate_asset", engine="musicgen", prompt="x") == "LICENSE_BLOCKED"
    assert b.code("generate_asset", engine="musicgen", prompt="x", project_use="personal") == "DEPENDENCY_MISSING"  # allowed, but no runner
    assert b.code("generate_asset", engine="hunyuan-video", prompt="x", project_use="personal", region="EU") == "LICENSE_BLOCKED"
    yes(b, "no")
    assert b.code("generate_asset", engine="sd-3.5", prompt="x") == "NOT_APPROVED"
    monkeypatch.setattr(generators, "available", lambda config, engine: False)
    assert b.code("generate_asset", engine="kokoro", prompt="hello") == "DEPENDENCY_MISSING"
    monkeypatch.setattr(generators, "available", lambda config, engine: True)
    monkeypatch.setattr(generators, "run", lambda config, engine, a: (Path(a["out"]).write_bytes(png()), {"file": a["out"], "version": "0.9"})[1])
    d = b.call("generate_asset", engine="flux-schnell", prompt="a red bicycle", seed=7)
    rec = assets.Ledger(b.config).get(d["asset_id"])
    assert rec["ai"]["model"] == "FLUX.1 [schnell]" and rec["ai"]["seed"] == 7 and rec["license"] == "ai-generated" and rec["kind"] == "photo"
    yes(b)
    assert b.call("generate_asset", engine="sd-3.5", prompt="x")["ok"]
    assert assets.credits_text([rec]).count("Made with AI") == 1


def test_speech_in_parts_and_custom_voices(box: Any, tmp_path: Path) -> None:
    text = " ".join(f"This is sentence number {n} of a long script for the narrator." for n in range(20))
    parts = generators.chunks(text)
    assert len(parts) > 3 and all(len(p) <= 350 for p in parts) and all(p.endswith(".") for p in parts) and " ".join(parts) == text
    assert all(len(p) <= 350 for p in generators.chunks("word " * 400))
    b = box()
    d = b.call("generate_speech", text=text)
    assert d["ok"] and d["parts"] == len(parts)
    assert b.code("generate_speech", text="hi", options={"CustomVoiceFile": "C:/v.wav"}) == "NOT_APPROVED"
    consent = tmp_path / "consent.pdf"
    consent.write_text("I agree")
    assert b.call("generate_speech", text="hi", options={"CustomVoiceFile": "C:/v.wav"}, consent_file=str(consent))["ok"]


def test_fetch_media_checks_first(box: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from .test_media import fake_worker

    thumb = tmp_path / "t.png"
    thumb.write_bytes(png())
    got = tmp_path / "v_cfr.mp4"
    got.write_text("video")
    info = {
        "id": "abc",
        "title": "Talk",
        "channel": "Me",
        "channel_id": "UC_me",
        "license": None,
        "webpage_url": "https://www.youtube.com/watch?v=abc",
        "thumbnail_file": str(thumb),
    }
    fake_worker(
        monkeypatch,
        tmp_path,
        {"info": {"ok": True, "result": info}, "fetch": {"ok": True, "result": {"file": str(got), "title": "Talk", "page": info["webpage_url"]}}},
    )
    # The fake worker never runs ffmpeg/ffprobe; a CI machine without them must not fail here (GitHub runners have no ffprobe).
    monkeypatch.setattr("resolve_studio_mcp.mediacheck.program", lambda name: name)
    b = box(enable_network=True, youtube_channels=["UC_me"])
    url = "https://www.youtube.com/watch?v=abc"
    assert b.code("fetch_media", url=url) == "BAD_ARGUMENTS"  # not checked yet
    c = b.envelope("fetch_media", url=url, action="check")
    assert c["ok"] and len(c["_images"]) == 1 and c["result"]["rights"]["license"] == "own"
    d = b.call("fetch_media", url=url)
    assert d["license"]["license"] == "own" and d["license"]["provider_asset_id"] == "abc"
    other = box(enable_network=True)
    other.call("fetch_media", url=url, action="check")
    assert other.code("fetch_media", url=url, license="licensed", rights_confirmed=True) == "LICENSE_BLOCKED"  # no proof file
    proof = tmp_path / "licence.pdf"
    proof.write_text("ok")
    assert other.call("fetch_media", url=url, license="licensed", rights_confirmed=True, proof_file=str(proof))["ok"]
    assert tools_rights_cc()


def tools_rights_cc() -> bool:
    from resolve_studio_mcp.config import Config
    from resolve_studio_mcp.toolsets.ingest import rights_of

    r = rights_of(
        Config(), {"title": "Rain", "channel": "Ann", "license": "Creative Commons Attribution license (reuse allowed)", "webpage_url": "https://y/1"}
    )
    return r["license"] == "cc-by" and r["attribution"] == '"Rain" by Ann (https://y/1), CC BY'


def test_coverr_import_counts_the_download(box: Any, web: FakeWeb, tmp_path: Path) -> None:
    """Coverr's licence: a real download is counted with a PATCH; a preview or a search is not."""
    b = box(enable_network=True)
    b.envelope("asset_search", query="sea", kind="video")
    assert not [s for s in web.seen if s[0] == "PATCH"]
    plan = b.envelope("asset_import", id="coverr:video:S1Yb", project_use="commercial")
    assert plan["ok"] and not [s for s in web.seen if s[0] == "PATCH"]  # the dry run counts nothing
    d = b.call("asset_import", id="coverr:video:S1Yb", project_use="commercial")
    pings = [s for s in web.seen if s[0] == "PATCH"]
    assert [u for _, u, _ in pings] == ["https://api.coverr.co/videos/S1Yb/stats/downloads"] and pings[0][2]["x-api-key"] == "key-coverr"
    assert d["download_counted"] is True and d["verdict"] == "credit"


def test_a_song_without_rights_is_recorded_for_a_private_test_only(box: Any, tmp_path: Path) -> None:
    """0.4.1 Phase 4: a commercial film song the user has but holds no rights to: blocked for commercial use, a review for a private test."""
    song = tmp_path / "film_song.mp3"
    song.write_bytes(b"ID3" + b"0" * 64)
    b = box()
    r = b.call("asset_credits", action="record", file=str(song), license="unlicensed", title="A film song", note="personal test only")
    assert r["recorded"]["commercial_use"] is False and "rights_not_held" in r["recorded"]["restrictions"]
    assert r["verdict_commercial"]["verdict"] == "blocked" and r["verdict_personal"]["verdict"] == "review"
    assert b.code("asset_credits", action="record", file=str(song), license="whatever") == "BAD_ARGUMENTS"
    assert b.code("asset_credits", action="record", file=str(tmp_path / "none.mp3")) == "NOT_FOUND"

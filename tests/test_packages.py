"""Skills, plugin, extension, licences."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from resolve_studio_mcp import knowledge, registry, server

ROOT = Path(__file__).parents[1]
SKILLS = ROOT / "src/resolve_studio_mcp/data/skills"
NAMES = {
    "resolve-studio", "edit-plan", "edit-file", "review-qa", "shortform-vertical", "talking-head-podcast", "longform-youtube", "motion-graphics", "music-video",
    "ads-product", "tutorial-screen", "color-grade", "audio-mix", "captions", "deliver", "ingest-rights",
    "craft-brief-footage", "craft-story-structure", "craft-cutting", "craft-pacing", "craft-coverage-broll", "craft-text-captions",
    "craft-motion-design", "craft-sound-design", "craft-colour", "craft-delivery", "craft-self-critique", "craft-style-imitation",
}  # fmt: skip


def test_all_skills_are_there() -> None:
    assert {p.parent.name for p in SKILLS.glob("*/SKILL.md")} == NAMES


@pytest.mark.parametrize("name", sorted(NAMES))
def test_skill(name: str, specs: dict[str, registry.ToolSpec]) -> None:
    text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) < 500
    head = re.match(r'---\nname: ([a-z-]+)\ndescription: "([^"\n]+)"\n---\n', text)
    assert head and head.group(1) == name and 60 < len(head.group(2)) <= 1024 and "Use " in head.group(2)
    if name not in ("ingest-rights", "resolve-studio"):
        assert "- [ ]" in text
    for tool in re.findall(r"resolve-studio:(\w+)", text):
        assert tool in specs, tool
    for word in re.findall(r"`([a-z]+_[a-z_]+)", text):
        assert word not in specs, f"{word} needs the server name in front"
    for link in re.findall(r"\]\(([^)]+)\)", text):
        assert link.count("/") == 1 and (SKILLS / name / link).is_file(), link
    if "Craft (" in text:
        assert "confirm with the user" in text


def test_tool_options_in_skills_exist(specs: dict[str, registry.ToolSpec]) -> None:
    for p in SKILLS.rglob("*.md"):
        for tool, rest in re.findall(r"`resolve-studio:(\w+)((?: \w+=[^`]*)?)`", p.read_text(encoding="utf-8")):
            params = registry.signature_without_ctx(specs[tool].fn)[0].parameters
            for key, value in re.findall(r"(\w+)=([\w.*'-]+)", rest):
                if key in ("session", "timeline", "dry_run", "confirm_token"):  # every changing tool takes these
                    continue
                assert key in params, (p.parent.name, tool, key)
                options = re.findall(r"'([^']*)'", str(params[key].annotation)) if "Literal" in str(params[key].annotation) else []
                assert not options or value.strip("'") in options or value == "...", (p.parent.name, tool, key, value)


def test_plugin_has_the_same_skills() -> None:
    mine = {f.relative_to(SKILLS).as_posix(): f.read_text(encoding="utf-8") for f in SKILLS.rglob("*.md")}
    copy = ROOT / "plugins/resolve-studio/skills"
    assert {f.relative_to(copy).as_posix(): f.read_text(encoding="utf-8") for f in copy.rglob("*.md")} == mine, "run: python scripts/sync_skills.py"


def test_the_plugin_ships_the_chat_simulator_readme_and_it_is_the_same_text() -> None:
    live = (ROOT / "evals/chatsim/README.md").read_text(encoding="utf-8")
    shipped = (ROOT / "plugins/resolve-studio/CHATSIM_README.md").read_text(encoding="utf-8")
    assert "This is the chat simulator's README" in shipped
    assert live.split("Makes Claude Code behave")[1].strip() == shipped.split("Makes Claude Code behave")[1].strip()


def test_skills_reach_every_ai_app(box: Any) -> None:
    b = box()
    uris = {str(r.uri) for r in asyncio.run(b.server.list_resources())}
    assert {f"resolve-studio://skills/{n}" for n in NAMES} <= uris and "resolve-studio://skills/edit-plan/reference/fields.md" in uris
    got = list(asyncio.run(b.server.read_resource("resolve-studio://skills/deliver")))
    assert "# Delivering" in got[0].content
    assert set(b.call("guide")["skills"]) >= NAMES
    assert "# Edit plans" in b.call("guide", topic="edit-plan")["markdown"]
    assert b.call("guide", topic="skill:captions")["topic"] == "skill:captions" and b.call("guide", topic="captions")["topic"] == "recipe:captions"


def test_example_plan_in_the_skill_is_valid() -> None:
    from resolve_studio_mcp import editplan

    text = (SKILLS / "edit-plan/reference/fields.md").read_text(encoding="utf-8")
    plan = json.loads(re.search(r"```json\n(.*?)```", text, re.S).group(1))
    assert [p.message for p in editplan.validate(plan) if p.level == "error"] == ["There is no file D:/Footage/interview.mov."]
    for part in editplan.schema()["properties"]:
        assert f"| {part} |" in text, part


def test_settings_of_plugin_and_extension() -> None:
    plugin = json.loads((ROOT / "plugins/resolve-studio/.claude-plugin/plugin.json").read_text(encoding="utf-8"))
    mcp = (ROOT / "plugins/resolve-studio/.mcp.json").read_text(encoding="utf-8")
    assert set(re.findall(r"user_config\.(\w+)", mcp)) == set(plugin["userConfig"])
    for m in (plugin["userConfig"], json.loads((ROOT / "mcpb/manifest.json").read_text(encoding="utf-8"))["user_config"]):
        projects, ui = m.get("projects") or m["allowed_projects"], m.get("enable_ui") or m["enable_ui_actions"]
        assert (
            projects["default"] == "MCP_TEST"
            and m["enable_network"]["default"] is False
            and ui["default"] is False
            and m["enable_ui_look"]["default"] is False
        )
        assert all(m[k]["sensitive"] for k in m if k.endswith("_key"))
    source = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "src").rglob("*.py"))
    for env in re.findall(r"RESOLVE_STUDIO_MCP_(\w+)", mcp):
        assert f'"{env}"' in source or env.endswith("_KEY"), env
    assert "CLAUDE_PLUGIN_ROOT" in mcp and "CLAUDE_PLUGIN_DATA" in mcp


def load_launcher() -> Any:
    spec = importlib.util.spec_from_file_location("rs_launch", ROOT / "plugins/resolve-studio/launch.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_launcher(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    launch = load_launcher()
    ran: list[list[str]] = []

    def run(cmd: list[str]) -> None:
        ran.append(cmd)
        if "venv" in cmd:
            exe = tmp_path / "server" / ("Scripts/python.exe" if launch.platform.system() == "Windows" else "bin/python")
            exe.parent.mkdir(parents=True)
            exe.write_text("x")

    monkeypatch.setattr(launch, "run", run)
    monkeypatch.setattr(launch, "registered", lambda: "C:/Python312/python.exe")
    python = launch.prepare(tmp_path, "1")
    assert python.is_file() and any("C:/Python312/python.exe" in c for c in ran[0]) and any("davinci-resolve-studio-mcp" in x for x in ran[1])
    n = len(ran)
    launch.prepare(tmp_path, "1")
    assert len(ran) == n  # installed only once
    launch.prepare(tmp_path, "2")
    assert len(ran) == n + 1  # a new version is installed into the same place
    assert launch.wanted() == server.__version__ and capsys.readouterr().out == ""  # stdout belongs to the server


def test_every_extra_program_is_in_the_licence_list() -> None:
    from resolve_studio_mcp.setup_cli import TOOL_PACKAGES

    text = (ROOT / "LICENSING.md").read_text(encoding="utf-8").lower()
    for p in [*TOOL_PACKAGES, "ffmpeg", "hyperframes", "gsap", "ffmpeg-skill", "mcp", "pillow", "jsonschema"]:
        name = re.split(r"[\[><=]", p)[0]
        assert {"scenedetect": "pyscenedetect"}.get(name, name) in text, name


def test_git_holds_no_blackmagic_or_inventory_files() -> None:
    res = subprocess.run(["git", "log", "--all", "--name-only", "--format="], cwd=ROOT, capture_output=True, text=True)
    if res.returncode:
        pytest.skip("no git history here")
    for f in set(res.stdout.split("\n")):
        assert not f.startswith(".inventory/") and not f.endswith((".dll", ".exe", ".drx", ".drfx", ".setting", ".cube", ".drp")), f
        assert not f.endswith(".pyi") or f == "tests/fixtures/synthetic_stub.pyi", f


def live_run(report: str) -> bool:
    """True only for a report of a real run: it names the Resolve version and has at least one passed test."""
    return bool(re.search(r"^- Resolve: DaVinci Resolve Studio \d", report, re.M) and re.search(r"\| PASS \|", report))


def live_claims(text: str) -> list[str]:
    """Lines that say something was checked on a live Resolve."""
    claim = re.compile(r"\b(checked|tested|verified|works|proven|passed)\b[^.|]*\b(live|real)\b|\blive[- ](verified|tested|checked)\b", re.I)
    denied = re.compile(r"\b(not|never|no|nothing|until|only|before)\b", re.I)
    out = []
    for line in text.splitlines():
        out += [s.strip() for s in re.split(r"(?<=[.!?])\s", line) if claim.search(s) and not denied.search(s)]
        cells = [c.strip().lower() for c in line.strip().strip("|").split("|")] if line.startswith("|") else []
        if cells and cells[-1] in ("yes", "verified", "passed", "pass"):
            out.append(line)
    return [s for s in out if "Checked on a live Resolve" not in s]


def test_live_report_is_honest() -> None:
    """The report says NOT RUN until a person ran the live test, and until then nothing else may claim a live check."""
    report = (ROOT / "docs/LIVE_TEST_REPORT.md").read_text(encoding="utf-8")
    if live_run(report):
        return
    assert "NOT RUN" in "\n".join(report.splitlines()[:4])
    for name in ("README.md", "CHANGELOG.md"):
        assert live_claims((ROOT / name).read_text(encoding="utf-8")) == [], name


def test_a_false_live_claim_is_noticed() -> None:
    for text in ("Tested on a live Resolve.", "Everything is live-verified.", "| Titles | Fusion | yes |"):
        assert live_claims(text), text
    for text in ("It has not been checked on a live Resolve yet.", "| Titles | Fusion | not yet |", "Checked with a stand-in for Resolve."):
        assert not live_claims(text), text
    assert not live_run("# LIVE_TEST_REPORT\n\n**NOT RUN.**") and not live_run("- Resolve: DaVinci Resolve Studio 21.2")
    assert live_run("- Resolve: DaVinci Resolve Studio 21.2.0\n| a | b | PASS | 1 | |")


def test_report_file_is_in_git_and_made_by_the_script() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    import integration_test

    res = subprocess.run(["git", "check-ignore", "-q", "docs/LIVE_TEST_REPORT.md"], cwd=ROOT)
    assert res.returncode != 0  # 0 would mean that git leaves it out
    report = (ROOT / "docs/LIVE_TEST_REPORT.md").read_text(encoding="utf-8")
    assert live_run(report) or report == integration_test.not_run_report()


def test_guide_text_of_a_skill_is_found() -> None:
    assert knowledge.skill_about(knowledge.skills()["deliver"]).startswith("Render finished files")

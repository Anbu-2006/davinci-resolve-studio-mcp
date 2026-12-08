# Publishing (for you to run: the builder AI never pushes or publishes)

The builder AI only commits and tags on this PC. Everything below that sends something to GitHub or elsewhere is yours to run.

## 0.5.0 (local release prepared)

When the final full CI is green and the builder has committed and tagged `v0.5.0` locally:

```powershell
git status                              # must be clean
git log --oneline origin/main..main     # the v0.5.0 work (nothing pushed yet)
git tag -l                              # v0.4.0, v0.4.1, ..., v0.5.0
powershell -NoProfile -File scripts\ci.ps1   # must end with CI GREEN
python scripts\build_mcpb.py            # dist\resolve-studio-mcp-0.5.0.mcpb
python -m resolve_studio_mcp.skillzip   # dist\resolve-studio-editor-skill.zip
npx @anthropic-ai/mcpb validate mcpb/manifest.json
git push origin main
git push origin v0.5.0
gh release create v0.5.0 dist/resolve-studio-mcp-0.5.0.mcpb --title "resolve-studio-mcp 0.5.0" --notes "See CHANGELOG.md, section 0.5.0."
```

Upload `dist\resolve-studio-editor-skill.zip` in claude.ai > Customize > Skills yourself; the builder never uploads it.

## Where things stand (2026-12-06)

- **GitHub `main`** is at `6484005` ("Support extended subtitles and unlicensed assets"): it already has all the code of 0.4.0 and of
  0.4.1 up to its Phase 4. It was pushed from this PC on 2026-12-06 at 14:14 and 14:15 (not by the builder AI).
- **GitHub has no tags** and no release for 0.4.0 or 0.4.1.
- **On this PC:** tag `v0.4.0` (`834c0b4`, inside `main`), and the 0.4.1 closing commit with tag `v0.4.1` (made by the builder AI,
  not pushed).

## 1. Check before you push (in the repo folder)

```powershell
git status                          # must be clean
git fetch origin
git log --oneline origin/main..main # the commits that will go up (the 0.4.1 closing commit)
git tag -l                          # v0.4.0 and v0.4.1
powershell -NoProfile -File scripts\ci.ps1   # must end with CI GREEN
```

## 2. Push 0.4.0 and 0.4.1

```powershell
git push origin main
git push origin v0.4.0 v0.4.1
```

## 3. Check the desktop extension (once, needs Node.js; it downloads the mcpb tool)

Run it INSIDE the repo folder (outside it says "File not found"):

```powershell
npx @anthropic-ai/mcpb validate mcpb/manifest.json
```

## 4. Releases on GitHub (optional, needs the GitHub CLI `gh`, logged in)

The bundles are built on this PC in `dist/` (not in git): `python scripts/build_mcpb.py`.

```powershell
gh release create v0.4.0 dist/resolve-studio-mcp-0.4.0.mcpb --title "resolve-studio-mcp 0.4.0" --notes "See CHANGELOG.md, section 0.4.0."
gh release create v0.4.1 dist/resolve-studio-mcp-0.4.1.mcpb --title "resolve-studio-mcp 0.4.1" --notes "See CHANGELOG.md, section 0.4.1."
```

## Never

- Never upload the rich42 song or any render that contains it (no rights: private tests only).
- Never put Blackmagic files (the API file, documentation, DLLs, projects) into a release.

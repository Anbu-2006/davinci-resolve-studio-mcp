# Publishing (for you to run: the builder AI never pushes or publishes)

The builder AI only commits and tags on this PC. Everything below that sends something to GitHub or elsewhere is yours to run.

## 0.5.0 (merged into local main)

The release is merged into local `main` (merge commit "Merge v0.5.0 release into main", 2026-12-14). Push only `main`; nothing
else needs to go up:

```powershell
git switch main
git status                      # must say: nothing to commit, working tree clean
git push origin main
```

After that push, anyone can connect from the repository link alone: [INSTALL_FOR_AI.md](../INSTALL_FOR_AI.md) installs from the
default branch (`uv tool install --python 3.12 git+https://github.com/Anbu-2006/davinci-resolve-studio-mcp`).

Done 2026-12-14: `main` pushed (`9ddd8f0`); GitHub Actions run 49330387465 green on all 9 OS/Python jobs plus `packages`.

Hand-over (2026-12-14): the old never-pushed tag (`8214501`) and the merged local branch `v0.5.0` were deleted, and the release
tag `v0.5.0` now sits on the hand-over commit in `main`. Optional, yours to run:

```powershell
git push origin --delete refs/heads/v0.5.0   # 1. remove the old branch v0.5.0 on GitHub (fully merged into main)
git push origin refs/tags/v0.5.0             # 2. publish the release tag
```

Deleting the branch loses nothing. Do it first, because a branch and a tag with the same name make `v0.5.0` ambiguous. Pushing `main` does not publish a
release. Before uploading artifacts, build the bundles from the verified release source and validate the extension manifest with
the installed MCPB validator.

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

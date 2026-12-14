# Publishing (for you to run: the builder AI never pushes or publishes)

The builder AI only commits and tags on this PC. Everything below that sends something to GitHub or elsewhere is yours to run.

## 0.5.0 (local release prepared)

Wait for green full CI and the release gates in [PROGRESS.md](../PROGRESS.md). The release work is on the local `v0.5.0` branch,
and GitHub `main` has its own merge history. Do not force-push either branch or tag. After the release gates pass, the owner can
integrate and review the release locally before pushing:

```powershell
git status                                      # start with a clean worktree
git fetch origin
git switch main
git merge --ff-only origin/main                   # stop if local and remote main have diverged
git merge --no-ff --no-commit refs/heads/v0.5.0    # branch, not tag; stop on conflicts
git diff --cached --check
git diff --cached --stat
powershell -NoProfile -File scripts\ci.ps1        # stop unless it ends with CI GREEN
git commit -m "Merge v0.5.0 release into main"
git push origin main
```

Pushing `main` does not publish a release. Before uploading artifacts, confirm that `refs/tags/v0.5.0` points at the exact release
commit and that this commit is included in `main`. An older local candidate already has that tag: do not push it by accident,
and do not move it if it has already been published. Build the bundles from the verified release source, then validate the
extension manifest with the installed MCPB validator before publishing.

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

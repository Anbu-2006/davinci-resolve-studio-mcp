# Changelog
## 0.2.0
- **Plan first.** Every change is a dry run. It gives a plan and a token that works once, for five minutes, for exactly that plan.
- **Named timeline.** A change names its timeline by its handle. Snapshots before each change, with a list of changes and a way back.
- **Edit plans.** `edit_plan` checks a JSON plan, builds it as a new timeline and compares the result. `review` looks at the frames.
- **Media tools.** Speech to text, pauses, filler words, scenes, beats, loudness, faces, proxies, ducking, transparent overlays.
- **Rights.** Downloads only with confirmed rights; stock media with a licence list and credits. The network is off by default.
- **Own material.** Six Fusion titles, six looks, zooms with keyframes.
- **15 skills** for kinds of video, also as MCP resources.
- About 35 tools at the start, the rest with `activate_toolset`.
- Known Resolve problems are attached to answers, or refused until they are accepted.
- Claude desktop extension, Claude Code plugin, setup and `doctor` for six AI apps, optional HTTP on this computer.
- First run on a real Resolve (21.2.0.6). It found three problems, all fixed: every placed clip was one frame short; a title cut
  the clip under it and pushed later clips back; AI apps refused the previews of four tools.
- Only part of the tools was tried. docs/LIVE_TEST_REPORT.md lists what passed and what was not tried.

Changed from 0.1.0
- An empty allow-list now allows no change.
- The free-form Fusion script tool is off unless you turn it on.
- Data moved from the old cache folder to `%LOCALAPPDATA%\resolve-studio-mcp`.
## 0.1.0
First version.

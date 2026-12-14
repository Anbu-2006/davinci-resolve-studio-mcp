# DaVinci Resolve 21.2.1 upgrade audit

## Bottom line

The installed scripting changelog identifies the update as **21.2.1**; the previous live-test baseline was **21.2.0.6**. Three changes matter directly to v0.5.0: the project-library API replaces the database API, generated timeline items no longer support source-offset trims, and timeline imports can explicitly preserve the project's settings. The MCP now handles these paths with backward-compatible fallbacks. This is documentation and offline-test evidence, not live verification of the upgraded application or its exact build number.

## What changed and what the MCP does

| Area | Documented change | v0.5.0 response |
| --- | --- | --- |
| Project libraries | The new stub declares `GetCurrentProjectLibrary`, `GetProjectLibraryList` and `SetCurrentProjectLibrary` and no longer declares the three corresponding database methods. | Keep the existing tool names, arguments and response shape. Use the library API when supported, with legacy calls on older versions. Local and network types map to the existing Disk and PostgreSQL values. Switching still requires confirmation; no dedicated cloud switching was added or exercised. |
| Timeline boundaries | The old offset methods no longer work on generated items such as Fusion compositions, generators and adjustment clips. `SetStart` and `SetEnd` take timeline frames and can overwrite adjacent items when extending. | The edit-plan builder uses `SetEnd` only for the new title it just inserted beyond the prior timeline content, disables linked-item updates, and rereads its duration. The helper retains the legacy offset route on earlier versions. Existing public offset arguments still describe source offsets; no unsafe conversion to timeline frames. |
| Timeline exchange | The new import option defaults to applying settings from the imported timeline. | New-timeline imports and snapshot restore request `setProjectSettings=False` on 21.2.1 and later. Older and unknown version strings retain the old call shape. The AAF import-into-current option set is unchanged. |
| New API reach | Compound decompose, bin rename, nonempty-only media properties, and additional render settings and remote-workstation APIs are documented. | Mark library switching, remote render routing, decomposing, and absolute trim calls as confirmation-required through the generic write path. Rebuild older capability indexes under the new policy. No dedicated decompose, remote routing or bin-rename tools were added; format-by-format render setting support is not established. |
| Behavioral fixes | Selected clips can now include transitions; fades persist across saves; duplicate timeline creation no longer opens a modal; Fusion calls defer during a save transaction. | Keep existing verification and job guards. Do not treat these fixes as evidence that every existing workflow or historical crash workaround is proven on this build. |

## Application features are not scripting guarantees

Blackmagic's release notes also list an audio-keyframe menu action, Super Scale smart bins and filters, up to 2,048 audio bus channels, Panasonic RW2 color support, higher-order ambisonics, and vertical Dolby Vision IMF timelines. They mention deeper AI Assistant MCP integrations, including skills. These are application release claims, not evidence of matching callable methods in the installed Scripting API or of new features in this third-party MCP. The 21.2 notes establish the prior release context; they are not used as evidence that a method is new in 21.2.1.

## Verification and release gates

- Offline: simulate both project-library API generations, assert a switch is gated, exercise timeline exchange and rollback, and verify the edit-plan title duration on both trim paths. These tests use a fake Resolve; they cannot prove native truncation, read-back, DRT import behavior, or real project-library behavior.
- Live later: after the dev MCP reconnects, use generated media in the isolated scratch project to verify connection, timeline import settings read-back, and title duration and surrounding clips. Do not switch or enumerate personal or cloud libraries to prove the new route.
- Full CI remains deferred to the final v0.5.0 checkpoint at the user's request. Rebuild and recheck the archive after shipped-source changes; the earlier archive and paid smoke are not evidence for these changes.

## Sources and scope

1. Blackmagic Design, [DaVinci Resolve Studio 21.2.1 release notes](https://www.blackmagicdesign.com/support/content/readme/26c0f3fee6c042a09b025c5d14accb01) and [official download catalog](https://www.blackmagicdesign.com/api/support/us/downloads.json), checked 2026-12-10. Primary sources for application changes.
2. Blackmagic Design, [DaVinci Resolve Studio 21.2 release notes](https://www.blackmagicdesign.com/support/content/readme/630fd2cb208a46df9493de661a76628a), checked 2026-12-10. Previous release context.
3. Installed `Support/Developer/Scripting/CHANGELOG.md`, 21.2.1 and 21.2 sections, and `DaVinciResolveScript.pyi`, checked 2026-12-10. Primary sources for API contracts. Vendor files were read locally; none were copied into the repo.
4. Repository implementation: `toolsets/core.py`, `toolsets/common.py`, `toolsets/edit.py`, `toolsets/workflow.py`, `editplan.py`, and `indexer.py` under `src/resolve_studio_mcp/`. `docs/API_COVERAGE.md` is generated from the installed declarations; it is not live proof.

The audit was limited to release notes, scripting declarations and repository code/tests. No binaries, memory, licensing, activation, account ownership, settings, project state or footage were inspected or changed. The separate creative-coverage report was not changed.

# Phase 8 and Phase 9 live check, 2026-12-08

Resolve Studio 21.2.0.6 was started on the person's instruction. The project `Untitled Project` was checked first (0 media clips,
0 timelines) before `MCP_TEST` was opened. The `RSMCP rich42 look` timeline was not opened for editing, changed or rendered.

## Test material

Generated media only: `RSMCP_walkthrough_A.mp4`, `RSMCP_vertical_hlg_A.mov`, and a 30 fps `RSMCP_30fps.mp4` made from the first with
ffmpeg. They were imported into `Master/RSMCP_phase8_live`; the original `MCP_TEST` bins and the rich42 footage were not changed.

Two scratch timelines were made:

- `RSMCP_phase8_live` — three clips (239 frames; mixed 29.97/30 fps). This exposed a real API refusal for a split of a 29.97 fps clip
  in a 30 fps timeline (`NOT_SUPPORTED_IN_THIS_VERSION`). That refusal is correct; the same route passed on the next timeline.
- `RSMCP_phase8_30` — two 30 fps clips (180 frames), used for the live card checks.

## Results

| Check | Result | Evidence |
|---|---|---|
| `perform_read` for every card | **PASS** | 173/173, 0 errors; 149 `chat_ok`, 24 at the PC |
| `routes feature=edit.blade` | **PASS** | card + two routes returned |
| `capabilities query='Blade (split)' kinds=feature` | **PASS** | `feature_card.id = edit.blade` |
| `guide topic='Blade (split)'` | **PASS** | `feature_card.id = edit.blade` |
| `perform_write feature=edit.blade` | **PASS** | API route; split at frame 45; 2 clips became 3; `verify=verified` |
| `perform_write feature=edit.gaps` | **PASS** | API route; `closed=true`; `verify=verified` |
| `perform_write feature=edit.ripple` | **PASS** | API route; 180 -> 135 frames; linked picture and sound moved; `verify=verified` |
| `perform_write feature=edit.markers` | **CORRECT HAND-OFF** | API/marker operation has no executor; `done=false`, `needs_person=true` |
| `acquire_find`, `acquire_status` | **PASS** | catalog and ledger answered live; no download or install |
| Fusion node probes | **ADDED / READ BACK** | LayerMuxer, Tracker, PlanarTracker, CameraTracker, OpticalFlow, SphericalCamera3D, DeepToImage, KD_BoundingBox; not counted as a full feature pass because no frame proof was made |
| `clone_media` on a generated temp folder | **REFUSED BY RESOLVE** | `StartCloneMedia` returned False; `GetCloneStatus` then reported the stale `Complete`, and no target files appeared. The tool correctly reported `CALL_FAILED`; this needs a real mounted card or a different source root |
| `sync_clips action=create_multicam` | **CREATED** | `RSMCP_phase8_multicam`, Type `Multicam`, 6.0 s, 30 fps, read back from the media pool. It is not counted as the `media.sync` card pass because that card means audio-to-picture sync; `edit.multicam` also still needs switching and flattening |
| After `/mcp reconnect` | **PASS** | the live chat server returned `perform_read` for `edit.blade` (api route) and `routes feature=edit.ripple` with 173 cards and 40 acceptance gaps |

## Still open

- The 40 cards in `docs/CARD_REPORT.md` still need one verified route or a checked hand-off; adding a node or reading a plan is not
  claimed as a picture/result pass.
- The real pinned external catalog item, live `acquire_fetch` / install / uninstall, the EICAR test and the admin/UAC helper need the
  person's decisions and approvals. See `docs/USER_TODO.md`.
- The chat-simulator walk of all cards was not run: it spends Claude usage and needs a fresh chat session.
- No UI keys, mouse movement, foreground activation, focus steal or capture was used. All changes went through MCP tools.

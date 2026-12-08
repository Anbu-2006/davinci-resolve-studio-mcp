# Phase 10 live check, 2026-12-08

Resolve Studio 21.2.0.6 was open on MCP_TEST. The approved packages were installed into the development environment with exact
versions and hashes (`requirements-ui.lock`):

- pywinauto 0.6.9, comtypes 1.5.0, pywin32 312, six 1.17.0
- winrt-runtime 4.2.1 and the Windows OCR projections 10.0.28000.2957
- mido 1.3.3 and python-rtmidi 1.5.8

Imports succeeded. Windows OCR supports en-GB and en-US. MIDI has no input device and only the Microsoft GS Wavetable Synth output,
so there is no built-in loopback; the MIDI route is not built.

## Read-only checks

| Check | Result | Evidence |
|---|---|---|
| UIA tree | **PASS** | 198 named parts read from Resolve's own main window; no action was invoked |
| UIA find | **PASS** | `Color` found as MenuItem and ListItem parts with their rectangles |
| OCR viewer panel | **PASS** | text returned from the background picture (`RSMCP_phase8_30`, page text); no cloud use |
| OCR languages | **PASS** | `en-GB`, `en-US` |
| foreground during reads | **UNCHANGED** | foreground handle stayed the same during the read-only tree/OCR calls |
| cursor and user input during reads | **UNCHANGED** | after making DPI awareness consistent before measuring, the tree read reported `focus_changed=false`, `cursor_changed=false`, `user_input_during_read=false`; an earlier cursor delta was a measurement artefact, now fixed |

## Action check — deliberately not enabled

A live UIA `Invoke` on the page `Color` ListItem was tried once. The page stayed on Edit, but the foreground window changed to
Resolve. The last-input tick also changed, so the change cannot be attributed to the action with certainty. A menu `Invoke` had
previously changed the foreground too.

A controlled PostMessage click at the viewer centre was also tried: `focus_taken=false`, `cursor_changed=false`,
`user_input_during_action=false`, and the playhead did not change. The message did not visibly change the UI.

A second controlled probe targeted the named **DIM** checkbox while the PC had been idle for 74 seconds:

| Route | Result |
|---|---|
| UIA toggle | DIM changed 0 → 1, but the foreground window changed to Resolve while the last-input tick stayed unchanged. The toggle was reverted to 0. This route is **not enabled**. |
| PostMessage click | DIM changed 0 → 1 → 0 on two clicks; `focus_taken=false`, `cursor_changed=false`, `user_input_during_action=false`, and the result was `verified` each time. |

Therefore:

- `ui_read` (tree, find, OCR, languages) is enabled by a read setting and is live-proven.
- Named-control **PostMessage click** is enabled by the same setting; every click still asks the person. A click without a target is
  refused unless the internal proven flag is on.
- `invoke`, `toggle` and `value` remain locked behind `RESOLVE_STUDIO_MCP_BACKGROUND_UI_PROVEN=1`, which is not exposed in the
  extension; UIA toggle stole focus in the controlled probe. Background key/text messages are refused too.
- MenuBar/MenuItem controls are refused because opening menus can take focus.
- A focus change without user input locks background actions for the rest of the session.
- The UIA probe left Resolve in the foreground; it was not forced back because `SetForegroundWindow` is forbidden. The person can
  click back by hand.

No project edit was made by these probes. The only project side effect was the server's automatic `.drp` backup before the one
probe; the page was already Edit and stayed Edit.

## Still open

- A controlled focus and effect probe (person idle, last-input unchanged) for a named UIA control. The coordinate PostMessage
  click kept focus but did nothing observable, so it cannot be called a working action route yet.
- Foreground burst is not built; it is the only route allowed to use SendInput and needs a separate per-session approval.
- MIDI needs a loopback (for example loopMIDI) before the Mackie route can be built and calibrated.
- The extension's installed server environment still needs its Phase 13 UI extras; this development `.venv` has them now.

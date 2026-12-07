# Probes for v0.5.0 (build step 0.3)

Numbers and facts only (no Blackmagic text copied). "pending" = not run yet, with what it waits for. Resolve Studio 21.2.0.6,
Windows 11 Home build 26300. Updated as probes run.

| Probe | Result | Background? | Next step |
|---|---|---|---|
| PC: edition, RAM, disk, GPU | Windows 11 Home; 15.7 GB RAM (4.8 GB free while working); 77 GB free on C:; RTX 3050 Laptop 4 GB, driver 621.24, CUDA 13.5 driver | yes | VRAM 4 GB sets the model sizes (Phase 5, W.3 compute ladder) |
| Windows Sandbox / child session | not available: Home edition | - | 10.5 child-session mode stays off (skipped because Home) |
| Defender scan of a user folder without admin | `MpCmdRun.exe -Scan -ScanType 3 -File <folder> -DisableRemediation` works, exit 0 "no threats", 0.2 s | yes | used by W.4 quarantine and Phase 9 |
| Windows MIDI loopback | Windows MIDI Services (`midisrv`) is installed, stopped | yes | Phase 10: use its loopback endpoints; no loopMIDI card needed if they work |
| SDK mcp 2.x (scratch environments) | mcp 2.3.0 installs on Python 3.10, 3.12 and 3.13 (Requires-Python >=3.10, MIT). `mcp.server.MCPServer` and `mcp.types.InputRequiredResult` exist; `mcp.server.fastmcp` is gone. New dependencies: mcp-types, httpx2, opentelemetry-api, pyjwt | yes | Phase 2.1 migration; whether a 2.x server answers the Claude desktop app needs the user (USER_TODO) |
| Client limits a-g (desktop chat, linked cloud chat) | pending: the user runs them (USER_TODO) with the setting enable_diag_tools on; tools: slow_echo (up to 300 s) and diag_payload (text, 1-4 pictures, resource link, embedded resource) | - | until measured, R35's numbers apply |
| .pyi / CHANGELOG changes since 0.4.1 | pending: Resolve has not been updated since 0.4.1 (still 21.2.0.6); the 0.4.1 list stands (docs/API_CHANGES_21x.md) | yes | re-check after a Resolve update |
| Keyframe family in dir() vs .pyi | pending: needs Resolve open | - | USER_TODO: open Resolve |
| 5 ResolveFX: AddEffect, GetInfo, GetFusionComp, SetInput in a frame | pending: needs Resolve open (0.4.1 found GetFusionComp on an OFX effect opens floating windows: only Fusion effects are asked) | - | |
| Fusion ActionManager dump | pending: needs Resolve open | - | |
| Tracker / CameraTracker button inputs | pending: needs Resolve open (PlanarTracker done in 0.4.1) | - | |
| Paint stroke / PolylineMask / MagicMask .setting test | pending: the user draws one stroke (USER_TODO) | - | |
| UIA tree per page; Invoke with another app in front | pending: needs Resolve open | - | |
| Window capture (WGC, PrintWindow) | pending: PrintWindow can run with pywin32 (present); Windows.Graphics.Capture needs a package (windows-capture or winsdk): dependency card first | - | card in Phase 4 |
| Posted input a-f | pending: needs Resolve open | - | |
| Virtual display driver | pending: driver = hard STOP, card in Phase 10 (the user's choice) | - | |
| Presets export; Fairlight limiter preset | pending: needs Resolve open; the preset is built by the user (USER_TODO) | - | |
| Resolve restart timing and API answers while starting/closing | pending: needs Resolve | - | |
| Effect lists, third-party OFX/VST3, ValidateDCTL/EncryptDCTL signatures, RefreshLUTList | pending: needs Resolve | - | |
| Template pickup in Templates\Edit\Titles\MCP | pending: needs Resolve | - | |
| Fusion PathMap (Fuses:, Scripts:, Templates:) | pending: needs Resolve | - | |
| Native Blackmagic MCP list_extras_packages (list only) | pending: needs Resolve | - | |

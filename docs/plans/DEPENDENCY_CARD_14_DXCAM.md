# Dependency card (R30) for the pro upgrade M2: dxcam (viewport capture)

**Asked for by the owner** (the pro upgrade spec names `dxcam` and `dxcam[winrt]`; "you have permission for ... installing"). It is an
**optional extra**: the server runs without it, and only `vision_capture_viewport` needs it (that tool is also behind
`RESOLVE_STUDIO_MCP_ENABLE_UI_LOOK`). Without it the tool answers DEPENDENCY_MISSING with the install line.

| Package | Version | Licence + class | Why | Without it |
|---|---|---|---|---|
| dxcam (PyPI), extra `winrt` | 0.3.0 | MIT, commercial_ok (PyPI metadata) | DXGI Desktop Duplication, with Windows Graphics Capture as the second engine, for Resolve's GPU-drawn window (GDI BitBlt/PrintWindow give black frames) | `vision_capture_viewport` is not available; `screen_now` (PrintWindow) and `export_frame` stay |
| numpy, comtypes, winrt-* (pulled in by dxcam) | as dxcam requires | BSD-3 / MIT | dxcam's frame buffers and Windows bindings | - |

Install: `pip install "resolve-studio-mcp[capture]"` (Windows only; the extra is empty elsewhere). Remove: `pip uninstall dxcam`.
No admin, no driver, no restart. What it may capture is limited in code (`screencap.py`): only Resolve's own window, only while it
is already the front window and nothing covers it, on the main monitor (R17/R18).

Not added: OpenCV. Legal range, black frames, SSIM, motion and the title boxes are measured with Pillow and ffmpeg, which the
server already uses.

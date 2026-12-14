# Dependency cards (R30) for Phase 10: background hands

**Installed on this development PC on 2026-12-08 after the person's explicit approval**, from `requirements-ui.lock` with
`uv pip install --require-hashes`: A, B and C (C because Windows has no MIDI loopback). The extension's own server environment
still gets these only in the Phase 13 package build. Licences were checked before the install. No admin or driver install took
place. The live checks are in `docs/LIVE_PHASE10.md`.

Metadata was read from PyPI on 2026-12-08. Licences marked "confirm" have no licence field in the package metadata; the project
page must be checked at install time. Sizes are the Windows/Python 3.12 wheel sizes and are approximate once unpacked.

## A. Background UI Automation — recommended core

Without this, the only UI route remains the existing foreground keys/mouse route. A true background UI tree and named-control
actions cannot be built honestly with the standard library alone.

| Package | Version | Licence + class | Wheel | Why | Without it |
|---|---|---|---|---|---|
| pywinauto | 0.6.9 | BSD-3-Clause, commercial_ok (confirmed in metadata) | 0.4 MB | UI Automation tree: names, rectangles and Invoke/Value/Toggle patterns | no named-control background route |
| comtypes | 1.5.0 | MIT, commercial_ok (confirm on project page) | 0.3 MB | pywinauto's UIA COM bridge on Windows | pywinauto cannot use UIA |
| pywin32 | 312 | PSF-2.0, commercial_ok (confirmed in metadata) | 6.9 MB | Windows handles, process ids and messages used by the bridge | no native Windows access |

**Total: about 8 MB download, about 25 MB disk. No GPU, no administrator, no restart of Windows.** A Resolve restart is not needed
for the package itself; the server is restarted through `/mcp reconnect`.

## B. OCR of panel crops — optional, useful for unnamed controls

| Package | Version | Licence + class | Wheel | Why |
|---|---|---|---|---|
| winrt-runtime | 4.2.1 | MIT, commercial_ok (confirm) | 0.25 MB | Windows Runtime Python projection |
| winrt-Windows.Media.Ocr | 10.0.28000.2957 | MIT, commercial_ok (confirm) | 9 KB | built-in Windows OCR engine; no cloud, no footage leaves the PC |
| winrt-Windows.Graphics.Imaging | 10.0.28000.2957 | MIT, commercial_ok (confirm) | 22 KB | pixels → OCR bitmap |
| winrt-Windows.Storage.Streams | 10.0.28000.2957 | MIT, commercial_ok (confirm) | 19 KB | OCR bitmap stream |
| winrt-Windows.Foundation | 10.0.28000.2957 | MIT, commercial_ok (confirm) | 18 KB | base WinRT types |
| winrt-Windows.Foundation.Collections | 10.0.28000.2957 | MIT, commercial_ok (confirm) | 11 KB | WinRT collection types |
| winrt-Windows.Globalization | 10.0.28000.2957 | MIT, commercial_ok (confirm) | 21 KB | OCR language matching |

**Total: under 1 MB of packages plus small dependencies; no GPU, no admin.** Without it, OCR values remain unavailable; the AI
can still look at a picture and read named controls through UIA.

## C. MIDI Mackie control — optional

| Package | Version | Licence + class | Wheel | Why |
|---|---|---|---|---|
| mido | 1.3.3 | MIT, commercial_ok | 55 KB | MIDI messages and ports |
| python-rtmidi | 1.5.8 | MIT, commercial_ok | 0.13 MB | Windows MIDI backend; RtMidi itself is modified MIT |

**Total: under 0.2 MB; no GPU, no admin.** Only installed if Windows has no usable MIDI loopback and you decide the Mackie route
is needed. The fallback without MIDI is API/keys for transport and faders only where the API exposes them.

## Not in these cards

- Virtual display driver: a separate card and an administrator install; not requested here.
- Windows Sandbox: not available on Windows 11 Home.
- OpenCV: not needed for Phase 10; Pillow is already installed for template matching.
- Blackmagic binaries, memory reads, DLL injection and hooks: forbidden (R12/R19).

## What I will do after your answer

1. Add only the approved packages to `data/catalog/packages.json` with pinned Windows 3.12 wheels and SHA-256 hashes.
2. Install through `packages action=install` with quarantine, Defender scan and your approval.
3. Build `ui_read` / `ui_act_write` with background-only defaults, audit every action, and keep the existing foreground route
   behind its current explicit setting.
4. Test with a fake window and the real Resolve window; no cursor movement and no focus steal.

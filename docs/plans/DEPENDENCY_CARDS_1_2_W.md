# Dependency cards (R30) for Phases 1, 2 and W

Nothing below is installed yet. Each needs your OK first (one OK can cover a list). Sizes marked "about" are estimates: the
install step measures them (and shows them again) before anything is downloaded. Licence class as in R27.

Already on this PC and used as they are (no install): Python 3.10/3.12/3.13 (uv), Node.js 24, ffmpeg/ffprobe 9.0.2 (winget,
gyan.dev full build), Claude Code 2.1.337, pywin32 312 (in the repo venv), SQLite (part of Python), Windows Defender, nvidia-smi
(driver 621.24, RTX 3050 Laptop, 4 GB VRAM), 79 GB free on C:.

## Phase 1

| Name | Version | Licence + class | Download / disk | GPU | Why | Without it |
|---|---|---|---|---|---|---|
| PyYAML | 6.x | MIT, commercial_ok | about 0.2 MB / 1 MB | none | briefs (evals/briefs/*.yaml), test media manifests, later recipe manifests and policy.yaml (W) | write them as JSON instead (harder for you to read and edit) |
| ffmpeg / ffprobe (already installed) | 9.0.2 full build | GPL-3.0, copyleft (used as a separate program, never bundled; your outputs are not affected) | 0 (present) | none | the test media factory makes every test clip with ffmpeg recipes | no test media: nothing in Phase 1 works |
| Windows voices (SAPI: Microsoft David, Zira; already installed) | Windows 11 | part of Windows, class unknown: used only for local test clips that are never shipped | 0 (present) | none | the English speech clip with a known transcript | a speech clip needs another TTS (e.g. Piper, MIT, about 60 MB with one voice; voice licences vary) |
| Claude Code CLI (already installed), headless `claude -p` | 2.1.337 | Anthropic terms | 0 | none | eval harness and chat simulator runs | no evals; COST: every run spends your Claude usage; I stop early if a run costs too much |

## Phase 2

| Name | Version | Licence + class | Download / disk | GPU | Why | Without it |
|---|---|---|---|---|---|---|
| mcp (Python SDK) 2.x | >=2,<3 | MIT, commercial_ok | about 1-2 MB (most dependencies are already there) | none | the 2026-07-28 protocol; only if the Phase 0 probe shows it works on Python 3.10 and with the desktop app | stay on mcp 1.30 for this release, with a dated reason in docs/adr/0001-mcp-sdk.md |
| MCP Inspector CLI (npx @modelcontextprotocol/inspector) | latest 0.x, pinned in CI | MIT, commercial_ok | about 50 MB in the npx cache | none | tools/list --strict and smoke calls on the real stdio entry point | no independent schema check of the tool list |
| MCP conformance suite (official; exact package name to confirm on modelcontextprotocol.io) | pinned | believed MIT/Apache-2.0, to check | about 20-50 MB | none | protocol conformance against the test-only HTTP mode | only our own protocol tests |
| pip-audit | 2.x | Apache-2.0, commercial_ok | about 10 MB with its dependencies | none | supply-chain check in CI (reads the public advisory database: network when it runs) | no known-vulnerability check of dependencies |
| pytest-timeout (dev only) | 2.x | MIT, commercial_ok | about 0.1 MB | none | hung-call tests fail fast instead of hanging the suite | hangs are caught only by the whole run's time |
| OpenTelemetry extra `[otel]` | optional | Apache-2.0, commercial_ok | about 5 MB | none | spans and metrics, only when an OTLP endpoint is set | nothing lost: off by default; NOT installed unless you ask |

## Phase W

| Name | Version | Licence + class | Download / disk | GPU | Why | Without it |
|---|---|---|---|---|---|---|
| nvidia-ml-py (NVML) | 12.x / 13.x | BSD-3-Clause, commercial_ok | about 0.05 MB | reads only | free VRAM before a GPU job starts (the admission check that prevents the 0.4.1 "killed for low memory") | read nvidia-smi output instead (slower, more fragile) |
| pywin32 (already in the repo venv) | 312 | PSF-2.0, commercial_ok | 0 (becomes a core dependency on Windows) | none | named pipe to the job worker, Job Objects, keep-awake | ctypes calls instead (more code to maintain) |
| winrt-runtime + winrt-Windows.Security.Credentials.UI | 2.x / 3.x | MIT, commercial_ok | about 2-3 MB | none | Windows Hello check for class-5 actions at the PC | the PC approval window only for class 5 (no fingerprint/PIN check) |
| ntfy.sh or the Telegram Bot API (no package: plain HTTPS) | - | service terms; ntfy server Apache-2.0/GPL-2.0 | 0 | none | the one-time approval code reaches your phone | approvals only at the PC or in the chat panel. PRIVACY: the 6-digit code and a one-line action description go to that service; an ntfy topic is readable by anyone who knows its name unless you use an access token |
| Pinned Python for the managed environments (uv) | 3.12.x | PSF-2.0, commercial_ok | about 30 MB / 100 MB | none | envs\<env>@<lockhash> made the same way on every PC | the environments depend on whatever Python is installed |
| First catalog entries (installed later through `packages`, each with its own OK and size check): | | | | | | |
| - faster-whisper | 1.2.1 | MIT, commercial_ok | about 1 MB (+ ctranslate2 about 40 MB, MIT) | optional | the `transcribe` recipe | no local transcripts |
| - NVIDIA cuBLAS 12 + cuDNN 9 (pip wheels nvidia-cublas-cu12, nvidia-cudnn-cu12) | 12.x / 9.x | NVIDIA proprietary licence: class unknown until I read the terms; you decide | about 1.2 GB / 2-3 GB | uses the GPU | transcription on the RTX 3050 (several times faster than the processor) | transcription on the processor only (slow, about 4 GB RAM for large-v3) |
| - Systran/faster-whisper-large-v3 model | pinned commit | MIT, commercial_ok | about 3.1 GB / 3.1 GB (a copy from 0.4.1 is already in your Hugging Face cache; the install can verify and reuse it) | int8_float16 about 2 GB VRAM: fits 4 GB; float16 about 3.1 GB: tight | the large-v3 step of the compute ladder | medium model or the processor (lower quality; Tamil never drops a size without asking you) |

Not new: Windows Defender (MpCmdRun), SQLite, Windows Job Objects and SetThreadExecutionState (part of Windows).

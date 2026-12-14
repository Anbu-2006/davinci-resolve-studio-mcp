# Licences
This project is MIT. It contains no files from Blackmagic Design. `LICENSE` and `NOTICE` have the full texts.

## Installed with the server
| Part | Licence | How it is used |
|---|---|---|
| mcp (Python SDK) | MIT | library |
| Pillow | MIT-CMU | library, makes pictures smaller |
| jsonschema | MIT | library, checks edit plans |
| PyYAML | MIT | reads the edit file and playbooks |
| pywinauto | BSD-3-Clause | Phase 10 background UI Automation bridge |
| comtypes | MIT | pywinauto's Windows COM bridge |
| pywin32 | PSF-2.0 | Windows process and message access |
| six | MIT | pywinauto helper |
| winrt-runtime and the Windows WinRT projections | MIT | Phase 10 Windows OCR |
| mido, python-rtmidi | MIT (RtMidi modified MIT) | optional Phase 10 MIDI route |

## Only if you install them yourself
They are started as separate programs. Nothing of them is copied into this project.

| Part | Licence | What for |
|---|---|---|
| FFmpeg | LGPL or GPL, depends on the build | checks, proxies, ducking. H.264 and AAC may need patent licences for commercial use |
| faster-whisper | MIT | speech to text. The Whisper models (OpenAI) are MIT and are downloaded only if the network is on |
| PyAV (av) | BSD-3-Clause | reads sound for speech to text |
| PySceneDetect | BSD-3-Clause | scene changes |
| librosa | ISC | beats |
| MediaPipe | Apache-2.0 | faces |
| yt-dlp | Unlicense | downloads you have the rights for |
| The model bge-small-en-v1.5 (BAAI; ONNX version by Xenova), onnxruntime (MIT), tokenizers (Apache-2.0) | MIT | search by meaning, optional, downloaded by the setup |
| ffmpeg-skill (kajisho5) | MIT | silence and loudness, optional |
| HyperFrames (HeyGen) | Apache-2.0 | transparent motion graphics |
| Blender | GPL-3.0 | 3D graphics, optional, started as its own program. Graphics you make with it are yours |
| Manim | MIT | animations, optional, started as its own program |
| GSAP | its own free licence, see gsap.com | loaded by the ready-made overlay styles |

## Only for developers
| Part | Licence | What for |
|---|---|---|
| pytest, ruff | MIT | tests |
| anthropic (Python SDK) | MIT | the eval with a real model, off by default |
| Big Buck Bunny, (c) Blender Foundation | CC-BY 3.0 | a ten-second clip that the live test downloads with `--network`. It is not part of this project |

## Ideas
The questions for choosing short clips follow claude-shorts (AgriciDaniel, MIT), in our own words. The list of known Resolve problems
also sums up what samuelgursky/davinci-resolve-mcp (MIT) documents. The idea of a Fusion node graph as plain data (`fusion_build`) comes
from axcel-blade/DaVinci-Resolve-MCP (MIT), samuelgursky/davinci-resolve-mcp (MIT) and legionsound/open-fusion-mcp (MIT). The easing
curves follow the CSS cubic-bezier definition. No code or file of any of these projects is included.

## Media
`asset_import`, `fetch_media`, `stock`, `install_font`, `install_lut`, `install_fusion_template`, `generate_asset` and `generate_speech`
write every file to the ledger (`media/ledger.json`) with its source and licence. `asset_credits action=deliver` writes `CREDITS.txt` and a
licence report. You are responsible for the rights to what you use. Pexels, Pixabay, Freesound, Coverr and Unsplash have their own terms;
Coverr's licence of 4 Nov 2026 allows its API clips in video editors (with a credit for free keys, never for AI training); each real download is counted as its licence asks. Fonts from Google Fonts keep their own licence (OFL,
Apache or UFL), saved next to them. AI models are never shipped: `generate_asset` only starts models you installed, and refuses those whose
licence forbids the use (FLUX.1 dev, MusicGen weights and lessac Piper voices for paid work; HunyuanVideo in the EU, UK and South Korea).

## Not used on purpose
Remotion, MotionClone, mattypark/Motion-graphics-skill and clips from ghost-editor: their licences do not fit or are not clear.

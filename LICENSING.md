# Licences
This project is MIT. It contains no files from Blackmagic Design. `LICENSE` and `NOTICE` have the full texts.

## Installed with the server
| Part | Licence | How it is used |
|---|---|---|
| mcp (Python SDK) | MIT | library |
| Pillow | MIT-CMU | library, makes pictures smaller |
| jsonschema | MIT | library, checks edit plans |

## Only if you install them yourself
They are started as separate programs. Nothing of them is copied into this project.

| Part | Licence | What for |
|---|---|---|
| FFmpeg | LGPL or GPL, depends on the build | checks, proxies, ducking |
| faster-whisper | MIT | speech to text (the speech models have their own licences) |
| PyAV (av) | BSD-3-Clause | reads sound for speech to text |
| PySceneDetect | BSD-3-Clause | scene changes |
| librosa | ISC | beats |
| MediaPipe | Apache-2.0 | faces |
| yt-dlp | Unlicense | downloads you have the rights for |
| The model bge-small-en-v1.5 (BAAI; ONNX version by Xenova), onnxruntime (MIT), tokenizers (Apache-2.0) | MIT | search by meaning, optional, downloaded by the setup |
| ffmpeg-skill (kajisho5) | MIT | silence and loudness, optional |
| HyperFrames (HeyGen) | Apache-2.0 | transparent motion graphics |
| Blender | GPL | 3D graphics, optional, started as its own program |
| Manim | MIT | animations, optional, started as its own program |
| GSAP | its own free licence, see gsap.com | loaded by the ready-made overlay styles |

## Ideas
The questions for choosing short clips follow claude-shorts (AgriciDaniel, MIT), in our own words. The list of known Resolve problems
also sums up what samuelgursky/davinci-resolve-mcp (MIT) documents. No code of either project is included.

## Media
`fetch_media` and `stock` write every file to `ledger.json` with its source and licence. `stock action=credits` writes `CREDITS.txt`.
You are responsible for the rights to what you use. Pexels, Pixabay and Freesound have their own terms.

## Not used on purpose
Remotion, MotionClone, mattypark/Motion-graphics-skill and clips from ghost-editor: their licences do not fit or are not clear.

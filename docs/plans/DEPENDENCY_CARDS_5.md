# Dependency cards (R30) for Phase 5: understanding footage

Nothing below is installed. Everything goes through the package manager (`packages`, W.4): pinned versions and hashes, an
allow-listed host, a licence class, quarantine and a Defender scan, and your click in the approval window for each install.
Licences are as stated on the projects' pages as far as I know them; **each is confirmed on the model card at install time**
(R27): if a card says otherwise, that entry is dropped and you are told. Sizes are "about": the plan step measures them first.

This PC: RTX 3050 Laptop, **4 GB graphics memory**, 79 GB free on C:. That rules out 8-9B vision-language models on the GPU.

Already built WITHOUT any new package (works today, ffmpeg only): `understand_footage` (facts, rotation, HDR, shots with
timecodes, black / frozen / silent parts, loudness, exposure, sharpness, keyframes, contact sheets, shot records, scenes, cache by
file hash), the licence avoid-list CI check. Transcripts come from `transcribe` (faster-whisper, already pre-approved: W.4 catalog).

## A. Core set (recommended): about 4.6 GB download, 6 GB disk

| Name | Licence + class | Download / disk | GPU | Why | Without it |
|---|---|---|---|---|---|
| PyTorch (CUDA 12 wheel) + torchvision | BSD-3-Clause, commercial_ok | about 2.6 GB / 4 GB | yes | runs every model below | no model-based understanding at all |
| transformers + accelerate + safetensors | Apache-2.0, commercial_ok | about 15 MB | - | loads the models | - |
| Florence-2-large (microsoft) | MIT, commercial_ok | about 1.5 GB | about 2.5 GB VRAM (fp16) | keyframe captions, on-screen text (OCR), objects with boxes | caption_short, ocr, entities stay empty |
| SigLIP base patch16-224 (google) | Apache-2.0, commercial_ok | about 0.4 GB | about 1 GB | `find_moments` by meaning ("the shot where the KITCHEN sign appears") | find_moments matches transcript words only |
| all-MiniLM-L6-v2 sentence embeddings | Apache-2.0, commercial_ok | about 90 MB | CPU is fine | transcript search by meaning | word match only |
| PySceneDetect + opencv-python-headless | BSD-3-Clause / Apache-2.0, commercial_ok | about 45 MB | - | a second opinion on cuts, gradual transitions | ffmpeg's scene score only (works now) |
| silero-vad | MIT, commercial_ok | about 2 MB | CPU | clean speech regions, pauses | ffmpeg silencedetect (works now) |
| beat_this (CPJKU) | MIT code; checkpoint licence to confirm | about 80 MB | small | music beats and downbeats | beats stay empty (the 0.4 librosa route needs librosa: ISC, about 30 MB, a fallback card) |

## B. Optional (only if you want them)

| Name | Licence + class | Download / disk | GPU | Why | Note |
|---|---|---|---|---|---|
| Qwen3-VL-2B-Instruct | Apache-2.0, commercial_ok | about 4.5 GB (bf16) or about 1.6 GB (GGUF Q4 via llama.cpp, MIT) | about 2-3 GB at Q4 | caption_action: what HAPPENS in a shot | the 8B size of the prompt does not fit 4 GB; MiniCPM-V 4.5 has its own model licence (conditions for commercial use): not recommended |
| WhisperX word alignment (+ wav2vec2 alignment model per language) | BSD-2-Clause; each alignment model's licence to confirm | about 0.4 GB per language | about 1 GB | tighter word times for cutting on words | faster-whisper word times (good enough for most cuts) |
| pyannote speaker-diarization-community-1 | CC-BY-4.0 = attribution_required; **gated: your Hugging Face token and accepting its terms** | about 0.1 GB + pyannote.audio (MIT) | about 1 GB | who speaks when | no speaker names; **your yes/no below** |
| Demucs (htdemucs) | MIT, commercial_ok | about 0.1 GB | about 2 GB | stems (voice / music) | - |
| RF-DETR N/S/M/L + supervision (ByteTrack) | Apache-2.0 / MIT, commercial_ok (XL/2XL are blocked: PML) | about 0.1-0.5 GB | about 1-2 GB | tracking a person or object across a shot | Florence-2 boxes per keyframe only |
| SAM 2 (tiny/small) | Apache-2.0, commercial_ok | about 0.15 GB | about 1 GB | masks on demand | - |
| MediaPipe (faces) | Apache-2.0, commercial_ok | about 40 MB | CPU | face boxes for safe areas and reframing | Florence-2 boxes |
| PANNs CNN14 / LAION-CLAP | code MIT / CC0; **checkpoint licences to confirm first** | about 0.3 / 0.7 GB | small | audio tags, "find the sound of ..." | no audio tags |
| LAION aesthetic predictor + CLIP ViT-L/14 | MIT, commercial_ok | about 0.9 GB | about 1.5 GB | rough "nicer shot" rank | not needed for a first release |

Not used (licence, R27; the CI check blocks them): Ultralytics YOLO (AGPL), InsightFace models (non-commercial), DOVER and
Q-Align (non-commercial), madmom models (CC BY-NC-SA), Essentia (AGPL), RF-DETR XL/2XL (PML). PaddleOCR (Apache-2.0) is
skipped: its framework is large and Florence-2 already reads on-screen text.

## C. cloud_watch (5.10), off by default

Sends a 480-720p proxy of a range to Google Gemini with YOUR PAID key and `allow_cloud_upload=true` (R28), logs exactly what
left the PC, and refuses a free-tier key. No package (plain HTTPS). Cost: Gemini's video pricing per call. **Your yes/no below.**

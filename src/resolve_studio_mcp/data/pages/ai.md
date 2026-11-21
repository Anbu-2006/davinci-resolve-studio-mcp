# DaVinci Neural Engine (AI) features: what scripts can run

All of these need DaVinci Resolve Studio. Some need an Extras package (21.2: `call(handle='resolve', method='GetExtrasPackages')`
lists them; `InstallExtrasPackage(name)` queues a download). Several return an error *string* when a package is missing.

| Feature | Call | Async? | Notes | Tool |
|---|---|---|---|---|
| Transcription | MediaPoolItem/Folder.TranscribeAudio(useSpeakerDetection, asNestedClip); GetTranscription (21.1); SetTranscription (21.1.2) | yes (GetTranscribeAudioStatus) | extended languages need models | `ai_ops(op='transcribe', target=<clip>)` |
| Subtitles from audio | Timeline.CreateSubtitlesFromAudio({language AUTO_CAPTION_*, captionPreset, charsPerLine, lineBreak, gap}) | yes | return value unreliable; check subtitle items | `captions(mode='auto')` |
| Scene cut detection | Timeline.DetectSceneCuts() | yes | cuts the timeline | `ai_ops(op='scene_cuts')` |
| Smart Reframe | TimelineItem.SmartReframe() | yes | needs new timeline resolution + scaleToCrop | `social_reformat`, `ai_ops(op='smart_reframe')` |
| Slate ID | AnalyzeForSlate(markerColor) | yes | adds a marker, does not OCR; Extras | `ai_ops(op='slate')` |
| IntelliSearch analysis | AnalyzeForIntellisearch(identifyFaces, isBetterMode) | no | Extras Faster/Better | `ai_ops(op='intellisearch', args=[True, False])` |
| Audio classification | PerformAudioClassification / Clear | no | | `ai_ops(op='audio_classification')` |
| Motion deblur | RemoveMotionBlur(DeblurOptions) -> new clips | no | renders new media | `ai_ops(op='motion_deblur')` |
| Voice isolation | Set*VoiceIsolationState | - | | `audio_cleanup` |
| Multicam SmartSwitch | PerformMulticamSmartSwitch(settings) | no | | `multicam(action='smart_switch')` |
| Magic Mask | CreateMagicMask('F'/'B'/'BI'), RegenerateMagicMask | no | needs user strokes first | `call` |
| Auto color (21.2) | ApplyAutoColor | no | | `grade(action='auto_color')` |
| Speech generator | Project.GenerateSpeech({TextInput <=350, VoiceModel, Speed, Pitch, ...}) | no | current project; Extras | `call(handle='project', ...)` |
| Super Scale | SetClipProperty('Super Scale', 2, sharpness, nr) / project superScale | - | | `call` |
| Dolby Vision analysis | AnalyzeDolbyVision | no | | `call` |
| Stabilize | TimelineItem.Stabilize | no | | `call` |

Async jobs: Resolve reports only the latest job per kind (no job id, no cancel). This server allows one running job per
kind and decides "done" by CompletionPercentage/Error, not the localised status text.

## No API (21.2)
IntelliScript, IntelliCut, Relight and Depth Map as page tools (their Fusion tools have parameters), UltraNR,
Music Remixer, AI Audio Assistant, Object Removal analysis, face refinement controls.

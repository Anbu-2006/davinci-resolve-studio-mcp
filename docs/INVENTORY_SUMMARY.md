# Inventory summary

Made by `python scripts/inventory.py` on 2026-12-03. All numbers are counted by the script. Raw lists stay in `.inventory/` and are not in git.

## Documentation (source: the local .pyi, README.md and CHANGELOG.md)

| Class | Methods |
|---|---|
| Resolve | 50 |
| ProjectManager | 27 |
| Project | 67 |
| MediaPool | 32 |
| MediaPoolItem | 49 |
| Timeline | 70 |
| TimelineItem | 110 |
| ColorGroup | 6 |
| Effect | 6 |
| Folder | 14 |
| Gallery | 8 |
| GalleryStillAlbum | 6 |
| Graph | 15 |
| MediaStorage | 11 |
| PhotoAlbum | 11 |
| PhotoAlbumItem | 48 |
| **All** | **530** |

**Named as new in 21.1** by the local CHANGELOG (27): Folder.Export, MediaPool.CreateMulticamClip, MediaPoolItem.GetTranscription, MediaPoolItem.SetAudioMapping, MediaStorage.GetCloneStatus, MediaStorage.SetCloneToolSettings, MediaStorage.StartCloneMedia, MediaStorage.StopCloneMedia, Project.GetAudioRenderCodecs, Project.GetAudioRenderFormats, Project.SetQuickExportEnabledForRenderPreset, Project.UpdateRenderPreset, Resolve.EncryptDCTL, Resolve.ValidateDCTL, Timeline.AutoAlignClips, Timeline.Export, Timeline.GetNormalizeAudioModes, Timeline.GetOutputBlanking, Timeline.NormalizeAudioLevel, Timeline.SetOutputBlanking, TimelineItem.AddTransition, TimelineItem.FlattenMulticam, TimelineItem.GetOutputBlanking, TimelineItem.GetType, TimelineItem.PerformMulticamSmartSwitch, TimelineItem.SetOutputBlanking, TimelineItem.SetSourceAudioChannelMapping

**Named as new in 21.1.1** by the local CHANGELOG (5): Graph.ApplyGradeFromDRX, Project.RenderWithQuickExport, Timeline.CreateSubtitlesFromAudio, Timeline.DetectSceneCuts, TimelineItem.SmartReframe

**Named as new in 21.1.2** by the local CHANGELOG (30): Effect.GetFusionComp, Effect.GetIndex, Effect.GetInfo, Effect.GetIsEnabled, Effect.SetIndex, Effect.SetIsEnabled, Folder.GetParentFolder, Graph.GetNodeColor, Graph.SetNodeColor, Graph.SetNodeLabel, MediaPoolItem.ExportFrame, MediaPoolItem.GetParentFolder, MediaPoolItem.SetTranscription, PhotoAlbumItem.AddEffect, PhotoAlbumItem.DeleteEffects, PhotoAlbumItem.ExportFrame, PhotoAlbumItem.GetEffects, Resolve.GetEffectsList, Timeline.DeleteGaps, Timeline.ExportFrame, Timeline.GetIsEnabled, Timeline.MoveItems, Timeline.SetIsEnabled, TimelineItem.AddEffect, TimelineItem.AnalyzeAudioLevels, TimelineItem.CopyAttributes, TimelineItem.DeleteEffects, TimelineItem.ExportFrame, TimelineItem.GetEffects, TimelineItem.RippleDeleteSilence

**Named as new in 21.2** by the local CHANGELOG (21): Graph.GetNodeEnabled, MediaPoolItem.ExportThumbnails, PhotoAlbum.ExportThumbnails, PhotoAlbumItem.ApplyAutoColor, PhotoAlbumItem.ClearAutoColor, PhotoAlbumItem.GetAutoColorEnabled, PhotoAlbumItem.GetCDL, PhotoAlbumItem.SetAutoColorEnabled, Project.SetSettings, Resolve.Fusion, Resolve.GetExtrasPackages, Resolve.InstallExtrasPackage, Resolve.UninstallExtrasPackage, Timeline.ExportThumbnails, Timeline.SetSettings, TimelineItem.ApplyAutoColor, TimelineItem.ClearAutoColor, TimelineItem.ExportThumbnails, TimelineItem.GetAutoColorEnabled, TimelineItem.GetCDL, TimelineItem.SetAutoColorEnabled

Fusion tools in the local Fusion reference: 415, with 4036 inputs.

## Files (names only; source: the folders themselves)

| Folder | Files | Kinds |
|---|---|---|
| Fusion templates (all users) | 0 |  |
| Fusion templates (support) | 0 | no such folder |
| Fusion templates (yours) | 0 |  |
| Fusion templates (program) | 1 | .drfx 1 |
| Fusion scripts (all users) | 0 |  |
| Fusion scripts (yours) | 0 |  |
| LUTs | 132 | .cube 117, .ilut 8, .xml 3, .dat 2, .olut 2 |
| Developer documentation | 245 | .h 46, .cpp 22, .js 21, .dctl 19, .py 17, .fuse 15 |

## Running Resolve

- Resolve 21.2.0.6
- Render formats: 23, codecs: 334
- Render presets: 37, Quick Export presets: 10
- Effects: {'video': 131, 'audio': 29, 'photo': 72}

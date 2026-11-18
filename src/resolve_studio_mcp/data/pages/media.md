# Media page: browse storage, ingest, organize bins, clip metadata, clone cards

The Media page is where footage enters a project. There is no "page object" in the API: you work with
MediaStorage (disks), MediaPool and Folder (bins), and MediaPoolItem (clips). Most edits need the current project open.

## Features and how to reach them
| Feature | Sub-features / options | Tool |
|---|---|---|
| Browse disks | mounted volumes, sub-folders, files, reveal in storage | `call(handle='storage', method='GetMountedVolumeList' / 'GetSubFolderList' / 'GetFileList', args=[path])` |
| Import media | files, image sequences (`%04d` pattern, StartIndex/EndIndex), into a chosen bin | `import_assets(kind='media', params={paths, folder})` (sets the current bin first, verifies count) |
| Import from storage with in/out | `AddItemListToMediaPool([{media, startFrame, endFrame}])` | `call(handle='storage', ...)` |
| Bins | create (`AddSubFolder` accepts duplicates: check first), delete, move bins/clips, current bin, parent | `call(handle='pool', method='AddSubFolder' / 'MoveClips' / 'MoveFolders' / 'DeleteFolders')`; `find(kind='folders')` |
| Bin import/export | DRB files | `call(handle=<folder>, method='Export', args=[path])`, `call(handle='pool', method='ImportFolderFromFile')` |
| Clip metadata | `GetMetadata`/`SetMetadata(dict)`, third-party metadata, 51 clip properties (Clip Name, Reel Name, Clip Color, Start TC, FPS, Super Scale, Input Color Space, IDT, Proxy Media Path, Synced Audio, Usage, ...) | `call(handle=<clip>, method='SetClipProperty', args=[key, value])` (read back automatically) |
| Clip color, flags | 16 colour names | `SetClipColor`, `AddFlag`, `ClearFlags` |
| Marks and markers on clips | in/out (`SetMarkInOut(in, out, type)`), markers with colour/name/note/duration/customData | `markers_bulk(target=<clip>)`, `call(..., 'SetMarkInOut')` |
| Proxies / relink | link/unlink proxy, link full-res, replace clip (keep sub-clip), relink to folder, monitor growing file | `call(handle=<clip>, method='LinkProxyMedia' / 'ReplaceClip')`, `call(handle='pool', method='RelinkClips')` |
| Audio sync | `AutoSyncAudio(items, {syncMode, channelNumber, retainEmbeddedAudio, retainVideoMetadata})` needs >=1 video + >=1 audio; use $const for modes | `call(handle='pool', method='AutoSyncAudio')` then check clip property 'Synced Audio' |
| Audio channel mapping | JSON `track_mapping` (mono, stereo, 5.1, adaptive_N, ...) | `call(handle=<clip>, method='SetAudioMapping', args=[json])` |
| Multicam clip | `CreateMulticamClip(clips, {name, angleSyncMode, ...})` | `multicam(action='create')` |
| Stereo clip, mattes | `CreateStereoClip`, `AddClipMattesToMediaPool` | `call` |
| Clone tool (card offload) | checksum NONE/FILESIZE/CRC32/MD5/SHA256/SHA512/XXH_64, preserve folder name; start/stop/status | `call(handle='storage', method='SetCloneToolSettings' / 'StartCloneMedia' / 'GetCloneStatus')` |
| Metadata CSV export | `ExportMetadata(csv, clips)` | `call(handle='pool', ...)` |
| AI on clips | transcription, audio classification, IntelliSearch, slate, motion deblur | `ai_ops` (see guide('ai')) |

## Not scriptable (21.2)
Smart Bins / Power Bins, renaming a bin, generating proxy or optimized media (only linking), metadata views/layouts.
Use `command(...)` (opt-in) for UI-only actions.

## Tips
- `ImportMedia` always lands in the current bin; `import_assets` sets it for you.
- Get clip handles with `find(kind='clips', query='name')`.

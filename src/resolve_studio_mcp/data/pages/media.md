# Media page: find footage, import it, organize bins, clip details
Toolset: media (clone_media is in advanced).

| What | Details | Tool |
|---|---|---|
| Look at disks | drives, folders, files | `browse_storage path='D:/Footage'` |
| Import | files, folders, image sequences, parts of files, .drb bins | `import_media paths=['...'] folder='Day 1'` |
| List bins and clips | search, chosen properties, selected clips | `list_media query='interview' properties=['FPS']` |
| Bins | create, delete, move, open, export | `manage_media action='create_bin' name='Day 1'` |
| Clip details | 51 properties, metadata, marks, flags, audio channels, transcription | `get_clip clip='A001.mov' include=['metadata']` |
| Change a clip | name, properties, metadata, color, flags, in and out marks | `set_clip clip='A001.mov' metadata={...}` |
| Move, relink, replace | also proxies, full-resolution media, mattes, metadata CSV | `manage_media action='relink' clips=['A001.mov'] path='D:/New'` |
| Markers | on clips, timeline clips and timelines | `edit_markers action='add' target='mpi:...' markers=[...]` |
| Sync sound | by waveform, timecode, in, out or marker | `sync_clips action='sync_audio' clips=[...] sync_by='waveform'` |
| Multicam, stereo 3D | from several clips | `sync_clips action='create_multicam' clips=[...]` |
| AI on clips | see the ai page | `analyze_media op='transcribe' clip='A001.mov'` |
| Copy camera cards | with checksums | `clone_media action='start' source='E:/' targets=[...]` |

## Not possible by script
Smart Bins, Power Bins, renaming a bin, making proxies (only linking them), window layout of the page.

## Good to know
A bin can exist twice under one name; manage_media returns the existing one instead. Files that could not be imported are listed.
quirks: import-current-folder.

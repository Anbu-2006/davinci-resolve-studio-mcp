# Photo page (21.1.2+): albums of stills, photo grading, photo export

| Feature | Sub-features / options | Tool |
|---|---|---|
| Albums | count/by index/current; create empty, create from photos, delete, rename | `call(handle='project', method='GetPhotoAlbumByIndex')`, `call(handle='pool', method='CreatePhotoAlbumFromPhotos')` (AddToPhotoAlbum is broken on 21.2) |
| Photos | list, current item, delete, ratings 0-5, flags, clip colour, name | `call(handle=<album>, method='GetPhotoList')`, `call(handle=<photo>, method='SetRatings', args=[5])` |
| Photo transform & crop | Pan/Tilt (oriented pixels), ZoomX/Y, rotation, pitch/yaw, flips, orientation (PHOTO_ORIENTATION_*), crop edges, CropRatio presets, lock aspect | `call(handle=<photo>, method='SetProperties', args=[{...}])` (all-or-nothing) |
| Source looks | SourceLookType DEFAULT/BW/BRIGHT/COOL/DRAMATIC/GOLD/NATURAL/RICH_CONTRAST/ROSE/VIBRANT/WARM | `SetProperties` |
| Grading | CDL set/get, auto colour, copy grades, node graph, LUT export, colour groups, remote versions | `grade` works with photo handles for describe/set_cdl/auto_color |
| Effects | fusion and ofx only | `effects` |
| Preview | ExportFrame (no frame offset), album contact sheet ExportThumbnails | `export_frame(handle=<photo>)` |
| Export | SetPhotoRenderSettings (JPEG/PNG/HEIC/TIFF, bit depth, quality, compression, scale mode, resolution, metadata); RenderPhotosWithQuickExport | `call(handle='project', ...)` |

## Not scriptable
Photo markers (the class doc mentions them but no methods exist), tethered capture.

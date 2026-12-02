# Photo page (Resolve 21.1.2 and newer)
Toolset: photo. For grading use the color tools with a photo's handle.

| What | Tool |
|---|---|
| Albums, photos, one photo | `get_photos album='current'` |
| Make, open, rename, delete albums | `manage_photos action='create_album' name='Best' clips=[...]` |
| Rating, crop, rotation, look, flags | `set_photo photos=['pai:...'] rating=5 properties={...}` |
| Grade | `set_grade item='pai:...' saturation=1.1` |
| See one photo or many | `photo_sheet photos=[1,2,3]` |
| Export | `render_photos action='quick_export' preset='JPEG' file_name='trip'` |

## Not possible by script
Markers on photos, tethered capture. quirks: photo-album-add.

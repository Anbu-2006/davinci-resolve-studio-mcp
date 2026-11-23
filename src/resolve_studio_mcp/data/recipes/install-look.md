# Install a LUT or DCTL and use it
1. `import_assets(kind='lut', params={path})` (or `dctl`). It returns `lut_path_for_set_lut`.
2. `grade(action='set_lut', params={item, node, lut_path})`.
3. `export_frame(handle=<item>)`.

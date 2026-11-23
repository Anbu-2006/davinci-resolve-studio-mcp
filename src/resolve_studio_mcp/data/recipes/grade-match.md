# Match the look of several clips
1. `grade(action='describe', params={item})` on the reference and on each clip; `export_frame` for each.
2. Small changes: `grade(action='set_cdl', params={item, node, slope, offset, power, saturation})`.
3. Whole look: `grade(action='copy_grades', ...)` or `grade(action='apply_drx', ...)`. Both replace the old grade, so
   show the preview first.
4. `export_frame` again and compare.

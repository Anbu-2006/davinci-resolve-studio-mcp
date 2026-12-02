# Make shots look alike
1. `get_grade item='ti:...'` and a picture of every shot.
2. `grade_versions action='add' name='Before match'` on each shot.
3. Big difference: `apply_grade action='copy' item='ti:...' targets=[...]` (show the preview first).
4. Small difference: `set_grade item='ti:...' slope=[1,1,1] offset=[0,0,0] power=[1,1,1]` in small steps. Compare pictures again.

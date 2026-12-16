"""C10: what this server can do for each chapter of the reference manual, decided by hand for the whole chapter, not for each heading.

yes: a tool covers the main job. partly: only some of it. no: not by script. info: explains the screen or the theory, nothing to run.
Chapters are named by number only. If the manual changes (other number of chapters or headings), nothing of this is used.
"""

from __future__ import annotations

MADE_FOR = (217, 4320)  # chapters and headings of the manual this was written for
_LINES = """
1 info | 2 info | 3 yes project_manager | 4 no presets | 5 no | 6 yes set_project_settings | 7 partly set_clip | 8 partly analyze
9 partly set_project_settings | 10 partly set_project_settings | 11 yes set_item | 12 partly set_item | 13 no | 14 partly sync_clips | 15 partly set_clip
16 partly browse_storage | 17 yes manage_media | 18 yes set_clip | 19 yes set_clip | 20 yes sync_clips | 21 yes set_clip | 22 yes interchange
23 yes analyze_timeline | 24 no | 25 no | 26 partly get_photos | 27 yes import_media | 28 yes manage_photos | 29 partly set_photo | 30 partly call
31 no | 32 yes render_photos | 33 info | 34 yes import_media | 35 partly edit_plan | 36 partly set_item | 37 yes set_item | 38 partly clip_effects
39 yes render_timeline | 40 info | 41 yes manage_timeline | 42 partly set_clip | 43 partly edit_plan | 44 yes set_item | 45 yes arrange_items
46 partly edit_plan | 47 partly plan_parts | 48 yes edit_markers | 49 partly sync_clips | 50 yes arrange_items | 51 partly set_item | 52 partly edit_audio
53 partly manage_media | 54 yes clip_effects | 55 yes clip_effects | 56 yes insert_element | 57 yes set_item | 58 partly set_item
59 partly analyze_timeline | 60 partly clip_zoom | 61 partly arrange_items | 62 info | 63 info | 64 partly fusion_comps | 65 partly edit_fusion
66 yes edit_fusion | 67 partly install_fusion_template | 68 info | 69 yes edit_fusion | 70 partly edit_fusion | 71 partly edit_fusion
72 partly edit_fusion | 73 partly edit_fusion | 74 no | 75 partly edit_fusion | 76 partly edit_fusion | 77 info | 78 yes edit_fusion
79 partly edit_fusion | 80 no | 81 no | 82 no | 83 partly edit_fusion | 84 yes edit_fusion | 85 no | 86 partly edit_fusion | 87 partly edit_fusion
88 yes edit_fusion | 89 yes edit_fusion | 90 yes edit_fusion | 91 yes edit_fusion | 92 yes edit_fusion | 93 yes edit_fusion | 94 yes edit_fusion
95 yes edit_fusion | 96 yes edit_fusion | 97 yes edit_fusion | 98 yes edit_fusion | 99 yes edit_fusion | 100 yes edit_fusion | 101 partly edit_fusion
102 partly edit_fusion | 103 yes edit_fusion | 104 partly edit_fusion | 105 yes edit_fusion | 106 yes edit_fusion | 107 yes edit_fusion
108 partly edit_fusion | 109 yes edit_fusion | 110 yes edit_fusion | 111 yes edit_fusion | 112 partly edit_fusion | 113 no | 114 yes edit_fusion
115 yes edit_fusion | 116 partly edit_fusion | 117 yes edit_fusion | 118 yes edit_fusion | 119 no | 120 yes edit_fusion | 121 partly edit_fusion
122 yes edit_fusion | 123 partly edit_fusion | 124 partly edit_fusion | 125 info | 126 info | 127 partly export_frame | 128 info
129 yes apply_grade | 130 no | 131 partly set_grade | 132 no | 133 no | 134 no | 135 no | 136 no | 137 no | 138 no | 139 partly enhance_clips
140 no | 141 yes gallery | 142 partly grade_versions | 143 partly set_grade | 144 info | 145 no | 146 partly manage_media | 147 no
148 partly keyframe_mode | 149 no | 150 yes luts | 151 partly clip_effects | 152 partly enhance_clips | 153 no
154 partly clip_effects | 155 partly clip_effects | 156 partly clip_effects | 157 partly clip_effects | 158 partly clip_effects | 159 partly clip_effects
160 partly clip_effects | 161 partly clip_effects | 162 partly clip_effects | 163 partly clip_effects | 164 partly clip_effects | 165 partly clip_effects
166 partly clip_effects | 167 partly clip_effects | 168 partly clip_effects | 169 partly clip_effects | 170 info | 171 partly manage_tracks
172 partly playhead | 173 no | 174 no | 175 partly arrange_items | 176 partly edit_audio | 177 no | 178 no | 179 no | 180 partly call
181 partly call | 182 partly measure_audio | 183 info | 184 no | 185 info | 186 yes set_render | 187 yes render_timeline | 188 partly set_render
189 no | 190 yes interchange | 191 partly cloud_projects | 192 no | 193 no | 194 no | 195 no | 196 partly list_projects | 197 partly cloud_projects
198 no | 199 partly edit_fusion | 200 no | 201 info | 202 yes luts | 203 no
"""
WHY_NOT = "Scripts cannot do what this chapter is about."
WHY_INFO = "The chapter explains the screen or how things work; there is nothing to run."
WHY_AREA = "Only the whole chapter was matched to a tool, not this heading."


def decisions() -> dict[int, tuple[str, str]]:
    """{chapter: (yes | partly | no | info, tool or '')}"""
    out: dict[int, tuple[str, str]] = {}
    for part in _LINES.replace("|", chr(10)).splitlines():
        words = part.split()
        if words:
            number = int(words[0])
            assert number not in out, number
            out[number] = (words[1], words[2] if len(words) > 2 else "")
    return out

# Recipe O: Lower third with name and role

**Goal:** A bar, a name and a role that come in one after the other.

**When:** Interviews, documentaries, talks.

**Node graph:** bar (Background + RectangleMask), name and role (Text+), Merges -> MediaOut

**Keys, eases, timing:** Merge Center and Blend for bar, name and role, cubic_out, 12 frames, 4 frames apart.

## Do it
1. `place_title` (or use a clip: `ti:...`) and take the `comp` handle from the answer.
2. `run_recipe recipe='o-lower-third' comp='fc:...'` or `animate comp='fc:...' preset='lower_third' text='Name', role='Role'`.
3. Put it on a title (place_title kind='fusion_composition') above the person.
4. Change it with `fusion_update` and the `spec` from the answer.

**What the preview should show:** First the bar slides in, then the name, then the role.

## Checks
- audit_motion: stagger_frames is [4, 4]
- safe_zone; the name is readable for at least 3 seconds

**How:** [API] [FUSION]. **Tested:** tried live on DaVinci Resolve Studio 21.2.0.6 (2026-12-04).

**Learned from:** Blackmagic Design training books for DaVinci Resolve (blackmagicdesign.com/products/davinciresolve/training). The steps are written in our own words.

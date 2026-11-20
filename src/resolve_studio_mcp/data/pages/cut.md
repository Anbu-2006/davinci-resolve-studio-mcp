# Cut page: fast assembly (same API as the Edit page)

The Cut page has no separate scripting API. Everything you would do there (source tape, append, smart insert,
close-up, trim, transitions, titles, sync bin, boring detector) uses the same Timeline/TimelineItem calls as the Edit
page, or is UI-only. Read guide('edit').

- Assemble selects in order: `rough_cut`.
- Smart-insert / close-up / ripple overwrite / source overwrite: UI-only (use `command`, opt-in) or emulate with
  AppendToTimeline + recordFrame/trackIndex and SetPosition.
- IntelliCut and the AI "boring detector": no API.
- Sync bin / multicam: `multicam(action='auto_align')`, `multicam(action='create')`.

# Research: what of Resolve 21.x can be driven by script (2026-12-05)

Phase 1.2 of 0.4.1. Three research agents searched the web; the main sources on this computer were read directly (Developer/Scripting
CHANGELOG.md and DaVinciResolveScript.pyi, docs/API_CHANGES_21x.md; the Reference Manual's chapter list and the New Features Guide 21,
whose headings are in the local catalog). The web part is **thin**: the Blackmagic forum answers automated reads with HTTP 403, and the
search credits ran out, so most forum facts below are from search snippets ("snippet"). Every fact here is a lead for the live tests of
Phase 3, not a result: nothing is called "reached" without a live proof.

## Facts

Trackers and Fusion buttons
1. A user reports that `SetInput("SetReferenceTimeToNow", 1)` and `SetInput("TrackToEnd", 1)` on a PlanarTracker work from a script in
   21.1. The crash he first saw came from a PlanarTracker whose Track input was connected to an empty BezierSpline: then any button
   press crashed Resolve, by hand or by script [2] (snippet). Our check before a press: the track spline must not be empty.
2. No source read here names the button inputs of Tracker or CameraTracker; they are read live in Phase 2 (GetInputList) [20][22].

Keyframes, modifiers, expressions, paste (Fusion 8 Scripting Guide, Blackmagic, 2016 [20])
3. `Operator:AddModifier(input, modifier)`, `PlainInput:SetExpression(...)`, `BezierSpline:SetKeyFrames(keys, replace)` and
   `GetKeyFrames()`, and `Composition:Paste(settings)` are documented.
4. The guide's PolylineMask methods read polylines (`GetBezierPolyline`) and convert them; no method that writes points was found. Paint
   strokes have no documented script method either. Route in Phase 2: a .setting file (Paste or a macro), tested by a render.
5. A forum thread (Resolve 20 and 21, July 2026) reports that after a manual edit in the Spline Editor, `SetKeyFrames()` updates only the
   right handle until a new key is added; no fix from Blackmagic [21]. This server writes keys on new splines; noted as a trap.

The 21.1.2 changelog thread and other forum threads
6. The 21.1.2 thread (t=241174) could not be read (HTTP 403); its snippet shows the SetTranscription entry [1]. The full 21.x API list
   is taken from the local CHANGELOG instead (docs/API_CHANGES_21x.md: 121 methods, every one used by a tool).
7. Since 21.1, Python scripting from outside needs Studio [3] (snippet); this computer runs Studio.
8. A practitioner reports that `SetRenderSettings` returns one True or False for the whole table, so a key that fails inside it is
   silent [5] (snippet). This server reads render settings back after setting them.
9. No forum page read here says whether Edit-page keyframes (an AddKeyframe call), Fairlight effects and automation, or Color-page tools
   (Magic Mask, window tracker, qualifiers) can be driven by script. The .pyi of 21.2 has no AddKeyframe method for TimelineItem (checked
   in Phase 2, step 2.4).

Other Resolve MCP servers
10. samuelgursky/davinci-resolve-mcp (MIT) targets Resolve 18.5+, tests live on 20.3.2 and 21.0.2, lists 349 of 361 methods tested,
    gates `CopyGrades` behind an acknowledgement, and says transitions cannot be cloned through the public API [40][46]. It publishes no
    OpenFX plug-in id table in its README [40]. (Its DRX parameter table is not used here: rule R12.)
11. A benchmark of another project says Resolve 21.1's built-in MCP gives the AI one tool that runs any Python inside Resolve [43]
    (snippet). Forum users call the built-in server more limited than community ones [48] (snippet).
12. No other project documents keyboard, UI-automation or .setting-file routes [40][41].

## Sources

[1] Blackmagic Forum, "DaVinci Resolve Studio 21.1.2", https://forum.blackmagicdesign.com/viewtopic.php?f=21&t=241174 (HTTP 403; snippet).
[2] Blackmagic Forum, "Resolve 21.1 crashes when a script sets PlanarTracker TrackToEnd", https://forum.blackmagicdesign.com/viewtopic.php?f=22&t=240533, 30 Sep 2026 (snippet).
[3] Blackmagic Forum, "v21.1 Advanced scripting now requires DaVinci Resolve Studio", https://forum.blackmagicdesign.com/viewtopic.php?f=44&t=239905 (snippet).
[5] Wildlion Media, "DaVinci Resolve Scripting API: What's New in 21.0.3 and 21.0.4", https://wildlion.media/davinci-resolve-scripting-api-21-0-4/, 2026 (snippet).
[20] Blackmagic Design, "Fusion 8 Scripting Guide and Reference Manual", https://documents.blackmagicdesign.com/UserManuals/Fusion8_Scripting_Guide.pdf, Feb 2016.
[21] Blackmagic Forum, "SetKeyFrames() fails after manual Spline edit", https://forum.blackmagicdesign.com/viewtopic.php?f=22&t=238689, Jul 2026.
[22] Blackmagic Design, "DaVinci Resolve - Fusion" product page, https://www.blackmagicdesign.com/products/davinciresolve/fusion (snippet).
[40] samuelgursky/davinci-resolve-mcp, https://github.com/samuelgursky/davinci-resolve-mcp (MIT).
[41] apvlv/davinci-resolve-mcp, https://github.com/apvlv/davinci-resolve-mcp (MIT).
[43] Aedelon/davinci-mcp, https://github.com/Aedelon/davinci-mcp (snippet).
[46] samuelgursky/davinci-resolve-mcp docs/SKILL.md (snippet).
[48] Blackmagic Forum, "Local AI setup for DaVinci Resolve Studio 21.1", https://forum.blackmagicdesign.com/viewtopic.php?f=21&t=240771 (snippet).

Not reached: WeSuckLess threads (search credits ran out), the full text of the forum threads above.

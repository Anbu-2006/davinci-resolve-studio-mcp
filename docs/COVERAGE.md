# Coverage

Made by `python tools/catalog/build.py --live`. Resolve 21.2.0.6, API file 0157d58c6796.

All numbers are counted by the script. The catalog itself stays on the user's computer.

| Kind | Entries | With a route | Without | Tried live |
|---|---|---|---|---|
| api_method | 530 | 528 | 2 | 0 |
| effect | 261 | 261 | 0 | 0 |
| fusion_input | 5595 | 5595 | 0 | 0 |
| fusion_tool | 522 | 522 | 0 | 0 |
| generator | 187 | 187 | 0 | 0 |
| keyboard_command | 506 | 500 | 6 | 0 |
| native_mcp_tool | 18 | 17 | 1 | 0 |
| preset | 59 | 59 | 0 | 0 |
| render_codec | 343 | 343 | 0 | 0 |
| render_format | 30 | 30 | 0 | 0 |
| setting_key | 1311 | 1311 | 0 | 0 |
| title | 134 | 134 | 0 | 0 |
| transition | 67 | 67 | 0 | 0 |
| **All** | **9563** | **9554** | **9** | **0** |

A route means: there is a way to ask for it. It does not mean that it was tried.

## Best route

| Route | Entries |
|---|---|
| fusion | 6117 |
| api | 2777 |
| keyboard | 500 |
| file | 143 |
| native_mcp | 17 |
| none | 9 |

## Sources not read yet

- menu_item: menus of every page (Windows UI Automation)
- fusion_action: Fusion actions (comp:DoAction)
- feature: named features of the reference manual
- ai_feature: AI features of the reference manual

## Entries without a route

| Entry | Why | Instead |
|---|---|---|
| api_method:Resolve.DisableBackgroundTasksForCurrentResolveSession | Cannot be undone without a restart. | Ask the user. |
| api_method:Resolve.Quit | The AI must not close Resolve. | Ask the user to close it. |
| keyboard_command:controlAudioStepForward | The command is switched off in Resolve's own list. | Search for the same task with capabilities. |
| keyboard_command:controlAudioStepReverse | The command is switched off in Resolve's own list. | Search for the same task with capabilities. |
| keyboard_command:nodesDeleteCurrent | The command is switched off in Resolve's own list. | Search for the same task with capabilities. |
| keyboard_command:resolveQuit | The AI must not close Resolve. | Search for the same task with capabilities. |
| keyboard_command:timelineLinkedSelectionInvert | The command is switched off in Resolve's own list. | Search for the same task with capabilities. |
| keyboard_command:viewOpenCloseBins | The command is switched off in Resolve's own list. | Search for the same task with capabilities. |
| native_mcp_tool:run_script_unsafe | Runs any program with full rights, so this server never uses it. | Use the tools of this server. |

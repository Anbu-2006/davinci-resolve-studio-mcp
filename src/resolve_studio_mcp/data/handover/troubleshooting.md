# Troubleshooting

| You see | What it means | Next |
|---|---|---|
| RESOLVE_NOT_RUNNING | Resolve is closed | ask the person to open it, or use `resolve_app action=launch` if they enabled “Let the AI start DaVinci Resolve”. They approve this launch; call `status` to check the connection. |
| A call cut at about 60 s | the chat app's own time limit | the work goes on as a job: `jobs action=recent`, then `jobs action=wait` |
| job state waiting_resources | not enough free memory, graphics memory or disk | it starts by itself when there is room; `workbench_status` says why |
| WAITING_APPROVAL | an approval waits for the person | learn topic='approvals' |
| PROJECT_NOT_ALLOWED | the open project is not on the allow-list | work on MCP_TEST, or the person adds the project in the settings |
| READONLY after a stop | the kill switch is on | only the person re-arms it at the PC |
| WINDOW_MINIMISED | Resolve's window is minimised | `resolve_app action=restore` (the person approves; not brought to the front) |
| FEATURE_DISABLED | a setting is off | the answer names the extension setting |

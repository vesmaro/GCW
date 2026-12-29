# GCW Usage

See also: [Agent organization — departments, divisions, groups](org-structure.md)

## Slash Commands

These prompts are installed under `~/.copilot/prompts/`with the`gcw-` prefix.

| Command | Purpose | | --- | --- | | `/gcw-session-start`| Restore prior context and print a compact status brief | |`/gcw-checkpoint`| Save a checkpoint without ending current work | |`/gcw-handoff`| Save a checkpoint and prepare handoff summary | |`/gcw-execute`| Run executor workflow for implementation tasks | |`/gcw-research`| Run research workflow for topic investigation | |`/gcw-review`| Run multi-pass code review workflow | |`/gcw-troubleshoot`| Run hypothesis-driven troubleshooting workflow | |`/gcw-docs` | Run documentation synchronization workflow |

## Notes

- Slash commands are user entry points.
- Agent-to-agent delegation still uses native sub-agent invocation (`agent` tool).
- If command context is incomplete, GCW session bootstrap restores recent continuity first.

# gcw-session

Session lifecycle plugin for GCW.

Includes:

- soft bootstrap behavior (`session-runtime.instructions.md`)
- session continuity skills (`session-bootstrap`,`checkpoint-format`,`handoff-format`)
- `session-operator` agent
- slash-prompts (`/gcw-session-start`,`/gcw-checkpoint`,`/gcw-handoff`)

Works standalone with file checkpoints and switches to memory mode when the Vesma integration pack is installed
(`vesma integration setup`).

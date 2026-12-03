---
name: conflict-skill
description: (GCW fixture) References instruction canon - surfaces diverge after the zcode rewrite.
user-invocable: false
---

# conflict-skill

Reads `.github/instructions/global-instruction.instructions.md`. On the
zcode surface this line is rewritten to the deployed path, so the
zcode-mirror bytes differ from the pi-native bytes of the same name:
the G-1 two-writers collision case (incident #100 class).

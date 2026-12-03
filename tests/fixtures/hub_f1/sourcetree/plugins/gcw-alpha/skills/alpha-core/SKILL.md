---
name: alpha-core
description: (GCW fixture) Skill WITH a passport - kind/version/deps and an instruction dep.
user-invocable: false
kind: skill
version: 1.1.0
deps:
  - "instruction:global-instruction"
---

# alpha-core

Applies the global instruction canon from
`.github/instructions/global-instruction.instructions.md` before acting.

## Purpose

Exercises the zcode instruction-path rewrite (the deployed SKILL.md must
point at the deployed instructions dir), while the copilot and pi
surfaces keep the source form.

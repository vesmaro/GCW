---
name: base-skill
description: (GCW fixture) F2 base skill - passport with deps and a related listing.
user-invocable: false
kind: skill
version: 1.0.0
deps:
  - "instruction:f2-instruction"
related:
  - "skill:helper-skill"
---

# base-skill

Applies the f2 instruction and lists helper-skill as related (prose-grade
link: never installed unless --with-related).

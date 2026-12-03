---
name: beta-skill
description: (GCW fixture) Bundle-plugin skill with a hard dep on alpha-core.
user-invocable: false
kind: skill
version: 0.2.0
deps:
  - "skill:alpha-core"
---

# beta-skill

Depends on `skill:alpha-core`; the plan must install alpha-core first
(topological order). Reference-free body (surface-equal bytes).

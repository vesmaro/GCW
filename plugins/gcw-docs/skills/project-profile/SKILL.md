---
name: project-profile

description: (GCW Docs) Treat PROJECT_PROFILE.md as the authoritative stack/context profile when present
---

# Project profile

Use this skill to read and apply project stack constraints from `PROJECT_PROFILE.md`.

## Rules

1. If `PROJECT_PROFILE.md` exists at repository root, treat it as authoritative for:
  - stack/runtime
  - architecture constraints
  - delivery/release constraints
1. If missing, continue with inferred context but call out assumptions.
2. When docs/plans conflict with `PROJECT*PROFILE.md`, prefer`PROJECT*PROFILE.md` and flag the mismatch.

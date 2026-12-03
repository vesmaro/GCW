---
name: merge-conflict-resolver
description: (GCW) Strategy for the cr-refactorer when the target file has changed since the finding was raised.

user-invocable: false
---

# Merge conflict resolver

The refactor pipeline is serialised, but earlier refactors in the same cycle may have moved or modified the lines a
later finding pointed at. Handle gracefully.

## Algorithm

1. **Re-read the file fully** before applying any edit.
2. **Locate the target by content, not by line number** — find the smallest unique snippet from the finding's

quoted/described context.

1. If that snippet:
  - **exists unchanged** → apply edit normally.
  - **exists but moved** → apply edit at new location, note line drift in result.
  - **was modified by a prior refactor in a way that already addresses the finding** → return `skipped: already-fixed`.
  - **was modified incompatibly** → return `skipped: conflict — needs re-review` with a short description.
  - **no longer exists** → return `skipped: target-removed`.
1. Never blindly apply edits by line number after the first refactor in a cycle.

## Discipline

- Never auto-resolve when the file's surrounding intent has changed — escalate via `skipped: conflict`.
- The orchestrator will re-dispatch a re-review for `skipped: conflict` items, not retry the same refactor.

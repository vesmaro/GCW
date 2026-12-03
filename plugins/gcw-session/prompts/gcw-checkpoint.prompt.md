---
description: "Save a checkpoint of the current project and session state without ending the session."
---

# /gcw-checkpoint

Save a checkpoint of the current project/session state without ending the session.

Output:

- checkpoint file path
- completed work
- in-progress work
- blockers
- next action

Prefer Vesma save when available; otherwise write/update `.github/memories/checkpoint-*.md` and
`.github/memories/checkpoint-latest.md`.

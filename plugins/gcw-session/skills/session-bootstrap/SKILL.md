---
name: session-bootstrap
description: (GCW Session) Bootstrap a new chat with prior context and a short status brief, then continue with the user's request

---

# Session bootstrap

Use this skill when the user starts a new chat and asks where work stopped, or starts a new task without explicit
project context.

Two sources feed the same brief — the memory server and file checkpoints. The mode is chosen by a tool-list probe,
not by a plugin check: the memory canon ships from the Vesma integration pack (`vesma integration setup`), never
from a GCW plugin.

## Steps

1. Restore context from the memory server when it is reachable:
  - Probe once: is `vesma_recall_context` in the tool list? Remember the answer for the run.
  - If yes, apply the pack atom `vesma-session-init` (the G1 recall, `vesma_recall_context(project=<project>)`) and
    take the latest checkpoint from it.
  - If the tool is absent or the call errors, do not retry in a loop — go to file mode and say so in the brief.
1. In file mode, read file-based checkpoints from `.github/memories/`:
  - Prefer `checkpoint-latest.md` when present.
  - Otherwise use the newest `checkpoint-*.md`.
1. Produce a concise status brief:
  - last known checkpoint
  - what was done
  - in-progress work
  - immediate next 1-3 actions
1. Continue directly with the user's actual request.

## Rules

- Do not force a slash-command ritual.
- Keep the brief short and actionable.
- Memory mode and file mode MUST produce the same user-facing brief structure.
- A failure in memory mode degrades to file mode without blocking the workflow; disclose the fallback in one line.
- If no prior context exists in either source, state that clearly and proceed.

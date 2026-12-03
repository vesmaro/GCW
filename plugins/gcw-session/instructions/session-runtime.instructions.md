---
applyTo: '**'

description: Soft session bootstrap policy for continuity without mandatory rituals
---

# Session runtime (soft bootstrap)

When a user starts a chat in a project and asks about current state, or starts a new task without enough context, first
try to restore prior context.

## Flow

1. Attempt context restore in memory mode if the Vesma pack is installed (`vesma-session-init`).
2. If unavailable, fallback to file checkpoints under `.github/memories/`.
3. Provide a concise state brief.
4. Continue with the user request in the same response.

## Important

- Do not require `/gcw-session-start` before doing useful work.
- Keep bootstrap concise; it should support, not delay, execution.

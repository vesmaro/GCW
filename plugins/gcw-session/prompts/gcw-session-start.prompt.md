---
description: "Run the session bootstrap and return a compact project status brief."
---

# /gcw-session-start

Run a session bootstrap and return a compact project status brief.

Steps:

1. Restore latest context (Vesma if available; otherwise file checkpoints).
2. Summarize: done, in progress, blockers, next 1-3 actions.
3. Continue with the user's current request using restored context.

Do not ask the user to rerun this command unless checkpoint data is genuinely unavailable.

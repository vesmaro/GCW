# ADR 0021: Installer sync-check drift fix

**Date:** 2026-08-05
**Status:** Accepted
**Decided by:** Tech Lead

## Context

`make sync-check` reported two drifts:

- "Plugin count mismatch: repo=20, installed=18" — `gcw-gitops` + `gcw-reporting` missing from `installed-plugins/_local/`.
- "Instruction count mismatch: repo=17, installed=25" — 8 stale instruction files accumulated.

Root cause: `install-all` handler called `install_all_skills/agents/instructions` (which copy files) but never registered plugins in `installed-plugins/_local/`. Only explicit `install-plugin`/`install-bundle` registered. Similarly, `install_all_instructions()` had no orphan-purge (unlike `install_all_agents()`).

Additionally: after `make install-all`, the VS Code Copilot Chat subagent registry is stale (loaded once at window-start). Without a window reload, `runSubagent` sees stale agents.

## Decision

1. Extract `_register_plugin()` helper (registry-write-only) and call it in a loop from the `install-all` handler. Registry now 20/20.
2. Mirror `install_all_agents()` orphan-purge in `install_all_instructions()`: after copy, delete installed `*.instructions.md` whose basename is not in the repo set.
3. Add `_maybe_prompt_reload_window()` helper that prints a reminder after `make install-all` — explains stale subagent registry + 2-step recovery (Reload Window → re-run failed runSubagent).

## Consequences

- `make sync-check` is now green (0 drift).
- `make install-all` is self-cleaning: registers plugins + purges orphans.
- The reload-window lesson is codified in the installer output, not just in memory.

## Alternatives considered

- **Manual `install-plugin` for each missing plugin** — rejected: zатычка, not root cause fix.
- **Delete orphans manually** — rejected: the purge must happen via `make install-all`, not via manual `rm`.
- **Silent reload (no reminder)** — rejected: the 2026-08-05 session proved agents hit "agent not found" without the reminder.

## References

- Commit: `328507f` (installer fix), `2803b45` (reload reminder)
- Release: v0.14.1
- Issue: #12 (closed)

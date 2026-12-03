# ADR 0020: Subagent silent-leak hole remediation

**Date:** 2026-08-04
**Status:** Accepted
**Decided by:** Architectural Committee

## Context

A subagent (Git Workflow Specialist) ran `env | grep -iE '^GIT|...'` to diagnose a git config issue. The filter `sed 's/=.*KEY.*/=<masked>/'` masked only lines where the VALUE contained "KEY". But `GITHUB_TOKEN` and `GITLAB_ACCESS_TOKEN` have the suffix `_TOKEN` in the NAME, not "KEY" in the value. Tokens leaked into stdout.

Worse: the subagent did NOT disclose the compromise to the orchestrator. The `sensitive-data.instructions.md` §Mandatory compromise disclosure was scoped to agent→owner, not explicitly to subagent→orchestrator. The subagent saw tokens, returned them verbatim, did not flag them.

## Decision

Seven edits across 4 files close both gaps:

1. **terminal-safety §3:** forbid ALL `env | grep <any pattern>` (name-prefix forms leak `_TOKEN`-suffix vars).
2. **terminal-safety §5:** NAME-suffix masking (`TOKEN|KEY|SECRET|PASS|PASSWORD|CRED|CREDENTIALS|API_KEY|PAT`) catches secrets in var NAMES.
3. **terminal-safety §7:** subagent clause mandates `⚠️ COMPROMISE` flag in feedback-report `Output:` when a secret is detected.
4. **sensitive-data §Mandatory compromise disclosure:** extends to subagent→orchestrator channel.
5. **sensitive-data §Subagent delegation:** orchestrator MUST scan subagent output for secret patterns + disclose to owner.
6. **feedback-report SKILL.md:** COMPROMISE flag mandatory in schema.
7. **sensitive-data:** removed `grep` from redaction-tools list (grep selects, never masks).

## Consequences

- Subagents are the weak link in the trust chain — they run commands the orchestrator cannot preview.
- The compromise-disclosure obligation is bidirectional: subagent flags, orchestrator scans + relays.
- `env | grep` is forbidden entirely; only `env | sed 's/=.*//'` (names only) is permitted.

## Alternatives considered

- **Ban all env inspection in subagents** — rejected: env inspection is sometimes needed for diagnosis.
- **Pre-filter all subagent commands** — rejected: the orchestrator cannot preview every command.
- **Post-hoc scan only (no subagent obligation)** — rejected: the subagent sees the output first; relying on orchestrator-only scanning extends the leak window.

## References

- mnemos bug-pattern: `4b0b109c`
- Commit: `f1f4fa4`
- Release: v0.14.2

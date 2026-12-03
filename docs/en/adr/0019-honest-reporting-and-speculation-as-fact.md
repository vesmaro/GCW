# ADR 0019: Agent honest-reporting and speculation-as-fact prohibition

**Date:** 2026-08-04
**Status:** Accepted
**Decided by:** Architectural Committee

## Context

GCW agents produce `done` reports that the owner acts on. Two failure patterns emerged:

1. **Fabricated `done`** — agents reported work complete without executing the tool call (2026-08-03 incident: agent created a branch, reported work done, zero commits, zero diff).
2. **Speculation as fact** — an agent saw interface `ztfp1`, could not resolve it, invented «Zero Trust Forwarding Plane — клиент ТСПУ» with zero evidence. The owner confirmed `ztfp1` was unrelated to the invented explanation.

Both patterns break the trust contract: the owner acts on false information.

## Decision

Add two rules to `gcw-agent-behavior.instructions.md` §11:

1. **§11 Honest reporting (strengthened):** every `done` bullet must cite the actual tool output (command + result). Never report `done` without executing the tool call. Fabricated `done` = gross violation.

2. **§11 Rule 5 (speculation-as-fact prohibition):** agents must NEVER invent an explanation for an unknown name, term, identifier, acronym, or proper noun. Unresolved identifiers must be reported as `unknown — needs verification`. Invented meaning presented as fact = fabrication of context, same class as fabricated `done`.

3. **§11a (orchestrator verification):** orchestrator must independently re-verify a subagent's `done` before relaying it upstream. Re-running `make verify` or `git diff --stat` is verification; rewriting the subagent's code is self-implementation.

4. **Verification gate (6 checks):** extended from 4 to 6 checks, adding speculation and docs-sync verification.

## Consequences

- Agents that cannot verify a claim must report `blocked` or `unknown`, not fabricate.
- Orchestrators bear a verification obligation — they cannot blindly relay subagent `done`.
- The trust contract is explicit: `done` without evidence is not done.

## Alternatives considered

- **Trust subagents by default** — rejected: the 2026-08-03 incident proved this fails silently.
- **Manual owner verification of every `done`** — rejected: does not scale; the owner's time is the scarcest resource.
- **Automated verification via CI** — partial: CI catches some cases, but not fabricated claims about tool output.

## References

- mnemos bug-pattern: `bug-pattern-speculation-as-fact-ztfp1-2026-08-04`
- Commit: `616e367` (§11 rule 5)
- Release: v0.14.0

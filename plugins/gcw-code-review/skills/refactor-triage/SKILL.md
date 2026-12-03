---
name: refactor-triage
description: (GCW) Decide which findings to refactor now vs defer to a follow-up PR. Used by the code-reviewer orchestrator.

user-invocable: false
---

# Refactor triage

Not every finding should be auto-fixed in the same pass. Triage first.

## Apply now (auto-safe)

A finding qualifies if **all** of:

- `auto-safe: true` (set by reviewer/critic).
- Scoped to a single file.
- `breaking-change: false`.
- Severity `low`/`medium`/`high`(not`critical`, not`info`).
- The file has test coverage for the affected behaviour, **or** the change is purely additive (e.g. adding a missing nil check that previously would have crashed).

## Defer to follow-up

- `critical` security findings → never auto-fix; require human review.
- Cross-file refactors → split first, then evaluate per-file.
- `breaking-change: true` → ask user.
- Findings with `confidence: low` → don't auto-fix.
- Performance findings without a measurement plan → defer.

## Skip entirely

- `category: meta` (it's a process note, not code).
- `severity: info`.

## Output

The orchestrator should produce three buckets in the report:

```text

auto-applied: [, …]
deferred: [, …]    # with reason
skipped: [, …]

```

## Discipline

- Don't auto-fix to inflate "lines refactored" — fix the ones that matter.
- Always report deferred items prominently so the user can pick them up.

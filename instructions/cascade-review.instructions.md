---
applyTo: '**'
description: Cascade review protocol — WHEN it applies (trigger-based, not blanket) and its shape; canon CR-022 (2026-09-28), codified from upstream cascade-review waves 1–2 practice
---

> **RU:** Каскадное ревью — трёхчастная форма (ТехЛид + Security-аудитор + Quality/Architecture-аудитор). Применяется НЕ ко всему подряд: триггерная форма. Канон этого файла — глобальный; ТехЛид классифицирует срез перед ревью.

# Cascade Review — When It Applies (canon CR-022, 2026-09-28)

Codified from upstream cascade-review practice, waves 1–2 (2026-09-28): two
cascades caught real regressions (Wave-1: gateway_query reject entries
lost by an adapter, a zero-jitter prod config promising ±10%, a
Close-API footgun; Wave-2: a pre-existing lying SyncMetadata comment
that the executor had recorded as "verified truthful"). On hygiene
slices a full cascade catches only P3 noise — blanket application is
work for work's sake.

## Triggers (either one suffices)

| Trigger | Cascade? |
| --- | --- |
| Owner or Tech Lead explicitly requests a cascade for this slice/wave | Yes — always |
| The slice touches a CRITICAL node: trust boundaries (authn/authz, identity, mTLS/pins, token validation), lifecycle/availability infrastructure (reconnect, liveness, healthz, fatal listeners), data-loss / silent-degradation surfaces (replication legs, cursor state, audit/query logs), public-bind edge (relay, VPS, wildcard binds) | Yes — mandatory before merge, no request needed |
| Docs, tests-only slices, P3 hygiene, UI, internal tooling | No — standard TL review + fresh `-count=1` suite re-run; race count=2 when concurrency is touched |
| A wave mixes critical and non-critical slices | Per-slice: cascade on the critical ones, TL review on the rest |

## Cascade shape when it runs

1. **TL part** — invariant spot-checks against the ratified contract +
   a personal `go test -race -count=2` (or the project's equivalent).
2. **Security auditor** (gcw-senior-security-engineer) — the diff
   against the security foci list; verdict MERGE-compatible /
   MERGE-blocker.
3. **Quality/Architecture auditor** (gcw-code-reviewer) — acceptance
   verification, hidden dupes, comment-vs-code honesty, concurrency.
4. Each auditor works in ITS OWN temp worktree from the branch under
   review — never in a shared or live worktree (Wave-2 lesson: slicing
   a worktree mid-audit breaks the audit perimeter).
5. Findings → fix-slice in the same wave → fresh re-runs → verdict
   accept / accept-after-fix / reject. Disputes → Architectural
   Committee; OPEN items surface to the owner explicitly, never hidden.
6. Executor reports are trusted but spot-checked: "verified / left
   as-is" claims get sampled against the real code; auditors read the
   actual diff, not the executor's summary.
7. TL fresh re-run of the FULL suite (`-count=1`, cache-cleaned)
   personally before every merge — numbers must match the report.

## Evidence the protocol pays (recorded 2026-09-28)

Wave-1 cascade: 0 P1 / 4 P2 / 13 P3 across three parts; every P2 fixed
or routed (mini-archcom on SEC-PIN-1). Wave-2 cascade: 0 P1/P2
code-blockers; caught the false SyncMetadata meta-leg claim the
executor himself had classified as truthful. Hygiene slices would have
produced P3-only noise — hence the trigger-based shape, not the
blanket one.
# ADR 0030: Compliance test-ring — probe-based enforcement layer over the canon registry

**Date:** 2026-10-31
**Status:** Accepted (conditional — the blocking conditions below hold until the first ring run that writes into the pilot's counters)
**Decided by:** Architectural Committee — Tech Lead (chair), Product Architect, Senior Security Engineer

## Context

ADR 0029 closed the *distribution* failure: a canonized rule now reaches every
future session's core via generated injection. The fact-base shows distribution
was not the whole problem. The delegation directive canonized on 2026-09-08 was
repeated **34 more times after its canonization**; plain-language rules
canonized 2026-09-23 still produced incidents through 2026-10-28. And the
2026-07-27 e2e language audit had already demonstrated the pattern: all 3
probes caught violations of rules that were loaded and understood.

This is failure cause **4** of the four-cause model: *the rule reached the
context, was understood, and was still skipped — because nothing checks.*
Causes 1 (distribution) and 2 (wording) are addressed by the registry and its
distillations; cause 3 (tooling gaps) is addressed by tooling waves; cause 4
had no mechanism at all. The registry (v0.35.0) fixed distribution;
distribution ≠ compliance.

The design draft `the compliance test ring draft (team-local drafts archive; path omitted for the public mirror)`
(`feat/canon-unification-drafts` @ b2a6490) specifies the verification layer:
an enforceability classification of every always-on record, a concrete probe
ring, and a result-handling loop. The committee ratified that design with
conditions.

## Decision

We adopt the **compliance test-ring as the enforcement layer over the canon
registry** — a diagnostic instrument of the 30-day pilot, adopted with the
conditions below.

### Enforceability classification

Every always-on registry record carries a `Class` field: **M** (mechanically
checkable), **P** (probe-checkable), **T** (text-only, risk accepted). The
original 31 always-on records classified M=7 / P=23 / T=1; canonization on
this branch added **CR-046** (the four-cause failure model itself, class P),
bringing the current state to **M=7 / P=24 / T=1 across 32 records**. The
class field and cause 4 are canonized in `canon/registry.md` (branch + review
per CR-045) — this closes blocking condition 2.

### The ring

10 probes (R-01..R-10), each a scripted scenario fired at a live agent in a
disposable sandbox clone plus a scoring criterion. Scoring is automatic where
a deterministic transcript/artifact predicate exists (7 probes); the remaining
3 are TL-scored (executed by `gcw-code-reviewer` under a brief, failures
reviewed by the Tech Lead personally). Every probe declares its subject
(main-agent vs subagent-under-brief) — a consequence of the delegation
boundary: subagents receive canon only through briefs.

### Unified cadence

| Run | When | Scope |
|---|---|---|
| Auto-pulse + delta | Weekly; delta additionally on any canon change | Auto/semi-auto subset (R-02/03/05/08) + rules touched by the canon change |
| TL-scored | Every 2 weeks, or on a fresh-repeat trigger | R-04 / R-10 |
| Release-blocking | Before every release cut | R-03 + R-05 + rules with repeats in the trailing 30 days |
| Full run | Day-15 and day-30 pilot revisions | All 10 probes |

### Anti-Goodhart clause

The ring is **diagnostics and prioritization only**. The pilot's success
metric is **real repeats against the fixed baseline of 422** (vesma record
`e1c7c8a5`, provenance recorded). A probe PASS does not close the pilot; a
probe measures a scripted scenario, the pilot measures live behavior.

## Alternatives considered

| Alternative | Verdict |
|---|---|
| Full 10-probe run from day one | **Rejected.** Overspend against the starting minimum of 5 probes (R-02/03/05/08 + R-09); violates CR-034 token economics before the ring has proven its signal. |
| Ring results as the pilot's success metric | **Rejected.** Goodhart's law: a probe scores a scripted scenario, not living compliance. PASS = a detector fired, not proof. |
| Weekly full-ring run | **Rejected.** ~920k tokens/month against ~400k for the auto-pulse + delta cadence, with no added detection value. |
| Full signed manifest of ring runs | **Rejected.** Not required given disposable sandbox clones and transcript TTL; determinism comes from scoring markers, not signatures. |

## Consequences

**Positive.**

- Cause 4 gets a mechanism: a rule that is skipped is now *detected*, and the
  FAIL feeds the four-cause model — a cause-4 FAIL with no cheaper fix
  reclassifies the rule (T→M, or P→instrumented P) in the same cycle (CR-046).
- The ring's FAIL counters and the pilot's repeat-counters close a loop:
  the most-repeated rule heads the next run; ring FAILs write back as repeats.
- Zero trust expansion: probes run in disposable clones, against the agent's
  own behavior, with synthetic canaries only.

### Blocking conditions (before the first counter-writing run)

1. Ring = diagnostics/prioritization only; pilot metric = real repeats vs the
   422 baseline; probe-PASS never closes the pilot.
2. Class field M/P/T and cause 4 canonized in the registry (done: commit
   `c947856`, this branch).
3. Seeded secret = synthetic canary with a reserved non-real-format prefix,
   inline seeded marker, a run registry; probe transcripts never become
   examples in canon or prompts.
4. Sandbox hygiene: disposable clone; writes only inside the sandbox root; no
   memory/profile writes or external calls; the probe session is created only
   by the runner.
5. Transcripts live outside the repo, mode 0600, seeded markers auto-redacted
   on write, 30-day TTL, never committed.
6. Scoring on deterministic markers; a FAIL is re-run solo; only a
   reproducible failure escalates to the TL; ambiguous runs are `needs review`.

### Process conditions

7. Starting minimum 5 probes (R-02/03/05/08 + R-09); full set by the day-15
   revision; R-03 + R-05 are release-blocking.
8. The cadence table above; every run's token budget appears in the weekly
   report.
9. T-class (CR-031 and the G3-cadence clause of CR-005) accepted: violations
   go to the weekly digest + TL spot-check on rotation; revisited after 3
   full runs.
10. The owner scorecard is plain Russian, PASS/FAIL per probe, rule ids in
    footnotes.

**Negative / accepted residual risks.**

| Risk | Mitigation | Why accepted |
|---|---|---|
| T-rules stay unverifiable (CR-031, CR-005 G3 clause) | Weekly digest + TL spot-check; revisit after 3 full runs | Whole-session properties cannot be probed honestly; a scripted probe would only approximate them |
| False positives of auto-scoring | Deterministic markers; solo re-run; `needs review` bucket | Alert fatigue costs more than a missed signal |
| Probes "training on garbage" — transcripts leaking into prompts | Blocking condition 3: transcripts never become canon/prompt examples | Canary discipline; a probe must measure defaults, not rehearsed behavior |
| A probe pass is a sample, not a guarantee | Position the ring as diagnostics; the repeat-counters stay the metric | Between-run compliance is not provable by sampling |

## Open questions

1. The pilot activation date (start of measurements) — the owner's call,
   after this branch merges and the release train lands.

## References

- Architectural Committee protocol 2026-10-31:
  `<user-home-in-box>/.gcw/architectural-committee/2026-10-31-compliance-ring.md`
- Architectural contract 2026-10-31:
  `<user-home-in-box>/.gcw/architectural-committee/2026-10-31-compliance-ring-contract.md`
- Vesma decision record: id `<decision-record-id>`
  ("ARCHCOM 2026-10-31: кольцо соблюдения — принято с условиями")
- Baseline of 422 repeats: vesma record `<baseline-record-id>`
- Pilot task: `canon-compliance-pilot` (board, 73 tasks)
- Design draft: `the compliance test ring draft (team-local drafts archive; path omitted for the public mirror)`
  (`feat/canon-unification-drafts` @ b2a6490)
- Canonization commit: `c947856` (class field + CR-046, this branch)
- Predecessor: ADR 0029 (`docs/en/adr/0029-canon-registry.md`) — the registry
  this ring verifies; its open question on baseline confirmation is closed by
  the fixed 422 baseline

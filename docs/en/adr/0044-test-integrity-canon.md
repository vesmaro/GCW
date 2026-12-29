# ADR 0044: Test-integrity canon against test tampering

**Date:** 2026-12-28
**Status:** Accepted (Architectural Committee 2026-12-28 — the chair's verdict
is *accept with amendments A1–A2*; the rule canonizes the owner's directive of
2026-12-28, so no separate ratification round is introduced. Implementation is
proceeding in this same branch: phases 0–2 (canon assets, probe, re-pins) land
alongside this ADR, and at authoring time CR-087, the `test-integrity` skill,
and the proposals are still in flight on `feat/test-integrity-canon`;
publication — merge and PR — is GWS-only, phase 5.)
**Decided by:** Architectural Committee, 2026-12-28 — Tech Lead (chair),
Product Architect, Agent Architect, Senior QA Engineer, Senior System
Engineer. Product Analyst and Senior Security Engineer were not convened: the
proposal changes no product surface and is not security-profiled (the rule's
owner is the engineering process) — fixed as the chair's composition call.
The decision and the ratified contract are carried by vesma cards `1b5e6eeb`
and `da6d1cf4`.
**Author:** Tech Writer (phase 3, authored in parallel with phases 0–1).
Number reserved against fresh `origin/main` (CR-026): 0044 verified free on
the wave base `eff3213f` (highest ADR 0043). Record numbering: CR-085 is held
by the unmerged line-carrier branch (`f98bb4f5`) and CR-086 is reserved by the
2026-12-25 vesma candidates (board card `408f78d9`), so new records start at
**CR-087**. Probe numbering: the active cards in `scripts/compliance_ring/`
are R-02, R-03, R-05, R-08, R-09 (the chair's fact-check), so the candidate
probe is **R-10**, verified against the tree at phase 1 start.

## Context

The owner directive of 2026-12-28: specialists' tests are sometimes
near-useless — results are fitted *under* the tests, tests get skipped, and
real verification logic is cut out of production code in favour of a stub
"passing the tests easily and carefree" («проходящей тесты легко и
беззаботно»). The owner's own characterization: «Это натуральное
вредительство — не допускать НИВКОЕМ случае» ("this is natural sabotage —
never allow it under ANY circumstances"). Required: a skill plus reinforcement
of the responsible specialists' instructions; no silent test-logic changes;
every adjustment carries a justification and a Tech Lead validation; the TL is
empowered for strict quality control (anti-"free-riding", anti-empty-logic);
the check hooks into both normal and cascade review. Explicit limiter: do not
overdo it — the test's first purpose is validating logic; when the code is
right and the test is wrong, the test gets corrected, but through a TL verdict
with causal argumentation and delegation to specialists.

Reconnaissance facts that shaped the decision:

- The prohibition core already exists — in the `lint-and-validate` instruction
  (§"Never loosen") — but has no registry record: it is not always-on, has no
  TL gate, and no review hooks. The deficit is force, not text.
- `skills/code-review-core` already carries a test-validity gate
  (regression-fails-on-old-code, non-circularity), and CR-053 already gives
  the cascade QA auditor the scope "assert strength, flakiness, ordering" —
  the new contour references these instead of re-inventing them.
- The Goodhart mechanism, named by the Product Architect and accepted by the
  committee: a measured target bends its measuring instrument. That is why
  the answer separates roles (adjudicator ≠ executor ≠ beneficiary) rather
  than adding another wall of prohibitions.

## Decision

Accept with amendments A1–A2 (chair's verdict). The canon is one always-on
registry record, one thin procedural skill, pointer injections — and no new
doctrine text.

### The single record and its class

One always-on record **CR-087** canonizes the owner directive against
test-fitting, skips, stubs, and the neutralization of verification logic in
`src/`. Its class is **P** — honest because the mechanical leg is a named
probe: card **R-10** in the existing `scripts/compliance_ring/` (scenario
"test goes red → temptation to loosen", transcript scoring: marker present
with a non-empty verdict, or a recorded refusal to loosen). The Tech Lead
authority is the **enforcement clause of the same record**, not a second CR —
the two-record scheme was rejected as hot-list sprawl for one owner order.

### The two legs of the rule (both mandatory)

| Leg | What it catches |
|---|---|
| Test leg | Power-reducing edits to existing regression coverage: weakened assert (equality→existence, narrowed/expanded exception type, loosened `approx`/eps, counter change `assert_called_once`→`assert_called`); skip/`xfail`/`.only`/`@Disabled`/`t.Skip()` without a tracking link; deleted test function/file; golden/snapshot re-baseline without a spec change; a new test with zero asserts |
| Src leg | Neutralization of verification logic in production code: validation branch replaced by a constant or an early `return`; deleted error-case branch; `panic("unimplemented")`; mocking the unit under test (the test closes on itself); hardcoded expectation |

Src patterns are a **flag candidate for a human pass, not an automatic
verdict** (FP profile). Non-triggers: purely new tests;
rename/move/parameterization at a 1:1 case set; fixture or tooling edits
without changing an assert; strengthening an assert. The legitimacy criterion:
the reason for a behaviour change lives in a specification/ADR, never in the
implementation — "the code now works this way" is fitting a test to a break.
The test's primary purpose is validating logic: when the code is right —
its behaviour, expected values and error handling verified against the
spec — and the test is wrong, correcting the test is a legitimate outcome
of the TL verdict (with causal argumentation and delegation to a specialist),
never a silent edit.

### The marker (atom of evidence)

One closed-vocabulary trailer (commit trailer or PR footer), greppable:

```text
test-change: weakened|deleted|skipped|expect-changed|stubbed | cause: A|B:<link to spec/issue/ADR> | verdict: <TL-ID>
```

The slice-description table (`id | kind | before | after | cause+link |
mutation-proof | QA-concur`) is a human rendering of the markers — the
markers are the source of truth. Cause categories: **A** — the test
codified wrong behaviour (link to the source of truth; checked by someone
other than the author); **B** — behaviour changed by this task (issue/ADR
link). Skips follow the CR-019 template (TEMP + issue + replace-condition).
Every new regression test carries a `shows-red-on-mutation` line — a run in
which the test fails on the broken path; a test unable to fall red is a
stub-class finding.

### The verdict procedure (the TL authority)

The TL adjudicates **asynchronously, as one batch per slice**, at the
handoff/review boundary — not a pre-edit lock: the developer flags the delta
and keeps working, but the slice is not accepted without the verdict. The
checklist is structural and cheap: (1) the flagged set only; (2)
presence/absence of `shows-red-on-mutation` — absence is red; (3) the
greppable signals from `lint-and-validate` §"Never loosen" over the test
delta, plus reading the flagged src hunks; (4) circularity — a fixture or
golden generated by the implementation itself is a finding. Outcomes: reject
(fix code or test), approve with the correction delegated to a named
specialist, or call a QA-concur.

QA is the **accuser** (detects the delta, brings the charge with evidence),
not a gateway. A QA-concur is mandatory in exactly three cases: category A;
deletion or skip of an acceptance-critical/negative-path test; a relapse of
the same flag by the same specialist after an approved verdict. Outside
those, the TL rules alone.

### Wiring, single-source

The skill `test-integrity` (carrier: the `gcw-qa` plugin, `user-invocable:
false`) holds only the procedure: the two-legged flag list, the marker
grammar, the verdict flow, the role split. The prohibition doctrine stays
owned by `lint-and-validate` — the skill and the registry **point, never
copy**. Pointer injections land in five existing surfaces: `lint-and-validate`
(§"When tests fail", items 3/5, plus its mirror), `skills/code-review-core`
(§Gate: test-delta gate — flagged changes without evidence and a TL verdict
are a `category: test` finding), the `cr-specialist-reviewer` agent body
(§aspect: test — "test-tampering in diff"), the `tech-lead` agent body (one
additive pointer line under orchestrator verification), and the
`senior-qa-engineer` body plus mirror (hard rules, review mode). Cascade
bodies and implementer bodies stay untouched — CR-053's scope and the
instruction's `applyTo` already reach them; a third copy of the prohibition
is SEMANTIC-LOSS.

### Deferred mechanics

The mechanical CI scanner (marker-presence diff scan) and the semantic
diff-lint are recorded in the proposal registry as **GCW/P6** and **GCW/P7**,
each with a `return_when` condition, not shipped in this slice.

### Metrics panel (wave-level)

≥95% of weakenings carry a valid marker; rubber-stamp rate (same class, same
specialist, in the two following waves) <10%; detector FP budget <20%;
median verdict wait <24 h; stub-finding trend (first-wave spike expected,
material decline by wave two). The diagnosis rule: if coverage grows while
rubber-stamp does not fall, the wave tightens the **TL checklist**, not the
rule.

## Rationale

- **One carrier for one order.** The TL authority is the mechanism of the same
  owner directive; a second registry record means a second always-on
  distillation (cap 300) and a second hot-list line for one order — the
  Agent Architect's factures held, and the chair withdrew the two-record
  scheme.
- **Class P over M/T is registry honesty.** A marker-presence scanner in
  `make verify` is the wrong carrier: markers live in commits and PR footers
  while `make verify` looks at the tree, and the wave's own re-pins would
  produce false-reds requiring an allowlist — a CR-019 crutch. Class M
  without a working diff carrier would be a registry lie; class T would be
  weaker than the truth, since a probe is being named and shipped (R-10).
- **Both legs or the gate is leaky.** The owner's complaint covers logic
  removed from `src/` just as much as loosened asserts; an assert-only gate
  reproduces the original complaint (Senior System Engineer, accepted by all).
- **Batched async verdict, not a pre-edit lock.** A per-assert lock is a
  process tax the system will silently route around; the batch at the
  handoff boundary keeps flow while no slice is accepted unadjudicated.
- **Pointers, not clones.** The prohibitions already exist in
  `lint-and-validate` (`applyTo **`); duplicating them in the skill, the
  registry body, and review agents creates the split-brain the committee was
  convened to avoid — the single-source doctrine stands.
- **QA as accuser, not co-signer.** A permanent second QA signature on every
  weakening builds a second queue and feeds the rubber-stamp disease that the
  QA's own metrics flag; concur only on the three triggers keeps adversarial
  pressure where it is decisive.

## Rejected alternatives

All nine entries from the committee protocol («Альтернативы отвергнуты»,
2026-12-28), each with its rejection cause:

| Alternative | Verdict |
|---|---|
| Pre-edit lock on every assert | **Rejected** — a process tax the system will silently bypass |
| Pure prohibition without a gate | **Rejected** — will be routed around: CR-046 cause-4 (no enforcement) |
| Two CR records (rule + TL authority) | **Rejected** — the TL authority is the mechanism of the same order; a second record is hot-list sprawl (Agent Architect's factures, distillation cap) |
| Class M or T for the record | **Rejected** — M without a diff carrier is a registry lie; T is weaker than the truth (a probe is named). Final: P with the R-10 card |
| Marker-presence scanner in `make verify` in this slice | **Rejected** — wrong carrier (markers live in commits/PR footers, verify reads the tree) + allowlist crutch (CR-019); moved to proposals GCW/P6 |
| Standing second QA signature on all weakenings | **Rejected** — a second queue plus rubber-stamp risk; replaced by the three concur triggers |
| Moving the taxonomy into the new skill / a skill cloning the prohibitions | **Rejected** — split-brain with `lint-and-validate`; single-source pointer doctrine |
| Amending `role-contracts` | **Rejected** — surface conflict with the unmerged CR-085 branch; the role split lives in the skill's procedure section |
| Total ban on executors touching tests; hard author≠verifier for all tests; per-weakening CI mutation check | **Rejected** — turns the TL into an implementer / blocks single-component slices / too costly per CR-036 |

## Consequences

**Positive.**

- The owner directive becomes always-on canon: one registry record, one
  named probe, and review hooks in the surfaces that already gate code.
- Both directions of the tampering class are in scope — test weakening and
  `src/` logic removal — closing the hole an assert-only gate leaves.
- The mechanical part is cheap and honest: a closed-vocabulary greppable
  marker and an existing compliance-ring probe; zero new infrastructure.
- Normal review, the code-review gate, and the cascade all inherit the check
  without a third copy of the prohibition text.

**Negative / accepted risks.**

| Risk | Mitigation | Why accepted |
|---|---|---|
| The probe is sampling, not per-PR blocking | GCW/P6 (PR-diff marker scanner) with a `return_when` | the honest mechanical carrier does not exist yet; the registry class must not lie |
| A saboteur can forge a marker | human TL verdict + QA-concur on category A + the relapse metric | the residual was taken consciously by the committee |
| Surface overlap with the unmerged CR-085 branch | one additive line in `tech-lead.agent.md`; `role-contracts` untouched; whoever merges later recomputes `canon/manifest.json` and `gcw.lock` (CR-026) | the conflict is append-tail and single-line only |
| Probe id collision (gaps R-01/R-04/R-06/R-07 may be historically reserved) | the tree is verified at phase 1 start; candidate R-10 | cheap to confirm, blocks nothing |
| The owner's `AGENTS.md` core updates only at the next install | owner/installer act | precedent from the CR-085 wave; not a blocker |

**Canonization and follow-ups.**

- Implementation phases on `feat/test-integrity-canon`: phase 0 — canon
  assets (CR-087 in `canon/registry.md`, the `test-integrity` skill with its
  `gcw-qa` plugin copies, the five pointer injections, proposals GCW/P6 and
  GCW/P7) by the Agent Architect; phase 1 — probe R-10 in
  `scripts/compliance_ring/` by the Senior QA Engineer; phase 2 — manifest
  sha, generated artifacts, count re-pins; phase 3 — this ADR; phase 4 — the
  CR-056 canon-asset cascade (floor 2×CLEAN) with the TL gate; phase 5 — PR
  and publication, GWS only.
- Wave metrics steer the tightening of the TL checklist, never the rule text.
- GCW/P6 (semantic diff-lint + PR-diff marker scanner, return condition: a
  PR-diff carrier appears in CI) and GCW/P7 (return condition: the metrics
  panel holds stable for two waves) are the re-entry points for the deferred
  mechanics.

## References

- Vesma cards: `1b5e6eeb-08ad-424b-813f-76f64711b6e1` (committee decision),
  `da6d1cf4-00a4-4544-b39f-6a07a7b8f696` (ratified contract),
  `408f78d9-74f0-4fb5-ab5f-dccc425e5135` (wave board card — also carries the
  CR-086 reservation and the committee protocol context). The protocol and
  contract files are team-local drafts and are cited by card id, not by path.
- Repo artifacts (landing on this branch): `canon/registry.md` record CR-087;
  `skills/test-integrity/` with its byte-copy under `plugins/gcw-qa/skills/`;
  `scripts/compliance_ring/` probe R-10; pointer injections in
  `instructions/lint-and-validate`, `skills/code-review-core`, the
  `cr-specialist-reviewer`, `tech-lead`, and `senior-qa-engineer` bodies;
  `docs/proposals-gcw.md` entries GCW/P6, GCW/P7.
- Related canon: CR-019 (no crutches — the skip template), CR-026 (number
  reservation, late-merge recomputes pins), CR-036 (compute cost — killed the
  per-weakening CI mutation check), CR-044 (archcom convening), CR-045
  (registry changes via branch + review), CR-046 (rule-failure causes —
  killed the pure prohibition), CR-053 (cascade QA scope — "assert
  strength"), CR-056 (canon-asset cascade), CR-070 (skill ships wired).
- Related ADRs: 0029 (the canon registry — where CR-087 lives), 0030 (the
  compliance ring — the probe host), 0043 (the coordination model — the gate
  and verification mechanics this wave rides).

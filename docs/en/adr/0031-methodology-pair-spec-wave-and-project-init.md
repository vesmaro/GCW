# ADR 0031: Methodology pair — spec-wave amendments (CR-048) and the project-init pipeline (CR-049)

**Date:** 2026-11-04
**Status:** Accepted
**Decided by:** Architectural Committee — Tech Lead (chair), Product Architect, Product Manager, Tech Writer, Agent Architect

## Context

The client-platform UI specification wave (internal client platform, 2026-11-03/04) proved the
one-wave methodology in practice: 7 spec sections + 4 ADR drafts produced by
an 8-lane position-first working group, with 8 independent domain audits
catching section seams BEFORE the owner gate. Task GCW-003 drafted that
practice into canon (CR-048).

The same week, task GCW-004 researched how a NEW owner-voiced idea should
reach a specification at all (12 fetched / ~45 corroborated sources —
`/tmp/gcw-m2-research/report.md`). The research converged with the spec-wave
draft on one seam: **a spec wave needs a ratified core to exist, and a new
idea has no such core yet.** Something must produce the core — owner answers,
an approved MVP cut, a module map — before the wave machinery can consume it.

The committee therefore decided the two methodologies as ONE pair at one
session: amend the spec-wave draft (accept-after-fix, five amendments), and
adopt the project-init pipeline (adopt-with-changes) whose job is to produce
exactly that handover artifact. One committee session, one interface decision,
one implementation wave (branch `feat/project-init-pipeline`) — one ADR.

## Decision

### 1. Spec-wave (CR-048): accept-after-fix, five amendments

1. Working-group composition stays situational, bounded by two rules: a
   domain in scope but NOT convened is named in the convening protocol with
   the reason (a decision, not an omission), and critical-class domains —
   authn/authz, the public-facing perimeter, data-boundary surfaces — are
   never dropped.
2. Audit merge: several domains may share one auditor only when the domains
   are orthogonal; sections that cross-reference never share an auditor
   (overlapping findings from two heads = the seam signal); the verdict is
   issued per section; the merge is recorded in the wave protocol; the
   author never audits their own text.
3. Draft print is an explicit OPTION for large specs — marked DRAFT,
   team-local, never an approval artifact.
4. The boundary with init: the **ratified core** is a named handover
   artifact — the owner-answers form + the owner-approved MVP cut + the
   module map with work packages; spec-wave stations 3–4 are satisfied by
   the init pipeline's artifacts, station 4 runs in delta mode.
5. The registry snapshot asserts are replaced by a generic triple invariant
   (ID continuity / record shape / no dangling CR references) — invariants,
   not position pins.

### 2. Project-init pipeline (CR-049): adopt-with-changes

Five stages, with per-stage owner-question filters:

- **Stage 0 Idea.** The team fills a ~5-field intake card from the owner's
  words; the owner fills no forms. Gate G0 = go / needs-clarification /
  kill — the verdict is prepared by the team, the owner confirms a kill of
  his own idea, and go of small initiatives is executed by the team.
- **Stage 1 Concept.** PR-FAQ + mandatory top-3 failure reasons + an
  MVP-cut draft; Product Architect owns. The target-group panel triggers
  when an external user/stakeholder exists or success metrics depend on
  their behavior. ≤2 owner questions, owner-only domains only.
- **Stage 2 Clarification/ratification.** The spec-wave station-3 question
  form: blocking minimum, every question with a recommendation and the
  price of error; an RFC is optional by trigger (canon/architecture/
  cross-project-contract change; the fast path bypasses it). Cap: more
  than 5 open questions at the gate = concept defect, back to stage 1.
  Gate G2 = the ratified core assembled.
- **Stage 3 Spec.** The spec-wave sequence over the core; GOST 34.602-2020
  discipline — 10 sections, none dropped, «требования не предъявляются»
  ("no requirements apply") written explicitly, plus non-goals and
  alternatives; EARS acceptance; the GOST requirement-quality criteria
  (single meaning / consistency / feasibility / verifiability /
  unambiguity) as the spec gate.
- **Stage 4 Decomposition.** Design → tasks → board; Tech Lead +
  task-manager; spec↔tasks convergence.

Committee additions (adopt-with-changes):

- The five-condition fast path 0→3: ≤1 user-visible surface, ≤2
  design-blocking open questions, no new external contract, reversible
  without data migrations, appetite ≤1 wave — plus a one-line «why small»
  log and a one-page spec cap; outgrown in flight = mandatory upgrade,
  a rule and not a shame.
- The kill-path with a visible graveyard on the task board.
- Delta-mode re-entry: a spec defect found in implementation re-opens
  stages 2–3 as a delta, never a full re-run.
- The artifact-serves-the-gate guard: an artifact with no consuming gate
  is cut.
- Stage ownership with no TBD.
- Two health metrics: share of initiatives reaching stage 3 without
  repeated owner questions; time idea → verdict — counted from the board
  during operation, not an automatic gate.

### 3. Form factor: no new plugin

One instruction (`project-init-pipeline`) + extensions of existing skills
(docs-style-guide plain-language checklist; tpl-spec EARS form and GOST
mapping appendix; one acceptance line in report-forms) + binding lines in six
agent bodies (Chief of Staff routing, Product Manager, Product Architect,
Tech Lead, Tech Writer, Analytics Lead). CR-049 ships **Always-on: false** —
the hot-list criterion is not met; the path to true runs through CR-046.
The «initiator agent» would duplicate Tech Lead orchestration with 6–8 new
entities and no proven load.

### 4. Standards verdicts

| Standard | Verdict | Where it lives |
|---|---|---|
| ASD-STE100 | adopt-with-changes | 13 structural rules (9 universal + 3 RU + 1 EN) in docs-style-guide; the approved-word dictionary is NOT copied (CC BY-NC-ND); enforced through the report-forms document acceptance checklist; hedging in owner reports stays allowed (STE does not govern risk statements); a rule with zero applications over a cycle is a removal candidate |
| Diátaxis | adopt | type test: skill = how-to, registry = reference, methodology = explanation, onboarding = tutorial; reports/ADRs/gate artifacts sit outside the four types |
| GOST 34.602-2020 | adopt-with-changes | internal spec discipline: the 10-section checklist, the explicit «требования не предъявляются», the requirement-quality criteria (single meaning / consistency / feasibility / verifiability / unambiguity) as the spec gate; full render for external RF-client contours via the tpl-spec mapping appendix; software products take the 19.201-78 mini-form; a separate GOST template = lazy canonization |
| EARS | adopt | functional acceptance form in tpl-spec — English keywords WHEN/WHILE/IF/WHERE, verb «ДОЛЖНА»; non-functional criteria fall back to the GOST quality criteria |
| S1000D | adopt the principle | «rules as data», bounded by CR-046: a rule becomes data only after its own FAIL with cause 4 |
| ISO 24495-1 | adopt | «found / understood / used» as the gate for user-facing documentation (the reader test) |
| ATA iSpec 2200 | **reject** | SGML legacy, aviation-specific; the controlled-vocabulary idea is covered by the STE rules + a per-project glossary |

## Alternatives considered

| Alternative | Verdict |
|---|---|
| A `gcw-initiator` plugin with an «initiator» agent | **Rejected** — 6–8 new entities; the orchestrator duplicates the Tech Lead; the load is unproven |
| A separate `plain-language-style` skill | **Rejected** — two competing style houses = canon drift; the rules live in docs-style-guide |
| A style section inside `project-init-pipeline` | **Rejected** — style is horizontal; tying it to one methodology cuts its coverage |
| A seventh report-forms template for GOST now | **Deferred** (lazy canonization) — an empty template is dead canon; the tpl-spec mapping appendix makes the future render mechanical |
| Lint infrastructure (Vale) before first real use | **Rejected** — environment change without a consumer; the CR-046 boundary |
| Copying the STE approved-word dictionary | **Rejected** — CC BY-NC-ND forbids derivatives; structure only |
| ATA iSpec 2200 as a source standard | **Rejected** — see the verdicts table |
| Mandatory Lean Canvas at stage 0 | **Rejected** — its cost before the first gate would turn «go» into the default; the intake card replaced it (a full Lean Canvas is a Stage-1 full-path tool only) |
| Hard «1 domain = 1 auditor» and registry snapshot asserts | **Replaced** — orthogonality rule with per-section verdicts; generic invariants instead of position pins |

## Consequences

**Positive.**

- A new idea now has a bounded road to a spec with per-stage question
  budgets: the owner is never a form-filler, the team classifies and returns
  a card, and engineering questions with a ready recommendation never reach
  the owner (CR-038 boundary, now enforced structurally by the filters).
- The seam between «an idea exists» and «a spec wave can run» is closed by a
  named artifact — the ratified core — consumed bilaterally by both
  methodologies.
- Style enforcement rides the acceptance point consolidated documents
  already pass (report-forms), so the 13-rule checklist needs no new
  infrastructure and shrinks by evidence (the zero-application kill rule).

**Negative / accepted residual risks.**

| Risk | Mitigation | Why accepted |
|---|---|---|
| The pipeline erodes into «process for process's sake» | Question filters, the fast path, the artifact-serves-the-gate guard, the two health metrics | Rules without a consumer get killed (committee precedent) |
| Two question-form variants drift (init vs spec-wave) | One handover artifact; mutual CR-048↔CR-049 references; the init form reuses the spec-wave station-3 shape | The seam is contract-checked |
| The style checklist is not applied | Enforcement through the report-forms acceptance gate + the kill rule at zero applications | It rides a point documents already pass |
| A full GOST template is needed suddenly | The mapping appendix is already in tpl-spec — the render is mechanical | Lazy canonization lifts immediately at the first external RF spec |
| The methodology does not live (no practice) | Routing lines in six role bodies («owner voiced an idea» → pipeline); the next new initiative is the shakedown run | Wiring instead of a new entity |

## Open questions

No blocking questions. For the owner's information: iSpec 2200 is rejected
(reasoning in the protocol); the methodology assumes the owner fills no
forms — the team's first response to «у меня идея» is the intake card plus
one classification line.

## References

- Architectural Committee protocol 2026-11-04:
  `<user-home>/.gcw/architectural-committee/2026-11-04-gcw-methodologies.md`
- Architectural contract 2026-11-04:
  `<user-home>/.gcw/architectural-committee/2026-11-04-gcw-methodologies-contract.md`
- Vesma decision record: id `9ef33188` ("archcom-gcw-methodologies-2026-11-04")
- Research report (GCW-004 phase 1): `/tmp/gcw-m2-research/report.md`
- Registry records: CR-048 (spec-wave, as amended), CR-049 (project-init
  pipeline) — `canon/registry.md`
- Contract texts: `.github/instructions/spec-wave-methodology.instructions.md`,
  `.github/instructions/project-init-pipeline.instructions.md`
- Predecessor: ADR 0030 (`docs/en/adr/0030-compliance-ring.md`) — the
  enforceability classes and the CR-046 cause model referenced by the
  rules-as-data boundary
- Tasks: GCW-003 (spec-wave canonization, merged in v0.38.0), GCW-004
  (this branch `feat/project-init-pipeline`)

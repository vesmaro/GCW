# ADR 0045: Developer org structure and code-quality accountability

**Date:** 2026-12-28
**Status:** Accepted (Architectural Committee 2026-12-28 — the chair's verdict is
*accept with amendments B1–B4*; the canon implements the owner's directive of
2026-12-28, so no separate ratification round is introduced. Implementation is
proceeding in this same branch: the canon wave (instruction, `org-structure.yaml`,
four agent bodies, the `dev-self-check` skill, registry records) is in flight on
`feat/dev-org-quality-canon` while this ADR is authored; publication — merge and
PR — is GWS-only.)
**Decided by:** Architectural Committee, 2026-12-28 — Tech Lead (chair; L2
line-carrier), Product Architect, Agent Architect, Senior System Engineer (the
controlled side and future backend group lead), Senior QA Engineer, Model
Manager. Senior Security Engineer and Analytics Lead were not convened: the
proposal adds no new security-surface CLASS — the grant delta (SSE →
`implementer` with `browser`, four leaves on `web`+`execute`+`edit`) is
reviewed by the CR-056 Security leg — and the metrics panel follows the line-A
precedent — QA plus Product Architect, Tech Lead as arbiter (the chair's
composition call). The
decision and the ratified contract are carried by vesma cards `85360937`
(Full ID: `85360937-c8a0-478b-ac35-cfaf4b00c11e`) and `fd931c11`
(Full ID: `fd931c11-a045-41d1-9ff1-ec404b5639b5`).
**Author:** Tech Writer (leg 4 of the contract's plan). The registry, CHANGELOG
and README surfaces are maintained by the implementation legs, not this
document. Number reserved against fresh `origin/main` (CR-026): 0044 landed
with line A (`3dd76955`, v0.57.0); 0045 verified free on the original wave base
`eff3213f` and re-verified at the P4 rebase.

## Context

The owner's problem statement: at the development stage nobody is accountable
for elementary code quality; the Senior System Engineer is used as the single
implementer; trivial defects drown the top cascade — the owner's
characterization «тьма ошибок на всех уровнях» ("a darkness of errors at every
level") produced endless review waves. The directive (line B of the two-line
wave of 2026-12-28, tracked as issue #134): build a developer organization —
roster, org hierarchy, group-lead accountability, a self-check skill — and
bring a slice to a clean cascade in about two waves.

Mid-session the owner sent a framing correction through the L1 coordinator,
adopted by every member without a verdict change: the **org staffing
structure is the primary, permanent backbone**; CR-084's session levels are
the runtime transport fitted into it, not a replacement axis. An org role is
constant; L1/L2/L3 are its instantiations.

Reconnaissance facts that shaped the decision:

- **The leaf profile has no `agent` tool.** Verified by the Senior System
  Engineer: `implementer-backend` cannot spawn — so "leader ≠ leaf" can be
  made mechanical by the profile, but a group-lead contract is unimplementable
  without deciding the leader's profile (committee critique seam S1 — the
  deadlock — resolved by the chair as amendment B3).
- **The tier dilemma is false.** Model policy v5 resolves `strong-coding`,
  `fast` and `cheap` to one model chain — all four developers may sit at
  `strong-coding` at no extra per-call cost; token cost is number of calls
  (CR-034), so the economic lever is delegation share, not tier.
- **Line A in flight at ruling time.** CR-087 / ADR-0044 (test-integrity)
  were landing into the same repo from the same base; the composition seam
  (S5) had to be decided, not deferred — line A later landed first
  (`3dd76955`, v0.57.0).
- **The empty-hierarchy precedent.** ArchCom 2026-12-10 / ADR-0040 (org v2)
  rejected structure without its own observable decision — cited directly
  against a fourth command level.

## Decision

Accept with amendments B1–B4 (chair's verdict). The canon is: the org staff
structure as the primary accountability backbone; CR-084 remapped onto it via
a generated mapping; a demand-bounded roster of four language-developer
workers; group-lead guarantees signed into a machine-parsable evidence pack;
and two registry records, CR-088 and CR-089.

### The org staff is the primary backbone

Staffing levels: **department → division → group**, with a named quality
responsibility zone at each level (the canonical table lives in the
`agent-org-structure` instruction; this is the ratified shape):

| Level | Holders | Quality-accountability zone |
|---|---|---|
| Department | Owner (customer, outside the staff), Tech Lead/CTO, Product Architect, ArchCom (advisory) | quality policy and canon; final wave acceptance; arbitration of repeat guarantee breaches; nobody here writes code |
| Division | Engineering (head: TL), Design (Design Lead), Product (PM/PA), ML | quality throughput: wave budget per slice, demand distribution across groups, signature of inter-group seams, escalation of chronic breaches |
| Group | Lead is a senior: SSE (backend — python/go/rust leaves), Senior Frontend (frontend — ts leaf); DBA/QA/SRE groups are frame, unstaffed by this slice | clean code before upper review: evidence-pack signatures, group escape rate, reporting to the division |
| Executor | language-developer (python/ts/go/rust), worker pools | self-check against the checklist; green-by-fix; pack completeness; the right to refuse work without acceptance criteria |

**Separated-signers invariant** (the org version of CR-087's "adjudicator ≠
executor ≠ beneficiary"): on one slice, the executor, the group-gate signer,
the accepting TL, and the cascade reviewer are four different org roles.

A fourth command level ("division deputy") was rejected unanimously; reopen
triggers are recorded in the machine source (`org-structure.yaml`,
surfaced in the instruction): more than two groups per signing senior, or
inter-division contention over an executor that survives a wave. The term "guild" is withdrawn from the canon vocabulary: cross-language
freshness and aux-language norms belong to assets that already have a legal
carrier — the `dev-self-check` skill and `stack-profile` — because a separate
horizontal instantiation would create a duty without a carrier, against the
CR-088 rule below.

### CR-084 is runtime transport: the mapping

The three-level session model (ADR-0043: L0 owner / L1 coordinator / L2
line-carrier / L3 subagent) is unchanged; it becomes the transport layer of
the org frame. The mapping — org role | agent (runtime handle) | group |
division | session level (CR-084) | runtime kind | tool profile |
duties→grants — lives as a **generated managed block** in the always-on
instruction `agent-org-structure` (amendment B2):

- **Machine-readable source of duties:** the root `org-structure.yaml` —
  role → duties (each naming the grants it requires) → runtime instantiation
  → profile. Markdown-table parsing was rejected by both proposing members:
  YAML is the source, the table is a build artifact.
- **Regen guard:** `scripts/gen_org_mapping.py --check` wired into
  `make verify` keeps the instruction's table byte-equal to the source.
- **Executability test:** duties(role) ⊆ grants(profile), checked against
  `tool-profiles.yaml` and the agent frontmatters — a leaf carrying a
  dispatch duty fails red. This is the CR-088 rule: **no duty without a
  legal runtime instantiation** (a duty without a grant is CR-046 cause 3,
  fixed in the same cycle).
- Fixed rows of the decision: the TL is the department's L1 function and an
  L2 on its own line (the known double-role tension is solved by staffing —
  acting deputy for a wave); group leads are L3 per task or L2-carrier per
  wave — signing authority does not depend on the level; language-developers
  are L3 only and never carry L1/L2 (no signer mandate); the ArchCom sits
  outside the levels (advisory, convened); borrowing the ts leaf runs
  through `runSubagent` by the surface rule — the surface owner signs the
  guarantee (UI work → Frontend lead, backend non-UI → SSE).

`role-contracts` gains routing lines only; the instruction is the canon home
(the Agent Architect's placement, by the CR-084 precedent).

### Four language-developer workers

Roster: **python, ts, go, rust** — workers under group leads. The backend
group holds python/go/rust, the frontend group holds ts. Carriers follow the
departments: plugin `gcw-engineering` (+3 bodies), `gcw-frontend` (+1).

Frontmatter contract (the `cr-refactorer` precedent): `user-invocable:
false`, `tier: 2`, `model_tier: strong-coding`, `tool_profile:
implementer-backend` — the leaf profile has **no `agent` tool**, the
mechanical anti-relay; leaf uniformity on `implementer-backend` is directive
(the Agent Architect rejected splitting the ts leaf onto the leader profile).

The bodies share one frame — only the language block differs. Each body:

1. *EXTRA*-expertise in the target language: responsibility domain and
   toolchain map (ruff/mypy/pytest · eslint/tsc/prettier · golangci-lint/vet
   · clippy/fmt) — concrete commands live as `stack-profile` assets, the
   body references them; the freshness duty (verify currency before choosing
   a dependency or pattern) points at `dev-self-check` norms.
2. Cross-language literacy: stack seams, reading foreign diffs, design
   discussion participation.
3. Aux languages (json/yaml/xml/toml/html/css/sql/markdown): a pointer line
   to the `dev-self-check` norm — no embedded block (amendment B1; byte
   drift is forbidden).
4. A mandatory line: before handoff, run `dev-self-check`, emit the pack per
   the `self-check: v1` grammar with all `check:` fields from the closed
   vocabulary (wire-or-marked, CR-070).
5. Role obligations per the role-contracts frame: duties (implement against
   the approved brief/interface, tests, self-check, pack) plus hard denials
   (architecture → group lead; UI acceptance → Frontend lead; schemas → DBA;
   formal review → Code Reviewer); 15–25 lines, ≤8 denials.
6. Routing upward goes to the group lead (the signer) only — never to the TL
   directly, never to external parties.

**Java is the visible deviation, accepted in the open:** the roster is
demand-bound, not fashion-bound. A new language is added by the ADDITION
TEMPLATE (clone the body frame — language block only; extend
`org-structure.yaml`, the plugin manifest, directory, ratchets) triggered by
a charter/roadmap demand or ≥2 unroutable requests per month, board-fixed.
A convergence trigger cuts the other way: if body texts coincide by more
than 80% (wave-2 artifact), the roster collapses to one parameterized
developer.

### The leader channel and the leader guarantee

**Channel.** Leader→leaf dispatch is `runSubagent` plus a board claim
(CR-064) — not A2A, and **no a2a cards** for leaves (unanimous): a leaf is
not a session, so there is no A2A addressee; a card would route around the
separated-signers invariant; the card generator keys on `user-invocable`
(cr-refactorer / ts-repro-tester precedent) — zero cards, generator-verified.
An accepted residual: the leaf profile still holds the `a2a-orchestrator/*`
grant; its defense-in-depth removal at the next touch of
`implementer-backend` is recorded as a trigger item in the machine source
(`org-structure.yaml`, `leaf_a2a_grant_removal`, surfaced in the
`agent-org-structure` instruction).

**Leader profile (amendment B3, chair's tiebreak over the 2:2 deadlock).**
The Senior System Engineer moves to the existing `implementer` profile; a
dedicated `implementer-lead` profile is deferred. "Leader ≠ leaf" is
canonized by the duty table and the leaf profile's missing `agent` — not by
a profile name. Return triggers, recorded in the machine source
(`org-structure.yaml`, surfaced in the `agent-org-structure` instruction):
a panel or audit requires taking `browser` away from a backend leader; the
`implementer` cap is breached; the number of leader roles grows. Price on entry: the
profile inventory (cap records, memory fragment 9→10, matrix, snapshot).
The dissent is recorded in the protocol: SSE and PA preferred the minimal
dedicated grant immediately.

**Charter amendment.** `senior-system-engineer` (plus its carrier mirror)
and, symmetrically, `senior-frontend-developer` gain a `## Group Leadership`
section: delegation default (typical implementation, tests, mechanical
refactors go to leaves); personally kept — idempotency/retry/concurrency,
validation boundaries, public contracts, framework and spikes; the
<20-line/<15-min rule stays a personal practice, not a contract line;
escape-hatch doctrine mirroring the TL's D503/D408/D451 with an escape
counter and exit criteria; recovery after an executor's death is CR-018
continuation, **not** an escape; reporting to the TL about the group. Visual
acceptance remains the Frontend lead's personal gate (`browser` is already
in his grant).

**The guarantee.** The lead signs every slice's evidence pack with a
`leader-sign:` line (org role, agent slug, transport, rerun verdict, tree
anchor) and answers for: pack completeness, selective reading of hotspots,
and a personal re-run of the gates' test command at the anchor tree. A
carrier-session lead is the default; a subagent lead is legitimate only as
a verification instantiation with the transport line — otherwise it is a
stamp. A broken guarantee is a finding on the signer (`guarantee-breach`);
a repeat class costs the group its pre-gate (personal TL verification until
two clean waves). Responsibility sticks to the org role and survives
session rotation. Reconciliation with line A: the executor flags test/src
deltas without a pre-edit lock (CR-087), the leader pre-verifies marker
completeness against the `test-integrity` grammar and carries the flagged
set into the TL handoff as one summary rendering of the `test-change:`
markers — marking any spotted QA-concur triggers as escalations, never as
verdicts — the batched verdict stays the TL's: the leader never verdicts,
substitution is a defect, and the concur remains a CR-087 escalation.

### The `self-check: v1` evidence pack

The skill `dev-self-check` (procedural, `user-invocable: false`) is the
**single carrier** of the elementary checklist, the aux-language and
freshness norms, and the pack grammar; agent bodies cite it by pointer line
(CR-070). Amendment B1: the checklist lives in the grammar itself — a
**closed vocabulary of `check:` fields**, exactly one per item, so a valid
pack cannot be assembled without walking the list. The authoritative field
list and order are single-sourced in skill `dev-self-check`; what follows is
a marked excerpt — where the excerpt and the skill differ, the skill wins:

```text
# excerpt — fields per skill dev-self-check (single source)
self-check: v1
scope: code | code+tests | docs-only
tree: <git rev-parse --short HEAD of the verified state>
check: claim-vs-diff=ok | anchors-regrepped=ok | constants-bytes-cmp=ok | counters-from-source=ok | dead-code=ok | error-paths=ok | idiom-check=ok | no-stubs-critical=ok | no-debug-left=ok | neighbor-regressions=ok | doc-links=ok
cmd: <command> → rc=<n> "<output tail>"            # one or more cmd: lines
freshness: <name==version> — <why> — checked <date>   # conditional: on a new/bumped dependency or pattern choice
tests-touched: none | new-only | flagged(N)        # N == number of test-change: lines
test-change: weakened|deleted|skipped|expect-changed|stubbed | cause: A|B:<link to spec/issue/ADR> | verdict: <TL-ID>   # marker grammar per CR-087 / skill test-integrity (referenced, never restated)
mutation: shows-red-on-mutation: <run line>        # mandatory for flagged(N>0) | new-only
leader-sign: <org-role> <agent-slug> transport=<carrier:l2-* | subagent-of:<session>> rerun=<match|mismatch> tree=<sha>
```

Grammar-test invariants: every `check:` field present and `ok` for a
code-scope pack — a `docs-only` pack may mark non-applicable items `na` and
needs exactly one `cmd:` line; **no exemption by diff size**;
`flagged(N) == count(test-change)`; `mutation:` required when tests are
touched; `leader-sign:` appears on leader→TL submissions only (absent on
executor→leader packs). A handoff commit additionally carries the greppable
trailer line `self-check: v1 tree:<sha>` — the mechanical marker the step-zero
gate reads first. Two reconciliation decisions are recorded so future
readers do not reopen them: the pack carries no separate `flagged-set:`
field and no duplicate `test-deltas-flagged` check key — the `test-change:`
lines are the flagged set, one fact, one source. Violation classes: a missing or invalid pack at
handoff is a `gate-evasion` finding (the diff returns without review); a
false pack is a `guarantee-breach` on the signer; fabricated command output
is a P1 integrity class (first-strike escalation).

### Registry records: CR-088 and CR-089

- **CR-088 — org staffing structure and group quality accountability.**
  Always-on; **class M** (machine legs: the executability test,
  `gen_org_mapping --check`, catalog counters; text legs: zones and
  authority). Distillation ≤300; mandatory themes: org backbone primary,
  CR-084 as transport through the mapping, the lead guarantees clean code
  and signs the pack, channel `runSubagent` + board not A2A, leaves carry
  no dispatch, no duty without a legal instantiation, fourth level by
  trigger only.
- **CR-089 — pre-review self-check gate.** Always-on; **class P from
  landing** (critique seam S3: "M with a later promotion" was rejected as a
  CR-019 crutch). The Class string deliberately names its mechanical
  carrier and enforcement point, and the assertion is narrow —
  **presence + grammar + reference resolution** of the `self-check: v1`
  block: a grammar test on a golden example in `tests/`, plus the TL's
  step-zero grep before dispatching a cascade (manual until the
  live-adherence probe; recorded as proposal `GCW/P8`, compliance-ring
  candidate R-11, with its `return_when` in the same PR). Semantic soundness of the claimed results
  stays an M sub-clause of the same record, enforced by the lead's gate.
  Hook lines: `skills/code-review-core` §Gate (a diff without a block
  returns with class `gate-evasion` — CR-053's auditor invariant untouched:
  a refused dispatch, not a skipped auditor) and `skills/cascade-review`
  (step zero at the TL). CR-054's wave mechanics (floor 2×CLEAN) are
  unchanged — the "≤2 waves" goal is pursued by moving the trivial class
  below the review, not by weakening the cascade.

### Metrics

- Wave 1 is a **baseline**: no pre-set targets (the near-zero self-report
  alternative was rejected as unfalsifiable Goodhart). Thresholds are set
  from wave 2 on three conditions (amendment B4): delegation trend upward,
  waves-to-clean ≤2, no regression in total tokens per accepted slice.
- Denominators come only from the top cascade; a *trivial finding* is one
  matching a checklist item.
- Panel: Senior QA + Product Architect, Tech Lead as arbiter — the line-A
  precedent (the measured side does not own its panel).
- **dispatch-evidence metric in pieces**: slices a senior delegated with a
  valid pack; micro-edits (<20 lines / <15 min) stay out of the
  denominator.
- The token meter (total tokens per accepted slice against the baseline) is
  set up by the Model Manager as a separate backlog line — not a CR-089
  gate.

### Composition with line A (CR-087)

Pointer-only: `dev-self-check` references `lint-and-validate` (points, never
copies — its file belongs to line A and is untouchable in this slice) and
the `test-integrity` skill for the `test-change:` vocabulary. The
pointer-resolution test is a permanent invariant guard: it was red on the
pre-rebase state of this branch — an honest state instead of a skip-crutch
(CR-019) — and has been green since the named P4 rebase. Merge order A→B
under a merge-lock claim (CR-026/CR-084); B promoted nothing of
test-integrity's legs before A merged. Verified seam: merging A did not
move agent ratchets (50) but moved skill counters 127→128 in ~10 mirrors
and the composition pin (50/128/9); B's named rebase commit then rewrote
128→129 — a mandatory line of the merge plan, full `make verify` green from
that commit on. Under the org backbone (P7) the executor flags the delta and
keeps working, the group leader pre-verifies marker completeness and carries
the flagged set into the TL handoff, and the batched asynchronous verdict
stays the TL's — integration without a second source of truth.

## Rationale

- **The org axis is primary because roles outlive sessions.** The owner's
  correction ended the contest between two candidate backbones: an org role
  is constant and holds signing authority; a session level is transient
  instantiation. The mapping table absorbs the tension mechanically, while
  agent names stay stable — user-facing compatibility of the shipped
  package (Product Architect).
- **Four bodies, not one parameterized agent.** The toolchains genuinely
  differ; the extra expertise is the point of the roster, and a generic
  body degenerates into the existing executor. Maintenance cost of a
  distributable package is per-agent — four bounded bodies plus a template
  beats twenty speculative ones.
- **Mechanical over textual anti-relay.** The leaf profile's missing
  `agent` tool makes relay chains structurally impossible; a textual
  prohibition would be CR-046 cause 4 (nothing checks it).
- **One-time profile price beats the permanent multiplier.** Every change
  to a vesma grant-set costs O(N profiles) edits; introducing
  `implementer-lead` today buys the same principle (leader ≠ leaf, already
  canonized by duty table + profile) at an ongoing inventory price — the
  chair's tiebreak moved the principle into the data, not the name.
- **Format-level enforcement.** The closed `check:` vocabulary and the
  `leader-sign` attribution make ritualization and stamping detectable at
  the pack boundary — responsibility attaches to an org role that survives
  rotation.
- **Class P with a narrow claim is registry honesty.** The mechanical
  carrier (grammar test, grep step-zero) exists from landing; widening the
  claim to semantic trust without an instrument would be a lie, and "M now,
  P later" is paying twice for one test (CR-019).

## Alternatives considered

All nine entries from the committee protocol of 2026-12-28, each with its
rejection cause:

| Alternative | Why rejected |
|---|---|
| One parameterized `language-developer` instead of four | **Rejected** — degenerates to the generic executor; the extra-expertise object is real (toolchains differ); revisit trigger: bodies coincide >80% |
| A speculative 20+ agent roster (including java now) | **Rejected** — routing accuracy drops, and every agent is permanent maintenance cost in a distributable package; demand-bound ADDITION TEMPLATE instead |
| Extending `implementer-backend` with the `agent` grant in place | **Rejected** — the profile is shared with dataset-engineer; a grant on a leaf legalizes relay chains |
| A dedicated `implementer-lead` profile in this slice | **Rejected** (deferred, S1/B3) — one-time inventory price vs a permanent multiplier; the principle lives in the duty table; recorded as a machine-source trigger of CR-088 (SSE/PA dissent noted) |
| a2a cards for language-developers | **Rejected** — the leaf channel is not A2A; cards would route around the separated-signers invariant and leave dead whitelist lines |
| Exempting the evidence gate by diff size | **Rejected** — small sloppy diffs are exactly the trivial-finding stream; the minimal pack scales via `scope:` instead |
| A pre-set "wave-1 near-zero" target with group self-reporting | **Rejected** — unfalsifiable, Goodhart over the classification; wave-1 baseline plus thresholds from wave 2 |
| Class M for CR-089 with "promotion later" | **Rejected** — a second payment with the same test; a CR-019 crutch. Final: P from landing on the narrow claim |
| A fourth command level ("division deputy") | **Rejected** unanimously — a relay without its own observable decision, a fifth signature under one guarantee (CR-034); reopen triggers recorded; precedent ADR-0040 (empty hierarchy rejected) |

## Consequences

**Positive.**

- Every slice has a named accountable signer before upper review; the
  trivial class is caught at group level, which returns the top-cascade
  budget to non-trivial findings.
- Org duties become machine-checkable: `org-structure.yaml` × tool-profiles
  × frontmatters — a role cannot claim a duty its runtime carrier cannot
  execute.
- The roster grows by template and demand, not by committee round; each
  growth is a cascade-sized diff (CR-059).
- The evidence pack adopts CR-087's marker grammar by reference
  (single-source doctrine) — one grammar for test tampering and
  self-check honesty, no parallel taxonomy.

**Negative / accepted risks.**

| Risk | Mitigation | Why accepted |
|---|---|---|
| `browser` grant on a backend leader today (SSE on `implementer`) | B3 trigger → `implementer-lead`; the duty table records that a leader needs only the dispatch grant | one-time profile price vs permanent multiplier; the surface is not new (executor and Senior Frontend already carry it) |
| The pointer test was red on B until the P4 rebase | merge-lock order A→B; greenness reached at the rebase commit | honest state instead of a skip-crutch (CR-019) |
| Checklist ritualization | closed `check:` vocabulary + `guarantee-breach` attribution with `rerun=match` | enforcement at the format level, not at the text level |
| Goodhart on metrics | denominators from the top cascade; baseline without targets; panel not owned by the measured | precedent: wave metrics of CR-087 |
| Org docs drift vs catalog | `org-structure.yaml` is the single source; the instruction table is generated + cmp-guarded | lesson of the F2/mirror findings from line A's waves |
| Session growth (carrier leads) | a subagent lead is legitimate only as a verification instantiation; transport is recorded in the signature | CR-034: an extra session vs a stamp — balanced ad hoc |
| RU schema placeholders in the CR-087 marker grammar at its canonical home | language normalization routed as a separate line-A follow-up act (chair ruling — out of this slice's content boundary) | the B-side surfaces reference the grammar, never copy it — the residual is cosmetic until that act lands |

**Canonization and follow-ups.**

- Registry records **CR-088** (class M) and **CR-089** (class P from
  landing) via CR-045; the new always-on instruction
  `agent-org-structure`; the root `org-structure.yaml` with
  `scripts/gen_org_mapping.py` and the three new tests (grammar,
  pointer-resolution, executability); four bodies
  `agents/<lang>-developer.agent.md` with plugin mirrors (`plugin.json`:
  engineering +3, frontend +1) and zero a2a cards; `## Group Leadership`
  sections in the SSE and Senior Frontend bodies plus carrier mirrors; the
  `dev-self-check` skill with shared mirrors; gate lines in
  `code-review-core` §Gate and `cascade-review` step zero; the catalog leg
  (`models.yaml` v5→6, `tool-profiles.yaml` v3→4, agent ratchets 50→54,
  docs-regen, lock).
- Contract phases on this branch: P0 canon wave → P1 skill + wiring →
  P2 catalog → P3 cascade integration → P4 rebase onto merged line A
  (skill counters 128→129, named commit) → P5 CR-056 cascade floor
  2×CLEAN + TL gate → P6 fixation (issue #134, board, L1 report).
  Publication by GWS only (CR-020/CR-009).
- Open (non-blocking): the `applyTo` scope of the always-on instruction
  (PA's compactness proviso, decided by leg 1 against a green `make
  verify`); the exact mirror-carrier set of `dev-self-check` (AA, per
  procedural-skill convention); the token-accounting line (MM, backlog).

## Amendment (P8, 2026-12-29) — roster expansion, groups 4×2, frameworks, integrator

Owner directive `84cc22dd` (2026-12-29), ratified by the Architectural
Committee 2026-12-29 with consolidations C1–C6 (decision card `930ed285`,
contract `ee1cb5cc`, industry evidence `d287bca0`, recommendation
`cf4e3c0e`). The amendment extends the Decision above without reversing it:
the backbone, the separated-signers invariant, the dispatch channel and the
CR-088/CR-089 machinery stand; the roster, the group count, the framework
duty form and the liaison contract change.

**Roster.** Ten language leaves and one shared integrator: `java-developer`,
`csharp-developer`, `kotlin-developer`, `swift-developer`, `c-developer`,
`cpp-developer` join python/ts/go/rust — java/kotlin/swift/c/cpp are
owner-named (the directive names them "and others"; the C/C++ demand is the
vesma native-leg, not hypothetical), csharp enters by the evidence consensus
(TIOBE 5, PYPL 9, Stack Overflow 8, GitHub growth 5, card `d287bca0`). All
six carry the same worker contract as the original four: `user-invocable:
false`, tier 2, `model_tier: strong-coding`, `tool_profile:
implementer-backend` — no `agent` grant, the anti-relay unchanged. php, ruby,
dart and scala remain expansion-by-template behind the ADDITION TEMPLATE
(php first candidate: a TIOBE top-10 return over a large installed base;
dart on a Flutter order; scala niche); zig stays on the watchlist — a
watchlist is not a roster.

**Groups, 4 × 2.** backend + systems under the Senior System Engineer;
frontend + mobile under the Senior Frontend Developer — each leader sits on
exactly two groups: the ">2 groups per signing senior" reopen boundary is
reached, not crossed, and no fourth org level is created. `systems` is a
full group, not a backend sub-tag; rust stays a backend leaf whose embedded
line is a body section plus framework-map rows. The mobile group signs
under the Frontend leader's interim signature — Compose/SwiftUI competence
is his UI domain, server-side Kotlin is a backend surface borrowed by tag,
Android-legacy Java is a permanent backend post borrowed by mobile. The
vacancy-slot option is rejected on trigger-honesty grounds; the minority
position (PA/SSE: signing competence over a mobile stack) is recorded here.
Review condition in the machine source: `mobile_lead_review` — the first
mobile senior by demand, or a rising escape rate of mobile slices under the
interim signature.

**Frameworks.** Owner verbatim: «ОБЯЗАНЫ владеть на высшем уровне всеми
фреймворками» ("are REQUIRED to master all frameworks at the highest
level") — the ratified wording stays visible; operationalized as a
map-scoped duty, not a wider claim. Machine source `frameworks.yaml`
(lang → {name, major, status core|common|watch, last_checked}, core ≤8 per
language) with `scripts/gen_framework_map.py --check` as a `make verify`
drift leg (same shape as `gen_org_mapping`); the maps render as sections of
the existing `stack-profile` assets — bodies never embed a list (single
home), and no new shared skill exists, so the framework surface moves no
skill-side counters (the counts stand: unique skills and the dup-name
baseline unchanged).
The duty: map completeness, zero blind spots on the chosen path, update-debt
currency; a framework choice off the map is a deviation routed to the group
leader. The framework map adds no new pack grammar field (the flagged-set
lesson) — the freshness line references the map row
`framework-map: <lang>#<fw>@<major>`; the one post-baseline grammar addition
the pack carries is the conditional `co-verify:` line for two-hand slices
(two-hand signing decision, recorded in CR-089) — the closed field
vocabulary itself stands.

**Liaison and the signature formula.** One shared `fullstack-integrator`,
a seam worker: tasks arrive only from the seam group's leader; it files its
own evidence pack but never signs `leader-sign:` and never dispatches — the
profile decision followed the anti-relay canon (the `implementer` variant
was rejected: it carries `agent`), and it holds no `browser` (visual
acceptance remains the Frontend leader's personal gate; browser need opens
a new-profile trigger in the `implementer-lead` shape). The CR-089
signature formula, amended in place: each group leader signs its own piece
of the diff; a seam's glue is signed by the surface group's leader — by
default the leader who formed the slice; an unowned seam surface is signed
by the forming leader plus a co-verifier. Join pins resolve every signer
role+slug against `org-structure.yaml`, so a pack signed by a liaison "for
another group" is mechanically refused; a peer opinion is not a signature.

**Dormant collapse.** A language with no accepted slice for two consecutive
waves collapses back to its ADDITION TEMPLATE row — the name stays in the
record, the body leaves the catalog. Recorded as the machine-source trigger
`dormant_language_collapse`: the reverse move of the demand doctrine is a
mechanism, not an arbitrary deletion, and a freshness duty carried for a
traffic-less language is a false claim.

Rejected with this amendment:

| Option | Why rejected |
|---|---|
| Splitting P8 into 2–3 sub-slices, each with its own 2×CLEAN cycle (minority position PA/SSE) | **Rejected** — additive instantiation of one approved template; splitting multiplies the floor ceremony over a homogeneous diff; precedent: the four original leaves landed in one pass; the order-preserving mitigations are pins-first (source-derived pins commit before the bodies) and one atomic pin wave |
| A csharp entry condition (AA critique-round position) | **Rejected** — entry stands now on the evidence consensus (`d287bca0`); dormancy is covered by `dormant_language_collapse`, not by an entry gate |
| One liaison per group | **Rejected** — a per-group liaison is a shadow second leader that blurs seam accountability; one shared integrator stands, escalation to per-group is the observable trigger (`liaison_per_group_escalation`) |

## References

- Vesma cards: `85360937-c8a0-478b-ac35-cfaf4b00c11e` (committee decision),
  `fd931c11-a045-41d1-9ff1-ec404b5639b5` (ratified contract). The committee
  protocol, the positions digest and the chair's draft are team-local
  committee records of 2026-12-28 — cited here by date and card id, not by
  path.
- GitHub: issue `Korrnals/GCW` #134 (owner formulation, TL formulation, and
  the framing-correction comment).
- Amendment (P8): vesma cards `930ed285` (committee decision 2026-12-29),
  `ee1cb5cc` (ratified contract), `d287bca0` (industry evidence — indices
  dated 2026-12-29, limits named); owner directive `84cc22dd`. The P8
  protocol and positions digest are team-local committee records — cited by
  date and card id, not by path.
- Repo artifacts (landing on this branch): `canon/registry.md` records
  CR-088 and CR-089; instruction `agent-org-structure` with the generated
  mapping block; `org-structure.yaml`; `scripts/gen_org_mapping.py`; the
  four `*-developer` bodies and `## Group Leadership` charter amendments;
  `skills/dev-self-check/`; hooks in `skills/code-review-core` and
  `skills/cascade-review`; `docs/proposals-gcw.md` entry `GCW/P8`
  (compliance-ring candidate R-11).
- Related canon: CR-084 (the session transport this org maps onto), CR-087
  (test-integrity, line A — the `test-change:` vocabulary this pack quotes),
  CR-018 (continuation after executor death is not escape), CR-019 (no
  crutches), CR-026 (number reservation, merge order), CR-034 (token cost),
  CR-044/CR-045 (archcom and registry change process), CR-046 (rule-failure
  causes), CR-054/CR-056 (cascade wave floors), CR-064 (board claims),
  CR-070 (wire-or-marked; shipped text names no machine paths).
- Related ADRs: 0040 (org v2 — the empty-hierarchy precedent), 0043 (the
  three-level session coordination model — the transport layer), 0044
  (test-integrity canon — line A, the composition seam of §Composition), 0047
  (the review panel — CR-091, the top-review cast redistributed over this gate).

# ADR 0047: Review panel under the org structure

**Date:** 2026-12-29
**Status:** Accepted (Architectural Committee 2026-12-29 — the chair's verdict is
*accept with fixations D1–D9*; consensus on D1–D9 after the critique round, no
dissent votes, with the honest-limitations record below. The canon implements the
owner's directive of 2026-12-29, so no separate ratification round is introduced.
Implementation proceeds on `feat/review-panel-canon`: the machine composition
(`org-structure.yaml`, `review:` section) lands first as the chair's part, then
the normative carriers and CR-091; publication — merge and PR — is GWS-only.)
**Decided by:** Architectural Committee, 2026-12-29, board task `2333f248`
(review-panel-org-integration) — Tech Lead (chair; L2 line-carrier), Product
Architect, Senior System Engineer (backend/systems lead), Senior Frontend
Developer (frontend/mobile lead, interim), Fullstack Integrator (a real
participant, the seam voice), Senior QA Engineer, Agent Architect, the incumbent
gcw-code-reviewer (defending the current process), Senior Security Engineer.
Eight members, position-first with a critique round. The decision and the
ratified contract are carried by vesma cards `d098dcc2`
(Full ID: `d098dcc2-8457-421a-91a0-1f447c46c02e`) and `bb8019a2`
(Full ID: `bb8019a2-ccd8-4371-84ea-12a5d38d59e4`).
**Author:** Tech Writer (the TW leg of the contract's plan). The registry record
CR-091 is authored by the Agent Architect under the Tech Lead's gate (CR-045);
the instruction/skill/agent carriers and the composition tests are maintained by
the other implementation legs, not this document. Number reserved against fresh
`origin/main` plus the union of in-flight refs (CR-026): CR-090 and ADR-0046 are
held by line C (`feat/release-auto-sync`); 0047 and CR-091 verified free on the
wave base `9bda527f` by two independent greps, re-checked at the merge gate.

## Context

The owner's directive (verbatim, 2026-12-29): «в ревью должны участвовать как
сеньор, так и непосредственный разработчик-исполнитель и фулстек!.. сейчас ревью
производит какойто исполнитель gcw-codreview (или вроде того), с сомнительными
полномочиями, знаниями и компетенциями!.. это не корректно!.. доработать сам
процесс ревью с учетом обновленной оргструктуры и групп» — ("the review must
involve the senior, the implementing developer and the fullstack alike… right now
review is performed by some runner gcw-codreview or similar, with dubious
authority, knowledge and competencies… this is not correct… rework the review
process itself to match the updated org structure and groups").

Lines A and B of the same directive window closed the quality problem at group
level: CR-087 (test-integrity markers, ADR-0044) and CR-088/CR-089 (org backbone
and the `self-check: v1` evidence-pack gate, ADR-0045) put a named accountable
signer under every slice before upper review. What they did **not** change is the
top review layer: the CR-053 cascade cast still routed domain judgment through a
generalist auditor with no org accountability for the language or framework
surface under review — exactly the layer the owner's remark names. The committee
was convened to attach the top review to the org backbone (CR-088) the same way
line B attached the group gate to it.

Reconnaissance facts that shaped the verdict:

- **The evidence-pack grammar is closed.** The `self-check: v1` vocabulary and
  the 11-point triviality definition belong to CR-089/CR-087; extending them with
  a panel field was rejected (SSE/AA) — panel verdicts must ride artifacts, not
  pack fields.
- **The integrator cannot sign a `co-verify:` line** — the grammar resolves that
  role to group leaders only; its panel form had to be decided without violence
  to the field dictionary (see D2/D3).
- **The group-leader-as-sole-judge conflict.** A leader who both signs the
  guarantee and accepts the domain verdict on his own slice kills the
  `guarantee-breach` metric — beneficiary ≠ judge (SSE).
- **gcw-code-reviewer is a wide name surface.** ~199 carriers (plugins, A2A
  routing, installed manifests); renaming the component was costed and rejected
  in favour of re-reading its slot in normative prose — the CR-053 "reads as
  six" precedent.
- **Line C racing.** CR-090/ADR-0046 are occupied in-flight; the CR-091/ADR-0047
  numbers and the merge order are reserved against fresh `origin/main` plus
  in-flight refs at the merge gate (CR-026).

## Decision

The review panel is a **reallocation of the existing CR-053/CR-056 cast over the
CR-089 group gate, inside the existing CR-022 cascade triggers**, with one
machine-readable composition (`review:` in the org machine source) and one
append-only registry record, **CR-091**. No seventh review layer, no fifth
signature, and no fourth command level is introduced. The fixations D1–D9:

### D1 — the trigger surface is not expanded

A panel convenes only on a slice that already earns a cascade under CR-022
(critical-node triggers, the Tech Lead's word, or the owner's). A routine slice
below those triggers gets no cascade and therefore no panel — blanket application
is work for work's sake (consensus: Product Architect, SSE, QA, integrator,
incumbent). The incumbent's quick pass on non-triggered slices is a pre-panel
handoff mechanic of the group leader: it is not a panel, it does not enter the
upper-cascade denominators, and it does enter token cost. On the quick pass the
two standing rules hold unchanged: findings are deduped against the closed
`dev-self-check` checklist (a match is a gate signal, not a panel finding), and
the critical-node blocking gates keep no relief — scope narrows the review
surface, never the gates (CR-059).

### D2 — three signing layers

| Layer | Who | Signs | Limits |
|---|---|---|---|
| Domain verdict | language/framework peer (advisory-required seat) | a verdict line keyed by org-post + slug in the panel's wave-report artifact | not a `self-check: v1` field, not a commit trailer — the pack grammar is untouched |
| Group veto | the surface group leader | a block right: guarantee refusal, rerun mismatch, gate-evasion, root-cause return | never a sole domain ACCEPT of his own slice; on the CR-087 axis the leader only flags and returns — the batched verdict stays the TL's |
| Acceptance | Tech Lead | slice acceptance and the wave outcome (supreme judge, CR-056) | — |

The beneficiary cannot be the judge: a leader who sole-accepts the domain
semantics of a slice his group signed makes the `guarantee-breach` metric dead,
so the veto layer blocks but does not accept. Executability: the peer's domain
judgment re-uses the existing `verify` duty (execute + read) — no new row in the
duties map (the P7 precedent, CR-088's "no duty without a realized grant").

### D3 — composition by slice type, machine-readable

Every triggered slice keeps the six-part CR-053 cast without thresholds; the
panel **adds** seats, declared in the `review:` section of the org machine
source (`kinds: signer | advisory-required | advisory-optional`, a closed enum;
`author-leader` is a signer with a veto-layer note, never sole accept):

| Slice type | Panel composition |
|---|---|
| routine | CR-053 cast + author-leader (signer, veto layer) + domain-peer (advisory-required, disposition required) |
| significant | same as routine — no composition difference |
| seam | routine + the domain-peer counted per side of the seam + integrator-advisory (advisory-required, disposition required) |
| multi-hand | routine + co-verifier seat (advisory-required, disposition required; already canonical under CR-089) |
| canon-asset | pointer only — the CR-056 consilium composition stands |

Pins, all composition-tested: a signer seat never resolves to a `signer: false`
role or a language leaf; signers resolve to a group leader, the TL, or a named
senior auditor post declared in `review.seats` — the CR-053 six-part cast keeps
its named verdict lines (chair ruling 2026-12-29, post-verdict, on the QA leg's
question: the contract's narrower «leaders or TL only» wording would have
failed the shipped composition); the critic seat and the advisory mechanisms
can never sign (D4: the critic consolidates, it does not sign); the absence of
an advisory-required seat fails the wave — the single legal form is "absent,
reason logged" (the Model Manager's CR-056 proviso, transplanted); the Security
seat is required in every triggered panel, its absence allowed only by the
owner's word with a brief record.

### D4 — the incumbent slot stays, its reading changes

CR-053 leg 3 (gcw-code-reviewer) is read as the **Process/Critic leg**: dispatch
mechanics, written rationale on every kill ("a kill without a rationale is
suppression"), the convergence cap, the wave ledger, findings-schema discipline,
and §Gate hosting (E2E, positive control, test-delta, evidence). It holds no
semantic authority over the language or framework domain. The component is **not
renamed** — the name change moves in normative prose only, per the CR-053 "reads
as six" precedent; the routing line "formal review → Code Reviewer" stays in all
bodies. Kill and cycle records live in the wave ledger's grep format; a
slice-cascade ledger enum derived from `review:` is seeded as follow-up F5 in the
proposal registry.

### D5 — the peer ladder (the author never judges himself)

The domain peer is derived mechanically, first rung that resolves and is not the
diff author wins:

1. same-language leaf of the same group;
2. neighbouring language of the same group (c↔cpp in systems, kotlin↔swift in
   mobile — an intra-group peer, no borrow needed; a cross-language peer is
   weaker than a same-language one and does not relax the two-hand condition on
   non-UI mobile hot spots);
3. the surface leader personally — never as author (legitimate by the CR-088
   extra-competence clause);
4. borrow by a registered `surface_tag` with a board claim, guarantee held by the
   surface owner (CR-088); the csharp↔UI gap is closed by registering the tag
   `ui-cross-platform` on `developer-csharp` — by tag, never by untagged borrow;
5. a TL-assigned co-verifier outside the group (the leader-is-author case; the
   unowned-seam two-hand precedent).

Visual domain: a visual verdict is never authored by the slice author; when the
leader authored the slice, the TL runs two-hand with a vision grant — the
vision analyst is evidence, the signature stays with the assigned signer.
Per-wave anti-collusion: authors ∩ leader-signers ∩ critic = ∅, enforced as a
composition test on the assembled panel; runtime separation of identity strings
is wave data tracked on the existing proposal axis (`GCW/P8`), not a new probe.

### D6 — single-source with CR-087/CR-089: the panel does not replay the pack

The boundary: the group gate answers "it works and re-runs cleanly" (the pack,
the anchor re-run, the leader signature, step zero); the panel answers "is it
designed and domain-correct right" **on top of** the pack. The panel opens by
reading it (the TL's step zero already exists); panel legs never re-run the
pack's commands — that would buy a second truth at token cost (CR-034). The
domain verdict line cites the pack's `freshness:` / `framework-map:` fields. "A
present pack narrows nothing" (code-review-core §Gate) is preserved verbatim: the
panel reads the `test-change:` set as-is, and the findings table stays a
rendering of the markers. The closed `check:` vocabulary and the 11-point
triviality definition are unchanged; the panel does not reclassify a finding's
class (the Product Architect's anti-Goodhart proviso).

### D7 — the Security seat is always-on in a triggered cascade

The CR-053 "no size threshold" wording is inherited verbatim: the seat is present
in every triggered panel; absence is the owner's word with a record in the brief.
The seat resolves **only** to the named senior security role — the fast `security`
aspect inside the specialist-reviewer runner is a separate cheap pre-scan and is
not a leg (merging them would break CR-053 by the side door). Closure authority:
`risk_accepted` on a security P0 — owner or ArchCom only; on a P1 — the TL with a
recorded reason and notice to the owner; a panel majority is not authority for
anything. The public release gates (readiness, blocklist, mirror contour) are not
touched by the panel, and the consilium leg keeps its right to demand their runs.
Economy without losing the seat: two-stage participation — mechanical pre-scan,
verdict, then targeted diff reading inside the diff-only scope (CR-059).

### D8 — metrics ride the existing CR-089 kit

No new metric cables; attribution per leg:

- trivial-finding rate — denominator only from the upper cascade; triviality from
  the closed list; a separate `guarantee-breach` line on the signer (a panel
  finding matching a checklist item);
- per-leg attribution — the domain line names role and slug; the peer-vs-generalist
  finding share is the observable that justifies the layer with numbers;
- **seam-escape** — a post-acceptance finding whose root is an inter-group
  contract while both signed halves were green; numerator from the wave ledger
  (`ref:`-bound), denominator the wave's seam/multi-hand slices; attributed to the
  surface leader of the seam, never to the integrator;
- waves-to-clean ≤2 — an observable efficiency **goal** (first clean wave from
  the first pass), not a gate: the CR-054 floor (two consecutive clean waves)
  does not move and does not become a goal;
- token cost per accepted slice against the pre-gate baseline (CR-034);
  wave 1 is a baseline without thresholds, thresholds start at wave 2 with a
  ratchet (the ADR-0045 precedent); no cost number is written into the registry
  record.

A panel deadlock (a leg disagreement the TL does not arbitrate within one wave)
is an escalation trigger — `panel_deadlock_archcom`, recorded in the machine
source.

### D9 — canon form, carriers, probes

- **CR-091** — one append-only registry record, a pointer over CR-053/CR-056:
  the landed texts of CR-052/053/054/056/059/087/088/089 keep their bytes, and
  "this record wins on reading". Class **M**: machine carriers = the `review:`
  section + composition/join tests + the generated managed block in the org
  instruction + the `make verify` drift leg; the behavioural probe is **not**
  assumed — it is a separate candidate card **R-12** in the proposals register
  with `return_when: event: panel-two-clean-waves` (R-11 and the existing P8
  axis are not retro-extended; SEC/QA agreed).
- **The gcw-cascade `--leg` enum is not touched** — it is the whole-project
  instrument (CR-052), and line D does not silently change its cost shape;
  panel verdicts live as seat lines in the TL's wave report, and yaml↔prose
  consistency is a static test.
- **This ADR is new, 0047** — the amendment variant against ADR-0045 was
  rejected: 0045 is landed, and a decision about a separate process gets its own
  ADR; a single additive cross-reference line in 0045's References is allowed and
  made.
- Numbering (CR-091 / ADR-0047) is re-verified against fresh `origin/main` plus
  the union of in-flight refs at the merge gate (CR-026; line C holds CR-090 /
  ADR-0046).

### Recorded honestly (dissents and limits)

- The incumbent's position: it signed a **process** verdict of the wave, never a
  domain one — D4 clarifies the meaning rather than taking away authority it did
  not have; the real gap was the domain depth of the fast generalist, closed by
  D2/D5.
- The integrator cannot carry a `co-verify:` line by grammar; its panel form is
  the advisory-required seam seat with mandatory disposition (D3), not a
  signature.
- The frontend peer deficit (one ts leaf per group) is a design property, not an
  anomaly: it is treated by observability (the peer-leader finding share, the
  ladder's default rung in the report section), not by a new lever.
- The trust model honestly does not defend against verbal collusion; the
  mitigations are the mechanical peer derivation (D5) and pair persistence as
  ledger data — recorded as a limit, not claimed as protection.

## Rationale

- **A panel is cheaper than a layer.** Every alternative that added structure —
  a seventh review layer, a fifth signature, a standing fourth command level —
  repeated a shape the org already rejected: ADR-0040 refused structure without
  its own observable decision, and the deputy-tier precedent closed the fourth
  level. Reallocating the existing cast attaches review to the org backbone
  without a new authority, and CR-034 prices the alternative: an extra standing
  level costs a signature on every handoff forever.
- **Domain verdicts need accountability for the surface, not a new role.** The
  owner's remark is about *who judges*: the peer ladder derives the judge from the
  org data already registered (`org-structure.yaml`), so the answer is a seat
  composition, not a roster change — and composition is machine-testable, while
  a renamed generalist would not be.
- **Reading beats renaming.** ~199 carriers make the gcw-code-reviewer name a
  distribution cost; the CR-053 precedent shows a normative re-read lands with
  zero carrier churn and stays testable via the yaml↔prose consistency test.
- **One truth per fact.** The pack already proves "it runs"; a panel that
  re-ran it would pay twice and fork the truth (D6). The closed enum and the
  pins in the machine source keep the grammar of who-signs-what testable rather
  than prose-only (CR-046 cause 4 — rules without enforcement are prohibitions).
- **Class M with a separate behavioural probe is registry honesty.** The
  composition is mechanical from landing (section + tests + generated block +
  drift leg); runtime panel behaviour is unproven at authoring time, so the
  behavioural candidate is an event-gated card (R-12), not a retro-extended
  claim — the same split line B made for CR-089.

## Alternatives considered

All entries from the committee protocol of 2026-12-29, each with its rejection
cause:

| Alternative | Why rejected |
|---|---|
| Panel as a blanket review of every slice | **Rejected** — expands the CR-022 trigger surface; "blanket application is work for work's sake" (PA/incumbent consensus); quick passes stay pre-panel mechanics |
| A seventh review layer / a fifth signature / the integrator as signer | **Rejected** — a new signature under one guarantee duplicates authority (CR-034); the integrator's `signer: false` is a join-test pin, its form is an advisory seat (D3) |
| An author-executor with a verdict voice; the author choosing his own peer | **Rejected** — separated-signers invariant (ADR-0045); the peer is derived by the ladder, never chosen by the author (D5) |
| A standing fourth review level above the panel | **Rejected** — the deputy-tier precedent; venues already exist (TL arbitration, CR-054 escalation); only a deadlock trigger reaches ArchCom (D8) |
| A separate metrics kit for the panel | **Rejected** — new cables without owners; the CR-089 kit plus per-leg attribution and seam-escape covers the layer (QA) |
| Security as a triggered-only seat inside a triggered cascade; merging the seat with the fast security aspect | **Rejected** (SEC block condition) — CR-053's "no size threshold" breaks by the side door; seat ≠ fast aspect (D7) |
| Full cancellation of gcw-code-reviewer | **Rejected** — the critic-consolidator function (ledger, dedup, gate hosting) is irreducible; its slot is re-read as Process/Critic instead (D4) |
| The panel overriding TL test-change verdicts | **Rejected** — the batched verdict stays exclusively the TL's (CR-087); the panel reads the flagged set as-is |
| Extending the evidence-pack grammar with a `panel:` field | **Rejected** (SSE/AA) — the closed vocabulary is CR-089 canon; panel verdicts are a wave-report artifact (D2) |
| Generating the `--leg` enum from the panel composition in this wave | **Rejected** (AA's path A) — tool-digest mismatch plus a growing leg cost = silently changing the whole-project instrument (CR-052); static consistency test instead (D9) |
| Panel legs re-running the evidence pack | **Rejected** — a second truth; the panel starts by reading the pack (D6) |
| Untagged borrow for the csharp↔UI peer gap | **Rejected** — closed by registering `ui-cross-platform` on `developer-csharp`; borrow is legal only by tag (D5) |
| An ADR-0045 amendment instead of a new ADR | **Rejected** — 0045 is landed; a decision about a separate process gets a separate ADR (D9) |

## Consequences

**Positive.**

- Domain review gains an accountable signer per surface: the verdict line is
  keyed by org-post and slug, so a wrong domain call attributes like a broken
  guarantee — the owner's "doubtful authority" gap is closed by data, not by a
  new role.
- Economics: defects are caught lower (the group gate), and the upper cascade
  narrows toward ≤2 clean waves as an observed outcome — with the CR-054 floor
  intact, so no slice is accepted on fewer passes.
- The review composition becomes machine-readable and join-tested: "which seats
  this slice type gets" stops being folklore and becomes a registry-verifiable
  fact, with the drift leg keeping prose and data byte-consistent.
- The incumbent auditor keeps its process function with an honest domain denial
  list, and the routing addresses stay stable — no distribution churn.

**Negative / accepted risks.**

| Risk | Mitigation | Why accepted |
|---|---|---|
| Panel seats ritualize without changing outcomes | the CR-089 metric kit with per-leg attribution and seam-escape; wave-1 baseline, thresholds from wave 2 with a ratchet | observability is cheap here; the alternative (pre-set targets) is unfalsifiable Goodhart |
| Runtime panel behaviour is unproven at landing | behavioural probe deferred to candidate card R-12 (`return_when: event: panel-two-clean-waves`), kept separate from R-11/P8 | class M claims only what is mechanically carried now (CR-019: no crutches, a visible return condition instead) |
| Frontend single-leaf peer deficit | ladder defaults are visible in every wave report; no new lever | a design property of the roster, not a review defect (SFE record) |
| Verbal collusion inside a panel | mechanical peer derivation (D5), identity separation as ledger data | honestly out of scope of any textual rule (SEC record) |
| Number race with line C (CR-090/ADR-0046) | CR-091/0047 reserved against the union of in-flight refs; re-verified under a merge lock at the merge gate (CR-026) | the reserve + re-check is the standing race protocol |

**Sequencing.** CR-091 lands in the same wave as, and before, the carrier
pointers that cite it (instruction/skill/agent edits reference the record, not
prose); the `review:` machine section is the chair's first write and the other
legs read from it; source-derived pins (registry counters, manifest, lock,
goldens) move in one atomic pin batch after the normative edits (the P8
precedent); the cascade closes at the CR-056/CR-054 floor of two clean waves,
TL gate, evidence pack, L1 validation; publication by GWS only (CR-020/CR-009).

## References

- ArchCom protocol 2026-12-29-review-panel-org-integration and its ratified
  contract (team-local committee records — the verdicts D1–D9, the rejected
  list and the dissents above are quoted from them by that date-name and the
  card ids below, not by path).
- Vesma cards: `d098dcc2` (Full ID: `d098dcc2-8457-421a-91a0-1f447c46c02e`,
  committee decision), `bb8019a2` (Full ID: `bb8019a2-ccd8-4371-84ea-12a5d38d59e4`,
  ratified contract).
- Repo artifacts (landing on this branch): `org-structure.yaml` — the new
  `review:` composition section plus the `ui-cross-platform` tag and the
  `panel_deadlock_archcom` trigger; `canon/registry.md` — record CR-091 (class
  M, authored by the Agent Architect via CR-045); the composition/join tests over
  `review:` and the generated panel table in the `agent-org-structure`
  instruction (both mirrors) with its `make verify` drift leg; the normative
  carrier list (cascade-fullproject §4 read, review-process pointer,
  role-contracts line, code-review-core and cascade-review pointers, the
  code-reviewer / tech-lead / leader body sections); `docs/proposals-gcw.md` —
  R-12 candidate and the F5 ledger seed; this ADR.
- Related canon: CR-022 (cascade triggers — the panel's boundary), CR-053/CR-054
  (the six-part cast and the wave floor this reallocates), CR-056 (canon-asset
  consilium), CR-059 (diff-only scope, gates unchanged), CR-026 (number
  reservation, merge lock), CR-034 (token cost), CR-045 (registry change
  process), CR-070 (shipped text names no machine paths), CR-087 (test-change
  markers — read as-is), CR-088 (org backbone, grants), CR-089 (the evidence
  pack — the panel starts from it, never re-derives it), CR-091 (this record).
- Related ADRs: 0040 (the empty-hierarchy precedent), 0044 (test-integrity —
  line A), 0045 (the org backbone and the group gate — the layer this panel sits
  on).

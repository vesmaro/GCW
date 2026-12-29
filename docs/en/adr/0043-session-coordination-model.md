# ADR 0043: Three-level session coordination model

**Date:** 2026-12-18
**Status:** Accepted (ratified by the owner — «Ратифицирую — работаем» ("Ratified —
we work"), night 18/19 December 2026; vesma card `728f422b`)
**Decided by:** Architectural Committee, 2026-12-18 — Tech Lead (chair; the central
vesma session `sess_9521087b` in TL mode), Product Architect, Agent Architect,
Senior System Engineer. One divergence — the L1 title — was resolved by the
chair («Session Coordinator»); the 2/1 dissent (PA and SSE preferred
«Delivery») is recorded below, under Consequences. The verdict and the
ratified contract are carried by vesma cards `820bee99` (archcom verdict) and
`728f422b` (owner ratification).
**Author:** Tech Writer. Number reserved against fresh `origin/main` (CR-026):
0043 verified free on the wave base `b4fe95f3` (highest ADR 0042).

## Context

Owner directive of 2026-12-18: coordination of all inter-session and
inter-project work is the three-level model — the central session-coordinator
("probably no longer a tech lead... maybe a Technical Director" — the title
was left to the archcom), beneath it a line-carrier session run by a
coordinator-Tech Lead, beneath that subagent sub-sessions. The concept went
to the Architectural Committee (CR-044) with the methodology v1.1, the
role-contracts frame, and a live precedent as its material.

Two facts made the decision non-hypothetical:

- **The live precedent.** The vesma R1–R3 wave of 2026-12-18 (PR #542) ran
  the model in practice — a central coordinator spawned line-carrier
  sessions, each delegating to `gcw-*` subagents — and the three-level
  fanout covered the wave's actual load.
- **The split-brain incident.** The him-chain of 2026-12-18 (vesma card
  `3b395804`) demonstrated the failure class the old «mandate = message»
  practice produces: a mandate living only in a message duplicates writers,
  and two sessions work the same line independently. This incident is the
  direct motivation for the claim mechanics the committee made mandatory.

One structural fact shaped the whole discussion: there are **two runtime
kinds** in the stack. L1 and L2 are harness sessions (session-control
artifacts, rotation per CR-062); L3 `gcw-*` subagents are in-process — they
live inside their parent's lifetime and cannot hold inter-session state. A
mandate crossing sessions can only be carried by a session; a role that
exists only as prose in an instruction is carried by nobody.

## Decision

The three-level coordination model is ratified, with the owner as L0 above
the three agent levels:

```text
L0  Owner (words, ratifications, MAJOR gates, cross-project CR-058)
 │
L1  GCW: Session Coordinator — the project's central session (per-project)
 │    roadmap CR-067 · board · spawns L2 · order gates · verifies in person ·
 │    consolidation · session lifecycle · L0 reports CR-010/082
 │    [transitional: until Phase 2, the project's central session carries L1]
 │
L2  Line-carrier session (a coordinator-Tech Lead inside)
 │    mandate · delegation to L3 (CR-001) · triage/verification/gates in person ·
 │    consolidation upward per CR-057 · personal-code escape hatch D503/D408/D451
 │
L3  Sub-sessions (in-process gcw-* subagents) — one brief = one competency
      results verified by L2; only L2 writes to the store (one writer per field)
```

L1 and L2 are harness sessions; L3 is in-process and lives only inside its
parent. A subagent that receives an inter-session mandate is promoted to a
session — the single escalation between the runtime kinds. There are no
horizontal links (L2↔L2, L1↔L1): coordination goes through the board, the
store, and CR-057 envelopes; cross-project movement stays behind CR-058.

### The L1 carrier

The L1 level is carried by a new senior agent, **«GCW: Session Coordinator»**
(slug `gcw-session-coordinator`, plugin `gcw-session`):

| Property | Value |
|---|---|
| Invocation | user-invocable |
| Tier | 1 |
| Model tier | `strong`, with a CR-034 cost-audit as a review trigger after the first wave under the ratified model |
| Tool profile | `orchestrator` |

The L1 contract is a section inside the agent body (15–25 lines, ≤8
denials), wired per CR-070; the role-contracts index gains one line, and the
Tech Lead contract gains three L2 obligations (accept a mandate, consolidate
upward per CR-057, zero horizontals).

### The two-layer canon

Definitions and instances are deliberately separated:

| Layer | Artifact | Holds |
|---|---|---|
| Definitions | the always-on instruction `three-level-session-coordination` + the canon registry record (CR-084) | the model, the roles, the claim mechanics |
| Instance | the per-project charter (CR-069) | which session is this project's L1, the gates, the zones |
| Procedures | methodology v1.2 (team-local) | the central algorithm, mandate structure, boot checklists |

### Claim mechanics (mandatory operational layer)

- A mandate is a board claim with the idempotency key
  `chain_id + plan_ref + role_slot`. Redelivering a mandate to a live claim
  holder is a no-op; interception is allowed only after the claim's TTL and
  a confirmed death (card/checkpoint).
- A merge-lock claim gates the wave gate on main: one holder, TTL; the
  fetch → ff-only → merge `--no-ff` discipline is unchanged.
- Every verification report carries the commit sha; L1 acceptance compares
  numbers against the pinned rev — "fresh numbers are valid only on an
  unmoved tree" acquires mechanics.
- L2 death is detected by three signals: silent milestone envelopes, a
  stale claim past TTL, checkpoint age; the heir receives the mandate with
  a reference to the predecessor's card.

### Per-project scope and migration

L1 is per-project. No level 0.5 and no portfolio layer: a portfolio
coordinator is not-doing until at least three projects persistently
intersect, and even then the answer is L1↔L1 federation via highlight
envelopes, not a hierarchy. Migration proceeds without restarting live
chains (see Transition).

## Rationale

- **Policy and execution are separated.** The Product Architect recused
  himself from the L1 title with the argument the committee accepted: a
  planner must not gate the waves it planned; the canon's "not a license to
  expand scope" rule and the incompatible rhythm (episodic PA bursts versus
  the constant availability L1 requires) point the same way. PA keeps the
  archcom and the scope-drift audit; L1 is a new specialization.
- **Two runtime kinds force the carrier split.** Nothing in the stack lets
  an in-process subagent hold a mandate across sessions; therefore L1 must
  be a session, and the "central Tech Lead" of the old model becomes the L2
  role inside a carrier session. L1 and L2 differ by mandate, not by
  runtime kind.
- **The carrier must be a body, not a line.** A role-contracts line without
  an agent body is not instrumentally assignable — there is nothing to
  invoke. Worse, the role-contracts frame forbids a contract outside the
  body: duties written only into an always-on instruction leak into L3
  through the instruction's `applyTo **` reach, so every subagent would
  inherit L1 duties it must not have. A dedicated agent body confines the
  contract; the Senior System Engineer withdrew his "line without a body"
  position on this argument in the critique round.
- **Claims close the split-brain class.** The incident `3b395804` is the
  proof: a mandate that lives in a message has no idempotency and no
  custody, so redelivery forks the work. Anchoring the mandate to a board
  claim makes delivery idempotent, interception gated, and death
  detectable — with native store facilities, no new code.
- **The fanout is sized by evidence.** The 18.12 wave ran on three levels
  without starvation; a fourth level would lengthen every gate path for no
  observed load.

## Rejected alternatives

All ten alternatives from the committee protocol (section «Альтернативы
отвергнуты», 2026-12-18), each with its rejection cause:

| Alternative | Verdict |
|---|---|
| The Product Architect as L1 | **Rejected** — concentrates planning and acceptance in one actor; collides with the canon's no-scope-expansion rule; incompatible rhythm (all three participants) |
| «Technical Director» | **Rejected** — a foreign scale over empty powers; authority inflation; L1 does not decide engineering questions (CR-038) and does not substitute the archcom |
| «Chief session Tech Lead» | **Rejected** — two bosses with the same title; the L1 and L2 D503/D408/D451 personal-code denials annihilate each other |
| Reusing Chief of Staff | **Rejected** — a fast-tier routing contract; gates, verification, and roadmap ownership lie outside its contract |
| A role-contracts line without a body | **Rejected** — not instrumentally assignable; the frame forbids a contract outside the body; L1 duties leak into L3 via the instruction's `applyTo **` |
| An L1/L2 mode-switch in one body | **Rejected** — doubles the body and breaks e2e probes and the discipline of denials |
| A global coordinator (level 0.5) | **Rejected** — mechanically impossible (CR-063 binds spawns to the own project), a SPOF, duplicates the CR-058 cross-project gate; growth is served by L1↔L1 federation |
| Status quo «mandate = message» | **Rejected** — provenly produces split-brain (the him-chain of 2026-12-18, vesma card `3b395804`) |
| A fourth level inside a project | **Rejected** — lengthens the chain and slows every gate; the three-level fanout covered the actual load of the 18.12 wave |
| Big-bang migration | **Rejected** — stops work in flight; re-creates the split-brain class it is meant to fix |

## Consequences

**Positive.**

- Every project gets one policy point: the L1 that owns roadmap, board,
  order gates, and acceptance, while line sessions execute.
- Mandates become claims: idempotent redelivery, gated interception,
  detectable death, and succession with custody references — the split-brain
  class closes mechanically, not by vigilance.
- The de-facto practice of the 18.12 wave becomes canon instead of a
  one-off pattern.

**Negative / accepted risks.**

| Risk | Mitigation | Why accepted |
|---|---|---|
| `model_tier: strong` cost for L1 (CR-034) | Cost-audit after the first wave under the ratified model; a budget-share overrun reopens the tier question | L1 is one per project and the role is decisive — gates and verification live there |
| Claim TTL and merge-lock run on native store facilities, no code | Manual protocol in methodology v1.2 until a future archcom automates them | Phase 1 introduces zero new code; automation is a candidate for a future archcom, it blocks nothing |
| The title dissent (PA + SSE preferred «Delivery») | The dissent is recorded here and in the protocol; the chair's grounds: the owner's word names the role «сессионный координатор», and the AA collision argument is concrete — GWS owns release "delivery" | Renaming stays cheap at a canonization point: one name, zero code |

**Canonization and follow-ups.**

- Canon registry record **CR-084** (highest existing CR-083); the always-on
  instruction `three-level-session-coordination`; the agent body
  `gcw-session-coordinator` in plugin `gcw-session`; the role-contracts
  index line and the TL amendment (+3 L2 obligations) — authored by the
  Agent Architect in the same CR-045 wave.
- Phase 2: per-project charter instances (CR-069) name each project's L1.
- Phase 3: new chains launch with claims immediately; the merge-lock claim
  is mandatory at the wave gate; live sessions retrofit at rotation points;
  the CR-034 cost-audit runs after the first wave.
- TTL/merge-lock automation and L1↔L1 federation (highlight envelopes, at
  ≥3 persistently intersecting projects) are open candidates for future
  archcoms — both explicitly not-doing now.

## Transition

Until a project installs its per-project carrier (Phase 2), **the project's
central session carries the L1 mandate** — the contract's transitional
clause (§4, Phase 0; today that is the vesma central session for project
vesma). The mandate transfers to the installed carrier at the touchpoint —
never mid-wave. **Live chains are never restarted**: retrofit happens at
rotation points and wave boundaries, the migration mechanism being the
already-proven supplementary directives.

| Phase | What | Size | Gate |
|---|---|---|---|
| Phase 0 | Owner ratification; the transitional clause in force | S | The owner's word |
| Phase 1 | CR-045 canonization: the agent body + always-on instruction + registry CR-084 + role-contracts line + TL amendment + this ADR + methodology v1.2 | M | TL gate, publication by GWS; CR-070 wiring by citation |
| Phase 2 | Per-project charter instances; the L1 mandate moves from the transitional session to the carrier at the touchpoint | S | Per-project |
| Phase 3 | New chains with claims; merge-lock at the wave gate; retrofit at rotation points; the CR-034 cost-audit | M | The first wave under the model |

## References

- Vesma store cards: `820bee99` (archcom verdict), `728f422b` (owner
  ratification), `45e8bf45` (the board task card of the canonization wave),
  `df8500fa` (the methodology index card), `3b395804` (the split-brain
  incident — the claim-mechanics motivation).
- Committee protocol and ratified contract (team-local drafts, not shipped):
  `~/.gcw/architectural-committee/2026-12-18-session-coordination-model.md`
  and `~/.gcw/architectural-committee/2026-12-18-session-coordination-model-contract.md`.
- Methodology v1.2 (team-local, procedures): `~/.gcw/methodology/two-level-session-coordination.md`.
- Canon: registry record CR-084 (this wave's branch); the always-on
  instruction `three-level-session-coordination`; the agent body
  `gcw-session-coordinator` (plugin `gcw-session`) — authored in the same
  CR-045 wave.
- The application precedent: the vesma R1–R3 wave of 2026-12-18 — PR #542
  in the vesma repository, coordinated by session `sess_9521087b`.
- Related canon: CR-001 (delegation), CR-010/CR-082 (report envelopes),
  CR-026 (the number reservation), CR-034 (token cost — the cost-audit
  trigger), CR-038 (engineering questions never reach the owner), CR-044
  (the archcom convening), CR-057 (inter-session envelopes), CR-058
  (cross-project gate), CR-062 (self-rotation), CR-063 (own-project spawns),
  CR-064 (board claims), CR-067 (the living roadmap), CR-069 (charters),
  CR-070 (skill wiring), CR-072 (session cards — one writer per field).
- Related ADRs: 0041 (session cards — the custody grammar the claim
  mechanics reuses), 0042 (multi-harness home coexistence — the runtime
  landscape the two-kind split reflects).

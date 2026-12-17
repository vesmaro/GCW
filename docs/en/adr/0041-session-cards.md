# ADR 0041: Session cards — the owner's cross-session map

**Date:** 2026-12-15
**Status:** Accepted (ratified by the owner 2026-12-15)
**Decided by:** Owner ratification dialog, 2026-12-15 (three answers, Q1–Q3); the Q2
archive hybrid formalized by the Architectural Committee — Tech Lead (chair),
Product Architect, Senior System Engineer, no divergence (session
`session-cards-q2`) — on the owner's word «как сам решишь (с архкомом)»
("decide yourself, with the archcom"), per CR-044
**Author:** Tech Writer. This file is created uncommitted; commit/merge is a
separate owner/Git Workflow Specialist decision. Number reserved against fresh
`origin/main` (CR-026): 0041 verified free on origin/main 2026-12-15
(`1d6f1ab`, highest ADR 0040).

## Context

Owner directive 2026-12-14: at cross-session operations (hand-offs,
supplements, rotation, archiving) the owner has no single map — which session
is the chain's main, which are secondary, how they are linked, what each is
doing now, and whether a finished session may be archived. The inter-session
protocol (CR-057, CR-062, CR-064) regulates the sessions' own coordination,
but the owner reads reports, not memory; the map does not exist at his
reading surface.

The ratification dialog of 2026-12-15 fixed the three answers:

- **Q1 — the card lives in vesma.** The session card is a memory-store record
  tagged `session:card`; no separate service, no repo file as the primary
  carrier.
- **Q2 — archiving is a hybrid.** A finished session sets the 📦 marker
  itself; the MAIN session of the chain confirms the archive. The owner's
  word «как сам решишь (с архкомом)» moved the Q2 formalization to the
  Architectural Committee (session `session-cards-q2`, 2026-12-15: PA and SSE
  positions converged, chair verdict "merge, accept").
- **Q3 — the map rides the reports.** Every report of an active chain carries
  a «ЦЕПОЧКА» ("chain") block — the chain's composition and statuses at the
  surface the owner already reads.

The committee's verbatim positions and the challenge record live in the
archcom protocol; this ADR records the decisions and links, not the
mechanics.

## Decision

### The session card (Q1)

One vesma record per session — `session:card`, alongside `project:<slug>` of
the chain's project and `vesma:checkpoint` on the final G3. Format:

| Field | Content | Writer |
|---|---|---|
| role | the session's role in the chain | session |
| mandate | the self-sufficient spawn mandate | session |
| main-session-id | the chain's main session; duplicated in the record text | session |
| timestamp | last update | session |
| chain | main / secondary composition — on the FULL card of the chain-main only; the short card carries none | chain-main |
| status tape | 🔄 running · ⏸ waiting for the owner · ✅ done · 📦 packed | session |
| archive | the archive field — grammar below | the chain-main (`confirmed`; and the v1 `pending` — the one writer-matrix exception, before the session exists) · the session (initial `pending` on its OWN and ОДИНОЧНАЯ cards) · owner (`force-closed`; the ОДИНОЧНАЯ confirmation, terminal on heir-less deaths) |
| buffer pointer | where the results payload lives | session |
| links | brief, branch, board card | session |

The archive field grammar:

`pending | confirmed(by=<main card-id>, date) | rejected(<open question>) | force-closed(owner, <дата>, причина: авто-ротация | вручную)`

🪦 (archived) is legitimate only at `confirmed` or `force-closed` — 🪦 itself
is a DERIVED displayed state rendered from the archive field plus the fact of
physical archivation, not a written ribbon value. One writer per field, with
the v1 qualifications: the session writes its own state — the initial
`pending` on its OWN and ОДИНОЧНАЯ ("standalone") cards; the chain-main
writes the archive field — `confirmed`, and the v1 `pending` (the one
writer-matrix exception, before the session exists); the owner writes only
`force-closed` — the confirmation of an ОДИНОЧНАЯ card (no chain-main) and
the terminal step on an heir-less death. The chain-composition field exists
only on the FULL card of the chain-main — a short card carries none. A card
is re-issued under the SAME card-id (the latest by time wins, the previous
is superseded) — no id churn.

### The archive hybrid (Q2)

- The session itself sets 📦 when its work is packed: the final G3 checkpoint
  is made, the buffer pointer is on the card. On an unacknowledged CR-057
  envelope (the addressee never confirmed receipt) the secondary session goes
  📦 immediately, with the buffer, no retries — the envelope is a
  notification, never a truth carrier.
- The main session confirms via the archive field: 📦 → 🪦 with
  `confirmed(by=<main card-id>, date)` — the 🪦 glyph is the derived display
  (see the card format); the written fact is the archive field's value.
  `confirmed` means "the results are collected and verified" (in the spirit
  of CR-014/CR-041), issued in batch, not per artifact.
- The confirmation gates ONLY the card's 📦→🪦 transition — not the session's
  closure (closure stays under session-lifecycle, CR-068) and not the CR-064
  board claims.
- Failure branch, three steps: the main session dies → the HEIR inherits the
  confirmer authority (the custody line in the spawn mandate, per CR-062
  self-rotation) → the owner force-closes
  (`force-closed(owner, <дата>, причина: авто-ротация | вручную)`) as the
  terminal step. A NEIGHBOR session never mutates another session's card
  — it only FLAGS a `pending` older than 24 h, inside its existing mandatory
  pre-flight sweep (no new timers, no new daemons).
- Auto-TTL and self-🪦 are forbidden: a machine does not archive human work,
  and a session never archives itself (the CR-064 canon, section H item 4).
  The auto-TTL ban targets automatic CONFIRMATION of human work — not the
  owner's archive timer: the environment's auto-rotation and the owner's
  manual archiving (CR-064, section H item 4) remain the physical mechanisms;
  a session archived with a `pending` card gets
  `force-closed(owner, <дата>, причина: авто-ротация | вручную)` post-factum.

### The buffer = the final G3 checkpoint

- The ticket is the index: card-id, mandate, main-session-id, timestamp,
  status tape, buffer pointer — this is what the card carries.
- The payload is the final G3 checkpoint record itself, written once (no
  rewrite churn, no second artifact).
- A payload over ~4 KB moves to a file in the SENDER's repo, in a dedicated
  non-shipped directory (e.g. `handoff/buffers/`); the card carries the path.
  Never under `scratch/`. Removed or masked when the card reaches
  `confirmed`/`rejected`.
- The buffer file is cleaned by the payload's owner — the secondary session
  after `rejected`; on `confirmed` the duty travels in the sender side's
  CR-062 heir mandate or the sender's next session; the confirmer of a
  foreign repo never edits it.
- Masking (CR-055) applies to the card layer — no secret values in cards,
  the buffer checkpoint, or the payload file (a structural reference instead
  of a value); the payload file — CR-070's path hygiene applied to the
  buffer layer.
- Thresholds — 4 KB and 24 h — are starting values, movable by the owner's
  word.

### The ЦЕПОЧКА block (Q3)

Every owner-facing report of an active chain carries the «ЦЕПОЧКА» block —
it rides the CR-010 checkpoint-board envelope; inter-session envelopes are
untouched. The block lists the chain's main session, the secondary sessions,
the links, the current statuses — the map lives where the owner already
reads.

### Numbering

TL collision ruling 2026-12-15: this wave's canon records take **CR-072**
(session cards) and **CR-073** (the archive hybrid + buffer); the З4
release-gates reservation (ADR 0040 §A.6, last holding CR-072+) shifts to
the next free block after this wave — the number is re-verified at the
batch's own landing. Verified against fresh origin/main 2026-12-15 (`1d6f1ab`):
highest record CR-071, CR-072/073 free.

## Rationale

- **The card is a record, not a file and not a service.** Vesma is the store
  every session already serves and recalls (G1/G3); recall is the only
  mechanism that surfaces a card after its session's death. A repo file sits
  outside recall; a separate service is disproportionate for fewer than ten
  live sessions (the committee's scale check).
- **The hybrid closes the owner's stated fear** — the sudden death of the
  main session with results uncollected. Authority follows the chain's role:
  the main holds the map, the heir inherits custody with the mandate
  (CR-062), the owner is only the terminal force-close. A neighbor — the one
  actor that can DETECT a stall — is confined to flagging, so a foreign
  session never mutates a card without a mandate.
- **One writer per field** keeps the card single-truth: the status namespace
  stays the session's own, and the confirmation is another actor's act —
  therefore another field. Mixing them (a 📦✓ step in the tape) breaks the
  write discipline by construction.
- **The buffer reuses G3, not a new artifact.** The final checkpoint already
  exists in canon; a separate "result ticket" would duplicate it and drift.
  The index/payload split keeps vesma lean (recall-friendly), while payloads
  over ~4 KB land in git, where they are reviewable and diffable.
- **The confirmation gates one transition, nothing else** — minimal blast
  radius: closures and claims keep their own failure points (CR-068, CR-064);
  the archive decision cannot deadlock a session or move a board claim.
- **The map rides the reports (Q3)** because the owner's reading surface is
  the report, not memory — the ЦЕПОЧКА block costs a paragraph per report and
  removes the need for the owner to query memory at all.

## Alternatives considered

From the archcom protocol (`session-cards-q2`, 2026-12-15):

| Alternative | Verdict |
|---|---|
| A 📦✓ step in the status tape | **Rejected** — mixes actors in the status namespace; breaks "one writer per field" |
| The CR-057 envelope as the confirmation carrier | **Rejected** — does not survive the main session's death, does not surface on recall; good only as a notification |
| Separate "result tickets" as the buffer | **Rejected** — a duplicate of the G3 checkpoint: two truths about the result, drift |
| A repo file as the primary buffer | **Rejected** — outside recall/search, ambiguous "which repo", a secrets surface in git; accepted as the place for payloads over ~4 KB (path on the card) |
| Auto-confirmation by timeout (auto-confirmation TTL) | **Rejected** — silent machine archiving of human work; against the honesty canon |
| The owner as the default confirmer | **Rejected** — a bottleneck on every archive; against CR-038/CR-014 |
| A neighbor session (coordinator) as confirmer | **Rejected** — a foreign session is never mutated without a mandate; a neighbor only detects/flags |
| A separate buffer service/DB | **Rejected** — a new component for fewer than ten live sessions; disproportionate |

## Consequences

**Positive.**

- The owner gets the cross-session map twice: at rest (the cards in memory,
  surfaced by recall) and in motion (the ЦЕПОЧКА block in every chain
  report).
- Archiving becomes a gated act with explicit custody: no zombie cards (the
  >24 h neighbor flag), no silent self-archiving, and a terminal owner step
  for the dead-chain case.
- The buffer adds no new artifact — the final G3 checkpoint is the payload;
  big payloads land in the sender's repo, where they are reviewable.

**Negative / accepted risks.**

- The card layer rides the memory store — the accepted single substrate (no
  better alternative in the stack); a store outage suspends card writes and
  confirmations until it recovers. No fallback carrier is introduced.
- Zombie `pending`: a dead main without a spawning heir leaves the card
  pending — detection is the neighbor's >24 h flag and resolution the
  owner's force-close, both human-latency paths.
- Rubber-stamp `confirmed` issued without actual verification; mitigated by
  the field's meaning ("collected and verified", the CR-014/CR-041 spirit)
  and the batch discipline.
- The payload file is a secrets surface — git-resident text; controlled by
  CR-055 masking (structural references instead of values), ordinary
  reviewability (the file is diffable), and pre-publication sanitization
  (`oss-release-sanitization`).

**Canonization and follow-ups.**

- Canon registry gains CR-072 (session cards) and CR-073 (the archive
  hybrid + buffer); the З4 release-gates reservation shifts to the next
  free block (TL collision ruling 2026-12-15).
- Instruction `inter-session-communication` gains section O — the
  session-card protocol (card format, archive field, buffer, ЦЕПОЧКА block,
  the failure branch).
- The heir's spawn mandate gains the custody line: the confirmer authority
  inherits with the chain custody (CR-062).
- CR-057 envelopes gain the card-id — messages reference the card, not only
  the session.
- Compliance-ring candidates (the pre-flight >24 h pending flag; the ЦЕПОЧКА
  presence in chain reports) land after stabilization — until then both stay
  honest P-probes, not instruments.
- Staleness detection for live-status cards (🔄/⏸ with a stale «Обновлено»)
  — a compliance-ring candidate after stabilization; today only `pending`
  older than 24 h is flagged.

## References

- Canon registry records CR-072 (session cards) and CR-073 (archive hybrid +
  buffer) — this wave's branch
- Instruction `inter-session-communication` (section O — session cards)
- Archcom session `session-cards-q2`, 2026-12-15: team-local protocol
  `~/.gcw/architectural-committee/2026-12-15-session-cards-q2.md`
- Vesma: the `session-cards-q2` decision record (project:gcw, vesma:decision,
  committee)
- Owner directives: 2026-12-14 (the cross-session map), 2026-12-15
  ratification dialog (Q1–Q3)
- ADR 0040 (the numbering scheme §G.1 and the collision passes §A.6 — the З4
  reservation shifted past this wave's block)
- Related: CR-010 (report envelope — the ЦЕПОЧКА block rides it), CR-014 and
  CR-041 (the meaning of `confirmed`), CR-026 (fresh-origin reservation),
  CR-038 and CR-014 (the owner is not the default confirmer), CR-044 (the
  archcom convening), CR-057 (the envelope is a notification), CR-062
  (self-rotation, the heir mandate), CR-064 (board claims — untouched by the
  gate), ADR 0030 (compliance-ring — the candidate probes), ADR 0037 (public
  mirror — the path discipline)

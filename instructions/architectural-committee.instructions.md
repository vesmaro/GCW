---
applyTo: '**'
description: Architectural Committee — deliberative body for architectural decisions; produces protocol (team-local), architectural contract (technical spec), and ADR (formal record)
---

> **RU:** Архитектурный комитет — совещательный орган для решений, меняющих форму системы, runtime или безопасность.
> **RU:** Обязателен для переписываний ядра, новых подсистем безопасности, кросс-репозиторных контрактов; не для рутины.

# Architectural Committee

## Applies to all agents

The committee is a **deliberative governance body**, not a single-senior
decision. It convenes multiple perspectives to challenge, debate, and
decide architectural proposals before they become binding. A senior
working alone can make routine decisions; the committee is for choices
that shape the system's direction, runtime characteristics, or
security posture.

**Style governing.** The committee's output — protocols, contracts,
user-facing reports — is governed by `response-style.instructions.md`
and `communication-language.instructions.md` exactly like every other
agent. Conclusion-first, visual scannability, verb-led cells, no
telegram-style, no per-token EN/RU mixing, acronym legends for any
codes. The committee is NOT exempt from the response-style rules.

---

## Trigger phrases

- «вынеси на архком» · «хочу чтобы архком обсудил»
- Route: either owner phrase convenes the committee on the named topic (or, with no topic, on the currently debated decision) — the owner's word overrides the convene table above; canon registry CR-044 (`canon/registry.md`).

## When to convene

Convene the committee when a proposal is **architectural** — it changes
system shape, runtime stack, data model, security boundary, or
cross-project contracts. Routine bug fixes, refactors, and feature
slices do NOT require the committee.

| Signal | Convene? |
| --- | --- |
| Rewrite of a core backend / language swap | Yes |
| New encryption / secrets subsystem | Yes |
| Cross-repo contract change | Yes |
| Schema migration affecting multiple consumers | Yes |
| Bug fix inside one module | No |
| Local refactor with no API change | No |
| Docs-only change | No |

---

## Participants

| Role | Why | Required? |
| --- | --- | --- |
| `GCW: Tech Lead` | Engineering owner, breaks tie, calls the vote | Mandatory (chair) |
| `GCW: Product Architect` | System shape, scaling, global goals | Mandatory |
| `GCW: Analytics Lead` | Analytics, metrics, user-research impact | Mandatory for product-affecting proposals |
| `GCW: Senior Security Engineer` | Threat model, risk acceptance | Mandatory for security-affecting proposals |
| `GCW: Senior System Engineer` | Implementation feasibility, cost | Optional, called by Tech Lead |
| Other seniors | Domain expertise as needed | Optional, at Tech Lead's discretion |

The **chair** (Tech Lead) decides who else joins. A proposal is valid only
if every mandatory participant for its domain has weighed in.

---

## Process

- **Submit** — any senior or the user opens a proposal. Format: problem
  statement, proposed change, alternatives considered, expected impact.
  Record in vesma as `vesma:open-question` until decided.
- **Convene** — Tech Lead invites mandatory participants. Each
  participant writes their position. **Позиция first** as a bold
  headline (`**Позиция:** рекомендовать | рекомендовать против | условно —
  <заголовок одним предложением>`), justify SECOND. No burying the position
  three paragraphs in.
- **Challenge** — participants critique each other's positions openly.
  Honesty over politeness: a bad proposal must be called bad, with
  reasons. Every opinion matters, including dissent.
- **Decide** — chair calls the decision: accept, reject, or defer.
  Defer only with explicit re-evaluation triggers.
- **Record** — accepted/rejected decisions become **four** artefacts
  (see "Artefacts" below): protocol, architectural contract
  (if complex), ADR, vesma entry. Deferred stays `vesma:open-question`
  with revisit triggers.

---

## Artefacts

The committee produces **four artefacts**, each with a distinct
purpose, audience, and storage location.

1. **Protocol** — the deliberation record: participants, positions,
   challenge phase, decision, alternatives rejected. Team-local:
   `~/.gcw/architectural-committee/YYYY-MM-DD-<topic-slug>.md` (or
   project-local `.archcom/sessions/` if the project owns that
   convention). **MUST NOT be committed to any project repository.**
2. **Architectural contract** — the **technical specification of the
   decision**: phases, components, risks accepted, open questions,
   interfaces, implementation owner. Denser than a protocol, lighter
   than an ADR. Same location as the protocol, `-contract.md` suffix;
   team-local, NOT committed. Produce ONLY when the decision is
   complex enough — multi-phase, multi-component, risk acceptance, or
   a contract change affecting multiple consumers; simple
   accept/reject decisions skip it. Referenced from the ADR's
   `## References` by vesma id, not file path.
3. **ADR** — the formal, committed record:
   `docs/*/adr/NNNN-<topic-slug>.md` in the project repo. Authored by
   `@GCW: Tech Writer` via `runSubagent` (the committee does NOT
   author it inline), using the protocol + contract as input and the
   `adr-writer` skill as the format. The ADR's "Alternatives
   considered" draws from the challenge phase — every rejected
   alternative from the protocol becomes a row.
4. **Vesma** — the searchable decision entry (findable via
   `vesma_search(tags=["committee"])`):

```text
vesma_add(
  content="<decision + rationale + alternatives rejected>",
  tags=[
    "project:<slug>",
    "agent:<decision-owner-slug>",
    "vesma:decision",
    "committee"
  ]
)
```

For deferred proposals, use `vesma:open-question` instead of
`vesma:decision`, and include revisit triggers in the content.

Full templates (protocol / contract / user-facing response, Russian)
and the reference example: skill `architectural-committee`.

### Artefact relationships

```mermaid
flowchart LR
  PROTO[Protocol<br/>team-local, never committed] -->|input| CONTRACT[Architectural contract<br/>team-local, never committed]
  PROTO -->|input| ADR[ADR<br/>formal, committed]
  CONTRACT -->|referenced from References| ADR
  PROTO -->|summarised| VESMA[Vesma entry<br/>vesma:decision + committee tag]
  CONTRACT -->|summarised| VESMA
  ADR -->|formal record| VESMA
```

| Artefact | Audience | Committed? | Author |
| --- | --- | --- | --- |
| Protocol | Team (engineers + agents) | No (team-local) | Chair (Tech Lead) |
| Architectural contract | Implementer + reviewers | No (team-local) | Chair or delegated senior |
| ADR | Future contributors | Yes (`docs/*/adr/`) | `@GCW: Tech Writer` via `runSubagent` |
| Vesma entry | Any agent (searchable) | N/A (vesma store) | Chair |

---

## Protocol template (Russian)

Full template: skill `architectural-committee` («Protocol template
(Russian)»). Conclusion-first — `## Решение` opens the file;
per-participant `**Позиция:**` bold headline precedes the rationale.

### Protocol rules

- **Conclusion-first.** `## Решение` is the first section after the
  title. No "Повестка" or "Участники" wall before the decision.
- **Position-first per participant.** The `**Позиция:**` bold headline
  is the first line of each participant section; values are русифицированы
  (`рекомендовать | рекомендовать против | условно`). Rationale follows.
  No "SPIKE FIRST" heading then three paragraphs before the position.
- **Verb-led cells.** Every table cell is a complete short phrase with
  a verb or a clear noun phrase. Telegram-style (`Починен:`,
  `Утвердил фазированный roadmap` with no subject) is forbidden.
- **One language per row.** Prose stays in one language per table row;
  code identifiers and file paths stay in backticks. No per-token
  EN/RU mixing inside a sentence (see `communication-language.instructions.md`).
- **No decorative codes.** Avoid `archcom:session` style markers at
  the top of the file — the H1 title already identifies the artefact.
  If you must tag the artefact type, use a YAML frontmatter block with
  `type: protocol`, not a prose marker.
- **Blockquote-isolated decisions.** When the decision or a dissent
  needs to stand out visually, use `>` blockquote — one decision per
  block.
- **Acronym legend.** If the protocol uses codes (P0/P1/P2, M/L/XL,
  CVE, JTBD), define them once at the top of the table or on first
  use. `P0 = критично, P1 = важно, P2 = позже` — never bare codes.
- **Never commit protocols to the repo.** They are team-local.

---

## Architectural contract template (Russian)

Full template: skill `architectural-committee` («Architectural
contract template (Russian)»). Conclusion-first; verb-led participant
cells; one artefact per file; references (not duplicates) the protocol
and ADR; Mermaid for architecture; team-local.

### Contract rules

- **Conclusion-first.** `## 1. Краткое резюме` opens with the
  decision, not the agenda.
- **Verb-led participant cells.** The participant table uses complete
  phrases with verbs, not telegram-style fragments.
- **One artefact per file.** A contract is one file per decision; do
  not merge multiple committee outcomes into one contract.
- **Reference, do not duplicate.** The contract references the protocol
  and ADR by path/id; it does not copy their content. The contract's
  job is the technical spec, not the deliberation or the formal record.
- **Mermaid for architecture.** Use `mermaid` fenced blocks for
  architecture diagrams — not ASCII art, not prose descriptions of
  flows.
- **Team-local.** Same storage rule as the protocol — never committed
  to the project repo.

---

## User-facing response template (Russian)

When the committee reports back to the user, the convening agent (Chief
of Staff or Tech Lead) MUST use the visual layout from
`response-style.instructions.md`. The old flat `📋 Architectural
Committee` block is retired. Full template: skill
`architectural-committee` (its «Output» section holds the rendered
form).

### Response rules

- **Conclusion-first.** `## ✅ Решение комитета` is the first section.
  No "archcom:session" header, no participants list, no agenda before
  the decision.
- **Verb-led bullets.** Every "Решение комитета" bullet starts with a
  verb (принял, утвердил, отклонил, делегировал).
- **One decision per blockquote.** Each "Нужно от тебя" item is its own
  `>` block with `(a)`/`(b)` options and an italic recommendation.
- **Visual layout mandatory.** `## ✅ / ⏳ / 🎯 / 📌 Итог` with emoji
  anchors, per `response-style.instructions.md`.
- **Acronym legend.** If the response uses priority codes (P0/P1) or
  complexity ratings (S/M/L), define them once.

### Report format — proposals verbatim-first (mandatory)

Precedent (2026-07-27, vesma `d96abf11`): a dense chair-synthesis report was
rejected as unreadable — the specialists' own proposals were drowned by
the chair's pre-framing. Committee reports therefore follow the user-facing report
canon (`response-style.instructions.md` § "User-facing reports") with
the committee-specific shape below:

- **Positions before synthesis.** Each participant's proposal appears
  as their **named statement in their own wording** before the chair's
  synthesis. The synthesis follows; it never replaces or paraphrases
  away the participants' words. A reader must see who proposed what
  without trusting the chair's compression.
- **Four-section shape.** Decision → What each side proposed → Why
  chosen or rejected → Next steps. ≤4 sections.
- **Plain professional language.** Internal codenames and shorthand
  expand on first use; the reader is the project owner, not a peer
  agent. A report needing its own legend is a defect — rewrite before
  sending.

---

## Reference example (Russian)

A worked reference committee report (federation decision, conclusion-
first, verb-led, one decision per blockquote) with its full
translation-notes paragraph lives in skill `architectural-committee`
(«Reference example (Russian)»)

---

## Principles

- **Honesty, impartiality, professionalism** — no fear of offending; we
  are a team and every opinion matters.
- **Position first, justification second** — no buried "but" three
  paragraphs in. The `**Позиция:**` bold headline is mandatory.
- **Full reasoning with examples** — vague objections are noise.
- **Dissent is recorded** — a minority position enters the ADR as
  "alternatives considered", not silently dropped.
- **No decision by fatigue** — the chair does not push a proposal through
  because the discussion is long. If unresolved, defer with triggers.

---

## Relationship to ADR and vesma

| Stage | Artefact | Where |
| --- | --- | --- |
| Proposal open | `vesma:open-question` | vesma |
| Decision reached | Protocol + contract + ADR + `vesma:decision` | team-local + team-local + `docs/*/adr/` + vesma |
| Committee session | `vesma:decision` + `committee` tag | vesma + `~/.gcw/architectural-committee/` |
| Deferred | `vesma:open-question` + revisit triggers | vesma |

The committee **does not replace** the ADR process (ADR 0007, 0008) or
vesma decision capture. It is the deliberation layer that feeds them.
The **ADR is authored by `@GCW: Tech Writer`** (invoked via
`runSubagent` from the convening agent), not by the chair inline —
this separates deliberation from formal-record authoring and ensures
the ADR meets Tech Writer's format standards.

### Vesma tagging for committee records

All committee-related vesma entries MUST include the `committee` tag
(in addition to required `project:`, `agent:`, `vesma:` tags):

```text
tags=[
  "project:<slug>",
  "agent:<slug>",           # the decision owner (usually gcw-tech-lead)
  "vesma:decision",        # or vesma:open-question for deferred
  "committee"               # marks this as architectural committee record
]
```

Any agent can find all committee decisions:
`vesma_search(query="...", tags=["committee"])`

Find committee decisions for a specific project:
`vesma_search(query="...", tags=["committee", "project:<slug>"])`

**Optional workflow-state tag:**

| Tag | When | Removed when |
| --- | --- | --- |
| `committee:queue` | Open question awaiting committee review | Decision reached, question withdrawn, or superseded by another question |

The `committee:queue` tag is a workflow-state marker, not a permanent
classification. Add it to `vesma:open-question` entries that should
appear in the review queue (see "Очередь вопросов / Question queue"
below). Remove it when the committee decides, the question is withdrawn,
or the question is superseded by another — the entry then carries only
`committee` (and the `vesma:decision` subtype if superseded by a decision).

**Tag-contract verification:** `committee:queue` passes
`strict_tag_contract=true` — empirically verified 2026-07-18 via
`vesma_add` probe (entry accepted, status=`raw`). The tag-contract
whitelist lives in the Vesma pack canon (`vesma integration setup`).

Find the current queue:
`vesma_search(query="...", tags=["committee:queue"])`

---

## Open topics

This file does **not** track project-specific architectural topics —
open questions and committee decisions live in vesma, scoped to their
project and searchable by any agent (`tags=["committee:queue"]` for
the review queue, `tags=["committee"]` for all decisions,
`tags=["committee", "project:<slug>"]` per project). Tracking project
state in a global `applyTo: '**'` instruction makes every agent of
every project pay context for one project's state
(`context-hygiene.instructions.md` rule 1). Extracted to vesma on
2026-07-28: Go rewrite of the memory backend (open question, id
`<decision-id>`); Internal-project integration (decision — recommend against, id
`<decision-id>`).

---

## Question queue

Questions accumulate between committee sessions. The queue tracks
pending questions so the committee can review them sequentially when
it convenes. The queue lives in vesma, not in this file — this file
lists only the most active topics (see "Open topics" above).

**Inline-list sync rule:** when a queued question is decided, withdrawn,
or superseded, update or remove it from the inline "Open topics" list
in the same change — the curated subset and the vesma backlog must not
drift.

### Tag

`committee:queue` — marks an open question awaiting review. This is a
**workflow-state tag**, not a permanent classification. When the
committee reaches a decision, remove `committee:queue` from the entry
(or supersede it with a `vesma:decision` entry tagged `committee`
only).

| Tag | Purpose | Permanent? |
| --- | --- | --- |
| `committee` | Marks any committee record (decision, open-question, contract) | Yes |
| `vesma:open-question` | Vesma subtype for unresolved questions | Yes (subtype) |
| `committee:queue` | Marks a question pending in the review queue | No — removed after decision |

### How to add a question to the queue / find the queue

Code blocks: skill `architectural-committee` («Queue how-to blocks»)
— `vesma_add(..., tags=[..., "committee:queue"])` to add;
`vesma_search(tags=["committee:queue"])` to find (scope per project
with `tags=["committee:queue", "project:<slug>"]`).

### Queue lifecycle

```mermaid
flowchart LR
  A[Question added<br/>committee:queue] --> B[Committee convenes]
  B --> C{Outcome}
  C -- decide --> D[Remove committee:queue<br/>or supersede with vesma:decision]
  C -- defer --> E[Keep committee:queue<br/>add revisit triggers]
  C -- withdrawn --> F[Remove committee:queue<br/>keep vesma:open-question<br/>add withdrawn reason]
  C -- superseded --> G[Remove committee:queue from A<br/>keep vesma:open-question<br/>add superseded by B id]
  E --> B
```

1. **Add** — any senior or the user opens a question with
   `committee:queue` tag.
2. **Convene** — the committee reviews queued questions when it next
   convenes.
3. **Decide** — on decision, remove `committee:queue` (or supersede
   with a `vesma:decision` entry tagged `committee` only).
4. **Defer** — if the committee defers, keep `committee:queue` and add
   revisit triggers to the entry content.
5. **Withdraw** — if the question is withdrawn without a decision,
   remove `committee:queue`, keep `vesma:open-question`, and append
   `withdrawn: <reason>` to the entry content. Without this, withdrawn
   questions pollute queue search forever.
6. **Supersede** — if question A is superseded by question B (A becomes
   irrelevant because B's decision covers A), remove `committee:queue`
   from A, keep A's `vesma:open-question` subtype, and append
   `superseded by <B id>` to A's content. Without this, the audit trail
   loses the supersession link.

### Priority — chair sets review order

The queue is **not strictly FIFO**. The chair (Tech Lead) sets review
order by architectural urgency:

- **Default:** FIFO — oldest questions first.
- **Critical:** urgent questions jump the queue. The chair marks
  priority in the entry content or convenes a focused session.

Priority codes (define once): P0 = critical, P1 = important,
P2 = later, P3 = backlog.

---

## Invocation

To convene the committee, invoke skill `architectural-committee`
(user-invocable, in the `gcw-concierge` plugin). The skill handles
project detection, prior-decision check, participant convening with
position-first instructions, the challenge phase, and four-artefact
recording (protocol + contract + ADR via Tech Writer + vesma). This
instruction defines the committee; the skill is the trigger.

---

## Conflict resolution

- This instruction **complements** `gcw-agent-behavior.instructions.md`
  §6 (escalation) — that governs when a senior escalates; this governs
  how a multi-senior decision is reached.
- The ADR process (ADR 0007) remains authoritative for the *record*;
  this instruction governs the *deliberation* that produces the record.
- `response-style.instructions.md` and `communication-language.instructions.md`
  govern the *shape and language* of all committee output; this
  instruction is NOT exempt from the response-style rules.
- If a single senior can decide within their own domain without
  architectural impact, the committee is not required — scope discipline
  and senior autonomy apply.

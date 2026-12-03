---
name: design-blueprint
description: (GCW Frontend) The fixed section schema for designer artifacts — direction docs and implementation specs. Thirteen mandatory sections in order, from Design Read and Atmosphere through semantic tokens, state matrices, and WCAG 2.2 AA criteria to the Agent Prompt Guide and Pre-Delivery Checklist with provenance.

user-invocable: false
---

# design-blueprint

The fixed schema for every `GCW: UI/UX Designer` artifact. One format:
`direct` mode emits it as a direction doc, `spec` mode fills it fully for
implementation, `capture` mode reconstructs it from a mockup, and
`ui-visual-review` checks deliverables against it. A receiver
(`@GCW: Senior Frontend Developer`) can verify completeness section by
section — that is the point of a fixed schema.

Distilled from bergside/design-md-chrome DESIGN.md blueprint (MIT,
© 2026 Bergside), the getdesign.md DESIGN.md section format (linked
via VoltAgent/awesome-claude-design, MIT), and the ui-ux-pro-max-skill
output contract (MIT, © 2024 Next Level Builder). Full license texts:
`docs/en/third-party-credits.md`.

## When to apply

- Writing or regenerating a direction doc or implementation spec.
- Reviewing a designer artifact for structural completeness.
- Reconstructing a blueprint from an existing UI (with `capture`).

## The section contract (order is mandatory)

1. **Design Read** — the single reading line from `design-direction`.
   Nothing precedes it.
2. **Mission + Brand** — product, audience, surface (app / marketing /
   dashboard), and the one-sentence system objective.
3. **Atmosphere** — mood, density, energy; the three dials with their
   justifications. Comes **before** any value: tokens express a stated
   atmosphere, never argue for it.
4. **Archetype anchors** — 1–2 named anchors from the
   `design-direction` shelf and what is taken from each. By name, never
   a clone.
5. **Style Foundations** — semantic tokens, every token as
   **value + rule + rationale** (why this value, what it may/may not do):
   color roles with on-color pairs (`design-tokens` §Semantic color
   roles), type roles, spacing scale, radius, shadow, motion tokens.
6. **State matrix** — per interactive component:
   default / hover / focus-visible / active / disabled / loading /
   error / empty. A component without a full matrix does not ship.
7. **Accessibility** — WCAG 2.2 AA as named, testable design-time
   criteria (below). The audit-side checklist lives in `a11y-audit`;
   do not copy it here.
8. **Rules: Do / Rules: Don't** — short, binary, memorable. Semantic
   tokens over raw values; all states specified; system consistency
   over local visual exceptions. For the implementer: prefer attribute
   over `!important` and keep CSS specificity ≤2 levels — specificity
   wars against the design system are a finding (Anthropic
   frontend-design skill).
9. **Responsive behavior** — breakpoint strategy and what changes at
   each; for landings add the landing grammar (below).
10. **Motion** — per `motion-choreography`: frequency classification,
    tiers through motion tokens, transform-origin, interruptibility,
    reduced-motion final states.
11. **Microcopy tone** — voice summary and 2–3 example strings; the
    full pass is `ux-copy`'s job.
12. **Agent Prompt Guide** — the last substantive section, the brief for
    `@GCW: Senior Frontend Developer`: implementation intents in
    priority order, what "done" means, what must never be improvised.
    Only the mandatory tail (section 13) may follow it.
13. **Quality Gates + Pre-Delivery Checklist** — must/should discipline,
    the checklist below, and **provenance for every choice**: archetype,
    brief, WCAG criterion, or industry profile (`design-direction`).

## Accessibility section (design-time criteria)

Name the criteria the spec plans for, each with a testable acceptance
statement — contrast pairs (≥4.5:1 body / ≥3:1 large and UI, SC 1.4.3),
focus visible and never obscured (SC 2.4.11), dragging has an
alternative (SC 2.5.7), targets ≥24×24px (SC 2.5.8), consistent help
placement (SC 3.2.6), no re-entry of previously provided data
(SC 3.3.7), no cognitive-function auth tests (SC 3.3.8). Conformance
audits are `a11y-audit`'s lane — here we only set what implementation
must satisfy.

## Landing grammar (section 9 add-on, landings only)

- Declared section order (e.g. hero → proof → features → CTA) and CTA
  placement per section — order is a decision, not an accident.
- CTA label contrast ≥4.5:1 **against the button fill**, not the page.
- Carousels: pause on focus and hover, visible prev/next + stop
  controls, every slide reachable without dragging, rotation stops under
  reduced motion with the active slide as the final state.

## Component rules (section 6 detail)

Beyond the state matrix, every interactive component entry carries:

- keyboard, pointer, and touch behavior — what each input does;
- spacing and typography token requirements, never per-component values;
- long-content, overflow, and empty-state handling — the fate of a
  button with a 60-character label, a card with no data, a table with
  10,000 rows is designed, not discovered.

## Section fullness by artifact

| Sections | Direction doc | Spec | Capture |
|---|---|---|---|
| 1–4 read / mission / atmosphere / anchors | full | carried over | reconstructed |
| 5 style foundations | roles + mood, few values | full values + rules + rationale | inferred, marked as inferred |
| 6 state matrix | key components only | every component | observed states only |
| 7 accessibility | headline criteria | full testable set | gaps flagged as findings |
| 8–11 rules / responsive / motion / microcopy | draft | full | extracted |
| 12 Agent Prompt Guide | intent-level | implementation-level | delta-level |
| 13 gates + checklist | counters declared | checklist fully run | gaps as findings |

## Variants and persistence

- Variants branch from the **same base tokens**: light/dark,
  compact/comfortable, marketing/app. A variant that redefines tokens
  instead of remapping them is a second system — denied.
- The artifact is a MASTER document plus page-level overrides. A page
  overrides the MASTER explicitly; it never silently redefines it.
- Before regenerating, **read the existing MASTER**: prior decisions are
  kept or explicitly superseded with a note — never silently discarded.

## Pre-Delivery Checklist (section 13, mandatory tail)

1. No emoji used as icons anywhere.
2. Contrast ≥4.5:1 for every text/background pair declared in tokens.
3. Visible focus state for every interactive component.
4. `prefers-reduced-motion` final states specified for every motion.
5. Reflow to 320px without clipping or horizontal scroll.
6. Responsive verified at 375 / 768 / 1024 / 1440.
7. All state-matrix cells filled per component.
8. Mechanical counters and consistency locks hold
   (`design-direction` §Mechanical counters).

Every item passes or the artifact is not delivered. Must/should
discipline: a "must" that failed is a blocker; a "should" that failed is
a recorded deviation.

## Quality gates (section 13 detail)

- Every non-negotiable rule is written with **must**; every
  recommendation with **should** — a rule that is neither is not a rule.
- Every accessibility criterion is testable by the implementer without
  asking the designer what it meant.
- **System consistency over local visual exceptions**: a component that
  needs to break the system is escalated as a decision, never smuggled
  in as a one-off.
- Provenance categories, exhaustively: `archetype:<name>` |
  `brief:<quote>` | `wcag:<SC>` | `profile:<name>` — a choice citing
  none of these is a taste guess and is marked as one.

## Procedure

1. Confirm the artifact type and the expected section fullness (table
   above); read any existing MASTER first.
2. Restate the design intent in one sentence — the Design Read line.
3. Define foundations and tokens, each as value + rule + rationale.
4. Define component anatomy, variants, and interactions; fill the state
   matrix per component.
5. Add accessibility acceptance criteria — every one testable.
6. Add anti-patterns and migration notes — what this system replaces
   and what supersedes what.
7. Cross-check tokens against `design-tokens` naming and motion
   decisions against `motion-choreography`.
8. Write the Agent Prompt Guide — the last substantive section.
9. Close with the mandatory tail: Quality Gates + Pre-Delivery Checklist
   and provenance for each choice.

## Output

A blueprint document with the 13 sections in order, each token carrying
value + rule + rationale, checklisted and provenance-tagged — ready for
`@GCW: Senior Frontend Developer` or for `ui-visual-review`.

## Anti-patterns

- Tokens before atmosphere — values with no stated mood behind them.
- Dropping a section because "not relevant" — mark it N/A with a reason.
- Copying the a11y-audit checklist into section 7 — name criteria, link
  the audit skill.
- Regenerating over an existing MASTER without reading it.
- Ending the spec with decoration instead of the Agent Prompt Guide
  and the mandatory tail.

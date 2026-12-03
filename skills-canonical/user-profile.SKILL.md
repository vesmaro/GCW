---
name: user-profile
description: "(GCW) User persona system for simulated runs — three axes (literacy / cost of error / repeatability), the predictive variable core, six named archetype presets with the Layperson default, domain overlays and the domain matrix, mandatory comprehension-probe review cases, per-preset focus_cases, and the simulation honesty rules."

user-invocable: false
---

# User profile

Single source of truth for simulating users: the axis skeleton, the named
archetype presets, the domain overlays and matrix, and the review-case and
honesty rules for any simulated-user run — a single `user-advocate` walk or
a Target User Group panel. Personas here are PREDICTIVE instruments: a preset
exists to predict specific barriers, not to decorate a report. Consumers:
product charters, `user-advocate` (personas section), the Target User Group
orchestrator (panel assembly), wave-acceptance passes.

## The three axes

### Literacy — how the product's language is met

| Stage | Meaning |
|---|---|
| **Layperson** | Does not dig in; works by intuition; stops at the first unexplained term. |
| **Regular** | Knows the product class's basic vocabulary; follows a flow without docs, but not the domain jargon. |
| **Expert operator** | Fluent in the product class and the domain; judges by efficiency of repeated flows. |

Persona literacy is NOT the agent's voice (committee rejection): the
simulating agent stays technically literate and articulates precisely — the
persona experiences, the agent articulates. The voice boundary is owned by
the `user-advocate` contract.

### Cost of error — risk context of the session

| Band | Meaning |
|---|---|
| **Low** | A mistake is undone with a click; exploration is safe. |
| **Moderate** | A mistake costs rework (lost input, a config to redo). |
| **High** | A mistake hits real assets: data loss, downtime, money, other people's work. |

### Repeatability — history with THIS product

| Stage | Meaning |
|---|---|
| **First-timer** | First contact; onboarding surfaces carry the run. |
| **Returning** | Knows the layout; re-teaching known things is a finding. |
| **Expert operator** | Runs the same flows daily; extra clicks compound. |

## Predictive variables (the core)

A preset is a ROW of these values; a run predicts barriers from them.

| Variable | Predicts |
|---|---|
| Vocabulary | Which terms block this persona, which read fine. |
| Cost of error + data-loss fear | Where the persona hesitates, double-checks, or abandons. |
| Repeatability | Whether friction is a one-time cost or compounding. |
| Device of the day | Screen size, interruptions, one-handed use, touch precision. |

**Channel is NOT a variable** — it is session context, stated in the brief
(desktop web, mobile web, native app). Never preset a channel into a persona.

## Archetype presets — core catalog

Six presets start the catalog (committee session 1 + owner amendment). The
Tier B anchor is the behavioral evidence that keeps a preset from being a
caricature (analogous-product observations, secondary data — see
`market-validation` for the evidence tiers).

| Preset | Literacy | Cost of error | Repeatability | Default vocabulary / device | Tier B anchor (fill per product) |
|---|---|---|---|---|---|
| **Layperson** — DEFAULT | Layperson | Low–moderate | First-timer | Everyday words only; device from the brief | First-use walkthrough of an analogous product |
| **Regular** | Regular | Moderate | Returning | Product-class terms; desktop unless briefed | Product-class reviews, support-FAQ phrasing |
| **Confident practitioner** | Regular | Moderate | Returning | Full product-class jargon; multi-window desktop | Power-user forum threads, how-to literature |
| **Expert operator** | Expert | Moderate–high | Expert operator | Full domain + product jargon; workstation | Ops runbooks, admin docs of analogous products |
| **Custodian of others' data** | Regular–expert | High | Returning–expert | Domain jargon + audit/confirm vocabulary | Compliance handbooks, admin-journey case studies |
| **Field mobile** | Regular | Moderate–high | Expert operator | Terse recognition of terms; phone, one hand, interruptions | Field-service app studies, one-handed UX research |

The default persona of EVERY run is **Layperson** unless the brief names
another profile + overlay explicitly. A charter persona is ADDED to a run,
never a substitute for the Layperson leg; excluding non-professionals
requires an explicit charter line naming the reason (internal or security
tooling). The mandatory Layperson leg is a property of the **panel
composition** (2-3 presets): a solo run with an explicitly named profile +
overlay is legal and runs as that one persona; Layperson coverage is
waived only by the explicit charter line.

## Delta rule — gating a new archetype

A new preset is admitted only when ALL THREE hold:

1. A product charter declares the audience (no speculative archetypes).
2. A Tier B anchor is named for it.
3. It differs from EVERY existing preset in **>= 2 core variables**.

Candidate on deck (passes the delta rule, activates on first charter): the
**Returning-after-pause** persona — repeatability re-entry plus elevated
data-loss fear (is my old data still there?) versus the Returning leg of
Regular. Catalog size = number of earned anchors, not ambitions.

BAD: "Let's add a 'retired user' preset — plausible audience" (no charter, no anchor, demographic).
GOOD: "Charter adds night-shift NOC operators; anchor: NOC handover reports; delta vs Expert operator = repeatability (shift-cycle re-entry) + device (wall board, not desktop)."

## Non-archetypes (recorded rejections)

- Demographics («пожилой», «цифровой уроженец») — overlays on any preset; age alone predicts no barrier the variables capture.
- Accessibility («слабовидящий») — a DIFFERENT axis (accessibility); covered by a11y gates, never by a persona.
- «Токсичный» — a stress-test MODE of a run (hostile input, abuse path), not a profile; never replaces a panel member.

## Domain overlays (professions are overlays, not profiles)

Applied on top of a preset when the charter names the domain. An overlay sets:

| Overlay variable | Changes |
|---|---|
| Vocabulary | The domain terms this persona owns — or lacks. |
| Environment | Where the work happens: ward, plant floor, office, cab. |
| Cost of error | May raise the band (regulated systems, live infrastructure). |
| Regulation | What must be logged, confirmed, or is prohibited. |

Overlays come from the brief/charter ONLY. A medical overlay on a product
with no medical charter is a caricature, not a persona.

## Domain matrix

Schema: broad product direction -> balanced composition «outside view» +
«domain user». Live rows are filled now; slot rows activate when a charter
names the domain; an EMPTY cell falls back to the **Layperson** preset
(the outside view is never dropped).

| Direction | Outside view | Domain user | Status |
|---|---|---|---|
| Hosting / infrastructure | Layperson, Regular | Expert operator + ops overlay | live |
| Analytics | Layperson, Regular | Confident practitioner + analyst overlay | live |
| Security | Layperson | Custodian of others' data + security overlay | live |
| UX / design tooling | Layperson, Regular | Confident practitioner + designer overlay | live |
| Medicine | Layperson | — (clinician overlay on charter) | slot |
| Technology (dev tools) | Layperson | — (developer overlay on charter) | slot |
| Mechanical engineering | Layperson | — (engineer overlay on charter) | slot |
| Science | Layperson | — (researcher overlay on charter) | slot |
| Engineering | Layperson | — (engineer overlay on charter) | slot |
| Public sector | Layperson | — (civil-servant overlay on charter) | slot |
| Education | Layperson | — (teacher overlay on charter) | slot |
| Finance | Layperson | — (finance-worker overlay on charter) | slot |
| Logistics | Layperson | — (dispatcher overlay on charter) | slot |
| Retail | Layperson | — (retail-worker overlay on charter) | slot |

The matrix PICKS variable values for a run; it does not create new personas.
Do not fill cells for completeness — quota rows are ritual fuel.

## Mandatory review cases (briefing default)

Every persona run carries these unless the charter EXCLUDES one with a
recorded justification. Interface cases are NOT duplicated here — they live
in the `user-advocate` contract (5-second rule, journey stops); a panel
does not re-measure them.

### Product — comprehension probes (CLOSED list, three probes only)

1. What does this product do? (state it in one sentence, own words)
2. First impression — what is this screen for?
3. Expectations vs reality — what did you expect to happen, what happened?

Value verdicts are FORBIDDEN — stated intent is the weakest evidence class.

BAD: "Would you use this? Is it valuable? Would you pick it over X?"
GOOD: "In your words — what does this do?" then compare with the charter's
purpose sentence; a mismatch is a finding, agreement is noted as such.

### Functionality

Can the persona complete the brief's core task end-to-end? Where does the
journey stop? Structural defects (dead ends, no feedback, jargon walls)
gate merge like a linter — see Honesty rules.

### Navigation and language

Are flow transitions readable to this persona? Which labels are misread?
(Understanding-level probes only; interface UX stays with `user-advocate`.)

## Individual cases — focus_cases

A preset row MAY carry `focus_cases`. Every case sets three fields:

| Field | Meaning |
|---|---|
| Question | The probe, in the persona's words. |
| Source variable | The predictive variable the probe exercises. |
| Legal outcome | What counts as a difference found AND none found — both legal. |

A case without a source variable is decorative and REJECTED. The expected
outcome is registered BEFORE the run (preregistration; post-hoc
"as expected" claims are not findings).

## Honesty rules

- A variable value NOT derivable from the preset and the brief is marked
  as an assumption in the report, every time it is used.
- Every report carries the marker "simulation, not research".
- "No differences found between profiles" is a VALID outcome.
- Percentages and statistics are BANNED: N profiles over one model produce
  correlated errors, not a sample. Consensus of profiles is a property of
  the simulation, not of a market.
- Product verdicts («users want X») from simulation are banned without real
  research (n >= 5); findings enter the tracker as hypotheses only.

## Assembling a panel (for orchestrators)

1. Read the charter: product domain (matrix row), audience, charter persona.
2. Compose AT MOST 3 presets: the Layperson leg is mandatory in every
   composition; add 1 domain leg (preset + overlay from the matrix row);
   target balance = 1 domain + 2 outside.
3. A charter persona is added per rule 2's budget, never a replacement for
   the Layperson leg.
4. Excluding non-professionals (internal or security tooling) requires an
   explicit charter line naming the exclusion and the reason.
5. Weight the run: Layperson leg — first-run and onboarding; domain leg —
   expert flows.
6. Dispatch `user-advocate` per panel member: the brief names profile +
   overlay, the mandatory cases, and that member's focus_cases.

## Anti-patterns

- A preset per demographic or job title — those are overlays.
- Panels above 3, or a panel without the Layperson leg.
- Filling matrix slots without a charter — lazy expansion is the design.
- Value questions in the product case; statistics in the report.
- Reusing one persona for every run because "it worked last time" — pick
  from the matrix row for THIS product, each run.
---
name: design-direction
description: (GCW Frontend) Choose and justify a per-brief art direction before any token is picked — mandatory Design Read line, variance/motion/density dials, named archetype anchors, industry reasoning profiles, and anti-default discipline.

user-invocable: false
---

# design-direction

Used by `GCW: UI/UX Designer` (mode `direct`) to make the direction
**choice** layer: what this surface should feel like and why, decided
before any token value exists. The chosen direction is then written up in
the `design-blueprint` format. Findings and specs only — never UI code.

Distilled from Leonxlnx/taste-skill (MIT, © 2026 Leonxlnx), the
ui-ux-pro-max-skill reasoning catalogs (MIT, © 2024 Next Level Builder),
getdesign.md archetypes via VoltAgent/awesome-claude-design (MIT);
concept tournament from pbakaus/impeccable (Apache-2.0, © Paul Bakaus);
subject-matter grounding + typographic tells from the Anthropic
frontend-design skill (Apache-2.0). Licenses:
`docs/en/third-party-credits.md`.

## When to apply

- A new brief needs an art direction (greenfield or re-brief).
- A direction was rejected or called generic and needs a reasoned re-pick.
- Review needs to reconstruct why a direction was chosen (dials, anchors).

## Step 1 — Design Read (mandatory preamble)

No style choice happens before one explicit line:

```text
Reading this as: <product kind> for <audience>, with a <vibe> language,
leaning toward <design system or aesthetic family>.
```

Signals to read: page/product kind, vibe words in the brief, references
the stakeholder named, audience, existing brand assets, and **quiet
constraints** — accessibility-first, regulated industry, children as
users. Quiet constraints **override aesthetics**: a regulated product
reads as trust-first whatever the mood board says.

If the brief is ambiguous about **feel and direction**, commit to a
reading. A whole brief that is vague (no references, no palette
expectation, no «done» criterion) goes through the `design-interview`
intake batch first — project policy, 2026-09-30, supersedes the former
one-question cap for design intake; the batch, not a single probe,
feeds this reading. Never a question dump, never choosing blind.

Run the **subject-matter pre-pass** before touching aesthetics: read
what the product actually does — industry, materials, vernacular — and
mine that world for typefaces and metaphors before the design-system
shelf (Anthropic frontend-design skill).

## Step 2 — Set the three dials

Every direction carries three declared dials. Silent dials are a defect:
each value gets a one-line justification traceable to the Design Read.

| Dial | 1 pole | 10 pole | Baseline |
|---|---|---|---|
| `DESIGN_VARIANCE` | strict symmetry | controlled chaos | 8 |
| `MOTION_INTENSITY` | fully static | cinematic | 6 |
| `VISUAL_DENSITY` | gallery whitespace | cockpit density | 4 |

Signal → dial adjustments:

- Trust-first / public-sector / regulated → 3/2/4 (calm beats character).
- Redesign-overhaul of a conservative product → variance +2, motion +2,
  density matches the current site.
- Data-heavy surface (monitoring, tables) → density +2, variance −2.
- Kids / creative / delight-first → motion +2 (see `motion-choreography`
  for the Jhey lens).

Rules are gated by dials, not applied blindly: a rule that fires at
variance 8 (asymmetric split hero) is wrong at variance 3.

## Step 3 — Anchor on the archetype shelf

Quote archetypes **by name** as reasoning anchors; never clone one 1:1.
The shelf must cover the spectrum — if you cannot name the pole you are
moving away from, you have not chosen a direction.

| Anchor | Ergonomics in one phrase | Best for | Reference |
|---|---|---|---|
| Linear | dark, precise, keyboard-first | dev-tool SaaS | getdesign.md/linear.app/design-md |
| Vercel | monochrome + one accent, zero noise | developer-facing surfaces | getdesign.md/vercel/design-md |
| Stripe | meaningful gradients, premium light | payments, marketing | getdesign.md/stripe/design-md |
| Ollama | terminal-first monochrome | CLI-adjacent products | getdesign.md/ollama/design-md |
| Sentry | dark data-dense, tabular calm | monitoring, dashboards | getdesign.md/sentry/design-md |
| Notion | warm light, reading-first | docs-heavy products | getdesign.md/notion/design-md |
| The Verge | editorial type as identity | content, media | getdesign.md/theverge/design-md |
| Airbnb | consumer-human, photography-led | non-engineer audiences | getdesign.md/airbnb/design-md |
| IBM Carbon | enterprise formality as a system | regulated enterprise | getdesign.md/ibm/design-md |

Anchors are citations, not templates: extract the ergonomics (rhythm,
density, restraint), never the brand's palette or logo geometry.

## Named pattern vocabulary

Direction docs speak in named patterns, not ad-hoc descriptions — a
shared language the receiver can look up:

- **Asymmetric Split Hero** — weighted two-column opening (60/40), not
  the centered default.
- **Kinetic Marquee** — one moving band per page, counter-gated.
- **Sticky-Stack** — sections dock and overlay on scroll;
  density-tolerant, motion-gated.
- **Bento Grid** — mixed-cell grid for feature landscapes; needs real
  hierarchy inside cells or it collapses into the identical-card kit.

A layout proposal names its patterns. A proposal that cannot name its
pattern is usually the default wearing a costume.

## Industry reasoning profiles

Schema per profile — Severity (how hard the profile's constraints bind),
Pattern (section order + CTA placement), Style lean (with cost/risk
annotation), Color mood, Typography mood, Key effects, Anti-patterns.
A profile is a starting point the Design Read overrides.

| Profile | Severity | Pattern | Style lean | Color / type mood | Key effects | Anti-patterns |
|---|---|---|---|---|---|---|
| Dev-tool SaaS | High | app shell, keyboard-first nav, changelog | Linear-lean dark (dark: a11y risk low) | mono-adjacent, one accent | focus + speed | marketing gradients in-app |
| API / infra product | High | hero → quickstart → reference | trust graphite | restrained sans, code-first | trust + speed-to-code | whimsy, decorative motion |
| Docs-heavy product | Med | reading column + TOC rail | Notion-lean warm light | serif or humanist sans body | reading endurance + orientation | dark-only docs, dashboard chrome |
| Monitoring dashboard | High | dense tables + status rails | Sentry-lean dark (data-dense: cost high) | tabular numerals, muted states | scan speed + status legibility | hero sections, motion on refresh |
| CLI-adjacent product | Med | terminal framing, terse copy | Ollama-lean mono | monochrome + signal accent | craft credibility + terseness | rounded consumer-blob look |
| Marketing landing | Med | hero → proof → features → CTA | Stripe-lean premium (illustration budget: cost high) | one signature gradient max | conviction + memorability | three equal feature cards, mesh hero |
| Pre-launch page | Med | single message + waitlist | minimal, motion-forward | single accent | single message + signup | feature dump before a product |
| Consumer app | Med | photo-led, large targets | Airbnb-lean human | warm neutrals | approachability + delight | engineer density, jargon |
| Internal tool / admin | Med | dense forms, speed over polish | gray, boring on purpose | system type defaults | throughput + error reduction | branding exercise, delight motion |
| Editorial / content | Med | type-driven hierarchy | Verge-lean editorial (type licensing: cost med) | strong headline scale | hierarchy + reading rhythm | identical-card grids |
| Enterprise B2B | High | formal grid, official package | Carbon-lean system | corporate sans, strict scale | trust + governance | hand-imitated formal systems |
| AI / LLM product | High | demo-forward, chat-first | differentiate from AI defaults | any but AI-purple | differentiation + demo clarity | purple gradients, glowing orbs |

Conditional overrides: `if-data-heavy` → density up, motion down;
`if-trust-critical` → variance down, muted palette; `if-pre-launch` →
waitlist pattern over feature grid. Dials (Step 2) always win over the
profile default.

## Anti-default discipline

- The concrete blacklist of banned patterns and palettes lives in one
  place: `ui-visual-review` §Anti-slop blacklist. Cite it; never fork it.
- **Rotation**: do not ship the same aesthetic family twice in a row —
  two consecutive warm-craft or two consecutive dark-mono directions for
  different products is your tell, not a style.
- **Honesty — system vs aesthetic**: an enterprise brief with an official
  design system (Fluent, Carbon) means the official package, not a
  hand-written imitation; importing a system's tokens and overriding 90%
  of them is a lie. A pure aesthetic (brutalism, bento) is honestly
  labeled inspiration — no official package exists. One system per
  project.
- **Every ban has an override path.** Rules are contextual, never
  auto-firing: the display-serif ban lifts when the brand book names a
  serif, or when the reading is editorial/luxury **and** the choice is
  articulated for this specific brand. An override without a stated
  reason is just the ban ignored.

## Concept tournament (before committing)

For undecided-feel greenfield/re-brief work: derive **5–7 materially
different** directions (different skeletons, not one direction in five
colorways), score each on exactly **two named axes** — default
*audience identification* + *product clarity*, never four — and let each
declined challenger donate **one rule** it mastered to the winner (mined,
not discarded; from pbakaus/impeccable, Apache-2.0). The direction doc
records winner, axes, donated rules.

## Typographic tells (warnings, not bans)

From the Anthropic frontend-design skill — tells, not bans (the
blacklist owns bans): **single-word accent highlights** (recoloring one
headline word as premade emphasis; copy or weight usually carries it
better) and **all-caps labels** (caps + tracking as a premium default
erase word-shape; the eyebrow budget below gates survival). Without
brief-level articulation, either is a review finding.

## Atmosphere before tokens

In the direction doc, the atmosphere narrative (mood, density, energy —
what it should feel like) precedes every value. Tokens express an
already-stated atmosphere; they never argue for it. `design-blueprint`
reserves section 3 for exactly this.

## Mechanical counters and consistency locks

The counters (canonical here; verified at review by `ui-visual-review`):

- eyebrow labels ≤ ceil(section count / 3) — count uppercase tracking.
- marquee / kinetic ticker ≤ 1 per page.
- zig-zag (alternating) sections ≤ 2 in a row.
- hero ≤ 4 text elements; headline ≤ 2 lines; subtext ≤ 20 words.
- nav bar one line, ≤ 80px tall.

Consistency locks: **Page Theme Lock** (one theme per page), **Color
Consistency Lock** (one accent system), **Shape Consistency Lock** (one
radius family). A lock is released only by a recorded per-brief decision.

## Procedure

1. Emit the Design Read line; note quiet constraints and the one
   clarifying question if the brief was ambiguous. Run the
   subject-matter pre-pass — what the product does, before how it looks.
2. Set and justify the three dials against the reading.
3. Name 1–2 archetype anchors and what is taken from each.
4. Pick the industry profile; apply conditional overrides; note deltas.
5. Run anti-default discipline: blacklist check, rotation check, honesty
   check.
6. Undecided feel only → run the concept tournament (section below).
7. Write the atmosphere narrative (before any token).
8. Declare counters and locks the direction will live within; check the
   typographic tells were either avoided or articulated.

## Output

Design Read line + justified dials + named anchors + chosen profile +
atmosphere narrative + counter/lock commitments (+ tournament record
when run) — the input to `design-blueprint`.

## Worked example (minimal)

Brief: uptime monitoring for on-call engineers, terminal habits.

- Reading: a monitoring dashboard for on-call engineers, with a calm
  telemetry language, leaning toward the Sentry archetype.
- Dials: variance 4 (trust-first), motion 2 (dashboard), density 8
  (data-heavy) — each justified by the reading, not by taste.
- Anchors: Sentry (tabular calm, muted status colors) + Ollama
  (terminal restraint); palette and logo geometry not taken.
- Profile: monitoring dashboard; the AI-product anti-patterns apply
  doubly — no purple gradients near a status page.
- Counters: no marketing hero at all, so the hero budget is trivially
  met; Page Theme Lock = dark, one accent family.

## Anti-patterns

- Picking a palette before reading the brief — tokens argue, they do not
  decide.
- Silent dials, or dial values with no trace to the reading.
- Cloning an anchor's palette and calling the result original.
- Reusing your last direction's family because it shipped well.
- Copying the blacklist into other documents — it has one home.

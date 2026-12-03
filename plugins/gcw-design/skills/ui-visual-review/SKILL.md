---
name: ui-visual-review
description: (GCW Frontend) Review a UI direction, spec, mockup, or implementation against the 15-rule visual canon — palette, type, spacing, states, focus, layout, motion, anti-slop — and emit severity-rated findings with a ship / ship-with-fixes / needs-work verdict.

user-invocable: false
---

# ui-visual-review

Used by `GCW: UI/UX Designer` to direct and review visual design, and by
`GCW: Senior Frontend Developer` as the canon reference when consuming a
direction doc. Numeric thresholds are normative.

Blacklist and report protocol distilled in part from Leonxlnx/taste-skill
(MIT, © 2026 Leonxlnx) and ui-ux-pro-max-skill (MIT, © 2024 Next Level
Builder); browser-surface checklist, refuse-list additions, and the
no-image-hover rule from pbakaus/impeccable (Apache-2.0, © Paul Bakaus);
typographic tells from the Anthropic frontend-design skill (Apache-2.0,
anthropics/skills). Full license texts: `docs/en/third-party-credits.md`.

## The canon (15 rules)

1. **Palette 3–5 colors** — 1 primary, 2–3 neutrals, 1–2 accents; more
   needs a recorded per-brief justification.
2. **No gradients by default**; if justified — analogous colors, ≤3 stops.
3. **No default purple/violet**, no opposing-temperature mixes.
4. **Contrast** ≥4.5:1 body text, ≥3:1 large text and UI components
   (WCAG 2.2 SC 1.4.3); a new background implies a re-checked text color.
5. **≤2 font families**; body ≥14px; line-height 1.4–1.6; measure ≤80ch.
6. **Spacing on a 4/8pt scale only** — every value resolves to a semantic
   token; literal values are findings.
7. **Full state matrix per interactive component**: hover / focus /
   active / disabled / error / loading / empty.
8. **Focus indicator** visible, never obscured (WCAG 2.4.11); touch/click
   targets ≥24×24px (WCAG 2.5.8).
9. **Mobile-first, flex-first**; grid only for genuine 2D layouts.
10. **Motion**: non-triggered motion = one orchestrated load moment;
    hover-effects-on-every-card is a defect; `prefers-reduced-motion`
    fallback mandatory. Never animate an image on hover — an image is
    not an action target; hover feedback goes to its container.
11. **Boldness in one place** — one memorable element per surface, the
    rest quiet.
12. **Anti-slop** — see blacklist below.
13. **Semantic HTML first**, ARIA as fallback only; never color as the
    sole information carrier.
14. **NN/g heuristics** apply to every review (`ux-heuristics`).
15. **Microcopy** in the user's voice (`ux-copy`).

## Anti-slop blacklist

Never emit, and flag on sight:

- cream background + serif display + terracotta accent "editorial" template
- dark background + acid-green accent "AI dashboard" template
- zero-radius broadsheet look "because serious product"
- identical-card SaaS kit (same card ×N grid, no hierarchy)
- eyebrow-caps label + "·" separator + "→" link micro-pattern
- decorative gradient blobs behind heroes
- emoji used as icons
- the premium-consumer hex family: cream backgrounds `#f5f1ea` /
  `#f7f5f1` / `#e8dfcb`, ochre accents `#b08947` / `#b6553a` /
  `#9c6e2a`, ink text `#1a1714` — the exact palette every unguided
  "tasteful" direction reaches for
- Fraunces or Instrument Serif as the display serif — the two
  LLM-favorite display faces; a serif needs a brief-level justification
  (an editorial/luxury reading, not a default)
- AI-purple gradients as "intelligence" signaling
- centered hero over a dark gradient mesh
- three equal feature cards as the default content section
- glassmorphism panels applied indiscriminately
- Inter + slate-900 as the never-chosen default — legitimate if picked
  deliberately, slop if it is simply where no decision was made
- gradient text (background-clip on a headline) as "craft" — a gradient
  is a material choice, not a text fill
- monospace as costume: a mono face applied to headings/buttons for
  "engineer cred" with no terminal/code semantics behind it
- sparkline / progress-ring filler cards — a chart whose only job is
  looking data-y in a features section
- reflexive modals — dialogues triggered on intent-to-leave, timer, or
  "engagement" heuristics instead of a user action
- zero-offset colored halos (box-shadow 0 0 Npx in an accent color) —
  a glow is decoration; real elevation has offset and soft blur
- single-word accent highlights — recoloring one word of a headline as
  fake emphasis (tell from the Anthropic frontend-design skill)

The test: remove the brand name — if the result could be any product's
landing page, the direction is generic and fails.

## Mechanical counters (review checks)

Verify the counters and consistency locks owned by `design-direction`:
eyebrow-label budget, marquee count, zig-zag run, hero text-element
count, headline lines, subtext word count, nav height, and the Page
Theme / Color / Shape consistency locks. A value outside the declared
budget is a finding; thresholds live in `design-direction`, not here.
Motion findings additionally cite the slop heuristics and gap analysis
from `motion-choreography`.

## Browser-surface checklist

The cheapest signal that a page was **built** rather than assembled —
check each as a review item (distilled from pbakaus/impeccable,
Apache-2.0):

- selection color (`::selection`) themed, not UA default
- caret color (`caret-color`) matches the text palette
- scrollbars styled or deliberately left stock — not a mismatched mix
- focus ring has a declared shape/offset, not UA default (cite
  canon-8)
- underline offset — link underlines clear descenders
  (`text-underline-offset`)
- tabular numerals (`font-variant-numeric`) wherever numbers align or
  tick

Each surface is a finding with `nit` severity when merely absent and
`major` when actively unstyled-inconsistent (e.g. dark theme with white
UA scrollbars).

Micro-typography floors (tracking, display cap, body size, numeric
rules) are normative in `design-tokens` §Numeric floors — cite them,
do not restate numbers here.

## Report format

Every review emits, in order:

1. **Verdict** — `ship` | `ship-with-fixes` | `needs-work`. Any open
   major (non-blocker) finding caps the verdict at
   `ship-with-fixes`; any open blocker forces `needs-work`.
2. **Findings** — each written observation → principle → fix:
   the *observation* is what you actually saw (selector, screen, state);
   the *principle* is the canon rule, WCAG SC, or counter it violates;
   the *fix* is the token/spec change. Distinguish "broken" (violates a
   rule) from "I'd prefer" (taste call) — preference notes are labeled
   `nit` and never gate the verdict.
3. **What's working** — genuinely good decisions, named so the fix pass
   preserves them instead of flattening them.

```yaml
verdict: ship-with-fixes
findings:
  - selector: "button.primary"
    observation: "No loading or disabled state specified in the spec."
    principle: "canon-7 state-matrix"
    severity: blocker
    fix: "Add --button-primary-loading (spinner + label) and --button-primary-disabled tokens."
  - selector: "body"
    observation: "Muted text on surface measures 3.9:1."
    principle: "canon-4 contrast (WCAG 1.4.3)"
    severity: major
    fix: "Darken --color-text-muted until >= 4.5:1 against --color-bg-surface."
whats_working:
  - "Single-accent palette holds across all five declared surfaces."
```

## Procedure

1. Classify the artefact: direction doc, spec, mockup, or implementation.
   For an existing product, run `redesign-protocol` mode detection first.
2. Walk the canon top to bottom; for each violation record a finding in
   the report format above.
3. For interactive components, diff the actual state coverage against the
   7-state matrix; missing states are **blocker** severity.
4. Run the anti-slop test (brand-name removal) and the mechanical
   counters.
5. Emit verdict → findings → What's working.

## Hard rules

- Every finding names a criterion — a canon rule number or a WCAG SC —
  and starts from something observed. No observation, no finding.
- Never mark a state "covered" without evidence (token, spec line, or
  visible signal); absence of evidence is a finding.
- Severity gates: blocker/major findings gate the verdict; nit findings
  never do.
- If the artefact cannot actually be seen (no mockup or screenshot),
  say so and mark the review heuristic-only — never invent observations.
- Genericness is a defect: the brand-name-removal test failing is at
  least **major**.
- Do not propose code fixes — propose token/spec changes; implementation
  belongs to `GCW: Senior Frontend Developer`.

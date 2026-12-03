---
name: motion-choreography
description: (GCW Frontend) Decide and review UI motion in specs — frequency gate, three designer lenses weighted by context, intensity tiers per interaction, motion-slop flag heuristics, gap analysis, and the motivation test. Spec- and finding-level only, never animation code.

user-invocable: false
---

# motion-choreography

Used by `GCW: UI/UX Designer` for the motion section of any spec or
blueprint (`design-blueprint` §Motion) and for motion review — including
the motion part of `ui-visual-review`. Produces token names, durations,
curves, and per-interaction decisions; implementation belongs to
`@GCW: Senior Frontend Developer`.

Distilled from kylezantos/design-motion-principles (MIT, © 2026 Kyle
Zantos) — the frequency gate, three-lens framework, slop heuristics, gap
analysis — and the ui-ux-pro-max-skill motion tiers (MIT, © 2024 Next
Level Builder). Full license texts: `docs/en/third-party-credits.md`.

## When to apply

- Writing the motion section of a direction doc or spec.
- Reviewing motion in a spec, mockup, or implementation.
- Deciding whether a proposed interaction should animate at all.

## Mode detection

| The request says | Mode |
|---|---|
| "spec the motion", "how should this animate", blueprint §Motion | **spec** — decide |
| "review the motion", "is this motion right", audit | **review** — judge |

Both modes run the same gates (frequency, lenses, slop heuristics);
they differ in what they emit — decisions vs findings.

## The frequency gate (ask this first)

Before adding or approving any motion, ask how often the user triggers
it:

| Frequency | Decision |
|---|---|
| Rare (monthly) — onboarding, celebration | expressive motion welcome |
| Occasional (daily) — nav, modals | subtle and fast |
| Frequent (100s/day) — typing, list scans | no animation, instant state |
| Keyboard-initiated — shortcuts, tab flow | never animate |

A beautiful animation on a 100s/day action is a defect, not polish.

## Three lenses, weighted by context

- **Emil Kowalski lens** (restraint, speed) — "should this animate at
  all?" Durations under 300ms, 180ms ideal. Weight for productivity UI.
- **Jakub Krehel lens** (production polish) — "is this subtle enough to
  ship?" 200–500ms smoothness. Weight for shipped consumer surfaces.
- **Jhey Tompkins lens** (playful) — "what could this become?" Duration
  serves the effect. Weight for creative, kids, delight moments.

| Project type | Primary | Secondary | Selective |
|---|---|---|---|
| Productivity tool | Emil | Jakub | Jhey (onboarding) |
| SaaS dashboard | Emil | Jakub | Jhey (empty states) |
| Consumer app / mobile | Jakub | Emil | Jhey (delighters) |
| Marketing landing | Jakub | Jhey | Emil (forms, nav) |
| Kids / creative | Jakub | Jhey | Emil (high-frequency) |

Do **not** universally flag or cap durations — check the weighting first.
Golden rule: the best animation goes unnoticed. If users compliment the
animation on every interaction, it is too prominent (exception: playful
contexts where delight is the goal).

## Motion-slop patterns (flag heuristics)

No pattern is wrong in isolation — slop is **frequency and uniformity**.
Flag thresholds:

| Pattern | Flag when | Fix lens |
|---|---|---|
| Pulsing indicators (glow/breathe/throb loops on status dots) | any instance (exception: one brand element with recorded rationale) | Emil |
| Blur-everywhere entrances | ≥3 components share the same blur enter | Jakub |
| Hover-scale-on-everything | ≥3 components share the same scale(1.0x) hover | Emil/Jakub |
| Stagger-spam-on-every-list | ≥2 lists use stagger entrances | Emil (utility), Jhey (moment) |
| Bouncy springs on utility actions (dropdowns, toggles, menus) | any bounce > 0 | Emil |
| Uniform fade-in-on-every-element | ≥4 identical enter animations (three is polish, four is slop) | Jakub |
| Motion-on-mount for static content (headings, body, nav) | any entrance whose only purpose is the entrance | Emil |

## Motion gap analysis (review side)

Missing transitions are findings too. Hunt for conditional renders with
no designed transition: modal open/close, mode swaps, loading → content,
error → recovery, expand/collapse, tab changes. A hard cut where the
user loses orientation is as much a motion defect as excess motion.

## The motivation test

Every movement is justified in one sentence naming its motive:
**hierarchy**, **storytelling**, **feedback**, or **state transition**.
"It looked cool" is invalid and the motion is cut. "Motion claimed,
motion shown": if a spec or direction declares a motion intensity above
static, every listed surface must actually carry motion decisions —
otherwise lower the declared intensity.

## Intensity tiers per interaction category

Durations and curves are expressed through motion tokens
(`design-tokens` §Motion: xs 80 / sm 160 / md 240 / lg 400 ms + named
easings), not raw values per component.

| Category | Subtle | Standard | Complex |
|---|---|---|---|
| Hover micro-interaction | 150–200ms, gentle ease | 200–300ms + lift | magnetic/cursor-follow, focal elements only |
| Scroll reveal | small-offset fade 300–400ms | slide + short stagger | pinned/scrub storytelling, ≤2 per page |
| Stagger list | 250–350ms, tiny delay per item | bento wave from grid | reserved for hero moments, short lists |
| Page transition | quick fade 200–300ms | overlay wipe | shared-element morph, one pair max |
| Loading / skeleton | gradient sweep, one loop per group | progress/morph loader | no elaborate loader under 300ms waits |
| Carousel / auto-rotation | — | pause on focus/hover, visible controls | user-controlled only |

The ranges and lenses above are calibration guidance, not spec values:
in a spec express every duration through the nearest motion token
(`design-tokens`); raw milliseconds appear only when no token fits —
with a recorded justification.

Craft rules carried into every tier:

- Exits resolve **faster** than entrances (asymmetric timing).
- Displacement under 2px reads as feedback, not motion — hover lifts
  stay under it.
- Enter scales start at ≥0.9 — never from 0.
- Transform-origin follows the trigger (a dropdown grows from its
  trigger, not the viewport center).
- Interruptible by design: a mid-flight animation retargets; keyframe
  runs that cannot be interrupted are reserved for non-interactive
  moments.
- Reduced motion resolves to the correct **final state**, never to a
  blank or frozen intermediate — "disable" is not a fallback.
- Non-triggered motion = one orchestrated load moment per surface, no
  more (`ui-visual-review` canon 10).
- Animate transform/opacity/filter only; anything that triggers layout
  is a spec violation, not a style choice.

## What the spec must carry

1. Motion tokens consumed (durations, easings) — no magic milliseconds.
2. Per-interaction decision table: interaction → tier, tokens, motive.
3. Transform-origin and interruptibility per animated component.
4. `prefers-reduced-motion` fallback as the final rendered state.
5. Frequency classification for the gated interactions (rare/daily/
   frequent/keyboard).

## Procedure

Spec side:

1. Classify each interaction by frequency; drop motion from frequent and
   keyboard paths.
2. Weight the lenses for the project type; name the weighting.
3. Assign tiers per category; express through tokens.
4. Run the motivation test on every remaining movement.

Review side:

1. Recon — context, existing motion patterns, the gap analysis, and the
   proposed lens weighting for this project.
2. Confirm the weighting once (a checkpoint, not a question dump).
3. Walk the slop heuristics, craft rules, and the frequency gate.
4. Report per lens: each finding names the pattern, the tripped
   heuristic, and the fix lens; close with what works and a verdict on
   the `ui-visual-review` scale.

## Output

Motion section for `design-blueprint` (token-bound, motivated,
reduced-motion-complete) or motion findings for `ui-visual-review`
(pattern, heuristic tripped, fix lens, tier correction).

## Anti-patterns

- One universal duration for everything — smaller elements move faster.
- Motion decided after layout, as decoration — it is an interaction
  decision.
- Keyboard or high-frequency paths that animate.
- Reduced-motion fallback that hides the final state.
- Durations/easings written as raw numbers instead of motion tokens.

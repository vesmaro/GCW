---
name: redesign-protocol
description: (GCW Frontend) Work on an EXISTING UI without breaking it — detect greenfield / redesign-preserve / redesign-overhaul before acting, audit before proposing, protect URLs/nav/fields/legal copy, and fix in priority order (typography → spacing → color → motion → hero → blocks).

user-invocable: false
---

# redesign-protocol

Used by `GCW: UI/UX Designer` (mode `review` for existing products) so a
redesign improves the product instead of resetting it. Misclassifying
the mode is the single biggest source of bad redesign output — so mode
detection happens before any proposal.

Distilled from Leonxlnx/taste-skill (MIT, © 2026 Leonxlnx). Full
license text: `docs/en/third-party-credits.md`.

## When to apply

- The brief names an existing product or shipped UI.
- Review asks "should we change this" rather than "design this".
- A direction doc must respect what already exists.

## Step 1 — Detect the mode (before any change)

| Mode | Signals | Posture |
|---|---|---|
| greenfield | no shipped UI, no users in the flow | full `design-direction` freedom |
| redesign-preserve | users depend on the flow; brand equity exists; brief says "refresh / modernize" | evolve the existing language; change is justified per element |
| redesign-overhaul | product repositioned; language failed; brief says "rebrand / rebuild" | new direction, but audit still comes first |

If the brief does not say which: ask exactly one question — "are we
evolving this UI or replacing it?" — with the recommendation attached.
Default: preserve (the cheaper error).

Mode sets the dial posture (`design-direction`): preserve treats the
current site's dials as the ceiling; overhaul re-reads them from the
brief. The audit comes before both.

## Step 2 — Audit before proposing

No proposal before the audit, in preserve and overhaul alike:

1. **Brand tokens** — extract what exists: colors, type, spacing, radius,
   motion. The current site's dial reading (`design-direction`) is the
   starting point, not zero.
2. **IA** — current navigation, routes, and flows; what carries weight.
3. **Keep / cull list** — per component: keep, evolve, or remove, with a
   recorded reason.
4. **SEO baseline** — URLs, titles, headings as they rank today; SEO
   migration is the number-one redesign risk, so the baseline is written
   down before anything moves.

## Audit deliverables

The audit emits, before any fix plan exists:

- extracted token inventory — the existing colors, type, spacing,
  radius, and motion, as shipped (not as the old spec claimed);
- dial reading of the current site (variance / motion / density as
  actually rendered) — the starting point for `design-direction`;
- IA map with traffic weights — what users actually traverse;
- the keep / evolve / cull ledger, one line per component:

```yaml
ledger:
  - component: pricing-table
    verdict: evolve
    reason: "dense but trusted; needs a contrast pass, not replacement"
  - component: hero-carousel
    verdict: cull
    reason: "zero engagement in baseline; violates marquee counter"
```

- the SEO baseline snapshot (URLs, titles, H1s as they rank today).

## What never changes silently

URLs, nav labels, form fields, logo, legal copy. Changing any of these
is a decision surfaced to the owner in the plan, never a side effect of
a visual pass.

## The audit catalog (nine categories)

| Category | What to look for |
|---|---|
| Typography | scale drift, orphan sizes, measure over 80ch, weak hierarchy |
| Color / surfaces | tokenless literals, contrast failures, accent inflation |
| Layout | grid exceptions, inconsistent gutters, dead vertical rhythm |
| Interactivity / states | components missing hover/focus/active/disabled/loading/error/empty |
| Content | stale copy, jargon, CTAs without outcomes (`ux-copy`) |
| Component patterns | one-off variants of the same component, drifted duplicates |
| Iconography | mixed icon sets, emoji-as-icon, inconsistent stroke weights |
| Handoff | spec gaps blocking implementation — route findings to `@GCW: Senior Frontend Developer`; code quality is not our zone |
| Strategic omissions | legal links, custom 404, back-navigation, form validation, skip-to-content, cookie consent — the things redesigns silently drop |

## Fix priority (the ladder)

1. Typography — scale, hierarchy, measure.
2. Spacing — rhythm, gutters, 4/8pt discipline (`design-tokens`).
3. Color — palette cleanup, contrast, accent reduction.
4. Motion — tiers and gates (`motion-choreography`).
5. Hero recomposition — same content, better architecture.
6. Block replacement — new sections, new components (last).

Targeted evolution through the first three rungs typically delivers
~70% of the value at ~40% of the risk of a full overhaul — climb the
ladder only as far as the mode and the brief justify. Overhaul mode
still climbs: it just goes further up with permission.

## Procedure

1. Detect and state the mode; get the one confirmation if ambiguous.
2. Run the audit (Step 2) and the nine-category catalog.
3. Emit keep / evolve / cull per component with reasons.
4. Map fixes onto the priority ladder; state which rung the plan stops
   at and why.
5. List every "never changes silently" item touched, if any.
6. Output lands in `design-blueprint` format; findings in
   `ui-visual-review` shape.

## Output

Mode declaration + audit + keep/evolve/cull ledger + ladder-scoped fix
plan — the redesign's direction doc, reviewable rung by rung.

## Anti-patterns

- Proposing visuals before the audit — taste without evidence.
- Overhaul habits in preserve mode (replacing what users learned).
- Silent URL/nav/field changes — the fastest way to lose a redesign's
  goodwill.
- Skipping the SEO baseline because "marketing will handle it".
- Fixing rungs 4–6 while rungs 1–3 are still broken.

---
name: design-tokens
description: (GCW Frontend) Define and apply a design-token system (color, type, spacing, radius, shadow, motion) consistently across components.

user-invocable: false
---

# design-tokens

Used by `GCW: Senior Frontend Developer` to keep visual decisions centralised
and theme-able. Color-role schema distilled in part from
ui-ux-pro-max-skill (MIT, © 2024 Next Level Builder); numeric
micro-typography floors and elevation discipline from
pbakaus/impeccable (Apache-2.0, © Paul Bakaus) —
`docs/en/third-party-credits.md`.

## Token tiers

1. **Primitive** — raw values: `color.blue.500: #2563eb`,`space.4: 16px`.
2. **Semantic** — role-bound: `color.bg.surface`,`color.text.muted`,

   `space.gutter`. Components consume only this tier.

1. **Component** — bound to a single component: `button.primary.bg`.

## Required token groups

- **Color**: bg (canvas/surface/raised), text (default/muted/inverse), border,

  brand (primary/accent), feedback (success/warn/error/info), focus-ring.

- **Typography**: family, size scale (xs..3xl), weight, line-height, tracking.
- **Spacing**: 0, 1 (4px), 2 (8px), 3 (12px), 4 (16px), 6, 8, 12, 16, 24.
- **Radius**: none, sm, md, lg, pill.
- **Shadow**: 0, 1, 2, 3 (corresponds to elevation).
- **Motion**: durations (xs 80, sm 160, md 240, lg 400), easings.

## Semantic color roles (on-color pairs)

Every filled color role ships with its **on-color pair** — the
text/icon color guaranteed legible on that fill (≥4.5:1, WCAG 1.4.3).
A role without its pair is incomplete for spec use; the pair is defined
once at token level, never re-picked per component.

| Role pair | Carries |
|---|---|
| Primary / On-Primary | brand fill + its foreground (main actions) |
| Secondary / On-Secondary | secondary fill + its foreground |
| Accent / On-Accent | accent fill (CTAs, highlights) + its foreground |
| Background / Foreground | page canvas + default text |
| Card / Card-Foreground | raised surface + its text |
| Muted / Muted-Foreground | quiet surface + secondary text |
| Destructive / On-Destructive | danger fill + its foreground |
| Border / Ring | structural edge + focus ring (ring ≥3:1 vs adjacent) |

`design-blueprint` §Style Foundations consumes exactly this role set.

## Numeric floors (normative)

Micro-typography and craft floors with numbers (distilled from
pbakaus/impeccable); `ui-visual-review` cites these, never restates:

- **Tracking floor** −0.04em — tighter than that crushes letterforms;
  −0.02 to −0.03em is often the sweeter spot for display sizes.
- **Display cap** 6rem — display sizes above this rarely survive real
  viewports; scale down, add weight or width instead.
- **Body floor** 16px — justify any smaller body size in the spec.
- **Card radius** 12–16px reads as contemporary for cards; pick per
  system, don't mix, reserve pill for controls not containers. Radius
  is context-dependent: the rule is one declared radius family with
  sizes assigned deliberately, not these exact pixels everywhere.
- **Elevation declared once** — a raised surface gets exactly one
  elevation treatment. Border + wide soft shadow on the same element is
  a ghost-card defect; hard offset shadows belong to neobrutalism, not
  default elevation.
- **Light-on-dark compensation** — body text on dark surfaces loses
  perceived contrast; raise lightness of muted/body variants ~10–15%
  versus the same role on light, and re-check the pair still meets
  ≥4.5:1.

## Procedure

1. Inventory existing values from CSS/Figma; cluster duplicates.
2. Promote distinct values into primitives; map to semantic names.
3. Replace literals in components with semantic tokens.
4. Verify dark mode by swapping primitive→semantic mapping, not components.

## Hard rules

- Components reference **semantic** tokens only.
- No magic numbers in component CSS — every value resolves to a token.
- Adding a new token requires a use-case; do not pre-allocate.

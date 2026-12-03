---
name: responsive-review
description: (GCW Frontend) Review a UI for responsive behaviour across breakpoints, input modes, and orientations.

user-invocable: false
---

# responsive-review

Used by `GCW: Senior Frontend Developer` to verify a layout works across
the device matrix the product actually targets.

## Default breakpoints

| Name | Width range (CSS px) | Typical device | | ------ | ---------------------- | ----------------- | | xs | < 360 | small phones | | sm | 360–599 | phones | | md | 600–904 | large phones / small tablets | | lg | 905–1239 | tablets / small laptops | | xl | 1240–1599 | laptops | | 2xl | ≥ 1600 | desktops |

## Review checklist

- **Layout**: no horizontal scroll at any breakpoint; tap targets ≥ 24×24

  CSS px; safe-area insets respected on notched devices.

- **Typography**: legible at smallest breakpoint without zoom; fluid scaling

  via `clamp()` where beneficial.

- **Inputs**: hover-only affordances have a tap/focus equivalent; gestures

  have an accessible alternative.

- **Density**: information density adapts (e.g. table → card list on sm).
- **Orientation**: landscape on phones does not break critical flows.
- **Reduced motion**: respect `prefers-reduced-motion`.
- **Dark mode**: respect `prefers-color-scheme`; no contrast regressions.

## Typographic stress tests

Run alongside the checklist (source: pbakaus/impeccable, Apache-2.0
via `docs/en/third-party-credits.md`); failures are findings:

- **Localization expansion** — German/Polish strings run +30–40%
  longer; no clipped labels or overlaps at `de`/`pl` locales.
- **Zoom 200%** — browser zoom to 200% reflows without loss or
  clipping (WCAG 2.2 SC 1.4.4); text stays text, no layout lock.
- **Narrow containers** — under 320px, headings and buttons wrap or
  downscale; no mid-word breaks or overflow.
- **Fallback-font shift** — with the webfont blocked, fallback metrics
  are wider; layout does not reflow destructively (reserve size with
  `size-adjust`/`@font-face` metrics or tolerant spacing).

## Procedure

1. Capture screenshots at each breakpoint (use browser device toolbar or

   Playwright).

1. Walk the checklist; record issues with breakpoint, selector, severity.
2. Propose fixes with token-aware CSS (no hard-coded pixel breakpoints

   sprinkled across components — keep breakpoints centralised).

## Hard rules

- Never approve UI tested only at desktop width.
- Never use `user-scalable=no` — kills accessibility.

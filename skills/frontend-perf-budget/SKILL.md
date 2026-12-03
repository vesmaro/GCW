---
name: frontend-perf-budget
description: (GCW Frontend) Set and enforce performance budgets (LCP/INP/CLS, JS/CSS bytes, requests) for a page or app.

user-invocable: false
---

# frontend-perf-budget

Used by `GCW: Senior Frontend Developer` to make frontend performance an
explicit constraint, not an afterthought.

## Default budgets (web app, mobile median)

| Metric | Budget | Source | | ------------------- | --------------- | --------------------- | | LCP | ≤ 2.5 s | Core Web Vitals | | INP | ≤ 200 ms | Core Web Vitals | | CLS | ≤ 0.1 | Core Web Vitals | | TTFB | ≤ 800 ms | derived | | JS (gz, route) | ≤ 170 KB | per-route ceiling | | CSS (gz, route) | ≤ 50 KB | per-route ceiling | | Image (per page) | ≤ 500 KB tot. | combined | | Requests (page) | ≤ 50 | combined |

Adjust per product (admin tools and static landing pages have very different
profiles); always record the chosen budget.

## Procedure

1. Pick page/route as the budget unit.
2. Measure baseline (Lighthouse, WebPageTest, real-user via RUM if available).
3. Set budget per metric and gate CI on it (`size-limit`,`lighthouse-ci`,

   `bundlesize`).

1. For violations, propose the cheapest fix first:
  - Code-split route + lazy-load below-the-fold.
  - Defer third-party scripts; drop unused ones.
  - Replace images with modern formats (AVIF/WebP) + correct sizes/srcset.
  - Self-host fonts with `font-display: swap`; subset glyphs.
  - Memoise expensive render paths; virtualise long lists.

## Hard rules

- Never declare "fast enough" without numbers.
- Never regress a budget silently — CI must fail.
- New dependency bigger than 10 KB gz requires a recorded justification.

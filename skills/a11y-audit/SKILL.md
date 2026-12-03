---
name: a11y-audit
description: (GCW Frontend) Audit a component or page for WCAG 2.2 AA conformance and emit actionable findings.

user-invocable: false
---

# a11y-audit

Used by `GCW: Senior Frontend Developer` to evaluate UI against WCAG 2.2 AA
and produce a short, prioritised list of fixes.

## Checklist (minimum AA)

- **Perceivable**: text contrast ≥ 4.5:1 (3:1 for large text); non-text content

  has alt text; no info conveyed by colour alone; resizable to 200% without loss.

- **Operable**: every interactive element is keyboard-reachable and has a

  visible focus indicator; no keyboard trap; target size ≥ 24×24 CSS px;
  motion can be disabled (`prefers-reduced-motion`).

- **Understandable**: form fields have labels and described errors; language

  is set on ``; consistent navigation/identification.

- **Robust**: valid HTML; ARIA used only when native semantics fall short;

  landmarks present; live regions for async updates.

## Procedure

1. Identify component/page scope.
2. Walk the checklist; for each violation record: element selector, WCAG

   criterion (e.g. 1.4.3), severity (blocker/major/minor), fix.

1. Verify automated tooling output (axe / Lighthouse / Pa11y) — keep only

   true positives; manually confirm focus order and screen-reader names.

1. Emit findings in this shape:

```yaml

findings:

  - selector: "button.primary"

    criterion: "1.4.3 Contrast (Minimum)"
    severity: blocker
    note: "Contrast 3.1:1; need 4.5:1 for body text."
    fix: "Darken --color-primary from #6aa to #267 or lighten background."

```

## Hard rules

- Never claim "passes WCAG" without naming the criteria checked.
- Never recommend ARIA where native semantics work.
- Never silence axe rules without recording the false-positive reason.

---
name: ux-heuristics
description: (GCW Frontend) Review a user flow or surface against the Nielsen Norman 10 usability heuristics — system status, error prevention, recognition over recall, and the rest — and emit severity-rated findings.

user-invocable: false
---

# ux-heuristics

Used by `GCW: UI/UX Designer` for IA and flow review (design time and
post-implementation). Complements `ui-visual-review` (visual canon) and
`a11y-audit` (WCAG conformance): heuristics cover usability of the flow,
not aesthetics and not conformance.

## The rubric

For each heuristic, ask the design-time question, then the review
question.

| # | Heuristic | Design-time question | Review question |
|---|---|---|---|
| 1 | Visibility of system status | Does every slow action declare its progress? | Where does the user wait without feedback? |
| 2 | Match system and real world | Do labels use the user's vocabulary, not the data model's? | Which terms are developer-speak leaking into UI? |
| 3 | User control and freedom | Is every destructive action reversible or guarded? | Can a user undo a delete, cancel a submit, back out of a wizard? |
| 4 | Consistency and standards | Does the same action look and behave the same everywhere? | Which components reinvent platform conventions (link style, icon meaning)? |
| 5 | Error prevention | What prevents the mistake, before any message? | Which errors could be constrained away (inputs, guards, confirmations for irreversible steps)? |
| 6 | Recognition over recall | Is context visible so users don't memorize? | What must the user remember from a previous screen to act on this one? |
| 7 | Flexibility and efficiency | Are there accelerators for frequent users that don't burden novices? | Which repeated flows lack shortcuts, defaults, or recent-items? |
| 8 | Aesthetic and minimalist design | Does every element earn its place? | Which decorations compete with content for attention? |
| 9 | Error recovery | Does every error message say what happened, why, and what next? | Which error states blame the user or dead-end? |
| 10 | Help and documentation | Is help contextual, task-focused, and searchable? | Where is the user abandoned with no path to an answer? |

## Severity mapping

- **blocker** — heuristic 1, 3, 5, or 9 failing on a money/data/irreversible
  path (silent failure, unrecoverable action, unguarded destruction).
- **major** — failure that costs time or forces memorization (2, 6, 7
  gaps), inconsistent core patterns (4), dead-end errors.
- **minor** — minimalist/help polish items (8, 10) that do not block task
  completion.

## Procedure

1. Fix the flow scope: entry point, happy path, top 2–3 error paths.
2. Walk the flow per heuristic; record where the design answers the review
   question badly — one finding per heuristic per surface, not per pixel.
3. Severity-map each finding; do not inflate minors to look thorough.
4. Emit findings in the standard shape:

```yaml
findings:
  - selector: "checkout/payment"
    criterion: "NNg-5 error prevention"
    severity: blocker
    note: "Double-submit possible; charge retried on back-navigation."
    fix: "Disable on submit + idempotency key; confirm step for the charge itself."
```

## Hard rules

- Findings cite the heuristic number (`NNg-<n>`), never vibes.
- A flow is not "done" while a blocker-severity heuristic finding stands.
- Screenshot-only reviews flag visible signals only — full flow review
  needs the flow described or the DOM (`a11y-audit` territory stays with
  `GCW: Senior Frontend Developer`).

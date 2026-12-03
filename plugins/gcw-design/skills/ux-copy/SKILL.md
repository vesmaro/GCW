---
name: ux-copy
description: (GCW Frontend) Write and review UX microcopy — buttons, labels, errors, empty states, toasts — in the user's voice with active verbs and specific CTAs.

user-invocable: false
---

# ux-copy

Used by `GCW: UI/UX Designer` for the microcopy pass on any surface, and
as the reference when `GCW: Senior Frontend Developer` wires strings from
a spec. Covers interface copy only — not marketing pages, not docs.

## Rules

1. **User's perspective, active voice.** "We couldn't save your draft"
   not "An error occurred during draft persistence".
2. **Specific CTAs.** Buttons name the outcome: "Save changes", "Create
   project", "Pay $12.00" — never "Submit", "OK", "Yes".
3. **Verb-first buttons**, sentence case. No "Got it!" cheerleading on
   destructive actions.
4. **Error shape = what happened + why + what to do next.** All three, or
   the message is incomplete. Never blame the user ("you entered an
   invalid…" → "Enter a date in DD.MM.YYYY format").
5. **Empty states invite action.** State what will live here, then offer
   the first step — never a bare "No data".
6. **One idea per message.** Toasts ≤1 sentence + optional action;
   tooltips ≤1 sentence.
7. **No jargon, no internal names.** The user sees "connection lost",
   not "ECONNRESET"; codes go in expandable detail, not the headline.
8. **Numbers as numerals, dates unambiguous.** "3 files selected";
   absolute dates for history ("12 Sep 2026"), relative only for fresh
   events ("2 min ago").
9. **Consistent term per concept.** One word for delete/remove across the
   product; the glossary is a token file for language (`design-tokens`
   discipline applied to words).
10. **Silence is copy too.** If a state has no text, that is a finding —
    loading and empty states are part of the state matrix
    (`ui-visual-review` canon-7).

## Procedure

1. Inventory the surface's strings: buttons, labels, errors, empties,
   toasts, confirmations.
2. Flag every violation with a before/after rewrite — never comment
   without supplying the replacement.
3. Check the error messages against rule 4 (all three parts present).
4. Deliver a before/after table:

| Where | Before | After | Rule |
|---|---|---|---|
| Payment button | Submit | Pay $12.00 | 2 |
| Upload error | Invalid file | This PDF is larger than 25 MB. Compress it or upload a smaller file. | 4 |
| Projects list | No data | No projects yet. Create your first project to get started. | 5 |

## Hard rules

- Never ship "Submit"/"OK"/"Yes" as a full CTA in a spec you author.
- Never write error copy that names internal components, stack traces, or
  raw exception classes in the headline.
- Rewrites stay in the user's language register — no marketing voice in
  system messages.

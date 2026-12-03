---
name: adr-writer
description: (GCW TechWriter) Write Architecture Decision Records (ADRs) that capture context, decision, and consequences.

user-invocable: false
---

# adr-writer

Used by `GCW: Tech Writer` to record architectural decisions so future
readers know why, not just what.

## Format

Use Michael Nygard's lightweight template, stored as
`docs/adr/NNNN-short-title.md` (zero-padded sequential ID).

```markdown

# NNNN. Short imperative title

- Status: Proposed | Accepted | Deprecated | Superseded by ADR-NNNN

- Date: YYYY-MM-DD
- Deciders: ,

## Context

What forces are at play? Constraints, requirements, non-requirements.
1-3 short paragraphs.

## Decision

What we will do, stated affirmatively. ("We will use X.")

## Consequences

Positive, negative, neutral. Be honest about the negative.

## Alternatives considered

For each alternative: short description + reason rejected.

## References

Links to RFCs, tickets, prior ADRs, prototypes.

```

## When to write an ADR

Write one when:

- Choosing among multiple viable options for a structural decision.
- Changing a previously-recorded decision (write a new ADR that

  **supersedes** the old; do not edit history).

- The decision will affect future teammates who didn't see the discussion.

Don't write one for: trivial choices, project conventions already
documented elsewhere, or anything that fits in a code comment.

## Style rules

- Imperative voice in title ("Use Postgres for primary store").
- Status changes are appended, not in-place mutations.
- Cite ticket / PR / spike that produced the decision.

## Hard rules

- Never delete an ADR. Supersede instead.
- "Accepted" requires the deciders listed; consensus or named owner.
- An ADR is only as good as its **Alternatives considered** section.

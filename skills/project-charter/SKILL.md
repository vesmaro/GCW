---
name: project-charter
description: (GCW Product) Turn a validated idea into a one-page project charter — problem, users, success metrics, scope, risks.

user-invocable: false
---

# project-charter

Used by `GCW: Product Architect` to convert an approved idea into a
short, executable charter.

## Required sections

1. **Problem** — what user pain or business need this addresses. One

   paragraph; cite source (interview, ticket cluster, metric).

1. **Users** — primary + secondary personas; what they currently do

   instead.

1. **Outcome / success metric** — single primary metric with target and

   measurement window; 1-2 guardrail metrics.

1. **Scope** — what's in (3-7 bullets). What's explicitly out.
2. **Approach** — chosen path at high level; named alternatives + why

   not.

1. **Milestones** — 3-5, each with a verifiable exit criterion.
2. **Risks** — top 3, each with mitigation.
3. **Owner & team** — Product Architect (you), engineering lead, design

   lead, QA lead. Stakeholders separate.

1. **Dependencies** — other teams, vendors, prerequisites.
2. **Decision log link** — ADRs created from this charter.

## Style rules

- One page printed. If it doesn't fit, the scope is too big — split.
- Outcome is a number, not "improve UX".
- Out-of-scope list is as important as in-scope.

## Hard rules

- No charter without a primary success metric.
- No "TBD" in the Owner field at sign-off.
- Charter is versioned; material changes create a new revision, not an

  in-place edit.

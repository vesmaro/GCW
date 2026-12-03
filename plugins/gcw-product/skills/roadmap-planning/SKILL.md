---
name: roadmap-planning
description: (GCW Product) Build a phased roadmap with themes, milestones, dependencies and explicit non-goals.

user-invocable: false
---

# roadmap-planning

Used by `GCW: Product Architect` to translate charters into a roadmap
that survives contact with reality.

## Structure

- **Now** (0-6 weeks): committed, sized, has owners.
- **Next** (6-12 weeks): shaped, not yet committed.
- **Later** (3-6 months): direction only, no commitment.
- **Not doing** (explicit): things we will not work on this horizon and

  why. Equally important.

## Themes vs features

Plan **themes** (outcomes — "Reduce signup drop-off by 20%") at the top,
**features** (initiatives that contribute) underneath. A theme can have
multiple features over time; features without a theme are smells.

## Dependency model

For each Now/Next item record:

- Inbound dependencies (what must finish first).
- Outbound dependencies (what waits on this).
- Owning team / squad.
- Risk level (low/medium/high) — with reason.

## Cadence

- **Weekly** — Now slice status review.
- **Monthly** — Next slice re-shape (move things to Now or back).
- **Quarterly** — full roadmap review with stakeholders.

## Hard rules

- Roadmap is not a Gantt chart; do not pretend Later is committed.
- Every Now item has an acceptance criterion and a primary metric.
- Adding to Now requires removing or deferring something — capacity is

  finite.

- Stakeholders see themes; engineering sees features. Same source.

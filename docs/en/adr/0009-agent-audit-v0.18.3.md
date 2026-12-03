# ADR 0009: Agent Audit v0.18.3 — Phased Reduction 45→41

**Status:** Accepted (Phases 0-4 implemented; Phase 5 cancelled; Phase 6 in progress)
**Date:** 2026-08-08
**Decision maker:** Architectural Committee (Tech Lead chair, Product Architect, Agent Architect)

## Context

GCW v0.18.3 had 45 agents (21 tier 1 + 24 tier 2). Structural bloat: 21 user-invocable = choice paralysis, 3 thin workers = token waste (25-75x per runSubagent), mnemos-dependency violations.

## Decision

Phased reduction 45→~41:

| Phase | Action | Version | Status |
|---|---|---|---|
| 0 | STRENGTHEN mnemos-curator + mnemos-processor fallback | v0.18.5 | Done |
| 1 | CONVERT executor-analyst → skill executor-pre-analysis | v0.18.5 | Done |
| 2 | CONVERT ts-handoff-reporter → skill ts-handoff-format | v0.18.5 | Done |
| 3 | CONVERT cr-critic → skill cr-iteration-control (stateful safe) | v0.18.5 | Done |
| 4 | MERGE analytics-lead absorbs product-analyst | v0.18.6 (re-cut) | Done |
| 5 | DEPRECATE product-manager | — | Cancelled (PM owns product domain) |
| 6 | MERGE 5 cr-reviewers → 1 cr-specialist-reviewer | — | In progress (e2e validated, verify green) |

## Consequences

- Agent count: 45 → 41 (Phase 0-4) → ~36 (if Phase 6 merges)
- Token savings: 25-75x per converted worker
- Mnemos fallback hardened
- Analytics unified: single GCW: Analytics Lead (tier 1, data-analyst profile)

## Alternatives Considered

- Keep 45 agents — rejected: structural bloat
- Full deprecate mnemos agents — rejected: scoped exception
- DEMOTE analytics-lead — rejected: MERGE chosen
- DEPRECATE PM — rejected after research: PM owns product domain

## References

- ArchCom decision: mnemos 1aed25f4
- ArchCom contract: mnemos 0f31514f
- Preprocess list: mnemos 7ff4515c

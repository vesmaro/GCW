---
name: model-routing
description: (GCW) Tier-based model routing for GCW plugins. See models.yaml + skill model-tier-resolver.

user-invocable: false
---

# Model routing

GCW agents declare `model_tier:`in frontmatter. The installer resolves the tier into a concrete prioritised`model:`
array using `models.yaml` at the repo root.

## Four tiers (catalog: `models.yaml`)

| Tier | Default purpose | | --- | --- | | **flagship**| Architectural, security-critical, deep reasoning | |**strong**| Default for senior agents and orchestrators | |**fast**| Focused workers (verifiers, summarisers, formatters) | |**cheap** | Bulk readers, formatters, extractors |

Concrete model strings live in `models.yaml`and are managed by`GCW: Model Manager`. Do not hardcode model names in new
agents.

## Frontmatter

```yaml

---

# Overview

name: "GCW: ..."
model_tier: strong       # preferred

# model: [...]           # escape hatch; wins over tier when present

---

```

## When to escalate to flagship

- Decision is hard to reverse.
- Wrong answer has security/safety impact.
- User explicitly asks for thorough analysis.

## When to drop to fast / cheap

- Bounded subagent work (read N files, verify one hypothesis, format output).
- Bulk transforms where prose quality doesn't matter → cheap.

## Notes

- See skill `model-tier-resolver` for the authoritative policy.
- A missing model in the user's plan falls through to the next entry of the resolved `model:` array.
- Legacy agents using explicit `model: [...]` continue to work unchanged.

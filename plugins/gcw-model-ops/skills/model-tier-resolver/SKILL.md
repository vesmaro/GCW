---
name: model-tier-resolver
description: (GCW) How agent frontmatter `model_tier:`is resolved into a concrete`model:` array via models.yaml. Used by the Model Manager and by any agent that needs to reason about its own runtime model.

user-invocable: false
---

# Model tier resolver

## Source of truth

`models.yaml` at the repository root. Schema:

```yaml

version: 1
tiers:
  :
    primary: ""
    fallback:

      - ""
      - ""

role_defaults:
  :      # optional, advisory

```

## Resolution rules

Applied by `scripts/manage*customizations.py::*resolve*model*tier*in*text()`
at agent-copy time (during `install-plugin`/`install-agents`/`update`).

1. Parse the agent's YAML frontmatter.
2. **If `model:` is present** (inline array or block list) — leave it untouched.

   Explicit always wins. This is the escape hatch.

1. **Else if `model_tier:`is present** — look up`tiers.` in

   `models.yaml`.

  - Replace the `model_tier:`line with`model: ['', '', ...]`.
  - The source file in the repo is **never** modified; only the installed copy.
1. **Else** — leave the frontmatter alone. VS Code will use its default routing.

## Why resolve at install time and not at runtime

- VS Code reads `model:` directly from frontmatter; it has no concept of tiers.
- Resolving at install time means the resolved array is deterministic and

  inspectable in `~/.copilot/agents/.agent.md`.

- A tier swap (e.g. "promote Sonnet 4.6 → 4.7 in tier `strong`") is one edit

  to `models.yaml`+ one`make update`.

## Tier discipline

| Tier | Use for | | --- | --- | | `flagship`| Architectural decisions, security-critical reasoning, irreversible ops, dual-LLM arbitration | |`strong`| Default for senior agents and orchestrators | |`fast`| Focused workers (verifiers, summarisers, formatters, single-file refactor) | |`cheap` | Bulk reads, format conversions, low-signal extractions |

## Common operations

- **New senior agent**: declare `model_tier: strong` in frontmatter. Do not

  hardcode a model name.

- **Worker subagent**: declare `model_tier: fast`(or`cheap` if pure

  formatting/extraction).

- **One-off override**: set explicit `model:` array — bypasses tier resolution.

  Document why in a comment near the field.

- **Migrate a fleet of agents**: edit `models.yaml`, run`make update`.

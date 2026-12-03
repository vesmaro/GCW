# 🧠 gcw-model-ops

Model orchestration plugin. Single point of control for the tier-based model catalog used by every GCW agent.

## Agent

| Agent | Role | Tier | | --- | --- | --- | | **GCW: Model Manager** | Reads and edits `models.yaml`(the catalog of 4 tiers — flagship/strong/fast/cheap), resolves`model_tier:`in agent frontmatter into concrete`model:`arrays, performs global model swaps. |`strong` |

## Example invocations

- "Замени в `tier-strong` Sonnet 4.6 на Sonnet 4.7"
- "Добавь Qwen 3.7 Pro в fallback `tier-strong`"
- "Покажи матрицу: какой агент → какая модель сейчас"
- "Мигрируй всех с Opus на Sonnet 4.6 в `tier-flagship`"

## Skills

Senior charter, model-tier-resolver, model-catalog-editor, clarifying questions, model routing, feedback report.

## Related

- `models.yaml` — repo-root catalog (single source of truth).
- `model-tier-resolver` skill — authoritative 7-tier policy and resolution rules.

## Status

Scaffold only. Agent and resolver are added in slice 4 of the IT-team rollout.

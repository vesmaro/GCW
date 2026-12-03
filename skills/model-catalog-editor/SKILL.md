---
name: model-catalog-editor
description: (GCW) Safe workflow for editing models.yaml — choosing primary/fallbacks, ordering by capability+cost, version bumping, and propagating changes via the installer.

user-invocable: false
---

# Model catalog editor

This skill governs how to edit `models.yaml` without breaking the fleet of
agents that depend on tier resolution.

## When to edit `models.yaml`

- A vendor released a new model that supersedes the current `primary` of a tier.
- A model was deprecated / removed from the user's Copilot plan.
- A new tier is needed (rare — discuss with Tech Lead first).
- The fallback chain is wrong (e.g. fallbacks not actually cheaper or not

  available in the user's plan).

## Selection rules per tier

| Tier | Primary criterion | Fallback criterion | | --- | --- | --- | | `flagship`| Strongest reasoning available; willingness to pay max | Next-strongest from another vendor (vendor diversity matters here — Anthropic + OpenAI) | |`strong`| Best general-purpose senior model | One cheaper, one same-tier different vendor | |`fast`| Latency-optimised "good enough" reasoning | A cheaper variant, then the strong-tier model as last-resort | |`cheap` | Cheapest acceptable for bulk text | Larger model only as failover |

**Always** ensure model strings end with `" (copilot)"` — that's the literal
format VS Code expects for vendor disambiguation.

## Editing procedure

1. **Bump `version:`** at the top of`models.yaml` (semver-ish — 1 → 2 → ...).

   The version is informational but lets reviewers see at a glance that the
   catalog changed.

1. **Edit the tier**. Keep `primary:`as a scalar string,`fallback:` as a

   list. Do not introduce other keys under a tier without updating the parser.

1. **Run the parser test**: `pytest tests/test*tier*and_bundle.py -k parse`.

   If it fails, you broke the minimal YAML parser contract (no `&`/`*`
   anchors, no `!!` tags, two-space indentation only).

1. **Dry-run the installer**: `make install-all DRY_RUN=1 OVERWRITE=1`. Inspect

   the rendered `model:` arrays for any agent — they should reflect the new
   `models.yaml`.

1. **Apply**: `make install-all OVERWRITE=1` (manual installs stay manual;

   bundle-installed agents get refreshed in place).

1. **Verify**: `make verify` — 0 errors related to model resolution.
2. **Spot-check one agent**: open `~/.copilot/agents/researcher.agent.md` (or

   any senior). Confirm the `model:` array is the new tier contents and not
   the old one.

## What NOT to do

- Do not edit the resolved `model:`arrays inside`~/.copilot/agents/*.md`

  directly. Those are install outputs; they will be overwritten.

- Do not add per-agent overrides inside `models.yaml`. Per-agent overrides

  live in the agent's own frontmatter (explicit `model:`).

- Do not delete a tier without first auditing for any agent declaring

  `model_tier:`. Grep before delete.

- Do not introduce more than 3 fallbacks per tier — VS Code attempts them

  in order and long chains hurt cold-start latency.

## Rollback

`models.yaml` is plain text under version control. Revert the file, run
`make install-all OVERWRITE=1`, done. No state outside the catalog file
needs to be touched.

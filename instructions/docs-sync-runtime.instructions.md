---
applyTo: '**'
description: Automatic post-slice documentation sync via docs-writer
---

# Docs sync runtime

After each completed implementation slice, run documentation sync before
considering the slice done.

## Completion gate

A slice is **NOT complete** until docs-sync has run. This is a **gate, not a
guideline** — skipping it is an operational failure, same class as skipping
G1–G4 vesma gates or T1–T6 terminal-safety gates.

A slice is complete only if:

1. implementation changes are done
2. related docs are updated (per the triggers below)
3. sensitive-data safety check passes
4. `make verify` is green

### Triggers — when docs-sync MUST run

Docs-sync MUST run after:

- **(a) any merge to `main`** — feature-branch merge, release-branch merge, hotfix merge
- **(b) any release cut** — tag + GitHub Release creation
- **(c) any change to** `.github/instructions/*.instructions.md`, `skills-canonical/*.SKILL.md`, `plugins/*/agents/*.agent.md`, `scripts/*.py` that changes user-visible behavior
- **(d) any ADR-worthy decision** — architectural, security, or process decision that future contributors need to understand

### Verify-step

After docs-sync, run `make verify` and confirm docs references resolve. If
`make verify` fails on a docs link check, the slice is NOT done.

### What counts as docs

| Artefact | When to update |
| --- | --- |
| `README.md` / `README.ru.md` | New features, version bump, install procedure change, new security section |
| `docs/en/adr/` | Any ADR-worthy decision (architectural, security, process) |
| `docs/en/architecture.md` | Architecture model change (if file exists) |
| `docs/agents/` (generated) | Agent frontmatter or body change — regenerate via `make docs-regen` |
| `docs/en/registry/` (generated) | New/removed/renamed agent/skill/instruction — regenerate via `make docs-regen` |
| `docs/en/tool-profile-agent-matrix.md` (generated) | Tool-profile or agent→profile assignment change — regenerate via `make docs-regen` |
| `docs/en/*` guides | Guide that references a changed feature |
| `CHANGELOG.md` | Release cut handles this; non-release slices add `[Unreleased]` entries |

### Regenerating auto-generated docs (MANDATORY for the triggers below)

Three doc surfaces are **auto-generated** and MUST be regenerated after the
listed trigger changes; `make verify` checks drift and fails if they are stale.

| Trigger change | Regenerate with |
| --- | --- |
| Agent frontmatter or body (`plugins/*/agents/*.agent.md`) | `make docs-regen` (or `python3 scripts/gen_agent_docs.py`) |
| New / removed / renamed agent, skill, or instruction | `make docs-regen` (includes registry) |
| Tool-profile definition or agent→profile assignment | `make docs-regen` (includes matrix) |

**Single command for all three:**

```bash
make docs-regen
```

This runs `gen_registry.py` + `gen_profile_matrix.py` + `gen_agent_docs.py`
in sequence. After regenerating, re-run `make verify` — the `--check` drift
detectors inside verify will confirm the generated docs now match the
sources.

**Drift detection is part of `make verify`:** if you forget to regenerate,
`make verify` will FAIL with a "stale" / "drift" message naming the file.
This closes the gap where a slice was reported done with stale generated docs.

## Behavior

- Use docs-writer workflow for post-slice sync.
- Keep updates concise and practical (what/why/how/verify/risks).
- Support explicit user opt-out for the current session ("skip docs sync" or
  "no docs this session"). Honor the opt-out for the remainder of the session,
  but still enforce the markdown lint gate.

**Full docs-writer prompt template and markdown lint gate:** load skill
`docs-core`.

## Opt-out

The user may opt out of docs sync for the current session by saying "skip docs
sync" or "no docs this session". Honor the opt-out for the remainder of the
session, but still enforce the markdown lint gate.

**The opt-out is per-session only — it does NOT carry over to the next session.**
**The opt-out does NOT apply to releases — a release ALWAYS triggers docs-sync,
no exceptions.**

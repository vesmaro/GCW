# ADR 0038: the `mnemos` → `vesma` identity rename — scope, mapping, and what stays byte-stable

**Date:** 2026-12-02
**Status:** Accepted (owner directive 2026-12-01: "mnemos is an obvious remnant, move to vesma; deep revision, de-personalize, unify plugins/skills/canon"; landing TL-gated, waves R-1 content / R-2 glue / Code Reviewer; ArchCom not convened — the rename follows the Vesma project's own 6.0 clean sheet, verified against its source)
**Decided by:** owner (directive), Tech Lead (D1–D8 decision set), executed by Agent Architect (R-1) and Senior System Engineer (R-2)
**Supersedes:** the half-renamed state on main ≤ e0ce26d (608 `vesma_*` vs 282 `mnemos_*` tool refs; 160 `vesma:` vs 254 `mnemos:` tag refs)

## Context

The memory layer was rebranded by its own project: server ≥ 6.0 exposes
`vesma_*` tools only — the `mnemos_*` tool names, the `mnemos` CLI entry
point, the `mnemos` MCP server key and `~/.mnemos/` are **dead, not
aliases** (verified read-only against the vesma source, v6.13.0,
2026-12-01/02). GCW content predating the rename instructed agents to call
tools that no longer exist — the same failure class as the 2026-08-21
tool-name-prefix bug pattern (an agent follows the letter, reports "memory
tools not connected", silently skips the memory gates). The tree was
half-renamed: live canon and code carried both spellings, and private
project names surfaced in public-bound content.

## Decision

Complete the rename to the vesma namespace in all live content and code;
rewrite history (CHANGELOG release sections, ADRs, RFCs, dated protocol
files) never. `mnemos:no-federate` and the server's legacy `mnemos:` tag
prefix on INPUT stay byte-stable forever — they are the upstream contract,
not GCW identifiers, and no later cleanup may "fix" them.

### Identifier map

| Class | Old | New | Notes |
|---|---|---|---|
| MCP tools | `mnemos_<tool>` | `vesma_<tool>` | 1:1 (10 names in live content, 176 occurrences); no indirect renames |
| Tags | `mnemos:<subtype>` | `vesma:<subtype>` | canonical storage form; server still ACCEPTS legacy input |
| Agents | `mnemos-curator`, `mnemos-processor` | `vesma-curator`, `vesma-processor` | plain worker names (worker-name contract), `user-invocable: false` |
| Plugin | `gcw-mnemos` | `gcw-vesma` | keeps only memory-working skills (D6) |
| A2A ids | `gcw-mnemos-*` | `gcw-vesma-*` | BREAKING public ids; routing whitelist topology preserved |
| Toolset | `gcw-mnemos-tools` | `gcw-vesma-tools` | `.github/gcw.toolsets.jsonc` |
| Skills | `session-mnemos-integration` | removed | dead detection folded into `session-bootstrap` → pack atom `vesma-session-init` |
| Installer gate script | `scripts/check_mnemos_handoff.py` | `scripts/check_memory_handoff.py` | invariant 2 now path-based (pack-atom namespace) |
| Env | `MNEMOS_BASE_URL`, `MNEMOS_API_KEY` | `VESMA_BASE_URL`, `VESMA_API_KEY` | see Consequences |
| Installer skip-set | 7 retired `mnemos-<atom>` stub names | 18 live `vesma-<atom>` pack atoms | `HANDOFF_SKILLS`, Copilot + zcode, kept in lockstep |

### Non-1:1 decisions

1. **HANDOFF_SKILLS enumerates live pack atoms, not retired stub names.**
   The old set guarded names that no longer exist anywhere; the guard now
   protects what actually ships (the integration pack's 18 `vesma-<atom>`
   skill directories; the umbrella `vesma` skill is not enumerated). The
   memory-handoff gate's stub invariant became a PATH check: no tracked
   file under a pack atom name; prose mentions of atoms remain legitimate
   client contracts.
2. **The memory-server install prompt accepts only `vesma`.** The legacy
   server key is flagged stale by the server itself; a config carrying it
   is a broken memory config and must not suppress the install
   recommendation.
3. **`MNEMOS_*` env renamed in GCW templates.** The strict-zero rule for
   the tree wins over the earlier "keep until the orchestrator contract is
   verified" stance (R-1): the names are unknown to the vesma server
   (canonical env is `VESMA_*`), and keeping them would pin a dead
   identifier into every fresh install.
4. **Worker A2A cards hand-migrated.** The card generator skips
   `user-invocable: false` workers, so `gcw-vesma-curator` /
   `gcw-vesma-processor` cards are data migrations of the hand-curated
   routing whitelist (d19351f3), not generator output; dead ids are
   re-pointed in the five referencing cards.

## Consequences

- **a2a-orchestrator follow-up (external, owner lane):** deployed
  orchestrator configs that still set `MNEMOS_BASE_URL` keep working
  until touched; fresh installs following the repo templates set
  `VESMA_BASE_URL`, so the orchestrator must read the new name. Not
  verifiable locally (repo not available) — tracked here deliberately.
- **Installed profiles:** the deprecated `mnemos-operations` pointer
  instruction survives in already-installed zcode profiles; the safe
  uninstall/prune work belongs to the Ф4 engine slices (S4), not to this
  rename.
- **Verification contract:** `git grep -i mnemos` over tracked files is
  zero outside history (CHANGELOG below `[Unreleased]`, `docs/**/adr`,
  `docs/rfcs`, test fixtures, the pi install manifest, dated Hermes
  protocol files) and outside the two byte-stable detector literals (the
  public-readiness blocklist pattern and `mnemos:no-federate` if it ever
  appears). `make verify` carries the gate (memory handoff + VG-14 lock
  freshness + public-readiness with 0 allowlisted rename entries).
- **Parity:** 384 content pairs (33 instruction twins, 46 agents, 123
  skills) remain byte-identical across carriers; generated surfaces
  (registry, matrix, per-agent docs, A2A cards, pi manifest, `gcw.lock`)
  regenerated in the same wave and drift-checked by `make verify`.

See the `[Unreleased]` section of `CHANGELOG.md` for the user-facing
breaking-change record.

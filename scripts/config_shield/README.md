# config_shield — GCW native config-surface scanner (v1)

plan_ref: ECC/F0/S1 (P0, size M), program «Ассимиляция ECC».
Donor: ECC/agentshield config scanner — taxonomy adapted, gaming vectors
removed. Python 3 stdlib only; sibling of `scripts/argv_shield`.

## What it scans (v1 surface)

| kind | files |
|---|---|
| agent | `agents/*.agent.md` |
| skill | `skills/**/SKILL.md` (recursive) |
| instruction | `instructions/*.md` (top level) |
| tool-profiles | `tool-profiles.yaml` |
| mcp-json | `mcp/mcp.json` |

NOT in v1 (v1.1 backlog): `AGENTS.md` mirrors, `integrations/*`,
`models.yaml`, `canon/registry.md`, SARIF export, runtimeConfidence-style
example-tree discounts (returning in v1.1 ONLY for explicitly declared
example trees, with a status line in the report).

## Contract anchors (archcommittee 2026-12-05, §3)

1. **Fail-closed parsing.** The YAML-subset parser (`yamlmini.py`)
   covers the shapes the GCW surface actually uses (nested maps, block
   lists at parent-or-deeper indent, `|`/`>`- block scalars with `-`
   chomping, quoted strings with the `''` escape, plain scalars with
   non-space colons, comments, inline lists) and raises on anything
   else (tabs, anchors/tags, keep-chomping, duplicate keys, `: ` inside
   plain values, unterminated quotes...). A parse failure becomes a
   HIGH misconfiguration finding and a non-zero exit — a parser hole
   must never be a silent scanner bypass. Frontmatter is required for
   agents/skills, optional for instructions — but must parse when
   present, for every kind.
2. **No runtimeConfidence discounts.** Severity is the only scoring
   input. The donor's `confidenceWeight()` discounts were rejected as a
   gaming vector. `Finding` has no confidence-class field — mechanically
   asserted (`assert_no_discount_fields`, tests).
3. **Secrets are never discounted.** Full weight, always. Invariant
   pinned by a test fixture.
4. **Recognized defenses are an explicit flag** (`recognized_defense`
   on the finding), not a title-prefix heuristic like the donor's
   `GUARD_PATTERN_TITLE_PREFIXES`. Guard findings list protective
   config at info severity and deduct exactly 0 — a rule bug in their
   severity can neither punish nor game the score (tested).
5. **Scoring:** `100 − Σ deductions`, grades A–F; critical 25 / high 15
   / medium 5 / low 2 / info 0; grade cut-offs A≥90 B≥75 C≥60 D≥40 F.
   Configurable via `--scoring FILE` (partial JSON over
   `deductions`/`grades`; optional `known_tools`/`known_namespaces`
   deployment extras for the tool-profiles rule).
6. **Baseline governance.** `baseline` writes an in-repo JSON
   (severity + category + fingerprint per entry — NO values) tied to
   the HEAD commit digest, requires an explicit `--ack` text (the TL
   act), refuses overwrite without `--force`, and refuses a DEGRADED
   scan (fingerprint store unreadable/corrupt) — a degraded scan can
   never seed a baseline. Baseline-mode scans report the delta only
   (new findings + `unchanged`/`resolved` counters) and exit on the NEW
   findings. Hand-edited baselines are refused (state_digest check).
7. **Secret matching, two layers.** Primary: the
   `secrets_boundary` fingerprint store
   (`~/.local/state/gcw/secrets-boundary/fingerprints.json`; override:
   `--store` / `GCW_CONFIG_SHIELD_FINGERPRINT_STORE`) — a value-shape
   candidate whose sha256-16 prefix is registered = CRITICAL with the
   store's source label. Fallback: vendor token-shape patterns
   (ghp_/AKIA/sk-/xox-/glpat-/AIza/JWT...) for unregistered forms =
   HIGH. Keyed assignments and PEM lines only fire when the store
   confirms them. If the store is missing, the layer reports
   `secrets_layer=degraded`, the fallback still runs, and the exit
   contract is untouched.
8. **Secret-infrastructure mentions in policy files** (storage paths,
   pattern shapes in canon/instructions) are INFO findings with 0
   deduction and mandatory listing — the scanner must not flag its own
   canon for documenting where secrets live.
9. **Exit contract (its own):** `0` clean · `1` finding(s) below
   critical · `2` critical found (CI gate) · `3` operational error
   (bad root, corrupt baseline/config, degraded baseline write).
   Severity detail lives in the JSON report, never in the codes.
10. **No values.** stdout/stderr/reports/files carry locations
    (file:line), labels and sha256-16 fingerprints only — values are
    structurally absent from finding objects.
11. **Rules** (7 modules, GCW-surface-specific): structure (fail-closed),
    tool-profiles (grants/vocabulary/cross-checks), frontmatter
    (agents/skills), mcp.json (servers/env/supply-chain), injection
    markers, directives (bypass/auto-run/guards), secrets + infra
    mentions. 15 categories, donor taxonomy adapted.

## Usage

```bash
PYTHONPATH=scripts python3 -m config_shield scan --root . [--json] \
    [--out report.json] [--md report.md] [--baseline FILE] \
    [--scoring FILE] [--store FILE]

PYTHONPATH=scripts python3 -m config_shield baseline --root . \
    --ack "TL-approved: <card/board ref>" [--force] [--path FILE]

PYTHONPATH=scripts python3 -m config_shield selftest
```

In-repo baseline default path: `scripts/config_shield/baseline.json`
(written only by the explicit TL act above; v1 ships WITHOUT one —
taking the first baseline is a governance decision, not a code move).

## Tests

`tests/test_config_shield.py` — synthetic fixtures only, sequential
(CR-016): fail-closed parser, the secrets non-discount invariant, guard
forced-zero, exit contract 0/1/2/3, baseline delta + governance
refusals, and the no-leak contract (the synthetic secret value appears
nowhere in stdout/stderr/report files — only its fingerprint).

## v1.1 backlog (declared out of scope here)

* surfaces: AGENTS.md mirrors, integrations/*, models.yaml,
  canon/registry.md;
* SARIF export;
* example-tree handling (explicitly declared, status in report);
* CI wiring (SRE lane), skill wrapper (Agent Architect), docs (TW).

# tool_budget_audit — GCW measurable tool-surface budget (v1)

plan_ref: ECC/F0/S2 (P0, size S–M), program «Ассимиляция ECC» (borrowing
list «З2», archcommittee 2026-12-05; roadmap 2026-12-10 §3.2).
Python 3 stdlib only; sibling of `scripts/config_shield` (the ECC/F0/S1
slice — CLI shape, exit-code style and report conventions mirror it).
The YAML-subset parser is REUSED from `config_shield.yamlmini`: one
parser dialect for one repo, proven against exactly this surface and
locked by its own test suite.

## What it inventories (v1 surface)

| kind | files | measured |
|---|---|---|
| agent | `agents/*.agent.md` | frontmatter `description` (words) + any inline `tools:` (identifier segments) |
| profiles | `tool-profiles.yaml` | every profile's grant list (identifier segments per grant) |
| mcp | `mcp/mcp.json` | declared servers (name + kind) — see the honest limitation below |

NOT in v1: skills, instructions, `plugins/*/agents/*` mirrors,
AGENTS.md. The inventory measures the declaration surface the card
names; widening it is a schema change (`snapshot_version` bump), not a
silent extra.

## Units — the honest part (read first)

1. **The unit is `words×1.3`, a RELATIVE scale.** Prose fields count
   whitespace words; tool grants count identifier segments (split on
   `/`, `_`, `-`, `.`); both multiply by 1.3. Reports carry the label
   and NEVER convert into absolute tokens — a tokenizer-dependent
   conversion would fake precision the heuristic does not have
   (CR-034 keeps token cost measured by the platform, not estimated
   here).
2. **The main signal is the DELTA between snapshots** (roadmap T2):
   `diff` lists only added/removed/changed agents, profile grant
   moves, MCP server changes; unchanged entities collapse into
   counters.
3. **`heavy` / `bloated` are flags, not verdicts** (T2): `heavy` =
   weight ≥ 2× the median of the same kind (profiles and agents are
   separate distributions; the threshold is rounded to one decimal so
   a weight sitting on the line cannot flicker with float noise);
   `bloated` = the critical over-cap state in `check`.
4. **The vesma usage mapping is coarse** (T4, `usage.py`): `inventory
   --usage FILE` juxtaposes declaration weight against
   `vesma_usage_report`-style session counters. Different measurement
   bases: declarations are a ceiling of the rent, not the paid rent;
   session counters include non-tool tokens; sessions are not
   normalized. The mapping is REPORTED, never gates anything.
5. **ECC donor anchors** («<10 MCP / <80 tools») are EXTERNAL
   references from the donor system, not GCW norms — GCW norms live
   exclusively in the `budget:` block derived from our own baseline.

## Caps — the `budget:` block (roadmap T3)

Caps live in `tool-profiles.yaml` as a machine-readable block the
script consumes:

```yaml
budget:
  version: 1
  units: words×1.3
  derived_from: tool_budget_audit first run 2026-12-10 (commit ac70327afd15)
  warning_at_pct: 100
  critical_at_pct: 125
  profiles:
    implementer-backend: 77    # ceil(1.2 × 63.7) — first-run healthy max
```

The ONLY sanctioned origin of cap values: **the first inventory run**
(2026-12-10, commit `ac70327afd15`) — `cap = ceil(1.2 × the profile's
current healthy weight)`. The current tree at cap-authoring time is,
by definition, the healthy maximum. Caps are never taken from external
anchors. The block was written once by the ECC/F0/S2 slice; changing a
cap afterwards is a deliberate governance edit (the real-catalog test
fails loudly when the surface drifts from the first-run formula).

Verdict ladder of `check` (its own exit contract, config_shield
style): `0` within caps · `1` warning-class exceedance (over cap but
≤ `critical_at_pct` of cap, or stale caps) · `2` critical = bloated
(CI gate) · `3` operational error (bad root, corrupt snapshot, no
budget block, uncapped live profile — fail-closed: the gate must gate
the whole surface or refuse to gate).

## First-run baseline (2026-12-10, commit `ac70327afd15`)

Totals: 46 agents (weight 1732.9, 15 heavy), 28 profiles
(weight 859.3, 10 heavy), 311 grants (44 unique), 4 MCP servers;
surface weight 2592.2 words×1.3.

Top heavy profiles (weight → cap): design-lead 78.0 → 94,
design-studio 78.0 → 94, qa 75.4 → 91, implementer 66.3 → 80,
worker-3d-artist 66.3 → 80, implementer-backend 63.7 → 77,
security-auditor 63.7 → 77, worker-executor 57.2 → 69,
worker-readonly 54.6 → 66, data-analyst 32.5 → 39.
All 28 profiles sit within caps at baseline (check → exit 0).
Top heavy agents: target-user-group 101.4, user-advocate 94.9,
task-manager 85.8 (description-driven; agents' description growth is
watched via delta mode, not caps).

Snapshots are NOT committed by default (config_shield baseline
convention: taking/storing the first baseline snapshot is a governance
decision — `inventory --out FILE`, store where the TL directs).

## MCP honesty note

`mcp/mcp.json` declares SERVERS, not tool inventories — per-server
tool counts are runtime-known and out of scope for this snapshot. The
inventory counts servers (4 at baseline); a new server is a loud
delta, and per-server tool growth belongs to a runtime-side measure.

## Usage

```bash
PYTHONPATH=scripts python3 -m tool_budget_audit inventory --root . \
    [--json] [--out snapshot.json] [--md report.md] [--usage sessions.json]

PYTHONPATH=scripts python3 -m tool_budget_audit diff --old snapshot.json \
    [--root .] [--new snapshot2.json] [--json] [--out delta.json] [--md delta.md]

PYTHONPATH=scripts python3 -m tool_budget_audit check --root . \
    [--budget FILE] [--json] [--out check.json] [--md check.md]

PYTHONPATH=scripts python3 -m tool_budget_audit budget-suggest --root . \
    [--factor 1.2] [--out caps.json]

PYTHONPATH=scripts python3 -m tool_budget_audit selftest
```

`diff` exits 0 regardless of changes (deltas are information; the
`check` command is the gate).

## Tests

`tests/test_tool_budget_audit.py` — synthetic fixtures only,
sequential (CR-016): weight math, heavy/bloated flags on fixtures
(T2), reproducibility — two runs over one tree give identical counters
and state_digest (T1), fail-closed reading (missing anchors, corrupt
YAML/JSON, broken frontmatter → operational error, never a silent
undercount), snapshot tamper refusal, delta showing ONLY changes,
budget-block validation, the verdict ladder, the CLI exit contract
0/1/2/3 (argparse misuse → 3), the coarse usage mapping, and the real
catalog acceptance: the `budget:` block parses, covers every live
profile, carries no stale caps, and every cap still equals
`ceil(1.2 × current weight)` from the first-run baseline.

## Known cross-tool interaction (declared)

`config_shield` v1 knows the top-level keys
`{version, profiles, role_defaults}` of `tool-profiles.yaml`; the new
`budget:` block therefore produces ONE new LOW finding (GCW-TP-002,
unknown top-level key) in repo scans until config_shield registers
`budget` in its `KNOWN_TOP_KEYS` — a one-line follow-up owned by the
config_shield slice (ECC/F0/S1.x), not silent here.

## v1.1 backlog (declared out of scope here)

* skill/mode wrapper over the profiles skill (roadmap T5 — Agent
  Architect decides the shape);
* `plugins/*/agents/*` mirrors and AGENTS.md in the surface;
* CI wiring of `check` as a gate (SRE lane);
* cap values re-negotiation with Model Manager on a cadence
  (ECC/F3/S2 lean-audit consumes this data);
* runtime-side per-server MCP tool counts, if a declarative source
  appears.

#!/usr/bin/env python3
"""GCW hub-Ф2 CI gates glue (lane B, feat/hub-f2-ci).

Thin CLI glue between the Ф2 Makefile targets and the verdict sources.
Verdict ownership per spec drafts/spec-component-v1.md §7:

  - lane A entry `python3 -m installer.verify` — primary source for
    VG-01…VG-08, VG-13, VG-14 rows (parsed from its output lines; the
    process rc is NOT trusted while it deviates from spec §6.4 — verdicts
    come from rows, fail-closed);
  - lane A entry `python3 -m installer.lock --check` — VG-14 (rc + lines);
  - lane B local metrics on the F1 index — VG-11 legacy ratchet and
    VG-12 metrics guardrails (А-1 same-kind duplicate names counted by
    the spec §2.1 method: names carried in >1 DISTINCT plugin — the
    ratified Ф0 baseline of 22 belongs to THAT method; cross-kind name
    matches are never duplicates; А-2 perimeter: source tree only, deploy
    surfaces (integrations/pi mirror, ~/.agents, ~/.zcode, caches,
    cli/plugins/**) are outside the metric);
  - wrapper gates: VG-09 parity (check_skill_parity.py), VG-10 canon
    sha256 pin as a CI merge block (the F1 index only warns — design
    §2.4/в.9), VG-13 determinism fallback (three generator --check
    gates);
  - structural sweep (build_index + build_plan(Seed.all())) — fallback
    evidence on trees where the lane A entry cannot produce rows (e.g.
    crash on a spec violation) and interim PASS for VG-04…08 otherwise.

Merge rule: FAIL from any source wins; else lane A row; else wrapper;
else PENDING (never a silent green). VG-11/VG-12 are lane B's verdicts
by ownership; a disagreeing lane A row is noted in the detail column.

STANDALONE tool: NOT wired into `make verify` / `make test`; including it
in the CI pipeline is a separate ratification decision (own-cluster CI,
CR-033). Writes only to stdout and to an explicit --out file (default
/tmp domain; a path inside the repo is refused so reports are never
committed). Reads no secrets, prints no secrets.

Exit codes (glue): 0 = all gates green; 1 = at least one FAIL; 2 = usage
error; 3 = at least one PENDING and no FAIL (suppress with
--allow-pending). GNU make wraps any non-zero recipe exit into its own
rc=2 and prints the original code as `make: *** Error N`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from installer.errors import InstallerError  # noqa: E402
from installer.index import build_index  # noqa: E402
from installer.plan import Seed, build_plan  # noqa: E402

PASS, FAIL, PENDING, SKIP = "PASS", "FAIL", "PENDING", "SKIP"
EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_PENDING = 0, 1, 2, 3

# Baselines fixated 2026-11-17 on the feat/hub-f2-ci branch point corpus
# (main d590823 + lane A's in-flight index.py of 01:22), cross-checked
# against spec §2.2 (22 duplicate names; 221 = every non-rule component —
# the corpus carries no passports yet outside the rules registry). The
# gate is the DYNAMICS: growth of any counter = FAIL; shrinkage is free
# (Ф4 direction — update baselines consciously with provenance, spec
# §8.3: legacy inventory target 0 by Ф4).
# 221 -> 213 (2026-11-24 memory-remnants cleanup, copilot feedback
# #474d819c): removed 7 retired stub skills + the deprecated
# memory-operations pointer instruction (8 components;
# skills 124 / agents 46 / instructions 34 / prompts 9 unchanged shape).
# 213 -> 212 (2026-12-02 memory-identity rename wave, ADR-0038, commit
# cb48ac2): removed the dead session memory-bridge skill (skills 123;
# agents 46 / instructions 34 / prompts 9 unchanged shape).
# 213 -> 215 (2026-12-10 ECC assimilation wave #116-#121, commits
# 2520ac1 + 1a6591a): +2 ratified skills (silent-failure-hunt,
# oss-release-sanitization) — owner-approved roster of 15 positions
# (2026-12-05) and archcom contract ADR 0039 §3, slices ECC/F1/S1-S2.
# Conscious move = mechanical reflection of already-ratified content
# (GWS GO 2026-12-10); measured shape then: skills 125 / agents 46 /
# instructions 35 / prompts 9. VG-12 dup-names moved separately below.
# 215 -> 216 (2026-12-10 wave #2, ECC F2-c): +1 legacy skill
# spec-mining (phases 0-2 publication). Cascade PR #122 skills
# project-management / release-notes are NOT counted by the legacy
# counter (measured now: 216 = skills 126 / agents 46 / instructions 35
# / prompts 9).
# 216 -> 218 (2026-12-19 wave VESMA-R5, CR-084): +1 agent
# (GCW: Session Coordinator) +1 instruction
# (three-level-session-coordination); measured now: 218 = skills 126 /
# agents 47 / instructions 36 / prompts 9.
# 218 -> 216 (2026-12-23 wave HIM, owner words 18.12 + 23.12, board card
# 2c5575b4): the legacy GCW copies of vesma-curator / vesma-processor were
# retired — canonical home is the Vesma integration pack
# (vesmaro/vesma, integrations/agents/); -2 agents. Measured now: 216 =
# skills 126 / agents 45 / instructions 36 / prompts 9.
# 216 -> 221 (2026-12-28 dev-org wave line B, CR-088/CR-089, issue #134;
# leg-3 ratchet re-pin): +4 language-developer agent bodies (python/ts/go/
# rust) +1 instruction (agent-org-structure). Measured now: 221 =
# skills 126 / agents 49 / instructions 37 / prompts 9 (the dev-self-check
# skill is hub-passported, outside the legacy counter; the org-structure
# machine file is not an instruction component).
# 221 -> 228 (2026-12-29 P8 roster wave, owner directive vesma 84cc22dd,
# ADR-0045 amendment; pin wave P8d): +6 language leaves (c/cpp/csharp/java
# in gcw-engineering, kotlin/swift in gcw-frontend) + fullstack-integrator,
# all non-passported tier-2 bodies. Measured now: 228 = skills 126 /
# agents 56 / instructions 37 / prompts 9; VG-12 unchanged at 26 (the
# framework-map is files inside the passported stack-profile skill, not new
# names — carriers 479 is inventory, not gated).
BASELINE_LEGACY_COMPONENTS = 228
# VG-12 dup-names 22 -> 23 (2026-12-10, wave #1 GO): silent-failure-hunt
# twinned in TWO plugins (gcw-code-review + gcw-troubleshoot).
# 23 -> 24 (2026-12-10 wave #2, same GO pattern): spec-mining twinned in
# gcw-engineering + gcw-docs (owner decision, F2-c ext). Measured after
# the twinning: dup-names skill = 24; carriers 440; unique skills 127.
# 24 -> 25 (2026-12-28 dev-org wave line B, CR-089): dev-self-check
# twinned in gcw-engineering + gcw-frontend (group leader + leaf groups).
# Measured after the wave: dup-names skill = 25; carriers 473; unique
# skills 128.
# 25 -> 26 (2026-12-29 line B phase P7, owner addendum, issue #134):
# test-integrity promoted to shared canon and twinned in gcw-engineering +
# gcw-frontend + gcw-code-review consumer legs (leader-gate marker chain;
# carrier gcw-qa unchanged) — the name now lives in 4 distinct plugins.
# Measured: dup-names skill = 26; carriers 479; unique skills 129; legacy
# stays 221 (the promoted component is passported, outside the legacy
# counter).
BASELINE_DUP_NAMES: dict[str, int] = {"skill": 26}

# Spec §7: VG -> the error codes that map to it (§6.4 table).
VG_CODES: dict[str, set[str]] = {
    "VG-01": {"SPEC-FIELD", "SPEC-VERSION"},
    "VG-02": {"SPEC-FIELD"},
    "VG-03": {"SPEC-FIELD"},
    "VG-04": {"NAME-DUP"},
    "VG-05": {"DEP-UNKNOWN", "DEP-FORMAT", "DEP-PLUGIN"},
    "VG-06": {"DEP-CYCLE", "DEP-SELF"},
    "VG-07": {"APPLIES-INVALID"},
    "VG-08": {"PLUGIN-REF", "PLUGIN-OVERLAP", "PIN-RANGE", "PIN-HASH"},
    "VG-09": set(),
    "VG-10": set(),
    "VG-11": {"LEGACY-NOTE"},
    "VG-12": set(),
    "VG-13": set(),
    "VG-14": set(),
}
ALL_VGS = [f"VG-{i:02d}" for i in range(1, 15)]

# Verdict ownership: which VGs take the lane A row as primary.
LANE_PRIMARY = ("VG-01", "VG-02", "VG-03", "VG-04", "VG-05",
                "VG-06", "VG-07", "VG-08")
SWEEP_VGS = ("VG-04", "VG-05", "VG-06", "VG-07", "VG-08")

# Machine error-line contract (spec §6.4): `VG-xx <CODE>: <path> — <message>`
ERROR_LINE_RE = re.compile(r"^VG-(\d{2}) ([A-Z][A-Z-]*): (\S+) — (.*)$")
# Lane A verify.py row formats (observed 2026-11-17):
#   `PASS VG-01: <message>` / `FAIL VG-12 [METRIC-REGRESSION]: <message>`
LANEA_ROW_RE = re.compile(r"^(PASS|FAIL)\s+(VG-\d{2})(?:\s+\[([A-Z][A-Z-]*)\])?:\s+(.*)$")


@dataclass
class Verdict:
    vg: str
    state: str  # PASS | FAIL | PENDING | SKIP
    source: str
    detail: str = ""


def map_codes_to_vgs(codes: set[str]) -> set[str]:
    """VGs whose code set intersects `codes` (spec §7 table)."""
    return {vg for vg, vg_codes in VG_CODES.items() if vg_codes & codes}


# ---------------------------------------------------------------------------
# index + structural sweep
# ---------------------------------------------------------------------------

def structural_sweep(root: Path) -> list[tuple[str, str]]:
    """build_index + full-tree resolve; [(error code, message)] — [] = clean.

    Fail-closed on the first violation (build_index) and on any unresolvable
    reference / cycle across the whole graph (build_plan(Seed.all())).
    """
    try:
        index = build_index(root)
        build_plan(index, Seed.all())
    except InstallerError as err:
        return [(err.code, str(err))]
    return []


@dataclass
class Counts:
    legacy: int
    legacy_by_kind: dict[str, int]
    dup_names: dict[str, int]  # А-1: ids carried in >1 distinct plugin, per kind
    skill_carriers: int
    unique_skills: int


def compute_counts(root: Path) -> Counts | None:
    """Metrics over the SOURCE TREE only (А-2 perimeter); None if the tree
    violates the spec so hard that build_index refuses (the sweep rows then
    carry the failure — metrics on a refused tree are meaningless).

    build_index scans: skills/ (hub), skills-canonical/, plugins/*,
    .github/instructions/, plugins/*/instructions|agents|skills|prompts,
    canon/registry.md. It never enters integrations/ or any deploy surface
    (pi mirror, ~/.agents, ~/.zcode, caches, cli/plugins/**) — exactly the
    А-2 perimeter; the numbers are source-tree-only by construction.
    """
    try:
        index = build_index(root)
    except InstallerError:
        return None
    comps = list(index.components.values())
    legacy = [c for c in comps if not c.has_passport]
    legacy_by_kind: dict[str, int] = {}
    for c in legacy:
        legacy_by_kind[c.kind] = legacy_by_kind.get(c.kind, 0) + 1
    # А-1: count ids whose carriers span >1 DISTINCT plugin dir (legacy
    # cross-plugin spread; spec §2.1 — the method the ratified baseline of
    # 22 was measured with). Cross-kind name matches are different
    # namespaces (ОВ-5) and never counted; hub/flat/.github canonical
    # duplication is sanctioned transition duplication (parity-guarded,
    # VG-09), not a duplicate.
    dup_names: dict[str, int] = {}
    for c in comps:
        plugins: set[str] = set()
        for rel in c.carriers:
            parts = rel.split("/")
            if len(parts) >= 2 and parts[0] == "plugins":
                plugins.add(parts[1])
        if len(plugins) > 1:
            dup_names[c.kind] = dup_names.get(c.kind, 0) + 1
    skill_carriers = sum(len(c.carriers) for c in comps if c.kind == "skill")
    unique_skills = sum(1 for c in comps if c.kind == "skill")
    return Counts(
        legacy=len(legacy),
        legacy_by_kind=legacy_by_kind,
        dup_names=dup_names,
        skill_carriers=skill_carriers,
        unique_skills=unique_skills,
    )


# ---------------------------------------------------------------------------
# wrapper gates
# ---------------------------------------------------------------------------

def gate_canon_pin(root: Path) -> Verdict:
    """VG-10 as a CI merge block (F1 index only warns — design §2.4/в.9)."""
    registry = root / "canon" / "registry.md"
    manifest = root / "canon" / "manifest.json"
    if not registry.is_file():
        return Verdict("VG-10", SKIP, "wrapper:canon-pin", "no canon/registry.md")
    actual = hashlib.sha256(registry.read_bytes()).hexdigest()
    if not manifest.is_file():
        return Verdict("VG-10", FAIL, "wrapper:canon-pin", "canon/manifest.json missing")
    try:
        pin = json.loads(manifest.read_text(encoding="utf-8"))
    except ValueError as e:
        return Verdict("VG-10", FAIL, "wrapper:canon-pin", f"manifest not valid JSON: {e}")
    expected = str(pin.get("sha256") or "")
    if not expected:
        return Verdict("VG-10", FAIL, "wrapper:canon-pin", "manifest has no sha256 pin")
    if actual != expected:
        return Verdict(
            "VG-10", FAIL, "wrapper:canon-pin",
            f"pin {expected} != actual {actual} — registry bytes drifted",
        )
    return Verdict("VG-10", PASS, "wrapper:canon-pin", f"sha256 {actual[:12]}… matches")


def gate_parity(root: Path) -> Verdict:
    """VG-09: byte-identity of legacy same-name copies (repo-root runs)."""
    if root.resolve() != REPO.resolve():
        return Verdict("VG-09", SKIP, "wrapper:parity", "fixture root — parity is repo-scoped")
    proc = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "check_skill_parity.py"), "--quiet"],
        capture_output=True, text=True, timeout=120,
    )
    if proc.returncode != 0:
        tail = (proc.stdout + proc.stderr).strip().splitlines()[-3:]
        return Verdict("VG-09", FAIL, "wrapper:parity", " | ".join(tail))
    return Verdict("VG-09", PASS, "wrapper:parity", "same-name copies byte-identical")


DETERMINISM_WRAPPERS = (
    "gen_registry.py",
    "gen_profile_matrix.py",
    "gen_agent_docs.py",
)


def gate_determinism(root: Path) -> Verdict:
    """VG-13: generator determinism via the --check drift gates (fallback)."""
    if root.resolve() != REPO.resolve():
        return Verdict("VG-13", SKIP, "wrapper:docs-det", "fixture root")
    for script in DETERMINISM_WRAPPERS:
        proc = subprocess.run(
            [sys.executable, str(REPO / "scripts" / script), "--check"],
            capture_output=True, text=True, timeout=300,
        )
        if proc.returncode != 0:
            tail = (proc.stdout + proc.stderr).strip().splitlines()[-3:]
            return Verdict("VG-13", FAIL, f"wrapper:{script}", " | ".join(tail))
    return Verdict("VG-13", PASS, "wrapper:docs-det", "regeneration drift-free")


def gate_legacy_ratchet(counts: Counts | None, baseline: int | None = None) -> Verdict:
    """VG-11: legacy inventory ratchet — growth of the no-passport counter.

    `baseline` overrides the fixated repo baseline (tests pin the growth
    mechanism on small fixture trees); production runs omit it.
    """
    if counts is None:
        return Verdict("VG-11", SKIP, "metric:legacy-ratchet",
                       "index refused the tree (spec violation) — see sweep rows")
    baseline = BASELINE_LEGACY_COMPONENTS if baseline is None else baseline
    if counts.legacy > baseline:
        return Verdict(
            "VG-11", FAIL, "metric:legacy-ratchet",
            f"legacy inventory grew: {counts.legacy} > baseline {baseline} "
            f"({counts.legacy_by_kind})",
        )
    return Verdict(
        "VG-11", PASS, "metric:legacy-ratchet",
        f"legacy={counts.legacy} <= baseline {baseline} (delta {counts.legacy - baseline:+d})",
    )


def gate_metrics(counts: Counts | None, baselines: dict[str, int] | None = None) -> Verdict:
    """VG-12: А-1 same-kind duplicate-name counter vs baseline (growth=fail).

    `baselines` overrides BASELINE_DUP_NAMES per kind (fixture tests pin the
    growth mechanism on small trees); production runs omit it.
    """
    if counts is None:
        return Verdict("VG-12", SKIP, "metric:guardrails",
                       "index refused the tree (spec violation) — see sweep rows")
    baselines = BASELINE_DUP_NAMES if baselines is None else baselines
    grown: list[str] = []
    kinds = sorted(set(baselines) | set(counts.dup_names))
    for kind in kinds:
        base = baselines.get(kind, 0)
        cur = counts.dup_names.get(kind, 0)
        if cur > base:
            grown.append(f"{kind}: {cur} > {base}")
    if grown:
        return Verdict("VG-12", FAIL, "metric:guardrails", "dup-name growth: " + "; ".join(grown))
    per_skill = counts.skill_carriers / counts.unique_skills if counts.unique_skills else 0.0
    return Verdict(
        "VG-12", PASS, "metric:guardrails",
        f"dup-names <= baseline per kind ({counts.dup_names or 'no duplicates'}); "
        f"copies/skill={per_skill:.2f} (target 1.0, inventory — not gated); "
        f"perimeter: source tree only (А-2)",
    )


# ---------------------------------------------------------------------------
# lane A probes
# ---------------------------------------------------------------------------

def _run_module(root: Path, module: str, *args: str, timeout: int = 300) -> subprocess.CompletedProcess:
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(root / ".fixture-home"),
        "PYTHONPATH": str(REPO),  # module lookup when cwd is a fixture root
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    return subprocess.run(
        [sys.executable, "-m", module, *args],
        cwd=str(root), env=env, capture_output=True, text=True, timeout=timeout,
    )


def parse_lane_a_rows(text: str) -> dict[str, Verdict]:
    """Parse installer.verify output rows into per-VG verdicts.

    Accepts the observed row forms (`PASS VG-01: …`, `FAIL VG-12 [CODE]: …`)
    and the spec §6.4 machine form (`VG-xx CODE: path — message`).
    """
    rows: dict[str, Verdict] = {}
    for line in text.splitlines():
        line = line.strip()
        m = LANEA_ROW_RE.match(line)
        if m:
            state, vg, code, msg = m.group(1), m.group(2), m.group(3), m.group(4)
            rows[vg] = Verdict(vg, state, "lane-a:installer.verify",
                               f"[{code}] {msg}" if code else msg)
            continue
        m = ERROR_LINE_RE.match(line)
        if m:
            vg, code = f"VG-{m.group(1)}", m.group(2)
            rows[vg] = Verdict(vg, FAIL, "lane-a:installer.verify", f"[{code}] {m.group(4)}")
    return rows


def run_lane_a_verify(root: Path) -> tuple[dict[str, Verdict], str]:
    """Run `python3 -m installer.verify --root <root>`; returns (rows, note).

    A crash or rc anomaly is NOT translated into verdicts (no rows from no
    lines) — the runner falls back to sweep/wrappers and notes the anomaly.
    Spec §6.4 breach note: while installer.verify exits 0 despite FAIL rows,
    the rows (not the rc) drive the verdicts here.
    """
    if not (root / "installer" / "verify.py").is_file():
        return {}, "entry absent (lane A Ф2 in flight)"
    proc = _run_module(root, "installer.verify", "--root", str(root))
    rows = parse_lane_a_rows(proc.stdout + proc.stderr)
    if not rows:
        return {}, (f"no verdict rows (rc={proc.returncode}) — lane A WIP? "
                    f"falling back to sweep/wrappers")
    note = f"rc={proc.returncode}"
    if proc.returncode == 0 and any(r.state == FAIL for r in rows.values()):
        note += " despite FAIL rows (spec §6.4 rc contract breached — lane A WIP)"
    return rows, note


def gate_lock_fresh(root: Path, lane_row: Verdict | None = None) -> Verdict:
    """VG-14 via `python3 -m installer.lock --check` (the agreed entry).

    The lock CLI's own rc is honored; FAIL markers in its output override a
    lying rc. Pre-CLI rail: a lock module without a __main__ guard exits 0
    silently — that state is honestly PENDING.
    """
    lock_src = root / "installer" / "lock.py"
    if not lock_src.is_file():
        if lane_row is not None:
            return lane_row
        return Verdict("VG-14", PENDING, "lane-a:installer.lock --check",
                       "installer.lock module absent")
    if "__main__" not in lock_src.read_text(encoding="utf-8", errors="replace"):
        if lane_row is not None:
            return lane_row
        return Verdict("VG-14", PENDING, "lane-a:installer.lock --check",
                       "CLI entry not implemented yet (lane A Ф2 in flight)")
    proc = _run_module(root, "installer.lock", "--check")
    out = proc.stdout + proc.stderr
    markers_fail = ("VG-14" in out and "FAIL" in out) or "STALE" in out.upper()
    if proc.returncode != 0 or markers_fail:
        tail = out.strip().splitlines()[-2:]
        return Verdict("VG-14", FAIL, "lane-a:installer.lock --check",
                       f"rc={proc.returncode}: " + " | ".join(tail))
    return Verdict("VG-14", PASS, "lane-a:installer.lock --check", "lock is fresh")


# ---------------------------------------------------------------------------
# runner
# ---------------------------------------------------------------------------

_STATE_RANK = {FAIL: 3, PASS: 2, SKIP: 1, PENDING: 0}


def _fail_priority(a: Verdict, b: Verdict) -> Verdict:
    """Highest-severity verdict wins (FAIL > PASS > SKIP > PENDING); ties
    keep the first argument's source. A FAIL merges both sources' details
    so nothing is silently dropped."""
    if a.state == FAIL or b.state == FAIL:
        return Verdict(a.vg, FAIL, f"{a.source}+{b.source}",
                       f"{a.source}: {a.detail} | {b.source}: {b.detail}")
    return a if _STATE_RANK[a.state] >= _STATE_RANK[b.state] else b


def run_gates(root: Path) -> tuple[list[Verdict], dict]:
    """Full VG-01…VG-14 table for `root` (verdicts + summary payload)."""
    sweep = structural_sweep(root)
    sweep_codes = {code for code, _ in sweep}
    sweep_fails = map_codes_to_vgs(sweep_codes)  # coarse interim attribution

    counts = compute_counts(root)
    lane_rows, lane_note = run_lane_a_verify(root)

    metrics = gate_metrics(counts)
    ratchet = gate_legacy_ratchet(counts)
    # Lane A also emits VG-11/VG-12 rows with its own metric method; VG-11/
    # VG-12 verdicts are lane B's by ownership — a disagreeing lane A row
    # is surfaced in the detail column, never silently dropped.
    for gate, lane_vg in ((ratchet, "VG-11"), (metrics, "VG-12")):
        row = lane_rows.get(lane_vg)
        if row is not None and row.state != gate.state and gate.state == PASS:
            gate.detail += f" | lane-a disagrees: {row.detail}"

    verdicts: list[Verdict] = []
    for vg in ALL_VGS:
        lane_row = lane_rows.get(vg)
        if vg in ("VG-11", "VG-12"):
            verdicts.append(ratchet if vg == "VG-11" else metrics)
        elif vg == "VG-14":
            verdicts.append(gate_lock_fresh(root, lane_row))
        elif vg == "VG-09":
            wrapper = gate_parity(root)
            if wrapper.state == SKIP:
                verdicts.append(lane_row or wrapper)
            else:
                verdicts.append(_fail_priority(
                    lane_row or Verdict(vg, PENDING, "lane-a:installer.verify", ""), wrapper))
        elif vg == "VG-10":
            wrapper = gate_canon_pin(root)
            if wrapper.state == SKIP:
                verdicts.append(lane_row or wrapper)
            else:
                verdicts.append(_fail_priority(
                    lane_row or Verdict(vg, PENDING, "lane-a:installer.verify", ""), wrapper))
        elif vg == "VG-13":
            wrapper = gate_determinism(root)
            if wrapper.state == SKIP:
                verdicts.append(lane_row or wrapper)
            else:
                verdicts.append(_fail_priority(
                    lane_row or Verdict(vg, PENDING, "lane-a:installer.verify", ""), wrapper))
        elif vg in LANE_PRIMARY:
            if lane_row is not None:
                verdicts.append(lane_row)
            elif vg in sweep_fails:
                err = next((msg for code, msg in sweep if code in VG_CODES[vg]), "")
                verdicts.append(Verdict(vg, FAIL, "f1-sweep:build_index+plan", err))
            elif vg in SWEEP_VGS:
                verdicts.append(Verdict(vg, PASS, "f1-sweep:build_index+plan",
                                        "interim: tree indexes and resolves clean "
                                        "(full verdict pending installer.verify rows)"))
            else:
                verdicts.append(Verdict(vg, PENDING, "lane-a:installer.verify",
                                        "no rows from the entry (see sweep)"))
        else:
            verdicts.append(Verdict(vg, PENDING, "lane-a:installer.verify",
                                    f"no primary source ({lane_note})"))

    summary = {
        "root": str(root),
        "lane_a_note": lane_note,
        "counts": None if counts is None else {
            "legacy": counts.legacy,
            "legacy_by_kind": counts.legacy_by_kind,
            "dup_names": counts.dup_names,
            "skill_carriers": counts.skill_carriers,
            "unique_skills": counts.unique_skills,
        },
        "sweep_errors": [f"{code}: {msg}" for code, msg in sweep],
    }
    return verdicts, summary


def render_table(verdicts: list[Verdict], summary: dict) -> str:
    lines = []
    lines.append(f"GCW Ф2 verify gates — root {summary['root']}")
    lines.append(f"generated {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    if summary.get("lane_a_note"):
        lines.append(f"lane-a: {summary['lane_a_note']}")
    lines.append("")
    lines.append(f"{'gate':<6} {'verdict':<7} {'source':<34} detail")
    for v in verdicts:
        lines.append(f"{v.vg:<6} {v.state:<7} {v.source:<34} {v.detail}")
    counts = summary.get("counts")
    lines.append("")
    if counts is None:
        lines.append("metrics: unavailable — the index refused the tree (see sweep rows)")
    else:
        lines.append(
            f"metrics: legacy={counts['legacy']} (VG-11 baseline "
            f"{BASELINE_LEGACY_COMPONENTS}), dup-names={counts['dup_names']} "
            f"(А-1 baseline {BASELINE_DUP_NAMES}), "
            f"copies/skill={counts['skill_carriers'] / counts['unique_skills']:.2f} "
            f"over {counts['unique_skills']} skills, perimeter=source tree (А-2)"
        )
    if summary["sweep_errors"]:
        lines.append("sweep errors: " + "; ".join(summary["sweep_errors"]))
    return "\n".join(lines)


def cmd_gates(args: argparse.Namespace) -> int:
    verdicts, summary = run_gates(Path(args.root).resolve())
    print(render_table(verdicts, summary))
    if args.json:
        print(json.dumps({
            "verdicts": [vars(v) for v in verdicts],
            **summary,
        }, ensure_ascii=False, indent=2))
    states = [v.state for v in verdicts]
    if FAIL in states:
        return EXIT_FAIL
    if PENDING in states and not args.allow_pending:
        return EXIT_PENDING
    return EXIT_OK


def cmd_lock_fresh(args: argparse.Namespace) -> int:
    verdict = gate_lock_fresh(Path(args.root).resolve())
    print(f"{'gate':<6} {'verdict':<7} {'source':<34} detail")
    print(f"{verdict.vg:<6} {verdict.state:<7} {verdict.source:<34} {verdict.detail}")
    if verdict.state == FAIL:
        return EXIT_FAIL
    if verdict.state == PENDING and not args.allow_pending:
        return EXIT_PENDING
    return EXIT_OK


# ---------------------------------------------------------------------------
# diff-gate
# ---------------------------------------------------------------------------

def parse_seed(text: str) -> Seed:
    """'all' | 'kind:id' | 'plugin:<name>' — ValueError on malformed input."""
    if text == "all":
        return Seed.all()
    if ":" not in text:
        raise ValueError(f"seed must be 'kind:id', 'plugin:<name>' or 'all', got {text!r}")
    kind, _, comp_id = text.partition(":")
    if kind == "plugin":
        return Seed.plugin(comp_id)
    if kind in ("skill", "instruction", "rule", "agent"):
        return Seed.component(kind, comp_id)
    raise ValueError(f"unknown seed kind {kind!r} (skill|instruction|rule|agent|plugin|all)")


def _profile_targets_placeholder(profile: str):
    """Read-only target objects over placeholder roots (no HOME resolution,
    no writes — the render never touches the engine)."""
    from installer.profiles.copilot import CopilotTargets
    from installer.profiles.pi import PiTargets
    from installer.profiles.zcode import ZcodeTargets
    if profile == "copilot":
        return CopilotTargets(home=Path("<copilot-home>")), {
            "skill": "<copilot-home>/skills/<id>/",
            "agent": "<copilot-home>/agents/<stem>.agent.md",
            "instruction": "<copilot-home>/instructions/<stem>.instructions.md",
            "prompt": "<copilot-home>/prompts/<stem>.prompt.md",
        }
    if profile == "zcode":
        return ZcodeTargets(zhome=Path("<zhome>")), {
            "skill": "<zhome>/skills/<id>/",
            "agent": "<zhome>/agents/<stem>.agent.md",
            "instruction": "<zhome>/gcw/instructions/<stem>.instructions.md",
            "prompt": "<zhome>/commands/<stem>.md",
        }
    if profile == "pi":
        return PiTargets(agents_dir=Path("<pi-agents-dir>"), agent_dir=Path("<pi-agent-dir>")), {
            "skill": "<pi-agents-dir>/skills/<id>/",
            "agent": "<pi-agents-dir>/agents/<stem>.agent.md",
        }
    raise ValueError(f"unknown profile {profile!r} (copilot|zcode|pi)")


def render_diff_gate(root: Path, seed: Seed, profile: str) -> str:
    from installer.profiles import get_profile
    index = build_index(root)
    steps = build_plan(index, seed)
    _, mapping = _profile_targets_placeholder(profile)
    seed_text = "all" if seed.kind == "all" else f"{seed.kind}:{seed.id}"
    out = []
    out.append("GCW Ф2 diff-gate — what would actually install (plan render, no writes)")
    out.append(f"generated {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    out.append(f"root: {root}")
    out.append(f"seed: {seed_text}")
    out.append(f"profile: {profile} ({get_profile(profile).__name__})")
    out.append("target layout per kind: " + "; ".join(f"{k} -> {v}" for k, v in mapping.items()))
    out.append("")
    out.append(f"{'#':>3}  {'kind:id':<40} {'version':<8} {'via':<18} {'reason':<22} source")
    comp_steps = 0
    plugin_steps = 0
    for i, step in enumerate(steps, 1):
        if step.is_plugin:
            plugin = index.plugins[step.plugin_name]
            plugin_steps += 1
            out.append(f"{i:>3}  {step.node:<40} {plugin.version:<8} "
                       f"{step.installed_via:<18} {step.reason:<22} {plugin.dir_rel}/plugin.json")
        else:
            comp = index.components[step.comp_key]
            comp_steps += 1
            version = comp.version if comp.version is not None else "registry"
            out.append(f"{i:>3}  {comp.ref:<40} {version:<8} "
                       f"{step.installed_via:<18} {step.reason:<22} {comp.source_path}")
    out.append("")
    out.append(f"plan: {len(steps)} steps ({comp_steps} components + {plugin_steps} plugins), "
               f"topo order, deterministic tie-break (kind,id)")
    out.append("this render is a report, not an install; deploy surfaces are rendered "
               "as placeholders — nothing is written")
    return "\n".join(out)


def cmd_diff_gate(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    try:
        seed = parse_seed(args.seed)
        report = render_diff_gate(root, seed, args.profile)
    except (ValueError, InstallerError) as err:
        # Malformed seed or unresolvable seed target = usage error (rc 2),
        # not a gate verdict.
        print(f"usage error: {err}", file=sys.stderr)
        return EXIT_USAGE
    print(report)
    if args.out:
        out_path = Path(args.out).resolve()
        if REPO.resolve() in out_path.parents or out_path == REPO.resolve():
            # Reports must never land in the repo (diff-gate output is not
            # committed — spec VG-09/Ф3: PR-side render, artifact stays in /tmp).
            print(f"usage error: --out must be outside the repo, got {out_path}", file=sys.stderr)
            return EXIT_USAGE
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report + "\n", encoding="utf-8")
        print(f"[diff-gate] report written to {out_path}")
    return EXIT_OK


# ---------------------------------------------------------------------------
# entry
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gcw_ci_gates",
        description="GCW hub-Ф2 CI gates (standalone; pipeline inclusion is a separate decision, CR-033)",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_gates = sub.add_parser("gates", help="run the VG-01…VG-14 gate table")
    p_gates.add_argument("--root", default=str(REPO), help="source-tree root (default: this repo)")
    p_gates.add_argument("--json", action="store_true", help="append machine-readable JSON")
    p_gates.add_argument("--allow-pending", action="store_true",
                         help="downgrade PENDING (lane A not landed) to pass-for-now")
    p_gates.set_defaults(func=cmd_gates)

    p_lock = sub.add_parser("lock-fresh", help="VG-14: gcw.lock freshness check")
    p_lock.add_argument("--root", default=str(REPO), help="source-tree root (default: this repo)")
    p_lock.add_argument("--allow-pending", action="store_true",
                        help="downgrade PENDING (lane A not landed) to pass-for-now")
    p_lock.set_defaults(func=cmd_lock_fresh)

    p_diff = sub.add_parser("diff-gate", help="render the deployment plan ('what will actually install')")
    p_diff.add_argument("--seed", default="all", help="kind:id | plugin:<name> | all (default: all)")
    p_diff.add_argument("--profile", default="copilot", choices=["copilot", "zcode", "pi"],
                        help="harness profile for the target-layout section (default: copilot)")
    p_diff.add_argument("--out", default=None,
                        help="also write the report to this path (must be outside the repo, e.g. /tmp)")
    p_diff.add_argument("--root", default=str(REPO), help="source-tree root (default: this repo)")
    p_diff.set_defaults(func=cmd_diff_gate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())

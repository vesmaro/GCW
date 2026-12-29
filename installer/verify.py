"""Verify gates VG-01..VG-14 — the machine interface of spec §7 (lane A).

Every gate is a function taking the source root and returning a
``Verdict`` (gate id, ok, code, message, path). The engine resolves
through the same checks (build_index / build_plan fail closed with the
spec's error codes), so CI and the installer trust one implementation;
legacy checks that already exist are wrapped, never re-implemented (the
citation is on each gate).

Output contract (spec §6.4 — the machine surface lane B's CI glue
parses, docked 2026-11-17):

- FAIL rows  : ``VG-xx <CODE>: <path> — <message>`` (spec §6.4 verbatim;
  path is the offending source carrier or ``-`` when the code carries no
  single carrier);
- PASS rows  : ``PASS VG-xx: <message>`` (same state-first row shape the
  glue's parser accepts as PASS; a PASS row must never match the §6.4
  error-line regex);
- exit codes : 0 only when every row is green, 1 on any FAIL (§6.4: the
  only success code is 0);
- default root: the CURRENT WORKING DIRECTORY (CI probes run the entry
  with cwd set to the tree under test; pass --root to override).

Lane B consumes this module from Makefile targets:

    python3 -m installer.verify                 # run all gates, exit 0/1
    python3 -m installer.verify --gate VG-10    # one gate
    python3 -m installer.verify --json          # machine-readable output

Gate/status notes (spec §7 + ratification):
- VG-09' parity (archcom 24.11, вариант E): per-surface parity replaces
  the cross-form parity of the 10 shared-shelf names (dead by design);
  with install state passed (--vg09-state-root + --vg09-agents-dir) the
  gate adds the ownership assert (pi write-set carries no zcode-owned
  shelf names) and consumed-foreign digest checks; the А-3 two-writers
  fixture asserts the Г-1 refusal in the test suite.
- VG-10 canon sha256 pin: CI surface = BLOCKING (strict=True default
  here); the engine's runtime dev-channel surface stays a WARNING
  (installer/index.pyVG warning); the release channel REFUSES on any
  canon divergence since Ф3 (installer.release.canon_gate_release —
  Г-3 + в.9, the spec §7 wording stays the architect's) — F-07
  surfaces split, text agreed with lane B's design §2.4/в.9.
- VG-11 is the legacy-inventory ratchet over ALL non-rule components
  without a passport (lane B's fixated method: 221 at the 2026-11-17
  branch point; the corpus carries no passports outside the rules
  registry). Growth = FAIL; the target is 0 by Ф4 (spec §8.3).
- VG-12 is the А-1/А-2 metric guardrail per the RATIFIED §2.1 method:
  А-1 counts component ids carried in >1 DISTINCT plugin dir, same-kind
  only (cross-kind name matches are different namespaces, ОВ-5); А-2
  perimeter is the source tree only (build_index never enters deploy
  surfaces — integrations/, ~/.agents, ~/.zcode, caches). The baseline
  is the Ф0 corpus measurement (docs/references/baseline-corpus-2026-11-16.json
  -> skill_duplicate_names_across_plugins = 26, moved consciously
  2026-12-10 for the ECC twinned skills (sfh 23, spec-mining 24; Ф0
  measured 22) and 2026-12-28 for the dev-org wave line B twinned skill
  (dev-self-check 25, CR-089); module constant as the
  fixture fallback). The copies/skill ratio is INVENTORY context in the
  message, deliberately NOT gated: its 2.28 Ф0 figure belongs to a
  different formula (files per unique name), and gating it against the
  multi-carrier count would red-flag every clean tree.
- VG-14 freshness: re-resolve == committed lock (installer.lock
  --check semantics; С-мех: rule freshness is semantic — CR-id present,
  Status not superseded).
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from installer.errors import (
    CONSUMED_DRIFT,
    LEGACY_NOTE,
    OWNERSHIP_CONFLICT,
    PIN_HASH,
    RENDER_DRIFT,
    SHELF_STALE,
    InstallerError,
)

REPO_DEFAULT = Path(__file__).resolve().parents[1]

# Ф0 corpus baseline (docs/references/baseline-corpus-2026-11-16.json,
# measured at cc7f168, v0.42.3; matches lane B's scripts/gcw_ci_gates.py
# fixations of 2026-11-17 — the two MUST stay numerically identical).
BASELINE_LEGACY_COMPONENTS = 228  # all non-rule components without passport (221 -> 228 2026-12-29 P8 roster wave: +6 language leaves + fullstack-integrator, non-passported tier-2 bodies; stays identical to scripts/gcw_ci_gates.py)
BASELINE_DUP_NAMES: dict[str, int] = {"skill": 26}  # А-1, §2.1 multi-plugin method (moved 22->23->24 2026-12-10 ECC waves; 24->25 2026-12-28 dev-org wave line B: dev-self-check twinned; 25->26 2026-12-29 line B P7: test-integrity promoted to shared canon, 4 plugin carriers gcw-qa/gcw-engineering/gcw-frontend/gcw-code-review; stays identical to scripts/gcw_ci_gates.py)
BASELINE_CORPUS_REL = Path("docs/references/baseline-corpus-2026-11-16.json")

# Spec §7 table: which §6.4 codes attribute to which VG (mirror of lane
# B's VG_CODES in scripts/gcw_ci_gates.py — one contract, two readers).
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

# Carrier paths live at the head of index error messages ("where: ...");
# plan/resolver errors carry kind:id refs instead.
_PATH_RE = re.compile(r"((?:skills-canonical|skills|plugins|\.github|canon|templates)/[^\s:]+)")
_REF_RE = re.compile(r"\b(skill|instruction|agent|rule|prompt):([a-z0-9][a-z0-9-]*)\b")


@dataclass
class Verdict:
    gate: str  # "VG-01" .. "VG-14"
    ok: bool
    code: str | None  # spec §6.4 code on failure; None on pass
    message: str
    path: str = ""  # offending source carrier (FAIL rows); "" = none

    def as_dict(self) -> dict:
        return {
            "gate": self.gate, "ok": self.ok, "code": self.code,
            "message": self.message, "path": self.path,
        }


def _pass(gate: str, message: str = "ok") -> Verdict:
    return Verdict(gate=gate, ok=True, code=None, message=message)


def _fail(gate: str, code: str, message: str, path: str = "") -> Verdict:
    return Verdict(gate=gate, ok=False, code=code, message=message, path=path or "-")


def format_verdict(v: Verdict) -> str:
    """The §6.4 row: FAIL = machine error line, PASS = state-first row."""
    if v.ok:
        if v.code:  # warning-grade pass (VG-10 dev-channel surface, F-07)
            return f"PASS {v.gate} [{v.code}]: {v.message}"
        return f"PASS {v.gate}: {v.message}"
    return f"{v.gate} {v.code}: {v.path or '-'} — {v.message}"


def _path_from_message(message: str, index=None) -> str:
    """Best-effort carrier path for a §6.4 FAIL row: an embedded source
    path, else the first resolvable kind:id ref's source_path, else '-'."""
    m = _PATH_RE.search(message)
    if m:
        return m.group(1)
    if index is not None:
        for ref in _REF_RE.finditer(message):
            comp = index.component(ref.group(1), ref.group(2))
            if comp is not None:
                return comp.source_path
    return "-"


def _verdict_for(gate: str, err: InstallerError, index=None) -> Verdict:
    """One §7 attribution point: a code that belongs to this gate renders
    as its FAIL row; any other code defers to the owning gate's row (the
    tree still fails closed — via that gate). This is what keeps a broken
    tree from crashing the runner with a traceback instead of VG lines."""
    if err.code in VG_CODES.get(gate, set()):
        return _fail(gate, err.code, err.message, path=_path_from_message(err.message, index))
    return _pass(gate, f"deferred: {err} (owner gate carries the FAIL row)")


def _safe_index(root: Path):
    """build_index with the InstallerError passed through (fail-closed
    codes are the gates' vocabulary)."""
    from installer.index import build_index

    return build_index(Path(root))


# ---------------------------------------------------------------------------
# VG-01..03: frontmatter validity, id-from-filename, slug pattern/limits
# (spec §7: "сужение существующих секций 1–2 verify_repo"; here one
# fail-closed scan yields all three verdicts)
# ---------------------------------------------------------------------------

def vg01_frontmatter(root: Path = REPO_DEFAULT) -> Verdict:
    """Passport validity per kind (spec §4: required fields, patterns)."""
    try:
        index = _safe_index(root)
    except InstallerError as e:
        return _verdict_for("VG-01", e)
    return _pass("VG-01", f"{len(index.components)} components scanned")


def vg02_id_from_filename(root: Path = REPO_DEFAULT) -> Verdict:
    """id identity: skill name == dir name; instruction/agent id == stem
    (spec §4.2/F-01 — engine reading is structural: the index derives id
    from the filesystem, so a mismatch is impossible by construction;
    what CAN break is a skill whose frontmatter `name` != dir name —
    the VS Code silent-fail gate; harness `name` on instruction/agent is
    display-only and never checked)."""
    from installer.frontmatter import split_frontmatter

    root = Path(root)
    try:
        index = _safe_index(root)
    except InstallerError as e:
        return _verdict_for("VG-02", e)
    offenders: list[str] = []
    for comp in index.components.values():
        if comp.kind != "skill":
            continue
        carrier = root / comp.carriers[0]
        if carrier.is_dir():
            text = (carrier / "SKILL.md").read_text(encoding="utf-8", errors="replace")
            scalars, _, _ = split_frontmatter(text)
            name = scalars.get("name")
            if name is not None and name != comp.id:
                offenders.append(f"{comp.carriers[0]}: name {name!r} != dir {comp.id!r}")
    if offenders:
        return _fail("VG-02", "SPEC-FIELD", "; ".join(offenders[:5]), path=offenders[0].split(":")[0])
    return _pass("VG-02", "skill name == dir name wherever a name is declared")


def vg03_slug_limits(root: Path = REPO_DEFAULT) -> Verdict:
    """Slug pattern + 64-char limit (spec §4.2) — enforced at index time."""
    try:
        _safe_index(root)
    except InstallerError as e:
        return _verdict_for("VG-03", e)
    return _pass("VG-03")


# ---------------------------------------------------------------------------
# VG-04..07: uniqueness, deps resolvability, acyclicity, applies-to
# ---------------------------------------------------------------------------

def vg04_unique_ids(root: Path = REPO_DEFAULT) -> Verdict:
    """NAME-DUP: two DIFFERENT components of one kind sharing an id
    (byte-identical legacy copies are legal, spec §6.2)."""
    try:
        _safe_index(root)
    except InstallerError as e:
        return _verdict_for("VG-04", e)
    return _pass("VG-04")


def vg05_deps_resolvable(root: Path = REPO_DEFAULT) -> Verdict:
    """Every `kind:id` dep exists (DEP-UNKNOWN), well-formed (DEP-FORMAT),
    never plugin-targeted (DEP-PLUGIN) — resolve(all) closes the graph."""
    from installer.plan import Seed, build_plan

    try:
        index = _safe_index(root)
    except InstallerError as e:
        return _verdict_for("VG-05", e)
    try:
        build_plan(index, Seed.all())
    except InstallerError as e:
        return _verdict_for("VG-05", e, index=index)
    return _pass("VG-05")


def vg06_acyclic_deterministic(root: Path = REPO_DEFAULT) -> Verdict:
    """DAG + deterministic topo (DEP-CYCLE with the route; spec §6.3):
    resolve(all) twice must yield identical step order."""
    from installer.plan import Seed, build_plan

    try:
        index = _safe_index(root)
        plan1 = build_plan(index, Seed.all())
        plan2 = build_plan(index, Seed.all())
    except InstallerError as e:
        return _verdict_for("VG-06", e, index=locals().get("index"))
    refs1 = [s.plugin_name if s.is_plugin else f"{s.node[0]}:{s.node[1]}" for s in plan1]
    refs2 = [s.plugin_name if s.is_plugin else f"{s.node[0]}:{s.node[1]}" for s in plan2]
    if refs1 != refs2:
        return _fail("VG-06", "PLAN-NONDETERMINISTIC", "two resolves disagreed on order")
    return _pass("VG-06", f"DAG over {len(plan1)} steps, order deterministic")


def vg07_applies_to(root: Path = REPO_DEFAULT) -> Verdict:
    """applies-to present/compilable on instructions, absent elsewhere;
    the applyTo alias is legal (К-1)."""
    try:
        _safe_index(root)
    except InstallerError as e:
        return _verdict_for("VG-07", e)
    return _pass("VG-07")


# ---------------------------------------------------------------------------
# VG-08..10: manifests, parity, canon pin
# ---------------------------------------------------------------------------

def vg08_plugin_manifests(root: Path = REPO_DEFAULT) -> Verdict:
    """Manifest rules §5.4: refs resolve (PLUGIN-REF), includes ∩ deps = ∅
    (PLUGIN-OVERLAP), exact pins (PIN-RANGE), no sha256 pins (PIN-HASH)."""
    try:
        _safe_index(root)
    except InstallerError as e:
        return _verdict_for("VG-08", e)
    return _pass("VG-08")


def vg09_parity(
    root: Path = REPO_DEFAULT,
    *,
    state_root: Path | None = None,
    pi_agents_dir: Path | None = None,
) -> Verdict:
    """VG-09' parity — restated per surface (archcom 24.11, вариант E).

    (1) Source parity (base, unchanged): byte-identical legacy copies of
        one name stay the precondition (index NAME-DUP contract) — within
        ONE profile, identical carriers render identical bytes, which is
        the per-surface parity the verdict keeps. The engine-vs-LEGACY
        byte parity itself is the Ф1 dual-run gate (wrapped, not
        re-implemented here).
    (2) Cross-FORM parity between the zcode mirror form and the pi
        canonical form of the shared-shelf names is DEAD BY DESIGN
        (verdict E: the 10 instruction-referencing names render different
        bytes per surface; zcode owns the shelf bytes, pi consumes them).
    (3) With install state supplied (API kwargs or --vg09-state-root +
        --vg09-agents-dir): the OWNERSHIP ASSERT — pi's write-set carries
        no zcode-owned shared-shelf name (E/Г-4); every pi lock
        consumed_foreign entry still hashes to the shelf bytes (the Г-6
        first slice; drift = the dedicated CONSUMED-DRIFT code, P3-2)
        AND the zcode registry record for the consumed name still hashes
        to the shelf bytes — a divergence is the dedicated SHELF-STALE
        verdict (cutover finding B, 2026-11-24: the lock pins observed
        bytes, so a stale registry is no longer misreported as consumed
        drift; post-SY-98 wording: retired-surface residue, auto-pruned
        by the next zcode-profile install — an install is no longer a
        shelf resync); pi's own shelf records
        still hash to their recorded render digest (deployed == render,
        per surface); pi's own deployed AGENTS still hash to their
        recorded render digest AND to the render oracle — since the Ф3
        decommit a FRESH legacy bridge render over the tree under test
        (installer.profiles._legacy.bridge_render; trees without the
        builder fall back to a committed integrations/pi/agents/
        snapshot, neither = fail-closed finding) (cutover finding A
        gate-hole, 2026-11-24: the skills-only surface checks made agent
        render drift invisible).
    (4) The two-writers fixture (А-3) asserts the Г-1 REFUSAL where a
        write is actually attempted — test-suite territory
        (tests/test_hub_f2_must.py), not a repo gate.
    """
    try:
        _safe_index(root)
    except InstallerError as e:
        if e.code == "NAME-DUP":  # byte divergence IS this gate's subject
            return _fail("VG-09", e.code, str(e) + " (parity doctrine: scripts/check_skill_parity.py)")
        return _verdict_for("VG-09", e)

    if (state_root is None) != (pi_agents_dir is None):
        return _fail(
            "VG-09", "VERIFY-ARGS",
            "surface checks need BOTH --vg09-state-root and --vg09-agents-dir "
            "(or neither — source-only mode)",
        )
    if state_root is None:
        return _pass("VG-09", "all same-name carriers byte-identical (index NAME-DUP contract)")

    findings = _vg09_surface_findings(Path(root), Path(state_root), Path(pi_agents_dir))
    if findings:
        # Verdict class precedence (P3-2 + cutover 2026-11-24): a real
        # ownership violation outranks everything; then render drift
        # (wrong bytes shipped to users); then the bookkeeping classes.
        # A uniform finding set keeps its own dedicated code — the codes
        # stay machine-distinguishable for triage.
        codes = {c for c, _msg in findings}
        if OWNERSHIP_CONFLICT in codes:
            code = OWNERSHIP_CONFLICT
        elif len(codes) == 1:
            code = codes.pop()
        elif RENDER_DRIFT in codes:
            code = RENDER_DRIFT
        else:
            code = CONSUMED_DRIFT
        return _fail("VG-09", code, "; ".join(msg for _c, msg in findings[:5]))
    return _pass(
        "VG-09",
        "per-surface parity holds: pi write-set carries no zcode-owned shelf "
        "names; consumed bytes match the observed-byte lock pins and the "
        "ownership registry; own shelf records and deployed agents match "
        "their recorded render digests and the fresh bridge render oracle",
    )


def _vg09_surface_findings(
    repo_root: Path, state_root: Path, pi_agents_dir: Path
) -> list[tuple[str, str]]:
    """The VG-09' surface checks over one engine state root (verdict E).

    Returns (code, message) pairs: OWNERSHIP-CONFLICT for Г-1/parity
    violations, CONSUMED-DRIFT for consumed-pin drift (P3-2), SHELF-STALE
    for a stale zcode registry record behind a consumed name (cutover
    finding B), RENDER-DRIFT for a deployed pi agent off the committed
    bridge oracle (cutover finding A gate-hole). Fail-closed on the
    registry read: a corrupt/unreadable ownership registry is a finding,
    never a pass."""
    from installer.atomic import digest_of_path
    from installer.lock import LockParseError, load as load_lock
    from installer.ownership import SURFACE_MIRROR, SURFACE_PI, Ownership

    findings: list[tuple[str, str]] = []
    try:
        own = Ownership.load(state_root / "ownership.json")
    except InstallerError as e:
        return [(OWNERSHIP_CONFLICT, f"ownership registry unreadable (Г-4, fail-closed): {e}")]
    shelf = pi_agents_dir / "skills"
    # NAME-level ownership assert (verdict E): zcode names scope to the
    # SHELF surface (P3-1, review 2026-11-24 — shared_names over the
    # mirror records under the shelf root, resolve()-normalized like the
    # pi side). A zcode skill owned ONLY in its own domain never counts:
    # pi legitimately owning the shelf slot after self-heal while the
    # zcode domain copy survives is the normal heal shape, not a
    # violation.
    zcode_names = own.shared_names(
        root=shelf, owner_profile="zcode", surface=SURFACE_MIRROR, kind="skill"
    )
    pi_owned = own.shared_names(
        root=shelf, owner_profile="pi", surface=SURFACE_PI, kind="skill"
    )
    overlap = sorted(set(pi_owned) & set(zcode_names))
    if overlap:
        findings.append(
            (
                OWNERSHIP_CONFLICT,
                "pi write-set carries zcode-owned shared-shelf names: "
                + ", ".join(overlap)
                + " — verdict E violated (pi must consume, not own)",
            )
        )
    # consumed-foreign digests (Г-6 first slice): the lock pins the bytes
    # OBSERVED at consumption time (cutover finding B), so lock-vs-shelf
    # drift stays the CONSUMED-DRIFT class; a zcode registry record that
    # no longer hashes to the shelf bytes is the separate SHELF-STALE
    # verdict (stale registry — off-engine shelf write / retired-surface
    # residue: auto-pruned by the next zcode-profile install),
    # machine-distinguishable from consumed drift.
    lock_path = state_root / "pi" / "gcw.lock"
    if lock_path.is_file():
        try:
            lock = load_lock(lock_path)
        except (LockParseError, UnicodeDecodeError) as e:
            findings.append((OWNERSHIP_CONFLICT, f"pi lock unparseable: {e}"))
            lock = None
        if lock is not None:
            for entry in lock.consumed_foreign:
                target = shelf / entry.id
                if not target.exists():
                    findings.append(
                        (
                            CONSUMED_DRIFT,
                            f"consumed-foreign skill:{entry.id} vanished from the shelf "
                            f"({target}) — consumption source missing",
                        )
                    )
                    continue
                actual = digest_of_path(target)
                if actual != entry.digest:
                    findings.append(
                        (
                            CONSUMED_DRIFT,
                            f"consumed-foreign skill:{entry.id} digest drifted: "
                            f"lock pins {entry.digest}, shelf carries {actual} (Г-6 slice)",
                        )
                    )
                reg_rec = zcode_names.get(entry.id)
                if reg_rec is not None and reg_rec.digest != actual:
                    findings.append(
                        (
                            SHELF_STALE,
                            f"shared-shelf skill:{entry.id} ownership-registry record is "
                            f"STALE: registry pins {reg_rec.digest}, shelf carries {actual} "
                            f"({reg_rec.path}) — off-engine shelf write suspected; this is "
                            "retired-surface residue (since SY-98 the zcode profile no "
                            "longer deploys the mirror): the stale record is pruned "
                            "automatically by the next zcode-profile install (records "
                            "only — running an install is no longer a shelf resync)",
                        )
                    )
    # pi's own shelf records: deployed bytes == the recorded render digest
    for rec in pi_owned.values():
        target = Path(rec.path)
        if not target.exists():
            findings.append(
                (OWNERSHIP_CONFLICT, f"pi-owned skill:{rec.id} missing from the shelf ({target})")
            )
            continue
        actual = digest_of_path(target)
        if actual != rec.digest:
            findings.append(
                (
                    OWNERSHIP_CONFLICT,
                    f"pi-owned skill:{rec.id} no longer matches its recorded render digest "
                    f"({rec.digest} != {actual}) — per-surface parity broken",
                )
            )
    # pi's own deployed agents (cutover finding A gate-hole, 2026-11-24):
    # deployed bytes == the recorded render digest AND == the render
    # oracle. Since the Ф3 decommit the oracle reference is a FRESH legacy
    # bridge render over the tree under test
    # (installer.profiles._legacy.bridge_render: the bridge's main() is
    # the independent second assembly implementation, and a fresh render
    # tracks source drift where the pre-Ф3 committed snapshot could
    # silently stale). Trees without the builder fall back to a committed
    # snapshot dir (integrations/pi/agents/ — the pre-Ф3 oracle form,
    # still how the fixture tests seed the reference); with NEITHER
    # reference available, any deployed pi agent is a fail-closed
    # RENDER-DRIFT finding — the oracle never silently skips (the
    # skills-only checks once missed 46 drifted agents with skill gates
    # green; a quiet skip here would reopen that hole).
    pi_agents = own.shared_names(
        root=pi_agents_dir, owner_profile="pi", surface=SURFACE_PI, kind="agent"
    )
    if not pi_agents:
        return findings
    bridge = repo_root / "integrations" / "pi" / "build-bridge.py"
    snapshot_dir = repo_root / "integrations" / "pi" / "agents"
    oracle_map: dict[str, bytes] | None = None
    oracle_error: str | None = None
    snapshot_mode = False
    if bridge.is_file():
        try:
            from installer.pi_bridge import bridge_render

            oracle_map = {
                name: data
                for (kind, name, _rel), data in bridge_render(repo_root).items()
                if kind == "agent"
            }
        except InstallerError as e:
            oracle_error = e.message
    elif snapshot_dir.is_dir():
        snapshot_mode = True
    for rec in sorted(pi_agents.values(), key=lambda r: r.path):
        target = Path(rec.path)
        if not target.exists():
            findings.append(
                (OWNERSHIP_CONFLICT, f"pi-owned agent:{rec.id} missing ({target})")
            )
            continue
        actual = digest_of_path(target)
        if actual != rec.digest:
            findings.append(
                (
                    OWNERSHIP_CONFLICT,
                    f"pi-owned agent:{rec.id} no longer matches its recorded render digest "
                    f"({rec.digest} != {actual}) — per-surface parity broken",
                )
            )
            continue
        if oracle_map is not None:
            expected = oracle_map.get(target.name)
            if expected is None:
                findings.append(
                    (
                        RENDER_DRIFT,
                        f"pi agent:{rec.id} has no render-oracle output "
                        f"({target.name}) — oracle coverage hole; the fresh "
                        "bridge render must cover every deployed agent",
                    )
                )
            elif expected != target.read_bytes():
                findings.append(
                    (
                        RENDER_DRIFT,
                        f"pi agent:{rec.id} drifted from the fresh bridge render "
                        f"(deployed {actual}) — render regression (cutover "
                        "finding A class); re-run the pi install and diff the render",
                    )
                )
        elif snapshot_mode:
            oracle = snapshot_dir / target.name
            if not oracle.is_file():
                findings.append(
                    (
                        RENDER_DRIFT,
                        f"pi agent:{rec.id} has no committed oracle snapshot "
                        f"({oracle}) — oracle coverage hole",
                    )
                )
                continue
            oracle_digest = digest_of_path(oracle)
            if oracle_digest != actual:
                findings.append(
                    (
                        RENDER_DRIFT,
                        f"pi agent:{rec.id} drifted from the committed oracle "
                        f"snapshot ({oracle}): deployed {actual}, oracle "
                        f"{oracle_digest} — render regression (cutover finding "
                        "A class); re-run the pi install and diff the render",
                    )
                )
        elif oracle_error is not None:
            findings.append(
                (
                    RENDER_DRIFT,
                    f"pi agent:{rec.id}: render oracle unavailable — {oracle_error}",
                )
            )
        else:
            findings.append(
                (
                    RENDER_DRIFT,
                    f"pi agent:{rec.id}: no render oracle available (no builder "
                    f"at {bridge}, no committed snapshot at {snapshot_dir}) — "
                    "failing closed, never a silent skip",
                )
            )
    return findings


def vg10_canon_sha256(root: Path = REPO_DEFAULT, *, strict: bool = True) -> Verdict:
    """Canon pin: sha256(canon/registry.md) == canon/manifest.json pin.

    Surfaces (F-07): CI = blocking (strict=True, the default here);
    engine runtime dev-channel = WARNING (index.warnings), release
    channel = REFUSED (Ф3: installer.release.canon_gate_release, Г-3 +
    в.9 — the gate runs BEFORE the plan is built, never a warning)."""
    import hashlib

    root = Path(root)
    reg = root / "canon" / "registry.md"
    man = root / "canon" / "manifest.json"
    if not reg.is_file() or not man.is_file():
        return _fail("VG-10", PIN_HASH, "canon/registry.md or canon/manifest.json missing",
                     path="canon/manifest.json")
    expected = ""
    try:
        expected = str(json.loads(man.read_text(encoding="utf-8")).get("sha256") or "")
    except (ValueError, OSError) as e:
        return _fail("VG-10", PIN_HASH, f"canon/manifest.json unreadable: {e}",
                     path="canon/manifest.json")
    actual = hashlib.sha256(reg.read_bytes()).hexdigest()
    if not expected:
        return _fail("VG-10", PIN_HASH, "canon/manifest.json carries no sha256 pin",
                     path="canon/manifest.json")
    if actual != expected:
        message = f"canon sha256 pin mismatch: manifest {expected} != actual {actual}"
        if strict:
            return _fail("VG-10", PIN_HASH, message + " — merge blocked (CI surface, F-07)",
                         path="canon/registry.md")
        return Verdict(gate="VG-10", ok=True, code=PIN_HASH,
                       message=message + " — dev-channel WARNING", path="canon/registry.md")
    return _pass("VG-10", f"canon pin verified ({actual[:12]}…)")


# ---------------------------------------------------------------------------
# VG-11..13: legacy inventory ratchet, metric guardrails, determinism
# ---------------------------------------------------------------------------

def vg11_legacy_inventory(root: Path = REPO_DEFAULT, *, baseline: int | None = None) -> Verdict:
    """Legacy inventory ratchet (spec §8.3): ALL non-rule components
    without a passport, counted with lane B's fixated method (221 at the
    2026-11-17 branch point — the corpus carries no passports outside the
    rules registry). Growth past the baseline = FAIL; LEGACY-NOTE itself
    is never an error. `baseline=None` reports the count unenforced (the
    API form; the CLI pins the repo baseline by default)."""
    try:
        index = _safe_index(root)
    except InstallerError as e:
        return _verdict_for("VG-11", e)
    legacy = [c for c in index.components.values() if not c.has_passport and c.kind != "rule"]
    by_kind: dict[str, int] = {}
    for c in legacy:
        by_kind[c.kind] = by_kind.get(c.kind, 0) + 1
    count = len(legacy)
    if baseline is None:
        return _pass("VG-11", f"legacy inventory: {count} {by_kind} (pass a pinned baseline to enforce the ratchet)")
    if count > baseline:
        return _fail(
            "VG-11", LEGACY_NOTE,
            f"legacy inventory grew: {count} > baseline {baseline} ({by_kind}) — every touched "
            "component must gain its passport in the same edit",
        )
    return _pass("VG-11", f"legacy inventory {count} <= baseline {baseline} (delta {count - baseline:+d}, target 0 by Ф4)")


def _load_baseline_dup_names(root: Path) -> dict[str, int]:
    """А-1 baseline from the Ф0 corpus measurement under `root`; the
    module constant is the fallback (fixture trees carry no docs/)."""
    path = Path(root) / BASELINE_CORPUS_REL
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        value = int(raw["counts"]["skill_duplicate_names_across_plugins"]["value"])
        return {"skill": value}
    except (OSError, ValueError, KeyError, TypeError):
        return dict(BASELINE_DUP_NAMES)


def vg12_metrics_guardrails(
    root: Path = REPO_DEFAULT,
    *,
    baselines: dict[str, int] | None = None,
) -> Verdict:
    """Metric guardrail (VG-12, ratified А-1/А-2 form):

    А-1 — per kind, count component ids carried in >1 DISTINCT plugin dir
    (spec §2.1 method; the Ф0 baseline of 22 skill names belongs to THIS
    method — the multi-carrier file count is a different formula and is
    reported as inventory context only). Cross-kind name matches are
    different namespaces (ОВ-5) and never duplicates. Growth past the
    baseline = METRIC-REGRESSION.
    А-2 — perimeter: the source tree only; build_index never enters
    deploy surfaces (integrations/, ~/.agents, ~/.zcode, caches), so the
    numbers are source-tree-only by construction.

    `baselines` overrides the per-kind baseline (fixture tests pin the
    growth mechanism on small trees); by default the baseline is read
    from the Ф0 corpus file under `root`, falling back to the module
    constant.
    """
    try:
        index = _safe_index(root)
    except InstallerError as e:
        return _verdict_for("VG-12", e)

    dup_names: dict[str, int] = {}
    for c in index.components.values():
        plugins = {
            rel.split("/")[1] for rel in c.carriers
            if rel.startswith("plugins/") and len(rel.split("/")) >= 2
        }
        if len(plugins) > 1:
            dup_names[c.kind] = dup_names.get(c.kind, 0) + 1

    if baselines is None:
        baselines = _load_baseline_dup_names(root)
    grown = [
        f"{kind}: {dup_names.get(kind, 0)} > {baselines.get(kind, 0)}"
        for kind in sorted(set(baselines) | set(dup_names))
        if dup_names.get(kind, 0) > baselines.get(kind, 0)
    ]
    skills = [c for c in index.components.values() if c.kind == "skill"]
    carriers = sum(len(c.carriers) for c in skills)
    ratio = carriers / len(skills) if skills else 0.0
    inventory = (
        f"copies/skill {ratio:.2f} over {len(skills)} skills (inventory, not gated); "
        "perimeter: source tree only (А-2)"
    )
    if grown:
        return _fail(
            "VG-12", "METRIC-REGRESSION",
            f"А-1 dup-name growth (§2.1 multi-plugin method): {'; '.join(grown)} — {inventory}",
        )
    return _pass(
        "VG-12",
        f"dup names {dup_names or 'none'} <= baseline {baselines} (А-1); {inventory}",
    )


def vg13_generator_determinism(root: Path = REPO_DEFAULT) -> Verdict:
    """Double regeneration == byte equality (Ф0, условие безопасника).

    Engine-owned generators in Ф2: the resolve plan order and the lock
    render. Legacy generators (pi-bridge, AGENTS.md render) carry their
    own Ф0 determinism proof; this gate covers the engine's share."""
    from installer.plan import Seed, build_plan
    from installer.lock import FORMAT_VERSION, GENERATOR, LockData

    try:
        index = _safe_index(root)
        plan1 = build_plan(index, Seed.all())
        plan2 = build_plan(index, Seed.all())
    except InstallerError as e:
        return _verdict_for("VG-13", e, index=locals().get("index"))
    if plan1 != plan2:
        return _fail("VG-13", "PLAN-NONDETERMINISTIC", "two resolves produced different plans")
    data = LockData(
        profile="repo",
        repo_sha="0" * 40,
        generated_at="1970-01-01T00:00:00Z",
    )
    rendered_two = [data.render(), data.render()]
    if rendered_two[0] != rendered_two[1]:
        return _fail("VG-13", "RENDER-NONDETERMINISTIC", "lock render is not stable")
    if f"generated by {GENERATOR}" not in rendered_two[0] or f"format: {FORMAT_VERSION}" not in rendered_two[0]:
        return _fail("VG-13", "RENDER-HEADER", "lock header drifted")
    return _pass("VG-13", "plan + lock render deterministic across double runs")


# ---------------------------------------------------------------------------
# VG-14: lock freshness
# ---------------------------------------------------------------------------

def vg14_lock_freshness(root: Path = REPO_DEFAULT, *, lock_path: Path | None = None) -> Verdict:
    """Re-resolve == committed lock (versions + sha256 + source_path +
    generator; С-мех: rules semantically). Machine twin:
    python3 -m installer.lock --check."""
    from installer.lock import LockParseError, check_repo_lock

    try:
        fresh, findings = check_repo_lock(Path(root), lock_path)
    except InstallerError as e:
        return _fail("VG-14", e.code, str(e), path="gcw.lock")
    except (LockParseError, UnicodeDecodeError) as e:
        return _fail("VG-14", "LOCK-UNPARSEABLE", str(e), path="gcw.lock")
    if not fresh:
        return _fail("VG-14", "LOCK-STALE", "; ".join(findings[:8]), path="gcw.lock")
    return _pass("VG-14", "committed gcw.lock matches the re-resolved source tree")


# ---------------------------------------------------------------------------
# runner
# ---------------------------------------------------------------------------

GATE_IDS = tuple(f"VG-{i:02d}" for i in range(1, 15))


def run_all(root: Path = REPO_DEFAULT, *, vg10_strict: bool = True) -> list[Verdict]:
    """All fourteen gates against one source tree (runner used by tests
    and by python3 -m installer.verify). Crash-proof by contract: a gate
    that raises anything outside its own attribution renders as a FAIL
    row — a traceback instead of a VG line breaches §6.4."""
    gates = (
        ("VG-01", vg01_frontmatter),
        ("VG-02", vg02_id_from_filename),
        ("VG-03", vg03_slug_limits),
        ("VG-04", vg04_unique_ids),
        ("VG-05", vg05_deps_resolvable),
        ("VG-06", vg06_acyclic_deterministic),
        ("VG-07", vg07_applies_to),
        ("VG-08", vg08_plugin_manifests),
        ("VG-09", vg09_parity),
        ("VG-10", vg10_canon_sha256),
        ("VG-11", vg11_legacy_inventory),
        ("VG-12", vg12_metrics_guardrails),
        ("VG-13", vg13_generator_determinism),
        ("VG-14", vg14_lock_freshness),
    )
    results: list[Verdict] = []
    for vg, fn in gates:
        try:
            v = vg10_canon_sha256(root, strict=vg10_strict) if vg == "VG-10" else fn(root)
        except InstallerError as e:  # gates attribute their own codes; this is a safety net
            v = _verdict_for(vg, e)
        except Exception as e:  # never a traceback: the VG line IS the contract
            v = _fail(vg, "GATE-CRASH", f"{type(e).__name__}: {e}")
        results.append(v)
    return results


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(
        prog="python3 -m installer.verify",
        description="VG-01..14 verify gates (spec drafts/spec-component-v1.md §7)",
    )
    ap.add_argument("--root", default=None,
                    help="source tree root (default: the current working directory — "
                         "the CI entry runs with cwd at the tree under test)")
    ap.add_argument("--gate", action="append", help="run only these gates (repeatable, e.g. --gate VG-10)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument(
        "--vg10-warn", action="store_true",
        help="VG-10 dev-channel mode (mismatch = warning, not a block; F-07 surfaces)",
    )
    ap.add_argument("--vg11-baseline", type=int, default=BASELINE_LEGACY_COMPONENTS,
                    help="legacy inventory ratchet (default: the fixated repo baseline)")
    ap.add_argument("--vg09-state-root", default=None,
                    help="engine state root for the VG-09' surface checks "
                         "(ownership assert + consumed digests; needs --vg09-agents-dir)")
    ap.add_argument("--vg09-agents-dir", default=None,
                    help="pi agents root (shelf) for the VG-09' surface checks")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve() if args.root else Path.cwd().resolve()
    selected = args.gate or list(GATE_IDS)
    unknown = [g for g in selected if g not in GATE_IDS]
    if unknown:
        print(f"unknown gates: {unknown} (known: {list(GATE_IDS)})", file=sys.stderr)
        return 2

    results: list[Verdict] = []
    for gate in selected:
        # GATE-CRASH wrapper on EVERY CLI gate incl. VG-10/VG-11 (review
        # Ф2a P3): the «traceback impossible» matrix has no holes — a gate
        # that raises outside its own attribution renders as a FAIL row.
        results.append(
            _dispatch_gate(
                gate,
                root,
                vg10_strict=not args.vg10_warn,
                vg11_baseline=args.vg11_baseline,
                vg09_state_root=args.vg09_state_root,
                vg09_agents_dir=args.vg09_agents_dir,
            )
        )

    failed = [v for v in results if not v.ok]
    if args.json:
        print(json.dumps([v.as_dict() for v in results], indent=2, ensure_ascii=False))
    else:
        for v in results:
            print(format_verdict(v))
        print(f"{len(results) - len(failed)}/{len(results)} gates green")
    return 1 if failed else 0


def _dispatch_gate(
    gate: str,
    root: Path,
    *,
    vg10_strict: bool = True,
    vg11_baseline: int = BASELINE_LEGACY_COMPONENTS,
    vg09_state_root: str | None = None,
    vg09_agents_dir: str | None = None,
) -> Verdict:
    """Single-gate dispatch for the CLI (mirrors run_all's table, incl.
    the VG-10/VG-11 kwargs and the same GATE-CRASH safety net)."""
    table = {
        "VG-01": vg01_frontmatter,
        "VG-02": vg02_id_from_filename,
        "VG-03": vg03_slug_limits,
        "VG-04": vg04_unique_ids,
        "VG-05": vg05_deps_resolvable,
        "VG-06": vg06_acyclic_deterministic,
        "VG-07": vg07_applies_to,
        "VG-08": vg08_plugin_manifests,
        "VG-09": lambda r: vg09_parity(
            r,
            state_root=Path(vg09_state_root) if vg09_state_root else None,
            pi_agents_dir=Path(vg09_agents_dir) if vg09_agents_dir else None,
        ),
        "VG-10": lambda r: vg10_canon_sha256(r, strict=vg10_strict),
        "VG-11": lambda r: vg11_legacy_inventory(r, baseline=vg11_baseline),
        "VG-12": vg12_metrics_guardrails,
        "VG-13": vg13_generator_determinism,
        "VG-14": vg14_lock_freshness,
    }
    try:
        return table[gate](root)
    except InstallerError as e:
        return _verdict_for(gate, e)
    except Exception as e:
        return _fail(gate, "GATE-CRASH", f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    sys.exit(main())

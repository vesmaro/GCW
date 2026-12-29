"""pi shared-shelf exclusions — archcom 2026-11-24, вариант E (Ф2b).

The ruling (protocol
~/.gcw/architectural-committee/2026-11-24-shared-shelf-byteform.md): on the
shared shelf ~/.agents/skills zcode owns every shared name (zcode byte
form, ownership records with the surface field); pi EXCLUDES shared names
from its write-set BEFORE render (Г-4) and consumes them from the shelf
(skip-with-consumption); own names pi deploys as usual.

Exclusions are DYNAMIC — the source is zcode's ownership records (the
surface field) on the shelf, never a static file; the legacy
exclusions.txt stays a compatible INPUT, not the truth.
SELF-HEAL: when zcode's ownership of a name disappears (uninstall), the
name drops out of the dynamic set and pi deploys it itself on the next
run. Г-4: any unavailability of the name source refuses the pi install
(fail-closed), never a silent skip.

VG-09' (verdict): per-surface parity (within one profile), ownership
assert (pi write-set carries no zcode-owned names), the А-3 two-writers
fixture asserts the Г-1 refusal — not byte equality.

POST-SY-98 (mirror retirement, owner directive 2026-12-15): the zcode
profile no longer DEPLOYS the mirror surface, so a fresh registry never
gains zcode-mirror records and the consumption scenarios below are
exercised via CRAFTED dormant records — the state of existing
registries until the record-pruning follow-up lands. The zero-record
paths (vacuous overlap, pi self-sufficiency) carry the retirement
regressions.
"""

from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TESTS = Path(__file__).resolve().parent
REPO_ROOT = TESTS.parent
FIXTURE_SUPPORT = TESTS / "fixtures" / "hub_f2" / "support.py"

_spec = importlib.util.spec_from_file_location("hub_f2_support", FIXTURE_SUPPORT)
support = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(support)

from installer import atomic  # noqa: E402
from installer.engine import RunContext  # noqa: E402
from installer.errors import (  # noqa: E402
    OWNERSHIP_CONFLICT,
    ROOT_COLLISION,
    SHELF_SOURCE,
    InstallerError,
)
from installer.lock import load as load_lock  # noqa: E402
from installer.ownership import SURFACE_PI, SURFACE_ZCODE, Ownership  # noqa: E402
from installer.plan import PlanStep, Seed  # noqa: E402
from installer.verify import vg09_parity  # noqa: E402


def engine_for(profile: str, tmp_path: Path, src: Path):
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    return support.make_engine(profile, src, state)


def shelf_of(tmp_path: Path) -> Path:
    return tmp_path / ".agents" / "skills"


def zcode_record(state: Path, comp_id: str):
    own = Ownership.load(state / "ownership.json")
    for rec in own.records.values():
        if rec.profile == "zcode" and rec.kind == "skill" and rec.id == comp_id:
            return rec
    return None


def simulate_zcode_uninstall(state: Path, zhome: Path) -> None:
    """What a zcode uninstall does: remove the deployed bytes along the
    ownership records (domain + mirror surfaces) and drop the records."""
    own = Ownership.load(state / "ownership.json")
    for rec in list(own.records.values()):
        if rec.profile != "zcode":
            continue
        atomic.remove_path(Path(rec.path))
        own.drop(Path(rec.path))
    own.save()
    if zhome.is_dir():
        import shutil

        shutil.rmtree(zhome)


def seed_dormant_mirror_slot(state: Path, shelf_root: Path, comp_id: str) -> str:
    """Craft a dormant zcode-mirror ownership record plus its shelf bytes.

    Post-SY-98 a fresh zcode run creates no mirror records; this helper
    reproduces the leftover registry state of pre-retirement machines
    (dormant records stay until the pruning follow-up), which is the
    input the consumption machinery below still must serve."""
    state.mkdir(parents=True, exist_ok=True)
    slot = shelf_root / comp_id
    slot.mkdir(parents=True, exist_ok=True)
    (slot / "SKILL.md").write_text(
        f"---\nname: {comp_id}\n---\n\nzcode form\n", encoding="utf-8"
    )
    digest = atomic.digest_of_path(slot)
    own = Ownership.load(state / "ownership.json")
    own.adopt(
        slot,
        profile="zcode",
        surface="mirror",
        kind="skill",
        comp_id=comp_id,
        digest=digest,
        installed_via="standalone",
    )
    own.save()
    return digest


# ---------------------------------------------------------------------------
# skip-with-consumption (E/Г-4)
# ---------------------------------------------------------------------------


def test_pi_consumes_zcode_owned_skill(tmp_path):
    """A dormant zcode mirror record owns dep-skill on the shelf (the
    pre-retirement registry state) -> pi does not render or write it;
    the shelf bytes stay zcode's; the run reports the consumption."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    rec = zcode_record(state, "dep-skill")
    assert rec is not None and rec.surface == "mirror"

    outcome = engine_for("pi", tmp_path, src).install(Seed.all())
    assert any("skill:dep-skill" in line for line in outcome.consumed_foreign)
    assert not any("dep-skill" in line and "consumed" not in line for line in outcome.installed)
    # the shelf bytes are still zcode's (the record digest is untouched)
    assert zcode_record(state, "dep-skill").digest == rec.digest
    assert atomic.digest_of_path(shelf_of(tmp_path) / "dep-skill") == rec.digest


def test_pi_lock_records_consumed_foreign(tmp_path):
    """The pi lock carries the consumed-foreign class: id, the owner's
    digest, owner profile + surface — bookkeeping, not ownership."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    rec = zcode_record(state, "dep-skill")
    engine_for("pi", tmp_path, src).install(Seed.all())

    lock = load_lock(state / "pi" / "gcw.lock")
    entries = [c for c in lock.consumed_foreign if c.id == "dep-skill"]
    assert len(entries) == 1
    entry = entries[0]
    assert entry.kind == "skill"
    assert entry.digest == rec.digest
    assert entry.owner == "zcode"
    assert entry.owner_surface == "mirror"
    assert entry.consumed_at
    # the component stays in components[] (Г-2 plugin-member integrity)
    assert ("skill", "dep-skill") in lock.component_map()


def test_pi_owns_no_record_for_consumed_name(tmp_path):
    """The consumed name has NO pi ownership record: pi did not write the
    path; uninstall semantics must never remove it via pi."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    engine_for("pi", tmp_path, src).install(Seed.all())
    own = Ownership.load(state / "ownership.json")
    pi_skills = [r for r in own.records.values() if r.profile == "pi" and r.kind == "skill"]
    assert all(r.id != "dep-skill" for r in pi_skills)
    # and the zcode record survived the pi run untouched
    assert zcode_record(state, "dep-skill") is not None


def test_pi_without_zcode_installs_everything(tmp_path):
    """No zcode -> the dynamic exclusion set is empty -> pi is fully
    self-sufficient (the machine-without-zcode canon)."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    outcome = engine_for("pi", tmp_path, src).install(Seed.all())
    assert outcome.consumed_foreign == []
    assert (shelf_of(tmp_path) / "dep-skill" / "SKILL.md").is_file()
    own = Ownership.load(state / "ownership.json")
    assert any(
        r.profile == "pi" and r.id == "dep-skill" and r.surface == SURFACE_PI
        for r in own.records.values()
    )
    lock = load_lock(state / "pi" / "gcw.lock")
    assert lock.consumed_foreign == []


def test_consumed_set_is_dynamic_not_static(tmp_path):
    """The exclusion set follows the OWNERSHIP state, not any file: pi
    installs its own names; later a dormant zcode mirror record appears
    on the shelf (pre-retirement registry state) -> the next pi run
    consumes it, with no static-list change in between."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    pengine = engine_for("pi", tmp_path, src)
    pengine.install(Seed.component("skill", "base-skill"))
    assert not (shelf_of(tmp_path) / "dep-skill").exists()

    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    outcome = pengine.install(Seed.all())
    assert any("skill:dep-skill" in line for line in outcome.consumed_foreign)
    lock = load_lock(state / "pi" / "gcw.lock")
    assert any(c.id == "dep-skill" for c in lock.consumed_foreign)


# ---------------------------------------------------------------------------
# Г-4: fail-closed name source
# ---------------------------------------------------------------------------


def test_g4_corrupt_registry_refuses_pi_mutating_and_dry_run(tmp_path):
    """A corrupt ownership registry refuses the pi run — the mutating run
    AND the dry-run plan stage — and leaves zero trace on the surfaces."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    state.mkdir()
    (state / "ownership.json").write_text("{not json", encoding="utf-8")
    pengine = engine_for("pi", tmp_path, src)
    with pytest.raises(InstallerError) as e:
        pengine.install(Seed.all())
    assert e.value.code == OWNERSHIP_CONFLICT
    with pytest.raises(InstallerError):
        pengine.install(Seed.all(), dry_run=True)
    assert not (shelf_of(tmp_path) / "dep-skill").exists(), "the refusal must leave no trace"


def test_g4_missing_registry_object_refuses(tmp_path):
    """begin_run without the ownership object is an integration defect:
    SHELF-SOURCE refusal, never an empty-exclusion silent fallback."""
    src = support.make_source(tmp_path, history=False)
    from installer.profiles import resolve_targets
    from installer.profiles.pi import PiProfile

    targets = resolve_targets(
        "pi",
        agents_dir=str(tmp_path / ".agents"),
        agent_dir=str(tmp_path / ".pi-agent"),
        source_root=src,
    )
    ctx = RunContext(index=engine_for("pi", tmp_path, src).index(), source_root=src, repo_canonical="x")
    with pytest.raises(InstallerError) as e:
        PiProfile().begin_run(ctx, targets)
    assert e.value.code == SHELF_SOURCE


# ---------------------------------------------------------------------------
# self-heal (С-мех-E): uninstall zcode -> pi puts the name back
# ---------------------------------------------------------------------------


def test_self_heal_after_zcode_uninstall(tmp_path):
    """A dormant zcode mirror record owns -> pi consumes -> the record is
    uninstalled -> the name drops out of the dynamic exclusions -> the
    next pi run deploys it itself (pi form, pi ownership record), and the
    lock stops listing it as consumed."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    engine_for("pi", tmp_path, src).install(Seed.all())
    lock = load_lock(state / "pi" / "gcw.lock")
    assert any(c.id == "dep-skill" for c in lock.consumed_foreign)

    simulate_zcode_uninstall(state, tmp_path / ".zcode")
    assert not (shelf_of(tmp_path) / "dep-skill").exists()

    outcome = engine_for("pi", tmp_path, src).install(Seed.all())
    assert outcome.consumed_foreign == [], "no zcode ownership left -> nothing to consume"
    assert (shelf_of(tmp_path) / "dep-skill" / "SKILL.md").is_file()
    own = Ownership.load(state / "ownership.json")
    assert any(
        r.profile == "pi" and r.id == "dep-skill" and r.surface == SURFACE_PI
        for r in own.records.values()
    )
    lock = load_lock(state / "pi" / "gcw.lock")
    assert not any(c.id == "dep-skill" for c in lock.consumed_foreign)


def test_self_heal_is_deterministic_across_runs(tmp_path):
    """After the heal, a repeat pi run is a no-churn run (own bytes in
    place) — the self-heal does not flap between forms."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    engine_for("pi", tmp_path, src).install(Seed.all())
    simulate_zcode_uninstall(state, tmp_path / ".zcode")
    pengine = engine_for("pi", tmp_path, src)
    pengine.install(Seed.all())
    digest = atomic.digest_of_path(shelf_of(tmp_path) / "dep-skill")
    outcome = pengine.install(Seed.all())
    assert outcome.consumed_foreign == []
    assert atomic.digest_of_path(shelf_of(tmp_path) / "dep-skill") == digest
    assert any("dep-skill" in line for line in outcome.skipped_no_churn)


# ---------------------------------------------------------------------------
# legacy exclusions.txt — a compatible INPUT, not the truth
# ---------------------------------------------------------------------------


def test_legacy_exclusions_txt_still_honored(tmp_path):
    """The static legacy skip-set keeps working: a listed name is skipped
    ("native pi skill wins") but is NOT consumed-foreign (no zcode
    ownership -> no consumption record)."""
    src = support.make_source(tmp_path, history=False)
    excl = src / "integrations" / "pi" / "exclusions.txt"
    excl.parent.mkdir(parents=True, exist_ok=True)
    excl.write_text("# native wins\nhelper-skill\n", encoding="utf-8")
    state = tmp_path / "state"
    outcome = engine_for("pi", tmp_path, src).install(Seed.all())
    assert not (shelf_of(tmp_path) / "helper-skill").exists()
    assert not any("helper-skill" in line for line in outcome.consumed_foreign)
    lock = load_lock(state / "pi" / "gcw.lock")
    assert not any(c.id == "helper-skill" for c in lock.consumed_foreign)
    # names outside the legacy list install normally
    assert (shelf_of(tmp_path) / "dep-skill" / "SKILL.md").is_file()


def test_legacy_and_dynamic_intersection_single_record(tmp_path):
    """A name both legacy-listed and zcode-owned resolves to ONE
    consumed-foreign record (the dynamic truth wins, no double bookkeeping)."""
    src = support.make_source(tmp_path, history=False)
    excl = src / "integrations" / "pi" / "exclusions.txt"
    excl.parent.mkdir(parents=True, exist_ok=True)
    excl.write_text("# native wins\ndep-skill\n", encoding="utf-8")
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    outcome = engine_for("pi", tmp_path, src).install(Seed.all())
    entries = [line for line in outcome.consumed_foreign if "dep-skill" in line]
    assert len(entries) == 1, "one name, one consumption record"
    lock = load_lock(state / "pi" / "gcw.lock")
    assert [c.id for c in lock.consumed_foreign if c.id == "dep-skill"] == ["dep-skill"]
    assert lock.consumed_foreign[0].owner == "zcode"


# ---------------------------------------------------------------------------
# А-3 two-writers fixture — verdict E shape
# ---------------------------------------------------------------------------


def test_a3_equal_bytes_zcode_then_pi_consumes(tmp_path):
    """Order zcode-record->pi, EQUAL bytes: pi does not attempt the write
    at all — the name is excluded from the write-set before render
    (consumption), not an ownership arbitration skip. The zcode side of
    the pair is a dormant mirror record (post-SY-98 fixtures)."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    outcome = engine_for("pi", tmp_path, src).install(Seed.component("skill", "dep-skill"))
    assert outcome.consumed_foreign, "pi must consume the zcode-owned name"
    assert outcome.skipped_foreign == [], "the write is never attempted (E, Г-4)"
    assert (shelf_of(tmp_path) / "dep-skill" / "SKILL.md").is_file()


def test_a3_equal_bytes_pi_then_zcode_domain_only(tmp_path):
    """Order pi->zcode, EQUAL source bytes, after the mirror retirement
    (SY-98): zcode has no shelf write anymore — it deploys its own domain
    and leaves pi's slot byte-identical; the old foreign-equal mirror
    skip is structurally unreachable."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    engine_for("pi", tmp_path, src).install(Seed.component("skill", "dep-skill"))
    shelf_digest = atomic.digest_of_path(shelf_of(tmp_path) / "dep-skill")
    outcome = engine_for("zcode", tmp_path, src).install(Seed.component("skill", "dep-skill"))
    assert outcome.rolled_back == [], "no shared root: no writer collision"
    assert outcome.skipped_foreign == [] and outcome.consumed_foreign == []
    assert (tmp_path / ".zcode" / "skills" / "dep-skill" / "SKILL.md").is_file()
    assert atomic.digest_of_path(shelf_of(tmp_path) / "dep-skill") == shelf_digest, (
        "zcode must leave pi's slot byte-identical (SY-98)"
    )


def test_a3_unequal_bytes_zcode_then_pi_consumes_no_write(tmp_path):
    """Order dormant-zcode-record->pi, UNEQUAL bytes (v2 mutation): the
    old hard Г-1 refusal here is replaced by skip-with-consumption — pi
    never reaches the write, the shelf keeps the record's bytes."""
    src = support.make_source(tmp_path, history=True)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "base-skill")
    before = support.ownership_digests(state, "zcode")
    support.mutate_v2(src)  # base-skill bytes change
    outcome = engine_for("pi", tmp_path, src).install(Seed.component("skill", "base-skill"))
    assert outcome.consumed_foreign, "pi consumes the shelf instead of writing"
    after = support.ownership_digests(state, "zcode")
    assert after == before, "zcode bytes intact"
    mirror_key = [p for p in before if p.endswith(".agents/skills/base-skill")][0]
    assert atomic.digest_of_path(tmp_path / ".agents" / "skills" / "base-skill") == before[mirror_key], (
        "the shelf carries zcode's v1 bytes, not pi's render"
    )


def test_a3_unequal_bytes_pi_then_zcode_domain_only(tmp_path):
    """Order pi->zcode, UNEQUAL bytes, after the mirror retirement
    (SY-98): the Г-1 refusal on the shelf write is structurally
    unreachable — zcode deploys v2 into its own domain and never attempts
    the shelf write, so pi's v1 slot stays byte-identical (no mirror
    resurrection; the incident #100 class cannot recur through this
    path)."""
    src = support.make_source(tmp_path, history=True)
    state = tmp_path / "state"
    engine_for("pi", tmp_path, src).install(Seed.component("skill", "base-skill"))
    before = support.ownership_digests(state, "pi")
    shelf_bytes = (shelf_of(tmp_path) / "base-skill" / "SKILL.md").read_bytes()
    support.mutate_v2(src)
    outcome = engine_for("zcode", tmp_path, src).install(Seed.component("skill", "base-skill"))
    assert outcome.rolled_back == []
    assert support.ownership_digests(state, "pi") == before, "pi ownership untouched"
    assert (shelf_of(tmp_path) / "base-skill" / "SKILL.md").read_bytes() == shelf_bytes, (
        "the shelf keeps pi's v1 bytes (zcode never writes it)"
    )
    assert (tmp_path / ".zcode" / "skills" / "base-skill" / "SKILL.md").is_file()


# ---------------------------------------------------------------------------
# VG-09' — per-surface parity + ownership assert
# ---------------------------------------------------------------------------


def test_vg09_surface_checks_pass_after_dual_install(tmp_path):
    """zcode+pi installed (post-SY-98: the zcode leg is domain-only, the
    registry holds ZERO zcode-mirror records): the shared-shelf ownership
    assert passes VACUOUSLY on the empty mirror record set, the consumed
    leg is empty, own pi records match their recorded render digests."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    engine_for("zcode", tmp_path, src).install(Seed.all())
    engine_for("pi", tmp_path, src).install(Seed.all())
    # SY-98: a fresh zcode registry carries no mirror records at all
    own = Ownership.load(state / "ownership.json")
    assert not any(
        r.profile == "zcode" and r.surface == "mirror" for r in own.records.values()
    )
    # Ф3: the render-oracle leg needs a reference — fixture trees carry no
    # builder, so the committed-snapshot fallback applies (seeded here).
    _seed_agent_oracle(src, tmp_path / ".agents")
    v = vg09_parity(src, state_root=state, pi_agents_dir=tmp_path / ".agents")
    assert v.ok, f"VG-09' must pass on the E-compliant state: {v.message}"


def test_vg09_slot_replacement_by_pi_is_not_violation(tmp_path):
    """P3-1 (review 2026-11-24): the ownership assert scopes zcode names
    to the SHELF surface. When pi replaces the shelf slot (adopt-overwrite
    of the resolved key) while zcode keeps ONLY its own-domain copy, that
    is the self-heal shape — the pre-fix check false-flagged it via the
    domain record. The name-overlap assert itself stays as defense-in-depth
    for anomalous registry FILES: post-P2-1 a path-keyed registry cannot
    represent pi+ zcode claims on one resolved slot, so the coexistence
    shape is unrepresentable in-memory."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    engine_for("pi", tmp_path, src).install(Seed.all())
    # craft the replacement: pi takes over the resolved shelf slot
    own = Ownership.load(state / "ownership.json")
    rec = zcode_record(state, "dep-skill")
    own.adopt(
        Path(rec.path),
        profile="pi",
        surface=SURFACE_PI,
        kind="skill",
        comp_id="dep-skill",
        digest=rec.digest,
        installed_via="standalone",
    )
    own.save()
    own2 = Ownership.load(state / "ownership.json")
    assert not any(
        r.profile == "zcode" and r.surface == "mirror" and r.id == "dep-skill"
        for r in own2.records.values()
    ), "the mirror slot record was replaced by the pi record"
    _seed_agent_oracle(src, tmp_path / ".agents")  # Ф3 oracle leg reference
    v = vg09_parity(src, state_root=state, pi_agents_dir=tmp_path / ".agents")
    assert v.ok, f"self-heal shape must stay green: {v.message}"


def test_vg09_consumed_digest_drift_detected(tmp_path):
    """Tampered or vanished shelf bytes fail the consumed-foreign digest
    check (the Г-6 first slice) — consumption is verified, not assumed."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    engine_for("pi", tmp_path, src).install(Seed.all())
    _seed_agent_oracle(src, tmp_path / ".agents")  # keep the test on-subject
    target = shelf_of(tmp_path) / "dep-skill" / "SKILL.md"
    target.write_bytes(target.read_bytes() + b"\n<!-- drifted -->\n")
    v = vg09_parity(src, state_root=state, pi_agents_dir=tmp_path / ".agents")
    assert not v.ok and "digest drifted" in v.message

    import shutil

    shutil.rmtree(shelf_of(tmp_path) / "dep-skill")
    v2 = vg09_parity(src, state_root=state, pi_agents_dir=tmp_path / ".agents")
    assert not v2.ok and "vanished from the shelf" in v2.message


def test_vg09_args_pair_required(tmp_path):
    """Surface checks need BOTH the state root and the pi agents root —
    a half-specified call is a typed refusal, not a silent source scan."""
    src = support.make_source(tmp_path, history=False)
    v = vg09_parity(src, state_root=tmp_path / "state")
    assert not v.ok and "VERIFY-ARGS" == v.code
    v2 = vg09_parity(src, pi_agents_dir=tmp_path / ".agents")
    assert not v2.ok and "VERIFY-ARGS" == v2.code


# ---------------------------------------------------------------------------
# update flow with consumption
# ---------------------------------------------------------------------------


def test_pi_update_after_zcode_prune_self_heals(tmp_path):
    """update() over a consuming pi, post prune-tail (SY-98): a zcode run —
    even a single-component update — converges its dormant mirror records
    away (RECORDS ONLY: the dormant shelf bytes stay), so the name drops
    out of the exclusion set and the next pi update no longer consumes —
    pi deploys its own form (self-heal). Consumption was stable only for
    as long as the record lived; the prune ends the transitional state
    monotonically, and the shelf slot changes hands honestly (backup +
    swap along Г-1, no foreign bytes overwritten blindly)."""
    src = support.make_source(tmp_path, history=True)
    state = tmp_path / "state"
    dormant = seed_dormant_mirror_slot(state, shelf_of(tmp_path), "base-skill")
    pengine = engine_for("pi", tmp_path, src)
    pengine.install(Seed.all())
    assert atomic.digest_of_path(shelf_of(tmp_path) / "base-skill") == dormant, (
        "pi never writes the consumed name; the shelf keeps the dormant bytes"
    )
    lock = load_lock(state / "pi" / "gcw.lock")
    assert any(c.id == "base-skill" for c in lock.consumed_foreign)

    support.mutate_v2(src)  # a new generation exists in the source...
    outcome = engine_for("zcode", tmp_path, src).install(Seed.component("skill", "base-skill"))
    assert any(
        "skill:base-skill" in line and "surface mirror" in line
        for line in outcome.pruned_retired
    ), f"the zcode run must prune the dormant record: {outcome.pruned_retired}"
    rec = zcode_record(state, "base-skill")
    assert rec is not None and rec.surface == SURFACE_ZCODE, (
        "only the zcode-domain record remains (mirror records are retired)"
    )
    # records only: the dormant shelf slot keeps the zcode bytes
    assert atomic.digest_of_path(shelf_of(tmp_path) / "base-skill") == dormant

    from installer.maintenance import update

    report = update(pengine)
    assert report.outcome is not None
    assert not any("base-skill" in line for line in report.outcome.consumed_foreign), (
        "the pruned record no longer feeds pi's exclusions"
    )
    # self-heal: pi deploys its own form to the shelf slot
    assert atomic.digest_of_path(shelf_of(tmp_path) / "base-skill") != dormant
    own = Ownership.load(state / "ownership.json")
    assert any(
        r.profile == "pi" and r.id == "base-skill" and r.surface == SURFACE_PI
        for r in own.records.values()
    )
    lock = load_lock(state / "pi" / "gcw.lock")
    assert not any(c.id == "base-skill" for c in lock.consumed_foreign)


# ---------------------------------------------------------------------------
# P2-1 (review 2026-11-24): path-spelling normalization
#
# NOTE(Ф3) P2-2 fast-follow: the TOCTOU window of the shelf read (pi reads
# the exclusions inside its own mutex; a parallel zcode run may mutate the
# shelf AFTER the read) is closed OPERATIONALLY by canon Г-5 (sequential
# installer runs) and is deliberately NOT covered by a race fixture here —
# such a fixture would only pin today's scheduling, not the Ф3 engine-side
# fix. The TODO(Ф3) marker lives at the read site (installer/profiles/pi.py,
# begin_run).
# ---------------------------------------------------------------------------


def test_p2_1_records_under_divergent_spelling_still_consume(tmp_path):
    """P2-1: a PRE-FIX registry holding a zcode mirror record under a
    symlink-alias spelling of the shelf — load() normalizes the keys and
    the resolved prefix comparison still projects the record, so pi
    consumes instead of writing (the raw-string comparison silently
    missed this; the engine's F-04 ancestor gate forbids deploys through
    symlink spellings, so the divergence enters via legacy records /
    foreign tools / bind-mount spellings, and the registry is where it
    must be healed)."""
    import json

    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    shelf = shelf_of(tmp_path)
    (shelf / "dep-skill").mkdir(parents=True)
    (shelf / "dep-skill" / "SKILL.md").write_text(
        "---\nname: dep-skill\n---\n\nzcode form\n", encoding="utf-8"
    )
    digest = atomic.digest_of_path(shelf / "dep-skill")
    alias = tmp_path / "agents-alias"  # alias spelling of the agents root
    alias.symlink_to(tmp_path / ".agents")
    reg = {
        "version": 1,
        "records": [
            {
                "path": str(alias / "skills" / "dep-skill"),
                "profile": "zcode",
                "surface": "mirror",
                "kind": "skill",
                "id": "dep-skill",
                "digest": digest,
                "installed_at": "2026-11-24T00:00:00Z",
                "installed_via": "standalone",
            }
        ],
    }
    (state / "ownership.json").write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")

    outcome = engine_for("pi", tmp_path, src).install(Seed.all())
    assert any("skill:dep-skill" in line for line in outcome.consumed_foreign)
    assert atomic.digest_of_path(shelf / "dep-skill") == digest, "shelf bytes untouched"
    own = Ownership.load(state / "ownership.json")
    assert not any(
        r.profile == "pi" and r.id == "dep-skill" for r in own.records.values()
    ), "pi must not own the consumed name"
    rec = next(r for r in own.records.values() if r.id == "dep-skill")
    assert rec.path == str(shelf / "dep-skill"), "the normalized key persists on save"


def test_p2_1_guard_refuses_unresolvable_shelf_divergence(tmp_path):
    """P2-1 guard: the registry holds zcode mirror-surface skill records
    but NONE resolve under pi's shelf prefix (the resolve() cannot unify a
    bind-mount alias like /run/host/... vs /home/...) — SHELF-SOURCE
    refusal, never a silently empty exclusion set, and zero trace on the
    shelf."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    foreign_shelf = tmp_path / "run-host-home" / ".agents" / "skills"
    (foreign_shelf / "dep-skill").mkdir(parents=True)
    (foreign_shelf / "dep-skill" / "SKILL.md").write_text(
        "---\nname: dep-skill\n---\n\nzcode form under a divergent spelling\n",
        encoding="utf-8",
    )
    own = Ownership.load(state / "ownership.json")
    own.adopt(
        foreign_shelf / "dep-skill",
        profile="zcode",
        surface="mirror",
        kind="skill",
        comp_id="dep-skill",
        digest="sha256:fixture",
        installed_via="standalone",
    )
    own.save()
    with pytest.raises(InstallerError) as e:
        engine_for("pi", tmp_path, src).install(Seed.all())
    assert e.value.code == SHELF_SOURCE
    assert "dep-skill" in e.value.message
    assert not (shelf_of(tmp_path) / "dep-skill").exists(), "the refusal leaves no trace"


def test_p2_1_partial_divergence_still_consumes(tmp_path):
    """P2-1 guard scope: it fires only when NONE of the zcode mirror
    records matched. With one record under the shelf (consumed) and one
    under an unresolvable spelling elsewhere, the run proceeds and the
    matched name is still consumed, never written by pi."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    foreign_shelf = tmp_path / "run-host-home" / ".agents" / "skills"
    (foreign_shelf / "ghost-skill").mkdir(parents=True)
    (foreign_shelf / "ghost-skill" / "SKILL.md").write_text(
        "---\nname: ghost-skill\n---\n\nelsewhere\n", encoding="utf-8"
    )
    own = Ownership.load(state / "ownership.json")
    own.adopt(
        foreign_shelf / "ghost-skill",
        profile="zcode",
        surface="mirror",
        kind="skill",
        comp_id="ghost-skill",
        digest="sha256:fixture",
        installed_via="standalone",
    )
    own.save()
    outcome = engine_for("pi", tmp_path, src).install(Seed.all())
    assert any("skill:dep-skill" in line for line in outcome.consumed_foreign)
    assert atomic.digest_of_path(shelf_of(tmp_path) / "dep-skill") == zcode_record(
        state, "dep-skill"
    ).digest


def test_p2_1_shared_names_resolves_both_sides(tmp_path):
    """Unit: shared_names() resolves the root prefix AND the record path,
    so divergent spellings of one physical shelf still project (both
    directions — resolve() is symmetric)."""
    real = tmp_path / "real-shelf"
    real.mkdir(parents=True)
    (real / "dep-skill").mkdir()
    agents = tmp_path / ".agents"
    agents.mkdir()
    shelf = agents / "skills"
    shelf.symlink_to(real)
    own = Ownership()
    own.adopt(
        real / "dep-skill",
        profile="zcode",
        surface="mirror",
        kind="skill",
        comp_id="dep-skill",
        digest="sha256:x",
        installed_via="standalone",
    )
    got = own.shared_names(root=shelf, owner_profile="zcode", surface="mirror")
    assert set(got) == {"dep-skill"}


# ---------------------------------------------------------------------------
# P3-1/P3-2/P3-3 (review 2026-11-24)
# ---------------------------------------------------------------------------


def test_p3_1_domain_only_zcode_copy_is_not_violation(tmp_path):
    """P3-1 end-to-end — post-SY-98 this is the DEFAULT geometry: zcode
    keeps a name ONLY in its own domain (the mirror surface is retired,
    fresh runs write no mirror records), pi owns the shelf slot itself —
    the scoped ownership assert stays green; the pre-fix all-surfaces
    zcode_names set would false-flag exactly this state."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    engine_for("zcode", tmp_path, src).install(Seed.component("skill", "dep-skill"))
    engine_for("pi", tmp_path, src).install(Seed.all())
    own = Ownership.load(state / "ownership.json")
    assert not any(
        r.profile == "zcode" and r.surface == "mirror" for r in own.records.values()
    ), "SY-98: a fresh zcode run writes no mirror records"
    assert any(
        r.profile == "pi" and r.id == "dep-skill" and r.surface == SURFACE_PI
        for r in own.records.values()
    ), "pi owns the shelf slot itself"
    _seed_agent_oracle(src, tmp_path / ".agents")  # Ф3 oracle leg reference
    v = vg09_parity(src, state_root=state, pi_agents_dir=tmp_path / ".agents")
    assert v.ok, f"domain-only zcode copy must not flag the shelf slot: {v.message}"


def test_p3_2_consumed_drift_is_distinguishable(tmp_path):
    """P3-2: consumed-foreign drift (digest or vanish) reports the dedicated
    CONSUMED-DRIFT code; an ownership-class finding keeps
    OWNERSHIP-CONFLICT (precedence when both appear)."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    engine_for("pi", tmp_path, src).install(Seed.all())
    _seed_agent_oracle(src, tmp_path / ".agents")  # keep the codes on-subject
    target = shelf_of(tmp_path) / "dep-skill" / "SKILL.md"
    target.write_bytes(target.read_bytes() + b"\n<!-- drifted -->\n")
    v = vg09_parity(src, state_root=state, pi_agents_dir=tmp_path / ".agents")
    assert not v.ok and v.code == "CONSUMED-DRIFT"
    assert "digest drifted" in v.message

    import shutil

    shutil.rmtree(shelf_of(tmp_path) / "dep-skill")
    v2 = vg09_parity(src, state_root=state, pi_agents_dir=tmp_path / ".agents")
    assert not v2.ok and v2.code == "CONSUMED-DRIFT"
    assert "vanished from the shelf" in v2.message

    # the ownership/parity class keeps its own code (precedence over drift)
    own = Ownership.load(state / "ownership.json")
    rec = zcode_record(state, "dep-skill")
    own.adopt(
        shelf_of(tmp_path) / "dep-skill",
        profile="pi",
        surface=SURFACE_PI,
        kind="skill",
        comp_id="dep-skill",
        digest=rec.digest if rec else "sha256:x",
        installed_via="standalone",
    )
    own.save()
    v3 = vg09_parity(src, state_root=state, pi_agents_dir=tmp_path / ".agents")
    assert not v3.ok and v3.code == "OWNERSHIP-CONFLICT"


def test_p3_3_g1_refusal_hints_resolution(tmp_path):
    """P3-3: the Г-1 refusal message names the resolution path — the
    post-self-heal ownership cause and the reclaim options. Post-SY-98
    the shared-root geometry is retired, so the guard is exercised
    through a crafted foreign record on a zcode-domain path (the engine
    contract is geometry-independent: any write over another profile's
    unequal record refuses)."""
    src = support.make_source(tmp_path, history=True)
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    own = Ownership.load(state / "ownership.json")
    own.adopt(
        tmp_path / ".zcode" / "skills" / "base-skill",
        profile="pi",
        surface=SURFACE_PI,
        kind="skill",
        comp_id="base-skill",
        digest="sha256:fixture",
        installed_via="standalone",
    )
    own.save()
    support.mutate_v2(src)
    with pytest.raises(InstallerError) as e:
        engine_for("zcode", tmp_path, src).install(Seed.component("skill", "base-skill"))
    # D-MH1 G1: the root-collision preflight refuses BEFORE any mutation —
    # the same writer collision, caught one stage earlier (fail-closed).
    assert e.value.code == ROOT_COLLISION
    assert "never write over another profile's root" in e.value.message
    # P3-3 (preserved at the Г-1 backstop, ownership.check): the refusal
    # message names the resolution path — the post-self-heal ownership
    # cause and the reclaim options.
    backstop = Ownership.load(state / "ownership.json")
    with pytest.raises(InstallerError) as e2:
        backstop.check(
            tmp_path / ".zcode" / "skills" / "base-skill", "sha256:other", "zcode"
        )
    assert e2.value.code == OWNERSHIP_CONFLICT
    assert "self-heal" in e2.value.message
    assert "uninstall pi" in e2.value.message


# ---------------------------------------------------------------------------
# Cutover findings A/B (2026-11-24, fix slice feat/hub-f2b-pi-exclusions)
#
# Finding A: all 51 pi agents lost the plugin-skills attachment —
# profiles/pi.py _plugin_of() read only carriers[0], and the F1 scan order
# puts the hub carrier first (agents/<stem>.agent.md), so the plugin was
# never resolved for hub-canonical agents (skills still worked because a
# canonical skill's carriers[0] IS the plugin path — the tests were blind
# to exactly the agent half). Bridge oracle: build-bridge.py pass 2
# (:316-386) — an agent's skills = the owning plugin's skills dir listing
# ∪ SKILL_EXTRA_CONSUMERS.
# Gate-hole: VG-09' surface checks covered only skills — a whole agent
# render drift was invisible. Extended: deployed pi agents must hash to
# their recorded render digest AND to the render oracle — the pre-Ф3
# committed bridge output, a FRESH bridge render since the Ф3 decommit
# (installer.profiles._legacy.bridge_render; fixture trees use the
# committed-snapshot fallback form).
# Finding B: consumption pinned the ownership-registry digest, not the
# observed shelf bytes; a stale registry (18.11 legacy pi redeploy
# rewrote the shelf off-engine) baked into the Г-6 pin. Fixed: the pin is
# digest_of_path of the observed bytes; a registry↔shelf divergence is
# the separate loud SHELF-STALE verdict (post-SY-98 wording: retired-
# surface residue, auto-pruned by the next zcode install — an install is
# no longer a shelf resync). Г-1 untouched (pi still writes nothing to
# the shelf).
# ---------------------------------------------------------------------------

_FIXTURE_PLUGIN_SKILLS = (
    "base-skill, checkpoint-format, session-bootstrap, "
    "session-refresh, session-resume, specialist-feedback"
)


def _add_hub_carrier(src: Path, stem: str) -> None:
    """Byte-identical hub copy of a plugin agent carrier: the F1 scan
    order makes the hub carrier carriers[0] — the finding A geometry."""
    carrier = src / "plugins" / "gcw-f2-base" / "agents" / f"{stem}.agent.md"
    hub = src / "agents"
    hub.mkdir(exist_ok=True)
    shutil.copy2(carrier, hub / f"{stem}.agent.md")


def _seed_agent_oracle(src: Path, agents_dir: Path) -> Path:
    """Seed the render-oracle reference (dual-run doctrine): a snapshot of
    the deployed agents under src/integrations/pi/agents/. Fixture trees
    carry no build-bridge.py, so VG-09's oracle leg uses the committed-
    snapshot fallback form (pre-Ф3, the REAL repo's committed copies had
    the same shape); at repo scale the true bridge-vs-engine parity is
    pinned byte-wise by test_f3_engine_render_matches_fresh_bridge_render
    and `make pi-render-check`."""
    oracle_dir = src / "integrations" / "pi" / "agents"
    oracle_dir.mkdir(parents=True)
    for f in sorted(agents_dir.glob("*.md")):
        shutil.copy2(f, oracle_dir / f.name)
    return oracle_dir


def test_f2b_a_agent_from_plugin_gets_plugin_skills(tmp_path):
    """Finding A repro: hub-canonical agent (carriers[0] = hub copy) from
    a plugin still gets the owning plugin's skills attachment."""
    src = support.make_source(tmp_path, history=False)
    _add_hub_carrier(src, "base-writer")
    engine_for("pi", tmp_path, src).install(Seed.all())
    text = (tmp_path / ".agents" / "gcw-f2-base-writer.md").read_text()
    skills = [line for line in text.splitlines() if line.startswith("skills:")]
    assert skills == [f"skills: {_FIXTURE_PLUGIN_SKILLS}"], (
        "the plugin-skills attachment must survive the hub-canonical carrier "
        f"(finding A): {skills}"
    )


def test_f2b_a_extras_union_with_plugin_skills(tmp_path):
    """Bridge parity: skills = plugin skills ∪ SKILL_EXTRA_CONSUMERS —
    tech-lead (a session/feedback extras consumer) under a hub carrier
    carries the union, sorted, no duplicates."""
    src = support.make_source(tmp_path, history=False)
    _add_hub_carrier(src, "tech-lead")
    engine_for("pi", tmp_path, src).install(Seed.all())
    text = (tmp_path / ".agents" / "gcw-tech-lead.md").read_text()
    skills = [line for line in text.splitlines() if line.startswith("skills:")]
    assert skills == [f"skills: {_FIXTURE_PLUGIN_SKILLS}"]
    for extra in ("session-bootstrap", "checkpoint-format", "specialist-feedback"):
        assert extra in skills[0], f"SKILL_EXTRA_CONSUMERS entry {extra} lost"


def test_f2b_a_agent_without_plugin_has_no_skills(tmp_path):
    """A hub-only agent no plugin claims (no manifest membership, no
    plugin carrier) renders with NO skills line — the resolver must not
    guess an owner (extras consumers excepted, per SKILL_EXTRA_CONSUMERS)."""
    src = support.make_source(tmp_path, history=False)
    (src / "agents").mkdir(exist_ok=True)
    (src / "agents" / "solo-writer.agent.md").write_text(
        '---\nname: "GCW: Solo Writer"\ndescription: hub-only fixture agent.\n---\n\n# body\n',
        encoding="utf-8",
    )
    engine_for("pi", tmp_path, src).install(Seed.all())
    text = (tmp_path / ".agents" / "gcw-solo-writer.md").read_text()
    assert not [line for line in text.splitlines() if line.startswith("skills:")], (
        "an agent without a plugin must carry no skills line"
    )


def test_f2b_a_plugin_of_resolves_membership_not_carrier0(tmp_path):
    """Unit: _plugin_of resolves the owner through plugin manifest
    membership (and the plugin-dir carrier fallback), never through
    carriers[0] — the hub-canonical agent resolves; the hub-only agent
    does not."""
    from types import SimpleNamespace

    from installer.index import build_index
    from installer.profiles.pi import _plugin_of

    src = support.make_source(tmp_path, history=False)
    _add_hub_carrier(src, "base-writer")
    (src / "agents").mkdir(exist_ok=True)
    (src / "agents" / "solo-writer.agent.md").write_text(
        '---\nname: "GCW: Solo Writer"\ndescription: hub-only.\n---\n\n# body\n',
        encoding="utf-8",
    )
    idx = build_index(src)
    ctx = SimpleNamespace(index=idx)
    base_writer = idx.component("agent", "base-writer")
    assert base_writer.carriers[0].startswith("agents/"), "fixture must be hub-canonical"
    assert _plugin_of(ctx, base_writer) == "gcw-f2-base"
    solo = idx.component("agent", "solo-writer")
    assert _plugin_of(ctx, solo) is None


def test_f2b_a_vg09_catches_agent_render_drift(tmp_path):
    """Gate-hole fix: VG-09' sees agent render drift. Since the Ф3
    decommit the oracle reference in a fixture tree (no builder) is the
    committed-snapshot fallback: a deployed agent off the oracle snapshot
    (the exact 24.11 shape — engine render == its own recorded digest,
    but wrong vs the reference) fails with RENDER-DRIFT; a missing oracle
    file for an owned agent is a finding, never a silent skip."""
    src = support.make_source(tmp_path, history=False)
    _add_hub_carrier(src, "base-writer")
    state = tmp_path / "state"
    engine_for("pi", tmp_path, src).install(Seed.all())
    agents_dir = tmp_path / ".agents"
    oracle_dir = _seed_agent_oracle(src, agents_dir)
    assert vg09_parity(src, state_root=state, pi_agents_dir=agents_dir).ok

    # the deployed render keeps its own recorded digest but leaves the
    # oracle snapshot — the finding-A class, previously invisible
    oracle = oracle_dir / "gcw-f2-base-writer.md"
    oracle.write_bytes(oracle.read_bytes() + b"\n<!-- oracle has the skills line -->\n")
    v = vg09_parity(src, state_root=state, pi_agents_dir=agents_dir)
    assert not v.ok and v.code == "RENDER-DRIFT", f"{v.code}: {v.message}"
    assert "drifted from the committed oracle snapshot" in v.message

    # oracle coverage hole for an owned agent: loud, not silent
    oracle.unlink()
    v2 = vg09_parity(src, state_root=state, pi_agents_dir=agents_dir)
    assert not v2.ok and "no committed oracle snapshot" in v2.message


def test_f2b_a_vg09_agent_parity_leg_keeps_ownership_class(tmp_path):
    """Deployed-bytes tampering still reports the OWNERSHIP-CONFLICT
    parity class (recorded render digest leg) and outranks RENDER-DRIFT
    in the verdict code."""
    src = support.make_source(tmp_path, history=False)
    _add_hub_carrier(src, "base-writer")
    state = tmp_path / "state"
    engine_for("pi", tmp_path, src).install(Seed.all())
    agents_dir = tmp_path / ".agents"
    oracle_dir = _seed_agent_oracle(src, agents_dir)
    target = agents_dir / "gcw-f2-base-writer.md"
    target.write_bytes(target.read_bytes() + b"\n<!-- tampered -->\n")
    v = vg09_parity(src, state_root=state, pi_agents_dir=agents_dir)
    assert not v.ok and v.code == OWNERSHIP_CONFLICT
    assert "no longer matches its recorded render digest" in v.message


def test_f2b_a_render_drift_precedence_over_consumed_drift(tmp_path):
    """Mixed findings: OWNERSHIP-CONFLICT > RENDER-DRIFT > CONSUMED-DRIFT
    — the render-regression signal is never masked by bookkeeping drift."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    engine_for("pi", tmp_path, src).install(Seed.all())
    agents_dir = tmp_path / ".agents"
    oracle_dir = _seed_agent_oracle(src, agents_dir)
    # CONSUMED-DRIFT: consumed shelf bytes drift post-consumption
    skill = shelf_of(tmp_path) / "dep-skill" / "SKILL.md"
    skill.write_bytes(skill.read_bytes() + b"\n<!-- drifted -->\n")
    v1 = vg09_parity(src, state_root=state, pi_agents_dir=agents_dir)
    assert not v1.ok and v1.code == "CONSUMED-DRIFT"
    # add RENDER-DRIFT: the oracle leaves the deployed agent
    oracle = oracle_dir / "gcw-tech-lead.md"
    oracle.write_bytes(oracle.read_bytes() + b"\n<!-- stale oracle -->\n")
    v2 = vg09_parity(src, state_root=state, pi_agents_dir=agents_dir)
    assert not v2.ok and v2.code == "RENDER-DRIFT", (
        "render drift must outrank consumed bookkeeping drift"
    )


def test_f2b_b_consumption_pins_observed_bytes_not_registry(tmp_path):
    """Finding B: the lock's consumed-foreign digest pins the OBSERVED
    shelf bytes at consumption time — a stale registry record (off-engine
    shelf rewrite) never bakes into the Г-6 pin, and the divergence is a
    loud SHELF-STALE warning naming the retired-surface residue and the
    auto-prune (post-SY-98 wording). Г-1 untouched: pi writes nothing."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    rec = zcode_record(state, "dep-skill")
    # the 18.11 shape: a legacy pi redeploy rewrites the shelf OFF-engine;
    # the registry keeps the 17.11 digest — stale, but pi must not care
    skill = shelf_of(tmp_path) / "dep-skill" / "SKILL.md"
    skill.write_bytes(skill.read_bytes() + b"\n<!-- legacy pi form -->\n")
    observed = atomic.digest_of_path(shelf_of(tmp_path) / "dep-skill")
    assert observed != rec.digest

    outcome = engine_for("pi", tmp_path, src).install(Seed.all())
    assert any("skill:dep-skill" in line for line in outcome.consumed_foreign)
    assert any(
        "SHELF-STALE" in w and "retired-surface residue" in w and "pruned automatically" in w
        for w in outcome.warnings
    ), (
        f"the stale registry must surface loudly with the post-SY-98 prune guidance: {outcome.warnings}"
    )
    assert not any(
        "resync the registry" in w or "resync the shelf" in w for w in outcome.warnings
    ), f"the false resync instruction must stay dead: {outcome.warnings}"
    lock = load_lock(state / "pi" / "gcw.lock")
    entry = next(c for c in lock.consumed_foreign if c.id == "dep-skill")
    assert entry.digest == observed, "the pin must be the observed bytes"
    assert entry.digest != rec.digest, "the stale registry digest must not be pinned"
    # Г-1 untouched: the shelf slot still carries the off-engine bytes, no pi record
    assert atomic.digest_of_path(shelf_of(tmp_path) / "dep-skill") == observed
    own = Ownership.load(state / "ownership.json")
    assert not any(r.profile == "pi" and r.id == "dep-skill" for r in own.records.values())


def test_f2b_b_vg09_reports_stale_registry_distinctly(tmp_path):
    """Verify triage: the lock pins observed bytes, so a stale registry is
    the SHELF-STALE verdict (post-SY-98 wording: retired-surface residue,
    auto-pruned by the next zcode install), distinct from CONSUMED-DRIFT
    — which keeps firing for shelf drift AFTER consumption."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    skill = shelf_of(tmp_path) / "dep-skill" / "SKILL.md"
    skill.write_bytes(skill.read_bytes() + b"\n<!-- legacy pi form -->\n")
    engine_for("pi", tmp_path, src).install(Seed.all())
    _seed_agent_oracle(src, tmp_path / ".agents")  # keep the codes on-subject

    v = vg09_parity(src, state_root=state, pi_agents_dir=tmp_path / ".agents")
    assert not v.ok and v.code == "SHELF-STALE", f"{v.code}: {v.message}"
    assert "retired-surface residue" in v.message
    assert "pruned" in v.message and "zcode-profile install" in v.message
    assert "run the zcode install to resync" not in v.message, (
        "the false resync instruction must stay dead"
    )

    # shelf drift after consumption stays the CONSUMED-DRIFT class
    skill.write_bytes(skill.read_bytes() + b"\n<!-- drifted again -->\n")
    v2 = vg09_parity(src, state_root=state, pi_agents_dir=tmp_path / ".agents")
    assert not v2.ok and v2.code == "CONSUMED-DRIFT"
    assert "digest drifted" in v2.message


def test_f2b_b_vanished_consumption_source_refuses(tmp_path):
    """A registry-listed consumed name whose shelf bytes are GONE is a
    fail-closed SHELF-SOURCE refusal at the lock stage — pinning a
    phantom digest or silently skipping (the machine would lose the
    skill entirely) are both forbidden."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    shutil.rmtree(shelf_of(tmp_path) / "dep-skill")
    with pytest.raises(InstallerError) as e:
        engine_for("pi", tmp_path, src).install(Seed.all())
    assert e.value.code == SHELF_SOURCE
    assert "dep-skill" in e.value.message
    assert not (shelf_of(tmp_path) / "dep-skill").exists(), "the refusal leaves no trace"
    own = Ownership.load(state / "ownership.json")
    assert not any(r.profile == "pi" and r.id == "dep-skill" for r in own.records.values())


def test_f2b_b_in_sync_consumption_keeps_registry_digest(tmp_path):
    """Semantics preserved: when the registry and the shelf agree (the
    normal state), the pinned digest IS the registry digest and no
    SHELF-STALE warning fires — the Г-6/lock contract for consistent
    machines is byte-for-byte the old one (the update-flow test keeps
    asserting digest == owner's record)."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "dep-skill")
    rec = zcode_record(state, "dep-skill")
    outcome = engine_for("pi", tmp_path, src).install(Seed.all())
    lock = load_lock(state / "pi" / "gcw.lock")
    entry = next(c for c in lock.consumed_foreign if c.id == "dep-skill")
    assert entry.digest == rec.digest
    assert not any("SHELF-STALE" in w for w in outcome.warnings)


def test_f3_engine_render_matches_fresh_bridge_render():
    """The Ф3 decommit form of the cutover smoke (finding A regression
    net at repo scale): the engine render and a FRESH legacy bridge
    render must agree byte-for-byte over the whole repo — agents AND
    skills, name sets both directions. The pre-Ф3 form compared against
    the committed integrations/pi/agents/ snapshot; with the generated
    copies out of git the fresh render is the only honest oracle (a
    snapshot could silently stale against source drift). This is the
    same check `make pi-render-check` runs; the explicit agent loop
    below keeps the per-agent diagnosis of the original smoke."""
    import sys as _sys

    scripts_dir = str(REPO_ROOT / "scripts")
    if scripts_dir not in _sys.path:
        _sys.path.insert(0, scripts_dir)
    import pi_render_check

    rc, report = pi_render_check.compare(REPO_ROOT)
    assert rc == 0, f"pi render parity broken (finding A class):\n{report}"

    # per-agent diagnosis loop (the original smoke, re-pointed at the
    # fresh bridge render instead of the removed committed snapshot)
    from installer.engine import RunContext
    from installer.index import build_index
    from installer.profiles import get_profile, resolve_targets
    from installer import pi_bridge as bb
    from installer.pi_bridge import bridge_render

    oracle = {
        name: data
        for (kind, name, _rel), data in bridge_render(REPO_ROOT).items()
        if kind == "agent"
    }
    idx = build_index(REPO_ROOT)
    targets = resolve_targets(
        "pi",
        agents_dir=str(REPO_ROOT / ".gcw-test-pi-agents"),
        agent_dir=str(REPO_ROOT / ".gcw-test-pi-agent"),
        source_root=REPO_ROOT,
    )
    ctx = RunContext(index=idx, source_root=REPO_ROOT, repo_canonical="x")
    ctx.state["ownership"] = Ownership()
    profile = get_profile("pi")()
    profile.begin_run(ctx, targets)
    agents = [idx.components[k] for k in sorted(idx.components) if k[0] == "agent"]
    # 52 -> 50 (2026-12-23): vesma-curator / vesma-processor retired to the
    # Vesma integration pack (board card 2c5575b4).
    # 50 -> 54 (2026-12-28 dev-org wave line B, CR-088): four language-
    # developer leaves added (python/go/rust in gcw-engineering, ts in gcw-frontend).
    # 54 -> 61 (2026-12-29 P8 roster wave, owner directive vesma 84cc22dd): six
    # language leaves (c/cpp/csharp/java in gcw-engineering, kotlin/swift in
    # gcw-frontend) + fullstack-integrator added (ADR-0045 amendment).
    assert len(agents) == len(oracle) == 61, (
        f"index {len(agents)} agents vs {len(oracle)} fresh bridge outputs"
    )
    for comp in agents:
        step = PlanStep(node=comp.key, reason="all", installed_via="test")
        (dep,) = profile.render_component(step, targets, ctx)
        slug = bb.slugify(comp.display_name or comp.id)
        assert dep.files[f"{slug}.md"] == oracle[f"{slug}.md"], (
            f"agent {comp.id}: engine render drifted from the fresh bridge "
            f"render — finding A class regression"
        )

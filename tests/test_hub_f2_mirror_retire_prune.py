"""Retired-surface record pruning — SY-98 tail (owner word 2026-12-16).

After f01764d4 the zcode profile no longer deploys the mirror surface
(~/.agents/skills), but existing ownership registries still carry dormant
zcode-mirror records. They are inert yet misleading: pi's exclusion logic
still serves them and the SHELF-STALE verdicts still describe a resync
that no longer exists. The convergence contract closed here:

- a profile declares its retired surfaces (ZcodeProfile.retired_surfaces
  -> {mirror}); the engine prunes the CURRENT profile's records on those
  surfaces at the registry persist point;
- RECORDS ONLY: no file is ever touched (old homes keep their bytes;
  shared homes stay pi-shelf territory);
- only the current install profile's retired surfaces are pruned — a
  pi install never prunes zcode's records (conservative shared-home
  behavior), and a foreign profile's records never match even on the
  same surface name;
- dry-run reports the would-be count and prunes nothing;
- monotone: the second install prunes 0 (a retired-surface record can
  never be legitimately re-created).
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TESTS = Path(__file__).resolve().parent
REPO_ROOT = TESTS.parent
FIXTURE_SUPPORT = TESTS / "fixtures" / "hub_f2" / "support.py"

_spec = importlib.util.spec_from_file_location("hub_f2_support_prune", FIXTURE_SUPPORT)
support = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(support)

from installer import atomic  # noqa: E402
from installer.ownership import SURFACE_ZCODE, Ownership  # noqa: E402
from installer.plan import Seed  # noqa: E402


def engine_for(profile: str, tmp_path: Path, src: Path):
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    return support.make_engine(profile, src, state)


def shelf_of(tmp_path: Path) -> Path:
    return tmp_path / ".agents" / "skills"


def load_registry(state: Path) -> Ownership:
    return Ownership.load(state / "ownership.json")


def zcode_mirror_records(state: Path) -> list:
    return [
        rec
        for rec in load_registry(state).records.values()
        if rec.profile == "zcode" and rec.surface == "mirror"
    ]


def seed_dormant_mirror_slot(state: Path, shelf_root: Path, comp_id: str) -> str:
    """Craft a dormant zcode-mirror ownership record plus its shelf bytes
    (the pre-retirement registry state this tail converges; the same
    seeding pattern as tests/test_hub_f2_pi_exclusions.py)."""
    state.mkdir(parents=True, exist_ok=True)
    slot = shelf_root / comp_id
    slot.mkdir(parents=True, exist_ok=True)
    (slot / "SKILL.md").write_text(
        f"---\nname: {comp_id}\n---\n\nzcode form (dormant mirror slot)\n", encoding="utf-8"
    )
    digest = atomic.digest_of_path(slot)
    own = load_registry(state)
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


def slot_digest(shelf_root: Path, comp_id: str) -> str:
    return atomic.digest_of_path(shelf_root / comp_id)


# ---------------------------------------------------------------------------
# the prune: records converge, files never move
# ---------------------------------------------------------------------------


def test_zcode_install_prunes_dormant_mirror_records_but_touches_no_files(tmp_path):
    """A zcode-profile install prunes the dormant mirror records — and
    the mirror files stay on disk byte-for-byte and the run report names
    every pruned record. The live-surface pin carries the 0.55.0 canon:
    the retired-surface prune is surface-scoped (exactly the mirror
    records), while a recorded own entry OUTSIDE the plan's install set
    is the F2-tail orphan convergence's case (Phase 0.5, §7 backup ->
    tombstone -> reap) — reconciled at the landing merge (the orphan
    slice postdates this test's original base)."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    zhome = tmp_path / ".zcode"
    digest_base = seed_dormant_mirror_slot(state, shelf_of(tmp_path), "base-skill")
    digest_legacy = seed_dormant_mirror_slot(state, shelf_of(tmp_path), "legacy-skill")
    # same profile, LIVE surface: a zcode-domain record must survive the
    # prune (the predicate is surface-scoped, not profile-blind)
    phantom = zhome / "skills" / "phantom-skill"
    phantom.mkdir(parents=True, exist_ok=True)
    (phantom / "SKILL.md").write_text("---\nname: phantom-skill\n---\n", encoding="utf-8")
    own = load_registry(state)
    own.adopt(
        phantom,
        profile="zcode",
        surface=SURFACE_ZCODE,
        kind="skill",
        comp_id="phantom-skill",
        digest=atomic.digest_of_path(phantom),
        installed_via="standalone",
    )
    own.save()
    assert len(zcode_mirror_records(state)) == 2

    outcome = engine_for("zcode", tmp_path, src).install(Seed.all())

    # the install itself worked (the prune rides a real run)
    assert (zhome / "skills" / "base-skill" / "SKILL.md").is_file()
    # exactly the two dormant mirror records are pruned and reported
    assert len(outcome.pruned_retired) == 2, outcome.pruned_retired
    assert any("skill:base-skill" in line and "surface mirror" in line for line in outcome.pruned_retired)
    assert any("skill:legacy-skill" in line and "surface mirror" in line for line in outcome.pruned_retired)
    assert "pruned-retired=2" in outcome.summary()
    # records only: the mirror FILES are untouched, byte-for-byte
    assert slot_digest(shelf_of(tmp_path), "base-skill") == digest_base
    assert slot_digest(shelf_of(tmp_path), "legacy-skill") == digest_legacy
    # same profile, live surface: NOT the retired-surface prune's case
    # (exactly the two mirror records above) — the orphan convergence
    # owns it: the record and its file leave together, with the report
    assert load_registry(state).records.get(str(phantom.resolve())) is None
    assert not phantom.exists()
    assert any(
        "removed orphan" in line and "phantom-skill" in line
        for line in outcome.orphans
    )
    # convergence: no zcode-mirror record is left in the registry
    assert zcode_mirror_records(state) == []


def test_prune_is_idempotent_second_run_prunes_zero_and_writes_nothing(tmp_path):
    """Monotone convergence: after the pruning install, the second run
    prunes 0 and is a full no-op — the registry bytes do not move
    (MUST-4), the mirror files stay, and the report is silent."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "base-skill")
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "legacy-skill")
    engine = engine_for("zcode", tmp_path, src)
    first = engine.install(Seed.all())
    assert len(first.pruned_retired) == 2
    registry_bytes = (state / "ownership.json").read_bytes()

    second = engine.install(Seed.all())

    assert second.pruned_retired == [], second.pruned_retired
    assert "pruned-retired" not in second.summary()
    assert (state / "ownership.json").read_bytes() == registry_bytes, (
        "a converged second run must not rewrite the registry (MUST-4)"
    )
    assert slot_digest(shelf_of(tmp_path), "base-skill") == atomic.digest_of_path(
        shelf_of(tmp_path) / "base-skill"
    )


def test_dry_run_reports_would_be_count_and_prunes_nothing(tmp_path):
    """Dry-run discipline: the dormant records are reported (loud warning
    with the would-be count) but NOT pruned — the registry and the mirror
    files are untouched, and pruned_retired stays empty."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    digest_base = seed_dormant_mirror_slot(state, shelf_of(tmp_path), "base-skill")
    seed_dormant_mirror_slot(state, shelf_of(tmp_path), "legacy-skill")

    outcome = engine_for("zcode", tmp_path, src).install(Seed.all(), dry_run=True)

    assert outcome.pruned_retired == [], "a dry run must never prune"
    assert any(
        "would be pruned" in w and "2" in w and "mirror" in w for w in outcome.warnings
    ), f"the dry run must report the would-be prune count: {outcome.warnings}"
    # registry unchanged: both dormant records still there
    assert len(zcode_mirror_records(state)) == 2
    # files unchanged
    assert slot_digest(shelf_of(tmp_path), "base-skill") == digest_base


def test_pi_install_does_not_prune_dormant_zcode_records(tmp_path):
    """Conservative shared-home behavior: only the CURRENT install
    profile's retired surfaces are pruned. A pi install leaves zcode's
    dormant mirror records alone (they still feed its exclusion logic —
    the record is consumed, not pruned), and pruned_retired stays empty."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    digest_base = seed_dormant_mirror_slot(state, shelf_of(tmp_path), "base-skill")

    outcome = engine_for("pi", tmp_path, src).install(Seed.all())

    assert outcome.pruned_retired == [], "a pi install must never prune zcode records"
    # the dormant record survives the pi run (consumption, not pruning)
    records = zcode_mirror_records(state)
    assert len(records) == 1 and records[0].id == "base-skill"
    # the exclusion logic still served it: pi consumed the name
    assert any("skill:base-skill" in line for line in outcome.consumed_foreign)
    # and the shelf bytes are untouched
    assert slot_digest(shelf_of(tmp_path), "base-skill") == digest_base


# ---------------------------------------------------------------------------
# Ownership.prune_retired unit contract (the reusable seam)
# ---------------------------------------------------------------------------


def test_prune_retired_is_profile_and_surface_scoped(tmp_path):
    """The Ownership-level contract: profile AND surface must both match;
    a foreign profile's record on the SAME surface survives; the removed
    paths are tombstoned (merge-at-save cannot re-adopt them); a second
    call is a 0-count no-op."""
    state = tmp_path / "state"
    state.mkdir(parents=True)
    own = Ownership.load(state / "ownership.json")
    own.adopt(
        tmp_path / "shelf" / "a",
        profile="zcode", surface="mirror", kind="skill",
        comp_id="a", digest="sha256:a", installed_via="standalone",
    )
    own.adopt(
        tmp_path / "zhome" / "b",
        profile="zcode", surface=SURFACE_ZCODE, kind="skill",
        comp_id="b", digest="sha256:b", installed_via="standalone",
    )
    own.adopt(
        tmp_path / "other" / "c",
        profile="pi", surface="mirror", kind="skill",
        comp_id="c", digest="sha256:c", installed_via="standalone",
    )
    own.save()

    # profile-scoped: the zcode prune removes ONLY zcode's mirror record —
    # pi's record on the SAME surface survives it
    assert own.prune_retired("zcode", frozenset({"mirror"})) == 1
    assert any(r.profile == "pi" and r.id == "c" for r in own.records.values()), (
        "a foreign profile's record on the same surface is never pruned"
    )
    assert own.prune_retired("zcode", frozenset({"mirror"})) == 0, "monotone in-memory too"
    # pi pruning its own retired mirror record is its own decision
    assert own.prune_retired("pi", frozenset({"mirror"})) == 1

    # tombstone durability: the save must not re-adopt the pruned records
    own.save()
    own = Ownership.load(state / "ownership.json")
    assert [r.id for r in own.records.values()] == ["b"], (
        "only the two retired-surface records are pruned; the live-surface "
        "record stays"
    )
    # monotone steady state
    assert own.prune_retired("zcode", frozenset({"mirror"})) == 0

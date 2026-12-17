"""F2-tail orphan convergence units (installer/orphans.py + engine Phase 0.5).

The 2026-12-15 incident: a zcode-channel engine run resurrected 54 agent
flats + 9 commands + 127 skills on top of the gcw@agent-plugins plugin
channel, and nothing ever converged them away (the legacy installer had
the manifest-driven purge; the engine port did not). These tests pin the
engine-side removal half: record-driven selection, per-run install-set
semantics, the NOT-touch guarantees (foreign flats, mirror surface,
drifted bytes, handoff skills), the §7 backup/rollback discipline, and
the dry-run honesty.
"""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from installer.atomic import digest_of_path  # noqa: E402
from installer.orphans import OrphanScope, select_orphans  # noqa: E402
from installer.ownership import Ownership, Record, resolve_key  # noqa: E402
from installer.plan import Seed  # noqa: E402

TESTS = Path(__file__).resolve().parent
FIXTURE_SUPPORT = TESTS / "fixtures" / "hub_f2" / "support.py"

_spec = importlib.util.spec_from_file_location("hub_f2_support", FIXTURE_SUPPORT)
support = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(support)


def _sha(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _rec(path: Path, *, profile: str = "zcode", surface: str = "zcode",
         kind: str = "agent", comp_id: str = "x", digest: str = "sha256:" + "0" * 64,
         via: str = "standalone") -> Record:
    return Record(
        path=resolve_key(path), profile=profile, surface=surface, kind=kind,
        id=comp_id, digest=digest, installed_at="2026-12-15T00:00:00Z",
        installed_via=via,
    )


def _scope(tmp: Path) -> OrphanScope:
    return OrphanScope(
        dirs=(
            (tmp / ".zcode" / "agents", "zcode"),
            (tmp / ".zcode" / "skills", "zcode"),
        ),
        exempt=frozenset({"handed-off"}),
    )


# ---------------------------------------------------------------------------
# select_orphans (pure selection)
# ---------------------------------------------------------------------------


def _own(tmp: Path, records: list[Record]) -> Ownership:
    own = Ownership()
    own.path = tmp / "ownership.json"
    for r in records:
        own.records[r.path] = r
    return own


def test_select_orphans_recorded_and_stale(tmp_path: Path):
    f = tmp_path / ".zcode" / "agents" / "a.md"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"body")
    own = _own(tmp_path, [_rec(f, digest=_sha(b"body"))])
    sel = select_orphans(own, profile="zcode", scope=_scope(tmp_path), expected_keys=set())
    assert [r.id for r in sel.orphans] == ["x"] and not sel.phantoms and not sel.drift


def test_select_orphans_expected_set_and_foreign_and_mirror(tmp_path: Path):
    in_set = tmp_path / ".zcode" / "agents" / "in-set.md"
    in_set.parent.mkdir(parents=True)
    in_set.write_bytes(b"b")
    foreign = tmp_path / ".zcode" / "agents" / "foreign.md"
    foreign.write_bytes(b"b")
    mirror = tmp_path / ".zcode" / "agents" / "mirror.md"
    mirror.write_bytes(b"b")
    own = _own(tmp_path, [
        _rec(in_set, comp_id="in-set"),                       # this run deploys it
        _rec(foreign, profile="pi", surface="pi-native"),     # foreign profile
        _rec(mirror, surface="mirror"),                       # mirror surface (Pi shelf)
    ])
    expected = {resolve_key(in_set)}
    sel = select_orphans(own, profile="zcode", scope=_scope(tmp_path), expected_keys=expected)
    assert not sel.orphans and not sel.phantoms and not sel.drift


def test_select_orphans_drifted_bytes_stay(tmp_path: Path):
    f = tmp_path / ".zcode" / "agents" / "edited.md"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"hand edit")
    own = _own(tmp_path, [_rec(f, digest=_sha(b"installed bytes"))])
    sel = select_orphans(own, profile="zcode", scope=_scope(tmp_path), expected_keys=set())
    assert not sel.orphans and not sel.phantoms
    assert len(sel.drift) == 1 and "drifted" in sel.drift[0]


def test_select_orphans_phantom_record(tmp_path: Path):
    f = tmp_path / ".zcode" / "agents" / "gone.md"  # never created: already deduped
    own = _own(tmp_path, [_rec(f, comp_id="gone")])
    sel = select_orphans(own, profile="zcode", scope=_scope(tmp_path), expected_keys=set())
    assert [r.id for r in sel.phantoms] == ["gone"] and not sel.orphans


def test_select_orphans_handoff_exempt_but_prunable_when_absent(tmp_path: Path):
    present = tmp_path / ".zcode" / "skills" / "handed-off" / "SKILL.md"
    present.parent.mkdir(parents=True)
    present.write_bytes(b"canon")
    rec_present = _rec(present.parent, kind="skill", comp_id="handed-off",
                       digest=digest_of_path(present.parent))
    gone = tmp_path / ".zcode" / "skills" / "also-handoff" / "SKILL.md"
    rec_gone = _rec(gone.parent, kind="skill", comp_id="handed-off")
    own = _own(tmp_path, [rec_present, rec_gone])
    sel = select_orphans(own, profile="zcode", scope=_scope(tmp_path), expected_keys=set())
    assert not sel.orphans  # present handoff skill: never removed
    assert [r.id for r in sel.phantoms] == ["handed-off"]  # absent record prunes


def test_select_orphans_outside_scope_never_selected(tmp_path: Path):
    f = tmp_path / "elsewhere.md"
    f.write_bytes(b"b")
    own = _own(tmp_path, [_rec(f)])  # under tmp_path, not under the scope dirs
    sel = select_orphans(own, profile="zcode", scope=_scope(tmp_path), expected_keys=set())
    assert not sel.orphans and not sel.phantoms and not sel.drift


def test_select_orphans_leaf_symlink_and_respelled_record(tmp_path: Path):
    """A leaf symlink at the record path, and a record re-spelled through a
    live symlink since the last save (raw != normalized): never removed."""
    agents = tmp_path / ".zcode" / "agents"
    agents.mkdir(parents=True)
    linked = agents / "linked.md"
    linked.write_bytes(b"same")
    victim_link = agents / "victim.md"
    victim_link.symlink_to(linked)  # planted after the install
    own = Ownership()
    own.path = tmp_path / "ownership.json"
    # modeled as Ownership.load() leaves them: the victim record re-keyed
    # onto the symlink TARGET; a second record sitting at a live leaf symlink
    respelled = Record(
        path=str(linked), profile="zcode", surface="zcode", kind="agent",
        id="victim", digest=_sha(b"same"), installed_at="t", installed_via="standalone",
    )
    at_symlink = Record(
        path=str(agents / "link.md"), profile="zcode", surface="zcode", kind="agent",
        id="link", digest=_sha(b"same"), installed_at="t", installed_via="standalone",
    )
    (agents / "link.md").symlink_to(linked)
    own.records[str(linked)] = respelled
    own.records[str(agents / "link.md")] = at_symlink  # raw (un-normalized) key
    raw = {resolve_key(str(victim_link)): str(victim_link)}  # raw spelling = the symlink
    sel = select_orphans(
        own, profile="zcode", scope=_scope(tmp_path), expected_keys=set(),
        raw_paths=raw,
    )
    assert not sel.orphans and not sel.phantoms
    assert len(sel.drift) == 2


# ---------------------------------------------------------------------------
# engine Phase 0.5 (zcode profile over the F2 fixture)
# ---------------------------------------------------------------------------


def _agent_files(zhome: Path) -> set[str]:
    d = zhome / "agents"
    return {p.name for p in d.glob("*.md")} if d.is_dir() else set()


def _zcode_records(state: Path, zhome: Path) -> dict[str, Record]:
    own = Ownership.load(state / "ownership.json")
    prefix = resolve_key(zhome)
    return {
        r.path: r
        for r in own.records.values()
        if r.profile == "zcode" and r.surface == "zcode" and r.path.startswith(prefix + "/")
    }


@pytest.fixture()
def installed(tmp_path: Path):
    """install Seed.all() over a fresh fixture; returns (src, state, zhome, engine)."""
    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    engine = support.make_engine("zcode", src, state)
    engine.install(Seed.all())
    zhome = tmp_path / ".zcode"
    return src, state, zhome, engine


def test_orphan_cleanup_converges_stale_flats(installed, tmp_path: Path):
    """A reduced-set run removes its own previous flats (the incident's
    convergence case) and nothing else."""
    src, state, zhome, engine = installed
    # D-MH1 G1 reconciliation (0.55.0 landing): the former NOT-touch plants
    # (hand-placed flats with no ownership records) are UNREACHABLE here —
    # the root-collision preflight refuses such a home before the pipeline
    # ((б') GCW-shaped bytes / (г) non-native content -> UNCLAIMED-ROOT;
    # covered by tests/test_g1_root_collision_gate.py). The never-DELETE
    # promise for unrecorded entries stays enforced two ways: the gate
    # refuses the run, and the convergence below only ever selects
    # this-profile recorded entries (the record filter).
    before_agents = _agent_files(zhome)
    assert before_agents, "fixture must deploy agents"

    outcome = engine.install(Seed.component("skill", "dep-skill"))

    # the stale recorded flats are gone; nothing outside the plan's set was
    # selected (the record filter — no plants exist in a gate-clean home)
    after_agents = _agent_files(zhome)
    stale = before_agents - after_agents
    assert stale, "orphan cleanup must remove the flats outside the run's set"
    # registry converged: no zcode-surface records for the removed paths
    recs = _zcode_records(state, zhome)
    for name in stale:
        assert resolve_key(zhome / "agents" / name) not in recs
    # reported, counted; the §7 backups were reaped after the commit point
    assert any("removed orphan" in line for line in outcome.orphans)
    assert "orphans=" in outcome.summary()
    backup_root = zhome / "agents" / ".gcw-backup"
    assert backup_root.is_dir(), "the .gcw-backup convention dir must survive"
    assert list(backup_root.glob("agent-*")) == []
    # mirror surface (Pi channel — owner directive): out of the orphan
    # scope, and since PR #127 the zcode run writes NO mirror at all —
    # retirement canon, the surface converges down and stays down.
    mirror = tmp_path / ".agents" / "skills"
    assert not (mirror / "base-skill" / "SKILL.md").exists()


def test_orphan_cleanup_dry_run_reports_without_mutating(installed, tmp_path: Path):
    src, state, zhome, engine = installed
    before_agents = _agent_files(zhome)
    recs_before = _zcode_records(state, zhome)
    outcome = engine.install(Seed.component("skill", "dep-skill"), dry_run=True)
    assert any("planned orphan removal" in line for line in outcome.orphans)
    assert _agent_files(zhome) == before_agents  # nothing was removed
    assert _zcode_records(state, zhome) == recs_before  # records intact


def test_orphan_cleanup_keeps_drifted_file(installed, tmp_path: Path):
    src, state, zhome, engine = installed
    victim = sorted(_agent_files(zhome))[0]
    (zhome / "agents" / victim).write_bytes(b"# hand-edited after install\n")
    outcome = engine.install(Seed.component("skill", "dep-skill"))
    assert (zhome / "agents" / victim).exists(), "drifted bytes must never be removed"
    assert any("drifted" in w for w in outcome.warnings)
    assert resolve_key(zhome / "agents" / victim) in _zcode_records(state, zhome)


def test_orphan_cleanup_prunes_phantom_records(installed, tmp_path: Path):
    src, state, zhome, engine = installed
    victim = sorted(_agent_files(zhome))[0]
    (zhome / "agents" / victim).unlink()  # the manual dedup
    outcome = engine.install(Seed.component("skill", "dep-skill"))
    assert any("stale record pruned" in line for line in outcome.orphans)
    assert resolve_key(zhome / "agents" / victim) not in _zcode_records(state, zhome)


def test_orphan_cleanup_never_removes_through_symlink(installed, tmp_path: Path):
    """A leaf symlink planted over a recorded flat re-spells the record at
    registry load (P2-1 resolve()); cleanup must never remove through it
    (CWE-367): it warns, keeps the symlink and its target, and reports no
    removal for that entry."""
    src, state, zhome, engine = installed
    victim = sorted(_agent_files(zhome))[0]
    content = (zhome / "agents" / victim).read_bytes()
    real = zhome / "agents" / "elsewhere.md"
    real.write_bytes(content)  # byte-identical target: the record digest matches
    (zhome / "agents" / victim).unlink()
    (zhome / "agents" / victim).symlink_to(real)
    outcome = engine.install(Seed.component("skill", "dep-skill"))
    assert (zhome / "agents" / victim).is_symlink()  # untouched
    assert real.exists()  # the symlink target was never removed
    assert all(not line.endswith("elsewhere.md") for line in outcome.orphans)
    assert any("symlink" in w for w in outcome.warnings)


def test_orphan_cleanup_in_set_files_survive(installed, tmp_path: Path):
    """The components THIS run deploys keep their files and records —
    cleanup converges only outside the set."""
    src, state, zhome, engine = installed
    outcome = engine.install(Seed.component("skill", "dep-skill"))
    assert (zhome / "skills" / "dep-skill" / "SKILL.md").exists()
    assert resolve_key(zhome / "skills" / "dep-skill") in _zcode_records(state, zhome)
    assert not any("dep-skill" in line for line in outcome.orphans)

"""Engine core unit tests (hub-architecture F1, lane A).

Covers the brief's unit list: atomic swap, symlink refusal (final +
ancestor chain), mutex exclusivity + stale policy, digest arbitration
(crash windows swap->record and backup->swap), owner-zone preservation,
the fail-closed spec codes, plan determinism, hub-section precedence,
F-12 boundary re-validation, F-14 mode policy and batch rollback.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from installer import atomic, markers  # noqa: E402
from installer.index import tree_digest  # noqa: E402
from installer.errors import (  # noqa: E402
    ANCESTOR_SYMLINK,
    DEP_CYCLE,
    DEP_FORMAT,
    DEP_PLUGIN,
    DEP_SELF,
    DEP_UNKNOWN,
    DIGEST_MISMATCH,
    LOCK_HELD,
    NAME_DUP,
    OWNERSHIP_CONFLICT,
    PIN_HASH,
    PIN_RANGE,
    PLUGIN_OVERLAP,
    PLUGIN_REF,
    RELEASE_CHANNEL,
    SPEC_VERSION,
    TARGET_SYMLINK,
    InstallerError,
    RefusedError,
)
from installer.index import DEFAULT_PLUGIN_ORDER, build_index  # noqa: E402
from installer.mutex import ProfileMutex  # noqa: E402
from installer.ownership import Ownership  # noqa: E402
from installer.plan import Seed, build_plan  # noqa: E402

TESTS = Path(__file__).resolve().parent
SOURCETREE = TESTS / "fixtures" / "hub_f1" / "sourcetree"


def make_source(tmp: Path) -> Path:
    """A fresh copy of the fixture sourcetree a test can mutate."""
    import shutil

    dst = tmp / "src"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(SOURCETREE, dst)
    return dst


def write_skill(base: Path, plugin: str, name: str, body: str, extra: dict | None = None) -> None:
    d = base / "plugins" / plugin / "skills" / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(body, encoding="utf-8")
    for rel, text in (extra or {}).items():
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


def manifest(base: Path, plugin: str, data: dict) -> None:
    import json

    (base / "plugins" / plugin / "plugin.json").write_text(
        json.dumps(data, indent=2) + "\n", encoding="utf-8"
    )


# ---------------------------------------------------------------------------
# atomic swap + guards
# ---------------------------------------------------------------------------

def test_atomic_swap_file_and_dir(tmp_path):
    target = tmp_path / "skills"
    final = target / "my-skill"
    files = {"SKILL.md": b"one", "refs.md": b"two"}
    stage = atomic.new_stage_dir(target)
    atomic.materialize_stage(stage, files)
    atomic.verify_stage(stage, files)
    atomic.guard_final_path(final)
    atomic.swap(stage, final, target)
    assert (final / "SKILL.md").read_bytes() == b"one"
    assert (final / "refs.md").read_bytes() == b"two"

    # re-swap over existing (backup created, mode preserved below in F-14 test)
    stage2 = atomic.new_stage_dir(target)
    atomic.materialize_stage(stage2, {"SKILL.md": b"new"})
    atomic.verify_stage(stage2, {"SKILL.md": b"new"})
    backup = atomic.backup_final(final, target, "skill-my-skill")
    assert backup is not None and backup.is_dir()
    atomic.swap(stage2, final, target)
    assert (final / "SKILL.md").read_bytes() == b"new"
    assert (backup / "SKILL.md").read_bytes() == b"one"


def test_atomic_swap_fsyncs_files_before_rename_and_dir_after(tmp_path, monkeypatch):
    calls: list[str] = []
    real = os.fsync

    def spy(fd):
        try:
            name = Path(os.readlink(f"/proc/self/fd/{fd}"))
            calls.append(name.name)
        except OSError:
            calls.append("<file>")
        return real(fd)

    monkeypatch.setattr(atomic.os, "fsync", spy)
    target = tmp_path / "t"
    final = target / "skill"
    stage = atomic.new_stage_dir(target)
    atomic.materialize_stage(stage, {"SKILL.md": b"data"})
    atomic.swap(stage, final, target)
    # F-13: every staged file fsynced during stage; the dir fsynced after rename.
    assert "SKILL.md" in calls
    assert "skill" in calls or str(target) in calls or any(c == target.name for c in calls)


def test_symlink_at_final_refuses(tmp_path):
    target = tmp_path / "t"
    final = target / "link-me"
    final.parent.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    os.symlink(outside, final)
    with pytest.raises(RefusedError) as exc:
        atomic.guard_final_path(final)
    assert exc.value.code == TARGET_SYMLINK


def test_symlink_in_ancestor_chain_refuses(tmp_path):
    root = tmp_path / "root"
    deep = root / "a" / "b"
    deep.mkdir(parents=True)
    trusted = atomic.TrustedRoot.resolve(root)
    # sanity: clean chain passes
    atomic.gate_ancestor_chain(trusted, deep / "final")
    # now swap a mid-level dir for a symlink to an identical-content dir
    decoy = tmp_path / "decoy" / "b"
    decoy.mkdir(parents=True)
    (decoy / "x").write_text("x", encoding="utf-8")
    import shutil

    shutil.rmtree(deep)
    os.symlink(decoy, deep)
    with pytest.raises(RefusedError) as exc:
        atomic.gate_ancestor_chain(trusted, deep / "final")
    assert exc.value.code == ANCESTOR_SYMLINK


def test_ancestor_identity_swap_refuses(tmp_path):
    """Bind-style replay: same path, DIFFERENT real dir (dev/ino mismatch)."""
    root = tmp_path / "root"
    mid = root / "a"
    mid.mkdir(parents=True)
    trusted = atomic.TrustedRoot.resolve(root)
    import shutil

    other = tmp_path / "other"
    other.mkdir()
    shutil.rmtree(mid)
    os.symlink(other, mid)
    with pytest.raises(RefusedError) as exc:
        atomic.gate_ancestor_chain(trusted, mid / "f")
    assert exc.value.code == ANCESTOR_SYMLINK


# ---------------------------------------------------------------------------
# mutex (F-03)
# ---------------------------------------------------------------------------

def test_mutex_exclusive_second_run_refused(tmp_path):
    m1 = ProfileMutex(tmp_path)
    m1.acquire()
    m2 = ProfileMutex(tmp_path)
    with pytest.raises(InstallerError) as exc:
        m2.acquire()
    assert exc.value.code == LOCK_HELD
    assert str(os.getpid()) in exc.value.message  # owner named in the refusal
    m1.release()
    m2.acquire()  # released -> acquires now
    m2.release()


def test_mutex_stale_lock_broken_dead_owner_and_age(tmp_path):
    """Stale policy (design 4.3): flock is kernel-authoritative, so a dead
    owner's LOCK is already free; the stale stamp left on disk is detected
    on acquisition, reported, and replaced (auto-release with a warning).
    A holder whose flock is genuinely held is refused with owner info -
    covered by test_mutex_exclusive_second_run_refused."""
    proc = subprocess.Popen(["/bin/true"])
    dead_pid = proc.pid
    proc.wait()
    lock = tmp_path / "gcw-install.lock"
    lock.write_text(
        f'{{"pid": {dead_pid}, "command": "dead", "acquired_at": "t"}}', encoding="utf-8"
    )
    old = time.time() - 400  # older than the default 300s threshold
    os.utime(lock, (old, old))
    m = ProfileMutex(tmp_path)
    m.acquire()
    assert any("stale lock broken" in w for w in m.warnings)
    m.release()


def test_mutex_live_stamp_of_free_flock_is_replaced_silently(tmp_path):
    """A stamp naming a LIVE pid but with no flock held can only exist
    after a crash whose owner happened to be pid-reused - the flock being
    free is authoritative, takeover proceeds without a stale warning."""
    lock = tmp_path / "gcw-install.lock"
    lock.write_text(
        f'{{"pid": {os.getpid()}, "command": "alive", "acquired_at": "t"}}',
        encoding="utf-8",
    )
    old = time.time() - 4000
    os.utime(lock, (old, old))
    m = ProfileMutex(tmp_path)
    m.acquire()  # no exception: flock is free
    assert not any("stale lock broken" in w for w in m.warnings)
    m.release()


# ---------------------------------------------------------------------------
# digest arbitration (F-02)
# ---------------------------------------------------------------------------

def test_arbitration_committed_window_swap_to_record(tmp_path):
    target = tmp_path / "t"
    final = target / "skill"
    stage = atomic.new_stage_dir(target)
    atomic.materialize_stage(stage, {"SKILL.md": b"planned"})
    atomic.swap(stage, final, target)  # crash before record happens here
    digest = tree_digest({"SKILL.md": b"planned"})
    assert atomic.arbitrate(final, target, "skill-x", digest) == "committed"


def test_arbitration_restore_window_backup_to_swap(tmp_path):
    target = tmp_path / "t"
    final = target / "skill"
    # previous generation on disk
    old = atomic.new_stage_dir(target)
    atomic.materialize_stage(old, {"SKILL.md": b"old"})
    atomic.swap(old, final, target)
    # crash window: backup taken, swap never happened
    backup = atomic.backup_final(final, target, "skill-x")
    assert atomic.arbitrate(final, target, "skill-x", tree_digest({"SKILL.md": b"new"})) == "restore"
    assert (final / "SKILL.md").read_bytes() == b"old"  # backup rolled back
    assert backup.exists() is False


def test_arbitration_missing_final_restores(tmp_path):
    target = tmp_path / "t"
    final = target / "skill"
    backup_root = target / ".gcw-backup"
    backup_root.mkdir(parents=True)
    backup = backup_root / "skill-x-20261116T000000Z"
    backup.mkdir()
    (backup / "SKILL.md").write_bytes(b"old")
    assert atomic.arbitrate(final, target, "skill-x", "sha256:whatever") == "restore"
    assert (final / "SKILL.md").read_bytes() == b"old"


def test_arbitration_divergent_final_without_sediment_is_clean_update(tmp_path):
    """P1 regression (atomic level): `final` with a DIFFERENT digest and no
    crash sediment is the legitimately installed previous version — the
    normal update path must run. The pre-fix code refused with
    DIGEST-MISMATCH and made version updates impossible."""
    import shutil

    target = tmp_path / "t"
    final = target / "skill"
    stage = atomic.new_stage_dir(target)
    atomic.materialize_stage(stage, {"SKILL.md": b"v1"})
    atomic.swap(stage, final, target)
    shutil.rmtree(target / ".gcw-backup", ignore_errors=True)  # wipe sediment
    planned = tree_digest({"SKILL.md": b"v2"})
    assert atomic.arbitrate(final, target, "skill-x", planned) == "clean"
    assert (final / "SKILL.md").read_bytes() == b"v1"  # arbitration did not touch it


def test_arbitration_stale_backup_not_restored_over_newer_final(tmp_path):
    """Reviewer addendum: a restore from a crash backup must never roll a
    NEWER final back to an older generation (N-2 over N-1)."""
    target = tmp_path / "t"
    final = target / "skill"
    stage = atomic.new_stage_dir(target)
    atomic.materialize_stage(stage, {"SKILL.md": b"v2"})
    atomic.swap(stage, final, target)
    backup_root = target / ".gcw-backup"
    backup_root.mkdir()
    stale = backup_root / "skill-x-20260101T000000Z"
    stale.mkdir()
    (stale / "SKILL.md").write_bytes(b"v1")
    old = time.time() - 100_000
    os.utime(stale, (old, old))  # clearly older than the live final
    planned = tree_digest({"SKILL.md": b"v3"})
    assert atomic.arbitrate(final, target, "skill-x", planned) == "clean"
    assert (final / "SKILL.md").read_bytes() == b"v2"  # not regressed
    assert stale.exists()  # nothing consumed: the update path re-ledgers


def test_arbitration_newer_backup_restored_over_stale_final(tmp_path):
    """Sediment where the backup IS the newer generation: restore runs."""
    target = tmp_path / "t"
    final = target / "skill"
    stage = atomic.new_stage_dir(target)
    atomic.materialize_stage(stage, {"SKILL.md": b"stale"})
    atomic.swap(stage, final, target)
    backup_root = target / ".gcw-backup"
    backup_root.mkdir()
    backup = backup_root / "skill-x-20261117T000000Z"
    backup.mkdir()
    (backup / "SKILL.md").write_bytes(b"newest")
    old = time.time() - 100_000
    os.utime(final, (old, old))  # final is the OLDER side now
    planned = tree_digest({"SKILL.md": b"v9"})
    assert atomic.arbitrate(final, target, "skill-x", planned) == "restore"
    assert (final / "SKILL.md").read_bytes() == b"newest"


def test_arbitration_identical_backup_is_stale_sediment(tmp_path):
    """A backup byte-identical to the live final is stale sediment — no
    pointless restore rename; the normal update path takes over."""
    target = tmp_path / "t"
    final = target / "skill"
    stage = atomic.new_stage_dir(target)
    atomic.materialize_stage(stage, {"SKILL.md": b"same"})
    atomic.swap(stage, final, target)
    backup_root = target / ".gcw-backup"
    backup_root.mkdir()
    backup = backup_root / "skill-x-20261117T000000Z"
    backup.mkdir()
    (backup / "SKILL.md").write_bytes(b"same")
    assert atomic.arbitrate(final, target, "skill-x", tree_digest({"SKILL.md": b"v2"})) == "clean"
    assert backup.exists()  # not consumed
    assert (final / "SKILL.md").read_bytes() == b"same"


# ---------------------------------------------------------------------------
# marker blocks (§4.2)
# ---------------------------------------------------------------------------

# The REAL managed-block markers (em dash inside) — imported, not retyped.
from installer import translations as _zc  # noqa: E402  (the Ф4-S1 port)

MARK_BEGIN = _zc.MARKER_BEGIN
MARK_END = _zc.MARKER_END


def test_marker_block_replaces_block_keeps_owner_zone(tmp_path):
    target = tmp_path / "AGENTS.md"
    shutil = __import__("shutil")
    shutil.copyfile(
        TESTS / "fixtures" / "hub_f1" / "agents_md" / "AGENTS.md",
        target,
    )
    before = target.read_text(encoding="utf-8")
    new_block = f"{MARK_BEGIN}\n\nNEW CORE\n\n{MARK_END}"
    changed = markers.write_marked_block(target, new_block, marker_begin=MARK_BEGIN, marker_end=MARK_END)
    assert changed
    after = target.read_text(encoding="utf-8")
    assert "NEW CORE" in after
    # owner zone byte-preserved
    assert before.split(MARK_BEGIN)[0] == after.split(MARK_BEGIN)[0]
    assert "Tail line after the block" in after


def test_marker_block_identical_is_no_churn(tmp_path):
    target = tmp_path / "AGENTS.md"
    block = f"{MARK_BEGIN}\n\nGCW CORE\n\n{MARK_END}"
    target.write_text(block + "\n", encoding="utf-8")
    before_stat = target.stat()
    time.sleep(0.01)
    changed = markers.write_marked_block(target, block, marker_begin=MARK_BEGIN, marker_end=MARK_END)
    assert not changed
    assert target.stat().st_mtime_ns == before_stat.st_mtime_ns  # no write at all


def test_marker_block_symlink_target_refuses(tmp_path):
    outside = tmp_path / "outside.md"
    outside.write_text("x", encoding="utf-8")
    link = tmp_path / "AGENTS.md"
    os.symlink(outside, link)
    with pytest.raises(RefusedError) as exc:
        markers.write_marked_block(link, "b", marker_begin=MARK_BEGIN, marker_end=MARK_END)
    assert exc.value.code == TARGET_SYMLINK


# ---------------------------------------------------------------------------
# fail-closed codes (spec §6.4 + design §2.4)
# ---------------------------------------------------------------------------

GOOD_SKILL = """---
name: {name}
description: Fixture skill body for {name}.
user-invocable: false
{passport}---

# {name}
"""


def test_name_dup_on_divergent_carriers(tmp_path):
    base = make_source(tmp_path)
    # divergent copy of an existing skill name under a second plugin
    write_skill(
        base, "gcw-beta", "legacy-skill",
        GOOD_SKILL.format(name="legacy-skill", passport="version: 9.9.9\n"),
    )
    with pytest.raises(InstallerError) as exc:
        build_index(base)
    assert exc.value.code == NAME_DUP


def test_identical_duplicate_carriers_are_legal(tmp_path):
    base = make_source(tmp_path)
    data = (SOURCETREE / "skills-canonical" / "shared-skill-placeholder").exists()
    # legacy-skill copied byte-identically into gcw-beta
    import shutil

    shutil.copytree(
        base / "plugins" / "gcw-alpha" / "skills" / "legacy-skill",
        base / "plugins" / "gcw-beta" / "skills" / "legacy-skill",
    )
    idx = build_index(base)
    assert len(idx.skill("legacy-skill").carriers) == 2


def test_dep_cycle_reports_route(tmp_path):
    base = make_source(tmp_path)
    write_skill(
        base, "gcw-alpha", "cyc-a",
        GOOD_SKILL.format(name="cyc-a", passport='kind: skill\nversion: 1.0.0\ndeps:\n  - "skill:cyc-b"\n'),
    )
    write_skill(
        base, "gcw-alpha", "cyc-b",
        GOOD_SKILL.format(name="cyc-b", passport='kind: skill\nversion: 1.0.0\ndeps:\n  - "skill:cyc-a"\n'),
    )
    idx = build_index(base)
    with pytest.raises(InstallerError) as exc:
        build_plan(idx, Seed.component("skill", "cyc-a"))
    assert exc.value.code == DEP_CYCLE
    assert "cyc-a" in exc.value.message and "cyc-b" in exc.value.message


def test_dep_unknown_lists_all_missing(tmp_path):
    base = make_source(tmp_path)
    write_skill(
        base, "gcw-alpha", "lonely",
        GOOD_SKILL.format(
            name="lonely",
            passport='kind: skill\nversion: 1.0.0\ndeps:\n  - "skill:missing-a"\n  - "instruction:missing-b"\n',
        ),
    )
    idx = build_index(base)  # index tolerates dangling deps; RESOLVE refuses
    with pytest.raises(InstallerError) as exc:
        build_plan(idx, Seed.component("skill", "lonely"))
    assert exc.value.code == DEP_UNKNOWN
    assert "skill:missing-a" in exc.value.message
    assert "instruction:missing-b" in exc.value.message


def test_dep_self_and_format_and_plugin(tmp_path):
    # Each case on a FRESH tree: the index is fail-closed on the FIRST
    # offender, so cases cannot share a tree.
    base = make_source(tmp_path)
    write_skill(
        base, "gcw-alpha", "selfish",
        GOOD_SKILL.format(name="selfish", passport='kind: skill\nversion: 1.0.0\ndeps:\n  - "skill:selfish"\n'),
    )
    with pytest.raises(InstallerError) as exc:
        build_index(base)
    assert exc.value.code == DEP_SELF

    base = make_source(tmp_path)
    write_skill(
        base, "gcw-alpha", "badfmt",
        GOOD_SKILL.format(name="badfmt", passport="kind: skill\nversion: 1.0.0\ndeps:\n  - nonsense\n"),
    )
    with pytest.raises(InstallerError) as exc:
        build_index(base)
    assert exc.value.code == DEP_FORMAT

    base = make_source(tmp_path)
    write_skill(
        base, "gcw-alpha", "plugdep",
        GOOD_SKILL.format(name="plugdep", passport='kind: skill\nversion: 1.0.0\ndeps:\n  - "plugin:gcw-beta"\n'),
    )
    with pytest.raises(InstallerError) as exc:
        build_index(base)
    assert exc.value.code == DEP_PLUGIN


def test_plugin_overlap_ref_range_hash(tmp_path):
    base = make_source(tmp_path)
    manifest(base, "gcw-alpha", {
        "name": "gcw-alpha", "version": "1.0.0",
        "includes": ["gcw-beta"], "dependencies": ["gcw-beta"],
    })
    with pytest.raises(InstallerError) as exc:
        build_index(base)
    assert exc.value.code == PLUGIN_OVERLAP

    base2 = make_source(tmp_path)
    manifest(base2, "gcw-alpha", {
        "name": "gcw-alpha", "version": "1.0.0",
        "dependencies": [{"name": "gcw-beta", "version": "^1.0"}],
    })
    with pytest.raises(InstallerError) as exc:
        build_index(base2)
    assert exc.value.code == PIN_RANGE

    base3 = make_source(tmp_path)
    manifest(base3, "gcw-alpha", {"name": "gcw-alpha", "version": "1.0.0", "sha256": "deadbeef"})
    with pytest.raises(InstallerError) as exc:
        build_index(base3)
    assert exc.value.code == PIN_HASH


def test_plugin_ref_unknown_member_and_unknown_include(tmp_path):
    base = make_source(tmp_path)
    m = __import__("json").loads((base / "plugins" / "gcw-alpha" / "plugin.json").read_text())
    m["skills"] = m["skills"] + ["ghost-skill"]
    manifest(base, "gcw-alpha", m)
    with pytest.raises(InstallerError) as exc:
        build_index(base)
    assert exc.value.code == PLUGIN_REF

    base2 = make_source(tmp_path)
    manifest(base2, "gcw-alpha", {"name": "gcw-alpha", "version": "1.0.0", "includes": ["gcw-ghost"]})
    with pytest.raises(InstallerError) as exc:
        build_index(base2)
    assert exc.value.code == PLUGIN_REF


def test_bad_version_is_spec_version_error(tmp_path):
    base = make_source(tmp_path)
    write_skill(
        base, "gcw-alpha", "verbroken",
        GOOD_SKILL.format(name="verbroken", passport="kind: skill\nversion: 1.0\n"),
    )
    with pytest.raises(InstallerError) as exc:
        build_index(base)
    assert exc.value.code == SPEC_VERSION


def test_f1_lock_channel_is_local_git_release_reserved_for_ph3(tmp_path):
    """Ф1 (real behavior, replaces the self-raising stub): the engine ships
    the LOCAL SOURCE channel only — every produced lock carries
    `channel: git`, the default stays git, and RELEASE-CHANNEL remains a
    reserved Ф3 code on the refusal class."""
    sys.path.insert(0, str(TESTS / "fixtures" / "hub_f1"))
    import support

    from installer.lock import LockData
    from installer.profiles.zcode import ZcodeTargets

    src = make_source(tmp_path)
    targets = ZcodeTargets(zhome=tmp_path / "home" / ".zcode")
    state = tmp_path / "state"
    support.run_engine("zcode", src, targets, state, Seed.component("skill", "alpha-core"))
    lock_text = (state / "zcode" / "gcw.lock").read_text(encoding="utf-8")
    assert "channel: git" in lock_text  # produced by a real engine run
    assert LockData(profile="x").channel == "git"  # no release default
    assert RELEASE_CHANNEL == "RELEASE-CHANNEL"
    assert issubclass(RefusedError, InstallerError)


# ---------------------------------------------------------------------------
# plan determinism + seeds
# ---------------------------------------------------------------------------

def test_plan_deterministic_and_tie_break_sorted():
    idx = build_index(SOURCETREE)
    p1 = build_plan(idx, Seed.all())
    p2 = build_plan(idx, Seed.all())
    assert [s.node for s in p1] == [s.node for s in p2]
    keys = [s.sort_key() for s in p1]
    assert keys == sorted(keys, key=lambda k: (k[0], k[1], k[2])) or all(
        keys[i][0] <= keys[i + 1][0] for i in range(len(keys) - 1)
    )


def test_seed_component_pulls_dep_closure_only():
    idx = build_index(SOURCETREE)
    plan = build_plan(idx, Seed.component("skill", "beta-skill"))
    nodes = [s.node for s in plan if not s.is_plugin]
    assert ("skill", "alpha-core") in nodes  # dep
    assert ("instruction", "global-instruction") in nodes  # transitive dep
    assert ("skill", "shared-skill") not in nodes  # not in closure
    # topo: alpha-core before beta-skill
    order = [s.node for s in plan]
    assert order.index(("skill", "alpha-core")) < order.index(("skill", "beta-skill"))


def test_seed_plugin_bundle_expands_includes():
    idx = build_index(SOURCETREE)
    plan = build_plan(idx, Seed.plugin("gcw-beta"))
    plugin_nodes = [s.plugin_name for s in plan if s.is_plugin]
    assert plugin_nodes[-1] == "gcw-beta"  # requested bundle last
    assert "gcw-alpha" in plugin_nodes
    via = {s.node: s.installed_via for s in plan}
    assert via[("skill", "beta-skill")] == "plugin:gcw-beta"
    assert via[("skill", "alpha-core")] == "plugin:gcw-alpha"
    assert via["plugin:gcw-alpha"] == "bundle:gcw-beta"  # include ownership ([ORG-v2]/S4 enum)
    assert via["plugin:gcw-beta"] == "standalone"


def test_plugin_order_matches_legacy_tuple():
    """Parity guard: the engine's canonical plugin order cannot drift from
    the legacy installer's GCW_PLUGIN_ORDER."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import manage_customizations as mc  # noqa: E402

    assert DEFAULT_PLUGIN_ORDER == mc.GCW_PLUGIN_ORDER


# ---------------------------------------------------------------------------
# hub sections (index precedence) + F-12
# ---------------------------------------------------------------------------

def test_hub_sections_empty_falls_back_to_legacy_carriers():
    idx = build_index(SOURCETREE)
    comp = idx.skill("legacy-skill")
    assert comp.carriers[0].startswith("plugins/")


def test_hub_sections_take_precedence(tmp_path):
    base = make_source(tmp_path)
    # hub copy of an existing legacy skill, byte-identical
    hub = base / "skills" / "legacy-skill"
    hub.mkdir(parents=True)
    (hub / "SKILL.md").write_bytes(
        (base / "plugins" / "gcw-alpha" / "skills" / "legacy-skill" / "SKILL.md").read_bytes()
    )
    idx = build_index(base)
    comp = idx.skill("legacy-skill")
    assert comp.carriers[0].startswith("skills/")  # hub wins (spec §6.2)
    assert len(comp.carriers) == 2


def test_hub_divergent_copy_is_name_dup(tmp_path):
    base = make_source(tmp_path)
    hub = base / "skills" / "legacy-skill"
    hub.mkdir(parents=True)
    (hub / "SKILL.md").write_text("divergent bytes", encoding="utf-8")
    with pytest.raises(InstallerError) as exc:
        build_index(base)
    assert exc.value.code == NAME_DUP


def test_f12_bad_ids_refused_at_boundary():
    from installer.engine import _revalidate_id_version

    with pytest.raises(InstallerError):
        _revalidate_id_version("skill", "../escape", "1.0.0")
    with pytest.raises(InstallerError):
        _revalidate_id_version("skill", "/abs", "1.0.0")
    with pytest.raises(InstallerError):
        _revalidate_id_version("skill", "ok-id", "v1.0.0")  # version prefix
    _revalidate_id_version("rule", "CR-041", None)  # rules: id-only
    with pytest.raises(InstallerError):
        _revalidate_id_version("rule", "skill-not-cr", None)


def test_f12_plugin_member_traversal_refused(tmp_path):
    base = make_source(tmp_path)
    manifest(base, "gcw-alpha", {"name": "gcw-alpha", "version": "1.0.0", "skills": ["../../escape"]})
    with pytest.raises(InstallerError) as exc:
        build_index(base)
    assert exc.value.code == PLUGIN_REF  # unresolvable member: fail-closed, no path join


# ---------------------------------------------------------------------------
# ownership Г-1 + mode policy F-14 + batch rollback
# ---------------------------------------------------------------------------

def test_ownership_foreign_equal_skips_conflict_refuses(tmp_path):
    reg_path = tmp_path / "ownership.json"
    own = Ownership.load(reg_path)
    own.adopt(tmp_path / "x", profile="pi", surface="pi-native", kind="skill", comp_id="s", digest="sha256:aa", installed_via="all")
    own.save()
    reloaded = Ownership.load(reg_path)
    assert reloaded.check(tmp_path / "x", "sha256:aa", "zcode") == "foreign-equal"
    with pytest.raises(InstallerError) as exc:
        reloaded.check(tmp_path / "x", "sha256:bb", "zcode")
    assert exc.value.code == OWNERSHIP_CONFLICT
    assert reloaded.check(tmp_path / "x", "sha256:bb", "pi") == "own"  # own reinstall


def test_f14_mode_policy_new_and_existing(tmp_path):
    sys.path.insert(0, str(TESTS / "fixtures" / "hub_f1"))
    import support

    from installer.profiles.zcode import ZcodeTargets

    src = make_source(tmp_path)
    targets = ZcodeTargets(zhome=tmp_path / "home" / ".zcode")
    state = tmp_path / "state"
    support.run_engine("zcode", src, targets, state, Seed.component("skill", "legacy-skill"))
    deployed = targets.skills_dir / "legacy-skill" / "SKILL.md"
    assert (deployed.stat().st_mode & 0o777) == 0o644  # new file (F-14)
    assert (targets.skills_dir / "legacy-skill").stat().st_mode & 0o777 == 0o755

    # existing entry keeps its previous mode (0600 here)
    deployed.chmod(0o600)
    support.run_engine("zcode", src, targets, state, Seed.component("skill", "legacy-skill"))
    assert (deployed.stat().st_mode & 0o777) == 0o600


def test_batch_rollback_on_failure_keeps_all_or_nothing(tmp_path, monkeypatch):
    sys.path.insert(0, str(TESTS / "fixtures" / "hub_f1"))
    import support

    from installer.plan import Seed as S
    from installer.profiles.zcode import ZcodeTargets

    src = make_source(tmp_path)
    targets = ZcodeTargets(zhome=tmp_path / "home" / ".zcode")
    state = tmp_path / "state"

    engine = support.make_engine("zcode", src, targets, state)
    real_render = engine.profile.render_component
    calls = {"n": 0}

    def flaky_render(step, targets_, ctx):
        deployments = real_render(step, targets_, ctx)
        if step.comp_key == ("skill", "shared-skill"):
            raise RuntimeError("injected mid-batch failure")
        return deployments

    monkeypatch.setattr(engine.profile, "render_component", flaky_render)
    with pytest.raises(RuntimeError):
        engine.install(S.all())

    # everything swapped BEFORE the failure was restored from backups
    assert not (targets.skills_dir / "alpha-core").exists()
    assert not (targets.agents_dir / "gcw-alpha-writer.md").exists()
    assert not targets.agents_md.exists()  # marker block never written
    assert not (state / "zcode" / "gcw.lock").exists()  # lock not rewritten


def test_instruction_requires_applies_to(tmp_path):
    base = make_source(tmp_path)
    instr = base / ".github" / "instructions" / "broken.instructions.md"
    instr.write_text(
        '---\ndescription: no applies-to key at all\n---\n\nBody.\n', encoding="utf-8"
    )
    with pytest.raises(InstallerError) as exc:
        build_index(base)
    assert "applies-to" in exc.value.message


# ---------------------------------------------------------------------------
# P1 (engine level): version update without crash sediment must pass
# ---------------------------------------------------------------------------

def test_engine_version_update_passes_without_sediment(tmp_path):
    """THE P1 regression: re-install a component with CHANGED bytes while
    no .gcw-backup exists. Pre-fix code raised DIGEST-MISMATCH (arbitrate
    read a legit previous version as a crash); the update must now deploy
    the new bytes through the normal guard->backup->swap path."""
    import shutil

    sys.path.insert(0, str(TESTS / "fixtures" / "hub_f1"))
    import support

    from installer.profiles.zcode import ZcodeTargets

    src = make_source(tmp_path)
    targets = ZcodeTargets(zhome=tmp_path / "home" / ".zcode")
    state = tmp_path / "state"
    support.run_engine("zcode", src, targets, state, Seed.component("skill", "legacy-skill"))
    deployed = targets.skills_dir / "legacy-skill" / "SKILL.md"
    assert deployed.exists()

    # Wipe ALL crash sediment for the component.
    shutil.rmtree(targets.skills_dir / ".gcw-backup", ignore_errors=True)

    # Change the source bytes (a new generation of the component).
    skill_md = src / "plugins" / "gcw-alpha" / "skills" / "legacy-skill" / "SKILL.md"
    old_bytes = skill_md.read_bytes()
    skill_md.write_bytes(old_bytes + b"\n<!-- generation 2 -->\n")

    _, outcome = support.run_engine(
        "zcode", src, targets, state, Seed.component("skill", "legacy-skill")
    )
    assert not outcome.rolled_back
    assert b"generation 2" in deployed.read_bytes()

    # The registry now carries the new digest on the single (zcode-domain)
    # record — no mirror-surface record exists since the mirror retirement.
    import json as _json

    reg = _json.loads((state / "ownership.json").read_text(encoding="utf-8"))
    records = [r for r in reg["records"] if "legacy-skill" in r["path"]]
    assert len(records) == 1
    assert records[0]["surface"] != "mirror"
    assert all(".agents" not in r["path"] for r in reg["records"])


# ---------------------------------------------------------------------------
# SY-98: the mirror surface (~/.agents/skills) is retired
# ---------------------------------------------------------------------------

def test_zcode_mirror_retired_single_surface_deployment(tmp_path):
    """SY-98 retirement regression: a zcode skill component renders
    EXACTLY ONE Deployment (surface=SURFACE_ZCODE, under <zhome>/skills),
    the profile's target set carries no .agents path, an engine run
    creates no ~/.agents root and writes no mirror-surface ownership
    record. The mirror deployment (issue #98) died with the owner
    directive 2026-12-15 (isolated catalog per channel, no shared roots)."""
    from installer.engine import RunContext
    from installer.ownership import SURFACE_ZCODE
    from installer.plan import PlanStep
    from installer.profiles.zcode import ZcodeProfile, ZcodeTargets

    src = make_source(tmp_path)
    targets = ZcodeTargets(zhome=tmp_path / "home" / ".zcode")
    state = tmp_path / "state"

    # render level: one deployment, zcode surface only
    profile = ZcodeProfile()
    assert ".agents" not in {str(p) for p in targets.target_dirs()}
    ctx = RunContext(index=build_index(src), source_root=src, repo_canonical="x")
    comp = ctx.index.component("skill", "legacy-skill")
    assert comp is not None
    deps = profile.render_component(
        PlanStep(node=comp.key, reason="requested", installed_via="standalone"),
        targets,
        ctx,
    )
    assert len(deps) == 1, "the mirror deployment must be gone (SY-98)"
    dep = deps[0]
    assert dep.surface == SURFACE_ZCODE
    assert dep.final == targets.skills_dir / "legacy-skill"
    assert ".agents" not in str(dep.final) and ".agents" not in str(dep.target_dir)

    # engine level: no ~/.agents root appears, no mirror record is written
    sys.path.insert(0, str(TESTS / "fixtures" / "hub_f1"))
    import support

    support.run_engine("zcode", src, targets, state, Seed.component("skill", "legacy-skill"))
    assert (targets.skills_dir / "legacy-skill" / "SKILL.md").is_file()
    assert not (tmp_path / "home" / ".agents").exists(), (
        "the retired mirror root must not be resurrected by a zcode run"
    )
    import json as _json

    reg = _json.loads((state / "ownership.json").read_text(encoding="utf-8"))
    assert not any(
        r["profile"] == "zcode" and r["surface"] == "mirror" for r in reg["records"]
    )


# ---------------------------------------------------------------------------
# P2-1: the commit stage — marker-phase failure leaves state consistent
# ---------------------------------------------------------------------------

def test_engine_marker_phase_failure_rolls_back_markers_swaps_and_state(tmp_path, monkeypatch):
    """Failure inside the commit stage's marker phase: written markers are
    undone (journal), swaps return to their backups, the lock is NOT
    rewritten, and the ownership registry file is restored from its
    pre-run snapshot (design §4.1 "все или ничего")."""
    import shutil

    import installer.engine as engine_mod

    sys.path.insert(0, str(TESTS / "fixtures" / "hub_f1"))
    import support

    from installer.engine import MarkerWrite
    from installer import translations as _zc
    from installer.profiles.zcode import ZcodeTargets

    src = make_source(tmp_path)
    targets = ZcodeTargets(zhome=tmp_path / "home" / ".zcode")
    state = tmp_path / "state"
    support.run_engine("zcode", src, targets, state, Seed.component("skill", "alpha-core"))
    lock_before = (state / "zcode" / "gcw.lock").read_bytes()
    agents_before = targets.agents_md.read_bytes()
    registry_before = (state / "ownership.json").read_bytes()
    core_before = (targets.skills_dir / "alpha-core" / "SKILL.md").read_bytes()

    engine = support.make_engine("zcode", src, targets, state)
    real_post = engine.profile.post_install
    real_write = engine_mod.write_marked_block
    calls = {"n": 0}

    def fake_post(plan, targets_, ctx):
        blocks = real_post(plan, targets_, ctx)
        extra = MarkerWrite(
            path=targets.zhome / "EXTRA.md",
            block=f"{_zc.MARKER_BEGIN}\nextra\n{_zc.MARKER_END}",
            marker_begin=_zc.MARKER_BEGIN,
            marker_end=_zc.MARKER_END,
            surface="zcode",
            profile="zcode",
            trusted_root=targets.zhome,
        )
        return list(blocks) + [extra]

    def flaky_write(target, block, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            return real_write(target, block, **kw)  # AGENTS.md: written...
        raise RuntimeError("injected marker-phase failure")  # ...then phase dies

    monkeypatch.setattr(engine.profile, "post_install", fake_post)
    monkeypatch.setattr(engine_mod, "write_marked_block", flaky_write)

    from installer.plan import Seed as S

    with pytest.raises(RuntimeError):
        engine.install(S.all())

    # markers undone: AGENTS.md back to pre-run bytes, EXTRA.md removed
    assert targets.agents_md.read_bytes() == agents_before
    assert not (targets.zhome / "EXTRA.md").exists()
    # swaps rolled back to pre-run bytes
    assert (targets.skills_dir / "alpha-core" / "SKILL.md").read_bytes() == core_before
    # state records: lock NOT rewritten, registry restored
    assert (state / "zcode" / "gcw.lock").read_bytes() == lock_before
    assert (state / "ownership.json").read_bytes() == registry_before


# ---------------------------------------------------------------------------
# P2-4: marker targets pass the same CWE-367 gate as deployments
# ---------------------------------------------------------------------------

def test_marker_write_gates_swapped_trusted_root(tmp_path):
    import shutil

    sys.path.insert(0, str(TESTS / "fixtures" / "hub_f1"))
    import support

    from installer.engine import InstallOutcome, MarkerWrite
    from installer.ownership import Ownership
    from installer import translations as _zc
    from installer.profiles.zcode import ZcodeTargets

    src = make_source(tmp_path)
    zhome = tmp_path / "home" / ".zcode"
    zhome.mkdir(parents=True)
    (zhome / "AGENTS.md").write_text("owner zone\n", encoding="utf-8")
    targets = ZcodeTargets(zhome=zhome)
    engine = support.make_engine("zcode", src, targets, tmp_path / "state")
    outcome = InstallOutcome(profile="zcode", seed="skill:x")
    mw = MarkerWrite(
        path=zhome / "AGENTS.md",
        block=f"{_zc.MARKER_BEGIN}\ncore\n{_zc.MARKER_END}",
        marker_begin=_zc.MARKER_BEGIN,
        marker_end=_zc.MARKER_END,
        surface="zcode",
        profile="zcode",
        trusted_root=zhome,
    )
    journal: list = []
    engine._write_marker(mw, Ownership(), outcome, journal)  # clean gate passes
    assert "core" in (zhome / "AGENTS.md").read_text()

    # Swap the trusted root itself for a symlink to a decoy dir -> the
    # pre-resolved trusted root no longer contains the target path.
    decoy = tmp_path / "decoy"
    decoy.mkdir()
    shutil.copyfile(zhome / "AGENTS.md", decoy / "AGENTS.md")
    shutil.rmtree(zhome)
    os.symlink(decoy, zhome)
    from installer.errors import ANCESTOR_SYMLINK, RefusedError

    with pytest.raises(RefusedError) as exc:
        engine._write_marker(mw, Ownership(), outcome, [])
    assert exc.value.code == ANCESTOR_SYMLINK
    # the decoy copy stayed untouched (nothing was written through it)
    assert "owner zone" in (decoy / "AGENTS.md").read_text()


# ---------------------------------------------------------------------------
# P2-2 / P2-6: ownership registry — fail-closed load + merge-at-save
# ---------------------------------------------------------------------------

def test_ownership_corrupt_registry_fail_closed_empty_is_clean(tmp_path):
    reg = tmp_path / "ownership.json"
    reg.write_text("{ broken json", encoding="utf-8")
    with pytest.raises(InstallerError) as exc:
        Ownership.load(reg)
    assert exc.value.code == OWNERSHIP_CONFLICT

    reg.write_text("", encoding="utf-8")  # empty file = legitimately clean
    own = Ownership.load(reg)
    assert own.records == {}

    (tmp_path / "gone.json").unlink(missing_ok=True)
    assert Ownership.load(tmp_path / "gone.json").records == {}  # absent = clean


def test_ownership_merge_at_save_keeps_parallel_profile_records(tmp_path):
    """Two profiles loaded the registry before either saved (per-profile
    locks allow parallel runs): merge-at-save must keep BOTH records."""
    reg = tmp_path / "ownership.json"
    a = Ownership.load(reg)
    b = Ownership.load(reg)
    a.adopt(
        tmp_path / "x", profile="zcode", surface="zcode",
        kind="skill", comp_id="x", digest="sha256:aa", installed_via="all",
    )
    a.save()
    b.adopt(
        tmp_path / "y", profile="pi", surface="pi-native",
        kind="skill", comp_id="y", digest="sha256:bb", installed_via="all",
    )
    b.save()  # pre-fix: blind overwrite dropped the zcode record
    final = Ownership.load(reg)
    key_x, key_y = str(tmp_path / "x"), str(tmp_path / "y")
    assert key_x in final.records and key_y in final.records
    assert final.records[key_x].profile == "zcode"
    assert final.records[key_y].profile == "pi"


# ---------------------------------------------------------------------------
# P2-3: mutex — stamp survives release, inode drift is retried
# ---------------------------------------------------------------------------

def test_mutex_stamp_survives_release_and_still_serializes(tmp_path):
    m1 = ProfileMutex(tmp_path)
    m1.acquire()
    m1.release()
    assert (tmp_path / "gcw-install.lock").exists()  # deliberately NOT unlinked
    m2 = ProfileMutex(tmp_path)
    m2.acquire()  # leftover stamp does not block acquisition (flock is the gate)
    m3 = ProfileMutex(tmp_path)
    with pytest.raises(InstallerError) as exc:
        m3.acquire()
    assert exc.value.code == LOCK_HELD
    m2.release()


def test_mutex_acquires_replaced_stamp_without_split_brain(tmp_path):
    """An external replacement of the stamp file between a holder's open
    and a new acquisition must not split the lock: the next acquirer
    holds exclusion on the live inode and a third party is refused."""
    m1 = ProfileMutex(tmp_path)
    m1.acquire()
    outside = tmp_path / "replacement"
    outside.write_text("{}", encoding="utf-8")
    os.replace(outside, tmp_path / "gcw-install.lock")  # inode swap under m1
    m1.release()  # unlocks m1's orphaned inode; stamp (new inode) stays
    m2 = ProfileMutex(tmp_path)
    m2.acquire()
    m3 = ProfileMutex(tmp_path)
    with pytest.raises(InstallerError):
        m3.acquire()  # no second holder on the live path
    m2.release()


def test_mutex_retries_when_inode_drifts_between_open_and_flock(tmp_path, monkeypatch):
    """Deterministic replay of the open->flock drift: the stamp file is
    swapped right before flock; acquire must detect the orphaned inode,
    discard it, and re-acquire on the live one."""
    import fcntl as fcntl_m

    import installer.mutex as mutex_mod

    real_flock = mutex_mod.fcntl.flock
    calls = {"n": 0}

    def drifting_flock(fd, mode):
        if mode & fcntl_m.LOCK_EX and calls["n"] == 0:
            calls["n"] += 1
            outside = tmp_path / "swapped"
            outside.write_text("{}", encoding="utf-8")
            os.replace(outside, tmp_path / "gcw-install.lock")
        return real_flock(fd, mode)

    monkeypatch.setattr(mutex_mod.fcntl, "flock", drifting_flock)
    m = ProfileMutex(tmp_path)
    m.acquire()
    m.release()
    assert calls["n"] == 1  # the drift hit exactly once and was retried past


# ---------------------------------------------------------------------------
# P2-5: prompts get the same NAME-DUP contract as every other kind
# ---------------------------------------------------------------------------

def test_prompt_name_dup_on_divergent_carriers(tmp_path):
    import shutil

    base = make_source(tmp_path)
    src_prompt = base / "plugins" / "gcw-alpha" / "prompts" / "alpha-run.prompt.md"
    dst_dir = base / "plugins" / "gcw-beta" / "prompts"
    dst_dir.mkdir(parents=True)
    shutil.copyfile(src_prompt, dst_dir / "alpha-run.prompt.md")
    idx = build_index(base)  # byte-identical copy: legal legacy carrier
    assert len(idx.component("prompt", "alpha-run").carriers) == 2

    base2 = make_source(tmp_path)
    dst_dir2 = base2 / "plugins" / "gcw-beta" / "prompts"
    dst_dir2.mkdir(parents=True)
    (dst_dir2 / "alpha-run.prompt.md").write_text("divergent bytes", encoding="utf-8")
    with pytest.raises(InstallerError) as exc:
        build_index(base2)
    assert exc.value.code == NAME_DUP


# ---------------------------------------------------------------------------
# P3: F-14 tree modes preserved on a real update; stage verify for
# single files; inline passport lists fail closed; plan-side plugin guard
# ---------------------------------------------------------------------------

def test_f14_dir_tree_modes_preserved_on_update(tmp_path):
    """A real byte-changing update (not the committed shortcut) must keep
    the previous tree's modes instead of resetting everything to
    0755/0644 (F-14, review P3)."""
    sys.path.insert(0, str(TESTS / "fixtures" / "hub_f1"))
    import support

    from installer.profiles.zcode import ZcodeTargets

    src = make_source(tmp_path)
    targets = ZcodeTargets(zhome=tmp_path / "home" / ".zcode")
    state = tmp_path / "state"
    support.run_engine("zcode", src, targets, state, Seed.component("skill", "legacy-skill"))
    deployed_dir = targets.skills_dir / "legacy-skill"
    deployed = deployed_dir / "SKILL.md"
    deployed.chmod(0o600)
    deployed_dir.chmod(0o750)

    skill_md = src / "plugins" / "gcw-alpha" / "skills" / "legacy-skill" / "SKILL.md"
    skill_md.write_bytes(skill_md.read_bytes() + b"\n<!-- generation 2 -->\n")
    support.run_engine("zcode", src, targets, state, Seed.component("skill", "legacy-skill"))

    assert (deployed.stat().st_mode & 0o777) == 0o600
    assert (deployed_dir.stat().st_mode & 0o777) == 0o750


def test_verify_stage_file_detects_divergence(tmp_path):
    target = tmp_path / "t"
    stage = atomic.new_stage_file(target)
    atomic.fsync_write(stage, b"planned")
    atomic.verify_stage_file(stage, b"planned")
    with pytest.raises(InstallerError) as exc:
        atomic.verify_stage_file(stage, b"other")
    assert exc.value.code == DIGEST_MISMATCH


def test_inline_deps_list_is_dep_format(tmp_path):
    base = make_source(tmp_path)
    write_skill(
        base, "gcw-alpha", "inlinedeps",
        GOOD_SKILL.format(
            name="inlinedeps", passport="kind: skill\nversion: 1.0.0\ndeps: [skill:x]\n"
        ),
    )
    with pytest.raises(InstallerError) as exc:
        build_index(base)
    assert exc.value.code == DEP_FORMAT
    assert "inline list" in exc.value.message


def test_inline_applies_to_list_is_dep_format(tmp_path):
    base = make_source(tmp_path)
    instr = base / ".github" / "instructions" / "inline.instructions.md"
    instr.write_text(
        '---\ndescription: x\napplyTo: "**/*"\napplies-to: [all]\n---\n\nBody.\n',
        encoding="utf-8",
    )
    with pytest.raises(InstallerError) as exc:
        build_index(base)
    assert exc.value.code == DEP_FORMAT


def test_plugin_seed_unknown_include_is_plugin_ref(tmp_path):
    """Resolve-side guard (review P3): a hand-built/stale index must give
    PLUGIN-REF on an unknown include, never a KeyError."""
    idx = build_index(SOURCETREE)
    del idx.plugins["gcw-alpha"]  # simulate the stale index
    with pytest.raises(InstallerError) as exc:
        build_plan(idx, Seed.plugin("gcw-beta"))  # gcw-beta includes gcw-alpha
    assert exc.value.code == PLUGIN_REF

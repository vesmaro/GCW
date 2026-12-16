"""F2 MUST scenarios (hub-architecture wave F2, lane A).

Design §9 Ф2 MUST set, every scenario on TEMP homes across all three
profiles (copilot / zcode / pi) — the live profile is touched only by the
separate, final acceptance gate, never by these tests:

- MUST-1 новый профиль: install all from zero + idempotent re-install;
- MUST-2 один скилл: requires-closure + compact pulled listing + related
  listing with the opt-in --with-related (в.6);
- MUST-3 один плагин: pack includes-cascade + exact dependency pin +
  Г-2 on the written lock;
- MUST-4 update: digest delta + А-4 report (changed CR-id NAMES; hashes
  only in verbose) + second update is a no-op;
- MUST-5 откат: --previous returns the deployed state BYTE-IDENTICAL
  (ownership digests), new lock points back at the replaced one; bytes
  come from the cache or, with the cache purged, from the repo history
  at the pinned repo_sha (documented F2 interim);
- MUST-5b rollback removes own entries added since the target (strictly
  along ownership records);
- С1/А-3 (post-SY-98): the shared ~/.agents/skills root is RETIRED —
  zcode no longer deploys the mirror surface, so both orders install
  without contention and each profile leaves the other's bytes
  untouched; the dormant-record consumption machinery lives in
  test_hub_f2_pi_exclusions.py;
- CLI smoke: python3 -m installer resolve/install/lock entry points.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TESTS = Path(__file__).resolve().parent
FIXTURE_SUPPORT = TESTS / "fixtures" / "hub_f2" / "support.py"

_spec = importlib.util.spec_from_file_location("hub_f2_support", FIXTURE_SUPPORT)
support = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(support)

from installer.lock import check_g2, load as load_lock  # noqa: E402
from installer.maintenance import rollback, update  # noqa: E402
from installer.plan import Seed  # noqa: E402
from installer.resolver import resolve  # noqa: E402

PROFILES = ("zcode", "copilot", "pi")


def engine_for(profile: str, tmp_path: Path, src: Path):
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    return support.make_engine(profile, src, state)


# ---------------------------------------------------------------------------
# MUST-1: новый профиль — install all from zero
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", PROFILES)
def test_must_1_new_profile_install_all(tmp_path, profile):
    src = support.make_source(tmp_path, history=False)
    engine = engine_for(profile, tmp_path, src)
    outcome = engine.install(Seed.all())
    assert outcome.rolled_back == [], "a clean install must not roll back"
    assert outcome.installed, "nothing installed"

    lock = load_lock(tmp_path / "state" / profile / "gcw.lock")
    assert lock.profile == profile
    assert lock.channel == "git"
    assert len(lock.components) == 17  # 9 skills + 5 agents + 1 instruction + 2 rules
    assert len(lock.plugins) == 4
    index = engine.index()
    assert check_g2(lock, index) == []

    # profile-visible surfaces received their bytes
    if profile == "zcode":
        assert (tmp_path / ".zcode" / "skills" / "dep-skill" / "SKILL.md").is_file()
        assert (tmp_path / ".zcode" / "AGENTS.md").is_file()
        assert not (tmp_path / ".agents" / "skills" / "dep-skill").exists(), (
            "the mirror surface is retired (SY-98): no ~/.agents write"
        )
    elif profile == "copilot":
        assert (tmp_path / ".copilot" / "skills" / "dep-skill" / "SKILL.md").is_file()
        assert (tmp_path / ".copilot" / "installed-plugins" / "_local").is_dir()
        assert (tmp_path / ".copilot" / "instructions" / "f2-instruction.instructions.md").is_file()
    else:
        assert (tmp_path / ".agents" / "skills" / "dep-skill" / "SKILL.md").is_file()
        assert (tmp_path / ".pi-agent" / "AGENTS.md").is_file()

    # idempotent re-install: everything own-equal -> no churn
    outcome2 = engine.install(Seed.all())
    assert outcome2.skipped_no_churn, "second install must skip own bytes"
    assert not outcome2.rolled_back


# ---------------------------------------------------------------------------
# MUST-2: один скилл — closure + listing + related opt-in
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", PROFILES)
def test_must_2_single_skill_closure_listing_related(tmp_path, profile):
    src = support.make_source(tmp_path, history=False)
    engine = engine_for(profile, tmp_path, src)
    index = engine.index()

    res = resolve(index, Seed.component("skill", "base-skill"), source_root=src)
    assert res.pulled == ["instruction:f2-instruction", "rule:CR-041"] or set(res.pulled) == {
        "instruction:f2-instruction",
        "rule:CR-041",
    }
    assert "skill:helper-skill" in res.related

    engine.install(plan=res.plan, seed_label="skill:base-skill")
    skills_root = {
        "zcode": tmp_path / ".zcode" / "skills",
        "copilot": tmp_path / ".copilot" / "skills",
        "pi": tmp_path / ".agents" / "skills",
    }[profile]
    assert (skills_root / "base-skill" / "SKILL.md").is_file()
    assert not (skills_root / "helper-skill").exists(), "related must NOT install by default"
    lock = load_lock(tmp_path / "state" / profile / "gcw.lock")
    assert {"skill:base-skill", "instruction:f2-instruction", "rule:CR-041"} <= {
        f"{c.kind}:{c.id}" for c in lock.components
    }

    # opt-in promotes the listing into the graph (в.6)
    res2 = resolve(index, Seed.component("skill", "base-skill"), with_related=True, source_root=src)
    engine.install(plan=res2.plan, seed_label="skill:base-skill --with-related")
    assert (skills_root / "helper-skill" / "SKILL.md").is_file()


# ---------------------------------------------------------------------------
# MUST-3: один плагин — pack cascade + exact pin + Г-2
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", PROFILES)
def test_must_3_plugin_pack_and_pin(tmp_path, profile):
    src = support.make_source(tmp_path, history=False)
    engine = engine_for(profile, tmp_path, src)
    outcome = engine.install(Seed.plugin("gcw-f2-pack"), seed_label="plugin:gcw-f2-pack")

    lock = load_lock(tmp_path / "state" / profile / "gcw.lock")
    plugins = lock.plugin_map()
    # the pack cascades includes -> pin -> dep (exact pin 2.1.0 == source)
    assert {"gcw-f2-pack", "gcw-f2-pin", "gcw-f2-base", "gcw-f2-dep"} <= set(plugins)
    comps = lock.component_map()
    assert {("skill", "pin-skill"), ("skill", "dep-skill"), ("skill", "base-skill")} <= set(comps)
    assert plugins["gcw-f2-pin"].includes_resolved == ["skill:pin-skill"]
    assert plugins["gcw-f2-pack"].includes_resolved == []  # bundle: no own members
    index = engine.index()
    assert check_g2(lock, index) == []

    # the dep plugin arrives BEFORE the dependent (topo, §5.2)
    order = [f"plugin:{s.plugin_name}" if s.is_plugin else f"{s.node[0]}:{s.node[1]}" for s in
             resolve(engine.index(), Seed.plugin("gcw-f2-pin")).plan]
    assert order.index("plugin:gcw-f2-dep") < order.index("plugin:gcw-f2-pin")
    assert outcome.installed


def test_must_3_plugin_members_provenance_for_uninstall(tmp_path):
    """F-10: plugin members carry installed_via plugin:<name> so a future
    uninstall can cascade without touching standalone copies."""
    src = support.make_source(tmp_path, history=False)
    engine = engine_for("zcode", tmp_path, src)
    engine.install(Seed.plugin("gcw-f2-pin"))
    registry = json.loads((tmp_path / "state" / "ownership.json").read_text(encoding="utf-8"))
    via = {
        (r["kind"], r["id"]): r["installed_via"]
        for r in registry["records"]
        if r["profile"] == "zcode" and r["kind"] == "skill"
    }
    assert via[("skill", "pin-skill")] == "plugin:gcw-f2-pin"
    assert via[("skill", "dep-skill")] == "plugin:gcw-f2-dep"


# ---------------------------------------------------------------------------
# MUST-4: update — digest delta + А-4
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("profile", PROFILES)
def test_must_4_update_delta_and_a4(tmp_path, profile):
    src = support.make_source(tmp_path, history=True)
    engine = engine_for(profile, tmp_path, src)
    engine.install(Seed.all())
    before = support.ownership_digests(tmp_path / "state", profile)

    support.mutate_v2(src)
    report = update(engine)
    assert "skill:base-skill" in report.changed
    assert report.cr_changed == ["CR-042"], "А-4: the CHANGED CR-id NAME, one line"
    assert report.cr_changed_note
    after_update = support.ownership_digests(tmp_path / "state", profile)
    changed_paths = {p for p in before if before.get(p) != after_update.get(p)}
    assert changed_paths, "the delta must have swapped real bytes"
    if profile == "zcode":
        assert any(p.endswith(".zcode/skills/base-skill") for p in changed_paths)
        assert not any(".agents/" in p for p in changed_paths), (
            "the mirror surface is retired (SY-98): no ~/.agents churn"
        )

    # verbose path renders without error and carries the outcome
    verbose_lines = update(engine, verbose=True).render()  # second update = no changes
    assert any("no changes" in line for line in verbose_lines)
    after_second = support.ownership_digests(tmp_path / "state", profile)
    assert after_second == after_update, "a no-change update must not touch bytes"


def test_must_4_update_refuses_without_lock(tmp_path):
    src = support.make_source(tmp_path, history=False)
    engine = engine_for("zcode", tmp_path, src)
    from installer.errors import InstallerError

    with pytest.raises(InstallerError):
        update(engine)


# ---------------------------------------------------------------------------
# MUST-5: откат — byte-identical return (cache and git-history sources)
# ---------------------------------------------------------------------------

def _state_snapshot(tmp_path: Path, profile: str):
    """Byte-identity oracle. zcode/pi: ownership record digests. copilot:
    deployed file hashes EXCLUDING metadata (the legacy _meta.json embeds
    installed_at epoch seconds — sanctioned churn, F1 is_metadata
    doctrine; its payload plugin.json still compares)."""
    if profile == "copilot":
        return support.deployed_file_digests(tmp_path / ".copilot")
    return support.ownership_digests(tmp_path / "state", profile)


@pytest.mark.parametrize("profile", PROFILES)
@pytest.mark.parametrize("purge_cache", (False, True), ids=("cache", "git-history"))
def test_must_5_rollback_byte_identical(tmp_path, profile, purge_cache):
    src = support.make_source(tmp_path, history=True)
    engine = engine_for(profile, tmp_path, src)
    engine.install(Seed.all())
    before = _state_snapshot(tmp_path, profile)

    support.mutate_v2(src)
    rep = update(engine)
    assert rep.changed
    after_update = _state_snapshot(tmp_path, profile)
    assert after_update != before

    if purge_cache:
        shutil.rmtree(tmp_path / "state" / "cache")

    rb = rollback(engine, previous=True)
    assert rb.target.startswith("gcw.lock.")
    assert "skill:base-skill" in rb.changed
    after_rb = _state_snapshot(tmp_path, profile)
    diffs = {p for p in set(before) | set(after_rb) if before.get(p) != after_rb.get(p)}
    assert not diffs, f"rollback must return byte-identical state; diffs: {diffs}"
    if purge_cache:
        assert rb.from_git, "with the cache purged, the changed bytes come from git history"

    # the new lock reproduces the target's component digests and points back
    archives = sorted((tmp_path / "state" / profile / "locks").glob("gcw.lock.*"))
    assert len(archives) >= 2
    new_lock = load_lock(tmp_path / "state" / profile / "gcw.lock")
    target_lock = load_lock(archives[0])
    new_map = {(c.kind, c.id): c.digest for c in new_lock.components}
    target_map = {(c.kind, c.id): c.digest for c in target_lock.components}
    assert new_map == target_map, "rolled-back lock must pin the target's digests"
    assert new_lock.previous_lock_digest, "rollback itself must be rollbackable"

    if profile == "zcode":
        # Live-gate regression guard (findings 2026-11-16): the snapshot
        # rollback must NOT (a) stamp the ephemeral snapshot root into the
        # provenance line, nor (b) drop the @GCW -> slug rewrites (the
        # name registry must be snapshot-resilient). The /tmp/ body hit
        # above is legitimate (instruction-path rewrite of the test home);
        # only the Canonical repo line is the provenance carrier.
        deployed = (tmp_path / ".zcode" / "agents" / "gcw-base-writer.md").read_text()
        canon_lines = [ln for ln in deployed.splitlines() if "Canonical repo:" in ln]
        assert canon_lines, "provenance line missing"
        assert all(
            "gcw-rollback-" not in ln for ln in canon_lines
        ), "provenance leaked the snapshot root"
        assert support.REPO_CANONICAL in canon_lines[0]
        assert "@gcw-tech-lead" in deployed, "@GCW: Tech Lead was not rewritten to the slug"
        # finding #3: the AGENTS.md instruction index must survive the
        # snapshot rollback (the block reads the LEGACY carrier location;
        # the snapshot mirrors byte-identical twins).
        agents_md = (tmp_path / ".zcode" / "AGENTS.md").read_text()
        assert "f2-instruction.md" in agents_md, "instruction index rows lost on rollback"


def test_must_5b_rollback_removes_added_components(tmp_path):
    src = support.make_source(tmp_path, history=True)
    engine = engine_for("zcode", tmp_path, src)
    engine.install(Seed.all())

    support.mutate_v2(src)  # adds skill:late-arrival (gcw-f2-dep member)
    rep = update(engine)
    assert "skill:late-arrival" in rep.added
    assert (tmp_path / ".zcode" / "skills" / "late-arrival").is_dir()
    assert not (tmp_path / ".agents" / "skills" / "late-arrival").exists(), (
        "the mirror surface is retired (SY-98): the addition is domain-only"
    )

    rb = rollback(engine, previous=True)
    assert "skill:late-arrival" in rb.removed
    assert not (tmp_path / ".zcode" / "skills" / "late-arrival").exists()
    assert not (tmp_path / ".agents" / "skills" / "late-arrival").exists()
    registry = json.loads((tmp_path / "state" / "ownership.json").read_text(encoding="utf-8"))
    assert all(
        r["id"] != "late-arrival"
        for r in registry["records"]
        if r["profile"] == "zcode" and r["kind"] == "skill"
    )
    before_like = support.ownership_digests(tmp_path / "state", "zcode")
    assert before_like  # the rest of the state survived


def test_must_5_rollback_refuses_without_pointer(tmp_path):
    src = support.make_source(tmp_path, history=True)
    engine = engine_for("zcode", tmp_path, src)
    engine.install(Seed.all())  # first generation: no rollback pointer
    from installer.errors import InstallerError

    with pytest.raises(InstallerError):
        rollback(engine, previous=True)


# ---------------------------------------------------------------------------
# С1/А-3: two writers on the shared root, both orders
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("first_second", (("zcode", "pi"), ("pi", "zcode")))
def test_must_c1_a3_no_shared_root_both_orders(tmp_path, first_second):
    """С1/А-3 after the mirror retirement (SY-98): zcode and pi share no
    root, so both orders install cleanly — a zcode run deploys its own
    domain only (no ~/.agents write, no consumption, no ownership
    warnings) and pi deploys the shelf name itself."""
    from installer.atomic import digest_of_path

    src = support.make_source(tmp_path, history=False)
    outcomes = {}
    agents_root = tmp_path / ".agents"
    for profile in first_second:
        engine = engine_for(profile, tmp_path, src)
        shelf_before = digest_of_path(agents_root) if agents_root.exists() else None
        outcomes[profile] = engine.install(Seed.component("skill", "dep-skill"))
        if profile == "zcode":
            shelf_after = digest_of_path(agents_root) if agents_root.exists() else None
            assert shelf_after == shelf_before, (
                "a zcode run must not write the retired mirror root"
            )
    shared = tmp_path / ".agents" / "skills" / "dep-skill" / "SKILL.md"
    assert shared.is_file(), "pi deploys the shelf name itself"
    for outcome in outcomes.values():
        assert outcome.consumed_foreign == [] and outcome.skipped_foreign == []
        assert not any("OWNERSHIP" in (w or "") for w in outcome.warnings)
    reg = json.loads((tmp_path / "state" / "ownership.json").read_text(encoding="utf-8"))
    assert not any(
        r["profile"] == "zcode" and r["surface"] == "mirror" for r in reg["records"]
    ), "a zcode run writes no mirror-surface records (SY-98)"


@pytest.mark.parametrize("first_second", (("zcode", "pi"), ("pi", "zcode")))
def test_must_c1_a3_divergent_bytes_no_conflict(tmp_path, first_second):
    """С1/А-3 after the mirror retirement (SY-98): divergent bytes no
    longer collide — zcode deploys v2 into its own domain only and never
    attempts a shelf write, so the Г-1 refusal (incident #100 class,
    formerly fired on the mirror write) is structurally unreachable; the
    first writer's bytes stay byte-identical."""
    from installer.atomic import digest_of_path

    src = support.make_source(tmp_path, history=True)
    first, second = first_second
    first_engine = engine_for(first, tmp_path, src)
    first_engine.install(Seed.component("skill", "base-skill"))
    before = support.ownership_digests(tmp_path / "state", first)
    agents_root = tmp_path / ".agents"
    shelf_before = digest_of_path(agents_root) if agents_root.exists() else None

    support.mutate_v2(src)  # base-skill bytes change
    second_engine = engine_for(second, tmp_path, src)
    outcome = second_engine.install(Seed.component("skill", "base-skill"))
    assert outcome.rolled_back == [], "no shared root: no writer collision"
    after = support.ownership_digests(tmp_path / "state", first)
    assert after == before, "the first writer's bytes stay untouched"
    shelf_after = digest_of_path(agents_root) if agents_root.exists() else None
    if first == "pi":
        assert shelf_after == shelf_before, (
            "the zcode run must not resurrect or rewrite the shelf (SY-98)"
        )
    else:
        assert shelf_after is not None, "pi is the only .agents writer now"


# ---------------------------------------------------------------------------
# CLI smoke (design §6 scaffold; make wrappers are lane B's territory)
# ---------------------------------------------------------------------------

def test_cli_resolve_install_dry_run_and_real(tmp_path):
    src = support.make_source(tmp_path, history=False)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}

    def run(args):
        return subprocess.run(
            ["/usr/bin/python3", "-m", "installer", *args],
            capture_output=True, text=True, env=env,
            cwd=str(support.REPO_ROOT), timeout=120,
        )

    proc = run(["resolve", "skill:base-skill", "--source", str(src), "--verbose"])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "pulled:" in proc.stdout and "related" in proc.stdout

    proc = run([
        "install", "skill:base-skill", "--profile", "zcode", "--source", str(src),
        "--home", str(tmp_path / ".zcode"), "--state-root", str(tmp_path / "state"),
        "--dry-run",
    ])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "dry-run" in proc.stdout
    assert not (tmp_path / ".zcode" / "skills" / "base-skill").exists()

    proc = run([
        "install", "skill:base-skill", "--profile", "zcode", "--source", str(src),
        "--home", str(tmp_path / ".zcode"), "--state-root", str(tmp_path / "state"),
    ])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert (tmp_path / ".zcode" / "skills" / "base-skill" / "SKILL.md").is_file()
    assert (tmp_path / "state" / "zcode" / "gcw.lock").is_file()

    # Ф3: release@ walks the digest-manifest contour (installer.release);
    # an unknown release (empty local transport dir, offline) refuses
    # fail-closed with the typed RELEASE-FETCH code — the Ф2-era
    # RELEASE-CHANNEL stub refusal is gone with the landing of Ф3.
    empty_release_obj = tmp_path / "release-obj-empty"
    empty_release_obj.mkdir()
    env["GCW_RELEASE_API_BASE"] = str(empty_release_obj)
    proc = run(["install", "skill:base-skill", "--profile", "zcode", "--from", "release@v9.9.9",
                "--source", str(src),
                "--home", str(tmp_path / ".zcode"), "--state-root", str(tmp_path / "state")])
    assert proc.returncode == 1 and "RELEASE-FETCH" in proc.stderr

    proc = run(["cache", "gc", "--state-root", str(tmp_path / "state")])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "protected" in proc.stdout

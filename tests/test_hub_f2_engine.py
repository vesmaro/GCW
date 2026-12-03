"""F2 engine units (hub-architecture wave F2, lane A).

Covers the brief's unit list: resolver (cycles, exact-match pins, name
dupes, related opt-in, deterministic order), gcw.lock (byte-determinism,
parse roundtrip, Г-2, freshness incl. the С-мех rule semantics), the §5
cache (double digest, poisoning arbitration, eviction protecting
rollback versions), and the VG-01..14 verify API on the fixture.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from installer.cache import Cache
from installer.channel import parse_channel
from installer.errors import (
    DEP_CYCLE,
    DEP_UNKNOWN,
    DIGEST_MISMATCH,
    NAME_DUP,
    PIN_RANGE,
    RELEASE_CHANNEL,
    InstallerError,
    RefusedError,
)
from installer.index import build_index
from installer.lock import (
    LockData,
    LockParseError,
    check_g2,
    check_repo_lock,
    file_lock_digest,
    freshness_findings,
    parse,
    render_repo_lock,
)
from installer.plan import Seed
from installer.resolver import resolve, resolve_many

TESTS = Path(__file__).resolve().parent
FIXTURE_SUPPORT = TESTS / "fixtures" / "hub_f2" / "support.py"

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("hub_f2_support", FIXTURE_SUPPORT)
support = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(support)


@pytest.fixture()
def src(tmp_path: Path) -> Path:
    return support.make_source(tmp_path, history=False)


@pytest.fixture()
def index(src: Path):
    return build_index(src)


# ---------------------------------------------------------------------------
# resolver (§2.1)
# ---------------------------------------------------------------------------

def test_resolver_plan_is_deterministic_and_topo(index):
    r1 = resolve(index, Seed.all(), source_root=index.root)
    r2 = resolve(index, Seed.all(), source_root=index.root)
    assert [s.node for s in r1.plan] == [s.node for s in r2.plan]
    # deps come before dependents: f2-instruction before base-skill,
    # CR-041 before f2-instruction
    refs = [s.node for s in r1.plan if not s.is_plugin]
    assert refs.index(("rule", "CR-041")) < refs.index(("instruction", "f2-instruction"))
    assert refs.index(("instruction", "f2-instruction")) < refs.index(("skill", "base-skill"))


def test_resolver_compact_listing_pulled_and_related(index):
    res = resolve(index, Seed.component("skill", "base-skill"), source_root=index.root)
    refs = [s.node for s in res.plan if not s.is_plugin]
    assert ("skill", "base-skill") in refs
    pulled = set(res.pulled)
    assert "instruction:f2-instruction" in pulled
    assert "rule:CR-041" in pulled  # dep of the dep (recursive closure)
    # related: is a LISTING, never installed (в.6)
    assert "skill:helper-skill" in res.related
    assert ("skill", "helper-skill") not in refs


def test_resolver_with_related_optin_installs_listing(index):
    res = resolve(
        index, Seed.component("skill", "base-skill"), with_related=True, source_root=index.root
    )
    refs = {s.node for s in res.plan if not s.is_plugin}
    assert ("skill", "helper-skill") in refs  # opt-in promotes the listing


def test_resolver_related_target_must_exist(src, index):
    skill = src / "plugins" / "gcw-f2-base" / "skills" / "base-skill" / "SKILL.md"
    skill.write_text(
        skill.read_text(encoding="utf-8").replace("skill:helper-skill", "skill:ghost-skill"),
        encoding="utf-8",
    )
    idx = build_index(src)
    with pytest.raises(InstallerError) as e:
        resolve(idx, Seed.component("skill", "base-skill"), with_related=True)
    assert e.value.code == DEP_UNKNOWN


def test_resolver_dependency_pin_exact_match(index):
    res = resolve(index, Seed.plugin("gcw-f2-pin"), source_root=index.root)
    plugins = [s.plugin_name for s in res.plan if s.is_plugin]
    assert plugins == ["gcw-f2-dep", "gcw-f2-pin"]  # dependency BEFORE the dependent


def test_resolver_dependency_pin_mismatch_is_hard(src):
    manifest = src / "plugins" / "gcw-f2-pin" / "plugin.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["dependencies"] = [{"name": "gcw-f2-dep", "version": "9.9.9"}]
    manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    index = build_index(src)
    with pytest.raises(InstallerError) as e:
        resolve(index, Seed.plugin("gcw-f2-pin"))
    assert e.value.code == DEP_UNKNOWN
    assert "pins dependency" in e.value.message


def test_resolver_dependency_pin_range_refused_at_index(src):
    manifest = src / "plugins" / "gcw-f2-pin" / "plugin.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["dependencies"] = [{"name": "gcw-f2-dep", "version": "^2.0.0"}]
    manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    with pytest.raises(InstallerError) as e:
        build_index(src)
    assert e.value.code == PIN_RANGE


def test_resolver_cycle_fails_with_route(src):
    a = src / "plugins" / "gcw-f2-dep" / "skills" / "dep-skill" / "SKILL.md"
    b = src / "plugins" / "gcw-f2-base" / "skills" / "base-skill" / "SKILL.md"
    a.write_text(
        a.read_text(encoding="utf-8").replace(
            "kind: skill\nversion: 2.0.0", "kind: skill\nversion: 2.0.0\ndeps:\n  - \"skill:base-skill\""
        ),
        encoding="utf-8",
    )
    # make the dep mutual: base-skill already deps f2-instruction; add a direct a<->b loop
    b.write_text(
        b.read_text(encoding="utf-8").replace(
            'deps:\n  - "instruction:f2-instruction"',
            'deps:\n  - "instruction:f2-instruction"\n  - "skill:dep-skill"',
        ),
        encoding="utf-8",
    )
    index = build_index(src)
    with pytest.raises(InstallerError) as e:
        resolve(index, Seed.all())
    assert e.value.code == DEP_CYCLE
    assert "->" in e.value.message  # the route is in the message


def test_resolver_name_dup_vs_legal_legacy_copy(src):
    # byte-identical copy of dep-skill in another plugin: legal (VG-04 note)
    src2 = src.parent / "src-legal"
    shutil.copytree(src, src2)
    copy_dir = src2 / "plugins" / "gcw-f2-pin" / "skills" / "dep-skill"
    shutil.copytree(src2 / "plugins" / "gcw-f2-dep" / "skills" / "dep-skill", copy_dir)
    index = build_index(src2)
    assert len(index.skill("dep-skill").carriers) == 2
    # divergent bytes: NAME-DUP
    clone = src / "plugins" / "gcw-f2-pin" / "skills" / "dep-skill"
    shutil.copytree(src / "plugins" / "gcw-f2-dep" / "skills" / "dep-skill", clone)
    (clone / "SKILL.md").write_text(
        (clone / "SKILL.md").read_text(encoding="utf-8").replace("2.0.0", "2.0.1"),
        encoding="utf-8",
    )
    with pytest.raises(InstallerError) as e:
        build_index(src)
    assert e.value.code == NAME_DUP


def test_resolver_release_channel_refused(index):
    with pytest.raises(RefusedError) as e:
        resolve(index, Seed.all(), channel_spec="release@v0.42.0")
    assert e.value.code == RELEASE_CHANNEL
    assert parse_channel("git@abc123").kind == "git"


def test_resolver_unknown_target(index):
    with pytest.raises(InstallerError) as e:
        resolve(index, Seed.component("skill", "nope"))
    assert e.value.code == DEP_UNKNOWN


def test_resolver_resolve_many_union(index):
    res = resolve_many(
        index,
        [Seed.plugin("gcw-f2-pin"), Seed.component("skill", "base-skill")],
        source_root=index.root,
    )
    refs = {s.node for s in res.plan if not s.is_plugin}
    assert ("skill", "pin-skill") in refs and ("skill", "base-skill") in refs
    plugins = [s.plugin_name for s in res.plan if s.is_plugin]
    assert plugins.index("gcw-f2-dep") < plugins.index("gcw-f2-pin")


# ---------------------------------------------------------------------------
# gcw.lock (§3)
# ---------------------------------------------------------------------------

def _repo_lock(src: Path) -> LockData:
    data = render_repo_lock(src)
    return data


def test_lock_render_deterministic_and_roundtrip(src):
    data = _repo_lock(src)
    data.generated_at = "2026-11-17T00:00:00Z"
    text1 = data.render()
    text2 = data.render()
    assert text1 == text2
    rebuilt = parse(text1)
    assert rebuilt.render() == text1  # parse -> render is byte-identical
    assert rebuilt.component_map().keys() == data.component_map().keys()
    assert rebuilt.plugin_map().keys() == data.plugin_map().keys()
    assert rebuilt.repo_sha == data.repo_sha


def test_lock_repo_lock_g2_and_structure(src):
    data = _repo_lock(src)
    index = build_index(src)
    assert data.profile == "repo"  # dev-channel marker
    assert data.channel == "git"
    assert len(data.components) == len(index.components)
    assert len(data.plugins) == len(index.plugins)
    assert check_g2(data, index) == []
    # Г-2: strip a member from includes_resolved -> structural finding
    broken = parse(data.render())
    broken.plugins[0].includes_resolved = ["skill:ghost"]
    findings = check_g2(broken)
    assert findings and "missing from this lock's components[]" in findings[0]


def test_lock_freshness_fresh_then_stale(src, tmp_path: Path):
    work = tmp_path / "work"
    shutil.copytree(src, work)
    lock_data = _repo_lock(work)
    (work / "gcw.lock").write_text(lock_data.render(), encoding="utf-8")
    fresh, findings = check_repo_lock(work)
    assert fresh, findings

    # byte mutation -> stale with named component
    skill = work / "plugins" / "gcw-f2-dep" / "skills" / "dep-skill" / "SKILL.md"
    skill.write_text(
        skill.read_text(encoding="utf-8").replace("# dep-skill", "# dep-skill EDITED"),
        encoding="utf-8",
    )
    fresh, findings = check_repo_lock(work)
    assert not fresh
    assert any("skill:dep-skill" in f and "digest" in f for f in findings)

    # new source component absent from the lock -> stale
    new_skill = work / "skills-canonical" / "extra.SKILL.md"
    new_skill.write_text(
        "---\nname: extra\ndescription: x\nuser-invocable: false\nkind: skill\nversion: 0.1.0\n---\n\nx\n",
        encoding="utf-8",
    )
    fresh, findings = check_repo_lock(work)
    assert not fresh
    assert any("skill:extra" in f and "missing from lock" in f for f in findings)


def test_lock_freshness_rule_semantics_с_mech(src, tmp_path: Path):
    """С-мех (VG-14 оговорка): a registry TEXT edit with a re-pinned
    manifest does NOT stale the lock; a supersede does."""
    work = tmp_path / "work"
    shutil.copytree(src, work)
    lock_data = _repo_lock(work)
    (work / "gcw.lock").write_text(lock_data.render(), encoding="utf-8")

    import hashlib

    registry = work / "canon" / "registry.md"
    registry.write_text(
        registry.read_text(encoding="utf-8").replace(
            "Distillation:** Fixture always-on record",
            "Distillation:** Fixture always-on record (clarified)",
        ),
        encoding="utf-8",
    )
    digest = hashlib.sha256(registry.read_bytes()).hexdigest()
    (work / "canon" / "manifest.json").write_text(
        json.dumps({"sha256": digest, "updated": "2026-11-17"}, indent=2) + "\n",
        encoding="utf-8",
    )
    fresh, findings = check_repo_lock(work)
    assert fresh, findings  # semantic rule freshness holds (provenance digest moved — by design)

    registry.write_text(
        registry.read_text(encoding="utf-8").replace(
            "- **Status:** active\n- **Always-on:** true\n- **Class:** M\n- **Distillation:** А-4 report discipline",
            "- **Status:** superseded by CR-041\n- **Always-on:** true\n- **Class:** M\n- **Distillation:** А-4 report discipline",
        ),
        encoding="utf-8",
    )
    digest = hashlib.sha256(registry.read_bytes()).hexdigest()
    (work / "canon" / "manifest.json").write_text(
        json.dumps({"sha256": digest, "updated": "2026-11-17"}, indent=2) + "\n",
        encoding="utf-8",
    )
    fresh, findings = check_repo_lock(work)
    assert not fresh
    assert any("CR-042" in f and "superseded" in f for f in findings)


def test_lock_parse_rejects_foreign_shape(tmp_path: Path):
    bad = tmp_path / "bad.lock"
    bad.write_text("format: 2\ngarbage\n", encoding="utf-8")
    with pytest.raises(LockParseError):
        parse(bad.read_text(encoding="utf-8"))


def test_lock_archive_chain(tmp_path: Path):
    state = tmp_path / "state"
    state.mkdir()
    lock_path = state / "gcw.lock"
    data = LockData(profile="zcode", generated_at="2026-11-17T00:00:00Z")
    lock_path.write_text(data.render(), encoding="utf-8")
    first = file_lock_digest(lock_path)
    archived = data.archive(state)  # archives the CURRENT bytes, then replace
    assert archived is not None and file_lock_digest(archived) == first
    data2 = LockData(profile="zcode", generated_at="2026-11-17T00:01:00Z")
    lock_path.write_text(data2.render(), encoding="utf-8")
    second = file_lock_digest(lock_path)
    data2.archive(state)
    archives = sorted((state / "locks").glob("gcw.lock.*"))
    assert len(archives) == 2
    assert {file_lock_digest(a) for a in archives} == {first, second}
    assert file_lock_digest(archives[-1]) == second  # the newest entry sorts last


def test_lock_module_check_entry(tmp_path: Path):
    root = tmp_path / "lockroot"
    shutil.copytree(support.SOURCETREE, root)
    data = render_repo_lock(root)
    (root / "gcw.lock").write_text(data.render(), encoding="utf-8")
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}
    proc = subprocess.run(
        ["/usr/bin/python3", "-m", "installer.lock", "--check", "--root", str(root)],
        capture_output=True,
        text=True,
        cwd=str(support.REPO_ROOT),
        env=env,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "FRESH" in proc.stdout
    (root / "plugins" / "gcw-f2-dep" / "skills" / "dep-skill" / "SKILL.md").write_text("drift")
    proc = subprocess.run(
        ["/usr/bin/python3", "-m", "installer.lock", "--check", "--root", str(root)],
        capture_output=True,
        text=True,
        cwd=str(support.REPO_ROOT),
        env=env,
    )
    assert proc.returncode == 1
    assert "STALE" in proc.stdout


# ---------------------------------------------------------------------------
# cache (§5)
# ---------------------------------------------------------------------------

def test_cache_store_restore_double_digest(tmp_path: Path):
    cache = Cache(tmp_path / "state")
    files = {"SKILL.md": b"body"}
    from installer.index import tree_digest

    digest = tree_digest(files)
    cache.store(kind="skill", comp_id="s", version="1.0.0", digest=digest, files=files, fetched_from="git:test")
    assert cache.has(kind="skill", comp_id="s", version="1.0.0", digest=digest)
    assert cache.restore(kind="skill", comp_id="s", version="1.0.0", digest=digest) == files
    # fetch-side: wrong digest at store -> refuse
    with pytest.raises(InstallerError) as e:
        cache.store(kind="skill", comp_id="s2", version="1.0.0", digest="sha256:" + "0" * 64, files=files, fetched_from="x")
    assert e.value.code == DIGEST_MISMATCH
    # restore-side: poisoned artifact -> DIGEST-MISMATCH, purge heals
    artifact = next((tmp_path / "state" / "cache" / "artifacts").rglob("SKILL.md"))
    artifact.write_bytes(b"poisoned")
    with pytest.raises(InstallerError) as e:
        cache.restore(kind="skill", comp_id="s", version="1.0.0", digest=digest)
    assert e.value.code == DIGEST_MISMATCH
    cache.purge(kind="skill", comp_id="s", version="1.0.0", digest=digest)
    assert not cache.has(kind="skill", comp_id="s", version="1.0.0", digest=digest)


def test_cache_eviction_protects_rollback_versions(tmp_path: Path):
    from installer.index import tree_digest

    state = tmp_path / "state"
    cache = Cache(state)
    # 25 unprotected generations + the one pinned by a lock archive
    keep_digest = None
    for i in range(25):
        files = {"SKILL.md": f"gen-{i}".encode()}
        digest = tree_digest(files)
        if i == 7:
            keep_digest = digest
        cache.store(kind="skill", comp_id="s", version=f"1.{i}.0", digest=digest, files=files, fetched_from="x")
    # a profile lock + an archive pin version 1.7.0 (keep_digest)
    profile_dir = state / "zcode"
    profile_dir.mkdir(parents=True)
    from installer.lock import LockComponent, LockData

    live = LockData(profile="zcode")
    live.components.append(
        LockComponent(id="s", kind="skill", version="1.7.0", digest=keep_digest or "", source_path="skills/s")
    )
    (profile_dir / "gcw.lock").write_text(live.render(), encoding="utf-8")
    (profile_dir / "locks").mkdir(exist_ok=True)
    (profile_dir / "gcw.lock").rename(profile_dir / "locks" / "gcw.lock.20261117T000000Z-ab12")

    rep = cache.gc(state, max_versions_per_component=5, max_total_mb=500, keep_releases=2)
    assert "skill:s@1.7.0" not in rep.removed_versions
    remaining = cache._load_index()
    assert len(remaining) <= 5
    assert any(
        e.version == "1.7.0" for e in remaining.values()
    ), "the rollback-pinned version must survive eviction"


def test_engine_cache_gate_repacks_poisoned_entry(tmp_path: Path):
    """Poisoned cache -> warning + purge + re-fetch + correct bytes (§5)."""
    from installer.engine import Engine

    src = support.make_source(tmp_path, history=False)
    engine = support.make_engine("zcode", src, tmp_path / "state")
    from installer.plan import Seed

    engine.install(Seed.component("skill", "dep-skill"))
    artifact = next((tmp_path / "state" / "cache" / "artifacts").rglob("SKILL.md"))
    artifact.write_bytes(b"poisoned")
    outcome = engine.install(Seed.component("skill", "dep-skill"))
    assert any("cache poisoned" in w for w in outcome.warnings)
    deployed = Path(tmp_path / ".zcode" / "skills" / "dep-skill" / "SKILL.md").read_bytes()
    assert deployed == (src / "plugins" / "gcw-f2-dep" / "skills" / "dep-skill" / "SKILL.md").read_bytes()


def test_cache_store_verifies_existing_dir(tmp_path: Path):
    """P2-a (review Ф2a): store() never trusts an artifact dir by its
    existence — a crash-mid-write residue or an orphaned dir is digest-
    verified and REPLACED, and the write itself is tmp-dir + atomic
    rename (no half-written dir ever lands at the real path)."""
    from installer.index import tree_digest

    cache = Cache(tmp_path / "state")
    files = {"SKILL.md": b"body", "extra/asset.txt": b"payload"}
    digest = tree_digest(files)
    store_kw = dict(kind="skill", comp_id="s", version="1.0.0", digest=digest, fetched_from="git:t")
    restore_kw = dict(kind="skill", comp_id="s", version="1.0.0", digest=digest)

    dst = cache.store(files=files, **store_kw)
    assert cache.restore(**restore_kw) == files

    # (a) verified dir -> idempotent re-store, bytes intact
    cache.store(files=files, **store_kw)
    assert cache.restore(**restore_kw) == files

    # (b) crash-mid-write residue (a file missing from the tree): healed
    (dst / "extra" / "asset.txt").unlink()
    cache.store(files=files, **store_kw)
    assert cache.restore(**restore_kw) == files

    # (c) orphaned/poisoned dir at the real path: replaced, not skipped
    (dst / "SKILL.md").write_bytes(b"poisoned")
    cache.store(files=files, **store_kw)
    assert cache.restore(**restore_kw) == files
    assert b"poisoned" not in (dst / "SKILL.md").read_bytes()

    # (d) dir with NO index entry (orphan after an index wipe): re-stored
    shutil.rmtree(tmp_path / "state" / "cache")
    dst.mkdir(parents=True)
    (dst / "SKILL.md").write_bytes(b"orphan")
    cache.store(files=files, **store_kw)
    assert cache.has(**restore_kw)
    assert cache.restore(**restore_kw) == files

    # no tmp litter survives a store
    assert list(dst.parent.glob(".tmp-*")) == []


def test_rollback_self_heals_poisoned_cache_entry(tmp_path: Path):
    """P2-b (review Ф2a): one poisoned cache entry must not sink the
    rollback — DIGEST-MISMATCH is arbitrated (purge + fall through to
    the git-history leg), the rollback finishes byte-identically, and
    the purged entry is re-stored from the pinned commit."""
    from installer.lock import load as load_lock
    from installer.maintenance import rollback, update

    src = support.make_source(tmp_path, history=True)
    engine = support.make_engine("zcode", src, tmp_path / "state")
    engine.install(Seed.all())
    before = support.ownership_digests(tmp_path / "state", "zcode")

    support.mutate_v2(src)
    rep = update(engine)
    assert "skill:base-skill" in rep.changed

    # Poison the TARGET (v1) cache entry of the changed skill: the dir is
    # indexed (has() -> True), so restore() is the byte source — before
    # the fix this DIGEST-MISMATCH killed the whole rollback.
    cache = Cache(tmp_path / "state")
    v1_lock = load_lock(next((tmp_path / "state" / "zcode" / "locks").glob("gcw.lock.*")))
    lc = v1_lock.component_map()[("skill", "base-skill")]
    dst = cache.artifact_dir(
        kind=lc.kind, comp_id=lc.id, version=lc.version or "0.0.0", digest=lc.digest
    )
    assert dst.is_dir()
    payload = next(f for f in dst.rglob("*") if f.is_file())
    payload.write_bytes(b"poisoned")

    rb = rollback(engine, previous=True)
    assert rb.self_healed == ["skill:base-skill"]
    assert "skill:base-skill" not in rb.from_cache
    assert "skill:base-skill" in rb.from_git, "the poisoned leg falls through to git history"
    assert "cache self-heal" in "\n".join(rb.render())

    after = support.ownership_digests(tmp_path / "state", "zcode")
    diffs = {p for p in set(before) | set(after) if before.get(p) != after.get(p)}
    assert not diffs, f"rollback must finish byte-identical; diffs: {diffs}"

    # the purged entry was re-stored from the pinned commit and verifies
    assert cache.has(kind=lc.kind, comp_id=lc.id, version=lc.version, digest=lc.digest)
    restored = cache.restore(kind=lc.kind, comp_id=lc.id, version=lc.version, digest=lc.digest)
    assert b"poisoned" not in b"".join(restored.values())


# ---------------------------------------------------------------------------
# verify API (spec §7) on the fixture
# ---------------------------------------------------------------------------

def test_verify_all_gates_pass_on_fresh_fixture(src):
    from installer.verify import run_all

    root = src.parent / "verify-root"
    shutil.copytree(src, root)
    data = render_repo_lock(root)
    (root / "gcw.lock").write_text(data.render(), encoding="utf-8")
    verdicts = {v.gate: v for v in run_all(root)}
    failed = {g: v for g, v in verdicts.items() if not v.ok}
    assert not failed, failed
    assert verdicts["VG-10"].ok and verdicts["VG-14"].ok
    assert verdicts["VG-11"].ok and verdicts["VG-12"].ok


def test_verify_gates_report_breakage(src, tmp_path: Path):
    from installer.verify import (
        vg01_frontmatter,
        vg04_unique_ids,
        vg06_acyclic_deterministic,
        vg08_plugin_manifests,
        vg10_canon_sha256,
        vg12_metrics_guardrails,
    )

    work = tmp_path / "broken"
    shutil.copytree(src, work)
    # VG-01/SPEC-VERSION: bad version
    skill = work / "plugins" / "gcw-f2-dep" / "skills" / "dep-skill" / "SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8").replace("version: 2.0.0", "version: v2"))
    assert vg01_frontmatter(work).code == "SPEC-VERSION"
    shutil.rmtree(work)
    shutil.copytree(src, work)
    # VG-04/NAME-DUP: divergent clone
    clone = work / "plugins" / "gcw-f2-pin" / "skills" / "dep-skill"
    shutil.copytree(work / "plugins" / "gcw-f2-dep" / "skills" / "dep-skill", clone)
    (clone / "SKILL.md").write_text(
        (clone / "SKILL.md").read_text(encoding="utf-8").replace("2.0.0", "2.0.9")
    )
    assert vg04_unique_ids(work).code == "NAME-DUP"
    shutil.rmtree(work)
    shutil.copytree(src, work)
    # VG-06/DEP-CYCLE
    a = work / "plugins" / "gcw-f2-dep" / "skills" / "dep-skill" / "SKILL.md"
    b = work / "plugins" / "gcw-f2-base" / "skills" / "base-skill" / "SKILL.md"
    a.write_text(a.read_text(encoding="utf-8").replace("version: 2.0.0", "version: 2.0.0\ndeps:\n  - \"skill:base-skill\""))
    b.write_text(b.read_text(encoding="utf-8").replace(
        'deps:\n  - "instruction:f2-instruction"',
        'deps:\n  - "instruction:f2-instruction"\n  - "skill:dep-skill"'))
    assert vg06_acyclic_deterministic(work).code == "DEP-CYCLE"
    shutil.rmtree(work)
    shutil.copytree(src, work)
    # VG-08/PIN-RANGE
    manifest = work / "plugins" / "gcw-f2-pin" / "plugin.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["dependencies"] = [{"name": "gcw-f2-dep", "version": "~2"}]
    manifest.write_text(json.dumps(data, indent=2) + "\n")
    assert vg08_plugin_manifests(work).code == "PIN-RANGE"
    shutil.rmtree(work)
    shutil.copytree(src, work)
    # VG-10: pin mismatch blocks in CI mode, warns in dev mode (F-07 surfaces)
    (work / "canon" / "registry.md").write_text(
        (work / "canon" / "registry.md").read_text(encoding="utf-8") + "\ntampered\n"
    )
    strict = vg10_canon_sha256(work, strict=True)
    assert not strict.ok and strict.code == "PIN-HASH"
    dev = vg10_canon_sha256(work, strict=False)
    assert dev.ok and dev.code == "PIN-HASH" and "WARNING" in dev.message
    # VG-12 ratchet (А-1, §2.1 method): a byte-identical same-kind copy in a
    # SECOND plugin grows the dup-name counter; baseline {skill: 0} fails it.
    # (The ratified А-1 counter is the §2.1 multi-plugin method; the
    # copies/skill ratio is inventory context, not gated.)
    clone = work / "plugins" / "gcw-f2-pin" / "skills" / "dep-skill"
    shutil.copytree(work / "plugins" / "gcw-f2-dep" / "skills" / "dep-skill", clone)
    tight = vg12_metrics_guardrails(work, baselines={"skill": 0})
    assert not tight.ok and tight.code == "METRIC-REGRESSION"
    # with the Ф0 baseline (fixture tree has no docs/ -> module constant) it stays green
    assert vg12_metrics_guardrails(work).ok


def test_verify_cli_machine_exit_codes(src, tmp_path: Path):
    from installer.verify import main as verify_main

    root = tmp_path / "vroot"
    shutil.copytree(src, root)
    data = render_repo_lock(root)
    (root / "gcw.lock").write_text(data.render(), encoding="utf-8")
    assert verify_main(["--root", str(root), "--gate", "VG-14", "--json"]) == 0
    (root / "plugins" / "gcw-f2-dep" / "skills" / "dep-skill" / "SKILL.md").write_text("drift")
    assert verify_main(["--root", str(root), "--gate", "VG-14"]) == 1


def test_verify_subcommand_forwards_cli_args(src, tmp_path: Path):
    """F2b cutover regression: `python3 -m installer verify` crashed with
    AttributeError ('Namespace' object has no attribute 'source') because
    the verify subparser declared no flags while the dispatcher read
    args.source (F2a landed the dispatcher without its parser half). The
    subcommand must forward --source as verify's --root and pass through
    --gate/--json like the lock dispatch does."""
    root = tmp_path / "vsub"
    shutil.copytree(src, root)
    (root / "gcw.lock").write_text(render_repo_lock(root).render(), encoding="utf-8")
    env = {
        "PATH": "/usr/bin:/bin",
        "PYTHONPATH": str(support.REPO_ROOT),
        "PYTHONDONTWRITEBYTECODE": "1",
        "HOME": str(tmp_path),
    }
    proc = subprocess.run(
        [sys.executable, "-m", "installer", "verify",
         "--source", str(root), "--gate", "VG-14", "--json"],
        capture_output=True, text=True, timeout=120,
        cwd=str(support.REPO_ROOT), env=env,
    )
    assert "AttributeError" not in proc.stderr, proc.stderr[-400:]
    assert proc.returncode == 0, (proc.stdout[-400:], proc.stderr[-400:])
    rows = json.loads(proc.stdout)
    assert rows and all(r["gate"] == "VG-14" and r["ok"] for r in rows)


# ---------------------------------------------------------------------------
# lane docking (2026-11-17, lane B findings 1-5): §6.4 machine rows,
# fail-closed gates, А-1 methodology, bootstrap freshness, runpy warning
# ---------------------------------------------------------------------------

_ERROR_LINE_RE = re.compile(r"^VG-(\d{2}) ([A-Z][A-Z-]*): (\S+) — (.*)$")


def test_verify_row_format_machine_contract():
    """§6.4 machine contract: FAIL = `VG-xx CODE: path — message` (the
    regex lane B's glue parses); PASS stays state-first and never matches
    the error-line shape (a PASS row parsed as an error would be a false
    red)."""
    from installer.verify import Verdict, format_verdict

    fail = Verdict("VG-05", False, "DEP-UNKNOWN", "unresolvable ref skill:ghost",
                   path="skills/lonely/SKILL.md")
    line = format_verdict(fail)
    assert line == "VG-05 DEP-UNKNOWN: skills/lonely/SKILL.md — unresolvable ref skill:ghost"
    m = _ERROR_LINE_RE.match(line)
    assert m is not None and m.group(2) == "DEP-UNKNOWN"
    ok = format_verdict(Verdict("VG-05", True, None, "fine"))
    assert ok == "PASS VG-05: fine" and _ERROR_LINE_RE.match(ok) is None
    warn = format_verdict(Verdict("VG-10", True, "PIN-HASH", "drift — dev WARNING"))
    assert warn == "PASS VG-10 [PIN-HASH]: drift — dev WARNING"


def test_verify_fail_closed_on_broken_trees(src, tmp_path: Path):
    """A broken tree renders VG FAIL rows, never a traceback (lane B pin:
    the index's fail-closed codes must surface through EVERY gate)."""
    from installer.verify import run_all

    work = tmp_path / "slug"
    shutil.copytree(src, work)
    bad = work / "skills" / "Bad_Slug!"
    bad.mkdir(parents=True)
    (bad / "SKILL.md").write_text("---\nname: Bad_Slug!\ndescription: bad slug\n---\n\nb\n")
    verdicts = {v.gate: v for v in run_all(work)}  # must not raise
    for vg in ("VG-01", "VG-02", "VG-03"):  # spec §7 attribution set
        assert not verdicts[vg].ok and verdicts[vg].code == "SPEC-FIELD", (vg, verdicts[vg])
    # metrics/determinism gates defer honestly instead of crashing
    for vg in ("VG-11", "VG-12", "VG-13"):
        assert verdicts[vg].ok and "deferred" in verdicts[vg].message, (vg, verdicts[vg])

    work2 = tmp_path / "dep"
    shutil.copytree(src, work2)
    lonely = work2 / "skills" / "lonely"
    lonely.mkdir(parents=True)
    (lonely / "SKILL.md").write_text(
        "---\nname: lonely\ndescription: (GCW fixture) Lonely dep probe.\n"
        "user-invocable: false\nkind: skill\nversion: 1.0.0\n"
        'deps:\n  - "skill:ghost"\n---\n\nx\n'
    )
    verdicts = {v.gate: v for v in run_all(work2)}
    assert not verdicts["VG-05"].ok and verdicts["VG-05"].code == "DEP-UNKNOWN"
    # §6.4 carries the offending carrier path (ref -> source_path lookup)
    assert "lonely" in verdicts["VG-05"].path
    # DEP-UNKNOWN is VG-05's code: VG-06 defers honestly, no crash
    assert verdicts["VG-06"].ok and "deferred" in verdicts["VG-06"].message


def test_vg11_counts_all_non_rule_legacy(src, tmp_path: Path):
    """VG-11 methodology (lane B's fixated method): ALL non-rule components
    without a passport — any kind — count; the ratchet fails on growth."""
    from installer.verify import vg11_legacy_inventory

    work = tmp_path / "w"
    shutil.copytree(src, work)
    index = build_index(work)
    expected = sum(1 for c in index.components.values() if not c.has_passport and c.kind != "rule")
    assert expected > 0
    verdict = vg11_legacy_inventory(work, baseline=expected)
    assert verdict.ok and f"legacy inventory {expected}" in verdict.message
    grown = vg11_legacy_inventory(work, baseline=expected - 1)
    assert not grown.ok and grown.code == "LEGACY-NOTE"


def test_vg12_dup_counter_is_plugin_spread_same_kind(src, tmp_path: Path):
    """А-1 method pin: the counter grows only when one name spans >1
    DISTINCT plugin dir; cross-kind name matches never count (ОВ-5)."""
    from installer.verify import vg12_metrics_guardrails

    work = tmp_path / "xk"
    shutil.copytree(src, work)
    agent = work / "plugins" / "gcw-f2-pin" / "agents" / "dep-skill.agent.md"
    agent.parent.mkdir(parents=True, exist_ok=True)
    agent.write_text("---\nname: dep-skill\ndescription: cross-kind name match\n---\n\nb\n")
    assert vg12_metrics_guardrails(work, baselines={"skill": 0}).ok  # cross-kind: no dupe


def test_freshness_dev_lock_repo_sha_is_provenance_not_gate(src):
    """Bootstrap semantics (lane B finding 4): the committed dev lock's
    repo_sha is generation provenance — HEAD moves around a committed lock
    (including the commit that lands it), so repo_sha-vs-HEAD must not
    stale the dev lock; the source re-resolve pins freshness. An
    install-channel lock keeps the strict comparison."""
    index = build_index(src)
    dev = render_repo_lock(src)
    dev.repo_sha = "0" * 40
    assert freshness_findings(dev, index, head_sha="1" * 40) == []
    install = LockData(profile="zcode", channel="git", repo_sha="0" * 40,
                       components=dev.components, plugins=dev.plugins)
    findings = freshness_findings(install, index, head_sha="1" * 40)
    assert any("repo_sha drifted" in f for f in findings)


def test_cli_entries_emit_no_runtime_warning(tmp_path: Path):
    """runpy bootstrap: eager package-level imports of the -m target used
    to emit `RuntimeWarning: '<module>' found in sys.modules ...` on every
    CI gate invocation (lane B finding 5)."""
    root = tmp_path / "r"
    shutil.copytree(support.SOURCETREE, root)
    env = {
        "PATH": "/usr/bin:/bin",
        "PYTHONPATH": str(support.REPO_ROOT),
        "PYTHONDONTWRITEBYTECODE": "1",
        "HOME": str(tmp_path),
    }
    for args in (["-m", "installer.lock", "--check", "--root", str(root)],
                 ["-m", "installer.verify", "--root", str(root)]):
        proc = subprocess.run(
            [sys.executable, *args],
            capture_output=True, text=True, timeout=120,
            cwd=str(support.REPO_ROOT), env=env,
        )
        assert "found in sys.modules" not in proc.stderr, (args, proc.stderr[-400:])
        assert "RuntimeWarning" not in proc.stderr, (args, proc.stderr[-400:])


# ---------------------------------------------------------------------------
# CI freshness gate module entry (VG-14; lane B calls this exact command)
# (covered by test_lock_module_check_entry above)
# ---------------------------------------------------------------------------

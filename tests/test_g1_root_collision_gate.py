"""G1 root-collision gate (D-MH1 Phase 1, archcom contract 2026-12-16 §3).

Covers the slice's test list: the ownership ladder (а)/(б)/(б')/(в)/(г)
with payload-equality ordering, the two-stage preflight (declared vs
emitted finals), samefile bind-alias detection, the TOCTOU post-merge
assert (fail-closed abort), registry integrity R1/R2/R3 (including the
unknown-field roundtrip and the MAJOR refusal), and the CLI dry-run
rewiring with non-zero exits on gate verdicts.

Defense frame under test: bugs and injections (OWASP LLM01) — NOT root
compromise (CWE-345). vscode-plugin is out of G1 train 1 (contract §3).
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from installer import root_gate
from installer.errors import (
    OWNERSHIP_CONFLICT,
    ROOT_COLLISION,
    UNCLAIMED_ROOT,
    InstallerError,
)
from installer.ownership import Ownership, REGISTRY_VERSION, resolve_key
from installer.plan import Seed
from installer.profiles.pi import PiTargets
from installer.profiles.zcode import ZcodeTargets
from installer.translations import MARKER_BEGIN

TESTS = Path(__file__).resolve().parent
FIXTURE_SUPPORT = TESTS / "fixtures" / "hub_f2" / "support.py"

_spec = importlib.util.spec_from_file_location("hub_f2_support", FIXTURE_SUPPORT)
support = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(support)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def zcode_targets(tmp: Path) -> ZcodeTargets:
    return ZcodeTargets(zhome=tmp / ".zcode")


def _rec(path: Path, *, profile: str = "copilot", surface: str = "copilot",
         kind: str = "skill", rec_id: str = "intruder", digest: str = "sha256:x") -> dict:
    return {
        "path": str(path),
        "profile": profile,
        "surface": surface,
        "kind": kind,
        "id": rec_id,
        "digest": digest,
        "installed_at": "2026-12-17T00:00:00Z",
        "installed_via": "standalone",
    }


def _write_registry(state: Path, records: list[dict], **extra) -> None:
    state.mkdir(parents=True, exist_ok=True)
    doc = {"version": REGISTRY_VERSION, "records": records}
    doc.update(extra)
    (state / "ownership.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def _loaded(state: Path) -> Ownership:
    return Ownership.load(state / "ownership.json")


def _preflight(tmp: Path, *, profile_name="zcode", targets=None, ownership=None,
               finals=None, adopt_root=False, target_dirs=None):
    targets = targets or zcode_targets(tmp)
    ownership = ownership or Ownership()
    return root_gate.run_preflight(
        profile_name=profile_name,
        targets=targets,
        target_dirs=target_dirs if target_dirs is not None else targets.target_dirs(),
        ownership=ownership,
        finals=finals or {},
        adopt_root=adopt_root,
    )


# ---------------------------------------------------------------------------
# ladder (а) — foreign registry records, payload-equality ordering
# ---------------------------------------------------------------------------


def test_ladder_a_foreign_record_under_root_refuses(tmp_path):
    state = tmp_path / "state"
    intruder = tmp_path / ".zcode" / "skills" / "intruder"
    _write_registry(state, [_rec(intruder)])
    with pytest.raises(InstallerError) as e:
        _preflight(tmp_path, ownership=_loaded(state))
    assert e.value.code == ROOT_COLLISION
    assert "registry owner='copilot'" in e.value.message
    assert "G1-ROOT-COLLISION" in e.value.message


def test_ladder_a_payload_equality_before_heuristics(tmp_path):
    """Foreign record AT an emitted final with EQUAL planned digest = the
    Г-1 foreign-equal no-op — no collision; the render comparison runs
    before any GCW-like heuristic (contract ordering)."""
    state = tmp_path / "state"
    final = tmp_path / ".zcode" / "skills" / "base-skill"
    digest = "sha256:planned"
    _write_registry(state, [_rec(final, digest=digest)])
    final.mkdir(parents=True)  # a dir entry that would trip (г) otherwise
    report = _preflight(
        tmp_path, ownership=_loaded(state), finals={resolve_key(final): digest},
        adopt_root=True,
    )
    assert report.checks  # reached the end: no ROOT-COLLISION raised


def test_ladder_a_payload_unequal_at_final_refuses(tmp_path):
    state = tmp_path / "state"
    final = tmp_path / ".zcode" / "skills" / "base-skill"
    _write_registry(state, [_rec(final, digest="sha256:foreign")])
    with pytest.raises(InstallerError) as e:
        _preflight(
            tmp_path, ownership=_loaded(state),
            finals={resolve_key(final): "sha256:planned"},
        )
    assert e.value.code == ROOT_COLLISION


def test_ladder_a_e_shelf_allowlist(tmp_path):
    """Verdict E: zcode mirror records under pi's skills shelf are the
    NAMED exception («pi consumes, zcode owns», P3-1) — not a collision."""
    state = tmp_path / "state"
    targets = PiTargets(
        agents_dir=tmp_path / ".agents", agent_dir=tmp_path / ".pi-agent"
    )
    shelf_skill = targets.skills_dir / "shared-skill"
    _write_registry(
        state,
        [_rec(shelf_skill, profile="zcode", surface="mirror", rec_id="shared-skill")],
    )
    report = _preflight(
        tmp_path, profile_name="pi", targets=targets, ownership=_loaded(state)
    )
    assert any(c.startswith("(а)") for c in report.checks)


def test_ladder_a_foreign_record_off_the_shelf_refuses_for_pi(tmp_path):
    """The allow-list scopes to the SHELF surface only: a foreign record
    elsewhere in pi's roots refuses."""
    state = tmp_path / "state"
    targets = PiTargets(
        agents_dir=tmp_path / ".agents", agent_dir=tmp_path / ".pi-agent"
    )
    _write_registry(
        state,
        [_rec(targets.canon_target, profile="zcode", surface="zcode", kind="marker")],
    )
    with pytest.raises(InstallerError) as e:
        _preflight(tmp_path, profile_name="pi", targets=targets, ownership=_loaded(state))
    assert e.value.code == ROOT_COLLISION


# ---------------------------------------------------------------------------
# ladder (б) — foreign GCW artifacts
# ---------------------------------------------------------------------------


def test_ladder_b_foreign_marker_block(tmp_path):
    zhome = tmp_path / ".zcode"
    zhome.mkdir(parents=True)
    (zhome / "FOREIGN.md").write_text(
        f"{MARKER_BEGIN}\nforeign content\n<!-- gcw:end -->\n", encoding="utf-8"
    )
    with pytest.raises(InstallerError) as e:
        _preflight(tmp_path)
    assert e.value.code == ROOT_COLLISION
    assert "foreign GCW marker block" in e.value.message


def test_ladder_b_own_marker_block_passes(tmp_path):
    zhome = tmp_path / ".zcode"
    zhome.mkdir(parents=True)
    (zhome / "AGENTS.md").write_text(
        f"{MARKER_BEGIN}\nour block\n<!-- gcw:end -->\n", encoding="utf-8"
    )
    report = _preflight(tmp_path)
    assert "(б) foreign GCW artifacts: clean" in report.checks


def test_ladder_b_gcw_backup_outside_deploy_dirs(tmp_path):
    zhome = tmp_path / ".zcode"
    (zhome / ".gcw-backup").mkdir(parents=True)
    with pytest.raises(InstallerError) as e:
        _preflight(tmp_path)
    assert e.value.code == ROOT_COLLISION
    assert ".gcw-backup" in e.value.message


def test_ladder_b_gcw_backup_inside_deploy_dirs_passes(tmp_path):
    (tmp_path / ".zcode" / "skills" / ".gcw-backup").mkdir(parents=True)
    report = _preflight(tmp_path)
    assert "(б) foreign GCW artifacts: clean" in report.checks


# ---------------------------------------------------------------------------
# ladder (б') — unclaimed root + the named adopt unlock (I5)
# ---------------------------------------------------------------------------


def test_ladder_b_dash_unclaimed_signatures_refuse(tmp_path):
    skill = tmp_path / ".zcode" / "skills" / "base-skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: base-skill\n---\nbody\n", encoding="utf-8")
    with pytest.raises(InstallerError) as e:
        _preflight(tmp_path)
    assert e.value.code == UNCLAIMED_ROOT
    assert "G1-UNCLAIMED-ROOT" in e.value.message
    assert "--adopt-root" in e.value.message


def test_ladder_b_dash_adopt_root_records_only(tmp_path):
    """The named unlock: --adopt-root re-claims the signatures as ownership
    RECORDS; the files are byte-identical afterwards (I5: records only)."""
    skill = tmp_path / ".zcode" / "skills" / "base-skill"
    skill.mkdir(parents=True)
    body = "---\nname: base-skill\n---\nbody\n"
    (skill / "SKILL.md").write_text(body, encoding="utf-8")
    ownership = Ownership()
    report = _preflight(tmp_path, ownership=ownership, adopt_root=True)
    assert report.adopted, "the adopt pass must report what it recorded"
    rec = ownership.records.get(resolve_key(skill))
    assert rec is not None
    assert rec.profile == "zcode"
    assert rec.installed_via == "adopt-root"
    assert (skill / "SKILL.md").read_text(encoding="utf-8") == body  # file untouched


def test_ladder_b_dash_claimed_root_passes(tmp_path):
    """Same signatures WITH records of our profile = a claimed root (the
    normal reinstall shape) — (б') stays silent."""
    state = tmp_path / "state"
    skill = tmp_path / ".zcode" / "skills" / "base-skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: base-skill\n---\n", encoding="utf-8")
    _write_registry(
        state,
        [_rec(skill, profile="zcode", surface="zcode", rec_id="base-skill",
              digest="sha256:own")],
    )
    report = _preflight(tmp_path, ownership=_loaded(state))
    assert any(c.startswith("(б')") for c in report.checks)


# ---------------------------------------------------------------------------
# ladder (в) + samefile — the static matrix as DATA
# ---------------------------------------------------------------------------


def test_ladder_v_env_resolved_intersection_refuses(tmp_path, monkeypatch):
    """Scenario B core: two overrides resolve two profiles into one root —
    the matrix catches it before anything is touched."""
    shared = tmp_path / "shared"
    monkeypatch.setenv("ZCODE_HOME", str(shared))
    monkeypatch.setenv("PI_AGENTS_DIR", str(shared))
    targets = PiTargets(agents_dir=shared, agent_dir=tmp_path / ".pi-agent")
    with pytest.raises(InstallerError) as e:
        _preflight(tmp_path, profile_name="pi", targets=targets)
    assert e.value.code == ROOT_COLLISION
    assert "'zcode'" in e.value.message


def test_ladder_v_distinct_roots_pass(tmp_path, monkeypatch):
    monkeypatch.setenv("ZCODE_HOME", str(tmp_path / "z-other"))
    monkeypatch.setenv("PI_AGENTS_DIR", str(tmp_path / "pi-other"))
    targets = PiTargets(
        agents_dir=tmp_path / "pi-other", agent_dir=tmp_path / "pi-agent-dir"
    )
    report = _preflight(tmp_path, profile_name="pi", targets=targets)
    assert report.checks


def test_samefile_bind_alias_refuses(tmp_path, monkeypatch):
    """Bind alias: two spellings, one physical directory — Path.samefile
    refuses what resolve() cannot unify lexically. A symlink alias would
    collapse under .resolve() and be caught by (в) equality instead; the
    honest simulation of the bind spelling (resolve-refractory) pins TWO
    seams: the claim resolver returns the RAW alias spelling, and the key
    normalization keeps both spellings distinct (what a real bind mount
    looks like to resolve())."""
    physical = tmp_path / "physical-root"
    physical.mkdir()
    alias = tmp_path / "bind-alias-root"
    alias.symlink_to(physical)
    original = root_gate._resolve_claim_roots
    monkeypatch.setattr(
        root_gate,
        "_resolve_claim_roots",
        lambda key: ([Path(alias)] if key == "zcode" else original(key)),
    )
    monkeypatch.setattr(
        root_gate,
        "resolve_key",
        lambda p: str(Path(p).absolute()),  # bind spellings never collapse
    )
    targets = PiTargets(agents_dir=physical, agent_dir=tmp_path / ".pi-agent")
    with pytest.raises(InstallerError) as e:
        _preflight(tmp_path, profile_name="pi", targets=targets)
    assert e.value.code == ROOT_COLLISION
    assert "SAME FILE" in e.value.message


def test_samefile_nonexistent_pairs_skipped(tmp_path, monkeypatch):
    """Missing roots do not fabricate samefile evidence."""
    monkeypatch.setenv("ZCODE_HOME", str(tmp_path / "absent-z"))
    targets = PiTargets(
        agents_dir=tmp_path / "absent-pi", agent_dir=tmp_path / "absent-canon"
    )
    report = _preflight(tmp_path, profile_name="pi", targets=targets)
    assert report.checks


# ---------------------------------------------------------------------------
# ladder (г) — native / foreign / empty
# ---------------------------------------------------------------------------


def test_ladder_g_native_content_passes(tmp_path):
    zhome = tmp_path / ".zcode"
    (zhome / "skills").mkdir(parents=True)
    (zhome / "cli").mkdir()
    report = _preflight(tmp_path)
    assert "(г) native/foreign content: clean" in report.checks


def test_ladder_g_empty_dir_is_clean_slate(tmp_path):
    (tmp_path / ".zcode").mkdir()
    report = _preflight(tmp_path)
    assert report.checks


def test_ladder_g_unknown_junk_refuses(tmp_path):
    zhome = tmp_path / ".zcode"
    (zhome / "mystery").mkdir(parents=True)
    with pytest.raises(InstallerError) as e:
        _preflight(tmp_path)
    assert e.value.code == UNCLAIMED_ROOT
    assert "mystery" in e.value.message


def test_ladder_g_recorded_entries_exempt(tmp_path):
    """Recorded entries of our profile are exempt from (г) even when their
    names carry no signature pattern."""
    state = tmp_path / "state"
    zhome = tmp_path / ".zcode"
    (zhome / "gcw" / "instructions").mkdir(parents=True)
    _write_registry(
        state,
        [_rec(zhome / "gcw", profile="zcode", surface="zcode", kind="dir",
              rec_id="canon")],
    )
    report = _preflight(tmp_path, ownership=_loaded(state))
    assert "(г) native/foreign content: clean" in report.checks


# ---------------------------------------------------------------------------
# two-stage preflight (engine-level integration)
# ---------------------------------------------------------------------------


@pytest.fixture()
def f2_src(tmp_path: Path) -> Path:
    return support.make_source(tmp_path, history=False)


def _engine_for(profile: str, tmp_path: Path, src: Path):
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    return support.make_engine(profile, src, state)


def test_two_stage_clean_install_passes(tmp_path, f2_src):
    engine = _engine_for("zcode", tmp_path, f2_src)
    outcome = engine.install(Seed.all())
    assert outcome.rolled_back == []
    assert outcome.installed


def test_two_stage_preflight_refuses_before_mutation(tmp_path, f2_src):
    """Stage 1 catches a foreign registry record under our root and
    refuses BEFORE any file exists (fail-closed preflight, I1)."""
    engine = _engine_for("zcode", tmp_path, f2_src)
    zhome = engine.targets.zhome
    _write_registry(
        engine.state_root, [_rec(zhome / "skills" / "intruder", digest="sha256:q")]
    )
    with pytest.raises(InstallerError) as e:
        engine.install(Seed.all())
    assert e.value.code == ROOT_COLLISION
    assert not zhome.exists(), "the refusal must precede any mutation"


def test_two_stage_emitted_finals_payload_equal_noop(tmp_path, f2_src):
    """Stage 2 (emitted finals): a foreign record lands on ONE zcode skill
    path with the SAME bytes (the rest of the registry stays ours, so (б')
    sees a claimed root) — the gate's payload-equality exemption lets the
    run degrade to the foreign-equal no-op skip (Г-1), not a COLLISION."""
    engine = _engine_for("zcode", tmp_path, f2_src)
    engine.install(Seed.all())
    registry = engine.state_root / "ownership.json"
    records = json.loads(registry.read_text(encoding="utf-8"))["records"]
    skill_records = [
        r for r in records
        if r["profile"] == "zcode" and "/skills/" in r["path"]
    ]
    assert len(skill_records) > 1
    victim = skill_records[0]
    foreignized = {
        r["path"]: (
            _rec(Path(r["path"]), profile="copilot", surface="copilot",
                 rec_id=r["id"], digest=r["digest"])
            if r["path"] == victim["path"] else r
        )
        for r in records
    }
    _write_registry(engine.state_root, list(foreignized.values()))
    outcome2 = engine.install(Seed.all())
    assert outcome2.skipped_foreign, "equal foreign bytes must skip, not collide"
    assert any(victim["path"] in line for line in outcome2.skipped_foreign)


def test_dry_run_gate_refuses(tmp_path, f2_src):
    engine = _engine_for("zcode", tmp_path, f2_src)
    _write_registry(
        engine.state_root,
        [_rec(engine.targets.zhome / "skills" / "intruder")],
    )
    with pytest.raises(InstallerError) as e:
        engine.install(Seed.all(), dry_run=True)
    assert e.value.code == ROOT_COLLISION


# ---------------------------------------------------------------------------
# TOCTOU — post-merge assert in the commit stage (fail-closed abort)
# ---------------------------------------------------------------------------


def test_toctou_post_merge_assert_aborts_before_write(tmp_path):
    """A foreign record lands on disk AFTER our load (the t0→save window);
    merge-at-save adopts it, the assert fires BEFORE the write, and the
    on-disk file stays exactly as the parallel writer left it."""
    state = tmp_path / "state"
    targets = zcode_targets(tmp_path)
    clean = {"version": REGISTRY_VERSION, "records": []}
    poisoned = {
        "version": REGISTRY_VERSION,
        "records": [_rec(targets.zhome / "skills" / "intruder")],
    }
    state.mkdir(parents=True)
    poisoned_bytes = json.dumps(poisoned, indent=2, sort_keys=True) + "\n"
    reg = state / "ownership.json"
    reg.write_text(json.dumps(clean, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    own = Ownership.load(reg)  # t0: clean
    reg.write_text(poisoned_bytes, encoding="utf-8")  # the parallel write

    own.save_validator = root_gate.make_save_validator(
        profile_name="zcode", targets=targets, finals={}
    )
    with pytest.raises(InstallerError) as e:
        own.save()
    assert e.value.code == ROOT_COLLISION
    assert "post-merge assert" in e.value.message
    assert reg.read_text(encoding="utf-8") == poisoned_bytes, "no write may land"


def test_toctou_assert_accepts_own_and_equal_foreign(tmp_path):
    state = tmp_path / "state"
    targets = zcode_targets(tmp_path)
    own_skill = targets.zhome / "skills" / "mine"
    foreign_at_final = targets.zhome / "skills" / "theirs"
    _write_registry(
        state,
        [
            _rec(own_skill, profile="zcode", surface="zcode", rec_id="mine"),
            _rec(foreign_at_final, digest="sha256:planned"),
        ],
    )
    own = _loaded(state)
    own.save_validator = root_gate.make_save_validator(
        profile_name="zcode", targets=targets,
        finals={resolve_key(foreign_at_final): "sha256:planned"},
    )
    own.save()  # must not raise
    assert (state / "ownership.json").exists()


# ---------------------------------------------------------------------------
# registry integrity — R1 structural validation (load AND merge-at-save)
# ---------------------------------------------------------------------------


def _reg_file(state: Path, doc: object) -> Path:
    state.mkdir(parents=True, exist_ok=True)
    reg = state / "ownership.json"
    if isinstance(doc, (dict, list)):
        reg.write_text(json.dumps(doc), encoding="utf-8")
    else:
        reg.write_text(doc, encoding="utf-8")
    return reg


def test_r1_missing_required_key_refuses(tmp_path):
    """The old load crashed with an unhandled KeyError on a record without
    'path'; R1 refuses with a machine-readable code instead."""
    reg = _reg_file(
        tmp_path,
        {"version": 1, "records": [{"profile": "zcode", "surface": "zcode"}]},
    )
    with pytest.raises(InstallerError) as e:
        Ownership.load(reg)
    assert e.value.code == OWNERSHIP_CONFLICT
    assert "R1" in e.value.message


def test_r1_relative_path_refuses(tmp_path):
    reg = _reg_file(
        tmp_path,
        {"version": 1, "records": [_rec(Path("relative/path"))]},
    )
    with pytest.raises(InstallerError) as e:
        Ownership.load(reg)
    assert "absolute" in e.value.message


def test_r1_unknown_profile_refuses_g4_style(tmp_path):
    reg = _reg_file(
        tmp_path,
        {"version": 1, "records": [_rec(tmp_path / "x", profile="hermes")]},
    )
    with pytest.raises(InstallerError) as e:
        Ownership.load(reg)
    assert e.value.code == OWNERSHIP_CONFLICT
    assert "unknown profile" in e.value.message


def test_r1_merge_from_disk_gated_too(tmp_path):
    """A parallel clean profile must not ADOPT a poisoned record from disk
    at merge-at-save: the same validation gates the merge (fail-closed),
    and the on-disk file stays untouched."""
    state = tmp_path / "state"
    good = _rec(tmp_path / "a", profile="zcode", surface="zcode")
    _write_registry(state, [good])
    own = _loaded(state)
    poisoned = {
        "version": 1,
        "records": [good, {"profile": "zcode", "surface": "zcode"}],  # no path/id
    }
    reg = state / "ownership.json"
    reg.write_text(json.dumps(poisoned), encoding="utf-8")
    with pytest.raises(InstallerError) as e:
        own.save()
    assert "R1" in e.value.message
    assert reg.read_bytes() == json.dumps(poisoned).encode("utf-8")


# ---------------------------------------------------------------------------
# registry integrity — R2 evolution contract (raw passthrough per record)
# ---------------------------------------------------------------------------


def test_r2_unknown_record_field_roundtrips(tmp_path):
    """The writer merges, never overwrites: an unknown record field
    survives load → render_bytes byte-for-byte (the mixed-machine vector)."""
    reg = _reg_file(
        tmp_path,
        {"version": 1,
         "records": [{**_rec(tmp_path / "a", profile="zcode", surface="zcode"),
                      "future_minor_field": {"additive": True}}]},
    )
    own = Ownership.load(reg)
    rendered = json.loads(own.render_bytes().decode("utf-8"))
    assert rendered["records"][0]["future_minor_field"] == {"additive": True}


def test_r2_unknown_toplevel_field_roundtrips(tmp_path):
    """render_bytes used to serialize ONLY version+records — the silent
    field-loss vector; unknown top-level fields now survive."""
    reg = _reg_file(
        tmp_path,
        {"version": 1, "records": [], "inode_canary": "train-2",
         "future_index": [1, 2]},
    )
    own = Ownership.load(reg)
    rendered = json.loads(own.render_bytes().decode("utf-8"))
    assert rendered["inode_canary"] == "train-2"
    assert rendered["future_index"] == [1, 2]


def test_r2_merge_at_save_preserves_foreign_fields(tmp_path):
    """A second profile's save must not lose a NEWER engine's additive
    fields on records it does not own (merge, not overwrite)."""
    state = tmp_path / "state"
    mine = _rec(tmp_path / "mine", profile="zcode", surface="zcode")
    _write_registry(state, [mine])
    own = _loaded(state)
    theirs = {
        **_rec(tmp_path / "theirs", profile="copilot", surface="copilot"),
        "future_field": 42,
    }
    reg = state / "ownership.json"
    reg.write_text(
        json.dumps({"version": 1, "records": [mine, theirs]}), encoding="utf-8"
    )
    own.save()
    on_disk = json.loads(reg.read_text(encoding="utf-8"))
    by_path = {r["path"]: r for r in on_disk["records"]}
    assert by_path[str(tmp_path / "theirs")]["future_field"] == 42


def test_r2_refresh_keeps_extra(tmp_path):
    state = tmp_path / "state"
    mine = {**_rec(tmp_path / "mine", profile="zcode", surface="zcode"),
            "future_field": "keep-me"}
    _write_registry(state, [mine])
    own = _loaded(state)
    key = resolve_key(tmp_path / "mine")
    own.refresh(
        Path(key), profile="zcode", surface="zcode", kind="skill",
        comp_id="mine", digest=mine["digest"], installed_via="update",
    )
    rendered = json.loads(own.render_bytes().decode("utf-8"))
    rec = next(r for r in rendered["records"] if r["path"] == key)
    assert rec["future_field"] == "keep-me"


# ---------------------------------------------------------------------------
# registry integrity — R3 version gate
# ---------------------------------------------------------------------------


def test_r3_higher_major_refuses(tmp_path):
    reg = _reg_file(tmp_path, {"version": REGISTRY_VERSION + 1, "records": []})
    with pytest.raises(InstallerError) as e:
        Ownership.load(reg)
    assert "NEWER" in e.value.message


def test_r3_merge_gates_higher_version_too(tmp_path):
    state = tmp_path / "state"
    _write_registry(state, [])
    own = _loaded(state)
    reg = state / "ownership.json"
    reg.write_text(json.dumps({"version": 99, "records": []}), encoding="utf-8")
    with pytest.raises(InstallerError) as e:
        own.save()
    assert "NEWER" in e.value.message


def test_r3_current_and_missing_version_accepted(tmp_path):
    reg = _reg_file(tmp_path, {"version": REGISTRY_VERSION, "records": []})
    Ownership.load(reg)  # must not raise
    legacy = _reg_file(tmp_path / "legacy", {"records": []})
    Ownership.load(legacy)  # pre-version registries stay readable


def test_r3_non_integer_version_refuses(tmp_path):
    reg = _reg_file(tmp_path, {"version": "1", "records": []})
    with pytest.raises(InstallerError) as e:
        Ownership.load(reg)
    assert "integer" in e.value.message


# ---------------------------------------------------------------------------
# CLI — dry-run rewiring, --adopt-root, exit codes
# ---------------------------------------------------------------------------


def _cli_args(src: Path, state: Path, home: Path) -> list[str]:
    return [
        "install", "all",
        "--profile", "zcode", "--source", str(src),
        "--state-root", str(state), "--home", str(home),
    ]


def test_cli_dry_run_clean_is_zero_exit(tmp_path, f2_src, monkeypatch, capsys):
    from installer.__main__ import cli_entry

    state = tmp_path / "state"
    home = tmp_path / "home"  # --home IS the zcode root (zhome)
    monkeypatch.setattr(sys, "argv", ["prog", *_cli_args(f2_src, state, home), "--dry-run"])
    rc = cli_entry()
    assert rc == 0
    out = capsys.readouterr().out
    assert "dry-run: nothing installed" in out
    assert not (home / "skills").exists(), "dry-run must not deploy"


def test_cli_dry_run_collision_is_nonzero_exit(tmp_path, f2_src, monkeypatch, capsys):
    from installer.__main__ import cli_entry

    state = tmp_path / "state"
    home = tmp_path / "home"
    _write_registry(
        state, [_rec(home / "skills" / "intruder", digest="sha256:q")]
    )
    monkeypatch.setattr(sys, "argv", ["prog", *_cli_args(f2_src, state, home), "--dry-run"])
    rc = cli_entry()
    assert rc == 1
    err = capsys.readouterr().err
    assert "ROOT-COLLISION" in err


def test_cli_mutating_run_collision_is_nonzero_exit(tmp_path, f2_src, monkeypatch, capsys):
    from installer.__main__ import cli_entry

    state = tmp_path / "state"
    home = tmp_path / "home"
    _write_registry(
        state, [_rec(home / "skills" / "intruder", digest="sha256:q")]
    )
    monkeypatch.setattr(sys, "argv", ["prog", *_cli_args(f2_src, state, home)])
    rc = cli_entry()
    assert rc == 1
    assert "ROOT-COLLISION" in capsys.readouterr().err
    assert not (home / "skills").exists(), "failed gate = nothing deployed"


def test_cli_adopt_root_unlocks_unclaimed(tmp_path, f2_src, monkeypatch, capsys):
    """GCW artifacts from a lost registry: the default install refuses;
    the named --adopt-root pass re-claims them (records only) and the run
    proceeds (the deploy then refreshes the adopted records in place)."""
    from installer.__main__ import cli_entry

    state = tmp_path / "state"
    home = tmp_path / "home"
    skill = home / "skills" / "base-skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("stale bytes\n", encoding="utf-8")

    monkeypatch.setattr(sys, "argv", ["prog", *_cli_args(f2_src, state, home)])
    rc = cli_entry()
    assert rc == 1
    assert "UNCLAIMED-ROOT" in capsys.readouterr().err

    monkeypatch.setattr(
        sys, "argv", ["prog", *_cli_args(f2_src, state, home), "--adopt-root"]
    )
    rc = cli_entry()
    assert rc == 0
    out = capsys.readouterr().out
    assert "adopted-root" in out, "the adopt pass must be reported"
    registry = json.loads((state / "ownership.json").read_text(encoding="utf-8"))
    owned = [r for r in registry["records"] if r["profile"] == "zcode"]
    assert owned, "the root ends re-claimed by zcode records"

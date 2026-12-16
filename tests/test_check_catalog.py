"""Tests for scripts/check_catalog.py — the skill catalog gate ([ORG-v2]/S2).

Per leg (2c sync map, 2d unmanaged legs, 2e docs registry, 2s shipped
surfaces, 2t manifests<->plugin legs): a positive case on a healthy
throwaway tree and negative cases per failure mode, each pinning the
failing leg and the exit code. Exit contract: 0 green, 1 at least one
leg red, 2 usage or configuration error. Fixtures build minimal
GCW-shaped trees in tmp_path — no repo file is touched (CR-016: tests
are sequential and hermetic).

The healthy tree carries one managed skill (canonical + map entry + two
legs + hub copy), one plugin-local skill (single leg), one unmanaged
twin (two legs + hub copy, SKILL.md plus an asset file) and two plugin
manifests declaring exactly the skill legs ([ORG-v2]/S3 leg 2t).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import check_catalog as cc

SKILL = "---\nname: {name}\ndescription: test\n---\n\nbody\n"
REGISTRY_HEAD = (
    "# Skill registry\n\n"
    "## Canonical skills (skills-canonical/*.SKILL.md)\n\n"
    "| Skill | Description | Plugins using it |\n|---|---|---|\n"
)
REGISTRY_LOCAL_HEAD = (
    "\n## Plugin-local skills (plugins/*/skills/*/SKILL.md, not in canonical)\n\n"
    "| Skill | Plugin | Description |\n|---|---|---|\n"
)
HEALTHY_LOCAL_ROWS = [("lonely", "alpha"), ("twin", "alpha"), ("twin", "beta")]
HEALTHY_TEXT_FILES = 12  # 5 under plugins/alpha, 4 under plugins/beta, 3 under skills/
ALPHA_SKILLS = ["shared-one", "twin", "lonely"]
BETA_SKILLS = ["shared-one", "twin"]


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _manifest(root: Path, plugin: str, skills: list[str], **extra) -> None:
    data = {"name": plugin, "description": "test", "version": "0.1.0", "skills": skills, **extra}
    _write(root, f"plugins/{plugin}/plugin.json", json.dumps(data, indent=2) + "\n")


def _sync_map(root: Path, entries: dict[str, str]) -> None:
    body = "".join(f'    "{name}": "{filename}",\n' for name, filename in entries.items())
    _write(root, "scripts/sync_shared_skills.py", f"SHARED_SKILLS = {{\n{body}}}\n")


def _registry(root: Path, canonical: list[str], local: list[tuple[str, str]]) -> None:
    rows = "".join(f"| {name} | desc | 2 |\n" for name in canonical)
    local_rows = "".join(f"| {name} | {plugin} | desc |\n" for name, plugin in local)
    _write(root, "docs/en/registry/skills.md", REGISTRY_HEAD + rows + REGISTRY_LOCAL_HEAD + local_rows)


def _tree(tmp_path) -> Path:
    root = tmp_path / "repo"
    for plugin in ("alpha", "beta"):
        _write(root, f"plugins/{plugin}/skills/shared-one/SKILL.md", SKILL.format(name="shared-one"))
        _write(root, f"plugins/{plugin}/skills/twin/SKILL.md", SKILL.format(name="twin"))
        _write(root, f"plugins/{plugin}/skills/twin/extra.md", "asset\n")
    _write(root, "plugins/alpha/skills/lonely/SKILL.md", SKILL.format(name="lonely"))
    _manifest(root, "alpha", ALPHA_SKILLS)
    _manifest(root, "beta", BETA_SKILLS)
    _write(root, "skills/shared-one/SKILL.md", SKILL.format(name="shared-one"))
    _write(root, "skills/twin/SKILL.md", SKILL.format(name="twin"))
    _write(root, "skills/twin/extra.md", "asset\n")
    _write(root, "skills-canonical/shared-one.SKILL.md", SKILL.format(name="shared-one"))
    _sync_map(root, {"shared-one": "shared-one.SKILL.md"})
    _registry(root, ["shared-one"], HEALTHY_LOCAL_ROWS)
    return root


def _legs(root: Path) -> dict[str, cc.Leg]:
    return {leg.gate: leg for leg in cc.run_gate(root)}


def _assert_red(root: Path, gate: str, *needles: str) -> dict[str, cc.Leg]:
    legs = _legs(root)
    assert legs[gate].state == cc.FAIL, legs[gate]
    for needle in needles:
        assert any(needle in finding for finding in legs[gate].findings), (needle, legs[gate].findings)
    return legs


# ---------- happy path ----------

def test_healthy_tree_is_green(tmp_path, capsys):
    root = _tree(tmp_path)
    assert cc.main(["--root", str(root)]) == cc.EXIT_OK
    legs = _legs(root)
    assert [leg.state for leg in legs.values()] == [cc.PASS] * 5
    assert legs["2c"].detail == "1 canonical file(s), 1 map entries"
    assert legs["2e"].detail == "1 canonical + 3 plugin-local row(s) vs catalog"
    assert legs["2t"].detail == "2 plugin manifest(s), 5 declared skill(s)"
    assert capsys.readouterr().out.splitlines()[-1] == "VERDICT: PASS"


def test_sync_map_and_registry_are_read_from_the_tree_under_check(tmp_path):
    """The fixture map names a skill the real repo does not carry: a green
    2c proves the gate indexed the tree under check, not its own repo."""
    legs = _legs(_tree(tmp_path))
    assert legs["2c"].detail == "1 canonical file(s), 1 map entries"
    assert "twin: no hub copy" not in legs["2d"].findings


# ---------- 2c: canonical <-> SHARED_SKILLS, both directions ----------

def test_2c_canonical_file_outside_map_fails(tmp_path):
    root = _tree(tmp_path)
    _write(root, "skills-canonical/orphan.SKILL.md", SKILL.format(name="orphan"))
    legs = _assert_red(root, "2c", "outside SHARED_SKILLS", "skills-canonical/orphan.SKILL.md")
    assert legs["2d"].state == cc.PASS and legs["2e"].state == cc.FAIL  # the registry lags too


def test_2c_map_entry_without_canonical_file_fails(tmp_path):
    root = _tree(tmp_path)
    _sync_map(root, {"shared-one": "shared-one.SKILL.md", "ghost": "ghost.SKILL.md"})
    _assert_red(root, "2c", "SHARED_SKILLS entry without canonical file: ghost -> ghost.SKILL.md")


def test_2c_map_file_name_mismatch_fails(tmp_path):
    root = _tree(tmp_path)
    _sync_map(root, {"shared-one": "renamed.SKILL.md"})
    _write(root, "skills-canonical/renamed.SKILL.md", SKILL.format(name="shared-one"))
    _assert_red(root, "2c", "file name does not name the skill: shared-one -> renamed.SKILL.md")


# ---------- 2d: unmanaged legs, MD5 parity at directory granularity ----------

def test_2d_unmanaged_twin_with_parity_passes_and_is_listed(tmp_path):
    leg = _legs(_tree(tmp_path))["2d"]
    assert leg.state == cc.PASS
    assert leg.detail == "1 unmanaged multi-plugin skill(s): twin"


def test_2d_divergent_skill_file_between_legs_fails(tmp_path):
    root = _tree(tmp_path)
    _write(root, "plugins/beta/skills/twin/SKILL.md", SKILL.format(name="twin") + "hand edit\n")
    _assert_red(root, "2d", "twin/SKILL.md: divergent MD5 across plugins/alpha, plugins/beta, skills")


def test_2d_divergent_asset_between_legs_fails(tmp_path):
    """The SKILL.md copies stay identical — only the file next to them drifts."""
    root = _tree(tmp_path)
    _write(root, "plugins/beta/skills/twin/extra.md", "edited asset\n")
    legs = _assert_red(root, "2d", "twin/extra.md: divergent MD5")
    assert not any("SKILL.md" in finding for finding in legs["2d"].findings)


def test_2d_asset_missing_in_one_party_fails(tmp_path):
    root = _tree(tmp_path)
    (root / "skills" / "twin" / "extra.md").unlink()
    _assert_red(root, "2d", "twin/extra.md: missing in skills")


def test_2d_twin_without_hub_copy_fails(tmp_path):
    root = _tree(tmp_path)
    (root / "skills" / "twin" / "SKILL.md").unlink()
    (root / "skills" / "twin" / "extra.md").unlink()
    legs = _assert_red(root, "2d", "twin: no hub copy skills/twin/SKILL.md")
    assert len(legs["2d"].findings) == 1  # the legs themselves still agree


# ---------- 2e: docs registry <-> catalog ----------

def test_2e_plugin_leg_without_registry_row_fails(tmp_path):
    root = _tree(tmp_path)
    _registry(root, ["shared-one"], [("lonely", "alpha"), ("twin", "alpha")])
    _assert_red(root, "2e", "plugin leg without registry row: plugins/beta/skills/twin")
    assert cc.main(["--root", str(root)]) == cc.EXIT_FAIL


def test_2e_registry_row_without_leg_fails(tmp_path):
    root = _tree(tmp_path)
    _registry(root, ["shared-one"], [*HEALTHY_LOCAL_ROWS, ("ghost", "alpha")])
    _assert_red(root, "2e", "registry plugin-local row without leg: plugins/alpha/skills/ghost")


def test_2e_canonical_rows_fail_both_ways(tmp_path):
    root = _tree(tmp_path)
    _registry(root, ["shared-one", "ghost"], HEALTHY_LOCAL_ROWS)
    _assert_red(root, "2e", "registry canonical row without canonical file: ghost")
    _registry(root, [], HEALTHY_LOCAL_ROWS)
    _assert_red(root, "2e", "canonical file without registry row: shared-one")


def test_2e_missing_registry_and_missing_section_fail_closed(tmp_path):
    root = _tree(tmp_path)
    (root / "docs" / "en" / "registry" / "skills.md").unlink()
    _assert_red(root, "2e", "registry missing: docs/en/registry/skills.md")
    _write(root, "docs/en/registry/skills.md", REGISTRY_HEAD + "| shared-one | desc | 2 |\n")
    legs = _assert_red(root, "2e", "registry section not found")
    assert len(legs["2e"].findings) == 1


# ---------- 2s: shipped surfaces ----------

@pytest.mark.parametrize("surface", cc.SURFACES)
def test_2s_internal_draft_pointer_fails_on_every_surface(tmp_path, surface):
    root = _tree(tmp_path)
    _write(root, f"{surface}/probe.md", "# Probe\n\nSee `drafts/notes/plan.md` for details.\n")
    _assert_red(root, "2s", f"{surface}/probe.md:3: internal draft pointer `drafts/notes/plan.md`")
    assert cc.main(["--root", str(root)]) == cc.EXIT_FAIL


def test_2s_draft_pointer_is_case_insensitive_and_covers_the_bare_directory(tmp_path):
    root = _tree(tmp_path)
    _write(root, "agents/probe.agent.md", "see DRAFTS/secrets.md\nkeep notes in drafts/\n")
    legs = _assert_red(root, "2s", "agents/probe.agent.md:1: internal draft pointer `DRAFTS/secrets.md`")
    assert "agents/probe.agent.md:2: internal draft pointer `drafts/`" in legs["2s"].findings


def test_2s_scratch_pointer_fails(tmp_path):
    root = _tree(tmp_path)
    _write(root, "plugins/alpha/README.md", "Raw output lands in `scratch/run-42/` (never shipped).\n")
    _assert_red(root, "2s", "plugins/alpha/README.md:1: scratch pointer `scratch/run-42/`")


def _desk_paths() -> list[str]:
    """Synthetic machine paths, assembled at runtime: no literal desk path
    stays in the source (the public-readiness gate scans the tests too)."""
    home = "/" + "home"
    return [
        f"{home}/alice/work",
        "/var" + f"{home}/alice/gcw",
        "/" + "Users" + "/alice/gcw",
        "C:" + "\\Users" + "\\alice" + "\\gcw",
    ]


@pytest.mark.parametrize("path", _desk_paths(), ids=["home", "var-home", "users", "windows"])
def test_2s_machine_path_fails(tmp_path, path):
    root = _tree(tmp_path)
    _write(root, "instructions/probe.instructions.md", f"---\napplyTo: '**'\n---\nClone lives at {path}.\n")
    _assert_red(root, "2s", "instructions/probe.instructions.md:4: machine path pointer")


def test_2s_trust_class_globs_and_generic_paths_pass(tmp_path):
    root = _tree(tmp_path)
    _write(
        root, ".github/instructions/probe.instructions.md",
        "---\napplyTo: '**'\n---\n"
        "| W-1 | `drafts/**`, `scratch/**` | owner notes and drafts, glob `drafts/*` |\n"
        "State lives in `~/.gcw/tasks`; the placeholder `/home/<user-home>/x` names no desk.\n",
    )
    assert _legs(root)["2s"].state == cc.PASS


def test_2s_binary_asset_is_skipped(tmp_path):
    root = _tree(tmp_path)
    asset = root / "plugins" / "alpha" / "skills" / "lonely" / "blob.bin"
    asset.write_bytes(b"\0\0\0see drafts/notes/plan.md\0")
    assert _legs(root)["2s"].state == cc.PASS


def test_2s_counts_the_scanned_text_files(tmp_path):
    leg = _legs(_tree(tmp_path))["2s"]
    assert leg.state == cc.PASS
    assert leg.detail == f"{HEALTHY_TEXT_FILES} text file(s) under {', '.join(cc.SURFACES)}"


# ---------- 2t: plugin manifests <-> plugin-local skill legs, both ways ----------

def test_2t_leg_without_declaration_fails(tmp_path):
    """A copy that lost its declaration (II.4 verdict: fail with the path)."""
    root = _tree(tmp_path)
    _manifest(root, "alpha", ["shared-one", "twin"])  # `lonely` left undeclared
    legs = _assert_red(root, "2t", "plugin skill leg without declaration: plugins/alpha/skills/lonely")
    assert legs["2t"].detail == "2 plugin manifest(s), 4 declared skill(s)"


def test_2t_declaration_without_leg_fails(tmp_path):
    root = _tree(tmp_path)
    _manifest(root, "beta", [*BETA_SKILLS, "ghost"])
    legs = _assert_red(root, "2t", "declaration without plugin skill leg: plugins/beta/skills/ghost")
    assert len(legs["2t"].findings) == 1


def test_2t_plugin_directory_without_manifest_fails(tmp_path):
    root = _tree(tmp_path)
    (root / "plugins" / "alpha" / "plugin.json").unlink()
    legs = _assert_red(root, "2t", "plugins/alpha: plugin directory without plugin.json")
    # its legs now hang without declarations too
    assert any("plugin skill leg without declaration: plugins/alpha/skills/lonely" in f for f in legs["2t"].findings)


def test_2t_unreadable_manifest_fails(tmp_path):
    root = _tree(tmp_path)
    (root / "plugins" / "alpha" / "plugin.json").write_text("{broken", encoding="utf-8")
    _assert_red(root, "2t", "plugins/alpha: unreadable manifest")


def test_2t_malformed_skills_field_fails(tmp_path):
    root = _tree(tmp_path)
    _write(root, "plugins/alpha/plugin.json", json.dumps({"name": "alpha", "skills": "not-a-list"}, indent=2))
    _assert_red(root, "2t", "plugins/alpha: malformed `skills`")


def test_2t_red_verdict_names_the_leg(tmp_path, capsys):
    """Breaking both directions at once leaves only 2t red."""
    root = _tree(tmp_path)
    _manifest(root, "alpha", ["shared-one"])          # twin+lonely legs undeclared
    _manifest(root, "beta", [*BETA_SKILLS, "ghost"])  # declaration without a leg
    assert cc.main(["--root", str(root)]) == cc.EXIT_FAIL
    assert "VERDICT: FAIL - 1 leg(s) red: 2t" in capsys.readouterr().out


# ---------- one definition of the pointer patterns ----------

def test_pointer_patterns_are_the_portability_policy_module_definitions():
    """ADR-0039 precedent kept single-source: the VS Code plugin validator
    and this gate must not drift apart."""
    from installer import vscode_plugin_build as policy

    assert cc.DRAFTS_PATH_RE is policy.DRAFTS_PATH_RE
    assert cc.HOME_PATH_RE is policy.HOME_PATH_RE
    assert cc.SCRATCH_PATH_RE.pattern == policy.DRAFTS_PATH_RE.pattern.replace("drafts/", "scratch/")
    assert cc.SCRATCH_PATH_RE.flags == policy.DRAFTS_PATH_RE.flags


# ---------- exit contract ----------

def test_exit_2_on_a_tree_without_catalog_roots(tmp_path, capsys):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert cc.main(["--root", str(empty)]) == cc.EXIT_USAGE
    assert "cannot run - not a GCW checkout" in capsys.readouterr().err


def test_exit_2_when_the_sync_map_cannot_be_loaded(tmp_path, capsys):
    root = _tree(tmp_path)
    (root / "scripts" / "sync_shared_skills.py").unlink()
    assert cc.main(["--root", str(root)]) == cc.EXIT_USAGE
    assert "sync map cannot be loaded" in capsys.readouterr().err
    _write(root, "scripts/sync_shared_skills.py", "NOT_A_MAP = {}\n")
    assert cc.main(["--root", str(root)]) == cc.EXIT_USAGE


def test_exit_2_on_an_unknown_argument(tmp_path):
    with pytest.raises(SystemExit) as stop:
        cc.main(["--root", str(_tree(tmp_path)), "--nonsense"])
    assert stop.value.code == 2


def test_exit_1_names_every_red_leg(tmp_path, capsys):
    root = _tree(tmp_path)
    _write(root, "skills-canonical/orphan.SKILL.md", SKILL.format(name="orphan"))  # 2c, and 2e lags
    _write(root, "plugins/beta/skills/twin/extra.md", "edited asset\n")            # 2d
    _write(root, "agents/probe.agent.md", "see drafts/notes/plan.md\n")            # 2s
    assert cc.main(["--root", str(root)]) == cc.EXIT_FAIL
    assert "VERDICT: FAIL - 4 leg(s) red: 2c, 2d, 2e, 2s" in capsys.readouterr().out


def test_default_root_is_the_repository_of_the_script():
    assert cc.REPO == Path(__file__).resolve().parents[1]

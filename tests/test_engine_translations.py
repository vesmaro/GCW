"""Ф4-S1 (issue #113): the engine's own translations — parity and gates.

The release payload ships ``installer/`` and the canonical sections only
(scripts/release/release-content.txt); the legacy installer modules are
NOT in the composition, so the profiles' translations were PORTED into
``installer.translations`` / ``installer.pi_bridge`` (verbatim copies —
the logic is inherited, never re-derived). While the legacy modules
still exist in the dev tree (their deletion is S4), this file pins:

- PARITY: every ported symbol produces byte-identical output to its
  legacy original over the real repo corpus (agents, prompts, canon,
  catalog parsers) — the dual-run gate proves the deployed trees, this
  file proves the functions;
- THE HARD GATE: installer/** carries zero module-level imports of
  scripts/ or integrations/ — the defect that made a release payload
  die with ModuleNotFoundError on ``import installer.profiles.copilot``;
- THE NO-OP DOCTRINE (MUST-4 flake): a run that changes nothing leaves
  the lock and the ownership registry byte-identical — no timestamp
  churn that diverges across a second boundary;
- THE SHIM: installer/profiles/_legacy.py resolves the historical names
  to the ported modules (compat surface until S4).
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))                      # legacy mc
sys.path.insert(0, str(ROOT / "integrations" / "zcode"))       # legacy zc

import manage_customizations as mc_legacy  # noqa: E402
import install_zcode as zc_legacy  # noqa: E402

from installer import pi_bridge, translations  # noqa: E402


def _load_hyphenated(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def bb_legacy():
    return _load_hyphenated(ROOT / "integrations" / "pi" / "build-bridge.py", "t_bb_legacy")


@pytest.fixture(scope="module")
def canon_core_legacy():
    sys.path.insert(0, str(ROOT / "integrations" / "pi"))
    import canon_core  # noqa: F401  (imports install_zcode as zcore)

    return canon_core


def _repo_agents() -> list[Path]:
    return sorted((ROOT / "plugins").glob("*/agents/*.agent.md"))


def _repo_prompts() -> list[Path]:
    return sorted((ROOT / "plugins").glob("*/prompts/*.prompt.md"))


@pytest.fixture(autouse=True)
def _aligned_roots(monkeypatch):
    """Point BOTH the legacy modules and the ports at the same root, with
    the canonical override and env cleared — so parity compares logic,
    never divergent module state."""
    for mod in (mc_legacy, zc_legacy, translations):
        monkeypatch.setattr(mod, "REPO_ROOT", ROOT, raising=False)
        monkeypatch.setattr(mod, "INSTRUCTIONS_SRC", ROOT / ".github" / "instructions", raising=False)
        monkeypatch.setattr(mod, "_DEFAULT_REPO_DISPLAY", str(ROOT), raising=False)
        monkeypatch.setattr(mod, "_REPO_CANONICAL_OVERRIDE", None, raising=False)
        if hasattr(mod, "PLUGINS_DIR"):
            monkeypatch.setattr(mod, "PLUGINS_DIR", ROOT / "plugins", raising=False)
        if hasattr(mod, "MODELS_YAML"):
            monkeypatch.setattr(mod, "MODELS_YAML", ROOT / "models.yaml", raising=False)
        if hasattr(mod, "TOOL_PROFILES_YAML"):
            monkeypatch.setattr(mod, "TOOL_PROFILES_YAML", ROOT / "tool-profiles.yaml", raising=False)
    monkeypatch.delenv("GCW_REPO_CANONICAL", raising=False)
    yield


# ===========================================================================
# PARITY: copilot-side (manage_customizations.py)
# ===========================================================================


def test_parity_resolve_agent_text_over_every_repo_agent():
    texts = [p.read_text(encoding="utf-8") for p in _repo_agents()]
    assert len(texts) >= 40, "the repo agent corpus vanished — parity is vacuous"
    for p, text in zip(_repo_agents(), texts):
        assert mc_legacy._resolve_agent_text(text) == translations.resolve_agent_text(text), (
            f"resolve_agent_text drifted for {p.name} (#113 port must be verbatim)"
        )


def test_parity_yaml_catalog_parsers_on_real_data():
    models_text = (ROOT / "models.yaml").read_text(encoding="utf-8")
    profiles_text = (ROOT / "tool-profiles.yaml").read_text(encoding="utf-8")
    # The port must parse EXACTLY like the legacy fallback (the PyYAML
    # availability split is inherited behavior; its own equivalence
    # contract is covered by the tool-profiles wave tests).
    assert translations._parse_models_yaml_minimal(models_text) == mc_legacy._parse_models_yaml_minimal(models_text)
    assert translations._parse_tool_profiles_minimal(profiles_text) == mc_legacy._parse_tool_profiles_minimal(profiles_text)
    # the resolver's data source agrees through both loading paths
    assert translations._load_tool_profiles() == mc_legacy._load_tool_profiles()
    assert translations._load_models_yaml() == mc_legacy._load_models_yaml()


def test_parity_iter_plugin_agent_files_and_name_registry():
    assert sorted(map(str, mc_legacy._iter_plugin_agent_files())) == sorted(
        map(str, translations.iter_plugin_agent_files())
    )
    assert zc_legacy.build_name_registry() == translations.build_name_registry()


# ===========================================================================
# PARITY: zcode-side (install_zcode.py)
# ===========================================================================


def test_parity_convert_agent_over_every_repo_agent(tmp_path):
    instr = tmp_path / "instr"
    reg_legacy = zc_legacy.build_name_registry()
    reg_port = translations.build_name_registry()
    assert reg_legacy == reg_port
    for src in _repo_agents():
        assert zc_legacy.convert_agent(src, instr, reg_legacy) == translations.convert_agent(
            src, instr, reg_port
        ), f"convert_agent drifted for {src.name}"


def test_parity_convert_prompt_over_every_repo_prompt():
    prompts = _repo_prompts()
    assert len(prompts) >= 5, "the repo prompt corpus vanished — parity is vacuous"
    for src in prompts:
        assert zc_legacy.convert_prompt(src) == translations.convert_prompt(src), (
            f"convert_prompt drifted for {src.name}"
        )


def test_parity_canon_digest_and_agents_block(tmp_path):
    assert zc_legacy.canon_digest() == translations.canon_digest()
    zhome = tmp_path / "zc-home"
    zhome.mkdir()
    assert zc_legacy.render_agents_md(zhome) == translations.render_agents_md(zhome)


def test_parity_constants_and_repo_display(monkeypatch, tmp_path):
    assert zc_legacy.MARKER_BEGIN == translations.MARKER_BEGIN
    assert zc_legacy.MARKER_END == translations.MARKER_END
    assert zc_legacy.HANDOFF_SKILLS == translations.HANDOFF_SKILLS
    assert zc_legacy.CANON_INDEX == translations.CANON_INDEX
    assert zc_legacy.COPILOT_TO_ZCODE_TOOLS == translations.COPILOT_TO_ZCODE_TOOLS
    assert zc_legacy.CANON_REGISTRY_REL == translations.CANON_REGISTRY_REL
    assert zc_legacy.repo_display() == translations.repo_display() == str(ROOT)
    # the override path (make's /run/host normalization, issue #96)
    for mod in (zc_legacy, translations):
        monkeypatch.setattr(mod, "_REPO_CANONICAL_OVERRIDE", "/run/host/x/repo", raising=False)
    assert zc_legacy.repo_display() == translations.repo_display() == "/x/repo"
    # provenance tolerance agrees
    assert zc_legacy.provenance_matches("/x/repo", "/run/host/x/repo")
    assert translations.provenance_matches("/x/repo", "/run/host/x/repo")


def test_patch_sources_repoints_and_restores():
    saved = translations.REPO_ROOT
    other = Path("/nonexistent/gcw-source-tree")
    with translations.patch_sources(other, "/canonical/x"):
        assert translations.REPO_ROOT == other
        assert translations.INSTRUCTIONS_SRC == other / ".github" / "instructions"
        assert translations.repo_display() == "/canonical/x"
        assert translations._MODELS_CACHE is None and translations._TOOL_PROFILES_CACHE is None
    assert translations.REPO_ROOT == saved
    assert translations.repo_display() == str(ROOT)
    # the restore survives an exception inside the patch window
    with pytest.raises(RuntimeError):
        with translations.patch_sources(other, None):
            raise RuntimeError("boom")
    assert translations.REPO_ROOT == saved


# ===========================================================================
# PARITY: pi-side (build-bridge.py + canon_core.py)
# ===========================================================================


def test_parity_pi_tables_and_functions(bb_legacy):
    assert bb_legacy.PROFILE_TO_TOOLS == pi_bridge.PROFILE_TO_TOOLS
    assert bb_legacy.FALLBACK_TOOLS == pi_bridge.FALLBACK_TOOLS
    assert bb_legacy.EXTENSION_TOOLS == pi_bridge.EXTENSION_TOOLS
    assert bb_legacy.TIER_TO_THINKING == pi_bridge.TIER_TO_THINKING
    assert bb_legacy.SESSION_SKILLS == pi_bridge.SESSION_SKILLS
    assert bb_legacy.FEEDBACK_SKILLS == pi_bridge.FEEDBACK_SKILLS
    assert bb_legacy.SKILL_EXTRA_CONSUMERS == pi_bridge.SKILL_EXTRA_CONSUMERS
    assert bb_legacy._UNSAFE_LEAD == pi_bridge._UNSAFE_LEAD
    samples = [
        "GCW: Tech Lead", "plain", "x: y #z", "  pad  ", "-dash",
        "read, grep, find, ls, bash, contact_supervisor",
        "---\nname: \"GCW: X\"\ntools: [read]\n---\nbody @GCW: GCW: X",
    ]
    for fn_name in ("slugify", "yaml_scalar", "parse_fm", "apply_extension_tools"):
        legacy_fn, port_fn = getattr(bb_legacy, fn_name), getattr(pi_bridge, fn_name)
        for s in samples:
            assert legacy_fn(s) == port_fn(s), f"{fn_name} drifted on {s!r}"
    # _rewrite_atgcw carries its own registry arguments (issue #69 shape)
    n2s, s2s = {"GCW: Tech Lead": "gcw-tech-lead", "Tech Lead": "gcw-tech-lead"}, {"Tech Lead": "gcw-tech-lead"}
    for body in ("Route to @GCW: Tech Lead now", "no refs here", "@GCW: Tech Lead and @GCW: Tech Lead"):
        assert bb_legacy._rewrite_atgcw(body, n2s, s2s) == pi_bridge._rewrite_atgcw(body, n2s, s2s)


def test_parity_pi_canon_block(canon_core_legacy):
    assert canon_core_legacy.render_block() == pi_bridge.render_pi_canon_block()


def test_bridge_render_oracle_is_the_legacy_builder(tmp_path):
    """The oracle still runs the LEGACY bridge main() over the tree (the
    independent second implementation) and fails closed without it."""
    rendered = pi_bridge.bridge_render(ROOT)
    assert rendered and any(kind == "agent" for kind, _n, _r in rendered)
    with pytest.raises(Exception) as e:
        pi_bridge.bridge_render(tmp_path)
    assert "builder not found" in str(e.value)


# ===========================================================================
# THE HARD GATE: zero scripts/integrations module imports in installer/**
# ===========================================================================


def test_installer_package_has_no_scripts_or_integrations_imports():
    """issue #113, pinned structurally (AST-level, docstring-proof): no
    installer/** module may import ``manage_customizations``,
    ``install_zcode``, ``canon_core``, touch ``sys.path`` or reach through
    installer.profiles._legacy — the release payload ships none of the
    legacy paths, and the shim resolves to the ports anyway."""
    import ast

    legacy_roots = {"manage_customizations", "install_zcode", "canon_core"}
    offenders: list[str] = []

    def _visit(node, py: Path) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in legacy_roots:
                    offenders.append(f"{py.name}:{node.lineno}: import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod.split(".")[0] in legacy_roots:
                offenders.append(f"{py.name}:{node.lineno}: from {mod}")
            if mod.startswith("installer.profiles._legacy"):
                offenders.append(
                    f"{py.name}:{node.lineno}: profiles._legacy import (use the ports)"
                )
        elif (
            isinstance(node, ast.Attribute)
            and node.attr == "path"
            and isinstance(node.value, ast.Name)
            and node.value.id == "sys"
        ):
            offenders.append(f"{py.name}:{node.lineno}: sys.path manipulation")

    for py in sorted((ROOT / "installer").rglob("*.py")):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            _visit(node, py)
    assert offenders == [], (
        "installer/** must not import the legacy paths (they are not in the "
        "release payload, #113):\n" + "\n".join(offenders)
    )


def test_import_profiles_from_a_payload_like_tree(tmp_path):
    """End-to-end proof at the import level: a directory carrying ONLY the
    engine package + the data files (the payload shape) imports every
    profile and renders the canon block with scripts//integrations/ absent."""
    tree = tmp_path / "payload"
    (tree / "installer").mkdir(parents=True)
    import shutil

    for item in (ROOT / "installer").iterdir():
        if item.is_dir():
            shutil.copytree(item, tree / "installer" / item.name)
        elif item.suffix == ".py":
            (tree / "installer" / item.name).write_bytes(item.read_bytes())
    for rel in ("models.yaml", "tool-profiles.yaml", "canon/registry.md", "canon/manifest.json"):
        src = ROOT / rel
        dst = tree / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(src.read_bytes())
    code = (
        "import installer.profiles as p\n"
        "from installer.pi_bridge import render_pi_canon_block\n"
        "from installer.translations import canon_digest, resolve_agent_text\n"
        "assert sorted(p.PROFILES) == ['copilot', 'pi', 'zcode']\n"
        "assert 'CR-' in canon_digest()\n"
        "assert 'gcw:begin' in render_pi_canon_block()\n"
        "print('PAYLOAD-IMPORT-OK')\n"
    )
    # -B -E -s, NOT -I: -I implies -P (no cwd on sys.path) and -c must
    # resolve the package from the payload-like tree (the payload_engine_check
    # interpreter discipline).
    proc = subprocess.run(
        [sys.executable, "-B", "-E", "-s", "-c", code],
        cwd=str(tree), capture_output=True, text=True, timeout=120,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)},
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "PAYLOAD-IMPORT-OK" in proc.stdout


# ===========================================================================
# THE SHIM: _legacy.py resolves the historical names to the ports
# ===========================================================================


def test_legacy_facade_binds_the_ported_modules():
    from installer.profiles import _legacy

    assert _legacy.zc is translations
    assert _legacy.mc is translations
    assert _legacy.bb is pi_bridge
    assert _legacy.bridge_render is pi_bridge.bridge_render
    assert _legacy.patch_sources is translations.patch_sources
    assert _legacy.zc.MARKER_BEGIN == zc_legacy.MARKER_BEGIN


# ===========================================================================
# THE NO-OP DOCTRINE (MUST-4 flake): a no-change run touches no state bytes
# ===========================================================================

TESTS = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("hub_f2_support", TESTS / "fixtures" / "hub_f2" / "support.py")
support = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(support)


def _state_bytes(tmp_path: Path, profile: str) -> dict[str, bytes]:
    state = tmp_path / "state"
    return {
        "lock": (state / profile / "gcw.lock").read_bytes(),
        "ownership": (state / "ownership.json").read_bytes(),
    }


@pytest.mark.parametrize("profile", ("zcode", "copilot", "pi"))
def test_no_change_reinstall_leaves_state_bytes_untouched(tmp_path, profile):
    from installer.plan import Seed

    src = support.make_source(tmp_path, history=False)
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    engine = support.make_engine(profile, src, state)
    engine.install(Seed.all())
    before = _state_bytes(tmp_path, profile)
    time.sleep(1.1)  # cross a timestamp-granularity boundary deterministically
    outcome = engine.install(Seed.all())
    assert outcome.skipped_no_churn, "the second install must be pure no-churn"
    assert _state_bytes(tmp_path, profile) == before, (
        "a no-change reinstall must not rewrite the lock or the registry "
        "(MUST-4: fresh timestamps diverge across a second boundary)"
    )


@pytest.mark.parametrize("profile", ("zcode", "copilot", "pi"))
def test_no_change_update_leaves_state_bytes_untouched(tmp_path, profile):
    from installer.maintenance import update
    from installer.plan import Seed

    src = support.make_source(tmp_path, history=True)
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    engine = support.make_engine(profile, src, state)
    engine.install(Seed.all())
    support.mutate_v2(src)
    report = update(engine)
    assert report.changed, "the mutating update must change something"
    before = _state_bytes(tmp_path, profile)
    time.sleep(1.1)
    report2 = update(engine, verbose=True)
    assert any("no changes" in line for line in report2.render())
    assert _state_bytes(tmp_path, profile) == before, (
        "a no-change update must leave the lock and registry bytes identical"
    )


# ===========================================================================
# Ownership stamps: refresh() preserves, adopt() re-stamps
# ===========================================================================


def test_ownership_refresh_preserves_stamp_and_updates_provenance(tmp_path):
    from installer.ownership import Ownership

    reg_path = tmp_path / "ownership.json"
    own = Ownership.load(reg_path)
    own.adopt(
        tmp_path / "x", profile="zcode", surface="mirror", kind="skill",
        comp_id="alpha", digest="sha256:a", installed_via="all",
    )
    stamp_first = own.records[str((tmp_path / "x").resolve())].installed_at
    time.sleep(1.1)
    own.refresh(
        tmp_path / "x", profile="zcode", surface="mirror", kind="skill",
        comp_id="alpha", digest="sha256:a", installed_via="plugin:p",
    )
    rec = own.records[str((tmp_path / "x").resolve())]
    assert rec.installed_at == stamp_first, "refresh must preserve the stamp"
    assert rec.installed_via == "plugin:p"
    own.refresh(
        tmp_path / "x", profile="zcode", surface="mirror", kind="skill",
        comp_id="alpha", digest="sha256:CHANGED", installed_via="manual",
    )
    assert own.records[str((tmp_path / "x").resolve())].installed_at != stamp_first, (
        "a content change must re-stamp (refresh falls through to adopt)"
    )


def test_ownership_save_is_a_noop_on_identical_bytes(tmp_path):
    from installer.ownership import Ownership

    reg_path = tmp_path / "ownership.json"
    own = Ownership.load(reg_path)
    own.adopt(
        tmp_path / "x", profile="pi", surface="pi-native", kind="skill",
        comp_id="alpha", digest="sha256:a", installed_via="all",
    )
    own.save()
    first = reg_path.read_bytes()
    mtime = reg_path.stat().st_mtime_ns
    time.sleep(1.1)
    own2 = Ownership.load(reg_path)
    own2.save()  # identical content: the byte-compare must skip the write
    assert reg_path.read_bytes() == first
    assert reg_path.stat().st_mtime_ns == mtime, "identical save must not rewrite the file"
    # a clobbered file is rebuilt from the in-memory state on the next save
    own.save()
    assert json.loads(reg_path.read_text(encoding="utf-8"))["records"], (
        "merge-at-save must persist the in-memory record"
    )

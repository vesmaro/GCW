"""Tests for model-tier resolution and bundle install/uninstall semantics."""
from __future__ import annotations

import json
from pathlib import Path

import pytest


MODELS_YAML_FIXTURE = """\
version: 1
tiers:
  flagship:
    primary: "Claude Opus 4.7 (copilot)"
    fallback:
      - "GPT-5 (copilot)"
      - "Claude Sonnet 4.6 (copilot)"
  strong:
    primary: "Claude Sonnet 4.6 (copilot)"
    fallback:
      - "GPT-5 (copilot)"
  fast:
    primary: "Claude Haiku 4.5 (copilot)"
    fallback:
      - "GPT-5 mini (copilot)"
  cheap:
    primary: "GPT-5 mini (copilot)"
    fallback:
      - "Claude Haiku 4.5 (copilot)"
"""


def _agent_text(extra: str = "") -> str:
    lines = ["---", "name: demo-agent", "description: test"]
    if extra:
        lines.append(extra.rstrip())
    lines += ["---", "", "Body"]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# models.yaml parser
# ---------------------------------------------------------------------------

def test_models_yaml_minimal_parser_matches_pyyaml_if_available(module, tmp_path):
    src = tmp_path / "models.yaml"
    src.write_text(MODELS_YAML_FIXTURE, encoding="utf-8")
    parsed_minimal = module._parse_models_yaml_minimal(MODELS_YAML_FIXTURE)
    assert set(parsed_minimal["tiers"]) == {"flagship", "strong", "fast", "cheap"}
    assert parsed_minimal["tiers"]["flagship"]["primary"] == "Claude Opus 4.7 (copilot)"
    assert parsed_minimal["tiers"]["flagship"]["fallback"] == [
        "GPT-5 (copilot)",
        "Claude Sonnet 4.6 (copilot)",
    ]
    assert parsed_minimal["tiers"]["cheap"]["fallback"] == ["Claude Haiku 4.5 (copilot)"]


@pytest.fixture
def models_yaml(tmp_path, monkeypatch, module):
    src = tmp_path / "models.yaml"
    src.write_text(MODELS_YAML_FIXTURE, encoding="utf-8")
    monkeypatch.setattr(module, "MODELS_YAML", src)
    monkeypatch.setattr(module, "_MODELS_CACHE", None)
    return src


# ---------------------------------------------------------------------------
# tier resolver
# ---------------------------------------------------------------------------

def test_tier_resolver_injects_primary_as_scalar(module, models_yaml):
    """model_tier → model: <primary> (scalar string, NOT an array).

    VS Code rejects `model: [...]` arrays ("Expected string, received array")
    but accepts a scalar string. We inject the tier's primary model as a
    scalar so the chat picker auto-selects the right model.
    """
    text = _agent_text("model_tier: strong")
    resolved = module._resolve_model_tier_in_text(text)
    assert "model_tier:" not in resolved
    # Primary injected as scalar, NOT as a YAML flow sequence.
    assert "model: Claude Sonnet 4.6 (copilot)" in resolved
    assert "model: [" not in resolved


def test_tier_resolver_preserves_explicit_model_inline(module, models_yaml):
    """If user explicitly pins `model:`, leave it untouched (escape hatch)."""
    text = _agent_text("model_tier: strong\nmodel: ['Custom (copilot)']")
    resolved = module._resolve_model_tier_in_text(text)
    assert "model: ['Custom (copilot)']" in resolved


def test_tier_resolver_preserves_explicit_model_scalar(module, models_yaml):
    """Explicit scalar `model:` is also an escape hatch."""
    text = _agent_text("model: Claude Sonnet 4.6 (copilot)")
    resolved = module._resolve_model_tier_in_text(text)
    assert "model: Claude Sonnet 4.6" in resolved


def test_tier_resolver_no_tier_no_change(module, models_yaml):
    text = _agent_text()
    assert module._resolve_model_tier_in_text(text) == text


def test_tier_resolver_unknown_tier_strips_anyway(module, models_yaml):
    """Unknown tier (no primary in catalog) — strip the field, inject nothing."""
    text = _agent_text("model_tier: nonexistent")
    resolved = module._resolve_model_tier_in_text(text)
    assert "model_tier:" not in resolved
    assert "model:" not in resolved


def test_copy_agent_injects_primary_scalar(module, models_yaml, temp_repo, tmp_path):
    src_file = temp_repo["agents"] / "tiered.agent.md"
    src_file.write_text(_agent_text("model_tier: fast"), encoding="utf-8")

    target = tmp_path / "out" / "agents"
    dst = module.copy_agent("tiered", target, source=src_file)
    written = dst.read_text(encoding="utf-8")
    assert "model_tier:" not in written
    # Primary injected as scalar string.
    assert "model: Claude Haiku 4.5 (copilot)" in written
    # NOT an array — VS Code would reject it.
    assert "model: [" not in written
    # Source untouched.
    assert "model_tier: fast" in src_file.read_text(encoding="utf-8")


def test_copy_agent_without_tier_unchanged(module, models_yaml, temp_repo, tmp_path):
    src_file = temp_repo["agents"] / "plain.agent.md"
    original = _agent_text()
    src_file.write_text(original, encoding="utf-8")

    target = tmp_path / "out" / "agents"
    dst = module.copy_agent("plain", target, source=src_file)
    assert dst.read_text(encoding="utf-8") == original


# ---------------------------------------------------------------------------
# bundle install / uninstall
# ---------------------------------------------------------------------------

def _make_simple_plugin(plugins_dir: Path, name: str) -> Path:
    pdir = plugins_dir / name
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "plugin.json").write_text(
        json.dumps({
            "name": name,
            "description": f"test plugin {name}",
            "version": "0.1.0",
            "skills": [],
            "agents": [],
        }),
        encoding="utf-8",
    )
    return pdir


def _make_bundle(plugins_dir: Path, name: str, includes: list[str]) -> Path:
    pdir = plugins_dir / name
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "plugin.json").write_text(
        json.dumps({
            "name": name,
            "description": f"bundle {name}",
            "version": "0.1.0",
            "type": "bundle",
            "includes": includes,
        }),
        encoding="utf-8",
    )
    return pdir


def test_install_bundle_records_ownership_for_includes(module, temp_repo, tmp_path):
    _make_simple_plugin(temp_repo["plugins"], "alpha")
    _make_simple_plugin(temp_repo["plugins"], "beta")
    _make_bundle(temp_repo["plugins"], "my-bundle", ["alpha", "beta"])

    pb = tmp_path / "home" / ".copilot"
    ts = pb / "skills"
    ta = pb / "agents"

    module.install_plugin("my-bundle", ts, ta, pb, overwrite=True)

    alpha_meta = json.loads((pb / "installed-plugins" / "_local" / "alpha" / "_meta.json").read_text())
    beta_meta = json.loads((pb / "installed-plugins" / "_local" / "beta" / "_meta.json").read_text())
    bundle_meta = json.loads((pb / "installed-plugins" / "_local" / "my-bundle" / "_meta.json").read_text())

    assert alpha_meta["installed_via"] == "bundle:my-bundle"
    assert beta_meta["installed_via"] == "bundle:my-bundle"
    assert bundle_meta["installed_via"] == "manual"
    assert bundle_meta["type"] == "bundle"
    assert bundle_meta["includes"] == ["alpha", "beta"]


def test_install_single_skipped_if_owned_by_bundle(module, temp_repo, tmp_path, capsys):
    _make_simple_plugin(temp_repo["plugins"], "alpha")
    _make_bundle(temp_repo["plugins"], "my-bundle", ["alpha"])

    pb = tmp_path / "home" / ".copilot"
    ts = pb / "skills"
    ta = pb / "agents"

    module.install_plugin("my-bundle", ts, ta, pb, overwrite=True)
    capsys.readouterr()  # drain

    module.install_plugin("alpha", ts, ta, pb)
    out = capsys.readouterr().out
    assert "already provided by bundle" in out

    # Ownership unchanged.
    meta = json.loads((pb / "installed-plugins" / "_local" / "alpha" / "_meta.json").read_text())
    assert meta["installed_via"] == "bundle:my-bundle"


def test_install_single_overwrite_converts_ownership_to_manual(module, temp_repo, tmp_path):
    _make_simple_plugin(temp_repo["plugins"], "alpha")
    _make_bundle(temp_repo["plugins"], "my-bundle", ["alpha"])

    pb = tmp_path / "home" / ".copilot"
    ts = pb / "skills"
    ta = pb / "agents"

    module.install_plugin("my-bundle", ts, ta, pb, overwrite=True)
    module.install_plugin("alpha", ts, ta, pb, overwrite=True)

    meta = json.loads((pb / "installed-plugins" / "_local" / "alpha" / "_meta.json").read_text())
    assert meta["installed_via"] == "manual"


def test_bundle_install_preserves_pre_existing_manual(module, temp_repo, tmp_path, capsys):
    _make_simple_plugin(temp_repo["plugins"], "alpha")
    _make_bundle(temp_repo["plugins"], "my-bundle", ["alpha"])

    pb = tmp_path / "home" / ".copilot"
    ts = pb / "skills"
    ta = pb / "agents"

    module.install_plugin("alpha", ts, ta, pb)
    capsys.readouterr()
    module.install_plugin("my-bundle", ts, ta, pb)
    out = capsys.readouterr().out
    assert "already installed manually" in out

    meta = json.loads((pb / "installed-plugins" / "_local" / "alpha" / "_meta.json").read_text())
    assert meta["installed_via"] == "manual"


def test_uninstall_single_refused_when_bundle_owned(module, temp_repo, tmp_path, capsys):
    _make_simple_plugin(temp_repo["plugins"], "alpha")
    _make_bundle(temp_repo["plugins"], "my-bundle", ["alpha"])

    pb = tmp_path / "home" / ".copilot"
    ts = pb / "skills"
    ta = pb / "agents"

    module.install_plugin("my-bundle", ts, ta, pb, overwrite=True)
    capsys.readouterr()

    module.uninstall_plugin("alpha", ts, ta, pb)
    out = capsys.readouterr().out
    assert "Refused" in out
    # Meta untouched.
    assert (pb / "installed-plugins" / "_local" / "alpha" / "_meta.json").exists()


def test_uninstall_single_force_overrides_bundle_ownership(module, temp_repo, tmp_path):
    _make_simple_plugin(temp_repo["plugins"], "alpha")
    _make_bundle(temp_repo["plugins"], "my-bundle", ["alpha"])

    pb = tmp_path / "home" / ".copilot"
    ts = pb / "skills"
    ta = pb / "agents"

    module.install_plugin("my-bundle", ts, ta, pb, overwrite=True)
    module.uninstall_plugin("alpha", ts, ta, pb, force=True)

    assert not (pb / "installed-plugins" / "_local" / "alpha").exists()


def test_uninstall_bundle_removes_owned_includes(module, temp_repo, tmp_path):
    _make_simple_plugin(temp_repo["plugins"], "alpha")
    _make_simple_plugin(temp_repo["plugins"], "beta")
    _make_bundle(temp_repo["plugins"], "my-bundle", ["alpha", "beta"])

    pb = tmp_path / "home" / ".copilot"
    ts = pb / "skills"
    ta = pb / "agents"

    module.install_plugin("my-bundle", ts, ta, pb, overwrite=True)
    module.uninstall_plugin("my-bundle", ts, ta, pb)

    local = pb / "installed-plugins" / "_local"
    assert not (local / "alpha").exists()
    assert not (local / "beta").exists()
    assert not (local / "my-bundle").exists()


def test_uninstall_bundle_keeps_manual_includes(module, temp_repo, tmp_path, capsys):
    _make_simple_plugin(temp_repo["plugins"], "alpha")
    _make_simple_plugin(temp_repo["plugins"], "beta")
    _make_bundle(temp_repo["plugins"], "my-bundle", ["alpha", "beta"])

    pb = tmp_path / "home" / ".copilot"
    ts = pb / "skills"
    ta = pb / "agents"

    # alpha installed manually beforehand
    module.install_plugin("alpha", ts, ta, pb)
    module.install_plugin("my-bundle", ts, ta, pb)
    capsys.readouterr()

    module.uninstall_plugin("my-bundle", ts, ta, pb)
    out = capsys.readouterr().out
    assert "Keep: 'alpha'" in out

    local = pb / "installed-plugins" / "_local"
    # alpha kept (manual), beta removed (bundle-owned), bundle removed
    assert (local / "alpha").exists()
    assert not (local / "beta").exists()
    assert not (local / "my-bundle").exists()

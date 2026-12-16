"""Cache prune tests (sync S5): plan/apply, retain «активная + N-1», ownership guards.

Fixtures are temporary vendor-state roots (never the live environment);
``--apply`` is never run against the live environment by this suite. Every
ownership guard (scope, active-never-a-candidate, symlink FC-5, unparseable
names, foreign plugins, containment FC-8, engine-root-leak S3 §3.6), every
exit code (0/1/2/3), idempotency and the JSON output are pinned here.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from installer import cache_prune as cp
from installer import drift_board as db
from installer.profiles import zcode_plugin  # SY-10: the ONLY version bridge

ACTIVE = "0.52.0"


# ── fixtures ─────────────────────────────────────────────────────────────────


def make_cache_root(
    tmp_path: Path,
    *,
    active: str = ACTIVE,
    cache_versions: tuple[str, ...] = ("0.49.0", "0.51.0", ACTIVE),
    install_path_version: str | None = None,
    installed_raw: str | None = None,
    with_installed: bool = True,
    with_cache: bool = True,
    marker_size: int = 40,
    name: str = "plugins-state",
) -> Path:
    """A fake vendor plugin-state root: only the surfaces read_cache and the
    prune scope touch (installed_plugins.json + the gcw cache tree). A
    vesma record rides along to mirror the live layout — its versions must
    never influence the gcw prune."""
    root = tmp_path / name
    root.mkdir(parents=True, exist_ok=True)
    cache = root / "cache" / "agent-plugins" / "gcw"
    if with_cache:
        cache.mkdir(parents=True)
        for version in cache_versions:
            (cache / version).mkdir()
            (cache / version / "marker.txt").write_text("x" * marker_size, encoding="utf-8")
    if with_installed:
        if installed_raw is None:
            basename = install_path_version or active
            installed_raw = json.dumps(
                {
                    "plugins": [
                        {
                            "id": "gcw@agent-plugins",
                            "name": "gcw",
                            "marketplace": "agent-plugins",
                            "version": active,
                            "installPath": str(root / "cache/agent-plugins/gcw" / basename),
                        },
                        {
                            "id": "vesma@agent-plugins",
                            "name": "vesma",
                            "marketplace": "agent-plugins",
                            "version": "6.22.0",
                            "installPath": str(root / "cache/agent-plugins/vesma/6.22.0"),
                        },
                    ]
                }
            )
        (root / "installed_plugins.json").write_text(installed_raw, encoding="utf-8")
    return root


def add_foreign_plugins(root: Path) -> None:
    """Sibling plugins and a foreign marketplace tree — ownership tests
    assert these are NEVER touched, even with old versions inside."""
    for rel in (
        "cache/agent-plugins/vesma/6.18.0",
        "cache/agent-plugins/vesma/6.22.0",
        "cache/agent-plugins/bathys/0.14.3",
        "cache/agent-plugins/jira-tempo-mcp/0.8.3",
        "cache/agent-plugins/a2a-orchestrator/0.3.0",
        "cache/zcode-plugins-official/github/0.0.9",
    ):
        (root / rel).mkdir(parents=True, exist_ok=True)
        (root / rel / "payload.txt").write_text("foreign", encoding="utf-8")


def scope_dir(root: Path) -> Path:
    return root / "cache" / "agent-plugins" / "gcw"


# ── reuse pins (the wave pattern: mod._x is db._x) ──────────────────────────


def test_private_reuse_is_pinned():
    """The retain/active/version logic is the S3 board's and the SY-10
    bridge's — never duplicated (same-package private reuse)."""
    assert cp._hygiene_extras is db._hygiene_extras
    assert cp.read_cache is db.read_cache
    assert cp._load_strict is db._load_strict
    assert cp._version_key is zcode_plugin._version_key
    assert cp.normalize_version is zcode_plugin.normalize_version
    assert cp.PLUGIN_RECORD_ID == db.PLUGIN_RECORD_ID == "gcw@agent-plugins"


# ── plan / apply / idempotency / retain boundary ─────────────────────────────


def test_plan_lists_candidates_and_deletes_nothing(tmp_path, capsys):
    root = make_cache_root(tmp_path)
    rc = cp.main(["--state-root", str(root)])
    out = capsys.readouterr().out
    assert rc == cp.EXIT_CANDIDATES
    assert "0.49.0" in out and "--apply" in out
    # plan-only: every version directory still exists
    for version in ("0.49.0", "0.51.0", "0.52.0"):
        assert (scope_dir(root) / version).is_dir()
    assert "Оставляем: 0.51.0, 0.52.0" in out  # the rollback slot stays


def test_apply_removes_oldest_and_is_idempotent(tmp_path, capsys):
    root = make_cache_root(tmp_path)
    rc = cp.main(["--state-root", str(root), "--apply"])
    first = capsys.readouterr().out
    assert rc == cp.EXIT_CLEAN
    assert not (scope_dir(root) / "0.49.0").exists()
    assert (scope_dir(root) / "0.51.0").is_dir()  # N-1 (rollback slot)
    assert (scope_dir(root) / "0.52.0").is_dir()  # active
    assert "удалён:" in first and "освобождено" in first
    # idempotency: the second run has nothing to do and stays exit 0
    rc = cp.main(["--state-root", str(root), "--apply"])
    second = capsys.readouterr().out
    assert rc == cp.EXIT_CLEAN
    assert "нечего" in second
    assert sorted(p.name for p in scope_dir(root).iterdir()) == ["0.51.0", "0.52.0"]


def test_retain_boundary_n_minus_1_survives(tmp_path, capsys):
    """active + N-1 stay; N-2 and older go — even a much older version."""
    root = make_cache_root(tmp_path, cache_versions=("0.30.0", "0.51.0", ACTIVE))
    rc = cp.main(["--state-root", str(root), "--apply"])
    out = capsys.readouterr().out
    assert rc == cp.EXIT_CLEAN
    assert not (scope_dir(root) / "0.30.0").exists()
    assert (scope_dir(root) / "0.51.0").is_dir()
    assert "Кандидат чистки: 0.30.0" in out


def test_missing_cache_dir_is_a_clean_plan(tmp_path, capsys):
    root = make_cache_root(tmp_path, with_cache=False)
    rc = cp.main(["--state-root", str(root)])
    out = capsys.readouterr().out
    assert rc == cp.EXIT_CLEAN
    assert "каталог кэша отсутствует" in out and "нечего" in out


# ── unreadable active → refusal, nothing deleted ─────────────────────────────


def test_missing_installed_state_refuses_plan_and_apply(tmp_path, capsys):
    root = make_cache_root(tmp_path, with_installed=False)
    rc_plan = cp.main(["--state-root", str(root)])
    rc_apply = cp.main(["--state-root", str(root), "--apply"])
    err = capsys.readouterr().err
    assert rc_plan == cp.EXIT_REFUSED and rc_apply == cp.EXIT_REFUSED
    assert "НИЧЕГО НЕ УДАЛЕНО" in err
    for version in ("0.49.0", "0.51.0", "0.52.0"):
        assert (scope_dir(root) / version).is_dir()


def test_broken_installed_json_refuses(tmp_path):
    root = make_cache_root(tmp_path, installed_raw="{not json")
    assert cp.main(["--state-root", str(root)]) == cp.EXIT_REFUSED
    assert cp.main(["--state-root", str(root), "--apply"]) == cp.EXIT_REFUSED
    assert (scope_dir(root) / "0.49.0").is_dir()


def test_install_path_mismatch_refuses_nothing_deleted(tmp_path, capsys):
    """F1: the vendor executes the installPath content; a record whose
    installPath disagrees with its version cannot ground deletions."""
    root = make_cache_root(tmp_path, install_path_version="0.51.0")
    rc = cp.main(["--state-root", str(root)])
    captured = capsys.readouterr()
    out, err = captured.out, captured.err
    assert rc == cp.EXIT_REFUSED
    assert "расходится" in (out + err)
    assert cp.main(["--state-root", str(root), "--apply"]) == cp.EXIT_REFUSED
    for version in ("0.49.0", "0.51.0", "0.52.0"):
        assert (scope_dir(root) / version).is_dir()


def test_install_path_v_prefix_is_clean(tmp_path, capsys):
    """SY-10 bridge: a ``v``-prefixed installPath basename equal to the
    active version produces no false refusal (F1 bonus precedent)."""
    root = make_cache_root(tmp_path, install_path_version="v0.52.0")
    rc = cp.main(["--state-root", str(root)])
    out = capsys.readouterr().out
    assert rc == cp.EXIT_CANDIDATES
    assert "не нормализуется" not in out and "расходится" not in out


# ── scope hygiene: unparseable names, symlinks, collisions ───────────────────


def test_unparseable_dirs_listed_not_deleted(tmp_path, capsys):
    root = make_cache_root(tmp_path)
    (scope_dir(root) / "garbage").mkdir()
    (scope_dir(root) / "0.50").mkdir()  # not X.Y.Z
    rc = cp.main(["--state-root", str(root)])
    out = capsys.readouterr().out
    assert rc == cp.EXIT_CANDIDATES
    assert "garbage" in out and "0.50" in out and "не удаляются" in out
    rc = cp.main(["--state-root", str(root), "--apply"])
    capsys.readouterr()
    assert rc == cp.EXIT_CLEAN
    assert (scope_dir(root) / "garbage").is_dir()
    assert (scope_dir(root) / "0.50").is_dir()
    assert not (scope_dir(root) / "0.49.0").exists()


def test_symlink_candidate_refuses_plan_and_apply(tmp_path, capsys):
    """FC-5: a symlinked version directory makes the scope unreliable — the
    whole run refuses, the link target and every real directory survive."""
    root = make_cache_root(tmp_path, active="0.53.0", cache_versions=("0.51.0", "0.52.0"))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    os.symlink(elsewhere, scope_dir(root) / "0.49.0")
    rc_plan = cp.main(["--state-root", str(root)])
    rc_apply = cp.main(["--state-root", str(root), "--apply"])
    err = capsys.readouterr().err
    assert rc_plan == cp.EXIT_REFUSED and rc_apply == cp.EXIT_REFUSED
    assert "symlink" in err
    assert elsewhere.is_dir()
    assert (scope_dir(root) / "0.51.0").is_dir()
    assert (scope_dir(root) / "0.52.0").is_dir()
    assert (scope_dir(root) / "0.49.0").is_symlink()


def test_version_dir_collision_refuses(tmp_path, capsys):
    """Two directories normalizing to one version = ambiguous surface:
    fail-closed refusal, never a guess which one is real."""
    root = make_cache_root(tmp_path, cache_versions=("0.51.0", "v0.51.0", ACTIVE))
    rc = cp.main(["--state-root", str(root)])
    err = capsys.readouterr().err
    assert rc == cp.EXIT_REFUSED
    assert "одну версию" in err
    assert (scope_dir(root) / "0.51.0").is_dir()
    assert (scope_dir(root) / "v0.51.0").is_dir()


# ── ownership: foreign plugins / marketplaces are never touched ──────────────


def test_foreign_plugins_and_marketplace_untouched(tmp_path, capsys):
    root = make_cache_root(tmp_path)
    add_foreign_plugins(root)
    rc = cp.main(["--state-root", str(root), "--apply"])
    out = capsys.readouterr().out
    assert rc == cp.EXIT_CLEAN
    for rel in (
        "cache/agent-plugins/vesma/6.18.0/payload.txt",
        "cache/agent-plugins/bathys/0.14.3/payload.txt",
        "cache/agent-plugins/jira-tempo-mcp/0.8.3/payload.txt",
        "cache/agent-plugins/a2a-orchestrator/0.3.0/payload.txt",
        "cache/zcode-plugins-official/github/0.0.9/payload.txt",
        "cache/agent-plugins/vesma/6.22.0",
    ):
        assert (root / rel).exists(), rel
    # only gcw-owned paths appear as deletions
    assert "удалён:" in out
    for line in out.splitlines():
        if line.startswith("удалён:"):
            assert "gcw" in line


# ── containment (FC-8) ───────────────────────────────────────────────────────


def test_containment_home_refused(tmp_path, capsys, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    (home / "cache" / "agent-plugins" / "gcw" / "0.1.0").mkdir(parents=True)
    monkeypatch.setattr(cp, "_user_home", lambda: home)
    rc = cp.main(["--state-root", str(home), "--apply"])
    err = capsys.readouterr().err
    assert rc == cp.EXIT_REFUSED
    assert "$HOME" in err and "НИЧЕГО НЕ УДАЛЕНО" in err
    assert (home / "cache" / "agent-plugins" / "gcw" / "0.1.0").is_dir()
    # an ancestor of $HOME is refused too
    assert cp.main(["--state-root", str(home.parent), "--apply"]) == cp.EXIT_REFUSED
    capsys.readouterr()


def test_containment_repo_root_refused(tmp_path, capsys):
    repo_root = Path(cp.__file__).resolve().parents[1]
    rc = cp.main(["--state-root", str(repo_root), "--apply"])
    err = capsys.readouterr().err
    assert rc == cp.EXIT_REFUSED
    assert "корень репо GCW" in err
    # an ancestor of the repo root is refused as well
    assert cp.main(["--state-root", str(repo_root.parent), "--apply"]) == cp.EXIT_REFUSED


def test_containment_fs_root_refused(tmp_path):
    assert cp.main(["--state-root", "/", "--apply"]) == cp.EXIT_REFUSED


# ── engine-root-leak guard (S3 §3.6) ─────────────────────────────────────────


def test_default_state_root_is_vendor_seam_only(monkeypatch):
    """The default is the VENDOR root derived from the $HOME seam; the
    engine's GCW_STATE_ROOT is never consulted."""
    fake_home = Path("/fake-home-seam")
    monkeypatch.setattr(cp, "_user_home", lambda: fake_home)
    monkeypatch.setenv("GCW_STATE_ROOT", "/engine-root-decoy")
    assert cp._default_state_root() == fake_home / ".zcode" / "cli" / "plugins"


def test_engine_root_leak_guard_functional_and_source_pin(tmp_path, capsys, monkeypatch):
    """End-to-end: with a populated decoy under GCW_STATE_ROOT and an empty
    fake home, a leaky module would prune the decoy (exit 1); the correct
    module sees no vendor state at the fake home (exit 2) and never names
    the decoy. Plus the source pin: the module never reads the env var."""
    decoy = make_cache_root(tmp_path, name="decoy-state-root")
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(cp, "_user_home", lambda: fake_home)
    monkeypatch.setenv("GCW_STATE_ROOT", str(decoy))
    rc = cp.main([])  # no --state-root: the default (fake vendor root) applies
    captured = capsys.readouterr()
    out, err = captured.out, captured.err
    assert rc == cp.EXIT_REFUSED
    assert "installed_plugins.json отсутствует" in (out + err)
    assert str(decoy) not in (out + err)
    assert (decoy / "cache" / "agent-plugins" / "gcw" / "0.49.0").is_dir()
    # Source pin: the module performs NO environment reads at all — the
    # mechanism guarantee that GCW_STATE_ROOT cannot ride in (the docstring
    # may NAME the guard; the code may not READ the variable).
    source = Path(cp.__file__).read_text(encoding="utf-8")
    assert "os.environ" not in source
    assert "getenv" not in source


# ── JSON output / crash net ──────────────────────────────────────────────────


def test_json_output_plan_payload(tmp_path, capsys):
    root = make_cache_root(tmp_path)
    rc = cp.main(["--state-root", str(root), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == payload["exit_code"] == cp.EXIT_CANDIDATES
    assert payload["status"] == "ok" and payload["mode"] == "plan"
    assert payload["active"] == ACTIVE
    assert payload["retained"] == ["0.51.0", ACTIVE]
    assert len(payload["candidates"]) == 1 and payload["candidates"][0].endswith("/0.49.0")
    assert payload["freed_bytes_plan"] > 0
    assert payload["unparseable"] == [] and payload["notes"] == []


def test_json_output_refusal_payload(tmp_path, capsys):
    root = make_cache_root(tmp_path, with_installed=False)
    rc = cp.main(["--state-root", str(root), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert rc == payload["exit_code"] == cp.EXIT_REFUSED
    assert payload["status"] == "refused" and payload["removed"] == []


def test_crash_net_exit_three(tmp_path, capsys, monkeypatch):
    """A crash must never read as a verdict (exit 3), in both modes."""
    def boom(state_root):
        raise RuntimeError("injected failure")

    root = make_cache_root(tmp_path)
    monkeypatch.setattr(cp, "build_plan", boom)
    assert cp.main(["--state-root", str(root)]) == cp.EXIT_CRASH
    assert "не вердикт" in capsys.readouterr().err
    assert cp.main(["--state-root", str(root), "--apply"]) == cp.EXIT_CRASH
    capsys.readouterr()


# ── interrupted apply: honest partial state (W3-F1, W3-F5) ──────────────────


def test_apply_guard_refusal_after_partial_deletions_exits_3(tmp_path, capsys, monkeypatch):
    """W3-F1: a guard refusal surfacing MID-apply — after partial deletions,
    the external-mutation (TOCTOU) window the re-validation exists for — is
    an interrupted apply (exit 3, honest partial state on stderr), never a
    «НИЧЕГО НЕ УДАЛЕНО» refusal: exit 2 requires ZERO deletions. The bait is
    real (a symlink swap staged mid-run), so the REAL re-validation guard
    fires — no guard stubbing."""
    root = make_cache_root(tmp_path, cache_versions=("0.49.0", "0.50.0", "0.51.0", ACTIVE))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    real_rmtree = cp.shutil.rmtree

    def sneaky_rmtree(path, *args, **kwargs):
        # the external-mutation stand-in: while the tool deletes 0.49.0, the
        # world swaps 0.50.0 for a symlink — the bait the re-validation
        # guard exists to catch
        real_rmtree(path, *args, **kwargs)
        if Path(path).name == "0.49.0":
            bait = scope_dir(root) / "0.50.0"
            real_rmtree(bait)
            os.symlink(elsewhere, bait)

    monkeypatch.setattr(cp.shutil, "rmtree", sneaky_rmtree)
    rc = cp.main(["--state-root", str(root), "--apply"])
    err = capsys.readouterr().err
    assert rc == cp.EXIT_CRASH
    assert "гвард отказал" in err and "0.50.0" in err  # what the guard refused
    assert "0.49.0" in err  # honest enumeration of what WAS already removed
    assert "НИЧЕГО НЕ УДАЛЕНО" not in err  # the exit-2 lie is unreachable
    assert "не вердикт" in err
    assert not (scope_dir(root) / "0.49.0").exists()  # the partial deletion stands
    assert (scope_dir(root) / "0.50.0").is_symlink()  # untouched by the tool
    assert elsewhere.is_dir()  # the symlink target is never followed
    for version in ("0.51.0", ACTIVE):
        assert (scope_dir(root) / version).is_dir()


def test_apply_os_error_mid_loop_is_interrupted_exit_3(tmp_path, capsys, monkeypatch):
    """W3-F5: the OSError-mid-apply branch (PruneInterrupted → exit 3,
    never a verdict) — deletions made before the fault are enumerated on
    stderr, the remaining versions stay alive."""
    root = make_cache_root(tmp_path, cache_versions=("0.49.0", "0.50.0", "0.51.0", ACTIVE))
    real_rmtree = cp.shutil.rmtree

    def flaky_rmtree(path, *args, **kwargs):
        if Path(path).name == "0.50.0":
            raise OSError(13, "permission denied (stub)")
        return real_rmtree(path, *args, **kwargs)

    monkeypatch.setattr(cp.shutil, "rmtree", flaky_rmtree)
    rc = cp.main(["--state-root", str(root), "--apply"])
    err = capsys.readouterr().err
    assert rc == cp.EXIT_CRASH
    assert "удаление прервано" in err and "0.50.0" in err  # where it died
    assert "0.49.0" in err  # the removed prefix, honestly enumerated
    assert "НИЧЕГО НЕ УДАЛЕНО" not in err
    assert "не вердикт" in err
    assert not (scope_dir(root) / "0.49.0").exists()
    for version in ("0.50.0", "0.51.0", ACTIVE):
        assert (scope_dir(root) / version).is_dir()


# ── protected-version belt and suspenders ────────────────────────────────────


def test_protected_version_never_a_candidate_even_in_extras(tmp_path):
    """Direct pin of guard 2 at the plan level: whatever the retain rule
    yields, the active and installPath versions are filtered out."""
    root = make_cache_root(tmp_path)
    plan, refusal = cp.build_plan(root)
    assert refusal is None and plan is not None
    names = [cand.name for cand in plan.candidates]
    assert plan.active not in names
    assert not (set(plan.protected) & set(names))
    assert plan.protected == {ACTIVE}


# ── per-rmtree guard normalization (W3-F2) ───────────────────────────────────


def test_validate_candidate_protects_v_prefixed_via_normalization(tmp_path):
    """W3-F2: the per-rmtree guard compares through the SY-10 bridge —
    ``protected`` holds NORMALIZED versions, so a ``v``-prefixed directory
    whose normalized version is protected must refuse (the raw name would
    slip past the guard)."""
    prefix = tmp_path / "cache" / "agent-plugins" / "gcw"
    cand = prefix / "v0.52.0"
    cand.mkdir(parents=True)
    with pytest.raises(cp.PruneRefused) as excinfo:
        cp._validate_candidate(cand, prefix, {"0.52.0"})
    assert "0.52.0" in str(excinfo.value)  # the NORMALIZED version is named


def test_validate_candidate_unparseable_name_refuses(tmp_path):
    """W3-F2 companion: a non-normalizable candidate name refuses outright
    (guard 4: unparseable names are never deleted) instead of comparing
    garbage against the protected set."""
    prefix = tmp_path / "cache" / "agent-plugins" / "gcw"
    cand = prefix / "garbage"
    cand.mkdir(parents=True)
    with pytest.raises(cp.PruneRefused) as excinfo:
        cp._validate_candidate(cand, prefix, set())
    assert "SY-10" in str(excinfo.value)


def test_v_prefixed_old_version_is_a_valid_candidate(tmp_path, capsys):
    """Regression pin for W3-F2's neighbourhood: a v-prefixed OLD version
    stays a legitimate candidate — normalization must neither break the
    containment check (it compares the RAW name as it exists on disk) nor
    the deletion itself."""
    root = make_cache_root(tmp_path, cache_versions=("v0.49.0", "0.51.0", ACTIVE))
    rc = cp.main(["--state-root", str(root), "--apply"])
    out = capsys.readouterr().out
    assert rc == cp.EXIT_CLEAN
    assert not (scope_dir(root) / "v0.49.0").exists()
    assert (scope_dir(root) / "0.51.0").is_dir()
    assert (scope_dir(root) / ACTIVE).is_dir()
    assert "удалён:" in out and "v0.49.0" in out

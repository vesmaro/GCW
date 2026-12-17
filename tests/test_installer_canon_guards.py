"""Fail-closed canon registry guards in the zcode installer.

Archcom 2026-10-30 blocking conditions 1-4: strict parsing of canon/registry.md,
the Distillation length cap, sha256 tamper-evidence via canon/manifest.json, and
the dirty-registry refusal with the --force escape hatch.
"""

import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
INSTALLER = REPO_ROOT / "integrations" / "zcode" / "install_zcode.py"


@pytest.fixture
def izc(tmp_path):
    """Installer module with REPO_ROOT pointed at an empty scratch dir."""
    spec = importlib.util.spec_from_file_location("install_zcode_guards_test", INSTALLER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.REPO_ROOT = tmp_path  # canon_digest/checks read module-global REPO_ROOT
    return module


def write_registry(root: Path, text: str) -> Path:
    reg = root / "canon" / "registry.md"
    reg.parent.mkdir(parents=True, exist_ok=True)
    reg.write_text(text, encoding="utf-8")
    return reg


GOOD_RECORD = """\
### CR-901

- **Rule:** Keep the core small.
- **Scope:** all agents
- **Trigger:** always
- **Source:** test
- **Status:** active
- **Always-on:** true
- **Distillation:** Keep the core small.
- **Provenance:** test
"""


def test_broken_always_on_record_is_install_error(izc, tmp_path):
    broken = GOOD_RECORD.replace("- **Distillation:** Keep the core small.\n", "")
    write_registry(tmp_path, broken)
    with pytest.raises(SystemExit) as exc:
        izc.canon_digest()
    assert "CR-901" in str(exc.value)
    assert "Distillation" in str(exc.value)


def test_overlong_distillation_is_install_error(izc, tmp_path):
    long_rec = GOOD_RECORD.replace(
        "- **Distillation:** Keep the core small.",
        "- **Distillation:** " + "x" * 301,
    )
    write_registry(tmp_path, long_rec)
    with pytest.raises(SystemExit) as exc:
        izc.canon_digest()
    assert "CR-901" in str(exc.value)
    assert "300" in str(exc.value)


def test_sloppy_status_is_not_active(izc, tmp_path):
    """`active-ish` / `activation pending` must NOT count as active — the
    status word must stand alone (bare or followed by a provenance suffix)."""
    for sloppy_status in ("active-ish", "activation pending"):
        sloppy = GOOD_RECORD.replace(
            "**Status:** active", f"**Status:** {sloppy_status}"
        )
        write_registry(tmp_path, sloppy)
        assert (
            "(canon/registry.md present but contains no always-on records)"
            == izc.canon_digest()
        )


def test_suffixed_active_status_is_active(izc, tmp_path):
    """`active — <provenance suffix>` counts as active (the CR-065..CR-082
    canonization-wave record class that the full-match matcher dropped)."""
    suffixed = GOOD_RECORD.replace(
        "**Status:** active", "**Status:** active — owner-remarks wave 2026-12-15"
    )
    write_registry(tmp_path, suffixed)
    assert "CR-901" in izc.canon_digest()


def test_always_on_field_found_regardless_of_position(izc, tmp_path):
    reordered = GOOD_RECORD.replace(
        "- **Always-on:** true\n", ""
    ).replace(
        "- **Rule:** Keep the core small.",
        "- **Always-on:** true\n- **Rule:** Keep the core small.",
    )
    write_registry(tmp_path, reordered)
    assert "CR-901" in izc.canon_digest()


def test_missing_registry_degrades_to_stub(izc, tmp_path):
    assert "(registry not present" in izc.canon_digest()


def test_real_registry_parses_clean(izc):
    """Guard against the strict parser rejecting the actual registry."""
    izc.REPO_ROOT = REPO_ROOT
    digest = izc.canon_digest()
    assert "CR-001" in digest
    assert "CR-045" in digest
    # Suffixed statuses ("active — <provenance>") are active records too —
    # the digest must not silently drop the canonization-wave class.
    assert "CR-065" in digest
    assert "CR-082" in digest


def test_integrity_mismatch_warns_loudly(izc, tmp_path, capsys):
    reg = write_registry(tmp_path, GOOD_RECORD)
    man = tmp_path / "canon" / "manifest.json"
    man.write_text(
        json.dumps({"sha256": hashlib.sha256(b"stale").hexdigest()}), encoding="utf-8"
    )
    izc.check_canon_integrity()
    out = capsys.readouterr().out
    assert "WARNING" in out
    assert hashlib.sha256(reg.read_bytes()).hexdigest() in out


def test_integrity_match_is_silent(izc, tmp_path, capsys):
    reg = write_registry(tmp_path, GOOD_RECORD)
    man = tmp_path / "canon" / "manifest.json"
    man.write_text(
        json.dumps({"sha256": hashlib.sha256(reg.read_bytes()).hexdigest()}),
        encoding="utf-8",
    )
    izc.check_canon_integrity()
    assert "WARNING" not in capsys.readouterr().out


def test_dirty_registry_refused_unless_forced(izc, tmp_path):
    """Dirty-check against a throwaway git repo holding a modified registry."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".git").mkdir()  # placeholder; real init below
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    reg = write_registry(repo, GOOD_RECORD)
    subprocess.run(["git", "-C", str(repo), "add", "canon/registry.md"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "r"],
        check=True,
    )
    reg.write_text(GOOD_RECORD + "<dirty>", encoding="utf-8")

    izc.REPO_ROOT = repo
    with pytest.raises(SystemExit) as exc:
        izc.ensure_canon_clean(force=False)
    assert "REFUSED" in str(exc.value)
    assert "--force" in str(exc.value)

    izc.ensure_canon_clean(force=True)  # explicit confirmation passes

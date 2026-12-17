"""L2 legacy-CLI deprecation pins (integrations/zcode/install_zcode.py + Makefile).

The legacy zcode CLI is deprecated since v0.55.0: the canonical install path
is the installer engine (`make install-zcode` -> `python3 -m installer
install --profile zcode all`), and the bridge keeps the cleanup-only targets
(uninstall/list/verify — no engine equivalents yet). This module pins:

1. the stderr deprecation warning on every bridge command run (not stdout);
2. the Makefile target -> module map via `make -n` dry probes
   (install-zcode -> engine line with the --home mapping; the cleanup
   targets -> bridge commands, unchanged);
3. the real FORCE=1 refusal on the engine target (bridge-only flag);
4. the ambiguous-HOME pre-guard line stays wired into install-zcode.

No test here executes the engine install for real — the write path is
covered by the dual-run parity gate (tests/test_hub_f1_dual_run.py) and the
G1 gate tests; this module only pins the WIRING.
"""

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
INSTALLER = REPO_ROOT / "integrations" / "zcode" / "install_zcode.py"

pytestmark = pytest.mark.skipif(
    shutil.which("make") is None, reason="make not available"
)


@pytest.fixture
def izc():
    spec = importlib.util.spec_from_file_location(
        "install_zcode_deprecation_test", INSTALLER
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _make(*args: str) -> subprocess.CompletedProcess:
    # ZCODE_HOME must not leak from the runner's environment: the Makefile
    # and both CLIs treat an env-set ZCODE_HOME as an explicit home.
    env = {k: v for k, v in os.environ.items() if k != "ZCODE_HOME"}
    return subprocess.run(
        ["make", "-C", str(REPO_ROOT), *args],
        capture_output=True, text=True, env=env,
    )


def test_bridge_warns_deprecation_on_stderr_for_every_command(
    izc, tmp_path, monkeypatch, capsys
):
    """The warning rides stderr on cleanup runs too — never stdout."""
    zhome = tmp_path / ".zcode"
    zhome.mkdir()
    monkeypatch.delenv("ZCODE_HOME", raising=False)
    cases = [
        ["list-installed", "--zcode-home", str(zhome)],
        ["uninstall-all", "--zcode-home", str(zhome)],
        ["verify", "--zcode-home", str(zhome)],
    ]
    for argv in cases:
        monkeypatch.setattr(sys, "argv", ["install_zcode.py", *argv])
        code: object = 0
        try:
            izc.main()
        except SystemExit as exc:
            code = exc.code
        # list/uninstall return normally (code 0); verify exits SystemExit(0)
        # on a matching profile and SystemExit(1) on an EMPTY one — the
        # drift verdict is legitimate semantics here, orthogonal to the
        # deprecation warning this test pins.
        assert code in (0, None, 1), argv
        captured = capsys.readouterr()
        assert "deprecated" in captured.err, argv
        assert "v0.55.0" in captured.err, argv
        assert "python3 -m installer install --profile zcode all" in captured.err, argv
        assert "deprecated" not in captured.out, argv


def test_make_install_zcode_targets_engine(tmp_path):
    """install-zcode runs the engine in command form; the bridge's
    install-all is gone from the canonical target."""
    zhome = tmp_path / "probe" / ".zcode"
    zhome.mkdir(parents=True)
    proc = _make("-n", "install-zcode", f"ZCODE_HOME={zhome}", "DRY_RUN=1")
    assert proc.returncode == 0, proc.stderr
    lines = proc.stdout.splitlines()
    engine_lines = [line for line in lines if "-m installer" in line]
    assert len(engine_lines) == 1, proc.stdout
    assert "--profile zcode all" in engine_lines[0], engine_lines[0]
    assert f"--home {zhome}" in engine_lines[0], engine_lines[0]
    assert "--dry-run" in engine_lines[0], engine_lines[0]
    # No recipe line invokes the bridge script (the FORCE echo's hint text
    # mentions it by name — that is a message, not an invocation).
    bridge_invocations = [
        line
        for line in lines
        if line.lstrip().startswith("python3 integrations/zcode/install_zcode.py")
    ]
    assert not bridge_invocations, bridge_invocations
    # The ambiguous-HOME fail-fast (installer-home-hardening 2026-11-10) is
    # wired as a pre-guard — present in the recipe, skipped for explicit
    # ZCODE_HOME (the -n probe only prints it).
    assert any("refuse_ambiguous_home" in line for line in lines)


def test_make_cleanup_targets_stay_on_bridge():
    """uninstall/list/verify keep the bridge commands byte-identically —
    the engine cannot uninstall or list deployed profiles yet."""
    for target, command in (
        ("uninstall-zcode", "uninstall-all"),
        ("list-zcode", "list-installed"),
        ("verify-zcode", "verify"),
    ):
        proc = _make("-n", target)
        assert proc.returncode == 0, proc.stderr
        recipe_lines = [
            line for line in proc.stdout.splitlines() if "install_zcode.py" in line
        ]
        assert len(recipe_lines) == 1, proc.stdout
        assert f"install_zcode.py {command}" in recipe_lines[0], recipe_lines[0]
        assert "-m installer" not in proc.stdout, target


def test_make_install_zcode_refuses_force(tmp_path):
    """FORCE=1 is bridge-only: the engine target refuses before any engine
    execution (exit 2, named pointer to the bridge escape hatch)."""
    zhome = tmp_path / "probe" / ".zcode"
    zhome.mkdir(parents=True)
    proc = _make("install-zcode", "FORCE=1", f"ZCODE_HOME={zhome}")
    assert proc.returncode != 0, proc.stdout
    combined = proc.stdout + proc.stderr
    assert "REFUSED" in combined
    assert "bridge-only" in combined
    assert "install-all --zcode-home" in combined  # names the escape hatch
    # The engine never ran: no install/dry-run output of any kind.
    assert "installed=" not in combined
    assert "dry-run:" not in combined
    # Zero writes to the target home.
    assert list(zhome.iterdir()) == []

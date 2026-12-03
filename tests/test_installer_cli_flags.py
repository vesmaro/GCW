"""P1 regression: shared flags given BEFORE the subcommand must reach the command.

Archcom 2026-10-30 blocking condition 7. The pre-fix argparse wiring registered
the shared flags on the main parser AND on every subparser with normal defaults,
so `install_zcode.py --zcode-home /tmp/x install-all` silently installed into the
DEFAULT home (subparser defaults clobber the main parser's parsed values). The
fix gives subparser copies `default=argparse.SUPPRESS`; this test proves the
flag's target is actually used.
"""

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
INSTALLER = REPO_ROOT / "integrations" / "zcode" / "install_zcode.py"


def test_flag_before_subcommand_is_used(tmp_path):
    home = tmp_path / ".zcode"
    home.mkdir()
    proc = subprocess.run(
        [
            sys.executable,
            str(INSTALLER),
            "--zcode-home",
            str(home),
            "install-all",
            "--dry-run",
            "--force",
        ],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 0, combined
    # The requested --zcode-home is the target of the dry run.
    assert str(home) in combined
    # And the default home is NOT silently substituted for it.
    assert str(Path.home() / ".zcode") not in combined


def test_flag_after_subcommand_still_works(tmp_path):
    """The subcommand-level flag must still win (it overrides the main one)."""
    unused = tmp_path / "unused" / ".zcode"
    used = tmp_path / "used" / ".zcode"
    used.mkdir(parents=True)
    unused.mkdir(parents=True)
    proc = subprocess.run(
        [
            sys.executable,
            str(INSTALLER),
            "--zcode-home",
            str(unused),
            "list-installed",
            "--zcode-home",
            str(used),
        ],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 0, combined
    assert str(used) in combined
    assert str(unused) not in combined

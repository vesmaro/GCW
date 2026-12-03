#!/usr/bin/env python3
"""payload_engine_check.py — prove the release zip is INSTALLABLE by the
engine that ships IN it (release pipeline step 6c and post-verify leg 9b).

Why this exists. The digest contour (step 7 rehearsal, step 9 post-verify)
proves BYTES: schema, zip sha256, sidecar agreement, component digests
recomputed by the released engine. It never STARTS the engine's install
path, so a zip whose engine cannot plan an install from its own tree
passes the contour and is still unusable — "green" did not mean
"installable" (issue #113: ``installer/profiles/_legacy.py`` imports
modules that are not in the payload; ``installer resolve`` was green,
``installer install`` died with ModuleNotFoundError).

What it does — fail-closed, every leg must exit 0:

  0. guarded unpack of the zip into a temp dir (spec §5 guards, shared
     with the validator) and a check that an ``installer`` package exists;
  1. provenance probe — ``import installer`` with the unpacked tree as
     cwd resolves to THAT tree, never a dev or system copy;
  2. for each profile (copilot, zcode, pi):
       ``python -m installer install all --dry-run --profile P …``
     against the unpacked tree with hermetic targets (temp home / state
     root / agents dirs) and a scrubbed environment — the operator's real
     profile is never read or written;
  3. ``installer lock --check`` over the unpacked tree — only when the
     composition ships a committed ``gcw.lock``; otherwise reported N/A
     with the reason. That is a property of the ratified composition
     (``release-content.txt`` carries no ``gcw.lock``), not a skipped
     failure: the payload's lock-equivalent is the digest manifest the
     contour verifies, and repo-level VG-14 is step 5;
  4. ``installer verify`` over the unpacked tree — VG-01..VG-13 always,
     VG-14 under the same condition as (3).

The child interpreter runs with ``-B -E -s`` and NOT ``-I``: since 3.11
``-I`` implies ``-P`` (no cwd on sys.path), and ``-m installer`` must
resolve the package from the unpacked tree.

Exit: 0 all legs green; 1 a leg failed or the engine could not be started
from the payload; 2 usage; 3 the zip cannot be unpacked or carries no
engine package.

Output: leg verdicts on stdout; the tail of a failing leg's output on
stderr. Paths and verdict text only — never file contents beyond that.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # staging hygiene: never bytecode next to a payload

sys.path.insert(0, str(Path(__file__).resolve().parent))

import release_assets as ra  # noqa: E402

PROFILES = ("copilot", "zcode", "pi")
VG_GATES = tuple(f"VG-{i:02d}" for i in range(1, 14))
VG_LOCK_GATE = "VG-14"          # needs a committed gcw.lock — dev-checkout gate
LEG_TIMEOUT = 600               # seconds per leg
TAIL_LINES = 30                 # stderr tail printed for a failed leg

PROVENANCE_PROBE = "import installer; print(installer.__file__)"


def child_env(home: Path, state: Path) -> dict[str, str]:
    """Environment for the engine under test: hermetic by construction.

    HOME is a temp dir, the state root is explicit, and no profile env
    (``ZCODE_HOME`` / ``COPILOT_HOME`` / ``PI_*``) or ``GCW_*`` / ``PYTHON*``
    variable leaks in from the job — the targets passed on the command line
    are the only ones the engine can see.
    """
    return {
        "PATH": os.environ.get("PATH", os.defpath),
        "HOME": str(home),
        "GCW_STATE_ROOT": str(state),
    }


def profile_args(profile: str, sandbox: Path) -> list[str]:
    """Hermetic targets per profile (the installer's documented flags)."""
    if profile == "pi":
        return ["--agents-dir", str(sandbox / "pi-agents"),
                "--agent-dir", str(sandbox / "pi-agent")]
    return ["--home", str(sandbox / f"{profile}-home")]


def _say(ok: bool, leg: str, detail: str) -> None:
    print(f"payload-engine: {'PASS' if ok else 'FAIL'} {leg} — {detail}")


def _tail(text: str) -> str:
    lines = [ln for ln in text.rstrip().splitlines() if ln.strip()]
    return "\n".join("    " + ln for ln in lines[-TAIL_LINES:])


def run_leg(leg: str, argv: list[str], *, cwd: Path, env: dict[str, str]) -> bool:
    """Run one engine leg; print its verdict; on failure the output tail."""
    try:
        proc = subprocess.run(argv, cwd=cwd, env=env, capture_output=True,
                              text=True, timeout=LEG_TIMEOUT)
    except subprocess.TimeoutExpired:
        _say(False, leg, f"timed out after {LEG_TIMEOUT}s")
        return False
    except OSError as e:
        _say(False, leg, f"could not start the interpreter: {e}")
        return False
    out = proc.stdout + proc.stderr
    if proc.returncode == 0:
        _say(True, leg, "rc=0")
        return True
    _say(False, leg, f"rc={proc.returncode}")
    print(f"payload-engine: output tail of the failed leg ({leg}):", file=sys.stderr)
    print(_tail(out), file=sys.stderr)
    return False


def main() -> int:
    ap = argparse.ArgumentParser(
        description="prove the release zip is installable by the engine IN it")
    ap.add_argument("--zip", required=True, type=Path, help="the built <tag>.zip")
    args = ap.parse_args()

    zip_path: Path = args.zip.resolve()
    if not zip_path.is_file():
        print(f"payload-engine: FATAL — zip not found: {zip_path}", file=sys.stderr)
        return 2

    py = [sys.executable, "-B", "-E", "-s"]
    with tempfile.TemporaryDirectory(prefix="gcw-payload-engine.") as td:
        sandbox = Path(td)
        tree = sandbox / "tree"
        tree.mkdir()
        try:
            members = ra.unpack_zip(zip_path, tree)
        except SystemExit as e:
            print(f"payload-engine: FATAL — unpack refused: {e}", file=sys.stderr)
            return 3
        print(f"payload-engine: {zip_path.name} unpacked — {len(members)} members")
        if not (tree / "installer" / "__init__.py").is_file():
            print("payload-engine: FATAL — the zip carries no installer package; "
                  "nothing can install from it", file=sys.stderr)
            return 3

        home = sandbox / "home"
        home.mkdir()
        env = child_env(home, sandbox / "state")

        # 1. provenance: the engine must come from the unpacked tree
        try:
            probe = subprocess.run(py + ["-c", PROVENANCE_PROBE], cwd=tree, env=env,
                                   capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as e:
            _say(False, "provenance", f"probe could not run: {e}")
            return 1
        where = probe.stdout.strip()
        try:
            from_tree = bool(where) and Path(where).resolve().is_relative_to(tree.resolve())
        except (OSError, ValueError):
            from_tree = False
        if probe.returncode != 0 or not from_tree:
            _say(False, "provenance", "import installer did not resolve to the unpacked tree")
            print(f"payload-engine: probe rc={probe.returncode}, resolved to: {where or '(nothing)'}",
                  file=sys.stderr)
            print(_tail(probe.stdout + probe.stderr), file=sys.stderr)
            return 1
        _say(True, "provenance", f"import installer -> {where}")

        failed = 0

        # 2. install --dry-run for every profile: the install path (profiles,
        #    translations, plan) must execute from the payload's own engine
        for profile in PROFILES:
            argv = py + ["-m", "installer", "install", "all", "--dry-run",
                         "--profile", profile, "--source", str(tree),
                         "--state-root", str(sandbox / "state"),
                         *profile_args(profile, sandbox)]
            if not run_leg(f"install --dry-run [{profile}]", argv, cwd=tree, env=env):
                failed += 1

        # 3 + 4. lock freshness and the VG gates — VG-14 / lock --check need a
        #        committed gcw.lock; the ratified release composition has none
        has_lock = (tree / "gcw.lock").is_file()
        if has_lock:
            if not run_leg("lock --check", py + ["-m", "installer", "lock", "--check", "--root", str(tree)],
                           cwd=tree, env=env):
                failed += 1
        else:
            print("payload-engine: N-A  lock --check — no committed gcw.lock in the release "
                  "composition (release-content.txt); the payload's lock-equivalent is the digest "
                  "manifest verified by the contour, repo-level VG-14 is step 5")

        gates = list(VG_GATES) + ([VG_LOCK_GATE] if has_lock else [])
        if not has_lock:
            print(f"payload-engine: N-A  verify [{VG_LOCK_GATE}] — same condition as lock --check")
        argv = py + ["-m", "installer", "verify", "--source", str(tree)]
        for g in gates:
            argv += ["--gate", g]
        if not run_leg(f"verify [{' '.join(gates)}]", argv, cwd=tree, env=env):
            failed += 1

    if failed:
        print(f"payload-engine: REFUSED — {failed} leg(s) failed; the zip is not proven "
              "installable by its own engine", file=sys.stderr)
        return 1
    print("payload-engine: OK — the engine from the payload plans install for "
          f"{', '.join(PROFILES)} and its own gates are green")
    return 0


if __name__ == "__main__":
    sys.exit(main())

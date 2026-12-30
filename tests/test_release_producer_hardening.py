"""Release producer hardening (lane ``release-producer-hardening``).

Regressions for the producer defects found while attaching the v0.45.0
assets and in the Ф4 engine wave — one class per defect:

  A. ``lib_release.sh`` log discipline — a helper's stdout is a RESULT the
     caller captures with ``$( )``; the cold-cache gitleaks bootstrap once
     returned log + checksum lines + the path (three lines) and bash
     executed that as a command name (rc=127). Two stdout polluters:
     ``_log`` and ``sha256sum --check``.
  B. chain fetch — ``browser_download_url`` 404s on a private repo; the
     fetch goes through the API asset URL (octet-stream + Bearer), the
     signed-URL hop is anonymous, the bytes are checked against the asset
     digest and the manifest's own tag.
  C. bytecode hygiene — importing the payload engine used to leave
     ``.pyc`` files in the staging payload (a rebuild from the same staging
     shipped them); now ``sys.dont_write_bytecode`` + a pre-zip guard.
  D. temp dirs — ``tmpdir_make`` was called inside ``$( )`` so the cleanup
     registration died with the subshell and the EXIT trap cleaned nothing.
  E. chain arguments were not forwarded by the wrapper / orchestrator.
  F. the post-verify proved the digest contour only — a green run did not
     mean an installable zip. ``payload_engine_check.py`` now runs the
     engine FROM the unpacked payload (install --dry-run x3 profiles, lock
     --check, verify). The engine side of #113 (``installer/profiles/``
     importing modules that are not in the payload) was fixed by the
     Ф4-S1 slice — the real-tree leg below runs GREEN since then.
  G. attach transport — the attach script talked to the API through bare
     urllib, which follows redirects implicitly and forwards the
     Authorization header to the 302 target (a signed URL on ANOTHER
     host): the release token leaked across the hop. Hardened to the
     release_assets.py doctrine (class G below).

Discipline: no network (stubs, fakes, loopback-free mocks), every producer
CLI runs in a fresh interpreter, temp dirs are test-local (``TMPDIR``),
nothing is published. Secret-shaped strings in fixtures are placeholders.
"""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import textwrap
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts" / "release"
LIB = SCRIPTS / "lib_release.sh"
PY = sys.executable

COMMIT_40HEX = "b" * 40
FIXED_EPOCH = 315532800  # 1980-01-01Z — fixture zip mtime (commit is not a git object)


def run_cmd(argv: list[str], *, env: dict[str, str] | None = None, cwd: Path | None = None,
            timeout: int = 300) -> subprocess.CompletedProcess:
    """Run a command with a scrubbed-by-default environment overlay."""
    return subprocess.run(argv, capture_output=True, text=True, env=env,
                          cwd=str(cwd or ROOT), timeout=timeout)


def hermetic_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Environment for producer CLIs: no release credentials reach a test.

    ``GH_TOKEN_FILE`` points at a path that does not exist, so the
    credential-store fallback can never pick up the desk's real token, and
    the token env vars are dropped. ``GCW_RELEASE_API_BASE`` targets a dead
    loopback port: a REST fetch fails fast and deterministically offline.
    """
    env = {k: v for k, v in os.environ.items()
           if k not in ("GCW_RELEASE_TOKEN", "GH_TOKEN", "GITHUB_TOKEN", "GCW_RELEASE_REPO")}
    env["GH_TOKEN_FILE"] = "/nonexistent/gh_token-for-tests"
    env.setdefault("GCW_RELEASE_API_BASE", "http://127.0.0.1:9")
    env.update(extra or {})
    return env


# ── shared fixture helpers (mirrors test_release_producer.py) ────────────────


def write_canon(payload: Path) -> None:
    canon = payload / "canon"
    canon.mkdir(parents=True, exist_ok=True)
    registry = canon / "registry.md"
    registry.write_text(
        "# GCW canon registry\n\n"
        "### CR-001\n\n"
        "Rule: producer tests pin the canon gate.\n"
        "Scope: tests. Status: active. Always-on: true. Class: M.\n\n",
        encoding="utf-8")
    reg_sha = hashlib.sha256(registry.read_bytes()).hexdigest()
    (canon / "manifest.json").write_text(
        json.dumps({"sha256": reg_sha, "updated": "2026-11-24T00:00:00Z"}, indent=2) + "\n",
        encoding="utf-8")


def make_payload(p: Path) -> Path:
    """Minimal hub tree: one skill + one agent + canon (no engine package)."""
    skill = p / "skills" / "demo-skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: demo-skill\n"
        "description: (GCW) demo skill for producer fixtures\n"
        "user-invocable: false\n"
        "kind: skill\n"
        "version: 1.2.3\n---\n\nbody\n", encoding="utf-8")
    agents = p / "agents"
    agents.mkdir(parents=True)
    (agents / "demo-agent.agent.md").write_text(
        "---\nname: \"GCW: Demo Agent\"\n"
        "description: demo agent for producer fixtures\n"
        "kind: agent\n"
        "version: 0.2.0\n---\n\nbody\n", encoding="utf-8")
    write_canon(p)
    return p


@pytest.fixture
def payload(tmp_path: Path) -> Path:
    return make_payload(tmp_path / "payload")


def build_zip(payload: Path, out: Path, tag: str, env: dict[str, str] | None = None,
              repo: Path | None = None) -> subprocess.CompletedProcess:
    out.mkdir(parents=True, exist_ok=True)
    return run_cmd([PY, "-I", str(SCRIPTS / "build_release_zip.py"),
                    "--payload", str(payload), "--out", str(out), "--tag", tag,
                    "--commit", COMMIT_40HEX, "--source-date-epoch", str(FIXED_EPOCH),
                    *(["--repo", str(repo)] if repo else [])], env=env)


def gen_manifest(payload: Path, zip_path: Path, out: Path, tag: str, *extra: str,
                 env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    # the manifest pins created_at to the same fixed epoch as the zip helper
    # above (defect #8: a fixture commit is not a git object — the epoch must
    # be pinned explicitly, same doctrine as build_release_zip)
    return run_cmd([PY, "-I", str(SCRIPTS / "generate_digest_manifest.py"),
                    "--payload", str(payload), "--zip", str(zip_path),
                    "--out-dir", str(out), "--tag", tag, "--commit", COMMIT_40HEX,
                    "--source-date-epoch", str(FIXED_EPOCH), *extra],
                   env=env)


# ===========================================================================
# A. lib_release.sh — stdout of a captured helper is a RESULT, never a log
# ===========================================================================

# The probe reproduces exactly what secret_scan.sh does:
#   GITLEAKS_BIN="$(bootstrap_gitleaks "$STAGING")"
# against a COLD cache, with the pin re-pointed at a local fake release so
# the real bootstrap code path (download → checksum → extract → re-verify)
# runs offline. ``curl`` is a stand-in that serves file:// URLs only.
COLD_PROBE = r'''
set -euo pipefail
LIB_DIR="$1"; STATE="$2"; REL="$3"; PIN="${4:-}"
export GCW_STATE_ROOT="${STATE}"        # BEFORE source: GCW_TOOLS_DIR is computed at source time
source "${LIB_DIR}/lib_release.sh"
GITLEAKS_VERSION="9.9.9"
[ -n "$PIN" ] || PIN="$(sha256sum "${REL}/v9.9.9/gitleaks_9.9.9_linux_x64.tar.gz" | cut -d' ' -f1)"
GITLEAKS_SHA256="$PIN"
export GITLEAKS_URL_BASE="file://${REL}"
export PATH="$(dirname "${REL}")/curlbin:${PATH}"
STAGING="$(mktemp -d)"
set +e
OUT="$(bootstrap_gitleaks "${STAGING}")"
rc=$?
set -e
printf '%s' "$OUT"                                   # the captured result, verbatim
printf 'RC=%s\n' "$rc" >&2
if [ "$rc" -eq 0 ]; then
  set +e
  "$OUT" version >/dev/null 2>&1                     # what secret_scan.sh does next
  printf 'EXEC_RC=%s\n' "$?" >&2
  set -e
fi
'''

FAKE_CURL = r'''#!/usr/bin/env bash
# stand-in for curl: serves file:// URLs only (offline tests)
url="${!#}"
out=""
while [ $# -gt 1 ]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    *) shift ;;
  esac
done
case "$url" in
  file://*) cp -- "${url#file://}" "$out" ;;
  *) echo "fake curl: only file:// is served" >&2; exit 1 ;;
esac
'''


@pytest.fixture
def fake_gitleaks_release(tmp_path: Path) -> Path:
    """A local "gitleaks 9.9.9 release": tarball + checksums + fake curl.

    Returns the release root; the lib is re-pinned to it by the probe
    (version, sha256, URL base) so the pinned-bootstrap logic runs for real.
    """
    rel = tmp_path / "fake-release"
    pack = tmp_path / "pack"
    rel.mkdir()
    pack.mkdir()
    (pack / "gitleaks").write_text("#!/usr/bin/env bash\necho \"9.9.9\"\n", encoding="utf-8")
    (pack / "gitleaks").chmod(0o755)
    (rel / "v9.9.9").mkdir()
    tgz = rel / "v9.9.9" / "gitleaks_9.9.9_linux_x64.tar.gz"
    with tarfile.open(tgz, "w:gz") as tf:
        tf.add(pack / "gitleaks", arcname="gitleaks")
    (rel / "v9.9.9" / "gitleaks_9.9.9_checksums.txt").write_text(
        f"{hashlib.sha256(tgz.read_bytes()).hexdigest()}  {tgz.name}\n", encoding="utf-8")
    curlbin = tmp_path / "curlbin"
    curlbin.mkdir()
    (curlbin / "curl").write_text(FAKE_CURL, encoding="utf-8")
    (curlbin / "curl").chmod(0o755)
    return rel


def cold_bootstrap(tmp_path: Path, rel: Path, state: Path, pin: str = "") -> subprocess.CompletedProcess:
    probe = tmp_path / "cold_probe.sh"
    probe.write_text(COLD_PROBE, encoding="utf-8")
    # arg 1 is the LIB DIR (the probe sources "${LIB_DIR}/lib_release.sh")
    return run_cmd(["bash", str(probe), str(LIB.parent), str(state), str(rel), pin])


class TestA_LogDiscipline:
    """(a) cold-cache bootstrap: the captured value is the binary path only."""

    def test_cold_cache_bootstrap_stdout_is_exactly_the_binary_path(
            self, tmp_path: Path, fake_gitleaks_release: Path) -> None:
        state = tmp_path / "state"          # cold: nothing cached
        rc = cold_bootstrap(tmp_path, fake_gitleaks_release, state)
        out = rc.stdout.rstrip("\n")
        assert "\nRC=0\n" in f"\n{rc.stderr}", rc.stdout + rc.stderr
        assert out.count("\n") == 0, f"stdout of the captured helper is polluted:\n{out!r}"
        assert out.endswith("/tools/gitleaks/9.9.9/gitleaks"), out
        assert out.startswith(str(state)), out
        # the bootstrapping log line is a LOG: stderr, never the captured result
        assert "bootstrapping gitleaks" in rc.stderr
        # what secret_scan.sh does with the captured value must now work
        assert "\nEXEC_RC=0\n" in f"\n{rc.stderr}", rc.stderr

    def test_cold_cache_checksum_mismatch_fails_loud_with_clean_stdout(
            self, tmp_path: Path, fake_gitleaks_release: Path) -> None:
        bad_pin = hashlib.sha256(b"not the tarball").hexdigest()
        rc = cold_bootstrap(tmp_path, fake_gitleaks_release, tmp_path / "state", bad_pin)
        assert rc.stdout == "", f"FAILED line leaked into the captured stdout:\n{rc.stdout}"
        assert "CHECKSUM MISMATCH" in rc.stderr
        assert "FAILED" in rc.stderr  # the coreutils per-file verdict is a log, not a result
        assert "\nRC=2\n" in f"\n{rc.stderr}"
        # nothing was installed into the tool cache
        assert not (tmp_path / "state" / "tools" / "gitleaks" / "9.9.9" / "gitleaks").exists()

    def test_warm_cache_path_is_unchanged(self, tmp_path: Path, fake_gitleaks_release: Path) -> None:
        state = tmp_path / "state"
        first = cold_bootstrap(tmp_path, fake_gitleaks_release, state)
        assert "\nEXEC_RC=0\n" in f"\n{first.stderr}", first.stderr
        warm = cold_bootstrap(tmp_path, fake_gitleaks_release, state)
        assert warm.stdout.rstrip("\n") == first.stdout.rstrip("\n")
        assert warm.stdout.count("\n") == 0
        assert "\nEXEC_RC=0\n" in f"\n{warm.stderr}"

    def test_gitleaks_bin_override_still_pinned(self, tmp_path: Path) -> None:
        """GITLEAKS_BIN override: version must equal the pin or the gate fails."""
        fake = tmp_path / "gitleaks"
        fake.write_text("#!/usr/bin/env bash\necho \"7.0.0\"\n", encoding="utf-8")
        fake.chmod(0o755)
        probe = tmp_path / "override.sh"
        probe.write_text(textwrap.dedent("""
            set -euo pipefail
            source "$1"
            export GITLEAKS_BIN="$2"
            OUT="$(bootstrap_gitleaks /nonexistent)"
            printf '%s' "$OUT"
        """).lstrip(), encoding="utf-8")
        rc = run_cmd(["bash", str(probe), str(LIB), str(fake)])
        assert rc.stdout == ""
        assert "pin mismatch" in rc.stderr

    @pytest.mark.parametrize("helper", ["_log", "gate_start", "gate_pass"])
    def test_log_helpers_never_write_stdout(self, helper: str) -> None:
        """Class rule: every log helper writes to stderr only."""
        probe = f'source "{LIB}"; {helper} X "title here"\n'
        rc = run_cmd(["bash", "-c", probe])
        assert rc.returncode == 0, rc.stderr
        assert rc.stdout == "", rc.stdout
        assert "[release-job]" in rc.stderr


# ===========================================================================
# D. temp dirs — the registration survives, the trap really cleans
# ===========================================================================

def bash_probe(tmp_path: Path, body: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    script = tmp_path / "probe.sh"
    script.write_text(textwrap.dedent(body).lstrip().replace("@LIB@", str(LIB)), encoding="utf-8")
    return run_cmd(["bash", str(script)], env=hermetic_env(env))


@pytest.fixture
def local_tmpdir(tmp_path: Path) -> Path:
    """Test-local TMPDIR: the lib creates its temp dirs here, never in /tmp."""
    t = tmp_path / "tmp"
    t.mkdir()
    return t


def leftovers(t: Path) -> list[str]:
    return sorted(p.name for p in t.glob("gcw-release.*"))


def probe_env(local_tmpdir: Path) -> dict[str, str]:
    return {"TMPDIR": str(local_tmpdir)}


# A stand-in for the pinned scanner: `version` answers the pin, `dir ...`
# writes a REDACTED report and exits with the configured verdict.
FAKE_GITLEAKS_OK = r'''#!/usr/bin/env bash
[ "$1" = "version" ] && { echo "8.30.1"; exit 0; }
exit 0
'''
FAKE_GITLEAKS_LEAK = r'''#!/usr/bin/env bash
[ "$1" = "version" ] && { echo "8.30.1"; exit 0; }
report=""
while [ $# -gt 1 ]; do
  case "$1" in
    --report-path) report="$2"; shift 2 ;;
    *) shift ;;
  esac
done
printf '%s' '[{"RuleID":"generic-api-key","File":"skills/demo-skill/SKILL.md","StartLine":7,"Secret":"REDACTED","Match":"REDACTED"}]' > "$report"
exit 1
'''


def fake_gitleaks(tmp_path: Path, body: str = FAKE_GITLEAKS_OK) -> Path:
    binp = tmp_path / "gitleaks"
    binp.write_text(body, encoding="utf-8")
    binp.chmod(0o755)
    return binp


class TestD_TempDirs:
    """(d) `X="$(tmpdir_make)"` lost the registration in the subshell."""

    def test_registers_in_caller_shell_and_cleans_on_exit(self, tmp_path: Path, local_tmpdir: Path) -> None:
        rc = bash_probe(tmp_path, """
            set -euo pipefail
            source "@LIB@"
            tmpdir_make WORK
            echo "$WORK"
            [ -d "$WORK" ] || exit 9
            [ "$(stat -c %a "$WORK")" = "700" ] || exit 8
            exit 7                                   # the script's own verdict
        """, probe_env(local_tmpdir))
        assert rc.returncode == 7, rc.stderr          # cleanup never masks the verdict
        work = Path(rc.stdout.strip())
        assert str(local_tmpdir) in str(work)
        assert not work.exists(), "temp dir survived the exit"

    def test_cleans_every_dir_on_set_e_failure(self, tmp_path: Path, local_tmpdir: Path) -> None:
        listing = tmp_path / "made.txt"
        rc = bash_probe(tmp_path, f"""
            set -euo pipefail
            source "@LIB@"
            tmpdir_make A
            tmpdir_make B
            printf '%s\\n' "$A" "$B" > "{listing}"
            false                                   # a gate failing mid-run
        """, probe_env(local_tmpdir))
        assert rc.returncode == 1, rc.stderr
        made = [Path(x) for x in listing.read_text().split()]
        assert len(made) == 2 and all(not p.exists() for p in made), made
        assert leftovers(local_tmpdir) == []

    def test_capture_form_is_refused(self, tmp_path: Path, local_tmpdir: Path) -> None:
        """The old call shape `X="$(tmpdir_make)"` must fail loud, not leak."""
        rc = bash_probe(tmp_path, """
            set -euo pipefail
            source "@LIB@"
            WORK="$(tmpdir_make)"
            echo "unreachable: $WORK"
        """, probe_env(local_tmpdir))
        assert rc.returncode == 2, rc.stderr
        assert "exactly one argument" in rc.stderr
        assert "unreachable" not in rc.stdout

    def test_no_script_uses_the_capture_form(self) -> None:
        """Static guard: every producer shell script registers in its own shell
        (comments that quote the anti-pattern are not code)."""
        for sh in sorted(SCRIPTS.glob("*.sh")):
            code = [ln for ln in sh.read_text(encoding="utf-8").splitlines()
                    if not ln.lstrip().startswith("#")]
            bad = [ln for ln in code if "$(tmpdir_make" in ln]
            assert not bad, f"{sh.name} captures tmpdir_make output: {bad}"
        for name, var in (("release_job.sh", "WORK"), ("secret_scan.sh", "STAGING"),
                          ("release_rehearsal.sh", "WORK")):
            assert f"tmpdir_make {var}" in (SCRIPTS / name).read_text(encoding="utf-8"), name

    def test_real_path_through_symlinked_tmpdir(self, tmp_path: Path) -> None:
        real = tmp_path / "real-tmp"
        real.mkdir()
        link = tmp_path / "link-tmp"
        link.symlink_to(real, target_is_directory=True)
        rc = bash_probe(tmp_path, """
            set -euo pipefail
            source "@LIB@"
            tmpdir_make WORK
            echo "$WORK"
        """, {"TMPDIR": str(link)})
        assert rc.returncode == 0, rc.stderr
        work = rc.stdout.strip()
        assert work.startswith(str(real)), work       # physical path, no symlink component
        assert not Path(work).exists()
        assert leftovers(real) == []

    @staticmethod
    def _foreground_child_execd(pid: int, timeout: float = 5.0) -> bool:
        """True once the shell sits in its foreground wait (child `sleep` exec'd).

        Not cosmetic: with an EXIT trap installed, bash 5.x loses a
        terminating signal that lands in the narrow window while the
        foreground command is being forked (measured: 3/60 on a plain
        `trap 'true' EXIT; sleep 30` script, 0/60 once `sleep` is exec'd).
        A test that kills inside that window races bash, not the lib.
        """
        import time

        children_file = Path(f"/proc/{pid}/task/{pid}/children")
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                for child in children_file.read_text().split():
                    if Path(f"/proc/{child}/comm").read_text().strip() == "sleep":
                        return True
            except OSError:
                pass
            time.sleep(0.005)
        return False

    def test_kill_routes_through_cleanup(self, tmp_path: Path, local_tmpdir: Path) -> None:
        """A killed gate still cleans up: bash runs the EXIT trap on a fatal
        signal. The signal goes to the process group (what Ctrl-C and a job
        runner's kill do); the child `sleep` must die with the shell or the
        inherited pipes would keep this test waiting on it."""
        import os
        import signal
        import time

        script = tmp_path / "sleeper.sh"
        script.write_text(textwrap.dedent("""
            set -euo pipefail
            source "@LIB@"
            tmpdir_make WORK
            echo "$WORK"
            sleep 30
        """).lstrip().replace("@LIB@", str(LIB)), encoding="utf-8")
        proc = subprocess.Popen(["bash", str(script)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, env=hermetic_env(probe_env(local_tmpdir)),
                                start_new_session=True)
        try:
            assert proc.stdout is not None
            work = Path(proc.stdout.readline().strip())
            deadline = time.time() + 5
            while not work.is_dir() and time.time() < deadline:
                time.sleep(0.05)
            assert work.is_dir()
            assert self._foreground_child_execd(proc.pid), "the probe never reached its foreground wait"
            os.killpg(proc.pid, signal.SIGTERM)      # -15 == the shell's 128+15
            proc.wait(timeout=10)
            assert proc.returncode in (-15, 143), (proc.returncode, proc.stderr.read())
            assert not work.exists(), "temp dir survived a SIGTERM"
            assert leftovers(local_tmpdir) == []
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)

    def test_previous_exit_trap_runs_after_cleanup(self, tmp_path: Path, local_tmpdir: Path) -> None:
        rc = bash_probe(tmp_path, """
            set -euo pipefail
            X=42
            trap 'echo "prev handler ran: $X"' EXIT
            source "@LIB@"
            tmpdir_make WORK
            echo "$WORK"
            exit 5
        """, probe_env(local_tmpdir))
        assert rc.returncode == 5, rc.stderr
        lines = rc.stdout.splitlines()
        assert "prev handler ran: 42" in lines, rc.stdout
        assert not Path(lines[0]).exists()

    def test_previous_exit_trap_may_keep_its_own_exit_code(self, tmp_path: Path, local_tmpdir: Path) -> None:
        rc = bash_probe(tmp_path, """
            set -euo pipefail
            trap 'exit 3' EXIT
            source "@LIB@"
            tmpdir_make WORK
            echo "$WORK"
        """, probe_env(local_tmpdir))
        assert rc.returncode == 3, rc.stderr
        assert not Path(rc.stdout.strip()).exists()

    def test_secret_scan_cleans_its_staging(self, tmp_path: Path, payload: Path, local_tmpdir: Path) -> None:
        env = hermetic_env({"TMPDIR": str(local_tmpdir), "GITLEAKS_BIN": str(fake_gitleaks(tmp_path))})
        rc = run_cmd(["bash", str(SCRIPTS / "secret_scan.sh"), "--path", str(payload)], env=env)
        assert rc.returncode == 0, rc.stdout + rc.stderr
        assert "GATE 4/secret-scan: PASS" in rc.stderr
        assert leftovers(local_tmpdir) == []

    def test_secret_scan_failure_prints_redacted_findings_and_still_cleans(
            self, tmp_path: Path, payload: Path, local_tmpdir: Path) -> None:
        """With a working trap the report file is gone on exit — the redacted
        rule/file/line list must be in the job log, and no match text ever."""
        env = hermetic_env({"TMPDIR": str(local_tmpdir),
                            "GITLEAKS_BIN": str(fake_gitleaks(tmp_path, FAKE_GITLEAKS_LEAK))})
        rc = run_cmd(["bash", str(SCRIPTS / "secret_scan.sh"), "--path", str(payload)], env=env)
        assert rc.returncode == 1, rc.stdout + rc.stderr
        assert "leaks detected: 1 finding(s)" in rc.stderr
        assert "generic-api-key  skills/demo-skill/SKILL.md:7" in rc.stderr
        assert "REDACTED" not in rc.stderr and "Secret" not in rc.stderr
        assert leftovers(local_tmpdir) == []      # the report died with its staging dir

    def test_fixture_job_leaves_no_temp_dir(self, tmp_path: Path, payload: Path, local_tmpdir: Path) -> None:
        """The reported symptom: one `release_job.sh --fixture` run used to
        leave three gcw-release.* dirs behind (job WORK, scan STAGING,
        rehearsal WORK) while logging "self-cleans"."""
        fixture = tmp_path / "fixture-payload"
        shutil.copytree(payload, fixture)
        env = hermetic_env({"TMPDIR": str(local_tmpdir), "GITLEAKS_BIN": str(fake_gitleaks(tmp_path))})
        rc = run_cmd(["bash", str(SCRIPTS / "release_job.sh"), "--fixture", str(fixture),
                      "--tag", "v0.0.0-fixture", "--commit", "0" * 40], env=env)
        assert rc.returncode == 0, rc.stdout + rc.stderr
        assert "fixture pipeline green" in rc.stderr
        assert leftovers(local_tmpdir) == []


# ===========================================================================
# C. bytecode hygiene — the staging payload stays pristine
# ===========================================================================

def pyc_files(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in root.rglob("*")
                  if p.is_file() and p.suffix in (".pyc", ".pyo"))


def pycache_dirs(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in root.rglob("__pycache__") if p.is_dir())


@pytest.fixture
def engine_payload(tmp_path: Path) -> Path:
    """A staging payload that carries the REAL engine package, as a release
    does — the tree step 6b imports the engine from."""
    p = make_payload(tmp_path / "payload")
    shutil.copytree(ROOT / "installer", p / "installer",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
    return p


class TestC_BytecodeHygiene:
    """(c) importing the engine from the payload left .pyc in the staging tree."""

    def test_manifest_generation_leaves_no_bytecode_in_staging(self, engine_payload: Path, tmp_path: Path) -> None:
        out = tmp_path / "out"
        rc = build_zip(engine_payload, out, "v9.4.0", env=hermetic_env())
        assert rc.returncode == 0, rc.stdout + rc.stderr
        assert "NOTICE" not in rc.stderr                      # the payload's own engine, no fallback
        rc = gen_manifest(engine_payload, out / "v9.4.0.zip", out, "v9.4.0", env=hermetic_env())
        assert rc.returncode == 0, rc.stdout + rc.stderr
        assert "NOTICE" not in rc.stderr, rc.stderr           # proves the engine ran FROM the payload
        assert pyc_files(engine_payload) == [], pyc_files(engine_payload)
        assert pycache_dirs(engine_payload) == [], pycache_dirs(engine_payload)

    def test_rebuild_from_the_same_staging_is_byte_identical(self, engine_payload: Path, tmp_path: Path) -> None:
        """The VG-13 property at the producer level: zip → manifest (engine
        imported from staging) → zip again from the SAME staging."""
        out1, out2 = tmp_path / "out1", tmp_path / "out2"
        assert build_zip(engine_payload, out1, "v9.4.1", env=hermetic_env()).returncode == 0
        assert gen_manifest(engine_payload, out1 / "v9.4.1.zip", out1, "v9.4.1",
                            env=hermetic_env()).returncode == 0
        rc = build_zip(engine_payload, out2, "v9.4.1", env=hermetic_env())
        assert rc.returncode == 0, rc.stdout + rc.stderr
        assert (out1 / "v9.4.1.zip").read_bytes() == (out2 / "v9.4.1.zip").read_bytes()

    def test_validator_payload_leg_leaves_no_bytecode_in_staging(
            self, engine_payload: Path, tmp_path: Path) -> None:
        """`validate_digest_manifest.py --payload` is the second vector: it
        imports the engine from the staging tree too."""
        out = tmp_path / "out"
        assert build_zip(engine_payload, out, "v9.4.2", env=hermetic_env()).returncode == 0
        assert gen_manifest(engine_payload, out / "v9.4.2.zip", out, "v9.4.2",
                            env=hermetic_env()).returncode == 0
        rc = run_cmd([PY, "-I", str(SCRIPTS / "validate_digest_manifest.py"),
                      "--manifest", str(out / "v9.4.2.digest-manifest.json"),
                      "--payload", str(engine_payload)], env=hermetic_env())
        assert rc.returncode == 0, rc.stdout + rc.stderr
        assert pyc_files(engine_payload) == [] and pycache_dirs(engine_payload) == []

    @pytest.mark.parametrize("junk", [
        "installer/__pycache__/index.cpython-312.pyc",   # what an engine import leaves behind
        "installer/__pycache__",                          # an emptied cache dir is noise too
        "skills/demo-skill/body.pyo",
    ])
    def test_zip_build_refuses_bytecode_in_staging(self, payload: Path, tmp_path: Path, junk: str) -> None:
        target = payload / junk
        if junk.endswith(".pyc") or junk.endswith(".pyo"):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"\x00not-python-bytecode")
        else:
            target.mkdir(parents=True)
        out = tmp_path / "out"
        rc = build_zip(payload, out, "v9.4.3", env=hermetic_env())
        assert rc.returncode != 0, rc.stdout
        assert "bytecode cache" in rc.stdout + rc.stderr
        assert not (out / "v9.4.3.zip").exists(), "a zip was written from a dirty staging tree"

    def test_clean_staging_still_builds(self, payload: Path, tmp_path: Path) -> None:
        rc = build_zip(payload, tmp_path / "out", "v9.4.4", env=hermetic_env())
        assert rc.returncode == 0, rc.stdout + rc.stderr

    def test_find_bytecode_reports_sorted_without_duplicates(self, tmp_path: Path) -> None:
        import importlib.util

        spec = importlib.util.spec_from_file_location("release_assets_hardening", SCRIPTS / "release_assets.py")
        assert spec and spec.loader
        ra = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ra)
        (tmp_path / "installer" / "__pycache__").mkdir(parents=True)
        (tmp_path / "installer" / "__pycache__" / "a.cpython-312.pyc").write_bytes(b"x")
        (tmp_path / "installer" / "__pycache__" / "b.cpython-312.pyc").write_bytes(b"x")
        (tmp_path / "installer" / "__init__.py").write_text("", encoding="utf-8")
        (tmp_path / "keep.md").write_text("payload", encoding="utf-8")
        assert ra.find_bytecode(tmp_path) == ["installer/__pycache__/"]
        (tmp_path / "stray.pyc").write_bytes(b"x")
        assert ra.find_bytecode(tmp_path) == ["installer/__pycache__/", "stray.pyc"]


# ===========================================================================
# E. chain arguments reach the manifest generator through both layers
# ===========================================================================

RECORDING_PYTHON = r'''#!/usr/bin/env bash
# test shim: record the argv of every `python3 …` call (one tab-separated
# line per call), then run the real interpreter
{ printf 'ARGV'; printf '\t%s' "$@"; printf '\n'; } >> "${GCW_TEST_ARGV_LOG}"
exec "@REAL_PYTHON3@" "$@"
'''


def recording_shim(tmp_path: Path) -> tuple[dict[str, str], Path]:
    """PATH overlay with the recording python3 shim + (env overlay, argv log)."""
    real = shutil.which("python3")
    assert real, "python3 must be on PATH"
    shim = tmp_path / "shim"
    shim.mkdir(exist_ok=True)
    (shim / "python3").write_text(RECORDING_PYTHON.replace("@REAL_PYTHON3@", real), encoding="utf-8")
    (shim / "python3").chmod(0o755)
    log = tmp_path / "argv.log"
    return {"PATH": f"{shim}:{os.environ['PATH']}", "GCW_TEST_ARGV_LOG": str(log)}, log


def generator_argv(log: Path) -> list[list[str]]:
    """Recorded argv of every generate_digest_manifest.py invocation."""
    calls = [ln[len("ARGV"):].split("\t")[1:] for ln in log.read_text().splitlines() if ln.startswith("ARGV")]
    return [c for c in calls if any(a.endswith("generate_digest_manifest.py") for a in c)]


class TestE_ChainPassthrough:
    """(e) build_release_assets.sh and release_job.sh answered `usage` (rc=2)
    to the chain arguments — through the wrapper a manifest could never
    carry anything but chain = nulls."""

    @staticmethod
    def _previous(payload: Path, tmp_path: Path) -> Path:
        """A first release to chain from (its manifest names tag v9.5.0)."""
        out = tmp_path / "prev-release"
        assert build_zip(payload, out, "v9.5.0", env=hermetic_env()).returncode == 0
        rc = gen_manifest(payload, out / "v9.5.0.zip", out, "v9.5.0", env=hermetic_env())
        assert rc.returncode == 0, rc.stdout + rc.stderr
        return out / "v9.5.0.digest-manifest.json"

    @staticmethod
    def _scanned(payload: Path, tmp_path: Path) -> Path:
        """Payload staging as step 4 leaves it (marker present), scanned by nobody."""
        staging = tmp_path / "staging"
        shutil.copytree(payload, staging)
        (staging / ".release-scan-done").write_text("", encoding="utf-8")
        return staging

    def _wrapper(self, staging: Path, out: Path, tag: str, *chain: str,
                 env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        return run_cmd(["bash", str(SCRIPTS / "build_release_assets.sh"),
                        "--payload", str(staging), "--out", str(out), "--tag", tag,
                        "--commit", COMMIT_40HEX, *chain],
                       env=hermetic_env({"GCW_SOURCE_DATE_EPOCH": str(FIXED_EPOCH), **(env or {})}))

    def test_wrapper_forwards_chain_from(self, payload: Path, tmp_path: Path) -> None:
        prev = self._previous(payload, tmp_path)
        out = tmp_path / "out"
        rc = self._wrapper(self._scanned(payload, tmp_path), out, "v9.5.1", "--chain-from", str(prev))
        assert rc.returncode == 0, rc.stdout + rc.stderr
        chain = json.loads((out / "v9.5.1.digest-manifest.json").read_text())["chain"]
        assert chain == {"previous_tag": "v9.5.0",
                         "previous_manifest_sha256": hashlib.sha256(prev.read_bytes()).hexdigest()}

    def test_wrapper_forwards_label_and_repo_verbatim(self, payload: Path, tmp_path: Path) -> None:
        """--chain-repo only matters for the REST leg; what the wrapper owes is
        a verbatim argv — proven with a recording python3 shim."""
        prev = self._previous(payload, tmp_path)
        overlay, log = recording_shim(tmp_path)
        out = tmp_path / "out"
        rc = self._wrapper(self._scanned(payload, tmp_path), out, "v9.5.2",
                           "--chain-from", str(prev), "--chain-previous-tag", "v9.5.0",
                           "--chain-repo", "example-owner/example-repo", env=overlay)
        assert rc.returncode == 0, rc.stdout + rc.stderr
        gen = generator_argv(log)
        assert len(gen) == 1, log.read_text()
        argv = gen[0]
        want = ["--chain-from", str(prev), "--chain-previous-tag", "v9.5.0",
                "--chain-repo", "example-owner/example-repo"]
        i = argv.index(want[0])
        assert argv[i:i + len(want)] == want, argv
        # the labelled chain landed in the manifest too
        chain = json.loads((out / "v9.5.2.digest-manifest.json").read_text())["chain"]
        assert chain["previous_tag"] == "v9.5.0"

    @pytest.mark.parametrize("chain, msg", [
        (("--chain-from", "/nonexistent/previous.json"), "previous manifest not found"),
        (("--chain-previous-tag", "not a tag!"), "malformed tag"),
        (("--chain-repo", "no-slash"), "expected OWNER/NAME"),
    ])
    def test_wrapper_rejects_bad_chain_args_before_building(
            self, payload: Path, tmp_path: Path, chain: tuple, msg: str) -> None:
        """Validated up-front: nothing is written to --out, so a re-run is
        not blocked by a half-built zip."""
        out = tmp_path / "out"
        rc = self._wrapper(self._scanned(payload, tmp_path), out, "v9.5.3", *chain)
        assert rc.returncode == 2, rc.stdout + rc.stderr
        assert msg in rc.stderr
        assert not out.exists() or list(out.iterdir()) == [], "something was built before the refusal"

    def test_wrapper_without_chain_args_keeps_nulls(self, payload: Path, tmp_path: Path) -> None:
        out = tmp_path / "out"
        rc = self._wrapper(self._scanned(payload, tmp_path), out, "v9.5.4")
        assert rc.returncode == 0, rc.stdout + rc.stderr
        assert json.loads((out / "v9.5.4.digest-manifest.json").read_text())["chain"] == {
            "previous_tag": None, "previous_manifest_sha256": None}

    def _fixture_job(self, tmp_path: Path, *extra: str,
                     env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        fixture = tmp_path / "fixture-payload"
        if not fixture.exists():
            make_payload(fixture)
        tmp = tmp_path / "tmp"
        tmp.mkdir(exist_ok=True)
        return run_cmd(["bash", str(SCRIPTS / "release_job.sh"), "--fixture", str(fixture),
                        "--tag", "v0.0.0-fixture", "--commit", "0" * 40, *extra],
                       env=hermetic_env({"TMPDIR": str(tmp), "GITLEAKS_BIN": str(fake_gitleaks(tmp_path)),
                                         **(env or {})}))

    def test_orchestrator_fixture_forwards_chain_from(self, payload: Path, tmp_path: Path) -> None:
        """Both layers in one run: orchestrator → build wrapper → generator.
        The job's workdir is temp and really cleaned now, so the proof is
        the generator argv the orchestrator ended up invoking."""
        prev = self._previous(payload, tmp_path)
        overlay, log = recording_shim(tmp_path)
        rc = self._fixture_job(tmp_path, "--chain-from", str(prev), "--chain-previous-tag", "v9.5.0",
                               env=overlay)
        assert rc.returncode == 0, rc.stdout + rc.stderr
        gen = generator_argv(log)
        assert len(gen) == 1, log.read_text()
        assert ["--chain-from", str(prev), "--chain-previous-tag", "v9.5.0"] == gen[0][-4:], gen[0]
        assert "fixture pipeline green" in rc.stderr

    def test_orchestrator_rejects_missing_chain_file_before_any_step(self, tmp_path: Path) -> None:
        rc = self._fixture_job(tmp_path, "--chain-from", "/nonexistent/previous.json")
        assert rc.returncode == 2, rc.stdout + rc.stderr
        assert "previous manifest not found" in rc.stderr
        assert "FIXTURE MODE" not in rc.stderr          # refused before the pipeline started

    def test_orchestrator_usage_is_the_usage_text(self) -> None:
        rc = run_cmd(["bash", str(SCRIPTS / "release_job.sh")])
        assert rc.returncode == 2
        assert "Usage (real):" in rc.stderr and "[--chain-from <previous-manifest>]" in rc.stderr
        assert "LIB_DIR=" not in rc.stderr and "shellcheck" not in rc.stderr


# ===========================================================================
# B. chain fetch — API asset URL, explicit redirect, anonymous signed hop
# ===========================================================================

REPO_B, TAG_B = "example-owner/example-repo", "v0.44.0"
# Placeholder token for the chain-fetch tests. Short on purpose: the header
# format under test is "Bearer <token>" and the token's length is irrelevant,
# while the public-readiness gate (make verify) flags any `Bearer` followed by
# 20+ token characters in tracked content as a credential literal.
TOKEN_B = "unit-test-token"
MANIFEST_B = (json.dumps({"format": "gcw.digest-manifest/1", "tag": TAG_B,
                          "chain": {"previous_tag": None, "previous_manifest_sha256": None}},
                         indent=2) + "\n").encode()
# the signed URL's query IS its credential — a placeholder here, a secret in life
SIGNED_B = "https://signed.example.invalid/gcw/v0.44.0.digest-manifest.json?X-Amz-Signature=PLACEHOLDER"
BROWSER_URL_B = (f"https://example.invalid/{REPO_B}/releases/download/{TAG_B}/{TAG_B}.digest-manifest.json")


@pytest.fixture
def ra():
    """A FRESH release_assets module per test — its transport seams
    (github_get / anonymous_get) are monkeypatched per test and must not leak."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("release_assets_under_test", SCRIPTS / "release_assets.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeGitHub:
    """An in-memory GitHub API of a PRIVATE repo. Records every request.

    Default table = the private-repo behaviour: the release lookup answers
    to a Bearer token, the asset API 302s to a signed URL for octet-stream,
    and the signed URL serves the bytes to anyone (it is pre-authenticated).
    """

    def __init__(self, ra, monkeypatch, *, release_status: int = 200, asset_status: int = 302,
                 location: str = SIGNED_B, body: bytes = MANIFEST_B, digest: str | None = None,
                 signed_status: int = 200, with_asset: bool = True) -> None:
        self.calls: list[tuple[str, str, dict | None]] = []
        self.release_status, self.asset_status = release_status, asset_status
        self.location, self.body, self.signed_status = location, body, signed_status
        self.digest = digest if digest is not None else "sha256:" + hashlib.sha256(body).hexdigest()
        self.with_asset = with_asset
        monkeypatch.setattr(ra, "github_get", self.github_get)
        monkeypatch.setattr(ra, "anonymous_get", self.anonymous_get)

    def github_get(self, url: str, headers: dict, timeout: int = 60) -> tuple[int, bytes, str]:
        self.calls.append(("api", url, dict(headers)))
        if "/releases/tags/" in url:
            if self.release_status != 200:
                return self.release_status, b'{"message":"Not Found"}', ""
            asset = {"id": 77, "name": f"{TAG_B}.digest-manifest.json",
                     "browser_download_url": BROWSER_URL_B, "digest": self.digest}
            release = {"id": 1, "draft": False, "tag_name": TAG_B, "assets": [asset] if self.with_asset else []}
            return 200, json.dumps(release).encode(), ""
        if "/releases/assets/77" in url:
            if self.asset_status in (301, 302, 303, 307, 308):
                return self.asset_status, b"", self.location
            return self.asset_status, self.body, ""
        raise AssertionError(f"unexpected API request: {url}")   # e.g. browser_download_url

    def anonymous_get(self, url: str, timeout: int = 60) -> tuple[int, bytes]:
        # takes no headers on purpose: nothing that could carry a credential
        self.calls.append(("signed", url, None))
        return self.signed_status, self.body

    def urls(self, kind: str) -> list[str]:
        return [u for k, u, _ in self.calls if k == kind]


class TestB_ChainFetch:
    """(b) browser_download_url 404s on a private repo — even with a token."""

    def test_fetch_goes_api_asset_url_then_anonymous_signed_hop(self, ra, monkeypatch) -> None:
        gh = FakeGitHub(ra, monkeypatch)
        data = ra.fetch_previous_manifest_bytes(REPO_B, TAG_B, TOKEN_B)
        assert data == MANIFEST_B
        # hop 1: release lookup, Bearer, JSON
        k1, u1, h1 = gh.calls[0]
        assert u1.endswith(f"/repos/{REPO_B}/releases/tags/{TAG_B}")
        assert h1["Authorization"] == f"Bearer {TOKEN_B}"
        # hop 2: the API ASSET url, Bearer + octet-stream (what triggers the 302)
        k2, u2, h2 = gh.calls[1]
        assert u2.endswith(f"/repos/{REPO_B}/releases/assets/77")
        assert h2["Authorization"] == f"Bearer {TOKEN_B}"
        assert h2["Accept"] == "application/octet-stream"
        # hop 3: the signed URL, exactly once, with no credential possible
        assert gh.urls("signed") == [SIGNED_B]
        assert gh.calls[2][2] is None

    def test_browser_download_url_is_never_requested(self, ra, monkeypatch) -> None:
        gh = FakeGitHub(ra, monkeypatch)
        ra.fetch_previous_manifest_bytes(REPO_B, TAG_B, TOKEN_B)
        requested = [u for _, u, _ in gh.calls]
        assert BROWSER_URL_B not in requested
        assert not any("/releases/download/" in u for u in requested), requested

    def test_direct_200_needs_no_signed_hop(self, ra, monkeypatch) -> None:
        gh = FakeGitHub(ra, monkeypatch, asset_status=200)
        assert ra.fetch_previous_manifest_bytes(REPO_B, TAG_B, "x") == MANIFEST_B
        assert gh.urls("signed") == []

    def test_release_404_is_a_fatal_not_a_traceback(self, ra, monkeypatch) -> None:
        FakeGitHub(ra, monkeypatch, release_status=404)
        with pytest.raises(SystemExit) as e:
            ra.fetch_previous_manifest_bytes(REPO_B, TAG_B, "")
        assert "cannot resolve release" in str(e.value)
        assert "no release token" in str(e.value)          # the fix hint names the cause

    def test_missing_asset_is_a_fatal(self, ra, monkeypatch) -> None:
        FakeGitHub(ra, monkeypatch, with_asset=False)
        with pytest.raises(SystemExit, match="carries no"):
            ra.fetch_previous_manifest_bytes(REPO_B, TAG_B, "x")

    def test_digest_mismatch_refuses_to_chain(self, ra, monkeypatch) -> None:
        FakeGitHub(ra, monkeypatch, digest="sha256:" + "0" * 64)
        with pytest.raises(SystemExit, match="!= asset digest"):
            ra.fetch_previous_manifest_bytes(REPO_B, TAG_B, "x")

    @pytest.mark.parametrize("body", [
        b"<html>Sign in to GitHub</html>",                               # a login page
        json.dumps({"format": "gcw.digest-manifest/1", "tag": "v0.43.0"}).encode(),  # another tag's manifest
        json.dumps({"format": "something/else", "tag": TAG_B}).encode(),            # a foreign document
    ])
    def test_body_must_be_that_tags_manifest(self, ra, monkeypatch, body: bytes) -> None:
        FakeGitHub(ra, monkeypatch, body=body)
        with pytest.raises(SystemExit, match="refusing to chain"):
            ra.fetch_previous_manifest_bytes(REPO_B, TAG_B, "x")

    def test_non_http_redirect_target_is_refused(self, ra, monkeypatch) -> None:
        gh = FakeGitHub(ra, monkeypatch, location="file:///etc/passwd")
        with pytest.raises(SystemExit, match="non-HTTP URL"):
            ra.fetch_previous_manifest_bytes(REPO_B, TAG_B, "x")
        assert gh.urls("signed") == []

    def test_signed_hop_failure_is_a_fatal(self, ra, monkeypatch) -> None:
        FakeGitHub(ra, monkeypatch, signed_status=403)
        with pytest.raises(SystemExit, match="signed download URL.*HTTP 403"):
            ra.fetch_previous_manifest_bytes(REPO_B, TAG_B, "x")

    def test_no_redirect_handler_refuses_by_contract(self, ra) -> None:
        """The opener can never follow a redirect (urllib would forward the
        Authorization header to the target): the refusing handler is in,
        the default following handler is out."""
        import urllib.request

        req = urllib.request.Request("https://api.example.invalid/x", headers={"Authorization": "Bearer x"})
        assert ra._NoRedirect().redirect_request(req, None, 302, "Found", {}, "https://other.invalid/y") is None
        kinds = [type(h) for h in ra._GITHUB_OPENER.handlers]
        assert ra._NoRedirect in kinds
        assert urllib.request.HTTPRedirectHandler not in kinds

    def test_safe_url_drops_the_signed_query(self, ra) -> None:
        assert ra._safe_url(SIGNED_B) == "https://signed.example.invalid/gcw/v0.44.0.digest-manifest.json"

    # ── token resolution: env first, then the credential store ──────────────

    @pytest.fixture(autouse=True)
    def _no_credentials(self, monkeypatch, tmp_path):
        for var in ("GCW_RELEASE_TOKEN", "GH_TOKEN", "GITHUB_TOKEN", "GH_TOKEN_FILE", "HOME"):
            monkeypatch.delenv(var, raising=False)
        monkeypatch.setenv("HOME", str(tmp_path / "home"))       # no real ~/.secrets is ever read
        monkeypatch.setenv("GCW_RELEASE_API_BASE", "https://api.example.invalid")

    def test_token_env_order(self, ra, monkeypatch) -> None:
        monkeypatch.setenv("GITHUB_TOKEN", "  from-github-token  ")
        assert ra.github_token() == "from-github-token"
        monkeypatch.setenv("GH_TOKEN", "from-gh-token")
        assert ra.github_token() == "from-gh-token"
        monkeypatch.setenv("GCW_RELEASE_TOKEN", "from-release-token")
        assert ra.github_token() == "from-release-token"

    def test_token_falls_back_to_the_credential_store(self, ra, monkeypatch, tmp_path) -> None:
        store = tmp_path / "gh_token"
        store.write_text("  stored-token-not-a-secret \n", encoding="utf-8")
        monkeypatch.setenv("GH_TOKEN_FILE", str(store))
        assert ra.github_token() == "stored-token-not-a-secret"
        monkeypatch.setenv("GH_TOKEN", "env-wins")
        assert ra.github_token() == "env-wins"

    def test_token_default_store_path(self, ra, monkeypatch, tmp_path) -> None:
        home = tmp_path / "home"
        (home / ".secrets").mkdir(parents=True)
        (home / ".secrets" / "gh_token").write_text("default-store\n", encoding="utf-8")
        assert ra.github_token() == "default-store"

    def test_no_token_anywhere_is_empty_not_an_error(self, ra) -> None:
        assert ra.github_token() == ""

    def test_resolve_chain_hands_the_stored_token_to_the_rest_leg(self, ra, monkeypatch, tmp_path) -> None:
        """`--chain-previous-tag` alone: the REST leg receives the token the
        resolver found in the credential store (a token-less request is a
        guaranteed 404 on a private repo) and the repo from GCW_RELEASE_REPO."""
        store = tmp_path / "gh_token"
        store.write_text("stored-token-not-a-secret\n", encoding="utf-8")
        monkeypatch.setenv("GH_TOKEN_FILE", str(store))
        seen: dict = {}

        def fake_fetch(repo: str, tag: str, token: str) -> bytes:
            seen.update(repo=repo, tag=tag, token=token)
            return MANIFEST_B

        monkeypatch.setattr(ra, "fetch_previous_manifest_bytes", fake_fetch)
        monkeypatch.setenv("GCW_RELEASE_REPO", "example-owner/example-repo")
        chain = ra.resolve_chain(chain_from=None, previous_tag=TAG_B, chain_repo=None)
        assert chain == {"previous_tag": TAG_B, "previous_manifest_sha256": hashlib.sha256(MANIFEST_B).hexdigest()}
        assert seen == {"repo": "example-owner/example-repo", "tag": TAG_B, "token": "stored-token-not-a-secret"}

    def test_resolve_chain_refuses_a_malformed_previous_tag(self, ra, monkeypatch) -> None:
        def never_fetch(*_a, **_k):  # noqa: ANN002, ANN003 — must not be reached
            raise AssertionError("a malformed tag must be refused before any request")

        monkeypatch.setattr(ra, "fetch_previous_manifest_bytes", never_fetch)
        for bad in ("../evil", "", "v0 44", "-starts-with-dash"):
            with pytest.raises(SystemExit, match="malformed previous tag"):
                ra.resolve_chain(chain_from=None, previous_tag=bad, chain_repo=None)


# ===========================================================================
# F. installability — the engine FROM the payload must plan an install
# ===========================================================================
#
# Mechanics are proven with a STUB engine: a payload whose `installer` package
# records how it was invoked (argv, cwd, HOME, env keys, interpreter flags)
# and exits with a configured code / raises a configured error. That pins
# what the gate owes — run FROM the unpacked payload, hermetic targets,
# scrubbed environment, rc passthrough, fail-closed verdict — without
# demanding that today's real installs are green (issue #113).

STUB_ENGINE = r'''
import json, os, sys
from pathlib import Path

argv = sys.argv[1:]
record = {
    "argv": argv,
    "cwd": os.getcwd(),
    "file": __file__,
    "home": os.environ.get("HOME"),
    "state": os.environ.get("GCW_STATE_ROOT"),
    "env_keys": sorted(os.environ),
    "flags": {"dont_write_bytecode": sys.flags.dont_write_bytecode,
              "ignore_environment": sys.flags.ignore_environment,
              "no_user_site": sys.flags.no_user_site,
              "isolated": sys.flags.isolated},
}
with Path(__PROBE_OUT__).open("a", encoding="utf-8") as fh:
    fh.write(json.dumps(record) + "\n")
__BODY__
sys.exit(0)
'''

STUB_PI_FAILS = 'if "--profile" in argv and argv[argv.index("--profile") + 1] == "pi":\n    sys.exit(1)'
STUB_113 = ('if argv and argv[0] == "install":\n'
            '    raise ModuleNotFoundError("No module named \'manage_customizations\'")')

VG13 = [f"VG-{i:02d}" for i in range(1, 14)]
PROFILE_TARGETS = {"copilot": ["--home"], "zcode": ["--home"], "pi": ["--agents-dir", "--agent-dir"]}


def stub_payload(p: Path, probe_out: Path, body: str = "", init: str = "# stub engine package\n") -> Path:
    pkg = p / "installer"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text(init, encoding="utf-8")
    (pkg / "__main__.py").write_text(
        STUB_ENGINE.replace("__PROBE_OUT__", repr(str(probe_out))).replace("__BODY__", body),
        encoding="utf-8")
    (p / "skills").mkdir()
    (p / "skills" / "something.md").write_text("payload member\n", encoding="utf-8")
    return p


def engine_check(zip_path: Path, tmp_path: Path) -> subprocess.CompletedProcess:
    tmp = tmp_path / "tmp"                       # the gate's sandbox lands here (TMPDIR)
    tmp.mkdir(exist_ok=True)
    return run_cmd([PY, "-I", str(SCRIPTS / "payload_engine_check.py"), "--zip", str(zip_path)],
                   env=hermetic_env({"TMPDIR": str(tmp), "ZCODE_HOME": "/must/not/leak",
                                     "COPILOT_HOME": "/must/not/leak", "PI_AGENTS_DIR": "/must/not/leak",
                                     "PI_AGENT_DIR": "/must/not/leak"}))


def records(probe_out: Path) -> list[dict]:
    if not probe_out.exists():
        return []
    return [json.loads(ln) for ln in probe_out.read_text(encoding="utf-8").splitlines()]


class TestF_PayloadEngineCheck:
    """(f) post-verify proved the digest contour only — green ≠ installable."""

    def _zip_from(self, tmp_path: Path, payload: Path, tag: str = "v9.6.0") -> Path:
        out = tmp_path / f"out-{tag}"
        rc = build_zip(payload, out, tag, env=hermetic_env())
        assert rc.returncode == 0, rc.stdout + rc.stderr
        return out / f"{tag}.zip"

    def test_runs_from_the_unpacked_payload_with_hermetic_targets(self, tmp_path: Path) -> None:
        probe = tmp_path / "probe.jsonl"
        payload = stub_payload(tmp_path / "payload", probe)
        rc = engine_check(self._zip_from(tmp_path, payload), tmp_path)
        assert rc.returncode == 0, rc.stdout + rc.stderr
        recs = records(probe)
        by_leg = {r["argv"][0] + ":" + (r["argv"][r["argv"].index("--profile") + 1] if "--profile" in r["argv"] else "")
                  for r in recs}
        assert by_leg == {"install:copilot", "install:zcode", "install:pi", "verify:"}, by_leg

        cwds = {r["cwd"] for r in recs}
        assert len(cwds) == 1
        tree = Path(next(iter(cwds)))
        sandbox = tree.parent
        assert tree.name == "tree" and str(sandbox).startswith(str(tmp_path / "tmp"))
        assert tree != payload.resolve()                     # the UNPACKED zip, not the staging dir
        assert not tree.exists(), "the gate's temp sandbox survived"   # sandbox cleaned on exit
        for r in recs:
            assert r["file"].startswith(str(tree))            # engine resolved FROM the unpacked payload
            assert r["home"] == str(sandbox / "home")         # never the operator's real HOME
            assert r["state"] == str(sandbox / "state")
            # scrubbed: no ZCODE_HOME / PI_* / COPILOT_HOME from the job env.
            # LC_CTYPE is the child interpreter's own doing (PEP 538 C-locale
            # coercion sets it inside the child), not a leak from the job.
            assert [k for k in r["env_keys"] if k != "LC_CTYPE"] == ["GCW_STATE_ROOT", "HOME", "PATH"]
            assert r["flags"] == {"dont_write_bytecode": 1, "ignore_environment": 1,
                                  "no_user_site": 1, "isolated": 0}     # -B -E -s, NOT -I (-P would hide the payload package)
        for r in recs:
            if r["argv"][0] != "install":
                continue
            profile = r["argv"][r["argv"].index("--profile") + 1]
            assert r["argv"][:9] == ["install", "all", "--dry-run", "--profile", profile,
                                     "--source", str(tree), "--state-root", str(sandbox / "state")]
            assert "--from" not in r["argv"]                  # the payload's own tree is the channel
            rest = r["argv"][9:]
            if profile == "pi":
                assert rest == ["--agents-dir", str(sandbox / "pi-agents"),
                                "--agent-dir", str(sandbox / "pi-agent")]
            else:
                assert rest == ["--home", str(sandbox / f"{profile}-home")]
        ver = next(r for r in recs if r["argv"][0] == "verify")["argv"]
        assert ver[0] == "verify" and ver[1:3] == ["--source", str(tree)]
        assert ver[3:] == [x for g in VG13 for x in ("--gate", g)]
        assert "payload-engine: OK" in rc.stdout

    def test_profile_failure_is_fail_closed_and_every_leg_still_runs(self, tmp_path: Path) -> None:
        probe = tmp_path / "probe.jsonl"
        payload = stub_payload(tmp_path / "payload", probe, STUB_PI_FAILS)
        rc = engine_check(self._zip_from(tmp_path, payload), tmp_path)
        assert rc.returncode == 1, rc.stdout + rc.stderr
        assert "FAIL install --dry-run [pi] — rc=1" in rc.stdout
        assert "PASS install --dry-run [copilot]" in rc.stdout and "PASS install --dry-run [zcode]" in rc.stdout
        assert "REFUSED — 1 leg(s) failed" in rc.stderr
        assert {r["argv"][0] for r in records(probe)} == {"install", "verify"}   # nothing skipped after the failure

    def test_import_error_is_reported_with_its_tail(self, tmp_path: Path) -> None:
        probe = tmp_path / "probe.jsonl"
        payload = stub_payload(tmp_path / "payload", probe, STUB_113)
        rc = engine_check(self._zip_from(tmp_path, payload), tmp_path)
        assert rc.returncode == 1
        assert "FAIL install --dry-run [copilot]" in rc.stdout
        assert "ModuleNotFoundError" in rc.stderr and "manage_customizations" in rc.stderr
        assert "REFUSED — 3 leg(s) failed" in rc.stderr

    def test_lock_and_vg14_follow_the_release_composition(self, tmp_path: Path) -> None:
        """No committed gcw.lock in the composition -> lock --check and VG-14
        are reported N/A with the reason; a composition that ships one turns
        both on. Never a silent skip, never a structural red."""
        probe = tmp_path / "probe.jsonl"
        payload = stub_payload(tmp_path / "payload", probe)
        rc = engine_check(self._zip_from(tmp_path, payload), tmp_path)
        assert rc.returncode == 0, rc.stdout + rc.stderr
        assert not any(r["argv"][0] == "lock" for r in records(probe))
        assert "N-A  lock --check" in rc.stdout and "N-A  verify [VG-14]" in rc.stdout
        assert "release-content.txt" in rc.stdout

        probe2 = tmp_path / "probe2.jsonl"
        payload2 = stub_payload(tmp_path / "payload2", probe2)
        (payload2 / "gcw.lock").write_text("# a composition that ships its dev lock\n", encoding="utf-8")
        rc = engine_check(self._zip_from(tmp_path, payload2, "v9.6.1"), tmp_path)
        assert rc.returncode == 0, rc.stdout + rc.stderr
        legs = [r["argv"] for r in records(probe2)]
        lock = next(a for a in legs if a[0] == "lock")
        assert lock[:3] == ["lock", "--check", "--root"]
        ver = next(a for a in legs if a[0] == "verify")
        assert ["--gate", "VG-14"] == ver[-2:]
        assert "N-A" not in rc.stdout

    def test_zip_without_an_engine_package_is_fatal(self, tmp_path: Path) -> None:
        probe = tmp_path / "probe.jsonl"
        payload = tmp_path / "payload"
        (payload / "skills").mkdir(parents=True)
        (payload / "skills" / "x.md").write_text("x\n", encoding="utf-8")
        rc = engine_check(self._zip_from(tmp_path, payload), tmp_path)
        assert rc.returncode == 3
        assert "carries no installer package" in rc.stderr
        assert records(probe) == []

    def test_engine_that_cannot_be_imported_fails_provenance(self, tmp_path: Path) -> None:
        probe = tmp_path / "probe.jsonl"
        payload = stub_payload(tmp_path / "payload", probe, init="raise ImportError('broken package')\n")
        rc = engine_check(self._zip_from(tmp_path, payload), tmp_path)
        assert rc.returncode == 1
        assert "FAIL provenance" in rc.stdout and "ImportError" in rc.stderr
        assert records(probe) == []                           # no leg ran

    def test_tampered_zip_is_refused_before_any_engine_run(self, tmp_path: Path) -> None:
        import zipfile

        probe = tmp_path / "probe.jsonl"
        evil = tmp_path / "evil.zip"
        with zipfile.ZipFile(evil, "w") as zf:
            zf.writestr("../escape.md", "x")
        rc = engine_check(evil, tmp_path)
        assert rc.returncode == 3
        assert "unpack refused" in rc.stderr and "'..' segment" in rc.stderr
        assert records(probe) == []

    def test_missing_zip_is_a_usage_error(self, tmp_path: Path) -> None:
        (tmp_path / "tmp").mkdir()
        rc = engine_check(tmp_path / "nope.zip", tmp_path)
        assert rc.returncode == 2 and "zip not found" in rc.stderr

    # ── orchestrator wiring ──────────────────────────────────────────────────

    def test_orchestrator_gates_before_attach_and_rechecks_after(self) -> None:
        """The engine gate is a BLOCKING gate before anything attaches, and
        step 9 repeats it next to the contour re-verification."""
        text = (SCRIPTS / "release_job.sh").read_text(encoding="utf-8")
        real = text[text.index("# ── real mode"):]
        positions = [real.index(s) for s in (
            'run_gate "6/build-assets"', 'run_gate "6c/payload-engine"', 'run_gate "7/rehearsal"',
            'run_gate "8/attach"', 'run_gate "9/post-verify"', 'run_gate "9/post-verify-engine"')]
        assert positions == sorted(positions), positions
        assert real.count('payload_engine_check.py" --zip') == 2
        fixture = text[text.index('if [ -n "$FIXTURE" ]'):text.index("# ── real mode")]
        assert "6c (payload engine) skipped BY DESIGN" in fixture     # explicit, never silent
        assert "payload_engine_check" not in fixture                   # ...and really not run there
        manifest = (ROOT / ".ci" / "release-pipeline.yml").read_text(encoding="utf-8")
        assert "payload_engine_check.py --zip ${work}/assets/${tag}.zip" in manifest

    # ── the real tree ────────────────────────────────────────────────────────

    def _real_zip(self, tmp_path: Path) -> Path:
        head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                              capture_output=True, text=True)
        if head.returncode != 0:
            pytest.skip("needs a git checkout (the payload is cut from HEAD)")
        payload = tmp_path / "real-payload"
        rc = run_cmd(["bash", str(SCRIPTS / "prepare_payload.sh"), "--commit", head.stdout.strip(),
                      "--out", str(payload)], env=hermetic_env())
        assert rc.returncode == 0, rc.stdout + rc.stderr
        out = tmp_path / "real-out"
        rc = build_zip(payload, out, "v0.0.0-engine-check", env=hermetic_env())
        assert rc.returncode == 0, rc.stdout + rc.stderr
        return out / "v0.0.0-engine-check.zip"

    def test_real_payload_engine_is_installable(self, tmp_path: Path) -> None:
        """The real release zip, cut from HEAD exactly as the pipeline cuts
        it, is INSTALLABLE by its own engine (issue #113 closed by Ф4-S1:
        the translations live in installer/, the payload ships them)."""
        """The real release zip, cut from HEAD exactly as the pipeline cuts it.
        Any failure other than the KNOWN one (#113) is a real failure."""
        rc = engine_check(self._real_zip(tmp_path), tmp_path)
        if rc.returncode != 0:
            out = rc.stdout + rc.stderr
            known = ("ModuleNotFoundError" in out and "manage_customizations" in out
                     and "FAIL install --dry-run [copilot]" in out and "FAIL install --dry-run [zcode]" in out
                     and "FAIL install --dry-run [pi]" in out
                     and "PASS provenance" in out and "PASS verify [" in out)
            if known:
                raise AssertionError("known red: issue #113 (see xfail reason)")
            raise RuntimeError(f"payload-engine check failed for an UNKNOWN reason:\n{out[-4000:]}")
        assert rc.returncode == 0

    # ── real-mode wiring, end to end ─────────────────────────────────────────

    def test_real_mode_job_stops_at_a_red_engine_gate_before_any_attach(self, tmp_path: Path) -> None:
        """The orchestrator's fail-closed wiring, end to end on the REAL
        job: the offline steps run for real (payload cut from HEAD, secret
        scan, lock --check, build), the engine gate is FORCED RED (a shim
        stubs payload_engine_check to exit 1 — since Ф4-S1 the real gate
        is green, see test_real_mode_job_passes_the_engine_gate; this test
        pins that a red gate still stops the job), and the attach step is
        never reached, not even planned."""
        head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True)
        if head.returncode != 0:
            pytest.skip("needs a git checkout (the payload is cut from HEAD)")
        real = shutil.which("python3")
        assert real
        shims = tmp_path / "shims"
        shims.mkdir()
        # python3: record everything; stub the online steps to no-ops and
        # force the engine gate RED (the post-#113 real gate is green)
        (shims / "python3").write_text(textwrap.dedent(f"""\
            #!/usr/bin/env bash
            {{ printf 'ARGV'; printf '\\t%s' "$@"; printf '\\n'; }} >> "${{GCW_TEST_ARGV_LOG}}"
            case "$*" in
              *release_preflight.py*|*attach_release_assets.py*|*post_tag_verdicts.py*|*publish_channel_packs.py*) exit 0 ;;
              *payload_engine_check.py*) exit 1 ;;
            esac
            exec "{real}" "$@"
            """), encoding="utf-8")
        (shims / "make").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")   # steps 2-3
        for name in ("python3", "make"):
            (shims / name).chmod(0o755)
        log = tmp_path / "argv.log"
        tmp = tmp_path / "tmp"
        tmp.mkdir()
        rc = run_cmd(["bash", str(SCRIPTS / "release_job.sh"), "--tag", "v0.0.0", "--commit", head.stdout.strip(),
                      "--repo", "example-owner/example-repo", "--attach-live"],
                     env=hermetic_env({"PATH": f"{shims}:{os.environ['PATH']}", "GCW_TEST_ARGV_LOG": str(log),
                                       "TMPDIR": str(tmp), "GITLEAKS_BIN": str(fake_gitleaks(tmp_path))}),
                     timeout=600)
        assert rc.returncode == 1, rc.stdout + rc.stderr
        for step in ("GATE 0/payload: PASS", "GATE 4/secret-scan: PASS", "GATE 5/freeze: PASS",
                     "GATE 6/build-assets: PASS"):
            assert step in rc.stderr, (step, rc.stderr[-3000:])
        assert "GATE 6c/payload-engine: FAIL" in rc.stderr
        assert "GATE 7/rehearsal" not in rc.stderr            # the job stopped at the gate
        assert "GATE 10/pack-publish" not in rc.stderr         # and never reached step 10
        calls = [ln[len("ARGV"):].split("\t")[1:] for ln in log.read_text().splitlines() if ln.startswith("ARGV")]
        assert sum(any(a.endswith("payload_engine_check.py") for a in c) for c in calls) == 1
        assert not any(any(a.endswith("attach_release_assets.py") for a in c) for c in calls), \
            "the attach step was reached although the engine gate failed"
        assert not any(any(a.endswith("publish_channel_packs.py") for a in c) for c in calls), \
            "step 10 was reached although the engine gate failed"
        assert leftovers(tmp) == []                            # the real-mode workdir cleaned up too

    def test_real_mode_job_passes_the_engine_gate(self, tmp_path: Path) -> None:
        """Since Ф4-S1 (issue #113 closed) the REAL job on the REAL tree
        passes gate 6c — the engine cut from HEAD installs from its own
        payload — and reaches the rehearsal; the online steps stay
        recording stubs (nothing is ever attached here)."""
        head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True)
        if head.returncode != 0:
            pytest.skip("needs a git checkout (the payload is cut from HEAD)")
        real = shutil.which("python3")
        assert real
        shims = tmp_path / "shims"
        shims.mkdir()
        (shims / "python3").write_text(textwrap.dedent(f"""\
            #!/usr/bin/env bash
            {{ printf 'ARGV'; printf '\\t%s' "$@"; printf '\\n'; }} >> "${{GCW_TEST_ARGV_LOG}}"
            case "$*" in
              *release_preflight.py*|*attach_release_assets.py*|*post_tag_verdicts.py*|*publish_channel_packs.py*) exit 0 ;;
            esac
            exec "{real}" "$@"
            """), encoding="utf-8")
        (shims / "make").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")   # steps 2-3
        for name in ("python3", "make"):
            (shims / name).chmod(0o755)
        log = tmp_path / "argv.log"
        tmp = tmp_path / "tmp"
        tmp.mkdir()
        rc = run_cmd(["bash", str(SCRIPTS / "release_job.sh"), "--tag", "v0.0.0", "--commit", head.stdout.strip(),
                      "--repo", "example-owner/example-repo", "--attach-live"],
                     env=hermetic_env({"PATH": f"{shims}:{os.environ['PATH']}", "GCW_TEST_ARGV_LOG": str(log),
                                       "TMPDIR": str(tmp), "GITLEAKS_BIN": str(fake_gitleaks(tmp_path))}),
                     timeout=600)
        assert rc.returncode == 0, rc.stdout + rc.stderr[-4000:]
        for step in ("GATE 0/payload: PASS", "GATE 4/secret-scan: PASS", "GATE 5/freeze: PASS",
                     "GATE 6/build-assets: PASS", "GATE 6d/pack-build: PASS",
                     "GATE 6c/payload-engine: PASS",
                     "GATE 7/rehearsal: PASS", "GATE 8/attach: PASS",
                     "GATE 9/post-verify-engine: PASS",
                     "GATE 10/fc7-pack-zcode: PASS", "GATE 10/fc7-pack-vscode: PASS",
                     "GATE 10/pack-publish: PASS"):
            assert step in rc.stderr, (step, rc.stderr[-3000:])
        assert "pipeline complete" in rc.stderr
        calls = [ln[len("ARGV"):].split("\t")[1:] for ln in log.read_text().splitlines() if ln.startswith("ARGV")]
        # the engine gate ran twice (6c and the post-verify engine leg)
        assert sum(any(a.endswith("payload_engine_check.py") for a in c) for c in calls) == 2
        # both attach invocations (attach + verify-only) were stubbed, never live
        attach_calls = [c for c in calls if any(a.endswith("attach_release_assets.py") for a in c)]
        assert len(attach_calls) == 2
        # the step-10 producer was reached and stubbed (never live: nothing
        # is ever published here — the same seam as the attach stubs)
        pack_calls = [c for c in calls if any(a.endswith("publish_channel_packs.py") for a in c)]
        assert len(pack_calls) == 1 and "--live" in pack_calls[0]
        assert leftovers(tmp) == []


class TestB_GithubGetTransport:
    """The transport function itself (no sockets): the opener's outcomes map
    to (status, body, location) — an HTTP error status is a verdict for the
    caller, never a traceback. Found by a read-only run against the real API:
    an anonymous 404 used to escape as a raw HTTPError."""

    @staticmethod
    def _opener_raising(exc: BaseException) -> object:
        class _Opener:
            def open(self, req, timeout=60):  # noqa: ANN202
                raise exc
        return _Opener()

    def _http_error(self, code: int, body: bytes = b"", location: str = "") -> urllib.error.HTTPError:
        headers = http.client.HTTPMessage()
        if location:
            headers["Location"] = location
        return urllib.error.HTTPError("https://api.example.invalid/x", code, "x", headers,
                                      io.BytesIO(body) if body else None)

    def test_redirect_is_surfaced_with_location(self, ra, monkeypatch) -> None:
        monkeypatch.setattr(ra, "_GITHUB_OPENER", self._opener_raising(
            self._http_error(302, location=SIGNED_B)))
        assert ra.github_get("https://api.example.invalid/x", {"Authorization": "Bearer x"}) == (
            302, b"", SIGNED_B)

    @pytest.mark.parametrize("code", [401, 403, 404, 410, 500])
    def test_http_error_status_is_returned_with_its_body(self, ra, monkeypatch, code: int) -> None:
        monkeypatch.setattr(ra, "_GITHUB_OPENER", self._opener_raising(
            self._http_error(code, body=b'{"message":"Not Found"}')))
        assert ra.github_get("https://api.example.invalid/x", {}) == (
            code, b'{"message":"Not Found"}', "")

    def test_anonymous_404_on_a_private_repo_is_a_clean_fatal(self, ra, monkeypatch) -> None:
        """End to end through the REAL github_get: no token → 404 → SystemExit
        that names the cause, not an HTTPError traceback."""
        monkeypatch.setattr(ra, "_GITHUB_OPENER", self._opener_raising(self._http_error(404, b'{"message":"Not Found"}')))
        with pytest.raises(SystemExit, match="cannot resolve release.*no release token") as exc_info:
            ra.fetch_previous_manifest_bytes(REPO_B, TAG_B, "")
        assert not isinstance(exc_info.value.code, int) or exc_info.value.code != 0

    def test_network_failure_is_a_fatal_without_the_query(self, ra, monkeypatch) -> None:
        monkeypatch.setattr(ra, "_GITHUB_OPENER", self._opener_raising(
            urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))))
        with pytest.raises(SystemExit, match=r"FATAL — GitHub API unreachable at https://api\.example\.invalid/x: "):
            ra.github_get("https://api.example.invalid/x?credential=PLACEHOLDER", {})

    def test_success(self, ra, monkeypatch) -> None:
        class _Resp:
            status = 200

            def read(self) -> bytes:
                return b"{}"

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        class _Opener:
            def open(self, req, timeout=60):  # noqa: ANN202
                return _Resp()

        monkeypatch.setattr(ra, "_GITHUB_OPENER", _Opener())
        assert ra.github_get("https://api.example.invalid/x", {}) == (200, b"{}", "")


# ===========================================================================
# G. attach transport — Bearer to the API host only, the signed hop anonymous
# ===========================================================================
#
# Defect found in the same audit wave: attach_release_assets.py talked to
# the API through bare urllib.urlopen, which FOLLOWS redirects implicitly
# and forwards the Authorization header to the redirect target — the asset
# endpoint's 302 to a signed URL (another host) carried the release Bearer
# token to a host that never needed it. Hardened to the release_assets.py
# doctrine: no implicit redirects, the API hop keeps the token, the signed
# hop is anonymous. Same fixtures as class B (placeholder token/URLs).


@pytest.fixture
def attach():
    """A FRESH attach_release_assets module per test."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "attach_release_assets_under_test", SCRIPTS / "attach_release_assets.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeAttachApi:
    """In-memory API + signed host for the attach transport. Records every
    request; the signed hop is served only through the module's own
    anonymous_get seam (which takes no credential argument at all)."""

    def __init__(self, attach, monkeypatch, *, asset_status: int = 302,
                 location: str = SIGNED_B, body: bytes = MANIFEST_B,
                 signed_status: int = 200) -> None:
        self.calls: list[tuple[str, str, dict | None, str]] = []
        self.asset_status, self.location = asset_status, location
        self.body, self.signed_status = body, signed_status
        self._redirect_codes = attach.REDIRECT_CODES
        monkeypatch.setattr(attach, "api_request", self.api_request)
        monkeypatch.setattr(attach, "anonymous_get", self.anonymous_get)
        monkeypatch.setattr(attach.time, "sleep", lambda _s: None)

    def api_request(self, method: str, url: str, token: str, *,
                    data=None, headers=None, timeout: int = 60):
        self.calls.append(("api", url, dict(headers or {}), token))
        if "/releases/assets/" in url:
            if self.asset_status in self._redirect_codes:
                return self.asset_status, b"", self.location
            return self.asset_status, self.body, ""
        return 200, b"{}", ""

    def anonymous_get(self, url: str, timeout: int = 120):
        # takes no credential argument on purpose — nothing that could
        # carry a token can even reach this hop
        self.calls.append(("signed", url, None, ""))
        return self.signed_status, self.body

    def urls(self, kind: str) -> list[str]:
        return [u for k, u, _h, _t in self.calls if k == kind]

    def tokens(self, kind: str) -> list[str]:
        return [t for k, _u, _h, t in self.calls if k == kind]

    def headers(self, kind: str) -> list[dict | None]:
        return [h for k, _u, h, _t in self.calls if k == kind]


class TestG_AttachTransport:
    """(g) the attach script must never send the release token to the
    signed-URL host (the 302 target of the asset endpoint)."""

    def test_asset_download_is_two_hop_bearer_api_anonymous_signed(self, attach, monkeypatch) -> None:
        gh = FakeAttachApi(attach, monkeypatch)
        blob = attach.download_asset(REPO_B, 77, f"{TAG_B}.zip", TOKEN_B)
        assert blob == MANIFEST_B
        # hop 1: the API asset url with the token (what triggers the 302);
        # the Bearer header itself is asserted against the REAL transport
        # in test_api_request_attaches_bearer_and_surfaces_redirects
        assert gh.urls("api") == [f"{attach.API}/repos/{REPO_B}/releases/assets/77"]
        assert gh.tokens("api") == [TOKEN_B]
        assert gh.headers("api")[0]["Accept"] == "application/octet-stream"
        # hop 2: the signed URL, exactly once, anonymous by construction
        assert gh.urls("signed") == [SIGNED_B]
        assert gh.tokens("signed") == [""]

    def test_api_request_attaches_bearer_and_surfaces_redirects(self, attach, monkeypatch) -> None:
        """The REAL api_request: the Bearer token goes on the API request;
        a 3xx comes back as (code, b"", Location) — never followed."""
        import http.client
        import io

        captured: dict[str, str] = {}

        class _Resp:
            status = 200

            def read(self) -> bytes:
                return b"{}"

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        class _Opener:
            def open(self, req, timeout=60):  # noqa: ANN202
                captured.update(dict(req.header_items()))
                return _Resp()

        monkeypatch.setattr(attach, "_OPENER", _Opener())
        status, body, location = attach.api_request(
            "GET", f"{attach.API}/repos/x/y", TOKEN_B,
            headers={"Accept": "application/octet-stream"})
        assert (status, body, location) == (200, b"{}", "")
        sent = {k.lower(): v for k, v in captured.items()}
        assert sent["authorization"] == f"Bearer {TOKEN_B}"
        assert sent["accept"] == "application/octet-stream"
        assert sent["x-github-api-version"] == "2022-11-28"

        headers = http.client.HTTPMessage()
        headers["Location"] = SIGNED_B
        err = urllib.error.HTTPError("https://api.example.invalid/x", 302, "x", headers,
                                     io.BytesIO(b""))

        class _RedirectingOpener:
            def open(self, req, timeout=60):  # noqa: ANN202
                raise err

        monkeypatch.setattr(attach, "_OPENER", _RedirectingOpener())
        status, body, location = attach.api_request("GET", "https://api.example.invalid/x", TOKEN_B)
        assert (status, body, location) == (302, b"", SIGNED_B)

    def test_direct_200_needs_no_signed_hop(self, attach, monkeypatch) -> None:
        gh = FakeAttachApi(attach, monkeypatch, asset_status=200)
        assert attach.download_asset(REPO_B, 77, "x.zip", TOKEN_B) == MANIFEST_B
        assert gh.urls("signed") == []

    def test_non_http_redirect_target_is_refused(self, attach, monkeypatch) -> None:
        gh = FakeAttachApi(attach, monkeypatch, location="file:///etc/passwd")
        with pytest.raises(RuntimeError, match="non-HTTP URL"):
            attach.download_asset(REPO_B, 77, "x.zip", TOKEN_B)
        assert gh.urls("signed") == []

    def test_signed_hop_failure_is_an_error(self, attach, monkeypatch) -> None:
        FakeAttachApi(attach, monkeypatch, signed_status=403)
        with pytest.raises(RuntimeError, match=r"signed URL answered HTTP 403"):
            attach.download_asset(REPO_B, 77, "x.zip", TOKEN_B)

    def test_no_redirect_handler_refuses_by_contract(self, attach) -> None:
        """The opener can never follow a redirect (urllib would forward the
        Authorization header to the target): the refusing handler is in,
        the default following handler is out."""
        import urllib.request

        req = urllib.request.Request("https://api.example.invalid/x",
                                     headers={"Authorization": "Bearer x"})
        assert attach._NoRedirect().redirect_request(
            req, None, 302, "Found", {}, "https://other.invalid/y") is None
        kinds = [type(h) for h in attach._OPENER.handlers]
        assert any(h is attach._NoRedirect for h in kinds)
        assert not any(h is urllib.request.HTTPRedirectHandler for h in kinds)

    def test_json_api_redirect_fails_loud_without_following(self, attach, monkeypatch) -> None:
        """with_retry surfaces a 3xx as a permanent error naming the
        SAFE (query-less) target — it never follows, never retries."""
        gh = FakeAttachApi(attach, monkeypatch)
        calls = {"n": 0}

        def _redirect(*a, **kw):
            calls["n"] += 1
            return 302, b"", SIGNED_B

        monkeypatch.setattr(attach, "api_request", _redirect)
        with pytest.raises(RuntimeError) as e:
            attach.with_retry("GET", f"{attach.API}/repos/x/y", TOKEN_B, what="probe")
        assert "https://signed.example.invalid/gcw/v0.44.0.digest-manifest.json" in str(e.value)
        assert "X-Amz-Signature" not in str(e.value)  # the query is the credential
        assert calls["n"] == 1                        # no retry on a redirect
        assert gh.urls("signed") == []

    def test_network_failure_is_retried_then_raises(self, attach, monkeypatch) -> None:
        """status -1 (network) participates in the retry contract."""
        attempts = {"n": 0}

        def _dead(*a, **kw):
            attempts["n"] += 1
            return -1, b"", ""

        monkeypatch.setattr(attach, "api_request", _dead)
        monkeypatch.setattr(attach.time, "sleep", lambda _s: None)
        with pytest.raises(RuntimeError, match="exhausted retries"):
            attach.with_retry("GET", "https://api.example.invalid/x", TOKEN_B, what="probe")
        assert attempts["n"] == len(attach.RETRY_DELAYS)

    def test_fetch_release_digests_go_through_the_hardened_path(self, attach, monkeypatch) -> None:
        """fetch_release's remote digests come from download_asset — never
        from a bare urlopen that would carry the token across the 302.

        Resolution seam moved with the v0.59.0 fix (defects #6/#7): the tool
        resolves through the single draft-visible resolver
        (release_assets.resolve_release_by_tag over attach's own retry
        transport). The fixture answers GitHub's REAL semantics — the tags
        endpoint 404s while only a draft exists, the releases list serves it
        — so the assertion strengthened: a draft-only release must resolve,
        not just the digests."""
        seen: list[tuple[int, str]] = []

        def _fake_download(repo, asset_id, name, token):
            seen.append((asset_id, token))
            return MANIFEST_B

        release = json.dumps({
            "id": 1, "draft": True, "tag_name": TAG_B,
            "assets": [{"id": 77, "name": f"{TAG_B}.zip"}],
        })

        def _api(method, url, token, **kw):
            if "/releases/tags/" in url:
                return 404, b'{"message": "Not Found"}', ""   # GitHub: drafts hidden
            if "/releases?per_page=100" in url:
                return 200, json.dumps([json.loads(release)]).encode(), ""
            return 404, b"", ""

        monkeypatch.setattr(attach, "download_asset", _fake_download)
        monkeypatch.setattr(attach, "api_request", _api)
        monkeypatch.setattr(attach.time, "sleep", lambda _s: None)
        state, assets = attach.fetch_release(REPO_B, TAG_B, TOKEN_B)
        assert state == {"id": 1, "draft": True}
        assert assets == {f"{TAG_B}.zip": hashlib.sha256(MANIFEST_B).hexdigest()}
        assert seen == [(77, TOKEN_B)]

    def test_fetch_release_duplicate_objects_refuses_with_ids(self, attach, monkeypatch) -> None:
        """Defect #7 in the attach gate: two objects for one tag never resolve
        by list order — Refused, naming both ids."""
        d = lambda i: {"id": i, "draft": True, "tag_name": TAG_B, "assets": []}

        def _api(method, url, token, **kw):
            if "/releases/tags/" in url:
                return 404, b"", ""
            if "/releases?per_page=100" in url:
                return 200, json.dumps([d(101), d(102)]).encode(), ""
            return 404, b"", ""

        monkeypatch.setattr(attach, "api_request", _api)
        monkeypatch.setattr(attach.time, "sleep", lambda _s: None)
        with pytest.raises(attach.Refused) as exc:
            attach.fetch_release(REPO_B, TAG_B, TOKEN_B)
        assert "101" in str(exc.value) and "102" in str(exc.value)

    def test_fetch_release_id_path_bypasses_tag_resolution(self, attach, monkeypatch) -> None:
        """--release-id path is deterministic: the object comes by id, the tag
        endpoints are never consulted, and a foreign tag_name on the object
        refuses."""
        by_id = json.dumps({"id": 55, "draft": True, "tag_name": TAG_B, "assets": []})

        def _api(method, url, token, **kw):
            assert url.endswith(f"/releases/55"), f"by-id path must not resolve by tag: {url}"
            return 200, by_id.encode(), ""

        monkeypatch.setattr(attach, "api_request", _api)
        state, assets = attach.fetch_release(REPO_B, TAG_B, TOKEN_B, release_id=55)
        assert state == {"id": 55, "draft": True} and assets == {}

        foreign = json.dumps({"id": 55, "draft": True, "tag_name": "v0.0.1", "assets": []})
        monkeypatch.setattr(attach, "api_request",
                            lambda *a, **kw: (200, foreign.encode(), ""))
        with pytest.raises(attach.Refused) as exc:
            attach.fetch_release(REPO_B, TAG_B, TOKEN_B, release_id=55)
        assert "v0.0.1" in str(exc.value)


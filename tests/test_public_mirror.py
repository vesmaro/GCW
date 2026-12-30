"""Public mirror mechanism (ADR 0037): `scripts/public_mirror.py` and the
`public-surface.txt` manifest, exercised end to end on synthetic repositories.

Every test builds its own private repository under tmp_path and points the
REAL tool at it (the tool discovers the repository from the current
directory), then asserts on exit codes, output and git state. Where a test
needs a "public" remote it is a local bare repository: nothing touches the
network, and nothing touches the repository these tests live in.

The self-sufficiency gate of the tool runs `make verify` + pytest in a clone
of every snapshot, so the fixtures carry a trivial Makefile and one passing
test; tests that are not about that gate use `plan --fast`.

Needles that would trip the blocklist gate are taken from the private
blocklist or assembled at run time — a literal in this file would itself be
a hit in the tree it protects.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts" / "public_mirror.py"
INTERNAL_BLOCKLIST = ROOT / ".ci" / "public-readiness-blocklist.txt"
PUBLIC_BRANCH = "refs/heads/public/main"

needs_make = pytest.mark.skipif(shutil.which("make") is None,
                                reason="make is required by the self-sufficiency gate")

MANIFEST = """\
# fixture manifest
include README.md       # root file
include docs/           # guides
exclude private/        # internal notes
include Makefile
include tests/
include run.sh
include public-surface.txt
"""

FILES = {
    "README.md": "# fixture\nhello\n",
    "docs/guide.md": "guide\n",
    "private/notes.md": "internal notes\n",
    "run.sh": "#!/bin/sh\nexit 0\n",
    "Makefile": 'verify:\n\t@test -f README.md\n\t@echo "verify ok"\n',
    "tests/test_ok.py": "def test_ok():\n    assert True\n",
}


# ── helpers ────────────────────────────────────────────────────────────────────


def _env() -> dict[str, str]:
    drop = {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
            "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_NAMESPACE", "GIT_PREFIX",
            "MAKEFLAGS", "MFLAGS", "MAKELEVEL", "MAKEOVERRIDES",
            # an operator environment must not switch the push behavior under test
            "GCW_PUBLIC_PUSH_TOKEN_FILE"}
    return {key: value for key, value in os.environ.items() if key not in drop}


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          check=check, env=_env())


def out(repo: Path, *args: str) -> str:
    return git(repo, *args).stdout.strip()


def mirror(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TOOL), *args], cwd=str(repo), capture_output=True,
                          text=True, env=_env())


def report(proc: subprocess.CompletedProcess) -> str:
    return proc.stdout + proc.stderr


def write(repo: Path, files: dict[str, str | bytes]) -> None:
    for rel, content in files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode() if isinstance(content, str) else content)
        os.chmod(target, 0o755 if rel.endswith(".sh") else 0o644)


def stage_commit(repo: Path, message: str, *paths: str) -> str:
    git(repo, "add", "--", *paths)
    git(repo, "commit", "-q", "-m", message)
    return out(repo, "rev-parse", "HEAD")


def build_repo(path: Path, *, manifest: str = MANIFEST,
               extra: dict[str, str | bytes] | None = None, commits: int = 2) -> Path:
    """A private repository: the fixture files, `commits` commits deep."""
    path.mkdir()
    git(path, "-c", "init.defaultBranch=main", "init", "-q")
    git(path, "config", "user.name", "Fixture")
    git(path, "config", "user.email", "fixture@example.com")
    git(path, "config", "commit.gpgsign", "false")
    files = {**FILES, "public-surface.txt": manifest, **(extra or {})}
    write(path, files)
    stage_commit(path, "c1", *files)
    for number in range(2, commits + 1):
        write(path, {"README.md": f"# fixture\nhello {number}\n"})
        stage_commit(path, f"c{number}", "README.md")
    return path


def bare_remote(path: Path) -> Path:
    git(path.parent, "-c", "init.defaultBranch=main", "init", "-q", "--bare", path.name)
    return path


def repo_state(repo: Path) -> tuple:
    """Everything a refused or dry run must leave untouched."""
    objects = sorted(p.relative_to(repo).as_posix()
                     for p in (repo / ".git" / "objects").rglob("*") if p.is_file())
    return (objects,
            out(repo, "for-each-ref", "--format=%(refname) %(objectname)"),
            out(repo, "ls-files", "-s"),
            out(repo, "status", "--porcelain"))


def ls_tree(repo: Path, ref: str) -> dict[str, str]:
    """path -> "mode oid" of every file in the tree of ref."""
    result: dict[str, str] = {}
    for line in out(repo, "ls-tree", "-r", ref).splitlines():
        meta, _, path = line.partition("\t")
        mode, _otype, oid = meta.split()
        result[path] = f"{mode} {oid}"
    return result


def tool_tempdirs(base: Path) -> list[str]:
    """The tool's temporary work directories under a base directory (the
    tool honors TMPDIR, so a test can scope the check to a private base —
    the shared system tempdir carries leftovers and concurrent sessions)."""
    return sorted(base.glob("public-mirror-*"))


def forget_kept_logs(proc: subprocess.CompletedProcess) -> None:
    """The tool keeps the logs of a failed self-sufficiency gate for
    inspection; a test that asked for the failure takes them out again."""
    for line in proc.stdout.splitlines():
        if "full logs kept in" in line:
            shutil.rmtree(Path(line.split("full logs kept in ", 1)[1].strip()).parent,
                          ignore_errors=True)


def load_tool():
    """`scripts/public_mirror.py` imported as a module (no import-time side
    effects): the sandbox-environment and push-token tests pin the helpers
    directly, where a full-tool run would need a network or a bare remote."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("public_mirror_under_test", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # before exec: the @dataclass classes resolve their module
    spec.loader.exec_module(module)
    return module


class FakeRemoteRepo:
    """Just enough of the tool's Repo for _push_auth: the URL of the `public`
    remote; every git call answers successfully with that URL."""

    def __init__(self, url: str) -> None:
        self._url = url

    def git(self, *args: str, **_kwargs) -> subprocess.CompletedProcess:
        return subprocess.CompletedProcess(args, 0, stdout=f"{self._url}\n".encode(), stderr=b"")


# ── plan: the dry run ──────────────────────────────────────────────────────────


@needs_make
def test_plan_reports_the_surface_runs_every_gate_and_writes_nothing(tmp_path, monkeypatch):
    repo = build_repo(tmp_path / "src")
    (repo / "README.md").write_text("dirty working copy\n")  # a dry run ignores the working tree
    before = repo_state(repo)
    # the tool builds its temporary object store under TMPDIR: scope the
    # nothing-left-behind check to a private base — the system tempdir is
    # shared with other sessions and keeps the logs of refused runs by design
    tmp_base = tmp_path / "tmp"
    tmp_base.mkdir()
    monkeypatch.setenv("TMPDIR", str(tmp_base))
    tempdirs = tool_tempdirs(tmp_base)

    proc = mirror(repo, "plan")

    text = proc.stdout
    assert proc.returncode == 0, report(proc)
    assert "tree: 7 files in the source, 6 published, 1 excluded" in text
    assert re.search(r"include\s+docs\s+1/0", text)
    assert re.search(r"exclude\s+private\s+0/1", text)
    assert "first snapshot): 6 file(s) would be published" in text
    assert re.search(r"gate a — strict blocklist scan: PASS", text)
    assert re.search(r"gate b — structure: PASS", text)
    assert re.search(r"gate c — self-sufficiency.*: PASS", text)
    assert "make verify: green" in text and "pytest: green (1 passed" in text
    assert re.search(r"gate d — link integrity: PASS", text)
    assert "VERDICT: publishable (nothing was written)" in text
    assert repo_state(repo) == before
    assert tool_tempdirs(tmp_base) == tempdirs  # the temporary object store is gone


def test_plan_diffs_against_the_current_public_branch(tmp_path):
    repo = build_repo(tmp_path / "src")
    tip = out(repo, "rev-parse", "HEAD")
    git(repo, "update-ref", PUBLIC_BRANCH, tip)  # stands in for the previous snapshot
    write(repo, {"README.md": "# fixture\nhello 3\n", "docs/new.md": "new\n"})
    git(repo, "rm", "-q", "docs/guide.md")
    stage_commit(repo, "c3", "README.md", "docs/new.md")

    proc = mirror(repo, "plan", "--fast")

    assert proc.returncode == 0, report(proc)
    # the stand-in tip is a private commit, so the excluded file shows up as a deletion too
    assert f"diff against {PUBLIC_BRANCH} = {tip[:12]}: 1 added, 1 modified, 2 deleted" in proc.stdout
    assert re.search(r"^  A\tdocs/new\.md$", proc.stdout, re.M)
    assert re.search(r"^  M\tREADME\.md$", proc.stdout, re.M)
    assert re.search(r"^  D\tdocs/guide\.md$", proc.stdout, re.M)
    assert re.search(r"^  D\tprivate/notes\.md$", proc.stdout, re.M)


def test_plan_refuses_when_the_manifest_is_not_tracked(tmp_path):
    repo = build_repo(tmp_path / "src")
    git(repo, "rm", "-q", "--cached", "public-surface.txt")
    git(repo, "commit", "-q", "-m", "untrack the manifest")
    proc = mirror(repo, "plan", "--fast")
    assert proc.returncode == 2
    assert "is not tracked" in proc.stderr


def test_fast_skips_only_the_self_sufficiency_gate_of_plan(tmp_path):
    repo = build_repo(tmp_path / "src")
    proc = mirror(repo, "plan", "--fast")
    assert proc.returncode == 0, report(proc)
    assert "gate c" not in proc.stdout and "gate a" in proc.stdout and "gate d" in proc.stdout
    assert mirror(repo, "sync", "--fast").returncode == 2  # sync has no fast mode


# ── manifest: the single source of truth ───────────────────────────────────────


@needs_make
def test_render_is_the_manifest_filter_byte_for_byte(tmp_path):
    repo = build_repo(tmp_path / "src")

    assert mirror(repo, "sync").returncode == 0

    source = ls_tree(repo, "HEAD")
    published = ls_tree(repo, PUBLIC_BRANCH)
    assert published == {path: meta for path, meta in source.items() if not path.startswith("private/")}
    assert published["run.sh"].startswith("100755")  # executable bits as in the source
    assert published["README.md"].startswith("100644")
    assert out(repo, "show", f"{PUBLIC_BRANCH}:README.md") == "# fixture\nhello 2"


@needs_make
def test_nested_rules_override_their_directory_longest_match_wins(tmp_path):
    manifest = MANIFEST + ("include private/published.md   # one file is public\n"
                           "exclude docs/hidden.md         # nested exclude inside an included directory\n")
    repo = build_repo(tmp_path / "src", manifest=manifest,
                      extra={"private/published.md": "public\n", "docs/hidden.md": "hidden\n"})

    proc = mirror(repo, "sync")

    assert proc.returncode == 0, report(proc)
    assert re.search(r"exclude\s+private\s+1/1", proc.stdout)
    assert re.search(r"include\s+docs\s+1/1", proc.stdout)
    assert set(ls_tree(repo, PUBLIC_BRANCH)) == set(FILES) - {"private/notes.md", "docs/hidden.md"} \
        | {"public-surface.txt", "private/published.md"}


def test_unclassified_top_level_entry_refuses_the_export(tmp_path):
    repo = build_repo(tmp_path / "src")
    write(repo, {"research/notes.md": "new directory, no rule yet\n"})
    stage_commit(repo, "add a directory", "research/notes.md")

    proc = mirror(repo, "plan", "--fast")

    assert proc.returncode == 2
    assert "unclassified top-level entries: 'research'" in proc.stderr
    assert "public-surface.txt" in proc.stderr
    assert mirror(repo, "check").returncode == 2
    assert git(repo, "rev-parse", "--verify", "-q", PUBLIC_BRANCH, check=False).returncode != 0

    write(repo, {"public-surface.txt": MANIFEST + "exclude research/      # internal\n"})
    stage_commit(repo, "classify it", "public-surface.txt")
    proc = mirror(repo, "plan", "--fast")
    assert proc.returncode == 0, report(proc)
    assert re.search(r"exclude\s+research\s+0/1", proc.stdout)


@pytest.mark.parametrize("rule, message", [
    ("include docs/*", "invalid path"),
    ("include /docs", "invalid path"),
    ("include ../docs", "invalid path"),
    ("include", "expected 'include <path>' or 'exclude <path>'"),
    ("publish docs", "expected 'include <path>' or 'exclude <path>'"),
])
def test_check_refuses_malformed_rules(tmp_path, rule, message):
    repo = build_repo(tmp_path / "src", manifest=MANIFEST + rule + "\n")
    proc = mirror(repo, "check")
    assert proc.returncode == 2
    assert message in proc.stderr


def test_check_refuses_a_second_rule_for_the_same_path(tmp_path):
    repo = build_repo(tmp_path / "src", manifest=MANIFEST + "exclude docs/   # twice\n")
    proc = mirror(repo, "check")
    assert proc.returncode == 2
    assert "duplicate rule for 'docs'" in proc.stderr


def test_check_confirms_a_complete_classification(tmp_path):
    repo = build_repo(tmp_path / "src")
    proc = mirror(repo, "check")
    assert proc.returncode == 0, report(proc)
    assert "✓ public-surface: 7 top-level entries classified (6 include / 1 exclude)" in proc.stdout


# ── sync: the orphan branch ────────────────────────────────────────────────────


@needs_make
def test_public_branch_is_an_orphan_without_private_history(tmp_path):
    repo = build_repo(tmp_path / "src")
    dirty = repo / "README.md"
    dirty.write_text("dirty working copy\n")
    before = repo_state(repo)[:3]  # objects excluded: a sync writes the snapshot

    assert mirror(repo, "sync").returncode == 0

    assert out(repo, "rev-list", "--count", PUBLIC_BRANCH) == "1"
    private = set(out(repo, "rev-list", "HEAD").split())
    assert not private & set(out(repo, "rev-list", PUBLIC_BRANCH).split())
    assert git(repo, "merge-base", "--is-ancestor", "HEAD", PUBLIC_BRANCH, check=False).returncode != 0
    assert len(out(repo, "rev-list", "--parents", "-n", "1", PUBLIC_BRANCH).split()) == 1  # a root commit
    head = out(repo, "rev-parse", "HEAD")
    assert out(repo, "log", "-1", "--format=%s", PUBLIC_BRANCH) == \
        f"public: snapshot {head[:12]} from {head[:12]}"
    assert head in out(repo, "log", "-1", "--format=%b", PUBLIC_BRANCH)
    assert out(repo, "ls-files", "-s") == before[2]  # the real index is untouched
    assert dirty.read_text() == "dirty working copy\n"  # and so is the working tree

    first = out(repo, "rev-parse", PUBLIC_BRANCH)
    stage_commit(repo, "c3", "README.md")
    assert mirror(repo, "sync").returncode == 0
    assert out(repo, "rev-list", "--count", PUBLIC_BRANCH) == "2"
    assert out(repo, "rev-parse", f"{PUBLIC_BRANCH}^") == first


@needs_make
def test_a_failed_self_sufficiency_gate_refuses_the_snapshot(tmp_path):
    repo = build_repo(tmp_path / "src",
                      extra={"tests/test_ok.py": "def test_ok():\n    assert False\n"})
    before = repo_state(repo)

    proc = mirror(repo, "sync")

    text = proc.stdout
    assert proc.returncode == 2
    assert re.search(r"gate c — self-sufficiency.*: FAIL", text)
    assert "pytest FAILED" in text and "tests/test_ok.py" in text
    assert "VERDICT: NOT publishable (nothing was written)" in text
    assert git(repo, "rev-parse", "--verify", "-q", PUBLIC_BRANCH, check=False).returncode != 0
    assert repo_state(repo) == before  # not one byte reaches the repository
    forget_kept_logs(proc)


@needs_make
def test_a_failing_make_verify_refuses_the_snapshot(tmp_path):
    repo = build_repo(tmp_path / "src", extra={"Makefile": "verify:\n\t@exit 1\n"})
    proc = mirror(repo, "sync")
    assert proc.returncode == 2
    assert "make verify FAILED" in proc.stdout
    assert git(repo, "rev-parse", "--verify", "-q", PUBLIC_BRANCH, check=False).returncode != 0
    forget_kept_logs(proc)


# ── gate c sandbox (MIRROR-GC1): the clone cannot reach the real home ─────────


def test_sandbox_env_points_home_into_the_sandbox(tmp_path, monkeypatch):
    """The gate's child environment resolves HOME (XDG paths and TMPDIR with
    it) inside the sandbox and puts the sandbox venv first on PATH. Proven
    with a fake verify run that writes into $HOME: the file must land in the
    sandbox, never in the home of the process running the test (which this
    test points at a temp dir anyway, so even a regression could not dirty
    the operator's real home)."""
    outer_home = tmp_path / "outer-home"
    outer_home.mkdir()
    monkeypatch.setenv("HOME", str(outer_home))
    monkeypatch.setenv("PYTHONPATH", "/somewhere/foreign")
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    tool = load_tool()

    home = tmp_path / "gate" / "home"
    env = tool.sandbox_env(home, tmp_path / "gate" / "venv" / "bin")

    assert env["HOME"] == str(home)
    assert env["TMPDIR"] == str(home / "tmp")
    assert env["XDG_CONFIG_HOME"] == str(home / "config")
    assert env["XDG_CACHE_HOME"] == str(home / "cache")
    assert env["XDG_DATA_HOME"] == str(home / "data")
    assert env["XDG_STATE_HOME"] == str(home / "state")
    assert env["XDG_RUNTIME_DIR"] == str(home / "runtime")
    assert env["PATH"].startswith(str(tmp_path / "gate" / "venv" / "bin") + os.pathsep)
    assert env["VIRTUAL_ENV"] == str(tmp_path / "gate" / "venv")
    assert "PYTHONPATH" not in env  # the run carries no host interpreter state
    assert all(directory.exists() for directory in
               (home, home / "tmp", home / "config", home / "cache",
                home / "data", home / "state", home / "runtime"))

    # the fake verify: a child doing its worst — writing into what it sees as $HOME
    logs = tmp_path / "logs"
    logs.mkdir()  # the gate creates the logs dir before the run, as _run_logged expects
    log = logs / "verify.log"
    code = tool._run_logged(["/bin/sh", "-c",
                             'mkdir -p "$HOME/probe" && echo probed > "$HOME/probe/probe.txt"'],
                            cwd=tmp_path, log=log, timeout=60, env=env)
    assert code == 0
    assert (home / "probe" / "probe.txt").read_text().strip() == "probed"
    assert not (outer_home / "probe").exists()  # the real (outer) home stayed untouched


@needs_make
def test_gate_c_writes_home_only_inside_the_sandbox(tmp_path, monkeypatch):
    """End to end through `sync`: the snapshot clone's `make verify` writes
    into what it sees as $HOME, then fails so the gate keeps its workdir for
    inspection. The probe file must be inside the kept gate workdir's home —
    never in the home of the process that ran the tool."""
    outer_home = tmp_path / "outer-home"
    outer_home.mkdir()
    monkeypatch.setenv("HOME", str(outer_home))
    repo = build_repo(tmp_path / "src", extra={
        "Makefile": 'verify:\n'
                    '\t@mkdir -p "$$HOME/probe" && echo probed > "$$HOME/probe/probe.txt"\n'
                    '\t@exit 1\n',
    })

    proc = mirror(repo, "sync")

    assert proc.returncode == 2
    assert "make verify FAILED" in proc.stdout
    kept = [line.split("full logs kept in ", 1)[1].strip()
            for line in proc.stdout.splitlines() if "full logs kept in" in line]
    assert kept, "a failed gate must keep its logs for inspection"
    workdir = Path(kept[0]).parent
    assert (workdir / "home" / "probe" / "probe.txt").read_text().strip() == "probed"
    assert not (outer_home / "probe").exists()
    forget_kept_logs(proc)


# ── gate c rootless execution (eb1f20ae): uid 0 never validates the denials ────

from types import SimpleNamespace


class _StubRepo:
    """Just enough of the tool's Repo for the gate (c) clone prelude: every
    git call succeeds, `rev-parse` answers with the snapshot commit and
    `status --porcelain` comes back empty — the clone check passes without
    touching the filesystem or a real git binary."""

    def __init__(self, commit: str) -> None:
        self._commit = commit
        self.objects = Path("/nonexistent/objects")  # named in the push env only

    def git(self, *args: str, **_kwargs) -> subprocess.CompletedProcess:
        stdout = (self._commit + "\n").encode() if "rev-parse" in args else b""
        return subprocess.CompletedProcess(args, 0, stdout=stdout, stderr=b"")


def _stub_snapshot(tmp_path: Path, commit: str) -> SimpleNamespace:
    """A snapshot stand-in: gate (c) only reads .workdir and .commit before
    the steps, and the heavy part of the run is stubbed per test."""
    workdir = tmp_path / "gate-work"
    workdir.mkdir(parents=True, exist_ok=True)
    return SimpleNamespace(workdir=workdir, commit=commit, objdir=workdir / "objects")


def _account(pw_name: str, pw_uid: int, pw_gid: int) -> SimpleNamespace:
    return SimpleNamespace(pw_name=pw_name, pw_uid=pw_uid, pw_gid=pw_gid)


def _pwd_db(by_uid: dict | None = None, by_name: dict | None = None):
    """A stand-in for the pwd module over a fixed account table (the pod
    images differ; the decision logic must not depend on which box runs it)."""
    by_uid, by_name = by_uid or {}, by_name or {}

    class _Db:
        def getpwuid(self, uid: int):
            if uid in by_uid:
                return by_uid[uid]
            raise KeyError(uid)

        def getpwnam(self, name: str):
            if name in by_name:
                return by_name[name]
            raise KeyError(name)

    return _Db()


def _stub_gate_run(tool, monkeypatch) -> tuple[list, list]:
    """Replace the heavy half of the gate — the venv provisioning and the two
    logged step runs — with recorders. Returns (runs, provisioned): each run is
    (cmd, popen_kwargs, env); each provisioning call records the venv dir."""
    runs: list[tuple[list[str], dict, dict]] = []
    provisioned: list[Path] = []

    def fake_provision(gate, sandbox, venv_dir):
        provisioned.append(venv_dir)
        return venv_dir / "bin" / "python"

    def fake_run(cmd, cwd, log, timeout, env=None, **popen_kwargs):
        runs.append((cmd, dict(popen_kwargs), dict(env or {})))
        Path(log).write_text("stub green\n")  # the real _run_logged creates the log
        return 0

    monkeypatch.setattr(tool, "_provision_test_venv", fake_provision)
    monkeypatch.setattr(tool, "_run_logged", fake_run)
    return runs, provisioned


def test_gate_c_named_refusal_as_root_without_account(tmp_path, monkeypatch):
    """uid 0 with no unprivileged account in the environment: the gate refuses
    BY NAME (exit 2 through main), it does not run the sandbox and it does not
    mark the tree red — the false red of eb1f20ae must never return as a tree
    verdict."""
    tool = load_tool()
    monkeypatch.setattr(tool.os, "geteuid", lambda: 0)
    monkeypatch.setattr(tool, "pwd", _pwd_db())  # no account exists at all
    runs, provisioned = _stub_gate_run(tool, monkeypatch)
    snapshot = _stub_snapshot(tmp_path, "b" * 40)

    with pytest.raises(tool.Refused) as excinfo:
        tool.gate_selftest(_StubRepo(snapshot.commit), snapshot)

    assert "gate (c) cannot validate denial tests as root" in str(excinfo.value)
    assert runs == [] and provisioned == []  # fail-fast: no tree was ever red-den


def test_gate_c_drops_steps_to_unprivileged_account_when_root(tmp_path, monkeypatch):
    """uid 0 with an account available: both sandboxed steps run dropped to it
    (subprocess user=/group= — the in-process equivalent of the historical
    setpriv), the tree is handed over to it, HOME stays the sandboxed tmp
    area, and the gate reports the drop instead of a red."""
    tool = load_tool()
    monkeypatch.setattr(tool.os, "geteuid", lambda: 0)
    monkeypatch.setattr(tool, "_unprivileged_identity", lambda: _account("tester", 1000, 100))
    handed: list[tuple] = []
    monkeypatch.setattr(tool, "_hand_over_tree",
                        lambda root, uid, gid: handed.append((Path(root), uid, gid)))
    runs, provisioned = _stub_gate_run(tool, monkeypatch)
    snapshot = _stub_snapshot(tmp_path, "a" * 40)

    gate = tool.gate_selftest(_StubRepo(snapshot.commit), snapshot)

    assert gate.ok, gate.lines
    assert len(provisioned) == 1  # provisioning is the gate's own (root) job
    assert handed == [(snapshot.workdir, 1000, 100)]  # the whole gate workdir
    assert len(runs) == 2, runs  # make verify + pytest, in order
    for _cmd, popen_kwargs, env in runs:
        assert popen_kwargs == {"user": 1000, "group": 100}
        assert env["HOME"] == str(snapshot.workdir / "home")  # HOME=tmp area, handed over
    assert any("drop to 'tester'" in line for line in gate.lines)


def test_gate_c_normal_path_unchanged_when_unprivileged(tmp_path, monkeypatch):
    """geteuid→1000: the pre-fix path byte-for-byte — no account lookup, no
    tree handover, no drop kwargs on the steps, no extra gate lines."""
    tool = load_tool()
    monkeypatch.setattr(tool.os, "geteuid", lambda: 1000)

    def _never():
        raise AssertionError("the unprivileged path must not look up accounts")

    monkeypatch.setattr(tool, "_unprivileged_identity", _never)
    monkeypatch.setattr(tool, "_hand_over_tree",
                        lambda *a: pytest.fail("the unprivileged path must not hand over"))
    runs, provisioned = _stub_gate_run(tool, monkeypatch)
    snapshot = _stub_snapshot(tmp_path, "d" * 40)

    gate = tool.gate_selftest(_StubRepo(snapshot.commit), snapshot)

    assert gate.ok, gate.lines
    assert len(runs) == 2
    for _cmd, popen_kwargs, _env in runs:
        assert popen_kwargs == {}  # steps run exactly as before
    assert not any("drop to" in line for line in gate.lines)


def test_gate_c_account_preference_order(monkeypatch):
    """uid 1000 (the box semantics the suite was authored on) wins, then
    `tester` (the run_test_cluster.sh precedent), then `nobody` (universal);
    a record whose uid is 0 is never an executor."""
    tool = load_tool()

    monkeypatch.setattr(tool, "pwd", _pwd_db(
        by_name={"tester": _account("tester", 1001, 1001), "nobody": _account("nobody", 65534, 65534)}))
    assert tool._unprivileged_identity().pw_name == "tester"

    monkeypatch.setattr(tool, "pwd", _pwd_db(
        by_uid={1000: _account("operator", 1000, 1000)},
        by_name={"nobody": _account("nobody", 65534, 65534)}))
    assert tool._unprivileged_identity().pw_name == "operator"

    monkeypatch.setattr(tool, "pwd", _pwd_db(
        by_name={"nobody": _account("nobody", 65534, 65534)}))
    assert tool._unprivileged_identity().pw_name == "nobody"

    monkeypatch.setattr(tool, "pwd", _pwd_db(  # degenerate: nobody mapped to root
        by_name={"nobody": _account("nobody", 0, 0)}))
    assert tool._unprivileged_identity() is None


def test_run_logged_passes_drop_kwargs_to_popen(tmp_path):
    """The drop reaches the real child process, not just the recorder: run
    with user=/group= (the in-process equivalent of setpriv), the child reports
    the dropped ids. Only uid 0 can setuid a child — a non-root test runner
    skips; a silent no-drop fallback is not a thing here (Popen raises when the
    call cannot setuid), which is why _rootless_executor refuses by name
    instead of trusting one."""
    import pwd as _pwd
    tool = load_tool()
    if tool.os.geteuid() != 0:
        pytest.skip("only uid 0 can setuid a child")
    try:
        nobody = _pwd.getpwnam("nobody")
    except KeyError:
        pytest.skip("this box has no `nobody` account")
    log = tmp_path / "id.log"
    code = tool._run_logged(["/bin/sh", "-c", "id -u && id -g"], tmp_path, log, 60,
                            user=nobody.pw_uid, group=nobody.pw_gid)
    assert code == 0
    uid, gid = log.read_text().split()
    assert (int(uid), int(gid)) == (nobody.pw_uid, nobody.pw_gid)


# ── gates on the published content ─────────────────────────────────────────────


def test_strict_blocklist_scan_refuses_a_hit(tmp_path):
    leak = "Authorization: Bearer " + "x" * 24  # assembled — see the module docstring
    repo = build_repo(tmp_path / "src", extra={"docs/guide.md": f"guide\n{leak}\n"})
    proc = mirror(repo, "plan", "--fast")
    assert proc.returncode == 2
    assert "gate a — strict blocklist scan: FAIL" in proc.stdout
    assert "docs/guide.md:2" in proc.stdout
    assert "VERDICT: NOT publishable (nothing was written)" in proc.stdout


@pytest.mark.skipif(not INTERNAL_BLOCKLIST.is_file(),
                    reason="the private internal blocklist is not part of this tree (a published clone)")
def test_strict_scan_uses_the_private_internal_blocklist(tmp_path):
    # The needle is the first plain-literal pattern of the private blocklist,
    # read at run time — it is deliberately not spelled out here.
    needle = None
    for line in INTERNAL_BLOCKLIST.read_text(encoding="utf-8").splitlines():
        parts = [part.strip() for part in line.partition(" | ")[2].rpartition(" | ")]
        if line.strip() and not line.startswith("#") and re.fullmatch(r"[A-Za-z0-9_./-]+", parts[0]):
            needle = parts[0]
            break
    assert needle, "the private blocklist carries at least one plain-literal pattern"
    repo = build_repo(tmp_path / "src", extra={"docs/guide.md": f"guide\nsee {needle}\n"})
    proc = mirror(repo, "plan", "--fast")
    assert proc.returncode == 2, report(proc)
    assert "gate a — strict blocklist scan: FAIL" in proc.stdout
    assert "docs/guide.md:2" in proc.stdout


def test_link_to_an_unpublished_path_blocks_and_a_prose_mention_is_listed(tmp_path):
    linked = build_repo(tmp_path / "linked", extra={"docs/withlink.md": "see [notes](../private/notes.md)\n"})
    proc = mirror(linked, "plan", "--fast")
    assert proc.returncode == 2
    assert "gate d — link integrity: FAIL" in proc.stdout
    assert "link to a path that is not published" in proc.stdout
    assert "docs/withlink.md:1" in proc.stdout

    prose = build_repo(tmp_path / "prose",
                       extra={"docs/withlink.md": "keep it private.\nthe notes live under private/.\n"})
    proc = mirror(prose, "plan", "--fast")
    assert proc.returncode == 0, report(proc)
    assert "gate d — link integrity: PASS" in proc.stdout
    # the path-shaped mention is listed at its line; the look-alike word is not a mention
    assert "1 prose mention(s)" in proc.stdout and "docs/withlink.md:2" in proc.stdout
    assert "docs/withlink.md:1" not in proc.stdout

    nested = build_repo(tmp_path / "nested", manifest=MANIFEST + "include private/published.md\n",
                        extra={"private/published.md": "public\n",
                               "docs/withlink.md": "see [notes](../private/published.md)\n"})
    proc = mirror(nested, "plan", "--fast")
    assert proc.returncode == 0, report(proc)  # a link to a published file is fine
    assert "gate d — link integrity: PASS" in proc.stdout


def test_oversized_file_is_refused(tmp_path):
    repo = build_repo(tmp_path / "src", extra={"docs/big.bin": b"\0" * (5 * 1024 * 1024 + 1)})
    proc = mirror(repo, "plan", "--fast")
    assert proc.returncode == 2
    assert "gate b — structure: FAIL" in proc.stdout
    assert "file larger than 5 MiB: docs/big.bin" in proc.stdout


@pytest.mark.parametrize("target, message", [
    ("../../../../etc/passwd", "symlink escapes the tree: docs/link.md"),
    ("../private/notes.md", "symlink points outside the published set"),
])
def test_symlinks_leaving_the_published_tree_are_refused(tmp_path, target, message):
    repo = build_repo(tmp_path / "src")
    os.symlink(target, repo / "docs" / "link.md")
    stage_commit(repo, "add a symlink", "docs/link.md")
    proc = mirror(repo, "plan", "--fast")
    assert proc.returncode == 2, report(proc)
    assert "gate b — structure: FAIL" in proc.stdout
    assert message in proc.stdout


def test_symlink_inside_the_published_tree_is_published(tmp_path):
    repo = build_repo(tmp_path / "src")
    os.symlink("guide.md", repo / "docs" / "alias.md")
    stage_commit(repo, "add a symlink", "docs/alias.md")
    proc = mirror(repo, "plan", "--fast")
    assert proc.returncode == 0, report(proc)
    assert re.search(r"A\tdocs/alias\.md", proc.stdout)


def test_gitlink_is_refused(tmp_path):
    repo = build_repo(tmp_path / "src", manifest=MANIFEST + "include vendored   # submodule\n")
    git(repo, "update-index", "--add", "--cacheinfo", f"160000,{out(repo, 'rev-parse', 'HEAD')},vendored")
    git(repo, "commit", "-q", "-m", "add a gitlink")
    proc = mirror(repo, "plan", "--fast")
    assert proc.returncode == 2, report(proc)
    assert "gitlink/submodule is not publishable: vendored" in proc.stdout


# ── release tags ───────────────────────────────────────────────────────────────


@needs_make
def test_release_tag_is_an_annotated_object_under_public_tags(tmp_path):
    repo = build_repo(tmp_path / "src")
    git(repo, "tag", "-a", "v1.2.3", "-m", "release 1.2.3")
    private_tags = out(repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/tags/")

    proc = mirror(repo, "sync", "--tag", "v1.2.3")

    assert proc.returncode == 0, report(proc)
    tip = out(repo, "rev-parse", PUBLIC_BRANCH)
    head = out(repo, "rev-parse", "HEAD")
    assert out(repo, "cat-file", "-t", "refs/public-tags/v1.2.3") == "tag"
    assert out(repo, "cat-file", "-p", "refs/public-tags/v1.2.3").splitlines()[:3] == [
        f"object {tip}", "type commit", "tag v1.2.3"]
    assert out(repo, "log", "-1", "--format=%s", PUBLIC_BRANCH) == \
        f"public: snapshot v1.2.3 from {head[:12]}"
    # the private tag namespace is untouched: same refs, same objects, and the two tag objects differ
    assert out(repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/tags/") == private_tags
    assert out(repo, "rev-parse", "refs/tags/v1.2.3") != out(repo, "rev-parse", "refs/public-tags/v1.2.3")

    again = mirror(repo, "sync", "--tag", "v1.2.3")
    assert again.returncode == 2 and "never moved" in again.stderr


@needs_make
def test_release_tag_must_label_the_private_release_commit(tmp_path):
    repo = build_repo(tmp_path / "src")
    git(repo, "tag", "-a", "v1.2.3", "-m", "release 1.2.3", "HEAD~1")

    proc = mirror(repo, "sync", "--tag", "v1.2.3")
    assert proc.returncode == 2
    assert "--ref v1.2.3" in proc.stderr  # names the way out

    assert mirror(repo, "sync", "--ref", "v1.2.3", "--tag", "v1.2.3").returncode == 0
    release = out(repo, "rev-parse", "v1.2.3^{commit}")
    assert out(repo, "cat-file", "-p", "refs/public-tags/v1.2.3").splitlines()[0] == \
        f"object {out(repo, 'rev-parse', PUBLIC_BRANCH)}"
    assert set(ls_tree(repo, PUBLIC_BRANCH)) == set(ls_tree(repo, release)) - {"private/notes.md"}

    missing = mirror(repo, "sync", "--tag", "v9.9.9")
    assert missing.returncode == 2 and "no private tag v9.9.9" in missing.stderr
    malformed = mirror(repo, "sync", "--tag", "1.2.3")
    assert malformed.returncode == 2 and "expects vX.Y.Z" in malformed.stderr


# ── push policy ────────────────────────────────────────────────────────────────


# test-change: cause B:ADR-0046 (archcom 2026-12-29) — the four _push_url tests
# were replaced by the _push_auth askpass contract: assertions are strictly
# stronger (secret out of URL/argv/helper text, helper mode+answers), the
# masking hygiene test was kept; verdict: accepted by the TL (line C carrier).
def test_push_token_file_authenticates_via_askpass_and_keeps_the_token_out_of_argv(
        tmp_path, monkeypatch):
    """GCW_PUBLIC_PUSH_TOKEN_FILE -> GIT_ASKPASS push (CR-090 wave): the target
    URL stays clean (the userinfo-in-URL form it replaces was visible in the
    git process's /proc/<pid>/cmdline); the helper answers Username with
    `x-access-token` and Password by reading the file fresh; the secret is in
    neither the URL, the helper text, nor any message."""
    tool = load_tool()
    token_file = tmp_path / "token"
    token_file.write_text("s3cret-token-value\n")  # trailing newline must be stripped
    monkeypatch.setenv(tool.PUSH_TOKEN_FILE_VAR, str(token_file))
    helper_dir = tmp_path / "helpers"

    url, extra = tool._push_auth(FakeRemoteRepo("https://github.com/vesmaro/GCW.git"), helper_dir)

    assert url == "https://github.com/vesmaro/GCW.git"  # no userinfo in the target
    assert extra["GIT_TERMINAL_PROMPT"] == "0"
    assert extra[tool.PUSH_TOKEN_FILE_VAR] == str(token_file.resolve())
    helper = Path(extra["GIT_ASKPASS"])
    assert helper.parent == helper_dir
    assert helper.stat().st_mode & 0o777 == 0o700
    assert "s3cret-token-value" not in helper.read_text()  # a path, never a secret

    env = {**os.environ, **extra}

    def ask(prompt: str) -> subprocess.CompletedProcess:
        return subprocess.run(["/bin/sh", str(helper), prompt],
                              capture_output=True, text=True, env=env)

    assert ask("Username for 'https://github.com':").stdout == "x-access-token\n"
    assert ask("Password for 'https://x-access-token@github.com':").stdout == "s3cret-token-value\n"
    assert ask("Passphrase for a key:").returncode != 0  # unknown prompt: refuse, never leak


def test_mask_url_still_hides_a_userinfo_form():
    """mask_url is untouched hygiene: any userinfo URL in a message is masked."""
    tool = load_tool()
    message = tool.mask_url("git push https://x-access-token:s3cret@github.com/v/r.git failed")
    assert "s3cret" not in message
    assert "https://***@github.com/v/r.git" in message


def test_push_without_the_token_variable_goes_through_the_credential_helper(tmp_path, monkeypatch):
    tool = load_tool()
    monkeypatch.delenv(tool.PUSH_TOKEN_FILE_VAR, raising=False)
    assert tool._push_auth(FakeRemoteRepo("https://github.com/vesmaro/GCW.git"),
                           tmp_path / "helpers") is None


def test_push_token_file_refuses_an_unreadable_or_empty_file(tmp_path, monkeypatch):
    tool = load_tool()
    monkeypatch.setenv(tool.PUSH_TOKEN_FILE_VAR, str(tmp_path / "missing"))
    with pytest.raises(tool.Refused, match="cannot read the token file"):
        tool._push_auth(FakeRemoteRepo("https://github.com/vesmaro/GCW.git"), tmp_path / "h1")
    empty = tmp_path / "empty"
    empty.write_text("  \n")
    monkeypatch.setenv(tool.PUSH_TOKEN_FILE_VAR, str(empty))
    with pytest.raises(tool.Refused, match="token file is empty"):
        tool._push_auth(FakeRemoteRepo("https://github.com/vesmaro/GCW.git"), tmp_path / "h2")


def test_push_token_file_refuses_a_non_https_remote(tmp_path, monkeypatch):
    tool = load_tool()
    token_file = tmp_path / "token"
    token_file.write_text("s3cret-token-value")
    monkeypatch.setenv(tool.PUSH_TOKEN_FILE_VAR, str(token_file))
    with pytest.raises(tool.Refused, match="HTTPS"):
        tool._push_auth(FakeRemoteRepo("git@github.com:vesmaro/GCW.git"), tmp_path / "h")


def test_gate_a_scans_the_published_allowlist_copy_for_class_a_needles(tmp_path):
    """The allowlist file is on the public surface: an entry quoting a machine
    path publishes the very needle it hides, so gate (a) now scans the copy in
    the export with class-(a) patterns WITHOUT the SKIP_PATHS exemption
    (CR-090 wave); a clean copy passes."""
    tool = load_tool()
    export = tmp_path / "export"
    (export / ".ci").mkdir(parents=True)
    needle = "/var/hom" + "e/someuser/y"  # assembled: a literal here would be a hit itself
    (export / ".ci/public-readiness-allowlist.txt").write_text(
        f"installer/x.py | {needle} | entry quoting a host path\n", encoding="utf-8")
    gate = tool.gate_blocklist(export)
    assert not gate.ok
    assert "quotes a class-(a) needle" in "\n".join(gate.lines)
    (export / ".ci/public-readiness-allowlist.txt").write_text(
        "tests/z.py | reviewed-mention | a name reviewed in the private allowlist\n",
        encoding="utf-8")
    assert tool.gate_blocklist(export).ok


@needs_make
def test_push_is_fast_forward_into_the_public_remote(tmp_path):
    repo = build_repo(tmp_path / "src")
    bare = bare_remote(tmp_path / "public.git")
    assert mirror(repo, "sync").returncode == 0  # a local snapshot first, no remote yet
    proc = mirror(repo, "enable", "--remote", str(bare))
    assert proc.returncode == 0 and "read access verified" in proc.stdout

    proc = mirror(repo, "sync", "--push")  # nothing new to commit — the existing tip must still go out

    assert proc.returncode == 0, report(proc)
    assert "already carries this public tree" in proc.stdout
    assert out(bare, "rev-parse", "main") == out(repo, "rev-parse", PUBLIC_BRANCH)
    assert out(bare, "rev-list", "--count", "main") == "1"
    assert out(bare, "log", "--format=%s", "main").startswith("public: snapshot")
    assert "private/notes.md" not in out(bare, "ls-tree", "-r", "--name-only", "main")

    write(repo, {"README.md": "# fixture\nhello 3\n"})
    stage_commit(repo, "c3", "README.md")
    proc = mirror(repo, "sync", "--push")
    assert proc.returncode == 0 and "fast-forward" in proc.stdout
    assert out(bare, "rev-list", "--count", "main") == "2"
    assert out(bare, "rev-parse", "main") == out(repo, "rev-parse", PUBLIC_BRANCH)
    assert mirror(repo, "sync", "--push").returncode == 0  # idempotent
    assert out(bare, "rev-list", "--count", "main") == "2"


@needs_make
def test_push_publishes_the_public_tag_the_remote_lacks(tmp_path):
    repo = build_repo(tmp_path / "src")
    bare = bare_remote(tmp_path / "public.git")
    git(repo, "tag", "-a", "v1.2.3", "-m", "release 1.2.3")
    assert mirror(repo, "sync", "--tag", "v1.2.3").returncode == 0  # the tag exists locally only
    assert mirror(repo, "enable", "--remote", str(bare)).returncode == 0

    proc = mirror(repo, "sync", "--push")

    assert proc.returncode == 0, report(proc)
    assert "pushed tag v1.2.3" in proc.stdout
    assert out(bare, "cat-file", "-t", "refs/tags/v1.2.3") == "tag"
    assert out(bare, "rev-parse", "refs/tags/v1.2.3") == out(repo, "rev-parse", "refs/public-tags/v1.2.3")
    assert mirror(repo, "sync", "--push").returncode == 0  # a tag that is there is left alone


@needs_make
def test_non_fast_forward_push_is_refused_unless_rerender_is_explicit(tmp_path):
    repo = build_repo(tmp_path / "src")
    bare = bare_remote(tmp_path / "public.git")
    assert mirror(repo, "enable", "--remote", str(bare)).returncode == 0
    assert mirror(repo, "sync", "--push").returncode == 0
    first = out(repo, "rev-parse", PUBLIC_BRANCH)
    assert mirror(repo, "sync", "--rerender").returncode == 2  # --rerender only means something with --push

    # a foreign commit lands on the public remote — someone pushed by hand
    git(repo, "checkout", "-q", "--orphan", "stranger")
    git(repo, "rm", "-r", "-q", "--cached", ".")
    write(repo, {"FOREIGN.md": "not a snapshot\n"})
    stage_commit(repo, "foreign commit", "FOREIGN.md")
    foreign = out(repo, "rev-parse", "HEAD")
    git(repo, "push", "-q", "--force", str(bare), "stranger:main")
    git(repo, "checkout", "-q", "-f", "main")
    git(repo, "branch", "-q", "-D", "stranger")
    (repo / "FOREIGN.md").unlink(missing_ok=True)  # a forced checkout may drop it already
    write(repo, {"README.md": "# fixture\nhello 3\n"})
    stage_commit(repo, "c3", "README.md")

    proc = mirror(repo, "sync", "--push")

    assert proc.returncode == 2
    assert "diverged" in proc.stderr and "--rerender" in proc.stderr
    assert out(bare, "rev-parse", "main") == foreign  # the remote is not touched
    assert out(repo, "rev-parse", PUBLIC_BRANCH) == first  # and the local branch is not advanced

    proc = mirror(repo, "sync", "--rerender", "--push")
    assert proc.returncode == 0, report(proc)
    assert "force-with-lease (--rerender)" in proc.stdout
    assert out(bare, "rev-parse", "main") == out(repo, "rev-parse", PUBLIC_BRANCH)
    assert out(bare, "rev-list", "--count", "main") == "2"  # the foreign commit is gone from the branch


# ── enable / disable ───────────────────────────────────────────────────────────


def test_enable_verifies_access_and_refuses_the_private_remote(tmp_path):
    repo = build_repo(tmp_path / "src")
    private = bare_remote(tmp_path / "private.git")
    git(repo, "remote", "add", "origin", str(private))  # stands in for the private remote

    proc = mirror(repo, "enable", "--remote", str(private) + "/")
    assert proc.returncode == 2 and "must not be the private repository" in proc.stderr
    assert mirror(repo, "enable", "--remote", str(tmp_path / "missing.git")).returncode == 2
    assert "public" not in out(repo, "remote").split()  # a failed enable leaves nothing behind

    public = bare_remote(tmp_path / "public.git")
    proc = mirror(repo, "enable", "--remote", str(public))
    assert proc.returncode == 0, report(proc)
    assert out(repo, "remote", "get-url", "public") == str(public)
    assert mirror(repo, "enable", "--remote", str(public)).returncode == 2  # already there


@needs_make
def test_disable_removes_the_remote_and_the_branch_and_keeps_the_mechanism(tmp_path):
    repo = build_repo(tmp_path / "src")
    bare = bare_remote(tmp_path / "public.git")
    git(repo, "tag", "-a", "v1.2.3", "-m", "release 1.2.3")
    assert mirror(repo, "enable", "--remote", str(bare)).returncode == 0
    assert mirror(repo, "sync", "--tag", "v1.2.3", "--push").returncode == 0

    proc = mirror(repo, "disable")

    assert proc.returncode == 0, report(proc)
    assert "public" not in out(repo, "remote").split()
    assert git(repo, "rev-parse", "--verify", "-q", PUBLIC_BRANCH, check=False).returncode != 0
    assert (repo / "public-surface.txt").is_file()
    assert out(repo, "for-each-ref", "--format=%(refname)", "refs/public-tags/") == "refs/public-tags/v1.2.3"
    assert out(bare, "cat-file", "-t", "refs/tags/v1.2.3") == "tag"  # the remote is not touched by disable
    proc = mirror(repo, "sync", "--push")
    assert proc.returncode == 2 and "not configured" in proc.stderr  # nothing can be published any more


def test_push_uses_credential_helper_override_only_on_the_askpass_branch(tmp_path, monkeypatch):
    """Cascade Docs F-8: the unset-variable path must keep the operator's
    credential helper chain intact ('behaves exactly as before' is a promise)."""
    import subprocess as sp
    tool = load_tool()
    monkeypatch.delenv(tool.PUSH_TOKEN_FILE_VAR, raising=False)
    cmds = []

    class FR:
        def git(self, *args, **kw):
            cmds.append(list(args))
            if args[0] == "ls-remote":
                return sp.CompletedProcess(args, 0, b"", b"")  # no remote main
            if args[0] == "for-each-ref":
                return sp.CompletedProcess(args, 0, b"", b"")
            return sp.CompletedProcess(args, 0, b"", b"")

    tool.push(FR(), "t" * 40, False)
    pushes = [c for c in cmds if "push" in c]
    assert pushes, "push was not attempted"
    for c in pushes:
        assert "-c" not in c and "credential.helper=" not in c


def test_askpass_env_pins_locale(tmp_path, monkeypatch):
    tool = load_tool()
    token_file = tmp_path / "token"
    token_file.write_text("tk\n")
    monkeypatch.setenv(tool.PUSH_TOKEN_FILE_VAR, str(token_file))
    _, extra = tool._push_auth(FakeRemoteRepo("https://github.com/v/r.git"), tmp_path / "h")
    # git localizes prompts; the helper matches the C-locale forms — pin it
    assert extra.get("LC_ALL") == "C" and extra.get("LANG") == "C"


def test_child_env_drops_credential_vars_from_snapshot_children(monkeypatch):
    """Cascade Quality F-12: the gate (c) sandbox runs snapshot test code — the
    exported release tokens must not reach those children."""
    tool = load_tool()
    monkeypatch.setenv("GCW_RELEASE_TOKEN", "secret-token")
    monkeypatch.setenv("GH_TOKEN", "secret-token")
    env = tool.child_env({"KEEP_ME": "1"})
    assert "GCW_RELEASE_TOKEN" not in env and "GH_TOKEN" not in env
    assert env["KEEP_ME"] == "1"


# ── git identity in a bare environment (bug cc5e010e regression) ──────────────


def _bare_git_env(home: Path) -> dict[str, str]:
    """The env shape of the mirror pods where cc5e010e died: no git identity
    anywhere — HOME sandboxed, global and system config emptied (/dev/null),
    no GIT_* identity vars carried (the real pod additionally has neither
    ~/.gitconfig nor a system config at all)."""
    env = {key: value for key, value in _env().items()
           if key not in {"GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL",
                          "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"}}
    env.update(HOME=str(home), GIT_CONFIG_GLOBAL="/dev/null",
               GIT_CONFIG_SYSTEM="/dev/null")
    return env


def test_snapshot_identity_env_precedence(monkeypatch):
    """The defaults fill only what the environment lacks: bare → all four;
    a var carried by the caller's dict or the process env wins untouched
    (the pod specs, an explicit operator choice)."""
    tool = load_tool()
    for key in tool.SNAPSHOT_IDENTITY:
        monkeypatch.delenv(key, raising=False)
    assert tool.snapshot_identity_env() == tool.SNAPSHOT_IDENTITY
    got = tool.snapshot_identity_env({"GIT_AUTHOR_NAME": "Op"})
    assert "GIT_AUTHOR_NAME" not in got and "GIT_COMMITTER_NAME" in got
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "op@example.com")
    got = tool.snapshot_identity_env()
    assert "GIT_COMMITTER_EMAIL" not in got
    assert got["GIT_AUTHOR_EMAIL"] == "Korrnals@users.noreply.github.com"


def test_bare_env_commit_tree_mini_integration(tmp_path):
    """The mechanism the pod fix supplies, no cluster: in an isolated repo with
    empty global config, `git commit-tree` needs an identity — on machines
    where git cannot auto-detect one (the pod shape, exit 128
    'unable to auto-detect email address') it fails without, and with the four
    identity env vars it succeeds and bakes the CR-032 author/committer. On a
    machine whose hostname yields a fallback address the negative control
    cannot reproduce the pod — the positive path is the binding contract."""
    (home := tmp_path / "home").mkdir()
    (repo := tmp_path / "repo").mkdir()
    env = _bare_git_env(home)
    run = lambda *a, **kw: subprocess.run(["git", *a], cwd=str(repo), env=env,
                                          capture_output=True, text=True, **kw)
    assert run("init", "-q", ".").returncode == 0
    blob = run("hash-object", "-w", "--stdin", input="x\n").stdout.strip()
    tree = run("mktree", input=f"100644 blob {blob}\ta\n").stdout.strip()
    dead = run("commit-tree", tree, "-m", "public: snapshot")
    if dead.returncode != 0:
        assert dead.returncode == 128 and "auto-detect" in dead.stderr
    env.update({"GIT_AUTHOR_NAME": "Korrnals",
                "GIT_AUTHOR_EMAIL": "Korrnals@users.noreply.github.com",
                "GIT_COMMITTER_NAME": "Korrnals",
                "GIT_COMMITTER_EMAIL": "Korrnals@users.noreply.github.com"})
    ok = run("commit-tree", tree, "-m", "public: snapshot")
    assert ok.returncode == 0, ok.stderr
    shown = run("cat-file", "commit", ok.stdout.strip()).stdout
    assert shown.startswith(f"tree {tree}\n")
    assert "author Korrnals <Korrnals@users.noreply.github.com>" in shown
    assert "committer Korrnals <Korrnals@users.noreply.github.com>" in shown


def test_plan_authors_snapshot_identity_in_a_bare_env(tmp_path):
    """The third-path closure (commit-tree lives in the tool, not only in the
    pod specs): a full `plan --fast` in the pod env shape succeeds — before
    the fix build_snapshot's commit-tree died with exit 128 — and reports the
    identity it becomes public: the CR-032 robot, not a machine guess."""
    (home := tmp_path / "home").mkdir()
    repo = tmp_path / "baretool"
    repo.mkdir()
    bare = _bare_git_env(home)
    with_ident = {**bare,
                  "GIT_AUTHOR_NAME": "Korrnals",
                  "GIT_AUTHOR_EMAIL": "Korrnals@users.noreply.github.com",
                  "GIT_COMMITTER_NAME": "Korrnals",
                  "GIT_COMMITTER_EMAIL": "Korrnals@users.noreply.github.com"}

    def g(*a: str, env: dict[str, str]) -> None:
        subprocess.run(["git", *a], cwd=str(repo), env=env, capture_output=True,
                       text=True, check=True)

    # fixture repo WITHOUT the build_repo user.name/user.email config lines —
    # the identity-less shape of the pods; the bootstrap commits carry it via env
    g("-c", "init.defaultBranch=main", "init", "-q", env=bare)
    write(repo, {**FILES, "public-surface.txt": MANIFEST})
    g("add", "--", ".", env=bare)
    g("commit", "-q", "-m", "c1", env=with_ident)
    proc = subprocess.run([sys.executable, str(TOOL), "plan", "--fast"], cwd=str(repo),
                          env=bare, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "authored as: Korrnals <Korrnals@users.noreply.github.com>" in proc.stdout
    # resume-relevant: plan writes nothing into the repository — the identity
    # defaults touch commit objects only, never the tree or the refs
    refs = subprocess.run(["git", "for-each-ref", "--format=%(refname)"], cwd=str(repo),
                          env=bare, capture_output=True, text=True, check=True).stdout.split()
    assert refs == ["refs/heads/main"]

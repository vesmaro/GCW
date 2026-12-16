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
            "MAKEFLAGS", "MFLAGS", "MAKELEVEL", "MAKEOVERRIDES"}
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

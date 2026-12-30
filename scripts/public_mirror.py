#!/usr/bin/env python3
"""Public mirror of the private GCW repository (ADR 0037).

The private repository stays private. This tool renders the PUBLIC tree —
the private tree filtered by ``public-surface.txt`` — and publishes it as a
chain of snapshot commits on the orphan branch ``public/main`` that carries
no private history.

  plan      dry run: what would be published + every gate; writes nothing
  sync      gates + snapshot commit on public/main (+ tag, + push)
  push      publish an ALREADY-built snapshot: the branch (fast-forward only)
            and every local public tag the remote lacks — the second phase of
            the cluster job (gates ran in build; CR-090 wave)
  enable    add the ``public`` remote and verify read access to it
  disable   remove the ``public`` remote and the local public/main branch
  check     cheap: is every top-level entry classified in the manifest?

Invariants — each one is enforced, and a refusal writes nothing:

  * public-surface.txt is the single source of truth: default-deny, the
    longest matching rule wins, every top-level entry must be classified;
  * zero content transformation — every published file is byte-identical to
    the private blob (re-checked by re-hashing the rendered export);
  * snapshot objects are created by git plumbing through a temporary index
    and a temporary object store: the working tree, the real index and the
    real object store are untouched until every gate has passed;
  * gates: (a) strict blocklist scan, (b) structure, (c) self-sufficiency
    (``make verify`` + pytest in a sandboxed clone of the snapshot: its own
    HOME and its own test virtualenv — nothing the clone runs can reach the
    operator's real home or depend on the host's installed packages), (d)
    link integrity;
  * push is fast-forward only; ``--rerender`` opts into --force-with-lease;
    the push URL can carry a token read from the ``GCW_PUBLIC_PUSH_TOKEN_FILE``
    file (docs/en/public-mirror.md), otherwise the credential helper applies.

Exit codes: 0 OK / 2 refused (gate, manifest, fast-forward, usage) / 1 bug.
Full page: docs/en/public-mirror.md.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import pwd
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

PROG = "public_mirror.py"
MANIFEST = "public-surface.txt"
PUBLIC_BRANCH = "refs/heads/public/main"
PUBLIC_TAG_PREFIX = "refs/public-tags/"
PUBLIC_REMOTE = "public"
REMOTE_BRANCH = "refs/heads/main"
MAX_FILE_BYTES = 5 * 1024 * 1024
GATE_SCRIPT = Path(__file__).resolve().parent / "public_readiness_gate.py"
LIST_CAP = 200
SELFTEST_TIMEOUT_S = 60 * 30
PROVISION_TIMEOUT_S = 60 * 15
# Set this to a readable file holding the GitHub token (one line) and the
# push authenticates over git's GIT_ASKPASS: the helper answers the Username
# prompt with `x-access-token` and the Password prompt with the file's token,
# so the secret never enters an argv element, a URL, a printed line or a kept
# log (CR-090 wave; the userinfo-in-URL form it replaces was visible in
# /proc/<pid>/cmdline of the git process). Unset, the push goes through git's
# credential helper exactly as before.
PUSH_TOKEN_FILE_VAR = "GCW_PUBLIC_PUSH_TOKEN_FILE"
# The dev triple the self-sufficiency gate installs into its sandbox virtualenv
# when the snapshot does not carry a requirements-dev.txt of its own.
SELFTEST_DEV_DEPS = ("pytest>=7.0", "jsonschema>=4.0", "pyyaml>=6.0")
TAG_RE = re.compile(r"^v\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
EXIT_OK = 0
EXIT_REFUSED = 2

# Variables that would point a child git away from the repository discovered
# from the current directory. The tool always discovers the repository itself
# and passes its own GIT_INDEX_FILE / GIT_OBJECT_DIRECTORY explicitly.
_GIT_LOCATION_VARS = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_NAMESPACE", "GIT_PREFIX",
)
# Outer-make state: the self-sufficiency run must not inherit the flags of the
# `make public-*` invocation that started this script.
_MAKE_INHERITANCE_VARS = (
    "MAKEFLAGS", "MFLAGS", "MAKELEVEL", "MAKEOVERRIDES", "MAKE_TERMOUT", "MAKE_TERMERR",
)
# Credentials must never reach the gate (c) sandbox, which installs and runs
# snapshot test code (K5 phase intent; the mount files stay, the exported env
# vars of the same secret do not — a compromised dev dependency reads env).
_SECRET_ENV_VARS = ("GCW_RELEASE_TOKEN", "GH_TOKEN", "GITHUB_TOKEN", "GCW_HUB_TOKEN")

# The fixed robot identity of the snapshot commit and the public release tag
# (CR-032 — byte-identical to every snapshot made so far). Cluster pods carry
# no git config at all: bug cc5e010e, `git commit-tree` died there with exit
# 128 "unable to auto-detect email address". Both pod entrances supply these
# exact vars in the container env (run_mirror_cluster.sh, mirror_reconcile.py
# GIT_IDENTITY_ENV); the commit/tag sites below apply the same defaults when
# the environment lacks them, so no entrance can publish an object under a
# machine-guessed identity. Explicit GIT_* env always wins. Identity is baked
# into the commit/tag OBJECTS only — the content tree is computed before and
# independently of it, so the trailer-based resume in mirror_release.py is
# unaffected.
SNAPSHOT_IDENTITY = {
    "GIT_AUTHOR_NAME": "Korrnals",
    "GIT_AUTHOR_EMAIL": "Korrnals@users.noreply.github.com",
    "GIT_COMMITTER_NAME": "Korrnals",
    "GIT_COMMITTER_EMAIL": "Korrnals@users.noreply.github.com",
}


def snapshot_identity_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """The identity vars the child git still lacks: defaults fill a bare
    environment only — a var carried by the caller's env dict or the process
    environment (the pod specs, an explicit operator choice) wins untouched."""
    carried = {key for key in SNAPSHOT_IDENTITY
               if key in (extra or {}) or key in os.environ}
    return {key: value for key, value in SNAPSHOT_IDENTITY.items() if key not in carried}


class Refused(Exception):
    """A refusal with an operator-facing explanation (exit 2)."""


def mask_url(text: str) -> str:
    """Never show credentials embedded in a URL."""
    return re.sub(r"(://)[^/@\s]+@", r"\1***@", text)


def child_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    drop = set(_GIT_LOCATION_VARS) | set(_MAKE_INHERITANCE_VARS) | set(_SECRET_ENV_VARS)
    env = {key: value for key, value in os.environ.items() if key not in drop}
    if extra:
        env.update(extra)
    return env


# Everything in the child environment that would let a process resolve the
# operator's real home (or leak state into the run through it). The gate
# redirects each of them into its own sandbox directory.
_HOME_RESOLVING_VARS = {
    "XDG_CONFIG_HOME": "config",
    "XDG_CACHE_HOME": "cache",
    "XDG_DATA_HOME": "data",
    "XDG_STATE_HOME": "state",
    "XDG_RUNTIME_DIR": "runtime",
}
# Python interpreter state inherited from the outer run: the sandbox venv is
# meant to be exactly what it installs itself, nothing the host happens to
# carry — and a leaked PYTHONPATH/VIRTUAL_ENV would blur that boundary.
_PYTHON_INHERIT_VARS = ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE")


def sandbox_env(home: Path, venv_bin: Path | None = None) -> dict[str, str]:
    """The environment of the self-sufficiency gate's child runs: HOME (and
    every XDG path and TMPDIR with it) inside the gate's sandbox directory,
    so that no test of the snapshot clone can write into the operator's real
    home — structurally, not by discipline. The rest of the environment
    (PATH etc.) is passed through; with ``venv_bin`` the sandbox virtualenv
    goes first on PATH and poses as VIRTUAL_ENV."""
    for directory in (home, home / "tmp", *(home / sub for sub in _HOME_RESOLVING_VARS.values())):
        directory.mkdir(parents=True, exist_ok=True)
    env = child_env()
    env["HOME"] = str(home)
    env["TMPDIR"] = str(home / "tmp")
    for var, sub in _HOME_RESOLVING_VARS.items():
        env[var] = str(home / sub)
    for var in _PYTHON_INHERIT_VARS:
        env.pop(var, None)
    env.pop("VIRTUAL_ENV", None)
    if venv_bin is not None:
        env["VIRTUAL_ENV"] = str(venv_bin.parent)
        env["PATH"] = os.pathsep.join([str(venv_bin), env.get("PATH", "")])
    return env


def _failed(args: tuple[str, ...], proc: subprocess.CompletedProcess) -> Refused:
    tail = "\n".join(proc.stderr.decode("utf-8", "replace").strip().splitlines()[-5:])
    return Refused(mask_url(f"git {' '.join(args)} failed (exit {proc.returncode})\n{tail}"))


# ── Repository ────────────────────────────────────────────────────────────────


class Repo:
    """The private repository, discovered from the current directory."""

    def __init__(self) -> None:
        self.top = Path(".")
        self.objects = Path()
        self.hash_algo, self.null_oid = "sha1", "0" * 40
        proc = self.git("rev-parse", "--show-toplevel", check=False)
        if proc.returncode != 0:
            raise Refused("not inside a git repository — run from the repository "
                          "(or one of its worktrees).")
        self.top = Path(os.fsdecode(proc.stdout.strip()))
        objects = os.fsdecode(self.git("rev-parse", "--git-path", "objects").stdout.strip())
        self.objects = Path(objects) if os.path.isabs(objects) else (self.top / objects).resolve()
        fmt = self.git("rev-parse", "--show-object-format", check=False)
        if fmt.returncode == 0 and fmt.stdout.strip() == b"sha256":
            self.hash_algo, self.null_oid = "sha256", "0" * 64

    def git(self, *args: str, env: dict[str, str] | None = None,
            input_bytes: bytes | None = None, check: bool = True,
            cwd: Path | None = None) -> subprocess.CompletedProcess:
        proc = subprocess.run(["git", *args], cwd=str(cwd or self.top), env=child_env(env),
                              input=input_bytes, capture_output=True)
        if check and proc.returncode != 0:
            raise _failed(args, proc)
        return proc

    def blob_oid(self, data: bytes) -> str:
        digest = hashlib.new(self.hash_algo)
        digest.update(b"blob %d\0" % len(data))
        digest.update(data)
        return digest.hexdigest()


# ── Manifest ──────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Rule:
    verb: str  # "include" | "exclude"
    path: str  # repository-relative, no trailing slash


@dataclass(frozen=True)
class Entry:
    mode: str  # "100644" | "100755" | "120000" | "160000" | …
    otype: str  # "blob" | "commit" | …
    oid: str
    path: str


class Manifest:
    """Parsed public-surface.txt: include/exclude rules, nothing else."""

    def __init__(self, text: str) -> None:
        self.rules: list[Rule] = []
        seen: dict[str, int] = {}
        for lineno, raw in enumerate(text.splitlines(), start=1):
            body = raw.split("#", 1)[0].strip()
            if not body:
                continue
            parts = body.split()
            if len(parts) != 2 or parts[0] not in ("include", "exclude"):
                raise Refused(f"{MANIFEST}:{lineno}: expected 'include <path>' or "
                              f"'exclude <path>', got: {raw.strip()!r}")
            path = self._normalize(parts[1], lineno)
            if path in seen:
                raise Refused(f"{MANIFEST}:{lineno}: duplicate rule for '{path}' "
                              f"(first rule on line {seen[path]})")
            seen[path] = lineno
            self.rules.append(Rule(parts[0], path))
        if not self.rules:
            raise Refused(f"{MANIFEST} contains no rules")

    @staticmethod
    def _normalize(path: str, lineno: int) -> str:
        norm = path.rstrip("/")
        if (not norm or path.startswith("/") or re.search(r"[\s#*?\[\]!\\]", norm)
                or any(seg in ("", ".", "..") for seg in norm.split("/"))):
            raise Refused(f"{MANIFEST}:{lineno}: invalid path {path!r} — use a "
                          "repository-relative path: no leading slash, no globs, "
                          "no '..', no whitespace.")
        return norm

    def decide(self, path: str) -> Rule:
        """The longest matching rule; None never escapes — default-deny is a rule."""
        best: Rule | None = None
        for rule in self.rules:
            if (path == rule.path or path.startswith(rule.path + "/")) and (
                    best is None or len(rule.path) > len(best.path)):
                best = rule
        if best is None:
            raise Refused(f"{MANIFEST} has no rule for '{path}'")
        return best


@dataclass
class Classification:
    top: dict[str, tuple[Rule, int, int]]  # entry -> (its rule, published, excluded)
    included: list[Entry]
    excluded: list[Entry]


def classify(manifest: Manifest, entries: list[Entry]) -> Classification:
    by_path = {rule.path: rule for rule in manifest.rules}
    top = sorted({entry.path.split("/", 1)[0] for entry in entries})
    missing = [entry for entry in top if entry not in by_path]
    if missing:
        raise Refused(
            f"unclassified top-level entries: {', '.join(repr(m) for m in missing)}\n"
            f"Every top-level entry needs an 'include <entry>' or 'exclude <entry>' line in "
            f"{MANIFEST} (default-deny: nothing is published until it is classified). "
            "Add the line with a comment explaining the decision, then re-run.")
    counts = {entry: [0, 0] for entry in top}
    included: list[Entry] = []
    excluded: list[Entry] = []
    for entry in entries:
        rule = manifest.decide(entry.path)
        counts[entry.path.split("/", 1)[0]][0 if rule.verb == "include" else 1] += 1
        (included if rule.verb == "include" else excluded).append(entry)
    return Classification({entry: (by_path[entry], *counts[entry]) for entry in top},
                         included, excluded)


# ── Snapshot (built entirely in a temporary object store) ─────────────────────


@dataclass
class Snapshot:
    ref: str
    source_commit: str
    entries: list[Entry]
    manifest: Manifest
    cls: Classification
    parent: str | None
    label: str
    workdir: Path = field(default_factory=lambda: Path(tempfile.mkdtemp(prefix="public-mirror-")))
    objdir: Path = field(init=False)
    index: Path = field(init=False)
    export: Path = field(init=False)
    tree: str = ""
    commit: str = ""
    message: bytes = b""
    dates: dict[str, str] = field(init=False)

    def __post_init__(self) -> None:
        self.objdir = self.workdir / "objects"
        self.index = self.workdir / "index"
        self.export = self.workdir / "export"
        self.objdir.mkdir()
        stamp = f"{int(time.time())} +0000"
        self.dates = {"GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}

    def index_env(self, repo: Repo, *, dry: bool) -> dict[str, str]:
        """GIT_INDEX_FILE for the temporary index. dry=True additionally routes
        every NEW object into the temporary store (reads fall through to the
        real one); dry=False writes into the real object store."""
        env = {"GIT_INDEX_FILE": str(self.index)}
        if dry:
            env["GIT_OBJECT_DIRECTORY"] = str(self.objdir)
            env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = str(repo.objects)
        return env

    def subject(self) -> str:
        return self.message.split(b"\n", 1)[0].decode()


def _parse_ls_tree(raw: bytes) -> list[Entry]:
    out: list[Entry] = []
    for record in raw.split(b"\0"):
        if not record:
            continue
        meta, _, path = record.partition(b"\t")
        mode, otype, oid = meta.decode("ascii").split(" ")
        out.append(Entry(mode, otype, oid, os.fsdecode(path)))
    return out


def resolve_commit(repo: Repo, ref: str) -> str:
    proc = repo.git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False)
    if proc.returncode != 0:
        raise Refused(f"cannot resolve --ref {ref!r}: not a commit in this repository")
    return proc.stdout.decode().strip()


def tree_of(repo: Repo, commit: str) -> str:
    return repo.git("rev-parse", f"{commit}^{{tree}}").stdout.decode().strip()


def public_tip(repo: Repo) -> str | None:
    proc = repo.git("rev-parse", "--verify", "--quiet", f"{PUBLIC_BRANCH}^{{commit}}", check=False)
    return proc.stdout.decode().strip() if proc.returncode == 0 else None


def _commit_tree(repo: Repo, snapshot: Snapshot, env: dict[str, str]) -> str:
    args = ["commit-tree", snapshot.tree]
    if snapshot.parent:
        args += ["-p", snapshot.parent]
    # the identity default is decided per call, identically in build_snapshot
    # and materialize (same process, same env) — the reproducibility assert in
    # materialize holds
    return repo.git(*args, env={**snapshot_identity_env(env), **env, **snapshot.dates},
                    input_bytes=snapshot.message).stdout.decode().strip()


def build_snapshot(repo: Repo, ref: str, parent: str | None, label: str | None = None) -> Snapshot:
    """Filter the tree of ``ref`` through the manifest and shape the snapshot
    commit. Tree and commit objects live in the temporary object store."""
    source_commit = resolve_commit(repo, ref)
    source_tree = tree_of(repo, source_commit)
    entries = _parse_ls_tree(repo.git("ls-tree", "-r", "-z", "--full-tree", source_tree).stdout)
    if MANIFEST not in {entry.path for entry in entries}:
        raise Refused(f"{MANIFEST} is not tracked in {ref} ({source_commit[:12]}) — the public "
                      "surface cannot be decided. Add the manifest to the tree first.")
    manifest = Manifest(repo.git("show", f"{source_commit}:{MANIFEST}").stdout.decode("utf-8"))
    cls = classify(manifest, entries)
    snapshot = Snapshot(ref=ref, source_commit=source_commit, entries=entries, manifest=manifest,
                        cls=cls, parent=parent, label=label or source_commit[:12])
    try:
        env = snapshot.index_env(repo, dry=True)
        repo.git("read-tree", source_tree, env=env)
        excluded_paths = [entry.path for entry in cls.excluded]
        if excluded_paths:
            payload = b"\0".join(path.encode() for path in excluded_paths) + b"\0"
            repo.git("update-index", "--force-remove", "-z", "--stdin", env=env, input_bytes=payload)
        indexed = {os.fsdecode(p) for p in repo.git("ls-files", "-z", env=env).stdout.split(b"\0") if p}
        if indexed != {entry.path for entry in cls.included}:
            raise Refused("internal error: the filtered index does not equal the manifest decision")
        snapshot.tree = repo.git("write-tree", env=env).stdout.decode().strip()
        snapshot.message = (
            f"public: snapshot {snapshot.label} from {source_commit[:12]}\n\n"
            f"source-ref: {ref}\n"
            f"source-commit: {source_commit}\n"
            f"public-tree: {snapshot.tree}\n"
        ).encode()
        snapshot.commit = _commit_tree(repo, snapshot, env)
    except BaseException:
        shutil.rmtree(snapshot.workdir, ignore_errors=True)
        raise
    return snapshot


# ── Render: byte-exact export of the public tree ──────────────────────────────


def _feed(pipe, data: bytes) -> None:
    try:
        pipe.write(data)
        pipe.close()
    except OSError:
        pass  # the reader side failed first; the error is reported there


def _read_exact(stream, size: int) -> bytes:
    chunks: list[bytes] = []
    remaining = size
    while remaining:
        chunk = stream.read(remaining)
        if not chunk:
            raise Refused("git cat-file ended its output early")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _materialize(export: Path, entry: Entry, data: bytes) -> None:
    rel = PurePosixPath(entry.path)
    if rel.is_absolute() or ".." in rel.parts:
        raise Refused(f"unsafe path in the source tree: {entry.path!r}")
    target = export.joinpath(*rel.parts)
    target.parent.mkdir(parents=True, exist_ok=True)
    if entry.mode == "120000":
        os.symlink(os.fsdecode(data), target)
    else:
        target.write_bytes(data)
        os.chmod(target, 0o755 if entry.mode == "100755" else 0o644)


def render(repo: Repo, snapshot: Snapshot) -> Path:
    """Write every published blob to the export directory, byte for byte."""
    export = snapshot.export
    export.mkdir()
    by_oid: dict[str, list[Entry]] = {}
    for entry in snapshot.cls.included:
        if entry.otype == "blob":
            by_oid.setdefault(entry.oid, []).append(entry)
    if not by_oid:
        return export
    feed = "".join(f"{oid}\n" for oid in by_oid).encode("ascii")
    err_path = snapshot.workdir / "cat-file.err"
    with open(err_path, "wb") as err:
        proc = subprocess.Popen(["git", "cat-file", "--batch"], cwd=str(repo.top),
                                env=child_env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=err)
        writer = threading.Thread(target=_feed, args=(proc.stdin, feed), daemon=True)
        writer.start()
        try:
            for oid, entries in by_oid.items():
                header = proc.stdout.readline().split()
                if len(header) == 2 and header[1] == b"missing":
                    raise Refused(f"object {oid} is missing from the repository "
                                  f"(needed for {entries[0].path})")
                if len(header) != 3:
                    raise Refused(f"unexpected 'git cat-file' header for {oid}: {header!r}")
                data = _read_exact(proc.stdout, int(header[2]))
                proc.stdout.read(1)  # the LF that terminates every object
                for entry in entries:
                    _materialize(export, entry, data)
        finally:
            if proc.poll() is None:
                proc.kill()
            writer.join(timeout=5)
            proc.wait()
    if proc.returncode != 0:
        raise Refused(f"git cat-file failed (exit {proc.returncode}): "
                      f"{err_path.read_text('utf-8', 'replace').strip()}")
    return export


def _symlink_findings(path: Path, rel: str, expected: dict[str, Entry]) -> list[str]:
    if not path.is_symlink():
        return [f"symlink was not rendered as a symlink: {rel}"]
    target = os.readlink(path)
    if PurePosixPath(target).is_absolute():
        return [f"absolute symlink: {rel} -> {target}"]
    resolved = os.path.normpath(str(PurePosixPath(rel).parent / target))
    if resolved.startswith(".."):
        return [f"symlink escapes the tree: {rel} -> {target}"]
    if resolved not in expected:
        return ["symlink points outside the published set (dangling in the public tree): "
                f"{rel} -> {target}"]
    return []


def verify_render(repo: Repo, snapshot: Snapshot, export: Path) -> tuple[list[str], dict]:
    """Re-read the export from disk. A byte that differs from the source blob
    is a hard refusal (the zero-transformation invariant); the structural
    properties of the public tree come back as findings."""
    findings: list[str] = []
    expected = {entry.path: entry for entry in snapshot.cls.included}
    seen: set[str] = set()
    largest = (0, "")
    executable = symlinks = 0
    for root, dirs, files in os.walk(export):
        here = Path(root)
        if not dirs and not files:
            findings.append(f"empty directory: {here.relative_to(export).as_posix()}")
        for name in list(files) + [d for d in dirs if (here / d).is_symlink()]:
            path = here / name
            rel = os.fsdecode(path.relative_to(export))
            seen.add(rel)
            entry = expected.get(rel)
            if entry is None:
                findings.append(f"unexpected file in the export: {rel}")
            elif entry.otype == "commit" or entry.mode == "160000":
                findings.append(f"gitlink/submodule is not publishable: {rel}")
            elif entry.otype != "blob" or entry.mode not in ("100644", "100755", "120000"):
                findings.append(f"unsupported entry {entry.mode} {entry.otype}: {rel}")
            elif entry.mode == "120000":
                symlinks += 1
                findings += _symlink_findings(path, rel, expected)
            else:
                if bool(stat.S_IMODE(path.lstat().st_mode) & 0o111) != (entry.mode == "100755"):
                    findings.append(f"executable bit differs from the source: {rel}")
                executable += entry.mode == "100755"
                data = path.read_bytes()
                if repo.blob_oid(data) != entry.oid:
                    raise Refused(f"byte identity violated for {rel}: the rendered file does not "
                                  "hash to the source blob — nothing is published.")
                largest = max(largest, (len(data), rel))
                if len(data) > MAX_FILE_BYTES:
                    findings.append(f"file larger than {MAX_FILE_BYTES // (1024 * 1024)} MiB: "
                                    f"{rel} ({len(data)} B)")
    for missing in sorted(set(expected) - seen):
        entry = expected[missing]
        if entry.otype == "commit" or entry.mode == "160000":
            findings.append(f"gitlink/submodule is not publishable: {missing}")
        else:
            findings.append(f"missing from the export: {missing}")
    if ".gitmodules" in expected:
        findings.append("submodule configuration (.gitmodules) is present — the public tree "
                        "must not carry submodules")
    return findings, {"largest": largest, "executable": executable, "symlinks": symlinks}


# ── Gates ──────────────────────────────────────────────────────────────────────


@dataclass
class Gate:
    key: str
    title: str
    ok: bool = True
    lines: list[str] = field(default_factory=list)

    def fail(self, line: str) -> None:
        self.ok = False
        self.lines.append(line)


def gate_blocklist(export: Path) -> Gate:
    """(a) Strict blocklist scan of the export. The gate honors only the
    reviewed allowlist of its own (private) repository — never one carried
    by the scanned tree — so an export cannot weaken the gate."""
    gate = Gate("a", "strict blocklist scan")
    if not GATE_SCRIPT.is_file():
        raise Refused(f"gate script not found next to this tool: {GATE_SCRIPT}")
    proc = subprocess.run([sys.executable, str(GATE_SCRIPT), "--root", str(export),
                           "--strict", "--scan-allowlist-copy"],
                          env=child_env(), capture_output=True, text=True)
    gate.lines += [line for line in proc.stdout.splitlines() if line.strip()]
    if proc.returncode != 0:
        gate.ok = False
        gate.lines.append(f"public_readiness_gate.py --strict exited {proc.returncode}")
    return gate


def gate_structure(findings: list[str], stats: dict) -> Gate:
    """(b) No symlink outside, no gitlink, no empty directory, no oversized
    file, executable bits exactly as in the source."""
    gate = Gate("b", "structure")
    for finding in findings:
        gate.fail(finding)
    size, name = stats["largest"]
    gate.lines.insert(0, f"largest file {size} B ({name or 'none'}), "
                         f"{stats['executable']} executable, {stats['symlinks']} symlink(s)")
    return gate


def _run_logged(cmd: list[str], cwd: Path, log: Path, timeout: int,
                env: dict[str, str] | None = None, **popen_kwargs) -> int:
    """Exit code of cmd, or -1 on timeout (the whole process group is killed).
    ``popen_kwargs`` reach subprocess.Popen — the gate (c) drop-privileges
    executor passes ``user=``/``group=`` through them (eb1f20ae)."""
    with open(log, "wb") as handle:
        proc = subprocess.Popen(cmd, cwd=str(cwd), env=env if env is not None else child_env(),
                                stdout=handle, stderr=subprocess.STDOUT, start_new_session=True,
                                **popen_kwargs)
        try:
            return proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            return -1


# The self-sufficiency gate must never run its sandboxed steps as uid 0
# (eb1f20ae): the snapshot suite simulates failures with chmod-denials —
# 000-mode /proc files in the argv-shield sweep, read-only .git trees in the
# installer profile tests — and root silently bypasses DAC, so those tests
# assert backwards under uid 0 and the gate reports a FALSE RED on a healthy
# tree. The pre-cluster era ran this same suite through setpriv to a `tester`
# account (scripts/ci/run_test_cluster.sh); the cluster-era gate lost that
# when it moved into a root pod. Both entrances — the pre-cut plan pod
# (run_mirror_cluster.sh: plan) and the delivery build phase
# (mirror_release.py: sync) — run the gate through gate_selftest below, so
# the executor lives here, on the shared path.
_ROOTLESS_ACCOUNTS = (("uid", 1000), ("name", "tester"), ("name", "nobody"))


def _unprivileged_identity() -> pwd.struct_passwd | None:
    """The first existing unprivileged account the sandboxed steps can run
    under: uid 1000 (the authoring-box semantics the suite was written on),
    then `tester` (the run_test_cluster.sh precedent), then `nobody` (present
    on every Linux). None when the environment offers no account at all."""
    for kind, key in _ROOTLESS_ACCOUNTS:
        try:
            record = pwd.getpwuid(key) if kind == "uid" else pwd.getpwnam(key)
        except KeyError:
            continue
        if record.pw_uid != 0:
            return record
    return None


def _rootless_executor() -> pwd.struct_passwd | None:
    """The gate (c) executor decision: None when this process is already
    unprivileged (the normal path, unchanged); the account record when running
    as root and a drop is possible; a NAMED REFUSAL when running as root and no
    unprivileged account exists — an explicit verdict on the environment, not
    a red on the tree."""
    if os.geteuid() != 0:
        return None
    record = _unprivileged_identity()
    if record is None:
        raise Refused(
            "gate (c) cannot validate denial tests as root — the snapshot suite "
            "simulates failures through chmod-denials and uid 0 bypasses them, so "
            "a root run would report a false red on a healthy tree. This "
            "environment offers no unprivileged account to drop to (checked: uid "
            "1000, `tester`, `nobody`); run the mirror from a non-root user, or "
            "provision one in the container (e.g. `useradd -m tester`).")
    return record


def _hand_over_tree(root: Path, uid: int, gid: int) -> None:
    """Give `root` and everything under it to the dropped executor — box
    semantics: the tree is owned by the user running it (git's ownership
    checks, the suite's writes inside the clone and its sandboxed HOME all
    follow from this). Symlinks are chowned themselves, never their targets."""
    for dirpath, dirnames, filenames in os.walk(root):
        os.chown(dirpath, uid, gid, follow_symlinks=False)
        for name in dirnames + filenames:
            os.chown(os.path.join(dirpath, name), uid, gid, follow_symlinks=False)


def _provision_test_venv(gate: Gate, sandbox: Path, venv_dir: Path) -> Path | None:
    """A virtualenv for the self-sufficiency run, installed inside the gate's
    own sandbox from the snapshot's requirements-dev.txt (or the pinned dev
    triple in snapshots that do not carry one). The gate must not depend on
    what happens to be importable on the host PATH — that dependence is what
    once made the gate look green on one box and unsatisfiable on another
    (MIRROR-GC1). A provisioning failure refuses the gate with the fix: an
    honest red instead of a machine-dependent half-pass."""
    venv_dir.parent.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run([sys.executable, "-m", "venv", str(venv_dir)],
                              capture_output=True, text=True, env=child_env(),
                              timeout=PROVISION_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        gate.fail(f"creating the sandbox virtualenv timed out after "
                  f"{PROVISION_TIMEOUT_S // 60} min — the machine is not able to "
                  "provision the gate's own test environment; run the mirror sync "
                  "from a machine that can.")
        return None
    if proc.returncode != 0:
        gate.fail("cannot create the sandbox virtualenv "
                  f"({sys.executable} -m venv, exit {proc.returncode}) — the "
                  "self-sufficiency gate provisions its own test environment and "
                  "must not fall back to the host's packages. Most often this is "
                  "the ensurepip/venv module missing from the system python "
                  "(install the distribution's venv package, e.g. "
                  "python3-venv).\n" + "\n".join(proc.stderr.strip().splitlines()[-5:]))
        return None
    venv_python = venv_dir / "bin" / "python"
    requirements = sandbox / "requirements-dev.txt"
    if requirements.is_file():
        spec = ["-r", "requirements-dev.txt"]
        source = "the snapshot's requirements-dev.txt"
    else:
        spec = list(SELFTEST_DEV_DEPS)
        source = "the pinned dev triple (pytest, jsonschema, pyyaml)"
    try:
        proc = subprocess.run([str(venv_python), "-m", "pip", "install", "--quiet", *spec],
                              capture_output=True, text=True, env=child_env(),
                              cwd=str(sandbox), timeout=PROVISION_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        gate.fail(f"installing {source} into the sandbox virtualenv timed out after "
                  f"{PROVISION_TIMEOUT_S // 60} min — a box that cannot provision the "
                  "dev dependencies must see this honest refusal, not a partial pass; "
                  "run the mirror sync from a machine that can install them.")
        return None
    if proc.returncode != 0:
        gate.fail(f"cannot install {source} into the sandbox virtualenv (pip exit "
                  f"{proc.returncode}) — the gate must not fall back to the host's "
                  "packages, and a box without pip network access cannot run the "
                  "self-sufficiency gate; run the mirror sync from a machine that "
                  "can install these dev dependencies.\n"
                  + "\n".join(proc.stderr.strip().splitlines()[-5:]))
        return None
    return venv_python


def gate_selftest(repo: Repo, snapshot: Snapshot) -> Gate:
    """(c) Clone the snapshot the way a public user would and run the
    repository's own checks there: ``make verify`` and the full pytest suite.
    Both run inside the sandbox — HOME, the XDG paths and TMPDIR point into
    the sandbox directory and the test packages come from the sandbox's own
    virtualenv — so a run can neither write into the operator's real home nor
    pass because of whatever the host happens to have installed (MIRROR-GC1).
    The sandboxed steps never run as uid 0: under root this gate drops
    privileges to an unprivileged account, and refuses by name when the
    environment has none — a root run cannot mean anything while checking
    chmod-denials, so it is never reported as a red on the tree (eb1f20ae)."""
    gate = Gate("c", "self-sufficiency (make verify + pytest in a sandboxed clone of "
                     "the snapshot: sandboxed HOME, own test venv)")
    # the executor is decided before the sandbox is built: a refusal is a
    # verdict on the environment, not work wasted on the tree.
    executor = _rootless_executor()
    make = shutil.which("make")
    if make is None:
        gate.fail("`make` is not on PATH — the self-sufficiency gate cannot run")
        return gate
    simulacrum = snapshot.workdir / "simulacrum.git"
    repo.git("init", "-q", "--bare", str(simulacrum))
    repo.git("--git-dir", str(simulacrum), "symbolic-ref", "HEAD", REMOTE_BRANCH)
    repo.git("push", "-q", str(simulacrum), f"{snapshot.commit}:{REMOTE_BRANCH}",
             env={"GIT_OBJECT_DIRECTORY": str(snapshot.objdir),
                  "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(repo.objects)})
    sandbox = snapshot.workdir / "sandbox"
    repo.git("-c", "core.autocrlf=false", "clone", "-q", str(simulacrum), str(sandbox))
    head = repo.git("rev-parse", "HEAD", cwd=sandbox).stdout.decode().strip()
    dirty = repo.git("status", "--porcelain", cwd=sandbox).stdout.decode().strip()
    if head != snapshot.commit or dirty:
        gate.fail(f"the sandbox clone does not match the snapshot (HEAD {head[:12]}, "
                  f"{'clean' if not dirty else 'dirty'} status)")
        return gate
    venv_python = _provision_test_venv(gate, sandbox, snapshot.workdir / "venv")
    if venv_python is None:
        return gate
    env = sandbox_env(snapshot.workdir / "home", venv_python.parent)
    logs = snapshot.workdir / "logs"
    logs.mkdir()
    run_kwargs: dict[str, int] = {}
    if executor is not None:
        # the tree goes with the drop: the unprivileged executor must own the
        # sandbox clone, the venv, the sandboxed home and the logs (the HOME
        # the steps see is sandbox_env's tmp area inside the workdir).
        _hand_over_tree(snapshot.workdir, executor.pw_uid, executor.pw_gid)
        run_kwargs = {"user": executor.pw_uid, "group": executor.pw_gid}
        gate.lines.append(f"running as uid 0: the sandboxed steps drop to "
                          f"'{executor.pw_name}' (uid {executor.pw_uid}) — denial "
                          "tests are meaningless to root (eb1f20ae)")
    steps = (
        ("make verify", [make, "verify", f"PY={venv_python}"], logs / "make-verify.log"),
        ("pytest", [str(venv_python), "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"],
         logs / "pytest.log"),
    )
    for name, cmd, log in steps:
        code = _run_logged(cmd, sandbox, log, SELFTEST_TIMEOUT_S, env=env, **run_kwargs)
        if code == 0:
            tail = [line for line in log.read_text("utf-8", "replace").splitlines()[-3:] if line.strip()]
            gate.lines.append(f"{name}: green ({tail[-1] if tail else 'no output'})")
            continue
        gate.fail(f"{name} FAILED ({'timed out' if code == -1 else f'exit {code}'}) in the clone "
                  "of the snapshot — the public tree depends on something that is not published. "
                  "Fix it in the source.")
        gate.lines += [f"    {line}" for line in
                       log.read_text("utf-8", "replace").splitlines()[-30:]]
        gate.lines.append(f"full logs kept in {logs}")
    return gate


_MD_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)")
_MD_REF = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*<?([^)\s>]+)")
_HTML_LINK = re.compile(r"""(?:href|src)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
_URL_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def _link_targets(line: str) -> list[str]:
    targets = [match.group(1) for match in _MD_LINK.finditer(line)]
    targets += [match.group(1) for match in _HTML_LINK.finditer(line)]
    reference = _MD_REF.match(line)
    if reference:
        targets.append(reference.group(1))
    return targets


def _resolve_link(dest: str, doc: str) -> str | None:
    """Repository-relative path a link destination points at, resolved from
    the document that carries it; None for URLs and bare fragments."""
    target = re.split(r"[#?]", dest, 1)[0]
    if not target or _URL_SCHEME.match(target):
        return None
    parts: list[str] = [] if target.startswith("/") else list(PurePosixPath(doc).parent.parts)
    for segment in PurePosixPath(target.lstrip("/")).parts:
        if segment in (".", ""):
            continue
        if segment == "..":
            if parts:
                parts.pop()
            continue
        parts.append(segment)
    return "/".join(parts)


def gate_links(snapshot: Snapshot, export: Path) -> Gate:
    """(d) Mentions of excluded paths in the published text. A LINK to a
    path that is not published is broken in the public tree and blocks; a
    prose mention is listed for the operator's review. A mention is
    path-shaped — `drafts/…`, `drafts` in backticks, a file name — never a
    word that merely looks like a directory's name."""
    gate = Gate("d", "link integrity")
    roots = [rule.path for rule in snapshot.manifest.rules if rule.verb == "exclude"]
    if not roots:
        gate.lines.append("no excluded paths")
        return gate
    published = {entry.path for entry in snapshot.cls.included}
    shapes = []
    for root in roots:
        if any(entry.path.startswith(root + "/") for entry in snapshot.entries):
            shapes.append(re.escape(root) + r"(?=/|`)")  # a directory: followed by a slash, or in backticks
        else:
            shapes.append(re.escape(root) + r"(?![A-Za-z0-9_-])")  # a file: the whole name
    mention = re.compile(r"(?<![A-Za-z0-9_-])(" + "|".join(shapes) + r")")
    review: list[str] = []
    for entry in snapshot.cls.included:
        path = export / entry.path
        if entry.path == MANIFEST or entry.mode == "120000" or not path.is_file():
            continue  # the manifest names the excluded paths by definition
        data = path.read_bytes()
        if b"\0" in data[:8192]:
            continue
        for lineno, line in enumerate(data.decode("utf-8", "replace").splitlines(), start=1):
            if not mention.search(line):
                continue
            text = f"{entry.path}:{lineno}: {line.strip()[:160]}"
            targets = [_resolve_link(target, entry.path) for target in _link_targets(line)]
            if any(target and target.split("/", 1)[0] in roots and not _is_published(target, published)
                   for target in targets):
                gate.fail(f"link to a path that is not published (broken in the public tree): {text}")
            else:
                review.append(text)
    gate.lines.insert(0, f"{len(review)} prose mention(s) of excluded paths "
                         f"({', '.join(repr(r) for r in roots)}) listed for review "
                         "(see docs/en/public-mirror.md)")
    gate.lines += review
    return gate


def _is_published(path: str, published: set[str]) -> bool:
    """Is ``path`` a published file, or a directory with published files?"""
    return path in published or any(name.startswith(path + "/") for name in published)


def run_gates(repo: Repo, snapshot: Snapshot, *, selftest: bool) -> list[Gate]:
    export = render(repo, snapshot)
    findings, stats = verify_render(repo, snapshot, export)
    gates = [gate_blocklist(export), gate_structure(findings, stats)]
    if selftest:
        gates.append(gate_selftest(repo, snapshot))
    gates.append(gate_links(snapshot, export))
    return gates


# ── Report ─────────────────────────────────────────────────────────────────────


def diff_against_public(repo: Repo, snapshot: Snapshot) -> list[tuple[str, str]]:
    """--name-status of the filtered tree against the current public/main."""
    base = (tree_of(repo, snapshot.parent) if snapshot.parent else
            repo.git("hash-object", "-t", "tree", "--stdin", input_bytes=b"").stdout.decode().strip())
    raw = repo.git("diff-index", "--cached", "--name-status", "-z", base,
                   env=snapshot.index_env(repo, dry=True)).stdout
    parts = raw.split(b"\0")
    return [(parts[i].decode(), os.fsdecode(parts[i + 1])) for i in range(0, len(parts) - 1, 2)]


def _identity(repo: Repo) -> str:
    # same defaults as _commit_tree — the line must report the identity the
    # snapshot is actually authored with (in a bare pod: the robot, cc5e010e)
    ident = repo.git("var", "GIT_COMMITTER_IDENT",
                     env=snapshot_identity_env()).stdout.decode("utf-8", "replace").strip()
    return re.sub(r"\s+\d+ [+-]\d{4}$", "", ident)


def print_report(repo: Repo, snapshot: Snapshot, diff: list[tuple[str, str]]) -> None:
    print(f"public-mirror — ref {snapshot.ref} = {snapshot.source_commit[:12]} (private), "
          f"manifest {MANIFEST}")
    print(f"snapshot commits are authored as: {_identity(repo)} (this identity becomes public)")
    print(f"tree: {len(snapshot.entries)} files in the source, {len(snapshot.cls.included)} "
          f"published, {len(snapshot.cls.excluded)} excluded")
    print("top-level entries (rule  entry  published/excluded):")
    for entry, (rule, included, excluded) in snapshot.cls.top.items():
        print(f"  {rule.verb:<7} {entry:<24} {included}/{excluded}")
    if snapshot.parent is None:
        print(f"diff against {PUBLIC_BRANCH} (none yet — first snapshot): "
              f"{len(diff)} file(s) would be published")
    else:
        counts = {letter: sum(1 for status, _ in diff if status == letter) for letter in "AMD"}
        print(f"diff against {PUBLIC_BRANCH} = {snapshot.parent[:12]}: "
              f"{counts['A']} added, {counts['M']} modified, {counts['D']} deleted")
    for status, path in diff[:LIST_CAP]:
        print(f"  {status}\t{path}")
    if len(diff) > LIST_CAP:
        print(f"  … and {len(diff) - LIST_CAP} more")


def print_gates(gates: list[Gate]) -> bool:
    ok = True
    for gate in gates:
        ok = ok and gate.ok
        print(f"gate {gate.key} — {gate.title}: {'PASS' if gate.ok else 'FAIL'}")
        for line in gate.lines[:LIST_CAP]:
            print(f"    {line}")
        if len(gate.lines) > LIST_CAP:
            print(f"    … and {len(gate.lines) - LIST_CAP} more")
    return ok


def _cleanup(snapshot: Snapshot, *, keep_logs: bool) -> None:
    """Remove the temporary directory — on a failed self-sufficiency gate only
    the logs survive, for inspection."""
    if not keep_logs:
        shutil.rmtree(snapshot.workdir, ignore_errors=True)
        return
    for name in ("export", "sandbox", "simulacrum.git", "objects"):
        shutil.rmtree(snapshot.workdir / name, ignore_errors=True)
    for name in ("index", "cat-file.err"):
        (snapshot.workdir / name).unlink(missing_ok=True)


# ── Push policy ────────────────────────────────────────────────────────────────


def _remote_main(repo: Repo) -> str | None:
    out = repo.git("ls-remote", PUBLIC_REMOTE, REMOTE_BRANCH).stdout.decode()
    return out.split("\t", 1)[0] if out.strip() else None


def _is_ancestor(repo: Repo, older: str, newer: str) -> bool:
    return repo.git("merge-base", "--is-ancestor", older, newer, check=False).returncode == 0


def _divergence_explanation(remote: str, local: str) -> str:
    return (
        f"the public branch on the remote is not an ancestor of the local snapshot — it "
        f"diverged:\n  remote main: {remote[:12]}\n  local:       {local[:12]}\n"
        "Either someone pushed to the public repository directly, or the local public/main is "
        "stale. The tool never force-pushes on its own.\n"
        f"  - local branch behind the remote:  git fetch {PUBLIC_REMOTE} main:public/main   "
        "then re-run;\n"
        "  - a history rewrite is really intended (leak response, docs/en/public-mirror.md): "
        "add --rerender.")


def precheck_remote(repo: Repo, parent: str | None, rerender: bool) -> None:
    """Fail fast, before the slow gates: can the snapshot be a descendant of
    what the remote has? With --rerender a divergence is the point, so only a
    missing remote configuration is an error here."""
    remote = _remote_main(repo)
    if rerender or remote is None or remote == parent:
        return
    if parent is None:
        raise Refused(f"the remote already has main ({remote[:12]}) but there is no local "
                      f"{PUBLIC_BRANCH}. Restore it and re-run:  git fetch {PUBLIC_REMOTE} "
                      "main:public/main")
    if not _is_ancestor(repo, remote, parent):
        raise Refused(_divergence_explanation(remote, parent))


def check_fast_forward(repo: Repo, tip: str, rerender: bool) -> str | None:
    """The remote commit before pushing; refuses a non-fast-forward unless
    --rerender was given explicitly."""
    remote = _remote_main(repo)
    if remote == tip or remote is None:
        return remote
    if rerender or _is_ancestor(repo, remote, tip):
        return remote
    raise Refused(_divergence_explanation(remote, tip))


def materialize(repo: Repo, snapshot: Snapshot) -> None:
    """Write the gate-checked snapshot into the real object store (the same
    SHAs as in the temporary store) and advance the branch with a
    compare-and-swap on its previous value."""
    tree = repo.git("write-tree", env=snapshot.index_env(repo, dry=False)).stdout.decode().strip()
    commit = _commit_tree(repo, snapshot, {})
    if (tree, commit) != (snapshot.tree, snapshot.commit):
        raise Refused("internal error: the snapshot is not reproducible — the branch was "
                      "not moved")
    repo.git("update-ref", "-m", "public-mirror: snapshot", PUBLIC_BRANCH, commit,
             snapshot.parent or repo.null_oid)


def check_tag(repo: Repo, version: str, ref: str) -> None:
    """A public release tag labels the private release commit — nothing else:
    the private tag must exist, the snapshot must be taken from exactly that
    commit, and the public tag must not exist yet (tags are never moved)."""
    if not TAG_RE.match(version):
        raise Refused(f"--tag expects vX.Y.Z (got {version!r})")
    proc = repo.git("rev-parse", "--verify", "--quiet", f"refs/tags/{version}^{{commit}}", check=False)
    if proc.returncode != 0:
        raise Refused(f"--tag {version}: no private tag {version} exists. The public tag is cut "
                      "after the private release — cut the private release first.")
    tag_commit = proc.stdout.decode().strip()
    ref_commit = resolve_commit(repo, ref)
    if tag_commit != ref_commit:
        raise Refused(f"--tag {version}: the private tag points at {tag_commit[:12]}, but the "
                      f"snapshot would come from --ref {ref} = {ref_commit[:12]}. A public release "
                      f"tag must label the release commit itself: re-run with --ref {version}, or "
                      "publish without --tag.")
    if repo.git("rev-parse", "--verify", "--quiet", PUBLIC_TAG_PREFIX + version,
                check=False).returncode == 0:
        raise Refused(f"--tag {version}: {PUBLIC_TAG_PREFIX}{version} already exists — public "
                      "tags are never moved. A re-release needs a new version.")


def create_tag(repo: Repo, commit: str, source_commit: str, version: str,
               dates: dict[str, str]) -> str:
    # the tagger line is public too: same robot identity, same precedence
    tagger_env = {**snapshot_identity_env(dates), **dates}
    tagger = repo.git("var", "GIT_COMMITTER_IDENT",
                      env=tagger_env).stdout.decode("utf-8", "replace").strip()
    body = (f"object {commit}\ntype commit\ntag {version}\ntagger {tagger}\n\n"
            f"public: release {version} — snapshot of the private release {version}\n\n"
            f"source-commit: {source_commit}\n")
    tag_oid = repo.git("mktag", input_bytes=body.encode()).stdout.decode().strip()
    repo.git("update-ref", "-m", "public-mirror: release tag", PUBLIC_TAG_PREFIX + version,
             tag_oid, repo.null_oid)
    return tag_oid


def _remote_tags(repo: Repo) -> dict[str, str]:
    """Tag name -> tag-object id on the remote (peeled lines ignored)."""
    out = repo.git("ls-remote", PUBLIC_REMOTE, "refs/tags/").stdout.decode()
    tags: dict[str, str] = {}
    for line in out.splitlines():
        oid, _, name = line.partition("\t")
        if name.endswith("^{}") or not name.startswith("refs/tags/"):
            continue
        tags[name[len("refs/tags/"):]] = oid
    return tags


def _push_auth(repo: Repo, helper_dir: Path) -> tuple[str, dict[str, str]] | None:
    """Push authentication for ``GCW_PUBLIC_PUSH_TOKEN_FILE`` (CR-090 wave).

    When the variable points at a readable file holding one token line,
    return ``(clean HTTPS URL of the public remote, extra git env)``: a
    GIT_ASKPASS helper written into helper_dir answers git's credential
    prompts — Username with the GitHub app username ``x-access-token``,
    Password with the token read fresh from the file — so the secret never
    enters an argv element, a URL, a printed line or a kept log (the form it
    replaces put it in the git process's /proc/<pid>/cmdline). Unset — None:
    the push goes through git's credential helper exactly as before. The
    helper carries the file path, never the secret, and every message still
    passes mask_url, which hides the userinfo part of any URL."""
    path = os.environ.get(PUSH_TOKEN_FILE_VAR)
    if not path:
        return None
    token_path = Path(path).resolve()
    try:
        token = token_path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise Refused(f"{PUSH_TOKEN_FILE_VAR}={path}: cannot read the token file "
                      f"({exc.strerror or 'unreadable'}). Fix the path, or unset the "
                      "variable to push through the credential helper.")
    if not token:
        raise Refused(f"{PUSH_TOKEN_FILE_VAR}={path}: the token file is empty.")
    url = repo.git("remote", "get-url", PUBLIC_REMOTE).stdout.decode("utf-8", "replace").strip()
    if not re.match(r"^https?://", url):
        raise Refused(f"{PUSH_TOKEN_FILE_VAR} is set, but the push token is delivered over "
                      f"HTTPS only — remote '{PUBLIC_REMOTE}' is {mask_url(url)}. "
                      f"Switch it: git remote set-url {PUBLIC_REMOTE} "
                      "https://github.com/<owner>/<repo>.git")
    helper_dir.mkdir(parents=True, exist_ok=True)
    helper = helper_dir / "askpass.sh"
    helper.write_text(
        "#!/bin/sh\n"
        "# public-mirror push askpass (CR-090): answers git credential prompts\n"
        f"# from {PUSH_TOKEN_FILE_VAR}; the env carries a path, never a secret.\n"
        'case "$1" in\n'
        "  *[Uu]sername*) printf 'x-access-token\\n' ;;\n"
        f'  *[Pp]assword*) cat "${PUSH_TOKEN_FILE_VAR}" ;;\n'
        "  *) exit 1 ;;\n"
        "esac\n", encoding="utf-8")
    helper.chmod(0o700)
    return url, {"GIT_ASKPASS": str(helper),
                 "GIT_TERMINAL_PROMPT": "0",
                 # git localizes its credential prompts; the helper matches the
                 # English forms — pin the message locale of the push process
                 "LC_ALL": "C", "LANG": "C",
                 PUSH_TOKEN_FILE_VAR: str(token_path)}


def push(repo: Repo, tip: str, rerender: bool) -> None:
    """Publish the branch (fast-forward only, unless --rerender) and every
    local public tag the remote does not have yet. A tag that exists on the
    remote is never moved. Authentication: the credential helper, or — when
    ``GCW_PUBLIC_PUSH_TOKEN_FILE`` is set — the GIT_ASKPASS helper over the
    clean remote URL (see _push_auth); the target is never printed unmasked."""
    with tempfile.TemporaryDirectory(prefix="public-mirror-askpass-") as td:
        auth = _push_auth(repo, Path(td))
        target, git_env = auth if auth else (PUBLIC_REMOTE, {})
        # the helper-chain override belongs to the askpass path only (it must not
        # disable the operator's configured helper on the plain path — cascade F-8)
        pre = ["-c", "credential.helper="] if auth else []
        remote = check_fast_forward(repo, tip, rerender)
        if remote == tip:
            print(f"{PUBLIC_REMOTE}/main already has this snapshot")
        else:
            args = [*pre, "push"]
            if rerender:
                args.append(f"--force-with-lease={REMOTE_BRANCH}:{remote or ''}")
            args += [target, f"{PUBLIC_BRANCH}:{REMOTE_BRANCH}"]
            repo.git(*args, env=git_env)
            print(f"pushed {PUBLIC_BRANCH} -> {PUBLIC_REMOTE} {REMOTE_BRANCH} "
                  f"({'force-with-lease (--rerender)' if rerender else 'fast-forward'})")
        remote_tags = _remote_tags(repo)
        local_tags = repo.git("for-each-ref", "--format=%(objectname) %(refname)",
                              PUBLIC_TAG_PREFIX)
        for line in local_tags.stdout.decode().splitlines():
            oid, _, refname = line.partition(" ")
            name = refname[len(PUBLIC_TAG_PREFIX):]
            if remote_tags.get(name) == oid:
                continue
            if name in remote_tags:
                raise Refused(f"tag {name} already exists on the remote with another object — "
                              "public tags are never moved. The branch is published; "
                              "the tag is not.")
            repo.git(*pre, "push", target, f"{refname}:refs/tags/{name}", env=git_env)
            print(f"pushed tag {name} -> {PUBLIC_REMOTE} refs/tags/{name}")


# ── Commands ───────────────────────────────────────────────────────────────────


def cmd_plan(args: argparse.Namespace) -> int:
    repo = Repo()
    ref = args.ref or "HEAD"
    snapshot = build_snapshot(repo, ref, public_tip(repo))
    gates: list[Gate] = []
    try:
        gates = run_gates(repo, snapshot, selftest=not args.fast)
        print_report(repo, snapshot, diff_against_public(repo, snapshot))
        ok = print_gates(gates)
        print("VERDICT: publishable (nothing was written)" if ok
              else "VERDICT: NOT publishable (nothing was written)")
        return EXIT_OK if ok else EXIT_REFUSED
    finally:
        _cleanup(snapshot, keep_logs=any(not gate.ok for gate in gates
                                          if gate.key == "c"))


def cmd_sync(args: argparse.Namespace) -> int:
    repo = Repo()
    ref = args.ref or "HEAD"
    if args.rerender and not args.push:
        raise Refused("--rerender changes how a push is made: use it together with --push")
    if args.tag:
        check_tag(repo, args.tag, ref)
    if args.push and PUBLIC_REMOTE not in repo.git("remote").stdout.decode().split():
        raise Refused(f"remote '{PUBLIC_REMOTE}' is not configured — run "
                      f"`{PROG} enable --remote <url>` first (docs/en/public-mirror.md).")
    parent = public_tip(repo)
    if args.push:
        precheck_remote(repo, parent, args.rerender)

    snapshot = build_snapshot(repo, ref, parent, label=args.tag)
    try:
        gates = run_gates(repo, snapshot, selftest=True)
    except BaseException:
        shutil.rmtree(snapshot.workdir, ignore_errors=True)
        raise
    print_report(repo, snapshot, diff_against_public(repo, snapshot))
    if not print_gates(gates):
        print("VERDICT: NOT publishable (nothing was written)")
        _cleanup(snapshot, keep_logs=any(not gate.ok for gate in gates if gate.key == "c"))
        return EXIT_REFUSED

    unchanged = snapshot.parent is not None and tree_of(repo, snapshot.parent) == snapshot.tree
    try:
        if unchanged:
            # No new commit — but a tag or a push may still be requested.
            tip = snapshot.parent
            print(f"{PUBLIC_BRANCH} already carries this public tree ({tip[:12]})")
        else:
            materialize(repo, snapshot)
            tip = snapshot.commit
            print(f"snapshot {tip[:12]} written to {PUBLIC_BRANCH} "
                  f"(parent {snapshot.parent[:12] if snapshot.parent else 'none'}): "
                  f"{snapshot.subject()}")
        if args.tag:
            tag_oid = create_tag(repo, tip, snapshot.source_commit, args.tag, snapshot.dates)
            print(f"tag {args.tag} -> {PUBLIC_TAG_PREFIX}{args.tag} ({tag_oid[:12]})")
        if not args.push:
            print("not pushed (no --push): the remote was not contacted")
            return EXIT_OK
        push(repo, tip, args.rerender)
        return EXIT_OK
    finally:
        shutil.rmtree(snapshot.workdir, ignore_errors=True)


def cmd_push(args: argparse.Namespace) -> int:
    """Publish an already-materialized snapshot (CR-090 wave). The push policy
    is exactly sync --push's — fast-forward only, tags never moved, --rerender
    only as the explicit leak response — and NO gates run here: they ran when
    sync built the refs, and a cluster job keeps the tested tree and the
    credentials in separate containers. This command writes nothing locally."""
    repo = Repo()
    if PUBLIC_REMOTE not in repo.git("remote").stdout.decode().split():
        raise Refused(f"remote '{PUBLIC_REMOTE}' is not configured — run "
                      f"`{PROG} enable --remote <url>` first (docs/en/public-mirror.md).")
    tip = public_tip(repo)
    if tip is None:
        raise Refused(f"no local {PUBLIC_BRANCH} — run sync first "
                      "(or fetch the refs bundle a build produced).")
    precheck_remote(repo, tip, args.rerender)
    push(repo, tip, args.rerender)
    return EXIT_OK


def _strip_url(url: str) -> str:
    return re.sub(r"(\.git)?/?$", "", url.strip().lower())


def cmd_enable(args: argparse.Namespace) -> int:
    repo = Repo()
    url = args.remote.strip()
    if not url or re.search(r"\s", url):
        raise Refused("--remote expects a git URL without whitespace")
    remotes = repo.git("remote").stdout.decode().split()
    if PUBLIC_REMOTE in remotes:
        raise Refused(f"remote '{PUBLIC_REMOTE}' already exists — remove it first (`{PROG} "
                      f"disable`) or change it with `git remote set-url {PUBLIC_REMOTE} <url>`")
    for name in remotes:
        for existing in (repo.git("remote", "get-url", name).stdout.decode().strip(),
                         repo.git("remote", "get-url", "--push", name).stdout.decode().strip()):
            if _strip_url(existing) == _strip_url(url):
                raise Refused(f"the public remote must not be the private repository (same URL "
                              f"as remote '{name}')")
    repo.git("remote", "add", PUBLIC_REMOTE, url)
    proc = repo.git("ls-remote", PUBLIC_REMOTE, check=False)
    if proc.returncode != 0:
        repo.git("remote", "remove", PUBLIC_REMOTE)
        raise Refused(f"cannot read from {mask_url(url)} — the remote was not added:\n"
                      + mask_url(proc.stderr.decode("utf-8", "replace").strip()))
    refs = [line for line in proc.stdout.decode("utf-8", "replace").splitlines()
            if line.strip() and not line.endswith("^{}")]
    main = _remote_main(repo)
    print(f"remote '{PUBLIC_REMOTE}' added: {mask_url(url)} — read access verified")
    print(f"  remote refs: {len(refs)}; main = {main[:12]}" if main else
          f"  remote refs: {len(refs)}; no main yet (the first publish creates it)")
    if main and public_tip(repo) is None:
        print(f"  note: no local {PUBLIC_BRANCH} while the remote has main — restore it first:  "
              f"git fetch {PUBLIC_REMOTE} main:public/main")
    return EXIT_OK


def cmd_disable(args: argparse.Namespace) -> int:
    repo = Repo()
    if PUBLIC_REMOTE in repo.git("remote").stdout.decode().split():
        repo.git("remote", "remove", PUBLIC_REMOTE)
        print(f"remote '{PUBLIC_REMOTE}' removed")
    if public_tip(repo) is not None:
        # The remote is gone by now, so the short name is unambiguous
        # (refs/remotes/public/main no longer exists next to refs/heads/public/main).
        proc = repo.git("branch", "-D", "public/main", check=False)
        if proc.returncode != 0:
            raise Refused("cannot delete the local branch "
                          + proc.stderr.decode("utf-8", "replace").strip()
                          + f"\nSwitch the worktree that has {PUBLIC_BRANCH} checked out to "
                          "another branch first.")
        print(f"local branch {PUBLIC_BRANCH} deleted")
    tags = repo.git("for-each-ref", "--format=%(refname:short)", PUBLIC_TAG_PREFIX).stdout.decode().split()
    print(f"{MANIFEST}, scripts/{PROG}, the tests and the docs stay in the repository — the "
          "mirror is inert without the remote")
    print(f"public tag refs kept locally: {len(tags)}" + (f" ({', '.join(tags)})" if tags else ""))
    print("the repository on the hosting side is yours to delete, archive or make private")
    return EXIT_OK


def cmd_check(args: argparse.Namespace) -> int:
    repo = Repo()
    path = repo.top / MANIFEST
    if not path.is_file():
        raise Refused(f"{MANIFEST} not found at the repository root")
    manifest = Manifest(path.read_text("utf-8"))
    files = [os.fsdecode(p) for p in repo.git("ls-files", "-z").stdout.split(b"\0") if p]
    cls = classify(manifest, [Entry("", "", "", name) for name in files])
    included = sum(1 for rule, _, _ in cls.top.values() if rule.verb == "include")
    print(f"✓ public-surface: {len(cls.top)} top-level entries classified "
          f"({included} include / {len(cls.top) - included} exclude)")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=PROG, description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan", help="dry run: what would be published + every gate")
    plan.add_argument("--ref", help="commit-ish to publish (default: HEAD)")
    plan.add_argument("--fast", action="store_true",
                      help="skip the self-sufficiency gate (plan only)")
    plan.set_defaults(func=cmd_plan)
    sync = sub.add_parser("sync", help="gates + snapshot commit on public/main")
    sync.add_argument("--ref", help="commit-ish to publish (default: HEAD)")
    sync.add_argument("--tag", help=f"annotated tag vX.Y.Z under {PUBLIC_TAG_PREFIX}")
    sync.add_argument("--push", action="store_true",
                      help="push to the remote: the branch (fast-forward only) and every local "
                           "public tag the remote lacks")
    sync.add_argument("--rerender", action="store_true",
                      help="with --push: --force-with-lease instead of fast-forward")
    sync.set_defaults(func=cmd_sync)
    pushp = sub.add_parser("push", help="publish an already-built snapshot: the branch "
                                        "(fast-forward only) and every local public tag "
                                        "the remote lacks")
    pushp.add_argument("--rerender", action="store_true",
                       help="--force-with-lease instead of fast-forward (leak response only)")
    pushp.set_defaults(func=cmd_push)
    enable = sub.add_parser("enable", help="add the public remote and verify read access")
    enable.add_argument("--remote", required=True, help="URL of the public repository")
    enable.set_defaults(func=cmd_enable)
    sub.add_parser("disable", help="remove the public remote and the local public/main").set_defaults(
        func=cmd_disable)
    sub.add_parser("check", help="cheap: is every top-level entry classified?").set_defaults(
        func=cmd_check)
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Refused as exc:
        print(f"public-mirror: REFUSED\n{exc}", file=sys.stderr)
        return EXIT_REFUSED
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())

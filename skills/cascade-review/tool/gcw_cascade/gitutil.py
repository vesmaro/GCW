"""Git plumbing of gcw-cascade — the only module that runs git.

Every call is ``git -C <dir>``; nothing here or elsewhere changes the
process working directory. A commit is read through the object database
(``ls-tree``, ``cat-file``) and never through a working tree or an index, so
the reviewed tree is never refreshed, locked or written. The one function that
looks at a working tree, ``tree_delta``, reads it through a temporary index:
``skip-worktree`` and ``assume-unchanged`` bits of the real index cannot hide
an edit (design section 4.5 step 6).

A ``commit`` argument is always a full object id — callers resolve names with
``rev_parse`` first — so that no value reaching git can be read as an option.
"""

from __future__ import annotations

import hashlib
import os
import re
import select
import shutil
import subprocess
import tempfile
import threading
import time
import unicodedata
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from gcw_cascade import CascadeError
from gcw_cascade.primitives import digest_file, digest_tree

GIT_TIMEOUT_S = 600

# The reviewed repository is hostile territory (SEC S-1): its .git/config
# must never drive the instrument's git — hooks (core.hooksPath), the
# filesystem monitor (core.fsmonitor) and the pager are neutralized on
# EVERY invocation, in one place.
NEUTRAL_CONFIG = (
    "-c", "core.hooksPath=/nonexistent",
    "-c", "core.fsmonitor=false",
    "-c", "core.pager=cat",
)

# Environment variables that would redirect a git command away from the
# directory named by -C. They are never inherited.
_REDIRECT_VARS = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_COMMON_DIR",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_NAMESPACE",
    "GIT_GRAFT_FILE",
    "GIT_SHALLOW_FILE",
    "GIT_INDEX_VERSION",
    "GIT_PREFIX",
)

_HEX = frozenset("0123456789abcdef")


class GitError(CascadeError):
    """git failed or refused; ``code`` names the step (BAD-REVISION, GIT, ...)."""


@dataclass(frozen=True)
class TreeEntry:
    """One record of ``git ls-tree -r --long`` at a commit."""

    mode: str
    type: str
    oid: str
    size: int  # bytes; -1 when git prints none (a submodule)
    path: str

    def record(self) -> str:
        """The canonical text that a zone hash is taken over."""
        return f"{self.mode} {self.type} {self.oid} {self.size}\t{self.path}\n"


@dataclass(frozen=True)
class TreeDelta:
    """One difference between a working tree and a commit (``tree_delta``)."""

    status: str  # "M" content or mode changed, "D" deleted, "T" type changed, "A" new file
    path: str
    ignored: bool  # a new file matched by an ignore rule (status "A" only)


def _env(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in _REDIRECT_VARS}
    if extra:
        env.update(extra)
    return env


_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9:;<=>?]*[ -/]*[@-~]|\x1b[\s\S]")


def _brief(stderr: bytes) -> str:
    # OBS-SEC-W17-1 (CWE-150/CWE-117): the stderr of a hostile repository
    # reaches a terminal through ``exc.detail`` and the WORKTREE-KEPT
    # warnings. A carriage return would let it rewrite the line, an ANSI
    # escape would let it hide text or move the cursor, a NUL would
    # truncate it, and a Unicode format character (category Cf) would
    # visually reorder or conceal the rendered line without any control
    # byte. Removal runs here in three passes: the ANSI pattern removes
    # CSI and two-character escape sequences as whole units (string-type
    # sequences — OSC, DCS, APC, PM — lose their introducer and the
    # printable payload degrades to inert text); the two categorical
    # passes then remove all control characters except TAB and LF, plus
    # every Unicode format character (category Cf); all three run before
    # the strip and the 300-cap, so no sequence can be cut in half;
    # ordinary text — before or after an escape sequence — keeps
    # flowing. TAB and LF survive because the control-class range
    # deliberately excludes ``\x09`` and ``\x0a`` (a gap in the range,
    # not a named exception); LF is what the ``" | "`` join needs. The
    # contract: hostile bytes are removed by the ANSI pattern, the
    # control class and the categorical Cf pass, while the strip, the
    # ``" | "`` join and the 300-cap apply to every input, hostile or
    # clean alike.
    text = _ANSI_ESCAPE.sub("", stderr.decode("utf-8", "replace"))
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", text)
    # Category, not enumeration: Cf covers every present and future
    # Unicode format character, so no list can go stale.
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return text.strip().replace("\n", " | ")[:300]


def _git(
    cwd: Path,
    args: Sequence[str],
    *,
    stdin: bytes | None = None,
    env: Mapping[str, str] | None = None,
    ok: Sequence[int] = (0,),
) -> subprocess.CompletedProcess[bytes]:
    """Run one git command in ``cwd``; anything outside ``ok`` is a GitError."""
    cmd = ["git", "--no-optional-locks", *NEUTRAL_CONFIG, "-C", str(cwd), *args]
    try:
        done = subprocess.run(
            cmd,
            input=stdin,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=_env(env),
            check=False,
            timeout=GIT_TIMEOUT_S,
        )
    except FileNotFoundError:
        raise GitError("GIT-MISSING", "git is not on PATH") from None
    except subprocess.TimeoutExpired:
        raise GitError("GIT-TIMEOUT", f"git {args[0]} did not finish in {GIT_TIMEOUT_S}s") from None
    if done.returncode not in ok:
        raise GitError(
            "GIT",
            f"git {' '.join(args)} exited {done.returncode} in {cwd}: {_brief(done.stderr)}",
        )
    return done


def _oid(commit: str) -> str:
    if len(commit) not in (40, 64) or not set(commit) <= _HEX:
        raise GitError("BAD-COMMIT", f"{commit!r} is not a full commit id")
    return commit


def records_hash(entries: Sequence[TreeEntry]) -> str:
    """sha256 over the ls-tree records of ``entries`` — a zone's file-list hash."""
    digest = hashlib.sha256()
    for entry in sorted(entries, key=lambda item: item.path):
        digest.update(entry.record().encode("utf-8"))
    return "sha256:" + digest.hexdigest()


def toplevel(repo: Path) -> Path:
    """The root of the working tree that contains ``repo`` (NOT-A-REPO if none).

    W10-3: only git's own "not a repository" class (exit 128) remaps to
    NOT-A-REPO; GIT-MISSING and GIT-TIMEOUT keep their codes — a missing or
    hanging git is an environment failure, not the absence of a repository.
    """
    done = _git(repo, ["rev-parse", "--show-toplevel"], ok=(0, 128))
    if done.returncode != 0:
        raise GitError("NOT-A-REPO", f"{repo} is not inside a git repository")
    return Path(done.stdout.decode("utf-8", "surrogateescape").rstrip("\n"))


def rev_parse(repo: Path, ref: str) -> str:
    """The full commit id of ``ref`` (a name, a tag or an id; BAD-REVISION if none)."""
    try:
        done = _git(
            repo,
            ["rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}"],
        )
    except GitError as exc:
        raise GitError("BAD-REVISION", f"{ref!r} is not a commit in {repo}") from exc
    return _oid(done.stdout.decode("ascii").strip())


def ls_tree(repo: Path, commit: str, paths: Sequence[str] = ()) -> list[TreeEntry]:
    """Every file of ``commit`` (or only ``paths``), in path order.

    An empty ``paths`` means every file. ``--abbrev=64`` yields the full
    object name under either hash algorithm; ``-z`` gives raw paths, so no
    quoting rule can change a record.
    """
    done = _git(
        repo,
        ["ls-tree", "--full-tree", "-r", "--long", "--abbrev=64", "-z", _oid(commit)],
    )
    wanted = set(paths) if paths else None
    entries: list[TreeEntry] = []
    for record in done.stdout.split(b"\0"):
        if not record:
            continue
        meta, tab, path = record.partition(b"\t")
        if not tab:
            raise GitError("GIT", f"ls-tree record without a path separator: {record[:60]!r}")
        mode, kind, oid, size = meta.split()
        name = path.decode("utf-8", "surrogateescape")
        if wanted is not None and name not in wanted:
            continue
        entries.append(
            TreeEntry(
                mode=mode.decode("ascii"),
                type=kind.decode("ascii"),
                oid=oid.decode("ascii"),
                size=-1 if size == b"-" else int(size),
                path=name,
            )
        )
    return entries


def zone_hash(repo: Path, commit: str, paths: Sequence[str]) -> str:
    """The file-list hash of the zone holding ``paths`` at ``commit``.

    A zone without files has the hash of no record: the same value for every
    empty zone, and never the hash of a zone that holds a file.
    """
    if not paths:
        return records_hash([])
    return records_hash(ls_tree(repo, commit, paths))


def read_blob(repo: Path, commit: str, path: str) -> bytes:
    """The bytes of one file at ``commit``; GIT if the path is not there."""
    return _git(repo, ["cat-file", "blob", f"{_oid(commit)}:{path}"]).stdout


def blob_heads(repo: Path, commit: str, paths: Sequence[str], limit: int) -> dict[str, bytes]:
    """The first ``limit`` bytes of every named file at ``commit``, read in
    ONE ``cat-file --batch`` (QW-12-3, the batched cousin of the per-file
    ``cat-file blob`` read): the candidate filter of ``attest`` runs inside
    the ledger lock, and one process replaces the one-per-file process of
    the first cut. A path the commit does not carry (vanished between the
    pack view and here) holds no head — the caller treats a missing entry
    as "not a candidate", exactly as the per-file read's failure was
    swallowed. The batch reads whatever object the revision resolves to:
    a non-blob's header (``<oid> tree <size>``) parses like a blob's and
    passes through as a head — this read enforces nothing about the
    object's kind; the sole caller, ``attest.control_line``, receives
    blob-only paths: the pack's files derive from ``brief.zone_files``,
    which filters non-blobs out of its listing before the list is asked
    here. The manual-fill discipline
    of ``_BatchBuffer`` (design D4-2) bounds every read; a head is trusted only
    at its full ``limit`` or at the object's own smaller size, never at a
    short read of a stream that owes more bytes. A path holding a newline
    or a carriage return is no candidate either (QW13-1): it cannot ride
    one ``--batch`` request line — git would answer a header the parser
    misreads — so it is dropped here, under the vanished contract: no
    head, the caller's filter decides."""
    # QW13-1: the newline filter runs before the batch request is built.
    wanted = sorted(
        path for path in set(paths) if "\n" not in path and "\r" not in path
    )
    if not wanted:
        return {}
    heads: dict[str, bytes] = {}

    def feed(proc: subprocess.Popen[bytes]) -> None:
        assert proc.stdin is not None
        try:
            for path in wanted:
                proc.stdin.write(f"{_oid(commit)}:{path}\n".encode("utf-8", "surrogateescape"))
            proc.stdin.close()
        except (OSError, ValueError):
            pass  # the reader failed first; it reports the error

    deadline = time.monotonic() + GIT_TIMEOUT_S
    with _batch(repo) as proc:
        proc._w4_buffer = _BatchBuffer(proc, deadline)
        writer = threading.Thread(target=feed, args=(proc,), daemon=True)
        writer.start()
        for path in wanted:
            size = _batch_size(_readline_deadline(proc, deadline), path)
            if size is None:
                continue  # the object is not there: not a candidate
            want = min(size, limit)
            head = proc._w4_buffer.read_exact(want)
            if len(head) < want:
                raise GitError("GIT", f"object {commit[:12]}:{path} is shorter than its size")
            heads[path] = head
            _batch_drain(proc, path, size - want)
        _batch_end(proc, writer)
    return heads


def line_count(repo: Path, commit: str, paths: Sequence[str]) -> dict[str, int]:
    """Lines per path at ``commit``; a last line without a newline counts.

    The count is the number of records a line reader yields — the count the
    prototype's awk produced — read from the blobs in one ``cat-file --batch``.
    """
    wanted = set(paths) if paths else None
    return entry_line_counts(
        repo,
        [entry for entry in ls_tree(repo, commit) if wanted is None or entry.path in wanted],
    )


def entry_line_counts(repo: Path, entries: Sequence[TreeEntry]) -> dict[str, int]:
    """Lines of every already-listed ``entries``, read in one ``cat-file --batch``.

    ``line_count`` over a list ``ls_tree`` returned: the zone table lists a
    commit once and counts its lines without listing it again.
    """
    blobs = [entry for entry in entries if entry.type == "blob"]
    counts: dict[str, int] = {entry.path: 0 for entry in entries if entry.type != "blob"}
    if not blobs:
        return counts

    def feed(proc: subprocess.Popen[bytes]) -> None:
        assert proc.stdin is not None
        try:
            for entry in blobs:
                proc.stdin.write((entry.oid + "\n").encode("ascii"))
            proc.stdin.close()
        except (OSError, ValueError):
            pass  # the reader failed first; it reports the error

    deadline = time.monotonic() + GIT_TIMEOUT_S
    with _batch(repo) as proc:
        proc._w4_buffer = _BatchBuffer(proc, deadline)
        writer = threading.Thread(target=feed, args=(proc,), daemon=True)
        writer.start()
        for entry in blobs:
            size = _batch_size(_readline_deadline(proc, deadline), entry.oid)
            if size is None:
                raise GitError("GIT", f"cat-file --batch cannot read object {entry.oid}")
            newlines, terminated = _batch_content(proc, entry.oid, size, deadline)
            counts[entry.path] = newlines + (0 if terminated else 1)
        _batch_end(proc, writer)
    return counts


@contextmanager
def _batch(cwd: Path) -> Iterator[subprocess.Popen[bytes]]:
    """One ``git cat-file --batch`` over the object database of ``cwd``."""
    proc = subprocess.Popen(
        ["git", "--no-optional-locks", *NEUTRAL_CONFIG, "-C", str(cwd), "cat-file", "--batch"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=_env(),
    )
    try:
        yield proc
    finally:
        # QW13-3: the kill comes first — a conversation an exception cut
        # short may have left git blocked writing a body nobody reads, and
        # a bare wait() there would hang; killing unblocks every pipe.
        # Both are safe no-ops when _batch_end already reaped the process.
        proc.kill()
        proc.wait()
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            if stream is not None:
                try:
                    stream.close()
                except (OSError, ValueError):
                    # R15-2: the close flushes what the writer still had
                    # buffered — when the reader cut the conversation while
                    # the writer was still feeding, that flush meets the
                    # killed child's dead pipe and raises BrokenPipeError
                    # HERE, inside the finally, replacing the conversation's
                    # own failure; a close of a pipe whose reader died must
                    # not mask it. The load-bearing leg is BrokenPipeError
                    # ⊂ OSError; ValueError stays as harmless
                    # belt-and-suspenders for io state edge cases — a close
                    # of an already-closed file is a documented no-op and
                    # raises nothing.
                    pass


def _batch_size(header: bytes, name: str) -> int | None:
    """The size in one header line of a ``cat-file --batch`` stream.

    None when git answers ``<name> missing``. A name is never read as an
    option: git answers ``--help`` with ``--help missing`` (checked by test).
    """
    if header.endswith(b" missing\n"):
        return None
    parts = header.split()
    if len(parts) != 3 or not parts[2].isdigit():
        raise GitError("GIT", f"cat-file --batch cannot read object {name}")
    return int(parts[2])


class _BatchBuffer:
    """A manual byte buffer over the batch pipe (design D4-2).

    Every fill is one non-blocking ``os.read`` bounded by select and the
    monotonic deadline — ``readline``/``read`` on the buffered pipe can
    block forever on a partial line, these helpers cannot.
    """

    def __init__(self, proc: subprocess.Popen[bytes], deadline: float) -> None:
        self.proc = proc
        self.deadline = deadline
        self.buf = bytearray()
        self.eof = False

    def _fill(self) -> None:
        """One bounded os.read; GIT-TIMEOUT (with kill) at the deadline."""
        assert self.proc.stdout is not None
        while True:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                self.proc.kill()
                raise GitError("GIT-TIMEOUT", f"cat-file --batch did not finish in {GIT_TIMEOUT_S}s")
            ready, _, _ = select.select([self.proc.stdout], [], [], remaining)
            if not ready:
                time.sleep(0.05)
                continue
            chunk = os.read(self.proc.stdout.fileno(), 1 << 16)
            if not chunk:
                self.eof = True
                return
            self.buf.extend(chunk)
            return

    def _ensure(self, minimum: int) -> None:
        while len(self.buf) < minimum and not self.eof:
            self._fill()

    def readline(self) -> bytes:
        """Bytes up to and including the next b"\\n"; b"" at EOF."""
        while True:
            nl = self.buf.find(b"\n")
            if nl != -1:
                line = bytes(self.buf[: nl + 1])
                del self.buf[: nl + 1]
                return line
            if self.eof:
                line = bytes(self.buf)
                self.buf.clear()
                return line
            self._fill()

    def read_exact(self, count: int) -> bytes:
        """Exactly ``count`` bytes; b"" short only at EOF."""
        self._ensure(count)
        data = bytes(self.buf[:count])
        del self.buf[:count]
        return data


def _readline_deadline(proc: subprocess.Popen[bytes], deadline: float) -> bytes:
    """One line from the batch reader, or GIT-TIMEOUT at the deadline.

    ``deadline`` names the buffer's budget: the buffer is (re)attached
    here so a caller that dropped the conversation's attachment still
    gets bounded reads.
    """
    if not hasattr(proc, "_w4_buffer") or proc._w4_buffer.deadline != deadline:
        proc._w4_buffer = _BatchBuffer(proc, deadline)
    return proc._w4_buffer.readline()


def _batch_content(
    proc: subprocess.Popen[bytes], name: str, size: int, deadline: float
) -> tuple[int, bool]:
    """Consume one object's content: ``(its newlines, it ends with a newline)``."""
    buf = proc._w4_buffer
    remaining = size
    newlines = 0
    last = b""
    while remaining > 0:
        chunk = buf.read_exact(min(remaining, 1 << 20))
        if len(chunk) < min(remaining, 1 << 20):
            raise GitError("GIT", f"object {name} is shorter than its size")
        newlines += chunk.count(b"\n")
        last = chunk[-1:]
        remaining -= len(chunk)
    if buf.readline() != b"\n":
        raise GitError("GIT", f"object {name} is not followed by a newline")
    return newlines, last == b"\n"


def _batch_drain(proc: subprocess.Popen[bytes], name: str, count: int) -> None:
    """Consume and discard ``count`` bytes of one object's content, then the
    separating newline: the batch stream is sequential, so an object a
    reader only peeked at must still be consumed whole — its unread tail
    would be read as the next object's header."""
    buf = proc._w4_buffer
    remaining = count
    while remaining > 0:
        chunk = buf.read_exact(min(remaining, 1 << 20))
        if len(chunk) < min(remaining, 1 << 20):
            raise GitError("GIT", f"object {name} is shorter than its size")
        remaining -= len(chunk)
    if buf.readline() != b"\n":
        raise GitError("GIT", f"object {name} is not followed by a newline")


def _batch_end(proc: subprocess.Popen[bytes], writer: threading.Thread) -> None:
    """Wait for the batch: anything but exit 0 is a GitError that names stderr."""
    assert proc.stderr is not None
    stderr = proc.stderr.read()
    code = proc.wait()
    writer.join(timeout=5)
    if code != 0:
        raise GitError("GIT", f"cat-file --batch exited {code}: {_brief(stderr)}")


def resolve(repo: Path, ref: str) -> str:
    """The full commit id of ``ref``, read from the object database alone.

    ``zones`` is the one command that may run against a checkout nobody may
    touch beyond its objects: with ``--state`` given it runs no git command
    but ``cat-file --batch`` and ``ls-tree``, so it resolves its pin here and
    never through ``rev_parse``. The refusals of ``rev_parse``: a name that
    is no commit, and a value that could be read as an option.
    """
    detail = f"{ref!r} is not a commit in {repo}"
    if not ref or ref.startswith("-") or any(character.isspace() for character in ref):
        raise GitError("BAD-REVISION", detail)
    deadline = time.monotonic() + GIT_TIMEOUT_S
    with _batch(repo) as proc:
        proc._w4_buffer = _BatchBuffer(proc, deadline)
        try:
            assert proc.stdin is not None and proc.stdout is not None and proc.stderr is not None
            proc.stdin.write(f"{ref}^{{commit}}\n".encode("utf-8"))
            proc.stdin.close()
            header = _readline_deadline(proc, deadline)
            size = _batch_size(header, ref)
            found = ""
            if size is not None:
                found = header.split()[0].decode("ascii", "replace")
                _batch_content(proc, ref, size, deadline)
            stderr = proc.stderr.read()
            code = proc.wait()
        except OSError as exc:
            raise GitError("BAD-REVISION", detail) from exc
    if not found or code != 0:
        if stderr.strip():
            detail += f": {_brief(stderr)}"
        raise GitError("BAD-REVISION", detail)
    return _oid(found)


def is_ancestor(repo: Path, commit: str, pin: str) -> bool:
    """Whether ``commit`` is ``pin`` itself or lies in the history of ``pin``."""
    done = _git(repo, ["merge-base", "--is-ancestor", _oid(commit), _oid(pin)], ok=(0, 1))
    return done.returncode == 0


def name_status(repo: Path, a: str, b: str) -> list[tuple[str, str]]:
    """``(status, path)`` for every path that differs between commits ``a`` and ``b``.

    ``--no-renames``: a moved file is a delete and an add, so both zones it
    touches are named.
    """
    done = _git(repo, ["diff", "--name-status", "--no-renames", "-z", _oid(a), _oid(b)])
    words = done.stdout.split(b"\0")
    pairs: list[tuple[str, str]] = []
    for index in range(0, len(words) - 1, 2):
        if words[index]:
            pairs.append(
                (
                    words[index].decode("ascii"),
                    words[index + 1].decode("utf-8", "surrogateescape"),
                )
            )
    return pairs


def tree_delta(repo: Path, worktree: Path, commit: str) -> list[TreeDelta]:
    """What ``worktree`` holds beyond or against ``commit``, in path order.

    The comparison runs through a temporary index built from the commit, so
    the result does not depend on the state of the real index: a file marked
    ``skip-worktree`` after an edit is still reported. Covered: content,
    mode, type (a symlink in place of a file and back), deletion, and every
    new file — ignored ones included, flagged ``ignored``.
    """
    tmp = Path(tempfile.mkdtemp(prefix="gcw-cascade-index-"))
    env = {"GIT_INDEX_FILE": str(tmp / "index")}
    try:
        _git(worktree, ["read-tree", _oid(commit)], env=env)
        # Exit 1 means "some entry still differs" — the differences are the answer.
        _git(worktree, ["update-index", "-q", "--refresh"], env=env, ok=(0, 1))
        tracked = _git(worktree, ["diff-files", "--name-status", "--no-renames", "-z"], env=env)
        untracked = _git(worktree, ["ls-files", "--others", "--exclude-standard", "-z"], env=env)
        ignored = _git(
            worktree,
            ["ls-files", "--others", "--ignored", "--exclude-standard", "-z"],
            env=env,
        )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    deltas: dict[str, TreeDelta] = {}
    words = tracked.stdout.split(b"\0")
    for index in range(0, len(words) - 1, 2):
        if words[index]:
            path = words[index + 1].decode("utf-8", "surrogateescape")
            deltas[path] = TreeDelta(words[index].decode("ascii"), path, False)
    ignored_paths = {
        word.decode("utf-8", "surrogateescape") for word in ignored.stdout.split(b"\0") if word
    }
    for word in untracked.stdout.split(b"\0"):
        if word:
            path = word.decode("utf-8", "surrogateescape")
            deltas.setdefault(path, TreeDelta("A", path, path in ignored_paths))
    for path in ignored_paths:
        deltas.setdefault(path, TreeDelta("A", path, True))
    return [deltas[path] for path in sorted(deltas)]


def common_dir(repo: Path) -> Path:
    """The git directory shared by every worktree of the repository."""
    done = _git(repo, ["rev-parse", "--path-format=absolute", "--git-common-dir"])
    return Path(done.stdout.decode("utf-8", "surrogateescape").rstrip("\n"))


def shared_git_state(repo: Path) -> dict[str, str]:
    """Digests of ``config``, ``hooks`` and ``info/exclude`` of the common git directory.

    A missing file hashes as empty bytes: the value is stable, and a file
    that appears later changes it.
    """
    common = common_dir(repo)

    def file_state(path: Path) -> str:
        return digest_file(path.read_bytes() if path.is_file() else b"")

    hooks: dict[str, bytes] = {}
    hooks_dir = common / "hooks"
    if hooks_dir.is_dir():
        for item in sorted(hooks_dir.rglob("*")):
            if item.is_file() and not item.is_symlink():
                hooks[item.relative_to(hooks_dir).as_posix()] = item.read_bytes()
    return {
        "config": file_state(common / "config"),
        "hooks": digest_tree(hooks),
        "info/exclude": file_state(common / "info" / "exclude"),
    }


def refs_state(repo: Path) -> dict[str, str]:
    """Every ref of the repository with its object id (``refs/stash`` included)."""
    done = _git(repo, ["for-each-ref", "--format=%(refname)%00%(objectname)"])
    refs: dict[str, str] = {}
    for line in done.stdout.decode("utf-8", "surrogateescape").splitlines():
        name, _, oid = line.partition("\0")
        if name:
            refs[name] = oid
    return refs


def worktree_add(repo: Path, path: Path, commit: str) -> None:
    """Add ``path`` as a linked worktree of ``repo``, detached at ``commit``."""
    _git(repo, ["worktree", "add", "--detach", str(path), _oid(commit)])


def worktree_registered(repo: Path, worktree: Path) -> bool:
    """SEC S4-4: the path must be a registered worktree OF THIS repository.

    ``git worktree list --porcelain`` is the registry, and the registry is
    per-repository: a path counts when its resolved spelling is one of the
    ``worktree`` entries THIS repository prints. The guarantee is registry
    membership, nothing deeper — the matched entry's ``gitdir`` is not
    separately resolved against the common dir. A crafted
    ``<worktree>/.git`` pointer file (same-user leg, predictable run-id
    path) still fails it: the planted path is never in the registry.

    The registry check serves open (reuse or recreate), attest (re-check
    under the lock) and close (--abort included) — one shared module
    keeps their one guarantee from drifting (ARC9-9).
    """
    try:
        # Q10-5: the unreachable nonzero check is gone — _git raises instead.
        # The intended semantics stand: a registry git cannot read (missing,
        # timed out, refused) proves no membership — fail closed, not registered.
        done = _git(repo, ["worktree", "list", "--porcelain"])  # SEC S4-4/D4-1-F4: neutral env
    except GitError:
        return False
    listing = done.stdout.decode("utf-8", "replace")
    # The porcelain list IS this repository's worktree registry: a path
    # present here is registered (a crafted .git pointer file would not be).
    # The instrument passes absolute paths; the registry prints absolute
    # paths too, but a symlinked tmp root can differ in spelling — resolve
    # both sides before comparing.
    wanted = Path(worktree).resolve()
    registered_paths = {
        Path(line[len("worktree "):]).resolve()
        for line in listing.splitlines()
        if line.startswith("worktree ")
    }
    return wanted in registered_paths


def process_in(worktree: Path) -> int | None:
    """The pid of a process whose working directory is inside ``worktree``.

    Only the ``cwd`` links of ``/proc`` are read — never a command line —
    and a process of another user is skipped, not guessed.
    """
    root = os.path.realpath(worktree)
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            cwd = os.readlink(f"/proc/{name}/cwd")
        except OSError:
            continue
        if cwd == root or cwd.startswith(root + os.sep):
            return int(name)
    return None


def worktree_prune(repo: Path) -> None:
    """``git worktree prune``: drop the registrations whose checkout is gone.

    Public because callers outside this module prune too (runs_open re-adds
    a worktree over a stale registration — ARC9-9: one git mechanic, one
    module; a foreign private helper is never imported).
    """
    _git(repo, ["worktree", "prune"])


def worktree_remove(repo: Path, path: Path) -> str | None:
    """Remove the linked worktree ``path`` from outside, by ``git -C <repo>``.

    Returns None on success; otherwise the reason nothing was removed —
    "busy" when a process has its working directory inside the worktree,
    "git-refused: <detail>" when git itself refused (Q10-6: the caller
    distinguishes the two, WORKTREE-IN-USE names only the busy case). The
    main working tree and any path that is not a linked worktree of ``repo``
    are never removed: GitError.
    """
    target = Path(os.path.realpath(path))
    if process_in(target) is not None:
        return "busy"
    listed = _git(repo, ["worktree", "list", "--porcelain"]).stdout
    linked = [
        Path(os.path.realpath(line[len(b"worktree ") :].decode("utf-8", "surrogateescape")))
        for line in listed.splitlines()
        if line.startswith(b"worktree ")
    ]
    if target not in linked[1:]:
        raise GitError("GIT", f"{path} is not a linked worktree of {repo}")
    try:
        _git(repo, ["worktree", "remove", "--force", str(target)])
    except GitError as exc:
        return f"git-refused: {exc.detail}"
    return None

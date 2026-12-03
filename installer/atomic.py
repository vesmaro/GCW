"""Atomic deployment mechanics (design §4.1 — followed verbatim).

Per-component sequence (the commit point is the stage rename):

    1. stage   <target>/.gcw-stage-<pid>-<rand>/   same FS as target;
               fsync of EVERY file happens here, before rename (F-13)
    2. verify  sha256 of each staged file == planned digest
    3. guard   lstat(final): symlink -> REFUSED (CWE-367);
               ancestor-chain gate (F-04): every level from the
               pre-resolved trusted root down is opened
               O_RDONLY|O_DIRECTORY|O_NOFOLLOW and its st_dev/st_ino is
               compared against the trusted resolution
    4. backup  rename(final -> <target>/.gcw-backup/<id>-<ts>)
    5. swap    rename(stage -> final)   — atomic within one FS
    6. durable fsync(parent dir)        — AFTER the rename (F-13)
    7. record  ownership registry FIRST, then the lock (F-02); each
               record: temp + replace + fsync

Mode policy (F-14): an existing `final` keeps its previous mode; new
files are 0644, directories 0755; the process umask is normalized for
the duration of the install.

Crash recovery — digest arbitration (F-02), sediment-gated: a restore
or a committed shortcut runs only against crash sediment (leftover
stages / this component's backups). `final` with the planned digest ->
record completion ("committed"); `final` with a divergent digest and no
restore condition -> a legitimate previous version, the normal update
path runs (never an error); `final` absent with a backup present ->
restore. A restore never regresses a newer final with an older backup.

Unix-only mechanics (O_NOFOLLOW); Windows is a documented limitation
(design §10 в.10).
"""

from __future__ import annotations

import errno
import hashlib
import os
import shutil
import stat as stat_m
import time
from dataclasses import dataclass
from pathlib import Path

from installer.errors import (
    ANCESTOR_SYMLINK,
    DIGEST_MISMATCH,
    TARGET_SYMLINK,
    InstallerError,
    RefusedError,
)

FILE_MODE = 0o644  # F-14: new files
DIR_MODE = 0o755  # F-14: new directories
STAGE_PREFIX = ".gcw-stage-"
BACKUP_DIR_NAME = ".gcw-backup"


# ---------------------------------------------------------------------------
# fsync discipline (F-13)
# ---------------------------------------------------------------------------

def fsync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def fsync_write(path: Path, data: bytes) -> None:
    """Write bytes and fsync the file BEFORE any rename (F-13 step 1)."""
    with open(path, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())


def write_file_atomic(path: Path, data: bytes, *, mode: int = FILE_MODE) -> None:
    """Temp (O_EXCL|O_NOFOLLOW, same dir) -> fsync -> replace -> fsync dir (§4.2)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.gcw-tmp-{os.getpid()}-{os.urandom(3).hex()}"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise
    fsync_dir(path.parent)


# ---------------------------------------------------------------------------
# trusted root + ancestor-chain gate (F-04)
# ---------------------------------------------------------------------------

@dataclass
class TrustedRoot:
    """Pre-resolved deployment root: realpath taken ONCE, before any mutation."""

    raw: Path
    path: Path

    @classmethod
    def resolve(cls, raw: Path) -> "TrustedRoot":
        p = Path(os.path.realpath(Path(raw)))
        return cls(raw=Path(raw), path=p)


def gate_ancestor_chain(trusted: TrustedRoot, final: Path) -> None:
    """Walk EVERY ancestor level from the trusted root down to `final`.

    Each level is opened O_RDONLY|O_DIRECTORY|O_NOFOLLOW and its
    st_dev/st_ino compared with the trusted (pre-resolved) resolution of
    the path; any divergence or ELOOP refusal stops the install before
    the swap (design §4.1 step 3, audit F-04).
    """
    try:
        rel = final.absolute().relative_to(trusted.path)
    except ValueError as e:
        raise RefusedError(
            ANCESTOR_SYMLINK,
            f"target {final} is outside the trusted root {trusted.path}",
        ) from e
    expected: list[tuple[Path, int, int]] = []
    cur = trusted.path
    for part in rel.parts[:-1]:  # ancestors only; the final entry is guarded separately
        cur = cur / part
        try:
            st = cur.stat()  # trusted resolution of this level
        except OSError as e:
            raise RefusedError(ANCESTOR_SYMLINK, f"cannot resolve ancestor {cur}: {e}") from e
        expected.append((cur, st.st_dev, st.st_ino))
    for path, dev, ino in expected:
        try:
            fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        except OSError as e:
            if e.errno in (errno.ELOOP, errno.ENOTDIR):
                raise RefusedError(
                    ANCESTOR_SYMLINK,
                    f"ancestor {path} is a symlink (or not a directory) — REFUSED (CWE-367)",
                ) from e
            raise RefusedError(ANCESTOR_SYMLINK, f"cannot open ancestor {path}: {e}") from e
        try:
            st = os.fstat(fd)
        finally:
            os.close(fd)
        if st.st_dev != dev or st.st_ino != ino:
            raise RefusedError(
                ANCESTOR_SYMLINK,
                f"ancestor {path} changed identity between resolution and open "
                f"(dev/ino {dev}/{ino} -> {st.st_dev}/{st.st_ino}) — REFUSED (CWE-367)",
            )


def guard_final_path(final: Path) -> None:
    """§4.1 step 3: a symlink at the final path refuses the swap."""
    try:
        st = os.lstat(final)
    except FileNotFoundError:
        return
    if stat_m.S_ISLNK(st.st_mode):
        raise RefusedError(
            TARGET_SYMLINK,
            f"final path {final} is a symlink — REFUSED (CWE-367); "
            "remove it or point the install elsewhere",
        )


# ---------------------------------------------------------------------------
# stage -> verify -> backup -> swap
# ---------------------------------------------------------------------------

def new_stage_dir(target_dir: Path) -> Path:
    target_dir.mkdir(parents=True, exist_ok=True)
    stage = target_dir / f"{STAGE_PREFIX}{os.getpid()}-{os.urandom(4).hex()}"
    stage.mkdir(mode=DIR_MODE)
    return stage


def new_stage_file(target_dir: Path) -> Path:
    """Stage entry for a single-file component: the stage IS the file,
    so the commit rename lands exactly the file bytes at the final path."""
    target_dir.mkdir(parents=True, exist_ok=True)
    stage = target_dir / f"{STAGE_PREFIX}{os.getpid()}-{os.urandom(4).hex()}"
    fd = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, FILE_MODE)
    os.close(fd)
    return stage


def materialize_stage(stage: Path, files: dict[str, bytes]) -> None:
    """Write the component tree into the stage; fsync EVERY file (F-13)."""
    for rel in sorted(files):
        dst = stage / rel
        dst.parent.mkdir(parents=True, exist_ok=True, mode=DIR_MODE)
        fsync_write(dst, files[rel])
    fsync_dir(stage)


def verify_stage(stage: Path, files: dict[str, bytes]) -> None:
    """§4.1 step 2: staged bytes must equal the planned bytes exactly."""
    for rel, data in files.items():
        dst = stage / rel
        try:
            staged = dst.read_bytes()
        except OSError as e:
            raise InstallerError(
                DIGEST_MISMATCH, f"staged file {dst} unreadable: {e}"
            ) from e
        if hashlib.sha256(staged).hexdigest() != hashlib.sha256(data).hexdigest():
            raise InstallerError(
                DIGEST_MISMATCH, f"staged file {dst} does not match the planned digest"
            )


def verify_stage_file(stage: Path, data: bytes) -> None:
    """§4.1 step 2 for a single-file stage (the stage IS the file)."""
    try:
        staged = stage.read_bytes()
    except OSError as e:
        raise InstallerError(
            DIGEST_MISMATCH, f"staged file {stage} unreadable: {e}"
        ) from e
    if hashlib.sha256(staged).hexdigest() != hashlib.sha256(data).hexdigest():
        raise InstallerError(
            DIGEST_MISMATCH, f"staged file {stage} does not match the planned digest"
        )


def sweep_dead_stages(target_dir: Path) -> int:
    """Remove stage dirs left by dead pids (crash sweep). Live pids survive."""
    removed = 0
    if not target_dir.is_dir():
        return removed
    for entry in target_dir.glob(STAGE_PREFIX + "*"):
        name = entry.name[len(STAGE_PREFIX):]
        pid_part = name.split("-", 1)[0]
        if not pid_part.isdigit():
            continue
        pid = int(pid_part)
        if pid == os.getpid():
            continue
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink(missing_ok=True)
            removed += 1
        except PermissionError:
            continue  # pid alive (owned by another user)
    return removed


def backup_final(final: Path, target_dir: Path, comp_label: str) -> Path | None:
    """§4.1 step 4: move the previous state aside; returns the backup path."""
    if not (final.exists() or final.is_symlink()):
        return None
    backup_root = target_dir / BACKUP_DIR_NAME
    backup_root.mkdir(parents=True, exist_ok=True, mode=DIR_MODE)
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    dst = backup_root / f"{comp_label}-{ts}-{os.urandom(2).hex()}"
    os.rename(final, dst)
    fsync_dir(backup_root)  # the rename must survive a crash too (F-13)
    return dst


def swap(stage: Path, final: Path, target_dir: Path) -> None:
    """§4.1 steps 5-6: rename is the commit point, then fsync the dir."""
    os.rename(stage, final)
    fsync_dir(target_dir)


def prune_backups(target_dir: Path, comp_label: str, keep: int = 1) -> int:
    """Keep-last-N backup cleanup per component (default 1, design §4.1)."""
    backup_root = target_dir / BACKUP_DIR_NAME
    if not backup_root.is_dir():
        return 0
    mine = sorted(p for p in backup_root.iterdir() if p.name.startswith(comp_label + "-"))
    removed = 0
    for old in mine[:-keep] if keep else mine:
        shutil.rmtree(old, ignore_errors=True) if old.is_dir() and not old.is_symlink() else old.unlink(missing_ok=True)
        removed += 1
    return removed


# ---------------------------------------------------------------------------
# digest arbitration (F-02)
# ---------------------------------------------------------------------------

def digest_of_path(path: Path) -> str:
    """sha256 of a file or the sha256-tree-v1 digest of a directory.

    Ф3 (2026-11): the inline ``rel\\0bytes\\0`` concatenation is GONE —
    this function DELEGATES to installer.index.tree_digest, the single
    implementation of the sha256-tree-v1 formula (schemas/
    digest-manifest-v1.md §2). Two live implementations of one digest
    formula is a supply-chain defect: the F-02 arbitration must speak
    exactly the digest space the lock and the release manifest pin."""
    if path.is_dir() and not path.is_symlink():
        from installer.index import tree_digest

        files: dict[str, bytes] = {}
        for f in sorted(path.rglob("*")):
            if f.is_file() and not f.is_symlink():
                files[f.relative_to(path).as_posix()] = f.read_bytes()
        return tree_digest(files)
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def latest_backup(target_dir: Path, comp_label: str) -> Path | None:
    backup_root = target_dir / BACKUP_DIR_NAME
    if not backup_root.is_dir():
        return None
    mine = sorted(p for p in backup_root.iterdir() if p.name.startswith(comp_label + "-"))
    return mine[-1] if mine else None


def restore_backup(backup: Path, final: Path, target_dir: Path) -> None:
    _remove_path(final)
    os.rename(backup, final)
    fsync_dir(target_dir)


def _backup_is_newer(backup: Path, final: Path) -> bool:
    """True when the backup content is newer than the live final content.

    Rename preserves mtimes, so both carry the mtime of their own
    materialization (stage-write time); the comparison orders the two
    generations. Equal/older backup -> not newer (no restore).
    """
    try:
        return backup.stat().st_mtime_ns > final.stat().st_mtime_ns
    except OSError:
        return False


def arbitrate(final: Path, target_dir: Path, comp_label: str, planned_digest: str) -> str:
    """Crash-window recovery (F-02) — restoring/refusing only on sediment.

    Sediment = leftover `.gcw-stage-*` entries or this component's
    `.gcw-backup/<label>-*` entries (design §4.1 windows 4<->5 and 5->7).

    Semantics (review fix: arbitration must never block a plain update):

    - `final` carries the planned digest -> "committed": the deployment
      outcome is already in place, the caller only completes the record
      step. This holds with or without sediment — without sediment it is
      a repeated identical install (idempotent, nothing was mutated).
    - `final` carries a DIFFERENT digest, no restore condition -> "clean":
      it is the legitimately installed previous version; the caller runs
      the normal guard -> backup -> swap path (a version update). Only
      sediment-backed crash states can trigger a restore.
    - `final` absent, backup present (window 4<->5: final was renamed
      aside) -> "restore" from the backup.
    - `final` present with a divergent digest AND sediment: restore only
      when the backup is the NEWER state; an older backup must never
      regress a newer final (N-2 over N-1), and a backup byte-identical
      to the final is stale sediment — both leave `final` untouched
      ("clean", the normal update path then replaces the ledger).

    Returns one of: "clean" | "restore" | "committed".
    """
    final_present = final.exists() or final.is_symlink()
    backup = latest_backup(target_dir, comp_label)
    if final_present:
        actual = digest_of_path(final)
        if actual == planned_digest:
            return "committed"
        if backup is None:
            # Stage-only sediment (or none) cannot justify a restore:
            # this is the installed previous version -> normal update.
            return "clean"
        if _backup_is_newer(backup, final) and digest_of_path(backup) != actual:
            restore_backup(backup, final, target_dir)
            return "restore"
        return "clean"
    if backup is not None:
        restore_backup(backup, final, target_dir)
        return "restore"
    return "clean"


def remove_path(path: Path) -> None:
    """Remove a deployed entry (dir, file, or symlink) if present."""
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()

# Back-compat alias for internal callers.
_remove_path = remove_path


class Umask:
    """F-14: normalize the umask for the duration of an install run."""

    def __enter__(self) -> "Umask":
        self._saved = os.umask(0o022)
        return self

    def __exit__(self, *exc) -> None:
        os.umask(self._saved)

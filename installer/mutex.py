"""Engine mutual exclusion (design §4.3, F-03).

Mutating runs on one profile are serialized by a profile lockfile
`<state>/gcw-install.lock` under flock(LOCK_EX|LOCK_NB): a second run on
a BUSY profile is an explicit refusal naming the owner (pid, command,
acquisition time) — not a wait and not a textual convention. Parallel
runs on DIFFERENT profiles are allowed (per-profile locks).

Stale-lock policy: the owner is dead (kill(pid, 0) fails) AND the
lockfile age exceeds the threshold (default 5 minutes, configurable) ->
the lock is considered stale, auto-released with a report line, and the
acquisition is retried once. A live owner of any age refuses.

Race discipline (review fix P2-3): release() flocks-unlocks and closes
the fd but NEVER unlinks the stamp — unlinking between a parallel
reader's open() and flock() splits the lock across two inodes
(split-brain). The leftover stamp is harmless: acquisition is gated by
the kernel flock, and the stale logic already interprets a stamp whose
owner is gone. Additionally, after a successful flock the fd's inode is
compared against the on-disk path's inode; a mismatch (the file was
replaced between open and flock) closes the fd and retries the
acquisition from scratch, bounded.
"""

from __future__ import annotations

import errno
import fcntl
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from installer.errors import LOCK_HELD, InstallerError

DEFAULT_STALE_SECONDS = 300  # design §4.3 default threshold
_ACQUIRE_RETRIES = 5  # bounded open->flock inode-drift retries


@dataclass
class LockOwner:
    pid: int
    command: str
    acquired_at: str


def _read_owner(path: Path) -> LockOwner | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return LockOwner(
            pid=int(data["pid"]),
            command=str(data.get("command", "")),
            acquired_at=str(data.get("acquired_at", "")),
        )
    except (ValueError, OSError, KeyError):
        return None


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # alive, owned by someone else
    return True


class ProfileMutex:
    """Exclusive mutating-run lock for one profile's state directory."""

    def __init__(
        self,
        state_dir: Path,
        *,
        lock_name: str = "gcw-install.lock",
        stale_seconds: int = DEFAULT_STALE_SECONDS,
    ) -> None:
        self.path = Path(state_dir) / lock_name
        self.stale_seconds = stale_seconds
        self._fd: int | None = None
        self.warnings: list[str] = []

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _attempt in range(_ACQUIRE_RETRIES):
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as e:
                os.close(fd)
                if e.errno not in (errno.EACCES, errno.EAGAIN):
                    raise InstallerError(LOCK_HELD, f"cannot lock {self.path}: {e}") from e
                # flock held by a LIVE owner (a dead owner's kernel lock is
                # already gone, so this branch is live-owners only).
                owner = _read_owner(self.path)
                who = (
                    f"pid {owner.pid} ({owner.command}), acquired {owner.acquired_at}"
                    if owner
                    else "unknown owner"
                )
                raise InstallerError(
                    LOCK_HELD,
                    f"another engine run holds {self.path} — {who}. "
                    "Parallel runs on the same profile are refused (design §4.3); "
                    "different profiles may run in parallel.",
                ) from e
            # flock won — but the file may have been REPLACED between our
            # open() and flock() (external unlink+recreate); flocking such
            # an orphaned inode would not exclude anyone. Verify the fd's
            # inode against the live path and retry from scratch on drift.
            try:
                st_fd = os.fstat(fd)
                st_path = os.stat(self.path)
            except OSError:
                os.close(fd)
                continue
            if (st_fd.st_dev, st_fd.st_ino) != (st_path.st_dev, st_path.st_ino):
                os.close(fd)
                continue
            # We hold the lock; stamp the owner info while holding it.
            # Stale policy (design §4.3): flock is kernel-authoritative —
            # a dead owner's LOCK is already free, but its stamp may
            # linger; detect it, report, and replace (auto-release with a
            # warning in the run report).
            prev = _read_owner(self.path)
            if prev is not None and not _pid_alive(prev.pid):
                try:
                    age = time.time() - self.path.stat().st_mtime
                except OSError:
                    age = 0
                if age > self.stale_seconds:
                    self.warnings.append(
                        f"stale lock broken: {self.path} held by dead pid {prev.pid} "
                        f"for {int(age)}s (> {self.stale_seconds}s) — auto-released"
                    )
            os.ftruncate(fd, 0)
            os.write(
                fd,
                json.dumps(
                    {
                        "pid": os.getpid(),
                        "command": " ".join(sys.argv[:2]) or "installer-engine",
                        "acquired_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    }
                ).encode("utf-8"),
            )
            os.fsync(fd)
            self._fd = fd
            return
        raise InstallerError(
            LOCK_HELD,
            f"{self.path} kept changing identity between open and flock — "
            f"acquisition refused after {_ACQUIRE_RETRIES} attempts (external interference?)",
        )

    def release(self) -> None:
        if self._fd is None:
            return
        try:
            fcntl.flock(self._fd, fcntl.LOCK_UN)
        finally:
            os.close(self._fd)
            self._fd = None
            # The stamp is deliberately NOT unlinked (P2-3): unlinking here
            # races a parallel opener into split-brain (two processes
            # holding flocks on different inodes). The leftover stamp is
            # inert — the kernel flock is the gate, and the stale logic
            # already handles a stamp whose owner is gone.

    def __enter__(self) -> "ProfileMutex":
        self.acquire()
        return self

    def __exit__(self, *exc) -> None:
        self.release()

"""/proc sweep — detect registered secret values exposed as process
arguments or environment entries (GCW argv-shield, wave-2 + v2 environ
vector, incident #103 class).

Walks every numeric /proc/<pid> entry owned by the scanning UID, reads
``cmdline`` (NUL-separated argv tokens) and — by default — ``environ``
(NUL-separated ``KEY=value`` entries), matches tokens against the shield
index and reports PID, comm, source label, occurrence count, match kind
and the exposure surface. Values are NEVER included in a report — the
index only knows fingerprints, so it structurally cannot leak one.

Surfaces (``ProcHit.surface``):

* ``argv`` — a ``/proc/<pid>/cmdline`` token matched;
* ``environ`` — a ``/proc/<pid>/environ`` entry matched: the whole entry
  (rare) or, normally, the part after the first ``=`` (``KEY=value``).

Environ honesty: the file is readable only for LIVE same-UID processes;
kernel threads (kthreadd/kswapd/...) and zombies have an empty environ
(they count as scanned with zero entries, not as failures). An environ
read is a snapshot of the environment AT EXEC TIME — a ``setenv`` the
process performed later is invisible, so absence here is not proof the
process holds no secret now. The sweeper's own pid is excluded from
both surfaces.

Processes are a moving target: a pid that disappears, changes owner or
becomes unreadable mid-sweep is counted and skipped, never fatal. This
is a point-in-time detector — short-lived processes can exit between
sweeps; the cron cadence is the control, not a guarantee.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import NamedTuple

from .matcher import ShieldError, ShieldIndex

COMM_FALLBACK = "?"
#: comm is kernel-capped at 16 bytes; cap the rendered field defensively.
COMM_MAX_RENDER = 64

#: Exposure surface of a ProcHit (which /proc file matched).
SURFACE_ARGV = "argv"
SURFACE_ENVIRON = "environ"


class ProcHit(NamedTuple):
    """One sweep match: process identity + attribution. Never the value."""

    pid: int
    comm: str
    label: str
    occurrences: int
    match: str
    surface: str = SURFACE_ARGV


@dataclass
class SweepReport:
    """Counters + hits of one sweep (JSON-serializable, value-free)."""

    hits: list[ProcHit] = field(default_factory=list)
    pids_seen: int = 0
    pids_scanned: int = 0
    pids_other_uid: int = 0
    pids_unreadable: int = 0
    args_checked: int = 0
    environ_checked: int = 0
    environ_unreadable: int = 0
    own_pid: int = 0
    uid: int = -1
    root: str = "/proc"

    @property
    def hit_count(self) -> int:
        return len(self.hits)


def _read_comm(proc_dir: str) -> str:
    """Best-effort process name; unreadable or empty comm never fails a sweep."""
    try:
        with open(os.path.join(proc_dir, "comm"), "r", encoding="utf-8",
                  errors="replace") as fh:
            comm = fh.read().strip()
    except OSError:
        return COMM_FALLBACK
    if not comm:
        return COMM_FALLBACK
    rendered = "".join(ch if ch.isprintable() else "?" for ch in comm)
    return rendered[:COMM_MAX_RENDER]


def sweep_proc(index: ShieldIndex, *, root: str | os.PathLike = "/proc",
               own_pid: int | None = None, uid: int | None = None,
               include_environ: bool = True) -> SweepReport:
    """Sweep ``root`` (default /proc) for argv tokens and (by default)
    environ entries matching ``index``.

    ``own_pid``/``uid`` are injectable for tests; defaults are the
    calling process and its UID. ``include_environ=False`` restricts the
    sweep to ``cmdline`` (the wave-2 behaviour). Raises
    :class:`ShieldError` only when the proc tree itself cannot be listed.
    """
    own_pid = os.getpid() if own_pid is None else own_pid
    scan_uid = os.getuid() if uid is None else uid

    try:
        entries = sorted(os.listdir(root))
    except OSError as exc:
        raise ShieldError(f"cannot list proc root {root}: {exc.__class__.__name__}") from exc

    report = SweepReport(own_pid=own_pid, uid=scan_uid, root=str(root))
    match_counts: dict[tuple[int, str, str, str], int] = {}

    for entry in entries:
        if not entry.isdigit():
            continue
        report.pids_seen += 1
        pid = int(entry)
        if pid == own_pid:
            continue  # never match the sweeper's own argv or environment
        proc_dir = os.path.join(str(root), entry)
        try:
            proc_uid = os.stat(proc_dir).st_uid
        except OSError:
            report.pids_unreadable += 1
            continue
        if proc_uid != scan_uid:
            report.pids_other_uid += 1
            continue
        try:
            with open(os.path.join(proc_dir, "cmdline"), "rb") as fh:
                raw = fh.read()
        except (OSError, ValueError):
            report.pids_unreadable += 1
            continue
        report.pids_scanned += 1
        for token in (token for token in raw.split(b"\0") if token):
            report.args_checked += 1
            for label, kind in index.match_bytes(token):
                key = (pid, label, kind, SURFACE_ARGV)
                match_counts[key] = match_counts.get(key, 0) + 1
        if not include_environ:
            continue
        try:
            with open(os.path.join(proc_dir, "environ"), "rb") as fh:
                env_raw = fh.read()
        except (OSError, ValueError):
            # cmdline readable but environ raced away: rare, counted, not fatal
            report.environ_unreadable += 1
            continue
        for env_entry in (item for item in env_raw.split(b"\0") if item):
            report.environ_checked += 1
            for label, kind in index.match_bytes(env_entry):
                key = (pid, label, kind, SURFACE_ENVIRON)
                match_counts[key] = match_counts.get(key, 0) + 1

    report.hits = [
        ProcHit(pid=pid, comm=_read_comm(os.path.join(str(root), str(pid))),
                label=label, occurrences=count, match=kind, surface=surface)
        for (pid, label, kind, surface), count in sorted(match_counts.items())
    ]
    return report

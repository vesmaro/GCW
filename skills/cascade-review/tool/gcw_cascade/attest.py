"""``attest`` — the control probe of a run, written by the instrument.

Design §4.1, attestation rule: a run is credited only with >= 2 ``attestation``
records written after its latest ``run_opened``. The leg calls this command as
its first and its last; the instrument computes everything and records it:

- ``head``: the HEAD of the run's worktree; ``head_match``: equals the pin.
  A mismatch still writes the record and then refuses ``HEAD-MISMATCH`` —
  the record is evidence, the refusal is the signal to the leg.
- the control line: the production files of the run's pack at the pin,
  sorted, empty and binary files skipped; the file index is
  ``int(sha256("<run-id>:<ordinal>")) mod count`` and the line index is the
  same digest mod the line count; the checksum is taken over the
  whitespace-stripped line. The values come from the pin through the object
  database — never from the worktree, the brief or the leg.
- ``pid``/``ppid``: the instrument process that wrote the record.

The human output is one line, ``attestation recorded (n)`` — never the
commit, the file or the line: the leg must not learn the control values.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from gcw_cascade import Refused, emit
from gcw_cascade import brief as brief_mod
from gcw_cascade.gitutil import GitError, blob_heads, read_blob, rev_parse, worktree_registered
from gcw_cascade.ledger import run_id_check, v

#: Binary detection, the stub scanner's convention: a NUL in the head.
_BINARY_HEAD = 8000


def _digest(*parts: bytes) -> str:
    return "sha256:" + hashlib.sha256(b"".join(parts)).hexdigest()


def control_line(repo: Path, pin: str, files: tuple[str, ...], seed: bytes) -> tuple[str, int, str] | None:
    """Pick and checksum the control line; ``None`` when no file qualifies.

    Every value is read from the pin through ``cat-file``, never from a
    working tree. W11-Q4: the filter reads only the head of each candidate
    (the stub scanner's binary check needs no more), so a candidate carries
    its name and nothing else — the one full read is the selected file's,
    once. QW-12-3: all candidate heads arrive in ONE ``cat-file --batch``
    (``gitutil.blob_heads``) — the selection runs inside the ledger lock,
    and one process replaces the one-per-file process of the first cut. A
    path the pin does not carry (vanished between the pack view and here),
    an empty head and a binary head are not candidates, as before; a batch
    that fails at git level refuses the command with its git code instead
    of masquerading as ``NO-PRODUCTION-FILE``.
    """
    heads = blob_heads(repo, pin, files, _BINARY_HEAD)
    candidates: list[str] = []
    for path in sorted(files):
        head = heads.get(path)
        if not head or b"\0" in head:
            continue  # vanished between the pack view and here, or binary: not a candidate
        candidates.append(path)
    if not candidates:
        return None
    index = int.from_bytes(hashlib.sha256(seed).digest(), "big") % len(candidates)
    path = candidates[index]
    blob = read_blob(repo, pin, path)  # the one full read: the chosen bytes
    lines = blob.decode("utf-8", "replace").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    line_index = int.from_bytes(hashlib.sha256(seed).digest(), "big") % len(lines)
    line = "".join(lines[line_index].split())
    return path, line_index + 1, _digest(line.encode("utf-8"))


def attest(session, ns) -> int:  # noqa: ANN001 — the frozen Handler shape
    """The handler of ``attest``; returns the exit code."""
    ctx = session.ctx
    run_id = getattr(ns, "run", None)
    if not run_id:
        raise Refused("USAGE", "attest needs --run RUN")
    run = ctx.runs.get(run_id)
    if run is None or not run.is_open:
        raise Refused("RUN-NOT-OPEN", f"no open run {run_id!r}")
    # SEC-11-1: the id came from the ledger — cross-boundary data; the
    # record's worktree and pack are consumed below it, never before.
    run_id_check(run.id)

    worktree = Path(run.worktree)
    worktree_match = (worktree / ".git").exists()
    head = "0" * 40
    if worktree_match:
        try:
            head = rev_parse(worktree, "HEAD")
        except GitError:  # QW-12-4: only a git-class failure means "no usable HEAD"
            worktree_match = False
    head_match = worktree_match and head == ctx.pin

    pack = brief_mod.pack_view(ctx.rules, ctx, session.toplevel, run.pack, only=run.zones)

    # The ordinal is derived INSIDE the transaction, from the state the lock
    # sees (design F-3): two concurrent attests read the same run and would
    # otherwise both claim the next ordinal. The control line is re-picked
    # under the lock with the seed of that ordinal — it reads the candidate
    # blobs of the pack, cheap at review scale, exact at any scale.
    with session.ledger.transaction("leg") as tx:
        live = tx.ctx.runs.get(run_id)
        if live is None or not live.is_open:
            raise Refused("RUN-NOT-OPEN", f"no open run {run_id!r}")
        # SEC S5-3: re-check the registration under the lock — the .git
        # pointer swapped post-open would report an attacker-chosen HEAD
        if not worktree_registered(session.toplevel, worktree):
            raise Refused(
                "WORKTREE-DIR",
                f"{worktree} is not this repository's registered worktree: "
                "re-open the run",
            )
        ordinal = live.attestations + 1
        chosen = control_line(
            session.toplevel, ctx.pin, pack.production_files, f"{run_id}:{ordinal}".encode("utf-8")
        )
        if chosen is None:
            raise Refused(
                "NO-PRODUCTION-FILE",
                f"pack {run.pack!r} holds no readable production file for the control line",
            )
        file_name, line_number, line_sha = chosen
        tx.append(
            "attestation",
            {
                "run": v("instrument", run_id),
                "ordinal": v("instrument", ordinal),
                "head": v("instrument", head),
                "head_match": v("instrument", head_match),
                "file": v("instrument", file_name),
                "line": v("instrument", line_number),
                "line_sha256": v("instrument", line_sha),
                "worktree_match": v("instrument", worktree_match),
                "pid": v("instrument", os.getpid()),
                "ppid": v("instrument", os.getppid()),
            },
        )

    # QW-6: one document per command — on a head mismatch the refusal
    # rides inside the first document (with --json) and the exit is 1;
    # a second emit would corrupt --json consumers.
    document = {"run": run_id, "ordinal": ordinal, "head_match": head_match}
    lines = [f"attestation recorded ({ordinal})"]
    if head_match:
        emit(session.json, document, *lines)
        return 0
    document["refused"] = {
        "code": "HEAD-MISMATCH",
        "detail": f"the worktree HEAD {head[:12]} differs from the pin {ctx.pin[:12]} — "
        "the record stands; the leg must explain the difference",
    }
    lines.append(
        f"HEAD-MISMATCH: the worktree HEAD {head[:12]} differs from the pin {ctx.pin[:12]} — "
        "the record stands; the leg must explain the difference"
    )
    emit(session.json, document, *lines)
    return 1

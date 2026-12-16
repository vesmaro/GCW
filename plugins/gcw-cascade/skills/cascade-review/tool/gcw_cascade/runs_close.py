"""``close`` — check a run, credit what it fully read, record its findings.

Design §4.5, in order; lane B's refusal codes of report-format.md and
findings-format.md extend the list. Every refusal writes ``run_refused``
and leaves the run open; the one transaction (step 11) writes
``look_credited`` per fully read zone, ``finding_opened`` per finding with
ledger-assigned ids, ``run_closed`` — and nothing on failure. ``close
--abort`` runs the secret check and the findings parse only, keeps the
findings that parse and cite the pin, saves the tree difference as
``runs/<id>/aborted.diff`` and writes ``run_closed`` with ``result:
aborted``.

The secret check runs BEFORE anything enters the ledger or ``probes/``:
the declared scanner of the rules file scans the run's quarantine directory
and the candidate probe files (new files in the worktree whose name carries
the run id). A hit stores the masked copy, writes ``secret_hit`` — file,
line and rule name only, never a value — and refuses ``SECRET-HIT``.
``gcw_cascade.secrets`` is lane A1's module; it is imported here, at the
check, so the refusal for a state without a declared scanner comes first.

The brief's recorded hash and inlined digests live on the latest
``run_opened`` event of the run (the chain was verified when the command
opened the ledger); ``run_opened`` is read again here for exactly those
fields. The zone projection of the pack comes through ``brief.pack_view``:
names and hashes from the ledger, file lists from the pin, drift-refused
on mismatch — the same table ``open`` and ``attest`` saw.
"""

from __future__ import annotations

import errno
import os
import re
import shutil
import stat
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from gcw_cascade import CascadeError, Refused, emit
from gcw_cascade import brief as brief_mod
from gcw_cascade.ledger import LedgerError
from gcw_cascade.gitutil import GitError, process_in, read_blob, refs_state, shared_git_state, tree_delta, worktree_registered, worktree_remove
from gcw_cascade.rules import config_binding_drift
from gcw_cascade.ledger import Context, Rules, RunView, atomic_write, run_id_check, v
from gcw_cascade.primitives import digest_file

#: The field labels of one finding block, in template order (findings-format).
FIELD_LABELS = (
    "severity",
    "title",
    "zone",
    "file",
    "line",
    "class",
    "mechanism",
    "scenario",
    "proof",
    "confidence",
    "fix",
    "same_pattern_elsewhere",
    "duplicate",
)
_FIELD = re.compile(r"^([a-z_]+): (.*)$")
_BLOCK = re.compile(r"^#{2,6} F-(\d+)\s*$")
_VERDICT = re.compile(
    r"^(FULL|PARTIAL) COVERAGE, (\d+) findings \(P0 (\d+) / P1 (\d+) / P2 (\d+) / P3 (\d+)\)$"
)
_TERMINATOR = re.compile(r"^<!-- gcw-cascade:end run=([A-Za-z0-9._-]+) -->$")
_FILE = re.compile(r"^[A-Za-z0-9._/-]+$")
_SEVERITIES = ("P0", "P1", "P2", "P3")
_TITLE_MAX = 200
_TEMPLATE_INDEX = {label: index for index, label in enumerate(FIELD_LABELS)}


# --- the findings grammar (findings-format.md) ---


@dataclass
class Block:
    """One finding block as it was written, and everything wrong with it."""

    local_id: str
    start: int  # the line it starts at, 1-based
    fields: dict[str, str] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    def problem(self, label: str, text: str) -> None:
        name = f"F-{self.local_id} {label}: " if label else f"F-{self.local_id}: "
        self.problems.append(f"{name}{text}")

    @property
    def clean(self) -> bool:
        return not self.problems


def _strip_wrap(value: str) -> str:
    """One layer of surrounding backticks or double asterisks (note 5)."""
    for wrap in ("`", "**"):
        if value.startswith(wrap) and value.endswith(wrap) and len(value) > 2 * len(wrap):
            return value[len(wrap) : -len(wrap)]
    return value


def parse_findings(text: str, catalogue_ids: set[str]) -> list[Block]:
    """Every block of ``findings.md`` with its field values and its problems.

    This is the block grammar only — no git, no pack: the citation and zone
    checks run where the pin is at hand.
    """
    blocks: list[Block] = []
    current: Block | None = None
    label: str | None = None
    parts: list[str] = []
    position = 0

    def close_value() -> None:
        nonlocal label, parts
        if current is not None and label is not None:
            current.fields[label] = " ".join(part for part in parts if part)
        label, parts = None, []

    for line in text.splitlines():
        position += 1
        start = _BLOCK.match(line)
        if start:
            close_value()
            current = Block(local_id=start.group(1), start=position)
            blocks.append(current)
            label, parts = None, []
            continue
        if current is None:
            continue  # text outside blocks is not parsed and creates nothing
        field_line = _FIELD.match(line)
        if field_line and field_line.group(1) in FIELD_LABELS:
            close_value()
            label = field_line.group(1)
            parts = [field_line.group(2)]
            if label in current.fields:
                current.problem(label, "repeated")
            elif (
                current.order
                and _TEMPLATE_INDEX[label] <= _TEMPLATE_INDEX[current.order[-1]]
            ):
                current.problem(label, "out of template order")
            else:
                current.order.append(label)
                if label == "title" and len(parts[0]) > _TITLE_MAX:
                    current.problem(label, f"longer than {_TITLE_MAX} characters")
        elif line.strip():
            parts.append(line.strip())
    close_value()

    seen: set[str] = set()
    for block in blocks:
        if block.local_id in seen:
            block.problem("", "local id repeats within the run")
        seen.add(block.local_id)
        for wanted in FIELD_LABELS:
            if wanted not in block.fields:
                block.problem(wanted, "missing")
        if not block.clean:
            continue
        severity = _strip_wrap(block.fields["severity"])
        if severity not in _SEVERITIES:
            block.problem("severity", f"{block.fields['severity']!r} is not P0..P3")
        line_value = _strip_wrap(block.fields["line"])
        if not re.fullmatch(r"[0-9]+", line_value) or int(line_value) < 1:
            block.problem("line", f"{block.fields['line']!r} is not a line above zero")
        confidence = _strip_wrap(block.fields["confidence"])
        if confidence.split(" ")[0] not in ("high", "medium", "low"):
            block.problem("confidence", f"{confidence!r} does not start high, medium or low")
        klass = _strip_wrap(block.fields["class"])
        if klass != "none" and klass not in catalogue_ids:
            block.problem("class", f"{klass!r} is no catalogue id")
        written_zone = _strip_wrap(block.fields["zone"])
        if written_zone != "outside-pack" and not written_zone:
            block.problem("zone", "empty")
        name = _strip_wrap(block.fields["file"])
        if not _FILE.fullmatch(name) or ".." in name.split("/") or name.startswith(("/", "./")):
            block.problem("file", f"{name!r} is not a path from the tree root")
    return blocks


# --- the coverage grammar (report-format.md) ---


@dataclass
class Row:
    """One ``coverage.tsv`` row."""

    line_no: int
    zone: str
    read: int
    total: int
    status: str
    note: str


def parse_coverage(text: str) -> tuple[dict[str, Row], list[str]]:
    """The last row per zone, and the malformed lines with their numbers."""
    problems: list[str] = []
    last: dict[str, Row] = {}
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip("\r")
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != 4:
            problems.append(f"line {number}: {len(fields)} fields, four expected")
            continue
        zone, counts, status, note = fields
        match = re.fullmatch(r"([0-9]+)/([0-9]+)", counts)
        if not match:
            problems.append(f"line {number}: {counts!r} is not READ/TOTAL")
            continue
        read, total = int(match.group(1)), int(match.group(2))
        if read > total:
            problems.append(f"line {number}: more files read than the zone holds")
            continue
        consistent = (
            (status == "fully" and read == total)
            or (status == "partly" and 0 < read < total)
            or (status == "not read" and read == 0)
        )
        if not consistent:
            problems.append(f"line {number}: status {status!r} disagrees with {read}/{total}")
            continue
        if status != "not read" and not note.strip():
            problems.append(f"line {number}: what was checked is empty")
            continue
        last[zone] = Row(number, zone, read, total, status, note)
    return last, problems


def parse_report(text: str, run_id: str) -> tuple[tuple[str, dict[str, int]] | None, str | None, str | None]:
    """``(verdict, terminator problem, format problem)``, each None when fine.

    The terminator is checked by shape only here: absent and foreign are
    different problems, mapped by the caller to INTERRUPTED and
    REPORT-MALFORMED.
    """
    non_blank = [line.rstrip("\r") for line in text.splitlines() if line.strip()]
    if not non_blank:
        return None, "absent", "the report is empty"
    verdict = _VERDICT.match(non_blank[0])
    if not verdict:
        return None, None, f"the first line is not a verdict line: {non_blank[0][:80]!r}"
    terminator = _TERMINATOR.match(non_blank[-1])
    if not terminator:
        return None, "absent", None
    if terminator.group(1) != run_id:
        return None, f"it names run {terminator.group(1)!r}, not {run_id!r}", None
    counts = {
        "total": int(verdict.group(2)),
        "P0": int(verdict.group(3)),
        "P1": int(verdict.group(4)),
        "P2": int(verdict.group(5)),
        "P3": int(verdict.group(6)),
    }
    return (verdict.group(1), counts), None, None


# --- the secret boundary (design §4.8) ---


def _scan(scanner, directory: Path) -> list:  # noqa: ANN001 — the frozen Hit shape
    """The declared scanner over one directory, through lane A1's module."""
    from gcw_cascade import secrets as secrets_module  # frozen signature only

    if scanner is None:
        raise Refused(
            "SECRET-SCANNER",
            "the rules file declares no secret scanner — close refuses, fail closed",
        )
    return list(secrets_module.scan(scanner, directory))


def _contained(base: Path, relative: str) -> Path:
    """The scanner-reported path joined inside ``base`` — never an escape.

    ``hit.file`` is scanner output, not instrument data: a ``..`` or an
    absolute path must not move the masked copy out of the directory that
    was scanned.
    """
    candidate = (base / relative).resolve()
    root = base.resolve()
    if candidate != root and root not in candidate.parents:
        raise CascadeError("SECRET-MASK-PATH", f"{relative!r} escapes the scanned directory")
    return candidate


def _safe_path(value: Path | str) -> str:
    """A hostile-repo path rendered safe for a message or a ledger detail.

    The probe and scanner-reported paths are cross-boundary data — a
    hostile repository picks their names (the CWE-117/CWE-150 family): a
    raw newline would forge ledger lines, a carriage return would rewrite
    the terminal line, an ANSI escape would hide text or move the cursor,
    a NUL would truncate it, a quote would break out of the quoting, and
    a bidi/format character would visually reorder it. ``repr`` of the
    string form is the stdlib's injection-safe rendering for a data
    value: every non-printable code point (C0 beyond TAB, DEL, C1, the
    Cf and Zl/Zp categories) becomes a visible ``\\xNN``/``\\uNNNN``
    escape and the value stays quoted and one line. The free-text channel
    (git stderr) keeps the removal-based ``_brief`` contract instead —
    different data, different rendering.
    """
    return repr(str(value))


def secret_check(
    rules: Rules, run_dir: Path, candidates: list[tuple[str, Path]], recorded_config_sha: str
) -> tuple[list[dict], bool, Path | None]:
    """Scan the run directory and the candidate probe files; mask on a hit.

    Returns ``(secret_hit data list, clean, staging)``. A hit stores the
    masked copy — in place for the run directory, under ``runs/<id>/masked/``
    for a worktree candidate — and the caller refuses; a masking failure is
    surfaced, never swallowed (the ledger must not say "masked copy stored"
    over a copy that was not written). ``staging`` holds the scanned copies
    of the candidates: the CALLER commits it to ``probes/`` or removes it —
    the harvest moves these bytes, never a fresh copy of the worktree.
    """
    from gcw_cascade import secrets as secrets_module  # frozen signature only

    drift = config_binding_drift(rules.secrets, recorded_config_sha)
    if drift:
        raise Refused("SECRET-SCANNER", f"{drift} — the config binding moved; re-run init")
    events: list[dict] = []
    clean = True
    staging: Path | None = None
    try:
        if candidates:
            # S4-8: the staging lives under the state's own tmp/ — same
            # filesystem as probes/, so the harvest commit is a rename
            state_tmp = run_dir.parent.parent / "tmp"  # <state>/tmp
            state_tmp.mkdir(parents=True, exist_ok=True)
            staging = Path(tempfile.mkdtemp(prefix="probe-scan-", dir=state_tmp))
            for relative, absolute in candidates:
                target = staging / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    fd = os.open(absolute, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                except OSError as exc:
                    raise CascadeError("PROBE-COPY-FAILED", f"{_safe_path(absolute)}: {exc.strerror}") from None
                try:
                    if not stat.S_ISREG(os.fstat(fd).st_mode):
                        raise CascadeError("PROBE-COPY-FAILED", f"{_safe_path(absolute)}: not a regular file")
                    with os.fdopen(fd, "rb", closefd=False) as handle:
                        payload = handle.read()
                finally:
                    os.close(fd)
                target.write_bytes(payload)
        if run_dir.is_dir():
            for hit in _scan(rules.secrets, run_dir):
                clean = False
                path = _contained(run_dir, hit.file)
                try:
                    atomic_write(path, secrets_module.mask_bytes(path.read_bytes(), [hit]))
                except OSError as exc:
                    raise CascadeError("SECRET-MASK-WRITE", f"{_safe_path(path)}: {exc.strerror}") from exc
                events.append(
                    {
                        "source": "close",
                        "run": run_dir.name,
                        "file": f"runs/{run_dir.name}/{hit.file}",
                        "line": hit.line,
                        "rule": hit.rule,
                    }
                )
        if staging is not None:
            for hit in _scan(rules.secrets, staging):
                clean = False
                source = _contained(staging, hit.file)
                masked = _contained(run_dir / "masked", hit.file)
                if not secrets_module.write_masked(source, masked, [hit]):
                    raise CascadeError(
                        "SECRET-MASK-WRITE",
                        f"{_safe_path(source)}: the masked copy was not written",
                    )
                events.append(
                    {
                        "source": "close",
                        "run": run_dir.name,
                        "file": hit.file,
                        "line": hit.line,
                        "rule": hit.rule,
                    }
                )
    except BaseException:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
        raise
    return events, clean, staging


# --- the recorded opening of the run ---


def opened_event(ctx: Context, run_id: str) -> dict:
    """The data of the latest ``run_opened`` of ``run_id``.

    Read from the derived context — the chain and the digest were verified
    when the ledger opened — never from the raw ledger file.
    """
    data = ctx.opened.get(run_id)
    if not data:
        raise Refused("RUN-NOT-OPEN", f"run {run_id!r} was never opened")
    return data


# --- shared plumbing of close and close --abort ---


def _write_secret_hits(  # noqa: ANN001 — the frozen Handler shape
    session, run: RunView, hits: list[dict], staging: Path | None
) -> int:
    """Record every hit and refuse SECRET-HIT; the run stays open.

    The staging of the scan is removed here: a refused close commits no
    probe, scanned or not."""
    if staging is not None:
        shutil.rmtree(staging, ignore_errors=True)
    first = hits[0]
    # The one hostile-safe composition serves the ledger detail and the
    # emit line: the file name is a scanner report of a hostile
    # repository's file, so it renders through _safe_path (the structured
    # ``hits`` of the JSON document stay the raw data values — the record,
    # not the message).
    marked = (
        f"{_safe_path(first['file'])}:{first['line']} rule {first['rule']}"
        " — masked copy stored"
    )
    with session.ledger.transaction("tech-lead") as tx:
        live = tx.ctx.runs.get(run.id)
        if live is None or not live.is_open:
            raise Refused("RUN-NOT-OPEN", f"no open run {run.id!r}")
        for hit in hits:
            tx.append(
                "secret_hit",
                {
                    "source": v("instrument", hit["source"]),
                    "run": v("instrument", hit["run"]),
                    "file": v("instrument", hit["file"]),
                    "line": v("instrument", hit["line"]),
                    "rule": v("instrument", hit["rule"]),
                },
            )
        tx.append(
            "run_refused",
            {
                "run": v("instrument", run.id),
                "checks": v("instrument", [{"code": "SECRET-HIT", "detail": marked}]),
            },
        )
    emit(
        session.json,
        {"refused": "SECRET-HIT", "run": run.id, "hits": hits},
        f"SECRET-HIT: {marked}",
    )
    return 1


def _refuse(session, run: RunView, code: str, detail: str) -> int:  # noqa: ANN001
    """Write ``run_refused`` for one check and refuse; the run stays open."""
    with session.ledger.transaction("tech-lead") as tx:
        tx.append(
            "run_refused",
            {
                "run": v("instrument", run.id),
                "checks": v("instrument", [{"code": code, "detail": detail}]),
            },
        )
    emit(session.json, {"refused": code, "detail": detail, "run": run.id}, f"{code}: {detail}")
    return 1


def _candidate_probes(repo: Path, worktree: Path, pin: str, run_id: str) -> tuple[list[tuple[str, Path]], list]:
    """New files of the worktree whose name carries the run id, and the rest.

    Regular files only, symlinks never followed — the probe pattern of the
    brief is the whole permission the leg has to add files; anything else in
    the difference voids the run.
    """
    candidates: list[tuple[str, Path]] = []
    foreign = []
    for delta in tree_delta(repo, worktree, pin):
        absolute = worktree / delta.path
        if delta.status == "A" and run_id in Path(delta.path).name:
            try:
                info = os.lstat(absolute)
            except OSError:
                foreign.append(delta)
                continue
            if stat.S_ISREG(info.st_mode):
                candidates.append((delta.path, absolute))
                continue
        foreign.append(delta)
    return candidates, foreign


def _finding_events(run: RunView, blocks: list[Block], ids: list[str]) -> list[dict]:
    """``finding_opened`` data per block, in file order, with ledger ids."""
    events = []
    for block, assigned in zip(blocks, ids):
        events.append(
            {
                "id": v("instrument", assigned),
                "run": v("instrument", run.id),
                "zone": v("instrument", _strip_wrap(block.fields["zone"])),
                "leg": v("instrument", run.leg),
                "pass": v("instrument", run.pass_kind),
                "severity": v("reported", _strip_wrap(block.fields["severity"])),
                "file": v("instrument", _strip_wrap(block.fields["file"])),
                "line": v("instrument", int(_strip_wrap(block.fields["line"]))),
                "title": v("reported", block.fields["title"]),
                "class": v("reported", _strip_wrap(block.fields["class"])),
                "same_pattern_elsewhere": v("reported", block.fields["same_pattern_elsewhere"]),
                "proof": v("reported", block.fields["proof"]),
                "confidence": v("reported", _strip_wrap(block.fields["confidence"])),
            }
        )
    return events


def _append_finding_events(tx, events: list[dict]) -> None:  # noqa: ANN001
    for data in events:
        tx.append("finding_opened", data)


def _next_ids(ctx: Context, count: int) -> list[str]:
    first = int(ctx.next_finding_id[2:])
    return [f"F-{first + offset}" for offset in range(count)]


def _read_texts(run_dir: Path) -> tuple[str, str, str]:
    def read(name: str) -> str:
        try:
            return (run_dir / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    return read("coverage.tsv"), read("findings.md"), read("report.md")


def _refresh_backup(session, ctx: Context) -> None:  # noqa: ANN001
    """Refresh ``<backup-dir>/<project-slug>/ledger.json`` when init recorded one.

    An OSError warns on stderr (QW-13): backups that silently stop are a
    standing debt the operator cannot see. The run_closed event carries
    BACKUP-STALE when the destination is not writable — probed before the
    transaction like the other warnings."""
    if not ctx.backup_dir:
        return
    destination = Path(ctx.backup_dir) / session.state.name
    try:
        destination.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(session.state / "ledger.json", destination / "ledger.json")
    except OSError as exc:
        print(f"warning: the ledger backup at {destination} failed: {exc}", file=sys.stderr, flush=True)


def _remove_worktree(
    session, worktree: Path, warnings: list[str], *, warn_busy: bool = True
) -> bool:  # noqa: ANN001
    """Step 12: from outside, by git; skipped while a process stands inside.

    ``warn_busy`` suppresses the duplicate WORKTREE-IN-USE when the
    pre-transaction probe already recorded it (QW-1: the event's warnings
    are built before the write; the removal only adds NEW information).
    """
    try:
        if worktree.is_dir() and process_in(worktree) is not None:
            if warn_busy:
                warnings.append("WORKTREE-IN-USE")
            return False
        reason = worktree_remove(session.toplevel, worktree)
        if reason == "busy":
            if warn_busy or "WORKTREE-IN-USE" not in warnings:
                # Q9-2: the pre-transaction probe may already have recorded the
                # busy worktree — the removal adds the code only when it is new.
                warnings.append("WORKTREE-IN-USE")
        elif reason is not None:
            # Q10-6: git refused the removal — that is WORKTREE-KEPT, not a
            # busy worktree; the reason's detail follows the code.
            warnings.append(f"WORKTREE-KEPT: {reason}")
        return reason is None
    except GitError as exc:
        warnings.append(f"WORKTREE-KEPT: {exc.detail}")
        return False


def _harvest_digests(staging: Path | None) -> dict[str, str]:
    """Digest the SCANNED staging copies — the bytes that enter ``probes/``.

    The staging was filled by ``secret_check``; digesting it (never a fresh
    copy of the worktree) closes the scan-vs-harvest window (design F-2).
    """
    if staging is None:
        return {}
    harvested: dict[str, str] = {}
    for path in sorted(staging.rglob("*")):
        if path.is_file():
            harvested[str(path.relative_to(staging))] = digest_file(path.read_bytes())
    return harvested


def _commit_harvest(session, run_id: str, staging: Path | None) -> None:  # noqa: ANN001
    """Same-filesystem rename (S4-8/Q4-11): the staging lives under the
    state's own tmp/, so the move cannot cross devices; on failure the
    staging survives — the committed digests never name bytes that exist
    nowhere. The finally-block of the credit path leaves the staging in
    place when the move fails instead of destroying digested bytes."""
    if staging is None:
        return
    harvest_dir = session.state / "probes" / run_id
    harvest_dir.parent.mkdir(parents=True, exist_ok=True)
    if harvest_dir.exists():
        shutil.rmtree(harvest_dir)
    shutil.move(str(staging), str(harvest_dir))


# --- the handler ---


def close(session, ns) -> int:  # noqa: ANN001 — the frozen Handler shape
    """The handler of ``close``; returns the exit code."""
    ctx, rules = session.ctx, session.rules
    assert isinstance(ctx.rules, Rules)
    run_id = getattr(ns, "run", None)
    if not run_id:
        raise Refused("USAGE", "close needs --run RUN")
    run = ctx.runs.get(run_id)
    if run is None or not run.is_open:
        raise Refused("RUN-NOT-OPEN", f"no open run {run_id!r}")
    # SEC-11-1: the id came from the ledger — cross-boundary data. It names
    # the run directory, the probe directories and the aborted diff of this
    # very command; nothing of it is consumed before the charset holds.
    run_id_check(run.id)
    if ns.abort:
        return _abort(session, ctx, rules, run)
    return _credit(session, ctx, rules, run)


def _credit(session, ctx: Context, rules: Rules, run: RunView) -> int:  # noqa: ANN001
    """The twelve checks of design §4.5, in order, then the one transaction."""
    run_dir = session.state / "runs" / run.id
    run_dir.mkdir(parents=True, exist_ok=True)
    worktree = Path(run.worktree)
    warnings: list[str] = []
    opened = opened_event(ctx, run.id)

    pack = brief_mod.pack_view(rules, ctx, session.toplevel, run.pack, only=run.zones)
    if not worktree_registered(session.toplevel, worktree):
        return _refuse(
            session, run, "WORKTREE-DIR",
            f"{worktree} is not this repository's registered worktree: "
            "the tree delta would read attacker-chosen content — re-open the run",
        )
    try:
        candidates, foreign = _candidate_probes(session.toplevel, worktree, ctx.pin, run.id)
    except GitError as exc:
        return _refuse(session, run, exc.code, exc.detail)

    # Step 3 — the secret check, before anything enters the ledger or probes/.
    try:
        hits, clean, staging = secret_check(rules, run_dir, candidates, ctx.scanner_config_sha256)
    except (Refused, CascadeError) as exc:
        return _refuse(session, run, exc.code, exc.detail)
    harvested_committed = False
    transaction_committed = False

    def _return_harvest_to_staging() -> None:
        """F-9/Q9-1: the harvest landed BEFORE the transaction — a refusal
        here would leave committed-clean-zone bytes with no probes_harvested
        record; move them back to the staging (the retry re-harvests) and
        mark the state HARVEST-STAGED. The move recreates the staging path
        the successful harvest consumed. Reachable from BOTH handlers: the
        LedgerError handler consumes the exception before the BaseException
        handler could run, so the compensator cannot live only there.
        SEC-W10-1: only while the transaction has NOT committed — a failure
        in the post-commit window (a non-GitError out of the backup refresh
        or the worktree removal, an asynchronous KeyboardInterrupt) must
        leave the probes where the committed probes_harvested record names
        them. The staging guard keeps a TypeError from masking the original
        exception. W11-Q3: the compensator's own move is guarded the same
        way — an OSError of the rename is warned on stderr and the probes
        stay put; the rollback's outcome never replaces the primary refusal
        the command reports."""
        if harvested_committed and not transaction_committed and staging is not None:
            probes_dir = session.state / "probes" / run.id
            try:
                if probes_dir.exists():
                    shutil.move(str(probes_dir), str(staging))
                    warnings.append("HARVEST-STAGED")
                    print(
                        f"warning: HARVEST-STAGED — probes of {run.id} returned to staging {staging} "
                        "(the transaction failed after the harvest commit); the retry re-harvests",
                        file=sys.stderr,
                        flush=True,
                    )
            except Exception as exc:  # noqa: BLE001 — a rollback failure is never the refusal
                print(
                    f"warning: the harvest return to staging {staging} failed ({exc}); "
                    f"the probes stay at {probes_dir} — fix the cause, then close again: "
                    "the retry re-harvests",
                    file=sys.stderr,
                    flush=True,
                )

    try:
        if hits:
            return _write_secret_hits(session, run, hits, staging)

        # Step 4 — the report terminator: absent means the leg was cut mid-pass.
        coverage_text, findings_text, report_text = _read_texts(run_dir)
        verdict, terminator_problem, format_problem = parse_report(report_text, run.id)
        if terminator_problem == "absent":
            return _refuse(
                session,
                run,
                "INTERRUPTED",
                "the report carries no terminator — continue with open --resume or end with close --abort",
            )
        if terminator_problem or format_problem:
            return _refuse(
                session, run, "REPORT-MALFORMED", terminator_problem or format_problem or ""
            )

        # Step 5 — attestation: a run without a shell is never credited, and a
        # shell that reported a foreign HEAD taints the coverage evidence
        # (DESIGN F-3): looks credited from a tree not at the pin are not
        # evidence of the reviewed content.
        if run.attestations < 2:
            return _refuse(
                session,
                run,
                "NO-SHELL",
                f"{run.attestations} attestation records since the latest opening, two needed",
            )
        if run.head_mismatches:
            return _refuse(
                session,
                run,
                "HEAD-MISMATCH",
                f"{run.head_mismatches} of {run.attestations} attestations since the latest opening "
                "recorded a worktree HEAD off the pin — the coverage evidence is tainted",
            )

        # Step 6 — the tree: new files carrying the run id, nothing else.
        if foreign:
            return _refuse(
                session,
                run,
                "TREE-DIRTY",
                f"{foreign[0].status} {foreign[0].path} — a run may add probe files only; "
                "the whole run is void",
            )

        # Step 7 — the shared .git: config, hooks, info/exclude; refs are a warning.
        current_git = shared_git_state(session.toplevel)
        for key in ("config", "hooks", "info/exclude"):
            if opened["shared_git"].get(key) != current_git.get(key):
                return _refuse(
                    session,
                    run,
                    "GIT-SHARED-DIRTY",
                    f"the shared {key} changed since the run opened",
                )
        if opened["shared_git"].get("refs"):
            now = digest_file(
                "\n".join(
                    f"{name} {oid}" for name, oid in sorted(refs_state(session.toplevel).items())
                ).encode("utf-8")
            )
            if now != opened["shared_git"]["refs"]:
                warnings.append("refs moved (legal)")

        # Step 8 — brief binding: the brief and every inlined reference, re-hashed.
        brief_path = session.state / opened["brief"]["path"]
        if not brief_path.is_file() or digest_file(brief_path.read_bytes()) != opened["brief"]["sha256"]:
            return _refuse(session, run, "BRIEF-CHANGED", f"{brief_path} changed after opening")
        for name, digest in opened["inlined"].items():
            path = brief_mod.TOOL_DIR.parent / name
            if not path.is_file() or digest_file(path.read_bytes()) != digest:
                return _refuse(session, run, "BRIEF-CHANGED", f"the inlined {name} changed after opening")
        # Q9-3: the catalogue sha is recorded at open unconditionally — a
        # catalogue missing or changed at close refuses, symmetric with the
        # brief binding above (fail closed, never fail open).
        catalogue = session.state / "catalogue.md"
        recorded = opened.get("catalogue_sha256", "")
        if not catalogue.is_file() or digest_file(catalogue.read_bytes()) != recorded:
            return _refuse(
                session, run, "BRIEF-CHANGED",
                f"the catalogue {catalogue} changed after opening",
            )

        # Step 9 — coverage arithmetic against the pack at the pin.
        rows, malformed = parse_coverage(coverage_text)
        if malformed:
            return _refuse(session, run, "COVERAGE-ROW-MALFORMED", malformed[0])
        counts = {zone.name: len(zone.files) for zone in pack.zones}
        for row in rows.values():
            if row.zone not in run.zones:
                return _refuse(
                    session,
                    run,
                    "ROW-OUT-OF-PACK",
                    f"line {row.line_no}: {row.zone!r} is not in pack {run.pack!r}",
                )
            if row.total != counts.get(row.zone, 0):
                return _refuse(
                    session,
                    run,
                    "ROW-COUNT-MISMATCH",
                    f"line {row.line_no}: {row.zone} holds {counts.get(row.zone, 0)} files at the pin,"
                    f" the row claims {row.total}",
                )

        # Step 10 — format and citations: a finding never disappears quietly.
        blocks = parse_findings(findings_text, brief_mod.catalogue_ids(session.state))
        for block in blocks:
            if not block.clean:
                return _refuse(session, run, "FINDING-MALFORMED", block.problems[0])
        place = brief_mod.classify(rules)

        def lines_of(path: str) -> int:
            try:
                blob = read_blob(session.toplevel, ctx.pin, path)
            except GitError:
                return 0
            lines = blob.decode("utf-8", "replace").split("\n")
            return len(lines) - 1 if lines and lines[-1] == "" else len(lines)

        # The cited zones are collected while the citations are checked (Q8-3):
        # every block passes here or the close refused above this loop.
        cited: set[str] = set()
        for block in blocks:
            name = _strip_wrap(block.fields["file"])
            number = int(_strip_wrap(block.fields["line"]))
            total = lines_of(name)
            if number > total:
                return _refuse(
                    session,
                    run,
                    "CITATION-INVALID",
                    f"F-{block.local_id}: {name}:{number} does not exist at the pin",
                )
            derived = place(name)
            cited.add(derived)
            expected = derived if derived in run.zones else "outside-pack"
            if _strip_wrap(block.fields["zone"]) != expected:
                return _refuse(
                    session,
                    run,
                    "FINDING-MALFORMED",
                    f"F-{block.local_id}: zone {block.fields['zone']!r}, but {name} belongs to {expected!r}",
                )
        if verdict is not None:
            kind, claimed = verdict
            by_severity = {severity: 0 for severity in _SEVERITIES}
            for block in blocks:
                by_severity[_strip_wrap(block.fields["severity"])] += 1
            if claimed["total"] != len(blocks):
                return _refuse(
                    session,
                    run,
                    "REPORT-INCONSISTENT",
                    f"the verdict line counts {claimed['total']} findings, {len(blocks)} blocks were parsed",
                )
            for severity in _SEVERITIES:
                if claimed[severity] != by_severity[severity]:
                    return _refuse(
                        session,
                        run,
                        "REPORT-INCONSISTENT",
                        f"the verdict line counts {claimed[severity]} {severity},"
                        f" {by_severity[severity]} blocks carry it",
                    )
            fully = all(
                zone in rows and rows[zone].status == "fully" for zone in run.zones
            )
            if (kind == "FULL") != fully:
                return _refuse(
                    session,
                    run,
                    "REPORT-INCONSISTENT",
                    f"{kind} COVERAGE disagrees with the last coverage row of every zone",
                )

        # Step 10b — the worktree's removability is probed BEFORE the
        # transaction (QW-1): the event's warnings carry the truth the
        # ledger records, not a state discovered after the write.
        worktree_occupied = (
            worktree.is_dir() and process_in(worktree) is not None
        )
        if worktree_occupied:
            warnings.append("WORKTREE-IN-USE")
        if ctx.backup_dir:
            backup_destination = Path(ctx.backup_dir) / session.state.name
            try:
                backup_destination.mkdir(parents=True, exist_ok=True)
                if not os.access(backup_destination, os.W_OK):
                    raise OSError(errno.EACCES, "not writable", str(backup_destination))
            except OSError as exc:
                warnings.append("BACKUP-STALE")
                print(f"warning: the ledger backup at {backup_destination} is stale: {exc}", file=sys.stderr, flush=True)

        # Step 11 — one transaction: the credits, the findings, the close.
        ids = _next_ids(ctx, len(blocks))
        finding_events = _finding_events(run, blocks, ids)
        harvested = _harvest_digests(staging)
        looks: list[str] = []
        # The harvest move happens BEFORE the transaction (the same pre-Tx
        # discipline as WORKTREE-IN-USE): the digests the transaction
        # records name the staged bytes, so the move must already have
        # succeeded — a failure is HARVEST-STAGED in the event + stderr,
        # and the staging survives (the finally keeps it while the warning
        # stands).
        try:
            _commit_harvest(session, run.id, staging)
            harvested_committed = True
        except OSError as exc:
            warnings.append("HARVEST-STAGED")
            print(
                f"warning: HARVEST-STAGED — probes of {run.id} remain staged at {staging} "
                f"(the harvest move failed: {exc}); the recorded digests name the staged bytes",
                file=sys.stderr,
                flush=True,
            )
        recorded_warnings = list(warnings)
        with session.ledger.transaction("tech-lead") as tx:
            # Under the lock: the uniform triple re-check (design D4-1)
            # plus run-open (D-1) — a concurrent close already wrote
            # run_closed; a concurrent diff moved the pin or rules under
            # the coverage evidence.
            live = tx.ctx.runs.get(run.id)
            if live is None or not live.is_open:
                raise Refused("RUN-NOT-OPEN", f"no open run {run.id!r}")
            if tx.ctx.pin != ctx.pin:
                raise Refused(
                    "PIN-MOVED",
                    f"the pin moved while the close was prepared ({ctx.pin[:12]} → {tx.ctx.pin[:12]})",
                )
            if tx.ctx.rules is None or ctx.rules is None or tx.ctx.rules.sha256 != ctx.rules.sha256:
                raise Refused("RULES-CHANGED", tx.ctx.rules_problem or "the rules file changed while the close was prepared")
            for zone in pack.zones:
                row = rows.get(zone.name)
                if row is None or row.status != "fully":
                    continue
                tx.append(
                    "look_credited",
                    {
                        "run": v("instrument", run.id),
                        "zone": v("instrument", zone.name),
                        "leg": v("instrument", run.leg),
                        "pass": v("instrument", run.pass_kind),
                        "commit": v("instrument", ctx.pin),
                        "files_hash": v("instrument", ctx.zones[zone.name].hash),
                        "files_total": v("instrument", len(zone.files)),
                        "files_read": v("reported", row.read),
                        "outcome": v("instrument", "findings" if zone.name in cited else "clean"),
                        "evidence_origin": v("instrument", "reported"),
                    },
                )
                looks.append(zone.name)
            _append_finding_events(tx, finding_events)
            rejected = len([zone for zone in run.zones if zone not in looks])
            tx.append(
                "run_closed",
                {
                    "run": v("instrument", run.id),
                    "result": v("instrument", "credited"),
                    "attestations": v("instrument", run.attestations),
                    "rows": v("instrument", {"accepted": len(looks), "rejected": rejected}),
                    "looks": v("instrument", looks),
                    "findings": v("instrument", ids),
                    "tree": v("instrument", "probes-only" if harvested else "clean"),
                    "probes_harvested": v("instrument", harvested),
                    "secrets": v("instrument", "clean" if clean else "hit"),
                    "shared_git": v("instrument", "clean"),
                "warnings": v("instrument", warnings),
            },
        )
        # SEC-W10-1: past this line the ledger holds the committed
        # probes_harvested record — the compensator must never move the
        # probes back, whatever the post-commit window raises.
        transaction_committed = True

        _refresh_backup(session, ctx)
        removed = _remove_worktree(session, worktree, warnings, warn_busy=not worktree_occupied)
    except LedgerError as exc:
        _return_harvest_to_staging()
        # QW-11 residue: the F-n ids were computed pre-lock — a benign
        # race translates to a retryable refusal, not raw SCHEMA.
        if exc.code == "SCHEMA" and "already in the ledger" in exc.detail:
            raise Refused(
                "ID-COLLISION",
                "another close recorded the same finding id first: re-run, the next ids are free",
            ) from None
        raise
    except BaseException:
        _return_harvest_to_staging()
        raise
    finally:
        # the staging survives when the move failed (HARVEST-STAGED): the
        # finally only cleans a staging that was neither committed nor kept
        if staging is not None and not harvested_committed and staging.exists() and "HARVEST-STAGED" not in warnings:
            shutil.rmtree(staging, ignore_errors=True)
    lines = [f"{assigned} <- {run.id} F-{block.local_id}" for block, assigned in zip(blocks, ids)]
    # S4-9: warnings the removal discovered AFTER run_closed was written are
    # stdout-only — tagged so nobody mistakes them for recorded evidence
    lines += [f"{w} (post-close, unrecorded)" for w in warnings if w not in recorded_warnings]
    lines += [f"credited {zone} ({counts.get(zone, 0)} files)" for zone in looks]
    for zone in run.zones:
        if zone in looks:
            continue
        row = rows.get(zone)
        if row is not None and row.status == "partly":
            lines.append(f"PARTIAL-READ {zone}: {row.read}/{row.total} files read — not credited")
        elif row is None:
            lines.append(f"open {zone}: no coverage row")
        else:
            lines.append(f"open {zone}: {row.status}")
    # Q9-2: the recorded warnings print here — a warning the removal
    # discovered after the write printed tagged above, never twice.
    lines += recorded_warnings
    lines.append(f"run {run.id} closed: credited; looks {len(looks)}; findings {len(ids)}")
    emit(
        session.json,
        {
            "run": run.id,
            "result": "credited",
            "looks": looks,
            "findings": [
                {"ledger": assigned, "local": block.local_id} for block, assigned in zip(blocks, ids)
            ],
            "probes_harvested": harvested,
            "worktree_removed": removed,
            "warnings": warnings,
        },
        *lines,
    )
    return 0


def _abort(session, ctx: Context, rules: Rules, run: RunView) -> int:  # noqa: ANN001
    """Steps 1–3 and 10 only: keep what parses and cites the pin."""
    run_dir = session.state / "runs" / run.id
    run_dir.mkdir(parents=True, exist_ok=True)
    worktree = Path(run.worktree)
    brief_mod.pack_view(rules, ctx, session.toplevel, run.pack, only=run.zones)
    if not worktree_registered(session.toplevel, worktree):
        return _refuse(
            session, run, "WORKTREE-DIR",
            f"{worktree} is not this repository's registered worktree: "
            "the aborted tree difference would read attacker-chosen content — re-open the run",
        )
    try:
        candidates, _foreign = _candidate_probes(session.toplevel, worktree, ctx.pin, run.id)
    except GitError as exc:
        return _refuse(session, run, exc.code, exc.detail)
    try:
        hits, _clean, staging = secret_check(rules, run_dir, candidates, ctx.scanner_config_sha256)
    except (Refused, CascadeError) as exc:
        return _refuse(session, run, exc.code, exc.detail)
    if hits:
        return _write_secret_hits(session, run, hits, staging)
    if staging is not None:
        shutil.rmtree(staging, ignore_errors=True)  # an abort commits no probe

    # The tree difference is saved for the fix round, before the worktree
    # state can change again: one text line per difference, `git` untouched.
    try:
        deltas = tree_delta(session.toplevel, worktree, ctx.pin)
    except GitError as exc:
        return _refuse(session, run, exc.code, exc.detail)
    header = f"# tree difference of run {run.id} against the pin {ctx.pin[:12]}"
    body = "\n".join(
        [header] + [f"{delta.status}{' ignored' if delta.ignored else ''} {delta.path}" for delta in deltas]
    )
    atomic_write(run_dir / "aborted.diff", (body + "\n").encode("utf-8"))

    # The checkout is removed right after the difference is saved (the
    # credit path removes it too — closing the credit/abort asymmetry, F7):
    # a process standing inside the worktree leaves it in place, and the
    # WORKTREE-IN-USE warning takes the same channel as everywhere else.
    warnings: list[str] = []
    removed = _remove_worktree(session, worktree, warnings)

    # Step 10, lenient: every block that parses and cites the pin is opened;
    # the rest is printed with its local id and never disappears.
    _, findings_text, _report = _read_texts(run_dir)
    blocks = parse_findings(findings_text, brief_mod.catalogue_ids(session.state))
    kept: list[Block] = []
    skipped: list[str] = []
    for block in blocks:
        if not block.clean:
            skipped.append(f"{block.problems[0]}")
            continue
        name = _strip_wrap(block.fields["file"])
        number = int(_strip_wrap(block.fields["line"]))
        try:
            blob = read_blob(session.toplevel, ctx.pin, name)
        except GitError:
            skipped.append(f"F-{block.local_id}: {name} does not exist at the pin")
            continue
        lines = blob.decode("utf-8", "replace").split("\n")
        lines_count = len(lines) - 1 if lines and lines[-1] == "" else len(lines)
        if number < 1 or number > lines_count:
            skipped.append(f"F-{block.local_id}: {name}:{number} is past the end of the file")
            continue
        kept.append(block)
    ids = _next_ids(ctx, len(kept))
    try:
        with session.ledger.transaction("tech-lead") as tx:
            # Under the lock: the uniform triple re-check + run-open (D4-1/D-1).
            live = tx.ctx.runs.get(run.id)
            if live is None or not live.is_open:
                raise Refused("RUN-NOT-OPEN", f"no open run {run.id!r}")
            if tx.ctx.pin != ctx.pin:
                raise Refused(
                    "PIN-MOVED",
                    f"the pin moved while the abort was prepared ({ctx.pin[:12]} → {tx.ctx.pin[:12]})",
                )
            if tx.ctx.rules is None or ctx.rules is None or tx.ctx.rules.sha256 != ctx.rules.sha256:
                raise Refused("RULES-CHANGED", tx.ctx.rules_problem or "the rules file changed while the abort was prepared")
            _append_finding_events(tx, _finding_events(run, kept, ids))
            tx.append(
                "run_closed",
                {
                    "run": v("instrument", run.id),
                    "result": v("instrument", "aborted"),
                    "attestations": v("instrument", run.attestations),
                    "rows": v("instrument", {}),
                    "looks": v("instrument", []),
                    "findings": v("instrument", ids),
                    "tree": v("instrument", "aborted"),
                    "probes_harvested": v("instrument", {}),
                    "secrets": v("instrument", "clean"),
                    "shared_git": v("instrument", "not-checked"),
                    "warnings": v("instrument", warnings),
                },
            )
    except LedgerError as exc:
        # QW-11 residue: the F-n ids were computed pre-lock — a benign
        # race translates to a retryable refusal, not raw SCHEMA.
        if exc.code == "SCHEMA" and "already in the ledger" in exc.detail:
            raise Refused(
                "ID-COLLISION",
                "another close recorded the same finding id first: re-run, the next ids are free",
            ) from None
        raise
    _refresh_backup(session, ctx)
    lines = [f"run {run.id} aborted: findings kept {len(kept)}, tree difference saved"]
    lines += [f"kept F-{block.local_id} as {assigned}" for block, assigned in zip(kept, ids)]
    lines += [f"dropped {text}" for text in skipped]
    lines += warnings
    emit(
        session.json,
        {
            "run": run.id,
            "result": "aborted",
            "kept": [{"ledger": a, "local": b.local_id} for b, a in zip(kept, ids)],
            "dropped": skipped,
            "worktree_removed": removed,
            "warnings": warnings,
        },
        *lines,
    )
    return 0

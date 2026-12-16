"""The coverage ledger of gcw-cascade — an append-only, hash-chained event log.

Design section 4.1. ``<state>/ledger.json`` is one JSON document:
``{"schema": ..., "tool": {...}, "events": [...]}``. It holds events only —
every counter is derived when ``status`` or ``verdict`` runs.

Origin pair.  Every field of an event's ``data`` is the pair
``{"origin": "instrument" | "reported", "value": ...}``; there is no bare
fact. ``instrument`` = computed by the tool process; ``reported`` = arrived
from outside. The pair each field must carry is fixed per event kind (the
worked example of section 4.1): a look's ``files_read`` can never be marked
``instrument``, and a finding's ``line`` can never be marked ``reported``.

Chain.  ``hash = "sha256:" + sha256(prev ‖ canonical_json({seq, kind, time,
actor, data}))``; the first event's ``prev`` is the hash of empty bytes. The
chain is verified whenever the ledger opens; a break is ``CHAIN-BROKEN`` and
nothing is written.

Lock and write.  Every read-modify-write cycle holds ``flock`` on
``<state>/lock`` (30 s, then ``LOCKED``). A write goes through a temporary
file, ``fsync`` and replace; the previous copy is kept as ``ledger.json.1``.
The directory is created 0700.

Identifiers.  A finding and a decision are never recorded twice under one
id: ``Tx.append`` refuses the second record (``SCHEMA``) from the ids the
document holds under the lock, and the whole transaction is then written
not at all.

Instrument checksum.  The digest of ``tool/**`` by the hub's formula
(``installer.index.tree_digest``, sha256-tree-v1) is recorded at
``ledger_init`` and compared whenever the ledger opens; a mismatch writes
``tool_mismatch`` and refuses (``TOOL-DIGEST-MISMATCH``).
"""

from __future__ import annotations

import errno
import fcntl
import hashlib
import json
import math
import os
import re
import sys
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from gcw_cascade import CascadeError, Refused, __version__
from gcw_cascade.rules import LEGS, Rules, load_rules

SCHEMA = "gcw-cascade-ledger/1"

ACTORS = ("tech-lead", "leg", "instrument")
ORIGINS = ("instrument", "reported")
PASSES = ("R", "P", "V")
SEVERITIES = ("P0", "P1", "P2", "P3")
AUTHORITIES = ("owner", "archcom", "tech-lead")

#: Credited clean looks a cell (zone x leg x pass kind) needs.
LOOKS_NEEDED = 3
#: Seconds a command waits for the lock of the state directory.
LOCK_WAIT_S = 30.0
DEFAULT_MAX_OPEN = 4
#: The state directory is never wider than this.
STATE_MODE = 0o700

GENESIS = "sha256:" + hashlib.sha256(b"").hexdigest()
#: The file-list hash of a zone without files: sha256 over no record.
EMPTY_ZONE_HASH = GENESIS

ENVELOPE = ("seq", "kind", "time", "actor", "data", "prev", "hash")
# ASCII-only digits (CASC-13-2, CWE-20 hardening): ``\d`` also matches the
# Unicode Nd digits (a full-width ``２``), so a crafted ledger could carry a
# time or a date the checks accept while the consumers (``strptime``, the
# renderers) read ASCII only. The classes name exactly ``0-9``.
_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_OID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

# Kinds only the Tech Lead's word can produce: a leg never closes or disputes
# a finding, whatever transaction it runs in.
_TECH_LEAD_ONLY = frozenset({"decision_recorded", "decision_disputed", "decision_settled"})

# Kinds whose record carries an id of its own: a second record under a used
# id is refused by Tx.append, whatever computed it.
_IDENTIFIED = ("finding_opened", "decision_recorded", "run_opened", "exported")
#: The data key each identified kind is unique by (design F-3: a run and an
#: export are never recorded twice under one id either).
_IDENT_KEY = {"finding_opened": "id", "decision_recorded": "id", "run_opened": "run", "exported": "id"}


class LedgerError(CascadeError):
    """The ledger refuses: ``code`` is one of the codes below.

    CHAIN-BROKEN | SCHEMA | TOOL-DIGEST-MISMATCH | LOCKED, plus NO-LEDGER
    (no ledger in the state directory — run init) and LEDGER-EXISTS (init
    over an existing ledger).
    """


#: The run id a ledger may name (SEC-11-1): alphanumeric first, then
#: alphanumerics, dots, underscores and dashes. No slash and no leading
#: dot: a run id is always exactly one path segment of the paths it names
#: — ``wt/cas-<run-id>``, ``runs/<run-id>``, ``briefs/<run-id>.md`` — and
#: never a step out of them.
_RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
#: The path a run's brief may name (CASC-13-3): ``briefs/<run id>.md`` — the
#: segment carries the _RUN_ID charset, so it can never be ``.`` or ``..``
#: and never holds a second segment. A run id may hold dots, so a ``..``
#: inside one segment (``w1..r2.md``) is a plain file name, not a step up.
_BRIEF_PATH = re.compile(rf"briefs/{_RUN_ID.pattern}\.md")


def run_id_check(run_id: str) -> None:
    """``Refused('RUN-ID-INVALID')`` unless ``run_id`` is one path segment.

    The run id is read from the LEDGER, and the ledger is cross-boundary
    data: an export is restored into another state, so every string a
    schema-valid event carries may arrive here. Each handler that consumes
    a run id — ``open --resume``, ``close``/``close --abort``, ``attest``
    — calls this at the consumption boundary, before the id reaches a
    path, a worktree name or a directory the command creates or removes.
    """
    if not _RUN_ID.fullmatch(run_id):
        raise Refused(
            "RUN-ID-INVALID",
            f"run id {run_id!r} is not a run id a ledger may name "
            "(alphanumeric first, then letters, digits, dots, underscores, dashes)",
        )


# --- the origin pair ---


def _native(value: Any, where: str = "value") -> Any:
    """A JSON-native copy of ``value``: what the chain hashes is what loads."""
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise TypeError(f"{where}: a float must be finite")
        return value
    if isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise TypeError(f"{where}: text is not valid UTF-8") from None
        return value
    if isinstance(value, (list, tuple)):
        return [_native(item, f"{where}[{index}]") for index, item in enumerate(value)]
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"{where}: object keys must be strings")
            out[key] = _native(item, f"{where}.{key}")
        return out
    raise TypeError(f"{where}: {type(value).__name__} is not JSON data")


def v(origin: str, value: Any) -> dict[str, Any]:
    """The only way a value enters ``data``: the origin pair."""
    if origin not in ORIGINS:
        raise LedgerError(
            "SCHEMA", f"origin must be one of {', '.join(ORIGINS)}, got {origin!r}"
        )
    try:
        return {"origin": origin, "value": _native(value)}
    except TypeError as exc:
        raise LedgerError("SCHEMA", str(exc)) from None


def canonical_json(value: Any) -> bytes:
    """Sorted keys, no whitespace, UTF-8 — the form the chain hashes."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


# --- digests: the formula lives in the leaf module (design F-6); the
# ledger re-exports the names its callers have always read from here.
from gcw_cascade.primitives import digest_file, digest_tree  # noqa: E402




@dataclass(frozen=True)
class ToolIdentity:
    """The instrument as it runs: where, which version, the digest of ``tool/**``."""

    path: str
    version: str
    digest: str


def tool_identity(entry: Path) -> ToolIdentity:
    """Identify the instrument whose entry is ``<tool>/gcw_cascade.py``.

    Every regular, non-symlink file under ``tool/`` enters the digest — the
    same set the hub's carrier reader takes — so a stray bytecode file
    changes the identity and the ledger refuses to open.
    """
    entry = Path(entry).resolve()
    root = entry.parent
    files: dict[str, bytes] = {}
    for item in sorted(root.rglob("*")):
        if item.is_file() and not item.is_symlink():
            files[item.relative_to(root).as_posix()] = item.read_bytes()
    if entry.name not in files:
        raise LedgerError("SCHEMA", f"{entry} is not a file of its own tool directory")
    return ToolIdentity(str(entry), __version__, digest_tree(files))


# --- derived views: computed from the events, never stored ---


@dataclass(frozen=True)
class DeferView:
    """A live ``defer`` of a zone."""

    reason: str
    until: str  # YYYY-MM-DD
    who: str


@dataclass(frozen=True)
class ZoneView:
    """A zone of the current table."""

    name: str
    hash: str  # file-list hash at the pin
    empty: bool  # no files at the pin
    non_empty_at_init: bool
    emptied_reason: str  # recorded when the zone emptied; "" when none was
    voided_seq: int  # looks credited at seq <= voided_seq do not count
    changed: bool  # changed by the latest pin move
    opened_test: bool  # opened as the test zone of an edited package
    defer: DeferView | None  # a live defer


@dataclass(frozen=True)
class RunView:
    """A run: opened by ``open``, closed by ``close`` or still open."""

    id: str
    wave: int
    pass_kind: str
    leg: str
    pack: str
    zones: tuple[str, ...]
    commit: str
    worktree: str
    model: str
    is_open: bool
    result: str  # "credited" | "aborted" | "" while open
    opened_seq: int  # the latest opening (a resume opens again)
    closed_seq: int
    attestations: int  # records written since the latest opening
    head_mismatches: int  # of those, the ones recorded with head_match=false
    refusals: tuple[str, ...]  # codes of run_refused, in order


@dataclass(frozen=True)
class LookView:
    """One ``look_credited``."""

    run: str
    zone: str
    leg: str
    pass_kind: str
    commit: str
    files_hash: str
    files_total: int
    files_read: int
    outcome: str  # "clean" | "findings"
    evidence_origin: str  # "instrument" | "reported"
    seq: int


@dataclass(frozen=True)
class DecisionView:
    """A closure of a finding and its state."""

    id: str
    finding: str
    outcome: str  # "refuted" | "risk_accepted" | "fixed"
    severity: str
    authority: str  # "" for a fix: the Tech Lead records it, no authority accepts it
    evidence: str
    by: str
    state: str  # "closed" | "disputed" | "reverted"
    disputes: int  # disputes ever raised
    settled: str  # "" | "upheld" | "reverted" — the latest settlement
    commit: str = ""  # the fix commit of a "fixed" closure
    dispute_by: str = ""  # who raised the latest dispute, and why
    dispute_reason: str = ""
    settled_by: str = ""  # who settled it, and by what reference
    settled_reference: str = ""


@dataclass(frozen=True)
class FindingView:
    """One ``finding_opened``; ``closure`` is its live closure, if any."""

    id: str
    run: str
    zone: str
    leg: str
    pass_kind: str
    severity: str
    file: str
    line: int
    title: str
    finding_class: str
    closure: DecisionView | None

    @property
    def is_open(self) -> bool:
        return self.closure is None


@dataclass(frozen=True)
class ProbeView:
    """One ``probe_result``."""

    wave: int
    analyzer: str
    version: str
    commit: str
    green: bool
    seq: int


@dataclass(frozen=True)
class Context:
    """Derived, never stored: what the events of the ledger mean right now."""

    pin: str
    wave: int
    rules_sha256: str
    zones: dict[str, ZoneView]
    runs: dict[str, RunView]
    looks: tuple[LookView, ...]
    findings: dict[str, FindingView]
    decisions: tuple[DecisionView, ...]

    # --- additive: what the board, the verdict and the run handlers read ---
    last_seq: int = 0
    rules: Rules | None = None  # the rules file of the state directory
    rules_problem: str = ""  # "" when `rules` is loaded; else why it is not
    rules_origin: str = ""
    max_open: int = DEFAULT_MAX_OPEN
    analyzers: tuple[str, ...] = ()
    consent: str = ""  # the owner's word, from the first run_opened
    backup_dir: str = ""
    scanner_config_sha256: str = ""
    tool: ToolIdentity | None = None
    gone: dict[str, str] = field(default_factory=dict)  # emptied zone -> reason ("" = none)
    probes: tuple[ProbeView, ...] = ()
    init_non_empty: frozenset[str] = frozenset()  # the zones that held a file at ledger_init
    opened: dict[str, dict[str, Any]] = field(default_factory=dict)  # raw data of the latest run_opened per run
    left: frozenset[str] = frozenset()  # zones the rules no longer produce (pin_moved.removed)
    fix_landings: tuple[int, ...] = ()  # seqs of pin moves that changed zones: the convergence counter resets there
    exported: tuple[str, ...] = ()  # the export ids the ledger recorded (E-n), in event order

    def __post_init__(self) -> None:
        counted: dict[str, list[LookView]] = {}
        for look in self.looks:
            zone = self.zones.get(look.zone)
            run = self.runs.get(look.run)
            if zone is None or run is None or run.result != "credited":
                continue
            if look.outcome != "clean" or look.seq <= zone.voided_seq or zone.defer is not None:
                continue
            if look.files_hash != zone.hash:
                continue
            counted.setdefault(look.zone, []).append(look)
        object.__setattr__(self, "_counted", counted)

    def valid_looks(self, zone: str) -> tuple[LookView, ...]:
        """The credited clean looks of ``zone`` that count at the pin.

        Counted: written by a credited run, after the latest event that
        voided the zone (a change, an opened test zone, a reopen), with a
        file-list hash equal to the zone's hash at the pin — and while the
        zone is not deferred: a deferred zone counts as uncovered (contract
        3.2). One rule, here, for the coverage, the figures and the verdict.
        """
        return tuple(self._counted.get(zone, ()))  # type: ignore[attr-defined]

    def coverage(self, zone: str) -> dict[tuple[str, str], int]:
        """Credited clean looks from distinct runs, per ``(leg, pass kind)``."""
        runs: dict[tuple[str, str], set[str]] = {}
        for look in self.valid_looks(zone):
            runs.setdefault((look.leg, look.pass_kind), set()).add(look.run)
        return {(leg, kind): len(runs.get((leg, kind), ())) for leg in LEGS for kind in PASSES}

    def figure(self, pass_kind: str) -> tuple[int, int]:
        """Credited clean looks of one pass kind: ``(instrument, reported)``."""
        counted = {"instrument": 0, "reported": 0}
        for zone in self.zones:
            for look in self.valid_looks(zone):
                if look.pass_kind == pass_kind:
                    counted[look.evidence_origin] += 1
        return counted["instrument"], counted["reported"]

    def open_runs(self) -> tuple[RunView, ...]:
        return tuple(run for run in self.runs.values() if run.is_open)

    def open_findings(self) -> tuple[FindingView, ...]:
        return tuple(finding for finding in self.findings.values() if finding.is_open)

    def live_disputes(self) -> tuple[DecisionView, ...]:
        return tuple(item for item in self.decisions if item.state == "disputed")

    def closures(self) -> tuple[DecisionView, ...]:
        """Every closure that stands: closed, or closed and disputed."""
        return tuple(item for item in self.decisions if item.state != "reverted")

    @property
    def next_finding_id(self) -> str:
        """The next finding id; an id is never reused."""
        used = [int(name[2:]) for name in self.findings if name.startswith("F-") and name[2:].isdigit()]
        return f"F-{max(used, default=0) + 1}"

    @property
    def next_decision_id(self) -> str:
        used = [int(item.id[2:]) for item in self.decisions if item.id[2:].isdigit()]
        return f"D-{max(used, default=0) + 1}"


# --- event kinds: fields, origins and value checks ---


def _fail(where: str, message: str) -> None:
    raise LedgerError("SCHEMA", f"{where}: {message}")


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _str(value: Any, where: str) -> None:
    if not isinstance(value, str) or not value.strip():
        _fail(where, "must be a non-empty string")


def _text(value: Any, where: str) -> None:
    if not isinstance(value, str):
        _fail(where, "must be a string")


def _int(value: Any, where: str) -> None:
    if not _is_int(value) or value < 0:
        _fail(where, "must be an integer >= 0")


def _signed(value: Any, where: str) -> None:
    """A signed integer (Q10-1): POSIX exit codes are not unsigned — an
    analyzer killed by a signal reports a negative code, and the record of
    a refused probe (the analyzer never started) writes ``-1``. Backward
    compatible: everything the unsigned check accepted still passes."""
    if not _is_int(value):
        _fail(where, "must be an integer")


def _positive(value: Any, where: str) -> None:
    if not _is_int(value) or value < 1:
        _fail(where, "must be an integer >= 1")


def _bool(value: Any, where: str) -> None:
    if not isinstance(value, bool):
        _fail(where, "must be true or false")


def _oid(value: Any, where: str) -> None:
    _str(value, where)
    if not _OID.fullmatch(value):
        _fail(where, "must be a full commit id")


def _digest(value: Any, where: str) -> None:
    _str(value, where)
    if not _DIGEST.fullmatch(value):
        _fail(where, "must be sha256:<64 hex digits>")


def _digest_or_empty(value: Any, where: str) -> None:
    if value != "":
        _digest(value, where)


def _date(value: Any, where: str) -> None:
    _str(value, where)
    if not _DATE.fullmatch(value):
        _fail(where, "must be a date YYYY-MM-DD")
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        _fail(where, "is not a calendar date")


def _one(*values: str) -> Callable[[Any, str], None]:
    def check(value: Any, where: str) -> None:
        if not isinstance(value, str) or value not in values:
            _fail(where, f"must be one of {', '.join(values)}")

    return check


def _pair(value: Any, where: str, origin: str | None = None) -> None:
    if not isinstance(value, dict) or set(value) != {"origin", "value"}:
        _fail(where, "must be the pair {origin, value}")
    if value["origin"] not in ORIGINS:
        _fail(where, f"origin must be one of {', '.join(ORIGINS)}")
    if origin is not None and value["origin"] != origin:
        _fail(where, f"is marked {value['origin']}, expected {origin}")


def _strs(value: Any, where: str) -> None:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item for item in value):
        _fail(where, "must be a list of strings")
    if len(set(value)) != len(value):
        _fail(where, "repeats a value")


def _digests(value: Any, where: str) -> None:
    if not isinstance(value, dict) or any(not isinstance(key, str) or not key for key in value):
        _fail(where, "must be an object keyed by name")
    for name, item in value.items():
        _digest(item, f"{where}.{name}")


def _inlined(value: Any, where: str) -> None:
    """The digest set of the references a brief inlined (Q-5), bounded.

    The keys name files the render read: relative POSIX paths the commands
    resolve against the skill directory (``close`` re-hashes every one).
    The ledger is cross-boundary data (SEC-11-1), so an absolute key, and
    any ``..`` beyond the ONE sanctioned leading step, refuse here
    (SCHEMA because the shape of the record itself is wrong): a key may
    carry exactly one leading ``..`` segment with at least one segment
    further, and its resolution must land inside the skills root — the
    ``../stack-profile/<lang>.md`` keys of a profile supplied by the
    sibling ``skills/`` directory (Q4-1) are the shape this exists for,
    but the step itself is not a stack-profile monopoly. R15-7: the
    one-leading-step shape rule is what confines the resolution — the
    re-hash where the key is used (CASC-13-3's bounded read) checks
    existence and digest, not containment. A mid-path ``.`` segment
    never reaches the parts check: PurePosixPath normalizes it away."""
    _digests(value, where)
    for name in value:
        parts = PurePosixPath(name).parts
        if (
            PurePosixPath(name).is_absolute()
            or not parts
            or ".." in parts[1:]
            or (parts[0] == ".." and len(parts) < 2)
        ):
            _fail(f"{where}.{name}", "must be a relative path inside the skills root")


def _tool(value: Any, where: str) -> None:
    if (
        not isinstance(value, dict)
        or set(value) != {"path", "version", "digest"}
        or not all(isinstance(item, str) for item in value.values())
        or not _DIGEST.fullmatch(value["digest"])
    ):
        _fail(where, "must be {path, version, digest}")


def _brief(value: Any, where: str) -> None:
    if (
        not isinstance(value, dict)
        or set(value) != {"path", "sha256"}
        or not isinstance(value["path"], str)
        or not value["path"]
    ):
        _fail(where, "must be {path, sha256}")
    # The brief path is always one segment under briefs/ (CASC-13-3, the
    # _RUN_ID discipline): the path arrives from the ledger — cross-boundary
    # data — and a second segment, a leading dot or a ``..``-segment must
    # never reach the brief file the commands read and restore.
    if not _BRIEF_PATH.fullmatch(value["path"]):
        _fail(f"{where}.path", "must be briefs/<run id>.md")
    _digest(value["sha256"], f"{where}.sha256")


def _emptied(value: Any, where: str) -> None:
    if not isinstance(value, list):
        _fail(where, "must be a list")
    seen: set[str] = set()
    for index, item in enumerate(value):
        spot = f"{where}[{index}]"
        if not isinstance(item, dict) or set(item) != {"zone", "reason"}:
            _fail(spot, "must be {zone, reason}")
        _str(item["zone"], f"{spot}.zone")
        _pair(item["reason"], f"{spot}.reason", "reported")
        _str(item["reason"]["value"], f"{spot}.reason.value")
        if item["zone"] in seen:
            _fail(spot, "repeats a zone")
        seen.add(item["zone"])


def _checks(value: Any, where: str) -> None:
    if not isinstance(value, list):
        _fail(where, "must be a list")
    for index, item in enumerate(value):
        spot = f"{where}[{index}]"
        if not isinstance(item, dict) or set(item) - {"detail"} != {"code"}:
            _fail(spot, "must be {code[, detail]}")
        _str(item["code"], f"{spot}.code")
        if "detail" in item:
            _text(item["detail"], f"{spot}.detail")


def _rows(value: Any, where: str) -> None:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        _fail(where, "must be an object")
    for name, item in value.items():
        _int(item, f"{where}.{name}")


_I, _R = "instrument", "reported"
Check = Callable[[Any, str], None]

#: kind -> field -> (origin it must carry, None = any; value check, None = none)
_KINDS: dict[str, dict[str, tuple[str | None, Check | None]]] = {
    "ledger_init": {
        "schema": (_I, _one(SCHEMA)),
        "pin": (_I, _oid),
        "rules_sha256": (_I, _digest),
        "rules_origin": (_I, _one("tl", "repo")),
        "zones": (_I, _digests),
        "zones_non_empty_at_init": (_I, _strs),
        "tool": (_I, _tool),
        "analyzers": (_I, _strs),
        "scanner_config_sha256": (_I, _digest_or_empty),
        "max_open": (_I, _positive),
        "backup_dir": (_I, _text),
    },
    "pin_moved": {
        "from": (_I, _oid),
        "to": (_I, _oid),
        "changed": (_I, _digests),
        "opened_test_zones": (_I, _strs),
        "emptied": (_I, _emptied),
        "rules_sha256": (_I, _digest),
        "removed": (_I, _strs),
    },
    "zone_deferred": {
        "zone": (_I, _str),
        "reason": (_R, _str),
        "until": (_R, _date),
        "who": (_R, _str),
    },
    "zone_undeferred": {"zone": (_I, _str), "reason": (_R, _str)},
    "zone_reopened": {"zone": (_I, _str), "reason": (_R, _str), "from_finding": (_I, _str)},
    "run_opened": {
        "run": (_I, _str),
        "resumes": (_I, _text),
        "wave": (_R, _int),
        "pass": (_R, _one(*PASSES)),
        "leg": (_R, _one(*LEGS)),
        "pack": (_R, _str),
        "zones": (_I, _strs),
        "commit": (_I, _oid),
        "worktree": (_I, _str),
        "brief": (_I, _brief),
        "inlined": (_I, _inlined),
        "catalogue_sha256": (_I, _digest),
        "model": (_R, _str),
        "consent": (_R, _text),
        "shared_git": (_I, _digests),
    },
    "attestation": {
        "run": (_I, _str),
        "ordinal": (_I, _positive),
        "head": (_I, _oid),
        "head_match": (_I, _bool),
        "file": (_I, _str),
        "line": (_I, _positive),
        "line_sha256": (_I, _digest),
        "worktree_match": (_I, _bool),
        "pid": (_I, _positive),
        "ppid": (_I, _positive),
    },
    "run_refused": {"run": (_I, _str), "checks": (_I, _checks)},
    "run_closed": {
        "run": (_I, _str),
        "result": (_I, _one("credited", "aborted")),
        "attestations": (_I, _int),
        "rows": (_I, _rows),
        "looks": (_I, _strs),
        "findings": (_I, _strs),
        "tree": (_I, _str),
        "probes_harvested": (_I, _digests),
        "secrets": (_I, _str),
        "shared_git": (_I, _str),
        "warnings": (_I, _strs),
    },
    "look_credited": {
        "run": (_I, _str),
        "zone": (_I, _str),
        "leg": (_I, _one(*LEGS)),
        "pass": (_I, _one(*PASSES)),
        "commit": (_I, _oid),
        "files_hash": (_I, _digest),
        "files_total": (_I, _int),
        "files_read": (_R, _int),
        "outcome": (_I, _one("clean", "findings")),
        "evidence_origin": (_I, _one(*ORIGINS)),
    },
    "finding_opened": {
        "id": (_I, _str),
        "run": (_I, _str),
        "zone": (_I, _str),
        "leg": (_I, _one(*LEGS)),
        "pass": (_I, _one(*PASSES)),
        "severity": (_R, _one(*SEVERITIES)),
        "file": (_I, _str),
        "line": (_I, _positive),
        "title": (_R, _str),
        "class": (_R, _text),
        "same_pattern_elsewhere": (_R, _str),
        "proof": (_R, _str),
        "confidence": (_R, _str),
    },
    # Three closures. `fixed` (added by the Tech Lead, 2026-11-24): the finding was
    # true and is fixed; `commit` is the fix, verified to be in the pin's history.
    # `authority` stands only on the other two.
    "decision_recorded": {
        "id": (_I, _str),
        "finding": (_I, _str),
        "outcome": (_R, _one("refuted", "risk_accepted", "fixed")),
        "severity": (_I, _one(*SEVERITIES)),
        "authority": (_R, _one(*AUTHORITIES)),
        "evidence": (_R, _str),
        "by": (_R, _str),
        "commit": (_I, _oid),
    },
    "decision_disputed": {
        "decision": (_I, _str),
        "by": (_R, _str),
        "reason": (_R, _str),
        "evidence": (_R, _str),
    },
    "decision_settled": {
        "decision": (_I, _str),
        "outcome": (_R, _one("upheld", "reverted")),
        "by": (_R, _str),
        "reference": (_R, _str),
    },
    # Step 1 reports every probe (contract 3.2); step 2 computes it: any origin.
    "probe_result": {
        "wave": (None, _int),
        "analyzer": (None, _str),
        "version": (None, _str),
        "commit": (None, _oid),
        "exit_code": (None, _signed),  # Q10-1: signed — a refused probe records -1
        "stats": (None, None),
        "report_sha256": (None, _digest),
        "green": (None, _bool),
    },
    "secret_hit": {
        "source": (_I, _str),
        "run": (_I, _text),
        "file": (_I, _str),
        "line": (_I, _positive),
        "rule": (_I, _str),
    },
    "exported": {"id": (_I, _str), "dest": (_I, _str), "files": (_I, _digests), "secrets": (_I, _str)},
    "ledger_restored": {
        "from_export": (_I, _str),
        "chain_valid": (_I, _bool),
        "tool_digest_valid": (_I, _bool),
        "last_seq": (_I, _int),
    },
    "tool_mismatch": {
        "command": (_I, _str),
        "expected": (_I, _digest),
        "actual": (_I, _digest),
    },
}

#: Fields a kind may lack. Anything else must be present; nothing else may be.
_OPTIONAL: dict[str, tuple[str, ...]] = {
    "ledger_init": ("backup_dir",),
    "pin_moved": ("removed",),
    "run_opened": ("resumes",),
    "zone_reopened": ("from_finding",),
    "decision_recorded": ("commit", "authority"),
    "decision_disputed": ("evidence",),
    "secret_hit": ("run",),
}


def _closure_shape(kind: str, data: dict[str, dict[str, Any]], where: str) -> None:
    """A closure carries what its outcome needs, and nothing it does not."""
    outcome = data["outcome"]["value"]
    if outcome == "fixed":
        if "commit" not in data:
            _fail(where, "a fixed closure names the commit of the fix")
        if "authority" in data:
            _fail(where, "a fixed closure carries no authority: the Tech Lead records the fix")
    elif "authority" not in data:
        _fail(where, f"a {outcome} closure names the authority that stands behind it")


def validate_data(kind: str, data: Any, where: str) -> dict[str, dict[str, Any]]:
    """Check one event's ``data`` against its kind; return it in JSON-native form.

    Refuses: an unknown kind or field, a missing field, anything that is not
    an origin pair, a pair whose origin the kind does not allow for that
    field, and a value that fails its check.
    """
    spec = _KINDS.get(kind)
    if spec is None:
        _fail(where, f"unknown event kind {kind!r}")
    if not isinstance(data, dict) or not data:
        _fail(where, f"data of {kind} must be a non-empty object of origin pairs")
    out: dict[str, dict[str, Any]] = {}
    for key, pair in data.items():
        if key not in spec:
            _fail(where, f"{kind} has no field {key!r}")
        origin, check = spec[key]
        _pair(pair, f"{where} {kind}.{key}", origin)
        try:
            value = _native(pair["value"], f"{where} {kind}.{key}")
        except TypeError as exc:
            raise LedgerError("SCHEMA", str(exc)) from None
        if check is not None:
            check(value, f"{where} {kind}.{key}")
        out[key] = {"origin": pair["origin"], "value": value}
    missing = [key for key in spec if key not in data and key not in _OPTIONAL.get(kind, ())]
    if missing:
        _fail(where, f"{kind} lacks {', '.join(missing)}")
    if kind == "decision_recorded":
        _closure_shape(kind, out, where)
    return out


# --- the chain ---


def event_hash(prev: str, seq: int, kind: str, time: str, actor: str, data: Any) -> str:
    """``sha256(prev ‖ canonical_json({seq, kind, time, actor, data}))``."""
    body = canonical_json({"seq": seq, "kind": kind, "time": time, "actor": actor, "data": data})
    return "sha256:" + hashlib.sha256(prev.encode("utf-8") + body).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _make_event(
    events: Sequence[dict[str, Any]], kind: str, actor: str, data: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    seq = len(events) + 1
    prev = events[-1]["hash"] if events else GENESIS
    stamp = _now()
    event: dict[str, Any] = {
        "seq": seq,
        "kind": kind,
        "time": stamp,
        "actor": actor,
        "data": data,
        "prev": prev,
    }
    event["hash"] = event_hash(prev, seq, kind, stamp, actor, data)
    return event


def verify_document(document: Any) -> list[dict[str, Any]]:
    """Validate the envelope and every event; verify the chain end to end.

    Raises SCHEMA for a malformed document or event and CHAIN-BROKEN when an
    event's ``prev`` or ``hash`` is not what the previous event implies.
    """
    if not isinstance(document, dict) or set(document) != {"schema", "tool", "events"}:
        raise LedgerError("SCHEMA", "the ledger must hold exactly schema, tool and events")
    if document["schema"] != SCHEMA:
        raise LedgerError("SCHEMA", f"schema is {document['schema']!r}, expected {SCHEMA!r}")
    _tool(document["tool"], "document.tool")
    events = document["events"]
    if not isinstance(events, list):
        raise LedgerError("SCHEMA", "events must be a list")
    prev = GENESIS
    for index, event in enumerate(events, start=1):
        where = f"event {index}"
        if not isinstance(event, dict) or set(event) != set(ENVELOPE):
            raise LedgerError("SCHEMA", f"{where}: must hold exactly {', '.join(ENVELOPE)}")
        if not _is_int(event["seq"]) or event["seq"] != index:
            raise LedgerError("SCHEMA", f"{where}: seq must be {index}")
        if not isinstance(event["time"], str) or not _TIME.fullmatch(event["time"]):
            raise LedgerError("SCHEMA", f"{where}: time must be RFC 3339 UTC (YYYY-MM-DDTHH:MM:SSZ)")
        if event["actor"] not in ACTORS:
            raise LedgerError("SCHEMA", f"{where}: actor must be one of {', '.join(ACTORS)}")
        if not isinstance(event["kind"], str):
            raise LedgerError("SCHEMA", f"{where}: kind must be a string")
        if event["kind"] in _TECH_LEAD_ONLY and event["actor"] != "tech-lead":
            raise LedgerError(
                "SCHEMA", f"{where}: {event['kind']} can only be written on the Tech Lead's word"
            )
        validate_data(event["kind"], event["data"], where)
        if event["prev"] != prev:
            raise LedgerError(
                "CHAIN-BROKEN",
                f"{where}: prev is not the hash of the event before it"
                if index > 1
                else f"{where}: prev is not the hash of empty bytes",
            )
        expected = event_hash(prev, index, event["kind"], event["time"], event["actor"], event["data"])
        if event["hash"] != expected:
            raise LedgerError("CHAIN-BROKEN", f"{where}: hash does not match its content")
        prev = expected
    return events


# --- derivation ---


def _check_envelope(document: dict[str, Any]) -> None:
    """The envelope is not chained: it must agree with the chained ``ledger_init``."""
    init = next((event for event in document["events"] if event["kind"] == "ledger_init"), None)
    if init is not None and init["data"]["tool"]["value"] != document["tool"]:
        raise LedgerError(
            "SCHEMA",
            "the tool identity of the document differs from the one recorded at ledger_init",
        )


@dataclass
class _Run:
    """A run while the events are folded; ``RunView`` is its frozen form."""

    id: str
    wave: int
    pass_kind: str
    leg: str
    pack: str
    zones: tuple[str, ...]
    commit: str
    worktree: str
    model: str
    is_open: bool = False
    result: str = ""
    opened_seq: int = 0
    closed_seq: int = 0
    attestations: int = 0
    head_mismatches: int = 0  # attestations since the latest opening with head_match=false
    refusals: list[str] = field(default_factory=list)


def _derive(events: Sequence[dict[str, Any]], state: Path) -> Context:
    """Fold the events into the state they mean now."""
    pin = ""
    wave = 0
    rules_sha256 = ""
    rules_origin = ""
    max_open = DEFAULT_MAX_OPEN
    analyzers: tuple[str, ...] = ()
    consent = ""
    backup_dir = ""
    scanner_config = ""
    tool: ToolIdentity | None = None

    table: dict[str, str] = {}
    non_empty_at_init: set[str] = set()
    gone: dict[str, str] = {}
    voided: dict[str, int] = {}
    changed_now: set[str] = set()
    opened_now: set[str] = set()
    left: set[str] = set()
    defers: dict[str, DeferView] = {}
    fix_landings: list[int] = []

    runs: dict[str, _Run] = {}
    opened_data: dict[str, dict[str, Any]] = {}
    looks: list[LookView] = []
    findings: dict[str, FindingView] = {}
    decisions: dict[str, DecisionView] = {}
    decision_order: list[str] = []
    probes: list[ProbeView] = []
    exported: list[str] = []

    for event in events:
        kind = event["kind"]
        seq = event["seq"]
        data = {key: pair["value"] for key, pair in event["data"].items()}
        if kind == "ledger_init":
            pin = data["pin"]
            rules_sha256 = data["rules_sha256"]
            rules_origin = data["rules_origin"]
            max_open = data["max_open"]
            analyzers = tuple(data["analyzers"])
            backup_dir = data.get("backup_dir", "")
            scanner_config = data["scanner_config_sha256"]
            table = dict(data["zones"])
            non_empty_at_init = set(data["zones_non_empty_at_init"])
            recorded = data["tool"]
            tool = ToolIdentity(recorded["path"], recorded["version"], recorded["digest"])
        elif kind == "pin_moved":
            pin = data["to"]
            rules_sha256 = data["rules_sha256"]
            reasons = {item["zone"]: item["reason"]["value"] for item in data["emptied"]}
            before = table
            after = dict(table)
            # `removed`: a zone of the old table that is absent from the new
            # one and did not empty at this move — it was empty already, or
            # the rules no longer produce it. It left by declaration or held
            # nothing; it is not a zone emptied without a reason.
            removed = set(data.get("removed", ()))
            left |= removed
            for name in removed:
                after.pop(name, None)
            for name in reasons:
                after.pop(name, None)
            after.update(data["changed"])
            for name, digest in before.items():
                now = after.get(name)
                if name not in removed and digest != EMPTY_ZONE_HASH and (now is None or now == EMPTY_ZONE_HASH):
                    gone[name] = reasons.get(name, "")
            table = after
            changed_now = set(data["changed"])
            opened_now = set(data["opened_test_zones"])
            for name in list(data["changed"]) + list(data["opened_test_zones"]):
                voided[name] = seq
            if data["changed"]:
                fix_landings.append(seq)  # fixes landed: the wave-convergence counter resets here
        elif kind == "zone_reopened":
            zone = data["zone"]
            voided[zone] = max(voided.get(zone, 0), seq)
        elif kind == "zone_deferred":
            defers[data["zone"]] = DeferView(data["reason"], data["until"], data["who"])
        elif kind == "zone_undeferred":
            defers.pop(data["zone"], None)
        elif kind == "exported":
            exported.append(data["id"])
        elif kind == "run_opened":
            run_id = data["run"]
            opened_data[run_id] = data
            consent = consent or data["consent"]
            resumed = runs.get(run_id)
            if resumed is None:
                resumed = _Run(
                    run_id,
                    data["wave"],
                    data["pass"],
                    data["leg"],
                    data["pack"],
                    tuple(data["zones"]),
                    data["commit"],
                    data["worktree"],
                    data["model"],
                )
                runs[run_id] = resumed
            else:  # a resumed run opens again with the fields of this opening
                resumed.wave = data["wave"]
                resumed.pass_kind = data["pass"]
                resumed.leg = data["leg"]
                resumed.pack = data["pack"]
                resumed.zones = tuple(data["zones"])
                resumed.commit = data["commit"]
                resumed.worktree = data["worktree"]
                resumed.model = data["model"]
                resumed.result = ""
                resumed.closed_seq = 0
                resumed.attestations = 0
                resumed.head_mismatches = 0
            resumed.is_open = True
            resumed.opened_seq = seq
            wave = max(wave, data["wave"])
        elif kind == "attestation":
            run = runs.get(data["run"])
            if run is not None:
                run.attestations += 1
                if data["head_match"] is False:
                    run.head_mismatches += 1
        elif kind == "run_refused":
            run = runs.get(data["run"])
            if run is not None:
                run.refusals.extend(check["code"] for check in data["checks"])
        elif kind == "run_closed":
            run = runs.get(data["run"])
            if run is not None:
                run.is_open = False
                run.result = data["result"]
                run.closed_seq = seq
        elif kind == "look_credited":
            looks.append(
                LookView(
                    data["run"],
                    data["zone"],
                    data["leg"],
                    data["pass"],
                    data["commit"],
                    data["files_hash"],
                    data["files_total"],
                    data["files_read"],
                    data["outcome"],
                    data["evidence_origin"],
                    seq,
                )
            )
        elif kind == "finding_opened":
            finding = FindingView(
                data["id"],
                data["run"],
                data["zone"],
                data["leg"],
                data["pass"],
                data["severity"],
                data["file"],
                data["line"],
                data["title"],
                data["class"],
                None,
            )
            findings[finding.id] = finding
        elif kind == "decision_recorded":
            decision = DecisionView(
                data["id"],
                data["finding"],
                data["outcome"],
                data["severity"],
                data.get("authority", ""),
                data["evidence"],
                data["by"],
                "closed",
                0,
                "",
                data.get("commit", ""),
            )
            decisions[decision.id] = decision
            decision_order.append(decision.id)
            finding = findings.get(decision.finding)
            if finding is not None:
                findings[finding.id] = replace(finding, closure=decision)
        elif kind == "decision_disputed":
            decision = decisions.get(data["decision"])
            if decision is not None and decision.state != "reverted":
                decisions[decision.id] = replace(
                    decision,
                    state="disputed",
                    disputes=decision.disputes + 1,
                    dispute_by=data["by"],
                    dispute_reason=data["reason"],
                )
                finding = findings.get(decision.finding)
                if finding is not None:
                    findings[finding.id] = replace(finding, closure=decisions[decision.id])
        elif kind == "decision_settled":
            decision = decisions.get(data["decision"])
            if decision is not None and decision.state != "reverted":
                settled = "closed" if data["outcome"] == "upheld" else "reverted"
                decisions[decision.id] = replace(
                    decision,
                    state=settled,
                    settled=data["outcome"],
                    settled_by=data["by"],
                    settled_reference=data["reference"],
                )
                finding = findings.get(decision.finding)
                if finding is not None and finding.closure is not None and finding.closure.id == decision.id:
                    findings[finding.id] = replace(
                        finding, closure=decisions[decision.id] if settled == "closed" else None
                    )
        elif kind == "probe_result":
            probes.append(
                ProbeView(
                    data["wave"], data["analyzer"], data["version"], data["commit"], data["green"], seq
                )
            )
            wave = max(wave, data["wave"])

    zones = {
        name: ZoneView(
            name=name,
            hash=digest,
            empty=digest == EMPTY_ZONE_HASH,
            non_empty_at_init=name in non_empty_at_init,
            emptied_reason=(gone.get(name, "") if digest == EMPTY_ZONE_HASH else ""),
            voided_seq=voided.get(name, 0),
            changed=name in changed_now,
            opened_test=name in opened_now,
            defer=defers.get(name),
        )
        for name, digest in table.items()
    }

    rules: Rules | None = None
    problem = ""
    if not rules_sha256:
        problem = "the ledger records no rules file"
    else:
        try:
            loaded = load_rules(state / "rules.toml", origin=rules_origin)
        except CascadeError as exc:
            problem = f"{exc.code}: {exc.detail}"
        else:
            if loaded.sha256 != rules_sha256:
                problem = (
                    f"RULES-CHANGED: {state / 'rules.toml'} hashes to {loaded.sha256}; "
                    f"the ledger records {rules_sha256}"
                )
            else:
                rules = loaded

    return Context(
        pin=pin,
        wave=wave,
        rules_sha256=rules_sha256,
        zones=zones,
        runs={run_id: _run_view(run) for run_id, run in runs.items()},
        looks=tuple(looks),
        findings=findings,
        decisions=tuple(decisions[name] for name in decision_order),
        last_seq=len(events),
        rules=rules,
        rules_problem=problem,
        rules_origin=rules_origin,
        max_open=max_open,
        analyzers=analyzers,
        consent=consent,
        backup_dir=backup_dir,
        scanner_config_sha256=scanner_config,
        tool=tool,
        gone=gone,
        opened=opened_data,
        exported=tuple(exported),
        probes=tuple(probes),
        init_non_empty=frozenset(non_empty_at_init),
        left=frozenset(left),
        fix_landings=tuple(fix_landings),
    )


def _run_view(run: _Run) -> RunView:
    return RunView(
        id=run.id,
        wave=run.wave,
        pass_kind=run.pass_kind,
        leg=run.leg,
        pack=run.pack,
        zones=run.zones,
        commit=run.commit,
        worktree=run.worktree,
        model=run.model,
        is_open=run.is_open,
        result=run.result,
        opened_seq=run.opened_seq,
        closed_seq=run.closed_seq,
        attestations=run.attestations,
        head_mismatches=run.head_mismatches,
        refusals=tuple(run.refusals),
    )


# --- the state directory: lock, atomic write ---


@contextmanager
def _locked(state: Path) -> Iterator[None]:
    """Hold flock on ``<state>/lock`` for the whole cycle (LOCK_WAIT_S, then LOCKED)."""
    try:
        fd = os.open(state / "lock", os.O_RDWR | os.O_CREAT, 0o600)
    except OSError as exc:
        raise LedgerError("SCHEMA", f"cannot open the lock of {state}: {exc.strerror}") from None
    try:
        deadline = time.monotonic() + LOCK_WAIT_S
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise LedgerError(
                        "LOCKED",
                        f"{state} is held by another command (waited {LOCK_WAIT_S:g}s)",
                    ) from None
                time.sleep(0.05)
        yield
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def _fsync_dir(path: Path) -> None:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def atomic_write(path: Path, payload: bytes) -> None:
    """Temporary file in the same directory, fsync, replace; nothing on failure.

    Every file the instrument writes into the state directory goes through
    here: the ledger, the rules file `diff` installs, run briefs, probe
    reports, aborted diffs, export sets, masked copies and the resume
    rollback. The export destination (outside the state) is the one write
    that stays a plain copy.
    """
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")  # pid suffix (QW-15)
    # S4-7: O_EXCL (a collision retries with a fresh suffix) + O_NOFOLLOW
    # (a planted symlink at the tmp path is truncated through no longer)
    while True:
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            break
        except FileExistsError:
            tmp = path.with_name(f"{path.name}.{os.getpid()}.{time.monotonic_ns()}.tmp")
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                tmp = path.with_name(f"{path.name}.{os.getpid()}.{time.monotonic_ns()}.tmp")
                continue
            raise
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    _fsync_dir(path.parent)


def _render(document: dict[str, Any]) -> bytes:
    """One JSON document, one event per line, a trailing newline."""
    lines = [
        "{",
        f' "schema": {json.dumps(SCHEMA)},',
        f' "tool": {json.dumps(document["tool"], ensure_ascii=False)},',
        ' "events": [',
    ]
    body = ["  " + json.dumps(event, ensure_ascii=False) for event in document["events"]]
    if body:
        lines.append(",\n".join(body))
    lines.extend((" ]", "}", ""))
    return "\n".join(lines).encode("utf-8")


class Tx:
    """One transaction: events appended in memory, written when it ends well."""

    def __init__(
        self, ledger: "Ledger", actor: str, document: dict[str, Any], ctx: Context
    ) -> None:
        self._ledger = ledger
        self._actor = actor
        self._document = document
        self._ctx = ctx
        self.appended = 0
        # The ids the document holds when the transaction starts (under the
        # lock): a finding and a decision are never recorded twice under one id.
        self._ids: dict[str, set[str]] = {
            kind: {
                event["data"][_IDENT_KEY[kind]]["value"]
                for event in document["events"]
                if event["kind"] == kind
            }
            for kind in _IDENTIFIED
        }

    @property
    def ctx(self) -> Context:
        """The state the transaction started from."""
        return self._ctx

    def append(self, kind: str, data: dict[str, dict]) -> dict[str, Any]:
        """Append one event; seq, time, prev and hash are assigned here."""
        if kind in _TECH_LEAD_ONLY and self._actor != "tech-lead":
            raise LedgerError(
                "SCHEMA",
                f"{kind} is written only on the Tech Lead's word, not by {self._actor}",
            )
        checked = validate_data(kind, data, "new event")
        if kind in self._ids:
            ident = checked[_IDENT_KEY[kind]]["value"]
            # A resume legitimately re-opens its run id (a fresh open never
            # does): the resume marker exempts it from the uniqueness check.
            is_resume = kind == "run_opened" and checked.get("resumes", {}).get("value", "")
            if not is_resume and ident in self._ids[kind]:
                # Two commands that read the same state and both computed
                # "the next id" would otherwise overwrite the first record
                # without a word. Refused here, under the lock; the whole
                # transaction is then written not at all.
                raise LedgerError(
                    "SCHEMA",
                    f"{kind}: {ident} is already in the ledger — an id is never reused",
                )
            self._ids[kind].add(ident)
        event = _make_event(self._document["events"], kind, self._actor, checked)
        self._document["events"].append(event)
        self.appended += 1
        return event


class Ledger:
    """The ledger of one state directory."""

    state: Path
    command: str  # the subcommand that opens it; recorded in tool_mismatch

    def __init__(self, state: Path, tool: ToolIdentity | None = None) -> None:
        self.state = Path(state)
        self.tool = tool
        self.command = "unknown"

    @property
    def path(self) -> Path:
        return self.state / "ledger.json"

    def read(self) -> Context:
        """A consistent read under the lock: chain and digest verified."""
        with _locked(self.state):
            return self._load()[1]

    def transaction(self, actor: str) -> AbstractContextManager[Tx]:
        """One lock, one atomic write; nothing on exception."""
        return _transaction(self, actor)

    def create(self, tool: ToolIdentity, data: dict[str, dict]) -> Context:
        """Install a new ledger holding one ``ledger_init``; LEDGER-EXISTS if one is there."""
        with _locked(self.state):
            if self.path.exists():
                raise LedgerError("LEDGER-EXISTS", f"a ledger already exists at {self.path}")
            init = dict(data)
            init["tool"] = v(
                "instrument", {"path": tool.path, "version": tool.version, "digest": tool.digest}
            )
            event = _make_event([], "ledger_init", "tech-lead", validate_data("ledger_init", init, "new event"))
            document = self._document(tool, [event])
            self._store(document, rotate=False)
            return _derive(document["events"], self.state)

    def install(
        self, document: dict[str, Any], *, restored: dict[str, dict] | None = None
    ) -> Context:
        """Install a verified foreign document (``init --restore``); LEDGER-EXISTS if one is there.

        The chain, the agreement of the envelope with it, and the instrument
        digest are verified before anything is written. ``restored`` is the
        ``ledger_restored`` event that ends a restore: it enters the document
        in the same atomic write as the document it tells of.
        """
        with _locked(self.state):
            if self.path.exists():
                raise LedgerError("LEDGER-EXISTS", f"a ledger already exists at {self.path}")
            verify_document(document)
            _check_envelope(document)
            if self.tool is not None and document["tool"]["digest"] != self.tool.digest:
                raise LedgerError(
                    "TOOL-DIGEST-MISMATCH",
                    f"the export was written by the instrument {document['tool']['digest']}; "
                    f"this instrument hashes to {self.tool.digest}",
                )
            events = list(document["events"])
            if restored is not None:
                events.append(
                    _make_event(
                        events, "ledger_restored", "tech-lead", validate_data("ledger_restored", restored, "new event")
                    )
                )
            installed = {**document, "events": events}
            self._store(installed, rotate=False)
            return _derive(installed["events"], self.state)

    def _document(self, tool: ToolIdentity, events: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "tool": {"path": tool.path, "version": tool.version, "digest": tool.digest},
            "events": events,
        }

    def _load(self) -> tuple[dict[str, Any], Context]:
        """Under the lock: read, verify the chain, compare the digest, derive."""
        try:
            raw = self.path.read_bytes()
        except FileNotFoundError:
            raise LedgerError("NO-LEDGER", f"no ledger at {self.path} — run init") from None
        except OSError as exc:
            raise LedgerError("SCHEMA", f"{self.path}: {exc.strerror}") from None
        try:
            document = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise LedgerError("SCHEMA", f"{self.path} is not one JSON document") from None
        events = verify_document(document)
        _check_envelope(document)
        if self.tool is not None and document["tool"]["digest"] != self.tool.digest:
            self._record_tool_mismatch(document, self.tool)
            raise LedgerError(
                "TOOL-DIGEST-MISMATCH",
                f"the instrument now hashes to {self.tool.digest}; the ledger was written by "
                f"{document['tool']['digest']} — the instrument changed since init",
            )
        return document, _derive(events, self.state)

    def _record_tool_mismatch(self, document: dict[str, Any], tool: ToolIdentity) -> None:
        expected = document["tool"]["digest"]
        event = _make_event(
            document["events"],
            "tool_mismatch",
            "instrument",
            validate_data(
                "tool_mismatch",
                {
                    "command": v("instrument", self.command),
                    "expected": v("instrument", expected),
                    "actual": v("instrument", tool.digest),
                },
                "new event",
            ),
        )
        document["events"].append(event)
        self._store(document)

    def _store(self, document: dict[str, Any], *, rotate: bool = True) -> None:
        payload = _render(document)
        if rotate and self.path.exists():
            try:
                previous = self.path.read_bytes()
            except OSError:
                previous = b""
            if previous:
                atomic_write(self.state / "ledger.json.1", previous)
        atomic_write(self.path, payload)


@contextmanager
def _transaction(ledger: Ledger, actor: str) -> Iterator[Tx]:
    if actor not in ACTORS:
        raise LedgerError("SCHEMA", f"actor must be one of {', '.join(ACTORS)}, got {actor!r}")
    with _locked(ledger.state):
        document, ctx = ledger._load()
        tx = Tx(ledger, actor, document, ctx)
        yield tx  # an exception here leaves the ledger file untouched
        if tx.appended:
            ledger._store(document)


def open_ledger(
    state: Path,
    *,
    tool: ToolIdentity | None = None,
    create: bool = False,
    command: str = "unknown",
) -> Ledger:
    """Open the ledger of ``state``: lock, chain, digest, derived Context.

    The chain and the instrument digest are verified once here under the
    lock, and again by every ``read`` and ``transaction``. ``create`` lets
    ``init`` open a state directory that does not exist yet (0700).
    ``command`` names the subcommand in a ``tool_mismatch`` record. With
    ``tool=None`` the digest comparison is skipped — tests only; the command
    line always passes the identity of the instrument that runs.
    """
    ledger = Ledger(state, tool)
    ledger.command = command
    wide = _prepare(ledger.state, create)
    if wide:
        print(
            f"warning: state directory mode {wide} is wider than 0700: {ledger.state}",
            file=sys.stderr,
        )
    if not (create and not ledger.path.exists()):
        ledger.read()
    return ledger


def _prepare(state: Path, create: bool) -> str:
    """Make sure the state directory exists; return a mode string when it is too wide."""
    if not state.is_dir():
        try:
            if not create:
                raise LedgerError("NO-LEDGER", f"no state directory at {state} — run init")
            state.mkdir(mode=STATE_MODE, parents=True, exist_ok=True)
        except OSError as exc:
            raise LedgerError("SCHEMA", f"cannot create the state directory {state}: {exc.strerror}") from None
        return ""
    mode = state.stat().st_mode & 0o777
    return "" if mode & ~STATE_MODE == 0 else format(mode, "04o")

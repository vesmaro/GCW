"""Ownership registry with surface fields (design §1.2, §4.3 — Г-1).

Every deployed path gets an ownership record carrying its `surface`
(К-6): zcode-domain (`<zhome>`) vs mirror (`~/.agents/skills`) vs
pi-native (agents+skills root) vs copilot domains. Ratified Г-1
invariants:

- the engine writes only along its own ownership records;
- overwriting a record owned by ANOTHER profile = refusal;
- a collision of two writers with UNEQUAL bytes = hard error — the end
  of the "last writer wins" semantics (incident #100);
- equal bytes from a foreign profile are a no-op refresh: the owner
  keeps the path, nothing is written, the run reports the skip;
- restore-time digest verification extends to the mirror surface.

The registry is shared across the profiles of one engine state root
(that is what makes cross-profile collisions visible), and the file
itself is a single atomically-replaced JSON document (temp + replace +
fsync — record step 7 of design §4.1).

Concurrency (review fix P2-6): profile locks are per-profile, so two
profiles (zcode + pi) can run in parallel against the same registry
file. Plain read-modify-write would lose the other profile's records.
Chosen discipline: MERGE-AT-SAVE under a short sidecar flock — every
save re-reads the on-disk registry INSIDE the lock, adopts records the
in-memory state does not know about, then writes atomically. The flock
fd is verified against the on-disk inode before the merge (the replace
pattern can swap the inode between open and flock). The in-memory state
wins for paths this run loaded or adopted; a `drop()` during a run is
therefore not durable against a concurrent foreign save (documented F1
limitation — the engine's drop flows arrive with F2 uninstall).
"""

from __future__ import annotations

import fcntl
import json
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from installer.atomic import write_file_atomic
from installer.errors import G1_RESOLUTION_HINT, OWNERSHIP_CONFLICT, InstallerError

REGISTRY_VERSION = 1
_REGISTRY_FLOCK_RETRIES = 5

# R1 (D-MH1 G1 slice, archcom contract 2026-12-16): the registry is shared
# by every profile of one state root, so a structurally broken record is a
# coordination-surface defect, not one profile's problem. Known profiles =
# the engine pipeline profiles (installer.profiles PROFILES) PLUS the
# marketplace publish surfaces, which write records through merge-at-save
# from their own flows (vscode-plugin; zcode-plugin keeps vendor state
# outside the registry but is named here so a future writer is not a
# surprise refusal).
KNOWN_PROFILES = frozenset({"zcode", "copilot", "pi", "vscode-plugin", "zcode-plugin"})
# Arbitration-critical identity: without any of these the record cannot
# arbitrate (Г-1) or report (who owns what bytes where). Provenance
# bookkeeping (installed_at/installed_via) stays optional-with-default for
# pre-F-10 registries — it never participates in arbitration.
_REQUIRED_RECORD_KEYS = ("path", "profile", "surface", "kind", "id", "digest")
_KNOWN_RECORD_KEYS = frozenset(
    ("path", "profile", "surface", "kind", "id", "digest",
     "installed_at", "installed_via")
)


def _validate_document(data: object, *, source: str) -> tuple[list, dict]:
    """R1+R3 structural validation of a parsed registry document.

    Returns (raw record dicts, unknown top-level fields). Raises
    InstallerError (OWNERSHIP-CONFLICT, Г-4 style — "refusing to guess
    ownership") on: non-object document, records that are not objects,
    missing/empty required keys, a relative record path, an unknown
    profile, a non-integer version, or a HIGHER version than this engine
    understands (R3: a newer MAJOR wrote the file — a downgrade merge
    would silently drop its semantics; fail-closed).

    R2 evolution contract: unknown TOP-LEVEL fields are returned to the
    caller for passthrough (the writer merges, never overwrites). MINOR
    evolution must be additive fields only — with the single-int version
    of today every bump reads as MAJOR and refuses on older engines,
    which is exactly the fail-closed contract.
    """
    if not isinstance(data, dict):
        raise InstallerError(
            OWNERSHIP_CONFLICT,
            f"ownership registry {source} is not a JSON object — "
            "refusing to guess ownership (R1, fail-closed)",
        )
    version = data.get("version", REGISTRY_VERSION)
    if isinstance(version, bool) or not isinstance(version, int):
        raise InstallerError(
            OWNERSHIP_CONFLICT,
            f"ownership registry {source}: version must be an integer, "
            f"got {type(version).__name__} (R1/R3, fail-closed)",
        )
    if version > REGISTRY_VERSION:
        raise InstallerError(
            OWNERSHIP_CONFLICT,
            f"ownership registry {source}: version {version} is NEWER than "
            f"this engine understands ({REGISTRY_VERSION}) — a newer MAJOR "
            "wrote it; refusing to guess ownership (R3, fail-closed)",
        )
    raw_records = data.get("records", [])
    if not isinstance(raw_records, list):
        raise InstallerError(
            OWNERSHIP_CONFLICT,
            f"ownership registry {source}: records must be a list "
            "(R1, fail-closed)",
        )
    for i, raw_rec in enumerate(raw_records):
        _validate_record(raw_rec, i, source)
    doc_extra = {k: v for k, v in data.items() if k not in ("version", "records")}
    return raw_records, doc_extra


def _validate_record(raw_rec: object, index: int, source: str) -> None:
    if not isinstance(raw_rec, dict):
        raise InstallerError(
            OWNERSHIP_CONFLICT,
            f"ownership registry {source}: record #{index} is not a JSON "
            "object — refusing to guess ownership (R1, fail-closed)",
        )
    for key in _REQUIRED_RECORD_KEYS:
        value = raw_rec.get(key)
        if not isinstance(value, str) or not value:
            raise InstallerError(
                OWNERSHIP_CONFLICT,
                f"ownership registry {source}: record #{index} has a "
                f"missing/empty required key {key!r} — the old load crashed "
                "on this with an unhandled KeyError; refusing to guess "
                "ownership instead (R1, fail-closed)",
            )
    if not Path(raw_rec["path"]).is_absolute():
        raise InstallerError(
            OWNERSHIP_CONFLICT,
            f"ownership registry {source}: record #{index} path "
            f"{raw_rec['path']!r} is not absolute (R1, fail-closed)",
        )
    if raw_rec["profile"] not in KNOWN_PROFILES:
        raise InstallerError(
            OWNERSHIP_CONFLICT,
            f"ownership registry {source}: record #{index} names unknown "
            f"profile {raw_rec['profile']!r} (known: {sorted(KNOWN_PROFILES)}) — "
            "refusing to guess ownership (R1, Г-4 style fail-closed)",
        )


def _record_from_raw(raw_rec: dict, *, path: str | None = None) -> Record:
    """Build a Record from a VALIDATED raw dict; R2 raw passthrough: every
    key outside the known schema is captured into ``extra`` verbatim."""
    extra = {k: v for k, v in raw_rec.items() if k not in _KNOWN_RECORD_KEYS}
    return Record(
        path=path if path is not None else raw_rec["path"],
        profile=raw_rec["profile"],
        surface=raw_rec["surface"],
        kind=raw_rec["kind"],
        id=raw_rec["id"],
        digest=raw_rec["digest"],
        installed_at=raw_rec.get("installed_at", ""),
        installed_via=raw_rec.get("installed_via", ""),
        extra=extra,
    )


def _record_payload(rec: Record) -> dict:
    """The record's on-disk form: known fields + R2 passthrough of the
    captured unknown fields (flat merge — extra never nests under a key
    of its own, so the document shape stays owner-agnostic)."""
    data = {k: v for k, v in asdict(rec).items() if k != "extra"}
    data.update(rec.extra)
    return data


def resolve_key(path: Path | str) -> str:
    """The normalized ownership key (P2-1, review 2026-11-24): the
    absolute, symlink-resolved spelling of the path.

    Two spellings of one physical path (a symlinked home, redundant
    `..`/`.` segments) must arbitrate as ONE path — raw-string keys made
    the exclusions prefix comparison silently empty under divergent
    spellings, and the Г-1 backstop then missed the #100 writer
    collision. Bind-mount aliases (/run/host/... vs /home/...) can NOT be
    unified lexically; that residual case is caught by the pi-side
    SHELF-SOURCE guard (profiles/pi.py begin_run), never silently.
    """
    return str(Path(path).resolve())

# Surfaces (К-6). zcode-domain and mirror belong to the zcode profile;
# pi-native is the pi profile's agents root; copilot domains are
# per-kind directories owned by the copilot profile. The vscode-plugin
# surface is the marketplace consumer registration: the marketplace clone,
# the settings.json key and the installed.json entry (the profile module
# defines which exact units are recorded — shared JSON files are recorded
# by their OWN entry/key digest, never by the whole-file bytes, because
# foreign writers legitimately churn those files).
SURFACE_ZCODE = "zcode"
SURFACE_MIRROR = "mirror"
SURFACE_PI = "pi-native"
SURFACE_COPILOT = "copilot"
SURFACE_VSCODE_PLUGIN = "vscode-plugin"


@dataclass
class Record:
    path: str  # absolute deployed path
    profile: str  # copilot | zcode | pi
    surface: str  # zcode | mirror | pi-native | copilot
    kind: str
    id: str
    digest: str  # sha256:... of the deployed bytes (tree digest for dirs)
    installed_at: str
    # F-10 provenance ([ORG-v2]/S4 enum: bundle:<name> is the bundle
    # attribution surface; plugin:<name> remains the member-spelling):
    installed_via: str  # standalone | plugin:<name> | bundle:<name> | all | update | rollback
    # R2 (D-MH1 G1 slice): unknown record fields captured VERBATIM at load
    # and re-emitted at render — the writer merges, never overwrites, so a
    # mixed machine (a newer engine's additive fields beside this engine's
    # records) loses nothing on a save. deploy-time adopt() starts empty:
    # the writer consciously rewrites a record it owns.
    extra: dict = field(default_factory=dict)


@dataclass
class Ownership:
    records: dict[str, Record] = field(default_factory=dict)  # by absolute path
    path: Path | None = None
    # Paths dropped during the CURRENT run (F2 removal flows). Merge-at-save
    # must not re-adopt a record the run consciously removed — a tombstone
    # survives until the next load() from disk.
    tombstones: set[str] = field(default_factory=set)
    # R2 (D-MH1 G1): unknown TOP-LEVEL document fields, captured at load /
    # merge and re-emitted by render_bytes() — a registry document is more
    # than version+records (render_bytes used to serialize exactly those
    # two keys: the silent field-loss vector on mixed machines).
    document_extra: dict = field(default_factory=dict)
    # D-MH1 G1 TOCTOU assert (contract §3): set by the engine to a
    # callable invoked inside save() AFTER _merge_from_disk() and BEFORE
    # any write — the post-merge state is the last fail-closed checkpoint;
    # a violation raises InstallerError and the run's batch rollback
    # restores every swap (assert → abort-or-proceed → write → save).
    save_validator: object | None = None

    # -- persistence ---------------------------------------------------------

    @classmethod
    def load(cls, path: Path) -> "Ownership":
        own = cls()
        own.path = Path(path)
        try:
            raw = own.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return own  # no registry yet: a clean slate
        except OSError as e:
            raise InstallerError(
                OWNERSHIP_CONFLICT,
                f"ownership registry {own.path} is unreadable ({e}) — "
                "refusing to guess ownership (Г-1, fail-closed)",
            ) from e
        if not raw.strip():
            return own  # empty file = legitimately empty registry
        try:
            data = json.loads(raw)
        except ValueError as e:
            raise InstallerError(
                OWNERSHIP_CONFLICT,
                f"ownership registry {own.path} is corrupt ({e}) — "
                "refusing to guess ownership; restore it or remove it (Г-1, fail-closed)",
            ) from e
        raw_records, doc_extra = _validate_document(data, source=str(own.path))
        own.document_extra = doc_extra  # R2: passthrough of unknown top-level fields
        for raw_rec in raw_records:
            rec = _record_from_raw(raw_rec)
            # P2-1: keys (and rec.path) normalize to the resolved spelling
            # at load, so pre-fix registries written under a divergent
            # spelling arbitrate correctly from the first read on. Two
            # spellings of one physical path collapse to one record (the
            # later one wins, as with any duplicate key before the fix).
            key = resolve_key(rec.path)
            rec.path = key
            own.records[key] = rec
        return own

    def _merge_from_disk(self) -> None:
        """Adopt on-disk records the in-memory state does not know (P2-6).

        Called with the registry flock held, right before the write, so a
        parallel profile's save cannot be lost. A corrupt NON-empty disk
        file refuses the save (fail-closed, same contract as load); an
        empty file means an empty registry.

        R1 (D-MH1 G1): the SAME structural validation gates the merge —
        otherwise a parallel clean profile would adopt a poisoned record
        from disk that load() would have refused. R2: adopted records keep
        their unknown fields verbatim; unknown top-level fields the
        in-memory state lacks are adopted too (in-memory wins on keys it
        already holds — it may have consciously set them).
        """
        try:
            raw = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return
        except OSError as e:
            raise InstallerError(
                OWNERSHIP_CONFLICT,
                f"ownership registry {self.path} is unreadable ({e}) during merge-at-save",
            ) from e
        if not raw.strip():
            return
        try:
            data = json.loads(raw)
        except ValueError as e:
            raise InstallerError(
                OWNERSHIP_CONFLICT,
                f"ownership registry {self.path} is corrupt ({e}) during merge-at-save",
            ) from e
        raw_records, doc_extra = _validate_document(data, source=str(self.path))
        for key, value in doc_extra.items():
            self.document_extra.setdefault(key, value)
        for raw_rec in raw_records:
            path_key = resolve_key(raw_rec["path"])  # P2-1: normalized key
            if path_key in self.tombstones:
                continue  # removed by this run — the drop must be durable
            if path_key not in self.records:
                self.records[path_key] = _record_from_raw(raw_rec, path=path_key)

    def render_bytes(self) -> bytes:
        """The registry's on-disk byte form (the save() payload).

        R2 (D-MH1 G1): renders version + records + every unknown top-level
        field captured at load/merge — the former version+records-only
        serialization silently dropped foreign fields on mixed machines
        (each profile's save re-rendered the whole document)."""
        payload = {
            "version": REGISTRY_VERSION,
            "records": [
                _record_payload(r)
                for r in sorted(self.records.values(), key=lambda r: r.path)
            ],
        }
        payload.update(self.document_extra)
        return json.dumps(payload, indent=2, sort_keys=True).encode("utf-8") + b"\n"

    def save(self) -> None:
        """Merge-at-save under a short registry flock (P2-6).

        The lock lives on a sidecar `<name>.flock` and is NEVER unlinked
        (unlinking it recreates the open-vs-replace split-brain race the
        profile mutex was fixed for). The flock fd's inode is verified
        against the on-disk sidecar before merging; a mismatch (external
        replacement) retries the acquisition from scratch.

        No-op when the merged serialization equals the on-disk bytes
        (MUST-4 no-op doctrine, 2026-12-03): a run that changed nothing
        must not touch the registry file — a rewritten file with refreshed
        timestamps made every state digest diverge across a second
        boundary even when no record content moved.
        """
        lock_path = Path(str(self.path) + ".flock")
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        for _attempt in range(_REGISTRY_FLOCK_RETRIES):
            fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o644)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                st_fd = os.fstat(fd)
                try:
                    st_path = os.stat(lock_path)
                except FileNotFoundError:
                    continue  # sidecar replaced mid-acquisition: retry
                if (st_fd.st_dev, st_fd.st_ino) != (st_path.st_dev, st_path.st_ino):
                    continue  # stale inode: retry on the live one
                self._merge_from_disk()
                if self.save_validator is not None:
                    # D-MH1 G1 TOCTOU assert (contract §3): the POST-MERGE
                    # state is the last checkpoint before the write. A
                    # violation raises here — inside the engine's batch
                    # try-block — so the rollback journal restores every
                    # swap and no registry/lock bytes are written
                    # (assert → abort-or-proceed; fail-closed).
                    self.save_validator(self)
                data = self.render_bytes()
                try:
                    current = self.path.read_bytes()
                except FileNotFoundError:
                    current = None
                if data == current:
                    return  # byte-identical: no write, no mtime churn
                write_file_atomic(self.path, data)
                return
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)
        raise InstallerError(
            OWNERSHIP_CONFLICT,
            f"ownership registry flock {lock_path} kept changing identity — "
            "save refused after retries (external interference?)",
        )

    # -- Г-1 arbitration -----------------------------------------------------

    def check(self, final: Path, digest: str, profile: str) -> str:
        """Classify the intended write; hard-refuse the #100 collision.

        Returns "free" | "own" | "foreign-equal". Raises InstallerError
        (OWNERSHIP-CONFLICT) for foreign profile + unequal bytes. The
        lookup key is the resolved spelling (P2-1), so a record written
        under a divergent spelling of the same physical path still
        arbitrates.
        """
        rec = self.records.get(resolve_key(final))
        if rec is None:
            return "free"
        foreign = rec.profile != profile
        if rec.digest == digest:
            return "foreign-equal" if foreign else "own"
        if foreign:
            raise InstallerError(
                OWNERSHIP_CONFLICT,
                f"{final} is owned by profile {rec.profile!r} (surface {rec.surface!r}, "
                f"component {rec.kind}:{rec.id}) with DIFFERENT bytes "
                f"({rec.digest} != {digest}) — writer collision refused (Г-1, incident #100); "
                f"{G1_RESOLUTION_HINT}",
            )
        return "own"  # our record, new content: a normal reinstall

    def adopt(
        self,
        final: Path,
        *,
        profile: str,
        surface: str,
        kind: str,
        comp_id: str,
        digest: str,
        installed_via: str,
    ) -> None:
        key = resolve_key(final)  # P2-1: store the resolved spelling
        self.records[key] = Record(
            path=key,
            profile=profile,
            surface=surface,
            kind=kind,
            id=comp_id,
            digest=digest,
            installed_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            installed_via=installed_via,
        )

    def refresh(
        self,
        final: Path,
        *,
        profile: str,
        surface: str,
        kind: str,
        comp_id: str,
        digest: str,
        installed_via: str,
    ) -> None:
        """Re-adopt a record WITHOUT churning its stamp or identity.

        The no-churn deploy paths (own bytes already in place, F-02
        record-completion) used to call adopt(), which re-stamped
        installed_at on every run — the registry bytes moved even when no
        record content did, and state digests diverged across a second
        boundary (MUST-4 flake). refresh() updates only the provenance
        (installed_via) and surface in place while the same profile owns
        the same bytes; kind/id are PRESERVED — several plan steps
        legitimately claim one path with different ids (the plugin
        assets ride-along: the global instructions are re-adopted by
        every plugin step), and letting the id flip with the last
        writer made the registry oscillate run over run. A genuinely
        new or changed-content deployment falls through to adopt().
        """
        key = resolve_key(final)  # P2-1: same normalization as adopt/load
        rec = self.records.get(key)
        if rec is not None and rec.profile == profile and rec.digest == digest:
            rec.surface = surface
            rec.installed_via = installed_via
            return
        self.adopt(
            final,
            profile=profile,
            surface=surface,
            kind=kind,
            comp_id=comp_id,
            digest=digest,
            installed_via=installed_via,
        )

    def drop(self, final: Path) -> None:
        """Remove a record AND tombstone it for this run (F2 removals).

        Without the tombstone, merge-at-save would re-adopt the on-disk
        record this run just dropped (the F1 documented limitation —
        resolved here: tombstones live until the next load())."""
        key = resolve_key(final)  # P2-1: same normalization as adopt/load
        self.records.pop(key, None)
        self.tombstones.add(key)

    def prune_retired(self, profile: str, surfaces: frozenset[str] | set[str]) -> int:
        """Remove ALL of `profile`'s records on any of `surfaces` — the
        retired-surface convergence (SY-98 tail, 2026-12-16): a surface a
        profile no longer deploys leaves dormant records in existing
        registries that still feed exclusion logic and stale-registry
        verdicts. RECORDS ONLY: the prune never touches a file — an old
        home's retired-surface bytes stay, a shared home's shelf bytes
        stay the shelf owner's territory (pi). Each removed path is
        tombstoned exactly like drop(), so merge-at-save cannot re-adopt
        a record this run just pruned.

        Returns the number of records removed. Monotone convergence: a
        retired-surface record can never be legitimately re-created for
        the profile, so 0 on a second call is the steady state — and a
        FOREIGN profile's records never match, however equal the surface
        name (only the current install profile's retired surfaces are
        pruned, never another profile's).
        """
        doomed = [
            key
            for key, rec in sorted(self.records.items())
            if rec.profile == profile and rec.surface in surfaces
        ]
        for key in doomed:
            self.records.pop(key, None)
            self.tombstones.add(key)
        return len(doomed)

    # -- Г-4 source (archcom 24.11, вариант E) --------------------------------

    def shared_names(
        self,
        *,
        root: Path,
        owner_profile: str,
        surface: str,
        kind: str = "skill",
    ) -> dict[str, Record]:
        """Records of one profile on one surface under `root`, keyed by
        component id — the DYNAMIC source of pi's shared-shelf exclusions
        (verdict E, Г-4): a name owned by zcode on the mirror surface is
        excluded from pi's write-set before render and consumed from the
        shelf instead.

        The caller's registry load is the fail-closed read (corrupt or
        unreadable registry refuses at load(), never here); this query
        only projects it — it can never silently narrow the exclusion
        set. A missing registry file is a legitimately empty result
        (no zcode -> pi installs everything: the self-heal base).

        P2-1 (review 2026-11-24): the prefix comparison runs over
        RESOLVED spellings on both sides — a shelf reached through a
        symlinked home must still match records written under the
        physical spelling, and vice versa. A divergence resolve() cannot
        unify (bind-mount aliases) stays empty here and is refused by the
        pi profile's SHELF-SOURCE guard — never silently consumed as
        "no zcode".
        """
        prefix = resolve_key(root)
        out: dict[str, Record] = {}
        for rec in sorted(self.records.values(), key=lambda r: r.path):
            if rec.profile != owner_profile or rec.surface != surface or rec.kind != kind:
                continue
            if not resolve_key(rec.path).startswith(prefix + "/"):
                continue
            out[rec.id] = rec
        return out

"""Install-claims manifest (board card ffeabe0d, plan VESMA-R5).

The operator-authored EXCLUDE manifest for G1 ladder class (г) foreign
top-level directories. Contract:
drafts/installer-claims-contract-2026-12-19.md (primary specification).

One record documents ONE foreign top-level dir: bare name + reason +
claim time + TTL + a depth-1 listing fingerprint. The G1 pass (г) then
excludes exactly the claimed names from its unknown-content refusal —
ZERO operations on those directories. The default is unchanged: no
manifest file, or a manifest without a matching claim, behaves
byte-for-byte like today (UNCLAIMED-ROOT refusal).

Everything is fail-closed: a corrupt / schema-invalid / expired manifest
refuses the whole install (INSTALL-CLAIMS — deliberately not
UNCLAIMED-ROOT, whose --adopt-root hint would be the wrong unlock for a
manifest defect); a vanished claim or a fingerprint drift only warns.

Trust level: the file lives under $XDG_CONFIG_HOME (outside every
protected profile root) — the same class as the ownership registry at
~/.gcw (§0.5 of the contract): an attacker who can write either rewrites
the gate's inputs. The manifest is authored by the OPERATOR through the
``installer claims add`` CLI with an explicit per-record confirm; agents
never write it directly.

TOCTOU bound (contract §3.7): the manifest is loaded ONCE per engine run
(t0), like the registry; a mid-run edit is not re-read. Writers are
CLI-only single-record commands; engine runs serialize on the per-profile
mutex.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from installer import atomic, root_gate
from installer.errors import INSTALL_CLAIMS, INSTALL_CLAIMS_HINT, InstallerError
from installer.ownership import Ownership, resolve_key

CLAIMS_SCHEMA_VERSION = 1
CLAIMS_DEFAULT_TTL_DAYS = 90
CLAIMS_TTL_MIN, CLAIMS_TTL_MAX = 1, 3650

# §1.2 fingerprint spelling: "sha256:" + 64 lowercase hex (the
# ownership-digest prefix convention).
_FINGERPRINT_RE = re.compile(r"^sha256:[0-9a-f]{64}$")

# Glob metacharacters banned in a claim path (§1.2: a claim is ONE bare
# name — no patterns, ever).
_GLOB_CHARS = ("*", "?", "[")

_CLAIM_FIELDS = ("path", "reason", "claimed_at", "ttl_days", "fingerprint")

# Engine profile -> root-role names, positionally paired with
# root_gate._resolve_claim_roots(profile_key) output (contract §4.2
# step 5; pi: root 0 = shelf, root 1 = canon). Claims apply to ROOT roles
# only — the _ROOT_ROLES set; no new resolution logic.
_CLAIM_PROFILE_ROOTS: dict[str, tuple[str, ...]] = {
    "zcode": ("zhome",),
    "copilot": ("chome",),
    "pi": ("shelf", "canon"),
}


@dataclass(frozen=True)
class Claim:
    """One claimed foreign top-level dir (§1.2 — every field required)."""

    path: str  # bare top-level name
    reason: str
    claimed_at: str  # ISO-8601, +00:00 spelling
    ttl_days: int
    fingerprint: str  # "sha256:<64 hex>", claims.listing_fingerprint form


@dataclass(frozen=True)
class ClaimsDocument:
    """The parsed manifest; claims keyed by bare name (duplicates refuse
    at load — one name, one record)."""

    schema_version: int
    claims: dict[str, Claim]


# ── message shapes (contract §5 — pinned prefixes, G1 family style) ───────


def _defect_msg(path: Path, detail: str) -> str:
    return (
        f"install-claims manifest {path} is unreadable/corrupt ({detail}) - "
        "refusing to deploy over a broken claims document (fail-closed); "
        + INSTALL_CLAIMS_HINT
    )


def _version_msg(path: Path, version: int) -> str:
    if version > CLAIMS_SCHEMA_VERSION:
        return (
            f"install-claims manifest {path}: schema_version {version} is "
            f"NEWER than this engine understands ({CLAIMS_SCHEMA_VERSION}) - "
            "refusing (fail-closed); " + INSTALL_CLAIMS_HINT
        )
    return (
        f"install-claims manifest {path}: schema_version {version} is "
        f"unsupported (this engine understands version "
        f"{CLAIMS_SCHEMA_VERSION}) - refusing (fail-closed); "
        + INSTALL_CLAIMS_HINT
    )


def _record_msg(path: Path, name: str, detail: str) -> str:
    return (
        f"install-claims manifest {path}: claim '{name}' is schema-invalid "
        f"({detail}) - refusing (fail-closed); " + INSTALL_CLAIMS_HINT
    )


def _document_field_msg(path: Path, field: str, detail: str) -> str:
    """Document-level (non-record) schema violation — same family prefix,
    the offending document element named instead of a claim name."""
    return (
        f"install-claims manifest {path}: document field '{field}' is "
        f"schema-invalid ({detail}) - refusing (fail-closed); "
        + INSTALL_CLAIMS_HINT
    )


# ── file resolution + fingerprint (§1.1, §1.3 — pinned formulas) ──────────


def claims_file_path() -> Path:
    """§1.1 resolution rule: $XDG_CONFIG_HOME when set ABSOLUTE, else
    ~/.config (a relative XDG value is treated as unset, XDG spec)."""
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg and os.path.isabs(xdg) else Path.home() / ".config"
    return base / "gcw" / "install-claims.json"


def listing_fingerprint(directory: Path) -> str:
    """§1.3 formula (one implementation for add time AND gate time):
    sha256 over the \\n-joined sorted depth-1 entry names — files and
    dirs alike, dot-entries included, NOTHING filtered out (raw evidence,
    not a curated listing); names only, no sizes/mtimes (cross-machine
    stable). An empty dir hashes the empty byte string. An unreadable
    directory has NO fingerprint — refuse, never a silent empty one."""
    try:
        names = sorted(child.name for child in directory.iterdir())
    except OSError as e:
        raise InstallerError(
            INSTALL_CLAIMS,
            f"cannot fingerprint {directory} ({e}) - an unreadable "
            "directory has no fingerprint (fail-closed)",
        ) from e
    digest = hashlib.sha256("\n".join(names).encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def claim_expiry_date(claim: Claim) -> str:
    """The claim's expiry date (claimed_at + ttl_days), ISO spelling —
    the operator-facing figure the CLI prints and the gate refusal names."""
    expiry = datetime.fromisoformat(claim.claimed_at) + timedelta(
        days=claim.ttl_days
    )
    return expiry.date().isoformat()


# ── name schema (§1.2 `path` constraints) ──────────────────────────────────


def validate_claim_name(name: str) -> None:
    """§1.2 `path` constraints. Raises InstallerError(INSTALL_CLAIMS)."""
    if not name:
        raise InstallerError(INSTALL_CLAIMS, "claim path must be a non-empty bare name")
    if "/" in name:
        raise InstallerError(
            INSTALL_CLAIMS,
            f"claim path '{name}' must be a single bare path segment (no '/')",
        )
    if "\\" in name:
        raise InstallerError(
            INSTALL_CLAIMS,
            f"claim path '{name}' must be a single bare path segment (no '\\')",
        )
    if name in (".", ".."):
        raise InstallerError(
            INSTALL_CLAIMS, f"claim path '{name}' must not be '.' or '..'"
        )
    if any(ch in name for ch in _GLOB_CHARS):
        raise InstallerError(
            INSTALL_CLAIMS,
            f"claim path '{name}' must not contain glob metacharacters "
            "(*?[) - a claim is one exact name, never a pattern",
        )
    if os.path.isabs(name):
        raise InstallerError(
            INSTALL_CLAIMS, f"claim path '{name}' must not be absolute"
        )
    if name == ".gcw-backup" or name.startswith(".gcw-stage-"):
        raise InstallerError(
            INSTALL_CLAIMS,
            f"claim path '{name}' is engine-internal territory "
            "(.gcw-backup / .gcw-stage-*) - never claimable",
        )


# ── load + full-document validation (§3.2: one invalid record refuses
#    the whole manifest; a refused manifest refuses the whole install) ─────


def load_document(path: Path) -> ClaimsDocument:
    """Parse + full §1.2 validation. Absent file -> FileNotFoundError is
    NOT caught here (see load_claims_for_gate for the absent fast-path).
    Corrupt JSON / OSError read / schema_version mismatch / any invalid
    record -> InstallerError(INSTALL_CLAIMS)."""
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as e:
        raise InstallerError(INSTALL_CLAIMS, _defect_msg(path, str(e))) from e
    try:
        data = json.loads(raw)
    except ValueError as e:
        raise InstallerError(INSTALL_CLAIMS, _defect_msg(path, f"invalid JSON ({e})")) from e
    if not isinstance(data, dict):
        raise InstallerError(INSTALL_CLAIMS, _defect_msg(path, "document is not a JSON object"))
    # Unknown top-level keys refuse (fail-closed): the CLI rewrites the
    # whole document, so a passed-through unknown field would be silently
    # DROPPED on the next add/remove — never paper over that.
    unknown = sorted(set(data) - {"schema_version", "claims"})
    if unknown:
        raise InstallerError(
            INSTALL_CLAIMS,
            _document_field_msg(path, unknown[0], f"unknown top-level field(s): {', '.join(unknown)}"),
        )
    version = data.get("schema_version", CLAIMS_SCHEMA_VERSION)
    if isinstance(version, bool) or not isinstance(version, int):
        raise InstallerError(
            INSTALL_CLAIMS,
            _document_field_msg(
                path, "schema_version", f"expected int, got {type(version).__name__}"
            ),
        )
    if version != CLAIMS_SCHEMA_VERSION:
        raise InstallerError(INSTALL_CLAIMS, _version_msg(path, version))
    raw_claims = data.get("claims", [])
    if not isinstance(raw_claims, list):
        raise InstallerError(
            INSTALL_CLAIMS,
            _document_field_msg(
                path, "claims", f"expected a list, got {type(raw_claims).__name__}"
            ),
        )
    claims: dict[str, Claim] = {}
    for index, raw_record in enumerate(raw_claims):
        claim = _claim_from_raw(path, index, raw_record)
        if claim.path in claims:
            raise InstallerError(
                INSTALL_CLAIMS,
                _record_msg(path, claim.path, f"duplicate claim for '{claim.path}'"),
            )
        claims[claim.path] = claim
    return ClaimsDocument(schema_version=version, claims=claims)


def _claim_from_raw(path: Path, index: int, raw: object) -> Claim:
    """One record: JSON object, every field required, no extras (§1.2)."""
    if not isinstance(raw, dict):
        raise InstallerError(
            INSTALL_CLAIMS, _record_msg(path, f"#{index}", "record is not a JSON object")
        )
    label = (
        raw["path"]
        if isinstance(raw.get("path"), str) and raw["path"]
        else f"#{index}"
    )
    missing = [field for field in _CLAIM_FIELDS if field not in raw]
    if missing:
        raise InstallerError(
            INSTALL_CLAIMS,
            _record_msg(path, label, f"missing required field(s): {', '.join(missing)}"),
        )
    extras = sorted(key for key in raw if key not in _CLAIM_FIELDS)
    if extras:
        raise InstallerError(
            INSTALL_CLAIMS,
            _record_msg(path, label, f"unexpected field(s): {', '.join(extras)}"),
        )
    name = raw["path"]
    if not isinstance(name, str):
        raise InstallerError(INSTALL_CLAIMS, _record_msg(path, label, "path is not a string"))
    try:
        validate_claim_name(name)
    except InstallerError as e:
        raise InstallerError(INSTALL_CLAIMS, _record_msg(path, name, e.message)) from e
    reason = raw["reason"]
    if not isinstance(reason, str) or not reason.strip():
        raise InstallerError(
            INSTALL_CLAIMS, _record_msg(path, name, "reason must be a non-empty string")
        )
    claimed_at = raw["claimed_at"]
    if not isinstance(claimed_at, str):
        raise InstallerError(
            INSTALL_CLAIMS, _record_msg(path, name, "claimed_at is not a string")
        )
    try:
        parsed_at = datetime.fromisoformat(claimed_at)
    except ValueError as e:
        raise InstallerError(
            INSTALL_CLAIMS,
            _record_msg(path, name, f"claimed_at '{claimed_at}' is not parseable ISO-8601"),
        ) from e
    if parsed_at.tzinfo is None or parsed_at.utcoffset() is None:
        raise InstallerError(
            INSTALL_CLAIMS,
            _record_msg(path, name, "claimed_at must carry an explicit UTC offset"),
        )
    ttl_days = raw["ttl_days"]
    if isinstance(ttl_days, bool) or not isinstance(ttl_days, int):
        raise InstallerError(
            INSTALL_CLAIMS, _record_msg(path, name, "ttl_days must be an int (not bool)")
        )
    if not CLAIMS_TTL_MIN <= ttl_days <= CLAIMS_TTL_MAX:
        raise InstallerError(
            INSTALL_CLAIMS,
            _record_msg(
                path,
                name,
                f"ttl_days {ttl_days} outside the [{CLAIMS_TTL_MIN}, {CLAIMS_TTL_MAX}] bound",
            ),
        )
    fingerprint = raw["fingerprint"]
    if not isinstance(fingerprint, str) or not _FINGERPRINT_RE.match(fingerprint):
        raise InstallerError(
            INSTALL_CLAIMS,
            _record_msg(
                path, name, 'fingerprint must be "sha256:" + 64 lowercase hex'
            ),
        )
    return Claim(
        path=name,
        reason=reason,
        claimed_at=claimed_at,
        ttl_days=ttl_days,
        fingerprint=fingerprint,
    )


def load_claims_for_gate() -> ClaimsDocument | None:
    """The engine seam. File absent -> None (fast-path: the caller learns
    'no claims' without any further parsing; behavior byte-for-byte
    today). Present -> load_document() (fail-closed: a defective manifest
    raises INSTALL_CLAIMS here, before any mutation). This is the ONLY
    function the engine calls."""
    path = claims_file_path()
    if not path.exists():
        return None
    return load_document(path)


# ── write discipline (§1.4) ────────────────────────────────────────────────


def _serialize(schema_version: int, claims: list[Claim]) -> bytes:
    doc = {"schema_version": schema_version, "claims": [asdict(c) for c in claims]}
    return (json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode(
        "utf-8"
    )


def _write_document(path: Path, schema_version: int, claims: list[Claim]) -> None:
    # atomic.write_file_atomic mkdirs the parents (~/.config/gcw is created
    # by `claims add` only, never by the gate) + fsync + replace + fsync dir.
    atomic.write_file_atomic(path, _serialize(schema_version, claims))


# ── add-time pipeline (§4.2 — cheapest refutation first, CR-079) ──────────


def prepare_claim(
    *,
    path: str,
    reason: str,
    ttl_days: int,
    state_root: Path,
    now: datetime | None = None,
) -> Claim:
    """§4.2 steps 1-7: schema validation -> target-existence +
    not-engine-content validation -> fingerprint -> duplicate check; the
    record is built but NOT written. The CLI renders it for the confirm
    gate, then calls add_claim (the same validations re-run, then the
    atomic write) — one write path, the pinned add_claim signature."""
    # 1. §1.2 schema (glob / traversal / abs / engine-internal).
    validate_claim_name(path)
    # 2. reason non-empty after strip.
    if not isinstance(reason, str) or not reason.strip():
        raise InstallerError(
            INSTALL_CLAIMS,
            "reason must be a non-empty text - a claim documents foreign territory",
        )
    # 3. ttl bounds.
    if isinstance(ttl_days, bool) or not isinstance(ttl_days, int):
        raise InstallerError(INSTALL_CLAIMS, "ttl_days must be an int")
    if not CLAIMS_TTL_MIN <= ttl_days <= CLAIMS_TTL_MAX:
        raise InstallerError(
            INSTALL_CLAIMS,
            f"ttl_days {ttl_days} outside the [{CLAIMS_TTL_MIN}, {CLAIMS_TTL_MAX}] bound",
        )
    # 4. duplicate check (file absent = no duplicates; overwrite is not a
    #    thing - one writer, one explicit remove-then-add).
    doc_path = claims_file_path()
    if doc_path.exists():
        if path in load_document(doc_path).claims:
            raise InstallerError(
                INSTALL_CLAIMS, f"claim for '{path}' already exists; remove it first"
            )
    # 5. target-existence + not-engine-content validation: the name must
    #    exist as a DIRECTORY inside at least one resolved root-role dir,
    #    and EVERY such occurrence must be non-engine-attributed (claims
    #    document FOREIGN territory; claiming GCW content is forbidden).
    ownership = Ownership.load(Path(state_root) / "ownership.json")
    matches: list[tuple[Path, str, str]] = []  # (root dir, profile key, role)
    for profile_key, roles in _CLAIM_PROFILE_ROOTS.items():
        roots = root_gate._resolve_claim_roots(profile_key)
        for root_dir, role in zip(roots, roles):
            entry = root_dir / path
            if entry.is_dir():
                matches.append((root_dir, profile_key, role))
    if not matches:
        raise InstallerError(
            INSTALL_CLAIMS,
            f"claims document existing foreign territory; nothing named "
            f"'{path}' under any profile root",
        )
    for root_dir, profile_key, role in matches:
        _refuse_engine_content(path, root_dir, profile_key, role, ownership)
    # 6. fingerprint of the sorted-first (by resolve_key) matching dir.
    first_root = min(matches, key=lambda m: resolve_key(m[0]))
    fingerprint = listing_fingerprint(first_root[0] / path)
    # 7. claimed_at (+00:00 spelling) + ttl recorded.
    stamp = now if now is not None else datetime.now(timezone.utc)
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise InstallerError(
            INSTALL_CLAIMS,
            "internal: a naive `now` cannot produce a UTC-offset claimed_at",
        )
    claimed_at = stamp.astimezone(timezone.utc).isoformat()
    return Claim(
        path=path,
        reason=reason,  # recorded verbatim (§1.2)
        claimed_at=claimed_at,
        ttl_days=ttl_days,
        fingerprint=fingerprint,
    )


def _refuse_engine_content(
    name: str, root_dir: Path, profile_key: str, role: str, ownership: Ownership
) -> None:
    """§4.2 step 5: refuse any engine-attributed occurrence of the name —
    native set, signature-shaped, or recorded in the ownership registry at
    or under the path. Marker collision is structurally impossible here:
    markers are files and the target must be a directory (pinned note,
    no extra check)."""
    dclass = root_gate.DIR_CLASSES.get((profile_key, role))
    entry = root_dir / name
    engine_in = f"claims document FOREIGN territory; '{name}' is engine content in {root_dir}; claiming GCW content is forbidden"
    if dclass is not None:
        if name in dclass.native:
            raise InstallerError(INSTALL_CLAIMS, engine_in)
        if root_gate._entry_is_signature(dclass, entry):
            raise InstallerError(INSTALL_CLAIMS, engine_in)
    key = resolve_key(entry)
    for rec_path in ownership.records:
        if rec_path == key or rec_path.startswith(key + "/"):
            raise InstallerError(INSTALL_CLAIMS, engine_in)


def add_claim(
    *,
    path: str,
    reason: str,
    ttl_days: int,
    state_root: Path,
    now: datetime | None = None,
) -> Claim:
    """Add-time pipeline (§4.2): schema validation -> target-existence +
    not-engine-content validation -> fingerprint -> duplicate check ->
    atomic write (mkdir parents). Raises INSTALL_CLAIMS on any refusal."""
    claim = prepare_claim(
        path=path, reason=reason, ttl_days=ttl_days, state_root=state_root, now=now
    )
    doc_path = claims_file_path()
    existing: list[Claim] = []
    schema_version = CLAIMS_SCHEMA_VERSION
    if doc_path.exists():
        doc = load_document(doc_path)
        existing = list(doc.claims.values())  # insertion order preserved
        schema_version = doc.schema_version
    existing.append(claim)  # add appends (§1.4)
    _write_document(doc_path, schema_version, existing)
    return claim


def remove_claim(*, path: str) -> Claim:
    """Load; exact-name lookup (absent -> INSTALL_CLAIMS 'no such claim');
    rewrite without the record (atomic, order preserved). Immediate
    re-arm: the next gate run sees the manifest without the claim."""
    doc_path = claims_file_path()
    if not doc_path.exists():
        raise InstallerError(
            INSTALL_CLAIMS, f"no claims manifest at {doc_path} - nothing to remove"
        )
    doc = load_document(doc_path)
    if path not in doc.claims:
        raise InstallerError(INSTALL_CLAIMS, f"no claim for '{path}'")
    remaining = [c for c in doc.claims.values() if c.path != path]
    _write_document(doc_path, doc.schema_version, remaining)
    return doc.claims[path]

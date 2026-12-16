"""TTL metadata cache for the argv shield registry (no values on disk).

Source of truth: the wave-1 fingerprint sidecar
``~/.local/state/gcw/secrets-boundary/fingerprints.json`` (mode 0600,
written by ``secrets_boundary.registry.build_registry``). The shield cache
mirrors those records under ``~/.local/state/gcw/argv-shield/`` keyed by
the source stat (path + mtime_ns + size) with a TTL
(``GCW_ARGV_SHIELD_TTL``, default 300 s), so the pre-spawn shell hook
costs one small JSON read per call — the < 100 ms budget of wave-2.

Rebuild policy (documented in the module README):

* cache fresh (age <= TTL, same source path) -> served as-is, the source
  is not even stat'ed — that is the fast path;
* cache stale / invalid / corrupt / missing -> parse the sidecar and
  rewrite the cache;
* sidecar missing (and no fresh cache) -> :class:`ShieldError`; rebuilding
  the store is an explicit ``argv_shield rebuild`` /
  ``python3 -m secrets_boundary build`` action, never an implicit heavy
  step inside a guarded command.

The cache file holds fingerprints, labels and lengths only — the same
sensitivity class as the sidecar itself (a 64-bit prefix is
dictionary-attackable for low-entropy values): mode 0600, atomic writes,
never copied off-machine.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import NamedTuple

from .matcher import ShieldError, ShieldIndex

#: Shield state dir (cache only; the source store belongs to wave-1).
STATE_DIR = "~/.local/state/gcw/argv-shield"
CACHE_NAME = "fingerprints-cache.json"
#: v2: records may carry ``kind`` (derived base64/hex fingerprints) and
#: ``first_seen``; a version bump forces one clean re-parse after upgrade.
CACHE_VERSION = 2
#: Default freshness window for the cached fingerprint mirror.
DEFAULT_TTL_S = 300
TTL_ENV = "GCW_ARGV_SHIELD_TTL"

#: Default for matching derived (base64/hex) forms: ON as of v2 — the
#: measured false-positive rate on the clean corpus (770 live /proc argv
#: tokens + 791 synthetic benign tokens vs 138 derived forms of 40
#: synthetic secrets) is 0. Workloads that legitimately pass base64/hex
#: strings can disable matching via GCW_ARGV_SHIELD_DERIVED=0 or the CLI
#: --no-derived flags (a derived hit is a false WARN, never a value leak).
DEFAULT_DERIVED = True
DERIVED_ENV = "GCW_ARGV_SHIELD_DERIVED"

SOURCE_DIR = "~/.local/state/gcw/secrets-boundary"
SOURCE_NAME = "fingerprints.json"


class IndexLoad(NamedTuple):
    """Result of :func:`load_index` (index + provenance, for observability)."""

    index: ShieldIndex
    from_cache: bool
    cache_age_s: float | None
    cache_written: bool | None  # None = cache untouched (fresh path)


def source_path() -> Path:
    """Wave-1 fingerprint sidecar location (HOME-derived, test-friendly)."""
    return Path(SOURCE_DIR).expanduser() / SOURCE_NAME


def cache_path() -> Path:
    """Shield cache location (HOME-derived, test-friendly)."""
    return Path(STATE_DIR).expanduser() / CACHE_NAME


def resolve_ttl(ttl: int | None = None) -> int:
    """Effective TTL in seconds. Explicit argument wins; then
    ``GCW_ARGV_SHIELD_TTL`` (garbage value -> documented default, no crash);
    negatives clamp to 0 (always revalidate)."""
    if ttl is not None:
        return max(0, int(ttl))
    raw = os.environ.get(TTL_ENV)
    if raw is None:
        return DEFAULT_TTL_S
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_TTL_S
    return max(0, value)


def resolve_derived(explicit: bool | None = None) -> bool:
    """Effective derived-form matching flag. Explicit argument wins; then
    ``GCW_ARGV_SHIELD_DERIVED`` (truthy: 1/true/yes/on, falsy: anything
    else); unset -> :data:`DEFAULT_DERIVED`."""
    if explicit is not None:
        return explicit
    raw = os.environ.get(DERIVED_ENV)
    if raw is None:
        return DEFAULT_DERIVED
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _read_cache(path: Path) -> dict | None:
    """Parsed cache document, or None when missing/corrupt/foreign."""
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    try:
        doc = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(doc, dict) or doc.get("version") != CACHE_VERSION:
        return None
    built_at = doc.get("built_at")
    source = doc.get("source")
    records = doc.get("records")
    if not isinstance(built_at, (int, float)) or isinstance(built_at, bool):
        return None
    if (not isinstance(source, dict)
            or not isinstance(source.get("path"), str)
            or not isinstance(source.get("mtime_ns"), int)
            or not isinstance(source.get("size"), int)):
        return None
    if not isinstance(records, list):
        return None
    return doc


def _read_source_records(path: Path) -> list:
    """Records of the wave-1 sidecar; fail-loud on missing/corrupt."""
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError as exc:
        raise ShieldError(
            f"fingerprint store missing: {path} — run "
            "`python3 -m secrets_boundary build` or `python3 -m argv_shield rebuild`"
        ) from exc
    except OSError as exc:
        raise ShieldError(
            f"fingerprint store unreadable: {path} ({exc.__class__.__name__})"
        ) from exc
    try:
        doc = json.loads(raw)
    except ValueError as exc:
        raise ShieldError(
            f"fingerprint store corrupt: {path} — rebuild it"
        ) from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("records"), list):
        raise ShieldError(
            f"fingerprint store malformed: {path} — rebuild it"
        )
    return doc["records"]


def _atomic_write_private(path: Path, data: str) -> None:
    """Atomically (re)write ``path`` with mode 0600 — same discipline as
    ``secrets_boundary.registry._atomic_write_private``: tmp file in the
    same dir, fsync, rename, never a world-readable partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass  # pre-existing dir with other tenants — do not break their modes
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".argv-shield-",
                                    suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise


def _write_cache(path: Path, records: list, source_file: Path, now: float) -> bool:
    """Best-effort cache refresh; a read-only HOME must not break matching."""
    try:
        st = source_file.stat()
    except OSError:
        return False
    payload = {
        "version": CACHE_VERSION,
        "built_at": now,
        "source": {
            "path": str(source_file),
            "mtime_ns": st.st_mtime_ns,
            "size": st.st_size,
        },
        "records": records,
    }
    try:
        _atomic_write_private(path, json.dumps(payload, sort_keys=True))
        return True
    except OSError:
        return False


def load_index(*, ttl: int | None = None, refresh: bool = False,
               cache_file: Path | None = None, source_file: Path | None = None,
               now: float | None = None, derived: bool | None = None) -> IndexLoad:
    """Load the fingerprint index via the TTL cache.

    Raises :class:`ShieldError` when no usable store exists (exit-code 2
    territory for the CLI). ``refresh=True`` skips the cache read entirely
    (used by ``argv_shield rebuild``). ``derived=None`` resolves the
    derived-forms flag from ``GCW_ARGV_SHIELD_DERIVED`` /
    :data:`DEFAULT_DERIVED`; the cache itself stays flag-independent —
    gating happens at match time.
    """
    cache_file = Path(cache_file) if cache_file is not None else cache_path()
    source_file = Path(source_file) if source_file is not None else source_path()
    effective_ttl = resolve_ttl(ttl)
    current = time.time() if now is None else now
    derived_flag = resolve_derived(derived)

    if not refresh:
        doc = _read_cache(cache_file)
        if (doc is not None
                and doc["source"]["path"] == str(source_file)
                and (current - doc["built_at"]) <= effective_ttl):
            index = ShieldIndex.from_records(doc["records"], derived=derived_flag)
            age = max(0.0, current - doc["built_at"])
            return IndexLoad(index=index, from_cache=True, cache_age_s=age,
                             cache_written=None)

    records = _read_source_records(source_file)
    index = ShieldIndex.from_records(records, derived=derived_flag)
    written = _write_cache(cache_file, records, source_file, current)
    return IndexLoad(index=index, from_cache=False, cache_age_s=None,
                     cache_written=written)

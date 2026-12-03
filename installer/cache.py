"""Versioned cross-profile cache (design §5).

Layout (F-15 ratified extension: one cache for all profiles — component
bytes are profile-independent, translation happens at install time):

    <state_root>/cache/
    ├── artifacts/<kind>s/<id>/<version>-<digest12>/   # component tree
    ├── releases/<tag>.zip                 # release reuse (Ф3 contour; spec §8)
    └── index.json                         # provenance

Digest discipline — TWO checks, never one (contract §3/§5):

1. fetch (from the source channel): sha256 of the taken bytes must
   equal the digest recorded at resolve time — for the F2 dev channel
   the digest manifest is the freshly built index itself;
2. restore (cache -> install): the cached tree's digest must equal the
   digest pinned by gcw.lock. A mismatch = cache poisoning -> hard
   DIGEST-MISMATCH -> the caller purges the entry and re-fetches from
   the source (the cache is never trusted by itself).

Paths are built ONLY from re-validated id/version (F-12 happens at the
engine boundary before any cache call).

Eviction (`gcw cache gc`, also auto-threshold; cache lock §4.3):
- versions referenced by the profile's CURRENT lock AND by its lock
  archives (<state>/locks/*, the rollback material) are untouchable;
- the rest: LRU by last_restore, <= max_versions_per_component per
  component and <= max_total_mb total;
- release zips: keep the newest keep_releases tags;
- a version installed in a live profile is never removed even when its
  lock cannot be found (second line of defense behind the mutex).

Seed-hash doctrine (hub-f2-seedhash §5 MUST NOT 1-4): the engine never
reads or writes zcode's official plugin cache (`~/.zcode/cli/plugins/**`)
— this cache is engine-owned territory, disjoint by construction.
"""

from __future__ import annotations

import fcntl
import json
import os
import shutil
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path

from installer.atomic import write_file_atomic
from installer.errors import (
    DIGEST_MISMATCH,
    SPEC_FIELD,
    SPEC_VERSION,
    InstallerError,
)
from installer.index import tree_digest
from installer.lock import load as load_lock

INDEX_VERSION = 1


def _read_tree(dst: Path) -> dict[str, bytes]:
    """All regular files of one artifact dir, keyed by relative posix path."""
    files: dict[str, bytes] = {}
    for f in sorted(Path(dst).rglob("*")):
        if f.is_file() and not f.is_symlink():
            files[f.relative_to(dst).as_posix()] = f.read_bytes()
    return files


@contextmanager
def cache_lock(state_root: Path, *, exclusive: bool):
    """§4.3 cache mutex: writing modes hold LOCK_SH, `cache gc` LOCK_EX —
    the install-vs-eviction race is closed by the kernel, the protected-
    versions rule stays the second line of defense."""
    path = Path(state_root) / "cache.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _slug_guard(kind: str, comp_id: str, version: str) -> None:
    """F-12 echo at the cache boundary: path parts are re-checked."""
    import re

    if kind == "rule":
        return  # rules carry no artifacts
    if not re.match(r"^[a-z0-9][a-z0-9-]*$", comp_id) or len(comp_id) > 64:
        raise InstallerError(
            SPEC_FIELD,
            f"cache: bad id {comp_id!r} for kind {kind} (F-12 boundary)",
        )
    if version and not re.match(r"^\d+\.\d+\.\d+$", version):
        raise InstallerError(
            SPEC_VERSION,
            f"cache: bad version {version!r} (F-12 boundary, strict semver)",
        )


@dataclass
class CacheEntry:
    id: str
    kind: str
    version: str
    digest: str
    fetched_from: str
    fetched_at: str
    generator: str
    last_restore: str = ""


@dataclass
class GcReport:
    removed_versions: list[str] = field(default_factory=list)
    removed_releases: list[str] = field(default_factory=list)
    protected: int = 0
    total_bytes_after: int = 0


class Cache:
    """The versioned artifact store; one instance per state root."""

    def __init__(self, state_root: Path) -> None:
        self.root = Path(state_root) / "cache"
        self.artifacts = self.root / "artifacts"
        self.releases_dir = self.root / "releases"
        self.index_path = self.root / "index.json"

    # -- paths ---------------------------------------------------------------

    def artifact_dir(self, kind: str, comp_id: str, version: str, digest: str) -> Path:
        _slug_guard(kind, comp_id, version)
        return self.artifacts / f"{kind}s" / comp_id / f"{version}-{digest.split(':', 1)[1][:12]}"

    # -- index.json ----------------------------------------------------------

    def _load_index(self) -> dict[str, CacheEntry]:
        try:
            raw = self.index_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        entries: dict[str, CacheEntry] = {}
        for rec in json.loads(raw).get("entries", []):
            e = CacheEntry(
                id=rec["id"],
                kind=rec["kind"],
                version=rec.get("version", ""),
                digest=rec["digest"],
                fetched_from=rec.get("fetched_from", ""),
                fetched_at=rec.get("fetched_at", ""),
                generator=rec.get("generator", ""),
                last_restore=rec.get("last_restore", ""),
            )
            entries[self._key(e.kind, e.id, e.version, e.digest)] = e
        return entries

    def _save_index(self, entries: dict[str, CacheEntry]) -> None:
        payload = {
            "version": INDEX_VERSION,
            "entries": [asdict(e) for e in sorted(entries.values(), key=lambda e: (e.kind, e.id, e.version, e.digest))],
        }
        write_file_atomic(
            self.index_path,
            (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        )

    @staticmethod
    def _key(kind: str, comp_id: str, version: str, digest: str) -> str:
        return f"{kind}:{comp_id}@{version}-{digest}"

    # -- fetch / restore ------------------------------------------------------

    def has(self, *, kind: str, comp_id: str, version: str, digest: str) -> bool:
        """True when the entry is indexed AND its artifact dir exists."""
        entries = self._load_index()
        key = self._key(kind, comp_id, version, digest)
        if key not in entries:
            return False
        return self.artifact_dir(kind, comp_id, version, digest).is_dir()

    def store(self, *, kind: str, comp_id: str, version: str, digest: str,
              files: dict[str, bytes], fetched_from: str) -> Path:
        """Fetch-side entry: verify the taken bytes, then materialize.

        P2-a (review Ф2a): the write goes through a tmp dir + atomic
        rename, so a crash mid-write can never leave a half-written dir
        at the real path; and an ALREADY-present artifact dir is never
        trusted by its existence — its tree is digest-verified first,
        and a diverging dir (crash residue or an orphaned tree) is
        replaced, not skipped. Without this, one bad dir would poison
        the key forever."""
        from installer.index import tree_digest as _td

        actual = _td(files)
        if actual != digest:
            raise InstallerError(
                DIGEST_MISMATCH,
                f"fetch digest mismatch for {kind}:{comp_id}@{version}: "
                f"expected {digest}, source bytes hash {actual} — refusing (supply chain)",
            )
        dst = self.artifact_dir(kind, comp_id, version, digest)
        if dst.is_dir() and _td(_read_tree(dst)) == digest:
            pass  # byte-verified on disk — keep it, refresh the index below
        else:
            if dst.is_dir():
                shutil.rmtree(dst, ignore_errors=True)
            tmp = dst.parent / f".tmp-{dst.name}-{os.getpid()}"
            shutil.rmtree(tmp, ignore_errors=True)
            try:
                tmp.mkdir(parents=True)
                for rel in sorted(files):
                    p = tmp / rel
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(files[rel])
                try:
                    os.replace(tmp, dst)  # atomic publish; dst is absent here
                except OSError:
                    # A concurrent store of the same key won the rename
                    # (writers share LOCK_SH, §4.3): accept its tree when
                    # it verifies, otherwise replace it with ours.
                    if dst.is_dir() and _td(_read_tree(dst)) == digest:
                        shutil.rmtree(tmp, ignore_errors=True)
                    else:
                        shutil.rmtree(dst, ignore_errors=True)
                        os.replace(tmp, dst)
            except Exception:
                shutil.rmtree(tmp, ignore_errors=True)
                raise
        entries = self._load_index()
        key = self._key(kind, comp_id, version, digest)
        entries[key] = CacheEntry(
            id=comp_id,
            kind=kind,
            version=version,
            digest=digest,
            fetched_from=fetched_from,
            fetched_at=_utc_now(),
            generator="gcw-installer/1.0.0",
            last_restore=entries[key].last_restore if key in entries else "",
        )
        self._save_index(entries)
        return dst

    def restore(self, *, kind: str, comp_id: str, version: str, digest: str) -> dict[str, bytes]:
        """Restore-side entry: digest of the CACHED tree must equal the
        pinned digest; anything else is poisoning -> hard error -> the
        caller purges + re-fetches (design §5)."""
        dst = self.artifact_dir(kind, comp_id, version, digest)
        if not dst.is_dir():
            raise InstallerError(
                DIGEST_MISMATCH,
                f"cache miss for {kind}:{comp_id}@{version} ({digest[:19]}…)",
            )
        files = _read_tree(dst)
        actual = tree_digest(files)
        if actual != digest:
            raise InstallerError(
                DIGEST_MISMATCH,
                f"restore digest mismatch for {kind}:{comp_id}@{version}: "
                f"cache carries {actual}, lock pins {digest} — cache poisoned, "
                "purge and re-fetch from the source",
            )
        entries = self._load_index()
        key = self._key(kind, comp_id, version, digest)
        if key in entries:
            entries[key].last_restore = _utc_now()
            self._save_index(entries)
        return files

    def purge(self, *, kind: str, comp_id: str, version: str, digest: str) -> None:
        dst = self.artifact_dir(kind, comp_id, version, digest)
        if dst.is_dir():
            shutil.rmtree(dst, ignore_errors=True)
        entries = self._load_index()
        entries.pop(self._key(kind, comp_id, version, digest), None)
        self._save_index(entries)

    # -- eviction --------------------------------------------------------------

    def protected_keys(self, state_root: Path) -> set[str]:
        """Versions pinned by any current or archived profile lock.

        The archives ARE the rollback material (§7): every lock in
        <state>/locks/ plus every profile's live gcw.lock protects its
        component versions from eviction — a rollback must always find
        its bytes (design §5, «неприкосновенность rollback-версий»).
        """
        protected: set[str] = set()
        state_root = Path(state_root)
        lock_paths: list[Path] = []
        for profile_dir in sorted(state_root.iterdir()) if state_root.is_dir() else []:
            if profile_dir.is_dir():
                lp = profile_dir / "gcw.lock"
                if lp.is_file():
                    lock_paths.append(lp)
                locks = profile_dir / "locks"
                if locks.is_dir():
                    lock_paths.extend(sorted(locks.glob("gcw.lock.*")))
        for lp in lock_paths:
            try:
                data = load_lock(lp)
            except Exception:
                continue  # a corrupt archive must not crash gc; skip it
            for c in data.components:
                if c.kind == "rule" or c.version is None:
                    continue
                protected.add(self._key(c.kind, c.id, c.version, c.digest))
        return protected

    def gc(
        self,
        state_root: Path,
        *,
        max_versions_per_component: int = 20,
        max_total_mb: int = 500,
        keep_releases: int = 3,
    ) -> GcReport:
        """Design §5 eviction policy (caller holds the cache lock, §4.3)."""
        report = GcReport()
        protected = self.protected_keys(state_root)
        entries = self._load_index()

        by_component: dict[tuple[str, str], list[CacheEntry]] = {}
        for key, e in entries.items():
            by_component.setdefault((e.kind, e.id), []).append(e)

        removable: set[str] = set()
        for (kind, comp_id), group in sorted(by_component.items()):
            protected_n = 0
            evictable: list[CacheEntry] = []
            for e in group:
                if self._key(kind, comp_id, e.version, e.digest) in protected:
                    protected_n += 1
                else:
                    evictable.append(e)
            report.protected += protected_n
            evictable.sort(key=lambda e: (e.last_restore or e.fetched_at, e.fetched_at))
            keep_n = max(0, max_versions_per_component - protected_n)
            excess = evictable[: max(0, len(evictable) - keep_n)]
            removable.update(self._key(kind, comp_id, e.version, e.digest) for e in excess)

        # total-size cap over the non-protected remainder (largest last to evict)
        def dir_size(p: Path) -> int:
            return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else 0

        sizes: dict[str, int] = {}
        for key, e in entries.items():
            if key in protected or key in removable:
                continue
            sizes[key] = dir_size(self.artifact_dir(e.kind, e.id, e.version, e.digest))
        total = sum(sizes.values())
        budget = max_total_mb * 1024 * 1024
        if total > budget:
            for key in sorted(sizes, key=lambda k: sizes[k], reverse=True):
                if total <= budget:
                    break
                removable.add(key)
                total -= sizes[key]

        for key in sorted(removable):
            e = entries[key]
            dst = self.artifact_dir(e.kind, e.id, e.version, e.digest)
            if dst.is_dir():
                shutil.rmtree(dst, ignore_errors=True)
            del entries[key]
            report.removed_versions.append(f"{e.kind}:{e.id}@{e.version}")

        # release zips: keep the newest keep_releases (the Ф3 release
        # contour fills this dir; the §7 zip leg and re-installs reuse it)
        if self.releases_dir.is_dir():
            zips = sorted(self.releases_dir.glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
            for old in zips[keep_releases:]:
                old.unlink(missing_ok=True)
                report.removed_releases.append(old.name)

        self._save_index(entries)
        report.total_bytes_after = sum(
            dir_size(self.artifact_dir(e.kind, e.id, e.version, e.digest))
            for e in entries.values()
        )
        return report

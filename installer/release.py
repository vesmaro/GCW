"""Release channel contour (Ф3): fetch -> verify -> unpack -> match -> install.

Implements schemas/digest-manifest-v1.md §4 over `release@<tag>`:

1. FETCH the release object's three assets (`<tag>.zip`,
   `<tag>.zip.sha256`, `<tag>.digest-manifest.json`) via a transport
   (§6: GitHub REST with a Bearer token from the environment; a local
   directory seam for tests and air-gapped installs). Absent release or
   assets = typed RELEASE-FETCH, never a fallback to other bytes.
2. ZIP BYTE GATE: sha256(zip) == manifest.artifacts.zip_sha256 (hard
   DIGEST-MISMATCH, R-03 fetch discipline); the optional `.sha256`
   asset must agree with the manifest pin.
3. UNPACK into a staging tree behind the zip-slip guards (§5): regular
   files/dirs only, no absolute/`..` paths, size cap. The staging tree —
   NOT git — is the byte source of the whole install.
4. INDEX the staging tree with the standard fail-closed build_index.
5. CANON GATE (Г-3 + в.9): the unpacked registry must hash to
   manifest.canon.registry_sha256 and the shipped canon/manifest.json
   pin must match — ANY mismatch REFUSES (RefusedError/PIN-HASH); the
   release channel never downgrades the runtime canon gate to the
   dev-channel warning.
6. MATCH_MANIFEST (§1.3 field-by-field, installer.manifest).
7. INSTALL via the standard §4.1 pipeline over the staging tree; the
   lock records channel: release / release: <tag> /
   repo_sha: manifest.repo_commit; cache provenance `release:<tag>`.

Rollback (spec §7): `rollback --to release@<tag>` reuses steps 1–6 and
runs the standard rollback pipeline with the unpacked zip as the target
epoch's snapshot tree; per-component release bytes also flow into the
§5 cache so later archive rollbacks stay offline.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import stat
import tempfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from installer.cache import Cache
from installer.channel import Channel
from installer.errors import (
    DIGEST_MISMATCH,
    MANIFEST_MISMATCH,
    PIN_HASH,
    RELEASE_FETCH,
    InstallerError,
    RefusedError,
)
from installer.manifest import (
    DigestManifest,
    asset_names,
    match_manifest,
    parse_manifest,
)

DEFAULT_REPO = "Korrnals/GCW"
DEFAULT_API_BASE = "https://api.github.com"
MAX_UNPACK_BYTES = 256 * 1024 * 1024  # spec §5: documented unpack cap

# <tag>.zip.sha256 asset: sha256sum output form "<hex>  <name>".
_SHA_ASSET_RE = re.compile(r"^([0-9a-f]{64})\s+\S.*$")


# ---------------------------------------------------------------------------
# transports (spec §6: the transport locates bytes, it never weakens gates)
# ---------------------------------------------------------------------------

class AssetAbsent(InstallerError):
    """The transport cannot find the named asset (RELEASE-FETCH class).

    Distinct class so OPTIONAL assets (the .sha256 sidecar) can be probed
    without swallowing real transport failures."""

    def __init__(self, message: str) -> None:
        super().__init__(RELEASE_FETCH, message)


class ReleaseTransport:
    """Byte locator for release assets (protocol + factory)."""

    def fetch_asset(self, tag: str, name: str) -> bytes:  # pragma: no cover - protocol
        raise NotImplementedError

    def try_asset(self, tag: str, name: str) -> bytes | None:
        """Optional-asset probe: None only when the asset is ABSENT."""
        try:
            return self.fetch_asset(tag, name)
        except AssetAbsent:
            return None


class LocalDirTransport(ReleaseTransport):
    """Assets live in a filesystem directory (tests / air-gapped installs).

    The verification flow downstream is identical to the network
    transport — this seam changes WHERE bytes come from, never HOW they
    are verified (spec §6)."""

    def __init__(self, base: Path) -> None:
        self.base = Path(base)

    def fetch_asset(self, tag: str, name: str) -> bytes:
        path = self.base / name
        if not path.is_file():
            raise AssetAbsent(f"release asset {name!r} not found in {self.base}")
        return path.read_bytes()


class GitHubTransport(ReleaseTransport):
    """GitHub REST by tag: release object -> assets by name -> bytes.

    Bearer-scheme authorization only (the `gh` CLI is never used here —
    standing owner doctrine: `gh` sends `Authorization: token X` and
    404-ghosts on fine-grained PATs). The token is read from the
    environment by the factory and NEVER logged or echoed."""

    def __init__(self, repo: str, api_base: str, token: str) -> None:
        self.repo = repo
        self.api_base = api_base.rstrip("/")
        self.token = token

    def _request(self, url: str, *, accept: str) -> bytes:
        headers = {"Accept": accept, "User-Agent": "gcw-installer"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(url, headers=headers)  # noqa: S310
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
                return resp.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise AssetAbsent(f"release resource not found: {e.url.split('?')[0]}") from e
            raise InstallerError(
                RELEASE_FETCH,
                f"release fetch failed: HTTP {e.code} from {e.url.split('?')[0]}",
            ) from e
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            raise InstallerError(RELEASE_FETCH, f"release fetch failed: {e}") from e

    def _asset_map(self, tag: str) -> dict[str, str]:
        payload = json.loads(
            self._request(
                f"{self.api_base}/repos/{self.repo}/releases/tags/{tag}",
                accept="application/vnd.github+json",
            ).decode("utf-8")
        )
        assets = payload.get("assets") or []
        mapping: dict[str, str] = {}
        for a in assets:
            name, url = a.get("name"), a.get("url")
            if isinstance(name, str) and isinstance(url, str):
                mapping[name] = url
        if not mapping:
            raise AssetAbsent(f"release {tag!r} of {self.repo} carries no assets")
        return mapping

    def fetch_asset(self, tag: str, name: str) -> bytes:
        mapping = self._asset_map(tag)
        if name not in mapping:
            raise AssetAbsent(
                f"asset {name!r} is not attached to release {tag!r} of {self.repo} "
                f"(attached: {sorted(mapping)})"
            )
        # The API asset URL with Accept: application/octet-stream streams
        # the bytes (browser_download_url would redirect; the API URL is
        # the authenticated path).
        return self._request(mapping[name], accept="application/octet-stream")


def make_default_transport() -> ReleaseTransport:
    """Transport from the environment (spec §6).

    GCW_RELEASE_REPO (default Korrnals/GCW), GCW_RELEASE_TOKEN then
    GH_TOKEN then GITHUB_TOKEN (Bearer scheme), GCW_RELEASE_API_BASE:
    an http(s) base overrides the API host; a FILESYSTEM path (or a
    file:// URL) selects the local-dir transport (tests / air gap)."""
    base = os.environ.get("GCW_RELEASE_API_BASE", "").strip()
    repo = os.environ.get("GCW_RELEASE_REPO", "").strip() or DEFAULT_REPO
    token = ""
    for env in ("GCW_RELEASE_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"):
        value = os.environ.get(env, "").strip()
        if value:
            token = value
            break
    if base:
        local = base[7:] if base.startswith("file://") else base
        if "://" not in base and Path(local).is_dir():
            return LocalDirTransport(Path(local))
    api_base = base or DEFAULT_API_BASE
    if not api_base.startswith("https://"):
        raise InstallerError(
            RELEASE_FETCH,
            f"GCW_RELEASE_API_BASE must be https (got {api_base!r}) — plain-http "
            "release fetches are refused (supply chain)",
        )
    return GitHubTransport(repo=repo, api_base=api_base, token=token)


# ---------------------------------------------------------------------------
# fetch + verify + unpack (spec §4 steps 1–3, §5)
# ---------------------------------------------------------------------------

@dataclass
class ReleaseAssets:
    tag: str
    manifest: DigestManifest
    zip_bytes: bytes
    zip_sha256: str
    sha_asset_hex: str | None  # the <tag>.zip.sha256 pin when the asset exists


def fetch_release_assets(tag: str, transport: ReleaseTransport) -> ReleaseAssets:
    """Download the three assets; parse the manifest; name-check the zip.

    The manifest is fetched FIRST (it names the zip asset); the .sha256
    sidecar is OPTIONAL — a real absence is fine, a PRESENT sidecar that
    disagrees with the manifest pin refuses (§4 step 2: two published
    pins must agree; the channel never picks a side)."""
    _zip_name, sha_name, manifest_name = asset_names(tag)
    try:
        manifest_bytes = transport.fetch_asset(tag, manifest_name)
    except AssetAbsent as e:
        raise InstallerError(
            RELEASE_FETCH,
            f"release {tag!r}: digest manifest {manifest_name!r} is missing — "
            "the release channel refuses releases without a manifest (supply chain)",
        ) from e
    manifest = parse_manifest(manifest_bytes)
    try:
        zip_bytes = transport.fetch_asset(tag, manifest.zip_name)
    except AssetAbsent as e:
        raise InstallerError(
            RELEASE_FETCH,
            f"release {tag!r}: zip asset {manifest.zip_name!r} is missing "
            f"(§4 step 1 — no fallback to other bytes)",
        ) from e
    sha_hex: str | None = None
    raw_sha = transport.try_asset(tag, sha_name)
    if raw_sha is not None:
        first = raw_sha.decode("utf-8", errors="replace").strip().splitlines()
        if first:
            m = _SHA_ASSET_RE.match(first[0].strip())
            if m:
                sha_hex = m.group(1)
    return ReleaseAssets(
        tag=tag, manifest=manifest, zip_bytes=zip_bytes,
        zip_sha256=hashlib.sha256(zip_bytes).hexdigest(), sha_asset_hex=sha_hex,
    )


def verify_zip(assets: ReleaseAssets) -> str:
    """Zip byte gate (§4 step 2): manifest pin, optional sidecar agreement."""
    manifest = assets.manifest
    if assets.zip_sha256 != manifest.zip_sha256:
        raise InstallerError(
            DIGEST_MISMATCH,
            f"release zip digest mismatch for {manifest.zip_name}: manifest pins "
            f"{manifest.zip_sha256}, downloaded bytes hash {assets.zip_sha256} — "
            "refusing (R-03 fetch-side digest arbitration, supply chain)",
        )
    if assets.sha_asset_hex is not None and assets.sha_asset_hex != manifest.zip_sha256:
        raise InstallerError(
            MANIFEST_MISMATCH,
            f"the two published zip pins disagree for {manifest.zip_name}: "
            f"{manifest.zip_name}.sha256 carries {assets.sha_asset_hex}, the digest "
            "manifest pins " + manifest.zip_sha256 + " — refusing (§4 step 2)",
        )
    return assets.zip_sha256


def _safe_member_parts(name: str) -> list[str] | None:
    """Zip-slip guard (§5): None = refuse the member (and the whole zip).

    Regular zip entries only: no absolute paths, no drive letters, no
    '..' segments, no empty first segment; symlinks/specials are refused
    by the caller via external_attr."""
    if not name or name.endswith("/"):
        return []  # explicit directory entry
    if name.startswith(("/", "\\")) or (len(name) > 1 and name[1] == ":"):
        return None
    parts = PurePosixPath(name.replace("\\", "/")).parts
    if not parts or any(p in ("..", ".") for p in parts):
        return None
    if any("\x00" in p for p in parts):
        return None
    return list(parts)


def unpack_zip(zip_bytes: bytes, staging: Path) -> None:
    """Guarded unpack (§5): inspect the WHOLE central directory before any
    byte is written; refuse symlink/hardlink/special members, path
    escapes, and the total-size overflow. Anything not a parseable zip is
    the typed RELEASE-FETCH refusal, never a raw zipfile traceback."""
    try:
        zf_ctx = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as e:
        raise InstallerError(
            RELEASE_FETCH, f"release asset is not a readable zip: {e}"
        ) from e
    with zf_ctx as zf:
        infos = zf.infolist()
        plan: list[tuple[list[str], zipfile.ZipInfo]] = []
        total = 0
        for info in infos:
            mode = (info.external_attr >> 16) & 0o170000
            if mode and stat.S_ISLNK(mode):
                raise InstallerError(
                    RELEASE_FETCH,
                    f"release zip carries a symlink member ({info.filename}) — "
                    "refused (§5 unpack guards)",
                )
            parts = _safe_member_parts(info.filename)
            if parts is None:
                raise InstallerError(
                    RELEASE_FETCH,
                    f"release zip member {info.filename!r} escapes the staging root "
                    "(absolute path, '..' segment or malformed name) — refused (§5)",
                )
            if not parts:
                continue
            if info.file_size > MAX_UNPACK_BYTES or total + info.file_size > MAX_UNPACK_BYTES:
                raise InstallerError(
                    RELEASE_FETCH,
                    f"release zip exceeds the {MAX_UNPACK_BYTES} byte unpack cap "
                    f"(at member {info.filename!r}) — refused (§5)",
                )
            total += info.file_size
            plan.append((parts, info))
        staging.mkdir(parents=True, exist_ok=True)
        root = staging.resolve()
        for parts, info in plan:
            dest = root.joinpath(*parts)
            if not dest.resolve().is_relative_to(root):  # belt + braces under the guards
                raise InstallerError(
                    RELEASE_FETCH,
                    f"release zip member {info.filename!r} resolved outside the "
                    "staging root — refused (§5)",
                )
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(zf.read(info))


# ---------------------------------------------------------------------------
# canon gate (Г-3 + в.9) — rows 9–10 of §1.3
# ---------------------------------------------------------------------------

def canon_gate_release(staging: Path, manifest: DigestManifest) -> None:
    """REFUSED canon gate of the release channel (Г-3, в.9).

    The dev channel keeps the index-time WARNING; on the release channel
    ANY canon divergence refuses BEFORE the plan is even built:
    - sha256(unpacked canon/registry.md) != manifest.canon.registry_sha256
    - sha256(unpacked canon/manifest.json) != manifest.canon.manifest_sha256
    - the shipped canon/manifest.json pin != sha256(unpacked registry)"""
    from installer.errors import RefusedError

    reg = staging / "canon" / "registry.md"
    if not reg.is_file():
        raise RefusedError(
            PIN_HASH,
            f"release {manifest.tag}: canon/registry.md missing from the unpacked "
            "release tree — the canon block cannot be verified (Г-3, fail-closed)",
        )
    reg_sha = hashlib.sha256(reg.read_bytes()).hexdigest()
    if reg_sha != manifest.registry_sha256:
        raise RefusedError(
            PIN_HASH,
            f"Г-3 canon mismatch for release {manifest.tag}: manifest pins registry "
            f"{manifest.registry_sha256}, the unpacked registry hashes {reg_sha} — "
            "REFUSED (в.9: the release channel never downgrades the canon gate "
            "to a warning)",
        )
    man_file = staging / "canon" / "manifest.json"
    if not man_file.is_file():
        raise RefusedError(
            PIN_HASH,
            f"release {manifest.tag}: canon/manifest.json missing from the unpacked "
            "release tree (canon pin unavailable) — REFUSED (fail-closed)",
        )
    man_bytes = man_file.read_bytes()
    man_sha = hashlib.sha256(man_bytes).hexdigest()
    if man_sha != manifest.canon_manifest_sha256:
        raise RefusedError(
            PIN_HASH,
            f"canon manifest file mismatch for release {manifest.tag}: digest "
            f"manifest pins {manifest.canon_manifest_sha256}, unpacked "
            f"canon/manifest.json hashes {man_sha} — REFUSED (§1.3 row 10)",
        )
    try:
        shipped_pin = str(json.loads(man_bytes.decode("utf-8")).get("sha256") or "")
    except (ValueError, UnicodeDecodeError):
        shipped_pin = ""
    if shipped_pin != reg_sha:
        raise RefusedError(
            PIN_HASH,
            f"в.9 release-channel canon gate: shipped canon/manifest.json pin "
            f"({shipped_pin or 'no pin'}) != sha256 of the shipped registry "
            f"({reg_sha}) — REFUSED (the dev channel would warn; release refuses)",
        )


# ---------------------------------------------------------------------------
# prepare + install orchestration (§4 steps 3–7)
# ---------------------------------------------------------------------------

@dataclass
class PreparedRelease:
    """A fetched, zip-verified release plus its unpacked staging tree."""

    tag: str
    manifest: DigestManifest
    zip_sha256: str
    staging: Path
    zip_from_cache: bool  # the zip bytes came from the §5 release reuse slot


def prepare_release(
    tag: str,
    *,
    cache: Cache | None = None,
    transport: ReleaseTransport | None = None,
    staging_root: Path | None = None,
) -> PreparedRelease:
    """Fetch + verify (manifest-first, zip digest gate) and unpack.

    The zip bytes reuse the §5 release slot (<state>/cache/releases/
    <tag>.zip) when their sha256 matches the freshly fetched manifest
    pin; a stale/poisoned cached zip is discarded and re-fetched. The
    staging tree is created under `staging_root` when given (orchestrators
    pass their TemporaryDirectory so cleanup is one-shot), else a fresh
    mkdtemp the caller owns."""
    transport = transport or make_default_transport()
    assets = fetch_release_assets(tag, transport)
    cached_zip: bytes | None = None
    if cache is not None:
        slot = cache.releases_dir / f"{tag}.zip"
        if slot.is_file():
            data = slot.read_bytes()
            if hashlib.sha256(data).hexdigest() == assets.manifest.zip_sha256:
                cached_zip = data
    if cached_zip is not None:
        assets.zip_bytes = cached_zip
        assets.zip_sha256 = hashlib.sha256(cached_zip).hexdigest()
        from_cache = True
    else:
        from_cache = False
    zip_sha = verify_zip(assets)
    if cache is not None and not from_cache:
        _cache_release_zip(cache, tag, assets.zip_bytes)
    staging = Path(
        tempfile.mkdtemp(prefix=f"gcw-release-{tag}-", dir=staging_root)
        if staging_root is not None
        else tempfile.mkdtemp(prefix=f"gcw-release-{tag}-")
    )
    unpack_zip(assets.zip_bytes, staging)
    return PreparedRelease(
        tag=tag, manifest=assets.manifest, zip_sha256=zip_sha,
        staging=staging, zip_from_cache=from_cache,
    )


def _cache_release_zip(cache: Cache, tag: str, zip_bytes: bytes) -> None:
    """Publish the verified zip into the §5 release reuse slot (atomic)."""
    import installer.atomic as atomic

    cache.releases_dir.mkdir(parents=True, exist_ok=True)
    slot = cache.releases_dir / f"{tag}.zip"
    tmp = cache.releases_dir / f".tmp-{tag}.zip-{os.getpid()}"
    try:
        atomic.fsync_write(tmp, zip_bytes)
        os.replace(tmp, slot)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise  # cache-publish failures are real I/O failures: fail loudly


@dataclass
class ReleaseInstall:
    """The release-channel install report (what the CLI renders)."""

    result: object  # resolver.ResolveResult over the staging index
    outcome: object | None  # engine.InstallOutcome; None never (dry-run installs too)
    manifest: DigestManifest
    zip_sha256: str
    zip_from_cache: bool


def install_from_release(
    engine,
    seed,
    *,
    tag: str,
    transport: ReleaseTransport | None = None,
    with_related: bool = False,
    dry_run: bool = False,
    adopt_root: bool = False,
) -> ReleaseInstall:
    """The whole §4 contour for one seed (used by the CLI install mode).

    The install runs through a SECOND Engine bound to the staging tree
    (same profile/targets/state root): the plan, gates, atomic swaps,
    ownership discipline and lock record are the standard pipeline — the
    release contour only re-binds the byte source. `channel: release`,
    `release: <tag>` and `repo_sha: manifest.repo_commit` land in the
    lock; per-component cache provenance is `release:<tag>`."""
    from installer.engine import Engine
    from installer.bundle_matrix import load_repo_matrix
    from installer.resolver import resolve

    state_cache = Cache(engine.state_root)
    with tempfile.TemporaryDirectory(prefix=f"gcw-release-{tag}-install-") as tmp:
        prepared = prepare_release(
            tag, cache=state_cache, transport=transport, staging_root=Path(tmp)
        )
        staging = prepared.staging
        canon_gate_release(staging, prepared.manifest)
        index = _index_staging(staging, tag)
        result = resolve(
            index, seed, channel_spec=f"release@{tag}",
            with_related=with_related, source_root=staging,
            # R2 ([ORG-v2]/S4): the matrix rides the epoch's own bytes when
            # the release tree carries it; absent = the honest fail-open note.
            matrix=load_repo_matrix(staging),
        )
        match_manifest(prepared.manifest, index, result.plan, tag=tag)
        staging_engine = Engine(
            profile=engine.profile,
            source_root=staging,
            state_root=engine.state_root,
            targets=engine.targets,
            repo_canonical=engine.repo_canonical,
            stale_lock_seconds=engine.stale_lock_seconds,
        )
        outcome = staging_engine.install(
            plan=result.plan,
            seed_label=result.requested[0] if result.requested else f"release@{tag}",
            repo_sha=prepared.manifest.repo_commit,  # Ф3: the manifest's provenance
            release_tag=tag,
            dry_run=dry_run,
            adopt_root=adopt_root,  # D-MH1 G1: the same named unlock
        )
        return ReleaseInstall(
            result=result,
            outcome=outcome,
            manifest=prepared.manifest,
            zip_sha256=prepared.zip_sha256,
            zip_from_cache=prepared.zip_from_cache,
        )


def _index_staging(staging: Path, tag: str):
    """build_index over the staging tree + the release provenance stamp
    the resolver demands of release-channel plans."""
    from installer.index import build_index

    index = build_index(staging)
    index.source_epoch = f"release:{tag}"
    return index


def release_channel_of(tag: str) -> Channel:
    """The parsed channel object for `release@<tag>` (annotation helper)."""
    from installer.channel import parse_channel

    return parse_channel(f"release@{tag}")

"""release_assets.py — shared producer-side library for the Ф3 release pipeline.

Contract: schemas/digest-manifest-v1.md (normative) + schemas/
digest-manifest.schema.json (machine, frozen gcw.digest-manifest/1).

Single-source-of-truth discipline:
  - component tree digests are NEVER computed here: every digest comes
    from the engine package shipped in the tree being processed
    (``installer.index.tree_digest`` via :func:`load_payload_engine`) —
    the manifest digest is byte-equal to what ``gcw.lock`` pins only if
    the SAME engine code computed both (spec §2, §4 step 4);
  - asset naming is defined here per spec §1 and cross-checked against
    the engine's own ``installer.manifest.asset_names`` whenever that
    module is importable — divergence fails loud (finding, never silent);
  - the generator stamp (name+version) comes from ``installer.lock.
    GENERATOR`` of the SAME tree (the released installer is the manifest's
    contract authority; spec §9 synchronized-release rule).

Determinism (VG-13 applied to packaging):
  - zip entries sorted by path; fixed mtime (commit time or explicit
    epoch); gmtime used so the bytes do not depend on the machine TZ;
  - stable per-entry metadata (unix create_system, 0644, empty extra).

Secrets: token reads live in :func:`github_token` (env, then the
credential store); nothing in this module prints or logs credential
material, and the Bearer token is attached to API-host requests only —
never to the signed asset URL an API 302 points at.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

MANIFEST_FORMAT = "gcw.digest-manifest/1"
DIGEST_ALGORITHM = "sha256-tree-v1"
GENERATOR_NAME = "gcw-installer"

# zip's DOS date field starts at 1980; anything earlier is unrepresentable.
MIN_ZIP_EPOCH = 315532800  # 1980-01-01T00:00:00Z

# Spec §5: unpacked release size cap (mirrors the engine's unzip guard).
ZIP_UNCOMPRESSED_CAP = 256 * 1024 * 1024

SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
TAG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
REPO_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
LOCK_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")

DEFAULT_RELEASE_REPO = "Korrnals/GCW"  # spec §6 default; GCW_RELEASE_REPO overrides

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]


# ── asset naming (spec §1 — producer-side definition + engine cross-check) ───


def asset_names(tag: str) -> tuple[str, str, str]:
    """The three release assets per spec §1: zip, sidecar, manifest."""
    zip_name = f"{tag}.zip"
    return zip_name, f"{zip_name}.sha256", f"{tag}.digest-manifest.json"


def check_asset_names_seam() -> str:
    """Cross-check the naming seam against the engine, fail loud on drift.

    The engine module (installer.manifest) lands with the consumer lane;
    until then the seam is one-directional and this check is a no-op that
    reports so. Divergence is a FINDING — the pipeline refuses to guess
    which name is right.
    """
    import importlib

    try:
        engine_asset_names = importlib.import_module("installer.manifest").asset_names
    except ImportError:
        return ("asset-naming seam: engine module installer.manifest not importable "
                "in this environment — producer definition (spec §1) is authoritative")
    probe = "v9.9.9-probe"
    mine, theirs = asset_names(probe), engine_asset_names(probe)
    if mine != theirs:
        raise SystemExit(
            f"FATAL — asset-naming divergence producer={mine} engine={theirs}: "
            f"naming is a ratified contract (spec §1), refusing to pick a side")
    return "asset-naming seam: producer == engine (verified)"


# ── digests ──────────────────────────────────────────────────────────────────


def sha256_bytes(data: bytes) -> str:
    """Bare lowercase hex — the sha256sum space (spec §2 rendering rule)."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ── engine-of-the-tree (single source of truth for digests) ─────────────────


def load_payload_engine(root: Path, *, fallback_repo: Path | None = None):
    """Import the engine package FROM the given tree (never from dev code).

    Every digest in a manifest must be computed by the engine version that
    ships in the same tree — otherwise manifest-vs-lock byte equality is a
    coincidence of versions, not a contract. Returns the imported modules
    (index, lock).

    fallback_repo: fixture/dev trees may carry no installer package; then
    the REPO engine is used WITH A LOUD NOTICE. Real release payloads
    always ship installer/ (composition guard in prepare_payload.sh), so
    the fallback never fires on the pipeline path.
    """
    root = root.resolve()
    if not (root / "installer" / "__init__.py").is_file():
        if fallback_repo is None or not (fallback_repo / "installer" / "__init__.py").is_file():
            raise SystemExit(f"FATAL — no installer package in tree: {root}")
        print(f"NOTICE — tree {root} carries no installer package (fixture mode): "
              f"using the dev-repo engine from {fallback_repo} as the digest source",
              file=sys.stderr)
        root = fallback_repo.resolve()
    already = sys.modules.get("installer")
    if already is not None:
        loaded_from = getattr(already, "__file__", "") or ""
        if str(root) not in loaded_from:
            raise SystemExit(
                "FATAL — engine provenance ambiguity: 'installer' already imported "
                f"from {loaded_from}, refusing to mix with tree {root} "
                "(run producer tools as fresh interpreters)")
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    # Staging hygiene: importing the engine must not leave bytecode in the
    # tree being processed. The producer CLIs run under ``python3 -I``,
    # which ignores PYTHONDONTWRITEBYTECODE — this in-process flag is the
    # only switch that holds. It stays set for the rest of the process:
    # payload modules are also imported lazily later (installer.profiles
    # during a contour comparison) and none of those writes may land in a
    # tree that is about to be (or was) zipped.
    sys.dont_write_bytecode = True
    import installer.index as index_mod  # noqa: E402  (imported from `root`)
    import installer.lock as lock_mod  # noqa: E402  (imported from `root`)
    return index_mod, lock_mod


def generator_stamp(lock_mod) -> dict[str, str]:
    """{name, version} from the tree's own installer.lock.GENERATOR."""
    raw = getattr(lock_mod, "GENERATOR", "")
    m = re.match(r"^([A-Za-z0-9-]+)/(\d+\.\d+\.\d+)$", raw)
    if not m:
        raise SystemExit(f"FATAL — engine GENERATOR has unexpected shape: {raw!r}")
    return {"name": m.group(1), "version": m.group(2)}


# ── manifest assembly ────────────────────────────────────────────────────────


def component_entries(index) -> list[dict[str, str]]:
    """components[] per the frozen schema; rules ride the canon block (К-3)."""
    entries: list[dict[str, str]] = []
    for comp in sorted(index.components.values(), key=lambda c: (c.kind, c.id)):
        if comp.kind == "rule":
            continue
        if not comp.version or not SEMVER_RE.match(comp.version):
            raise SystemExit(f"FATAL — component {comp.ref} lacks a semver version "
                             f"(got {comp.version!r}); a release inventories full passports")
        if not LOCK_DIGEST_RE.match(comp.digest):
            raise SystemExit(f"FATAL — component {comp.ref} digest is not a lock digest: {comp.digest!r}")
        entries.append({
            "kind": comp.kind,
            "id": comp.id,
            "version": comp.version,
            "digest": comp.digest,
            "source_path": comp.source_path,
            "carrier": comp.carriers[0] if comp.carriers else comp.source_path,
        })
    if not entries:
        raise SystemExit("FATAL — index produced zero non-rule components; refusing an empty release")
    return entries


def canon_block(payload: Path, index) -> dict[str, Any]:
    """canon{} per spec §3: byte pins + CR count; pin mismatch refuses."""
    registry_path = payload / "canon" / "registry.md"
    canon_json_path = payload / "canon" / "manifest.json"
    if not registry_path.is_file() or not canon_json_path.is_file():
        raise SystemExit("FATAL — payload lacks canon/registry.md or canon/manifest.json: "
                         "a release without its canon epoch is not shippable (spec §1)")
    registry_bytes = registry_path.read_bytes()
    canon_json_bytes = canon_json_path.read_bytes()
    try:
        canon_meta = json.loads(canon_json_bytes.decode("utf-8"))
    except ValueError as e:
        raise SystemExit(f"FATAL — canon/manifest.json is not valid JSON: {e}")
    actual = sha256_bytes(registry_bytes)
    if str(canon_meta.get("sha256", "")) != actual:
        raise SystemExit("FATAL — canon/manifest.json sha256 pin does not match the payload "
                         "registry: the canon gate would REFUSE at install, refusing here")
    n_rules = sum(1 for kind, _ in index.components if kind == "rule")
    return {
        "registry_sha256": actual,
        "manifest_sha256": sha256_bytes(canon_json_bytes),
        "cr_count": n_rules,
        "updated": str(canon_meta.get("updated", "")),
    }


def build_manifest(*, tag: str, commit: str, payload: Path, zip_path: Path,
                   index, lock_mod, created_at: str | None = None) -> dict[str, Any]:
    """Assemble the full gcw.digest-manifest/1 document (chain = nulls).

    ``created_at`` pins the manifest stamp (defect #8, v0.59.0 mirror wave):
    with the wall-clock default the manifest of an otherwise byte-identical
    build differs on every retry, so the attach digest gate read REPLACE
    where it should read SKIP and the GATE 6 "frozen digest manifest" was
    unrepeatable. Callers pass :func:`created_at_from_epoch` of the SAME
    epoch the zip was built with (commit date, or the explicit
    ``--source-date-epoch`` override); the default stays now() for callers
    that carry no epoch (back-compatible, format unchanged — contract v1
    is MAJOR-stable).
    """
    zip_bytes = zip_path.read_bytes()
    entries = component_entries(index)
    manifest: dict[str, Any] = {
        "format": MANIFEST_FORMAT,
        "tag": tag,
        "created_at": created_at if created_at is not None
        else time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "repo_commit": commit,
        "digest_algorithm": DIGEST_ALGORITHM,
        "generator": generator_stamp(lock_mod),
        "artifacts": {
            "zip": zip_path.name,
            "zip_sha256": sha256_bytes(zip_bytes),
        },
        "coverage": {
            "skills": sum(1 for e in entries if e["kind"] == "skill"),
            "agents": sum(1 for e in entries if e["kind"] == "agent"),
            "instructions": sum(1 for e in entries if e["kind"] == "instruction"),
            "prompts": sum(1 for e in entries if e["kind"] == "prompt"),
            "plugins": len(index.plugins),
        },
        "canon": canon_block(payload, index),
        "components": entries,
        "chain": {"previous_tag": None, "previous_manifest_sha256": None},
    }
    return manifest


def manifest_bytes(manifest: dict[str, Any]) -> bytes:
    """Stable rendering: key order = insertion, indent 2, trailing newline."""
    return (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def sidecar_bytes(zip_sha: str, zip_name: str) -> bytes:
    """sha256sum-format line (two spaces) per spec §1."""
    return f"{zip_sha}  {zip_name}\n".encode("utf-8")


# ── GitHub REST transport (CR-007: Bearer scheme; never the `gh` client) ─────
#
# The asset download is a two-hop affair and the hops have different trust:
#   1. the API host — gets the Bearer token;
#   2. the signed asset URL the API 302s to — pre-authenticated by its query
#      string, on ANOTHER host, and must be fetched anonymously.
# urllib's default redirect handler forwards the Authorization header to the
# redirect target, so redirects are never followed implicitly here: the
# 3xx is surfaced to the caller, which decides where the next request goes
# and which headers it may carry.

DEFAULT_TOKEN_FILE = "~/.secrets/gh_token"  # the credential store attach_release_assets.py reads
USER_AGENT = "gcw-release-pipeline (F3 producer)"
REDIRECT_CODES = (301, 302, 303, 307, 308)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Turn a 3xx into an HTTPError instead of following it (see above)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_GITHUB_OPENER = urllib.request.build_opener(_NoRedirect)


def api_base() -> str:
    return os.environ.get("GCW_RELEASE_API_BASE", "https://api.github.com").rstrip("/")


def api_headers(token: str, *, accept: str = "application/vnd.github+json") -> dict[str, str]:
    headers = {"Accept": accept,
               "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"  # CR-007: Bearer scheme only
    return headers


def _safe_url(url: str) -> str:
    """URL without its query — a signed URL's query IS its credential."""
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def github_get(url: str, headers: dict[str, str], timeout: int = 60) -> tuple[int, bytes, str]:
    """GET the API without following redirects: (status, body, Location-or-'').

    Never raises for an HTTP status: a 3xx is returned with its Location
    (not followed), any other error status with its body — the caller owns
    the verdict (404 on a private repo is "no token or no scope", and that
    message must not be a traceback). Only a network failure is a fatal
    here, with the endpoint named (never a token, never a signed query).
    """
    req = urllib.request.Request(url, headers=headers)
    try:
        with _GITHUB_OPENER.open(req, timeout=timeout) as resp:
            return resp.status, resp.read(), ""
    except urllib.error.HTTPError as e:
        location = e.headers.get("Location", "") if e.code in REDIRECT_CODES and e.headers else ""
        body = b"" if e.code in REDIRECT_CODES else e.read()
        e.close()
        return e.code, body, location
    except (urllib.error.URLError, OSError) as e:
        raise SystemExit(f"FATAL — GitHub API unreachable at {_safe_url(url)}: "
                         f"{getattr(e, 'reason', e)}") from None


# ── release-object resolution (single source for every publish-leg actor) ────
#
# Doctrine, proven twice: first attaching v0.49.0 (2026-12-05, recorded in
# attach_release_assets.fetch_release) and then on the live v0.59.0 mirror
# wave. GitHub's ``GET /repos/{repo}/releases/tags/{tag}`` endpoint NEVER
# serves a DRAFT — even to an owner with push it answers 404 while only a
# draft exists. Consequences that the three independent resolvers each hit
# differently: the mirror ``--pre-flip`` verdict leg died on HTTP 404 right
# after VERDICT[mirror-tag] PASS (pre-flip could never pass on the live
# mirror), and ``ensure_release_draft`` treated that 404 as "absent" and
# POSTed a NEW draft on every retry — three orphan drafts on vesmaro/GCW —
# while attach resolved ``matches[0]`` from the list (order not guaranteed),
# so write / check / flip acted on three DIFFERENT objects. One resolver,
# draft-visible, fail-closed on multiplicity; the publish-leg actors
# (attach_release_assets.fetch_release, mirror_release.ensure_release_draft,
# post_tag_verdicts.verdict_publication, post_tag_verdicts.verdict_public_object)
# all go through it. The direct ``/releases/tags/`` reads that remain in the
# tree are published-ONLY predicates by contract and must stay that way — the
# leg never asks the draft question, so a 404 there is the correct refusal:
# mirror_release.private_precheck (K2: only a published private release
# triggers the mirror), fetch_previous_manifest_bytes (the chain hop reads the
# previous, necessarily published release) and the CI poller's anonymous
# public-repo scan. Any leg that must SEE a draft comes here.


class ReleaseResolutionError(Exception):
    """The tag does not resolve to exactly one release object."""


class AmbiguousReleaseError(ReleaseResolutionError):
    """More than one release object carries the tag — a dirty state (draft
    duplicates survive an interrupted/buggy run); sanitize first, never
    resolve by list order."""


class ReleaseLookupError(ReleaseResolutionError):
    """An API answer that is neither a verdict nor an absence (5xx, 403,
    non-JSON) — a transient or a scope problem, retryable by the caller."""


def resolve_release_by_tag(repo: str, tag: str, token: str, *, want_draft: bool = False,
                           http_get=None) -> dict | None:
    """Resolve THE release object for ``tag``: one object, or a named failure.

    Rules (all fail-closed):
      - ``GET /releases/tags/{tag}``: 200 = a PUBLISHED object (drafts are
        never served here — a hit is published truth); 404 = no published
        object, the draft question moves to the list endpoint; any other
        status raises :class:`ReleaseLookupError`.
      - ``GET /releases?per_page=100`` filtered by ``tag_name``: sees
        DRAFTS. 404 here means "nothing visible" (fresh repo / scope edge),
        not an error.
      - candidates are deduplicated by ``id``; MORE THAN ONE object for the
        tag raises :class:`AmbiguousReleaseError` listing the ids —
        ``sanitize before rerun``, never ``matches[0]``.
      - ``want_draft``: a single PUBLISHED candidate comes back with
        ``already_published: True`` — the resume signal (the flip already
        ran; the caller skips its write legs instead of inventing a draft).

    Returns the release JSON dict (``id``/``draft``/``tag_name``/``assets``…)
    or ``None`` when no object exists. ``http_get(url, headers) ->
    (status, body, location)`` is the transport seam: defaults to
    :func:`github_get`; attach_release_assets injects its own retry policy.
    The Bearer token rides the API host only (CR-007 transport as everywhere
    in this module).
    """
    get = http_get or github_get
    headers = api_headers(token)
    api = api_base()
    candidates: dict[int, dict] = {}

    status, body, _ = get(f"{api}/repos/{repo}/releases/tags/{tag}", headers)
    if status == 200:
        try:
            obj = json.loads(body)
        except ValueError:
            raise ReleaseLookupError(f"release tag lookup {repo}/{tag} returned a non-JSON body") from None
        if isinstance(obj, dict) and obj.get("tag_name") == tag and obj.get("id") is not None:
            candidates[obj["id"]] = obj
    elif status != 404:
        raise ReleaseLookupError(f"release tag lookup {repo}/{tag} answered HTTP {status}")

    status, body, _ = get(f"{api}/repos/{repo}/releases?per_page=100", headers)
    if status == 200:
        try:
            docs = json.loads(body)
        except ValueError:
            raise ReleaseLookupError(f"release list for {repo} returned a non-JSON body") from None
        if not isinstance(docs, list):
            raise ReleaseLookupError(f"release list for {repo} returned a non-list body")
        for obj in docs:
            if isinstance(obj, dict) and obj.get("tag_name") == tag and obj.get("id") is not None:
                candidates.setdefault(obj["id"], obj)
    elif status != 404:
        raise ReleaseLookupError(f"release list for {repo} answered HTTP {status}")

    if len(candidates) > 1:
        ids = ", ".join(str(i) for i in sorted(candidates))
        raise AmbiguousReleaseError(
            f"multiple release objects for {tag} in {repo} (ids: {ids}) — "
            "sanitize before rerun: the publish leg converges on ONE object, "
            "never on list order")
    if not candidates:
        return None
    release = next(iter(candidates.values()))
    if want_draft and not release.get("draft"):
        release = {**release, "already_published": True}
    return release


def created_at_from_epoch(epoch: int) -> str:
    """The manifest ``created_at`` for a fixed epoch — same gmtime rendering
    as the zip's fixed mtime, so neither the machine TZ nor the wall clock
    can move it (reproducibility, defect #8)."""
    if epoch < MIN_ZIP_EPOCH:
        raise SystemExit(f"FATAL — created_at epoch {epoch} predates the 1980 floor; "
                         "same guard as the zip epoch")
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def anonymous_get(url: str, timeout: int = 60) -> tuple[int, bytes]:
    """GET a pre-authenticated (signed) URL. Takes no headers on purpose:
    nothing that could carry a credential is ever attached to this hop."""
    req = urllib.request.Request(url, headers={"Accept": "application/octet-stream",
                                               "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, OSError) as e:
        raise SystemExit(f"FATAL — signed download URL unreachable at {_safe_url(url)}: "
                         f"{getattr(e, 'reason', e)}") from None


# ── chain provenance (spec §3 chain; transport per spec §6) ──────────────────


def github_request(url: str, *, method: str, body: bytes, headers: dict[str, str],
                   timeout: int = 60) -> tuple[int, bytes]:
    """Write-side API call over the NO-REDIRECT opener (same transport contract as
    github_get: the Bearer header is attached to the API host only — a 302 must
    never carry it to the redirect target). Returns (status, body); 3xx raises —
    API writes do not redirect in well-formed flows."""
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with _GITHUB_OPENER.open(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def github_token() -> str:
    """The release token, never printed.

    Spec §6 order first — GCW_RELEASE_TOKEN > GH_TOKEN > GITHUB_TOKEN —
    then the credential store (``GH_TOKEN_FILE``, default
    ``~/.secrets/gh_token``): the same store attach_release_assets.py reads,
    so a desk that authenticates the attach step authenticates the chain
    fetch too.
    """
    for var in ("GCW_RELEASE_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"):
        tok = os.environ.get(var, "")
        if tok.strip():
            return tok.strip()
    tf = Path(os.path.expanduser(os.environ.get("GH_TOKEN_FILE") or DEFAULT_TOKEN_FILE))
    try:
        return tf.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return ""


def fetch_previous_manifest_bytes(repo: str, tag: str, token: str) -> bytes:
    """Download ``<tag>.digest-manifest.json`` from the release object.

    Spec §6: the `gh` client is never used; a missing release or asset is a
    hard failure — the chain is provenance, it is never guessed.

    Transport — the API asset URL, as attach_release_assets.py does it:

      1. ``GET /repos/{repo}/releases/tags/{tag}``  → release JSON: asset
         id + the asset's ``digest`` field;
      2. ``GET /repos/{repo}/releases/assets/{id}`` with
         ``Accept: application/octet-stream`` → ``302`` to a signed URL;
      3. ``GET <signed URL>`` — anonymously (no Bearer token on this hop).

    ``browser_download_url`` is deliberately NOT used: on a private repo it
    answers 404 even with a token (it wants a browser session) — that was
    the defect that made ``--chain-previous-tag`` unusable without
    ``--chain-from``.

    Integrity: the bytes must match the asset's ``digest`` when GitHub
    publishes one, and must BE the ``gcw.digest-manifest/1`` document of
    ``tag`` — a chain is never built from a wrong or foreign body.
    """
    api = api_base()
    status, body, _ = github_get(f"{api}/repos/{repo}/releases/tags/{tag}", api_headers(token))
    if status != 200:
        raise SystemExit(f"FATAL — cannot resolve release {tag} in {repo}: HTTP {status}"
                         + ("" if token else " (no release token: set GCW_RELEASE_TOKEN or GH_TOKEN, "
                                              "or provide the credential store file)"))
    try:
        release = json.loads(body)
    except ValueError:
        raise SystemExit(f"FATAL — release lookup for {tag} in {repo} returned a non-JSON body") from None
    want = asset_names(tag)[2]
    asset = next((a for a in release.get("assets", []) if a.get("name") == want), None)
    if asset is None or not asset.get("id"):
        raise SystemExit(f"FATAL — release {tag} in {repo} carries no {want} asset; "
                         f"the chain cannot be built from a guess")

    status, data, location = github_get(
        f"{api}/repos/{repo}/releases/assets/{asset['id']}",
        api_headers(token, accept="application/octet-stream"), timeout=120)
    if status == 200:
        pass                                            # served directly, no redirect
    elif status in REDIRECT_CODES and location:
        if urllib.parse.urlsplit(location).scheme not in ("http", "https"):
            raise SystemExit(f"FATAL — asset API redirected {want} to a non-HTTP URL; refusing")
        status, data = anonymous_get(location, timeout=120)   # signed URL: anonymous hop
        if status != 200:
            raise SystemExit(f"FATAL — signed download URL for {want} answered HTTP {status}")
    else:
        raise SystemExit(f"FATAL — asset API for {want} in {repo} answered HTTP {status}")

    expected = str(asset.get("digest") or "")
    actual = f"sha256:{sha256_bytes(data)}"
    if expected and expected != actual:
        raise SystemExit(f"FATAL — {want}: downloaded bytes sha256 {actual[7:19]}… != asset digest "
                         f"{expected[7:19]}… ; refusing to chain")
    try:
        doc = json.loads(data)
    except ValueError:
        raise SystemExit(f"FATAL — {want} fetched from {repo} is not JSON; refusing to chain") from None
    if not isinstance(doc, dict) or doc.get("format") != MANIFEST_FORMAT or doc.get("tag") != tag:
        raise SystemExit(f"FATAL — {want} fetched from {repo} is not the {MANIFEST_FORMAT} "
                         f"manifest of {tag}; refusing to chain")
    return data


def resolve_chain(*, chain_from: Path | None, previous_tag: str | None,
                  chain_repo: str | None) -> dict[str, Any]:
    """chain{previous_tag, previous_manifest_sha256}; nulls on the first release.

    --chain-from: local copy of the previous manifest; the previous tag is
    taken from the explicit label or derived from the file's own ``tag``
    field. --chain-previous-tag without a file: REST fetch (spec §6).
    """
    if chain_from is None and previous_tag is None:
        return {"previous_tag": None, "previous_manifest_sha256": None}
    if previous_tag is not None and not TAG_RE.match(previous_tag):
        raise SystemExit(f"FATAL — malformed previous tag {previous_tag!r}")
    if chain_from is not None:
        data = chain_from.read_bytes()
        label = previous_tag
        if not label:
            try:
                label = str(json.loads(data).get("tag", ""))
            except ValueError:
                label = ""
            if not label:
                raise SystemExit(f"FATAL — chain file {chain_from} carries no tag field; "
                                 f"pass --chain-previous-tag explicitly")
        return {"previous_tag": label, "previous_manifest_sha256": sha256_bytes(data)}
    repo = chain_repo or os.environ.get("GCW_RELEASE_REPO") or DEFAULT_RELEASE_REPO
    token = github_token()
    data = fetch_previous_manifest_bytes(repo, previous_tag, token)  # type: ignore[arg-type]
    return {"previous_tag": previous_tag, "previous_manifest_sha256": sha256_bytes(data)}


# ── deterministic zip (VG-13 applied to packaging) ───────────────────────────


def resolve_zip_epoch(commit: str, repo_root: Path, override: int | None) -> int:
    """Fixed zip mtime epoch: explicit override, else the commit's time."""
    if override is not None:
        epoch = override
    else:
        try:
            out = subprocess.run(
                ["git", "-C", str(repo_root), "log", "-1", "--format=%ct", commit],
                capture_output=True, text=True, check=True, timeout=30)
            epoch = int(out.stdout.strip())
        except (subprocess.CalledProcessError, ValueError, OSError) as e:
            raise SystemExit(f"FATAL — cannot resolve commit time for {commit} in "
                             f"{repo_root} ({e}); pass --source-date-epoch explicitly "
                             "(fixture runs must pin the epoch)")
    if epoch < MIN_ZIP_EPOCH:
        raise SystemExit(f"FATAL — epoch {epoch} predates the zip date floor "
                         f"({MIN_ZIP_EPOCH}); pick a representable fixed time")
    return epoch


def find_bytecode(root: Path) -> list[str]:
    """Staging hygiene probe: bytecode cache entries under ``root``.

    Sorted root-relative names of ``__pycache__/`` directories and
    ``*.pyc`` / ``*.pyo`` files. Bytecode is build noise, never payload:
    a zip rebuilt from a staging tree the engine was imported from would
    ship it (extra members, a different sha256 — the VG-13 double-build
    property broken).
    """
    root = root.resolve()
    hits: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        here = Path(dirpath)
        rel = here.relative_to(root).as_posix()
        prefix = "" if rel == "." else rel + "/"
        if here.name == "__pycache__":
            hits.append(f"{prefix[:-1]}/")
            dirnames[:] = []  # counted as a whole; do not descend
            continue
        dirnames.sort()
        for name in sorted(filenames):
            if name.endswith((".pyc", ".pyo")):
                hits.append(prefix + name)
    return sorted(hits)


def write_zip(payload: Path, zip_path: Path, epoch: int) -> list[str]:
    """Deterministic zip of payload; returns the sorted member list.

    Sorted paths, gmtime-based fixed mtime, fixed unix metadata, empty
    extra fields — same payload + same epoch rebuilds byte-identically
    (test: double build == byte equality).

    Refuses a staging tree that carries bytecode cache: see
    :func:`find_bytecode`.
    """
    import zipfile

    payload = payload.resolve()
    junk = find_bytecode(payload)
    if junk:
        raise SystemExit(
            f"FATAL — staging {payload} carries bytecode cache ({len(junk)} entry(ies), "
            f"e.g. {', '.join(junk[:3])}): bytecode is build noise, never payload — "
            "re-cut the payload (prepare_payload.sh); a zip built from this tree "
            "would not rebuild byte-identically (VG-13)")
    files = sorted(p for p in payload.rglob("*") if p.is_file() and not p.is_symlink())
    if not files:
        raise SystemExit(f"FATAL — payload {payload} has no files; refusing an empty release")
    symlinks = [p for p in payload.rglob("*") if p.is_symlink()]
    if symlinks:
        raise SystemExit("FATAL — payload carries symlinks; spec §5 forbids symlink "
                         f"members in release zips: {symlinks[:3]}")
    fixed_date = time.gmtime(epoch)[:6]
    members: list[str] = []
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9) as zf:
        for p in files:
            rel = p.relative_to(payload).as_posix()
            zi = zipfile.ZipInfo(rel, date_time=fixed_date)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3  # unix
            zi.external_attr = (0o644 & 0xFFFF) << 16
            zi.extra = b""
            zi.comment = b""
            zf.writestr(zi, p.read_bytes())
            members.append(rel)
    return members


# ── guarded unpack (spec §5 producer-side mirror) ────────────────────────────


def unpack_zip(zip_path: Path, dest: Path) -> list[str]:
    """Unpack with the §5 zip-slip guards; returns sorted member names.

    Nothing is written before the whole central directory passes the
    guards: regular file entries only, no symlink/hardlink members, no
    absolute paths or '..' segments, no duplicate names, total
    uncompressed size under the documented cap.
    """
    import zipfile

    todo: list[tuple[str, zipfile.ZipInfo]] = []
    with zipfile.ZipFile(zip_path) as zf:
        total = 0
        seen: set[str] = set()
        for zi in zf.infolist():
            name = zi.filename
            if name in seen:
                raise SystemExit(f"FATAL — duplicate zip member: {name}")
            seen.add(name)
            if name.endswith("/"):
                continue  # directory entry — nothing to write
            posix = name.replace("\\", "/")
            parts = posix.split("/")
            if posix.startswith("/") or (len(parts[0]) == 2 and parts[0][1] == ":"):
                raise SystemExit(f"FATAL — absolute path in zip: {name}")
            if any(seg == ".." for seg in parts):
                raise SystemExit(f"FATAL — '..' segment in zip member: {name}")
            mode = (zi.external_attr >> 16) & 0o170000
            if mode == 0o120000:  # S_IFLNK
                raise SystemExit(f"FATAL — symlink member in zip: {name}")
            if zi.flag_bits & 0x1:
                raise SystemExit(f"FATAL — encrypted member in zip: {name}")
            total += zi.file_size
            if total > ZIP_UNCOMPRESSED_CAP:
                raise SystemExit("FATAL — uncompressed size past the documented cap "
                                 f"({ZIP_UNCOMPRESSED_CAP} bytes); refusing whole zip")
            todo.append((posix, zi))
        for posix, zi in todo:
            target = dest / posix
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(zi))
    return sorted(p for p, _ in todo)


# ── validation: jsonschema when present, stdlib structural otherwise ─────────


def structural_validate(data: Any, schema: dict, path: str = "$") -> list[str]:
    """Validate the draft-07 subset the frozen schema uses; stdlib only.

    Covers: type, const, enum, required, properties, additionalProperties,
    items, pattern, minLength/maxLength, minimum, anyOf. Enough for
    schemas/digest-manifest.schema.json by construction; the CI suite
    additionally runs the full jsonschema validator.
    """
    errors: list[str] = []

    def fail(msg: str) -> None:
        errors.append(f"{path}: {msg}")

    def type_ok(value: Any, t: str) -> bool:
        return {
            "object": lambda v: isinstance(v, dict),
            "array": lambda v: isinstance(v, list),
            "string": lambda v: isinstance(v, str),
            "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
            "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
            "boolean": lambda v: isinstance(v, bool),
            "null": lambda v: v is None,
        }.get(t, lambda v: True)(value)

    t = schema.get("type")
    if isinstance(t, str) and not type_ok(data, t):
        fail(f"expected type {t}, got {type(data).__name__}")
        return errors
    if "const" in schema and data != schema["const"]:
        fail(f"expected const {schema['const']!r}, got {data!r}")
    if "enum" in schema and data not in schema["enum"]:
        fail(f"{data!r} not in enum {schema['enum']!r}")
    if isinstance(data, str):
        if "pattern" in schema and not re.search(schema["pattern"], data):
            fail(f"{data!r} does not match pattern {schema['pattern']!r}")
        if "minLength" in schema and len(data) < schema["minLength"]:
            fail(f"shorter than minLength={schema['minLength']}")
        if "maxLength" in schema and len(data) > schema["maxLength"]:
            fail(f"longer than maxLength={schema['maxLength']}")
    if isinstance(data, int) and not isinstance(data, bool) and "minimum" in schema:
        if data < schema["minimum"]:
            fail(f"below minimum={schema['minimum']}")
    if isinstance(data, dict):
        for key in schema.get("required", []):
            if key not in data:
                fail(f"missing required property {key!r}")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in sorted(set(data) - set(props)):
                fail(f"additional property {key!r} not allowed")
        for key, sub in props.items():
            if key in data:
                errors.extend(structural_validate(data[key], sub, f"{path}.{key}"))
    if isinstance(data, list) and isinstance(schema.get("items"), dict):
        for i, item in enumerate(data):
            errors.extend(structural_validate(item, schema["items"], f"{path}[{i}]"))
    if "anyOf" in schema:
        if not any(not structural_validate(data, sub, path) for sub in schema["anyOf"]):
            fail("does not match any anyOf branch")
    return errors


def load_schema(repo_root: Path) -> dict:
    return json.loads((repo_root / "schemas" / "digest-manifest.schema.json").read_text())


def structural_only() -> bool:
    """True when jsonschema is unavailable (stdlib-only job environment)."""
    try:
        import jsonschema  # noqa: F401
        return False
    except ImportError:
        return True


def validate_manifest_document(manifest: dict, repo_root: Path) -> list[str]:
    """Full validation: jsonschema when importable, else the structural
    validator; both against the SAME frozen machine contract. Returns the
    error list (empty = valid)."""
    schema = load_schema(repo_root)
    errors: list[str] = []
    try:
        import jsonschema  # noqa: F401
        have = True
    except ImportError:
        have = False
    if have:
        import jsonschema
        try:
            jsonschema.validate(manifest, schema)
        except jsonschema.ValidationError as e:
            errors.append(f"{e.json_path}: {e.message}")
        except jsonschema.SchemaError as e:
            errors.append(f"schema itself invalid: {e.message}")
        return errors
    errs = structural_validate(manifest, schema)
    return errs


# ── contour verification (§1.3 producer-side mirror; engine of the tree) ────


def compare_manifest_to_tree(manifest: dict, tree_root: Path) -> list[str]:
    """Field-by-field §1.3 comparison of a manifest against a tree.

    The tree's OWN engine package computes the digests (single source of
    truth; spec §2/§4). Rules ride the canon block (К-3, row 7). Returns
    the refusal list (empty = intact).
    """
    errors: list[str] = []
    index_mod, lock_mod = load_payload_engine(tree_root, fallback_repo=REPO_ROOT)
    index = index_mod.build_index(tree_root)

    entries = component_entries(index)
    actual = {(e["kind"], e["id"]): e for e in entries}
    claimed = {(c["kind"], c["id"]): c for c in manifest.get("components", [])}
    if len(claimed) != len(manifest.get("components", [])):
        errors.append("MANIFEST-MISMATCH: duplicate (kind,id) entries in components[]")

    for key, comp in sorted(claimed.items()):
        where = f"{comp['kind']}:{comp['id']}"
        live = actual.get(key)
        if live is None:
            errors.append(f"MANIFEST-MISMATCH: {where} absent from the unpacked tree (row 3)")
            continue
        if comp["version"] != live["version"]:
            errors.append(f"MANIFEST-MISMATCH: {where} version {comp['version']} != "
                          f"tree {live['version']} (row 4)")
        if comp["digest"] != live["digest"]:
            errors.append(f"DIGEST-MISMATCH: {where} digest {comp['digest'][:19]}… != "
                          f"tree {live['digest'][:19]}… (row 5)")
        if comp["source_path"] != live["source_path"]:
            errors.append(f"MANIFEST-MISMATCH: {where} source_path {comp['source_path']} != "
                          f"tree {live['source_path']} (row 6)")

    extra = sorted(set(actual) - set(claimed))
    if extra:
        head = ", ".join(f"{k}:{i}" for k, i in extra[:5])
        errors.append(f"MANIFEST-MISMATCH: {len(extra)} tree components not covered by "
                      f"components[] (e.g. {head})")

    # Canon block (rows 7, 9-11) — REFUSED-grade pins on the release channel.
    canon = manifest.get("canon", {})
    registry_path = tree_root / "canon" / "registry.md"
    canon_json_path = tree_root / "canon" / "manifest.json"
    if not registry_path.is_file() or not canon_json_path.is_file():
        errors.append("PIN-HASH: unpacked tree lacks canon/registry.md or canon/manifest.json")
    else:
        reg_sha = sha256_file(registry_path)
        if canon.get("registry_sha256") != reg_sha:
            errors.append(f"PIN-HASH: canon.registry_sha256 {str(canon.get('registry_sha256'))[:19]}… "
                          f"!= unpacked registry {reg_sha[:19]}… (row 9, REFUSED)")
        man_sha = sha256_file(canon_json_path)
        if canon.get("manifest_sha256") != man_sha:
            errors.append(f"PIN-HASH: canon.manifest_sha256 mismatch against unpacked "
                          f"canon/manifest.json (row 10, REFUSED)")
        pin = ""
        try:
            pin = str(json.loads(canon_json_path.read_text()).get("sha256", ""))
        except ValueError:
            errors.append("PIN-HASH: unpacked canon/manifest.json is not valid JSON")
        if pin and pin != reg_sha:
            errors.append("PIN-HASH: unpacked canon/manifest.json pin != unpacked registry "
                          "(row 10, REFUSED)")
        n_rules = sum(1 for kind, _ in index.components if kind == "rule")
        if canon.get("cr_count") != n_rules:
            errors.append(f"MANIFEST-MISMATCH: canon.cr_count {canon.get('cr_count')} != "
                          f"unpacked registry {n_rules} (row 11)")
    for kind, comp_id in claimed:
        if kind == "rule":
            errors.append("MANIFEST-MISMATCH: kind=rule in components[] — rules ride the "
                          "canon block (row 7)")
    return errors


def verify_release_assets(*, manifest_path: Path, zip_path: Path,
                          sha_path: Path | None = None,
                          expected_tag: str | None = None) -> list[str]:
    """The full producer-side contour on the three assets (spec §4 mirror).

    1. schema validation (frozen machine contract);
    2. zip byte gate: sha256(zip) == artifacts.zip_sha256 (row R-03);
    3. sidecar agreement when present (two published pins may never
       disagree — the channel never picks a side);
    4. tag equality when expected_tag given (row 1);
    5. guarded unpack, then the field-by-field §1.3 comparison against
       the UNPACKED tree (rows 3-7, 9-11) with the released engine.
    """
    errors: list[str] = []
    try:
        manifest = json.loads(manifest_path.read_text())
    except (OSError, ValueError) as e:
        return [f"manifest unreadable: {e}"]

    errors.extend(validate_manifest_document(manifest, REPO_ROOT))

    if not zip_path.is_file():
        errors.append(f"zip not found: {zip_path}")
        return errors
    zip_sha = sha256_file(zip_path)
    pin = str(manifest.get("artifacts", {}).get("zip_sha256", ""))
    if pin != zip_sha:
        errors.append(f"DIGEST-MISMATCH: zip byte gate — manifest pin {pin[:19]}… != "
                      f"actual zip {zip_sha[:19]}… (spec §4 step 2)")
    if sha_path is not None:
        if not sha_path.is_file():
            errors.append(f"sidecar not found: {sha_path}")
        else:
            parts = sha_path.read_text().split()
            if len(parts) != 2 or parts[1] != zip_path.name or parts[0] != zip_sha:
                errors.append("DIGEST-MISMATCH: .sha256 sidecar disagrees with the actual zip "
                              "bytes or the manifest pin — the channel never picks a side")
    if expected_tag is not None and manifest.get("tag") != expected_tag:
        errors.append(f"MANIFEST-MISMATCH: tag {manifest.get('tag')!r} != requested "
                      f"{expected_tag!r} (row 1)")

    if pin == zip_sha:  # only meaningful to unpack when the byte gate passed
        import tempfile
        with tempfile.TemporaryDirectory(prefix="gcw-contour.") as td:
            unpacked = Path(td) / "tree"
            unpacked.mkdir()
            try:
                unpack_zip(zip_path, unpacked)
            except SystemExit as e:
                errors.append(f"UNPACK-REFUSED: {e}")
                return errors
            errors.extend(compare_manifest_to_tree(manifest, unpacked))
    return errors

"""Digest manifest `gcw.digest-manifest/1` — parse + field-by-field match.

Normative text: schemas/digest-manifest-v1.md (the frozen GWS proposal);
the machine contract is schemas/digest-manifest.schema.json (draft-07).
This module is the installer-side single reader of that contract:

- ``parse_manifest`` — strict shape parse (the schema, enforced without a
  jsonschema dependency so the engine stays stdlib-only). The format
  tag's MAJOR is the only versioning surface: an unknown major refuses
  (``MANIFEST-FORMAT``), never best-effort parses.
- ``match_manifest`` — the §1.3 field-by-field verification of the
  manifest against the UNPACKED release staging tree and THIS install's
  plan. Every row is a typed refusal; nothing degrades to a warning.
- ``lock_components_from_manifest`` — the synthetic target lock records
  for ``rollback --to release@<tag>`` (the manifest IS the target epoch's
  inventory).

Digest rendering (spec §2): tree digests carry the engine lock-digest
prefix ``sha256:<hex>``; RAW byte digests (zip/canon/chain) are bare
lowercase hex. The tree formula itself lives in installer.index
(``tree_digest``) — one implementation, many readers.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from installer.errors import (
    DIGEST_MISMATCH,
    MANIFEST_FORMAT,
    MANIFEST_MISMATCH,
    InstallerError,
    RefusedError,
)

if TYPE_CHECKING:  # pragma: no cover
    from installer.index import SourceIndex
    from installer.lock import LockComponent
    from installer.plan import PlanStep

MANIFEST_FORMAT_MAJOR = 1
# NOTE: named DIGEST_MANIFEST_FORMAT (not MANIFEST_FORMAT) so the module
# never shadows the MANIFEST-FORMAT error-code import from errors.py.
DIGEST_MANIFEST_FORMAT = f"gcw.digest-manifest/{MANIFEST_FORMAT_MAJOR}"

# sha256-tree-v1 (spec §2): file = sha256(bytes); dir = sha256 over the
# sorted "<hex>  <relpath>\n" list. Tree digests render with the engine
# prefix; raw byte digests are bare hex (regexes enforce both forms).
_TREE_DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_RAW_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_TAG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
# Repo-relative carrier paths may start with a dot (legacy .github/...
# carriers, spec §8.2); '..' as a PATH SEGMENT is rejected in code below
# (clearer failure than a lookahead regex).
_RELPATH_RE = re.compile(r"^[A-Za-z0-9._][A-Za-z0-9/._-]*$")
_REPO_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
_COMPONENT_KINDS = ("skill", "instruction", "agent", "prompt")
_CR_SECTION_RE = re.compile(r"^### (CR-\d+)\s*$", re.M)


def asset_names(tag: str) -> tuple[str, str, str]:
    """The three release assets (proposal §2): zip, zip.sha256, manifest."""
    return (f"{tag}.zip", f"{tag}.zip.sha256", f"{tag}.digest-manifest.json")


@dataclass(frozen=True)
class ManifestComponent:
    """One components[] entry (schema: kind/id/version/digest/source_path/carrier)."""

    kind: str
    id: str
    version: str
    digest: str
    source_path: str
    carrier: str


@dataclass(frozen=True)
class DigestManifest:
    """The parsed digest manifest (schema-frozen fields, Ф3)."""

    tag: str
    created_at: str
    repo_commit: str
    generator_name: str
    generator_version: str
    zip_name: str
    zip_sha256: str
    registry_sha256: str
    canon_manifest_sha256: str
    cr_count: int
    canon_updated: str
    components: tuple[ManifestComponent, ...]
    previous_tag: str | None = None
    previous_manifest_sha256: str | None = None

    @property
    def component_map(self) -> dict[tuple[str, str], ManifestComponent]:
        return {(c.kind, c.id): c for c in self.components}


def _shape_fail(where: str, message: str) -> InstallerError:
    return InstallerError(MANIFEST_FORMAT, f"{where}: {message}")


def _safe_relpath(value: str, where: str, key: str) -> None:
    """A manifest path must be repo-relative: no '..' segment, no
    absolute/drive forms (the schema pattern is the first line; this is
    the explicit second line)."""
    parts = value.replace("\\", "/").split("/")
    if ".." in parts or value.startswith(("/", "\\")) or (len(value) > 1 and value[1] == ":"):
        raise _shape_fail(where, f"field {key!r} = {value!r} is not a safe repo-relative path")


def _check_str(data: dict, key: str, *, pattern: re.Pattern[str] | None = None,
               where: str = "manifest") -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value:
        raise _shape_fail(where, f"field {key!r} must be a non-empty string")
    if pattern is not None and not pattern.match(value):
        raise _shape_fail(where, f"field {key!r} = {value!r} violates the schema pattern")
    return value


def parse_manifest(data: bytes) -> DigestManifest:
    """Strict parse; unknown format MAJOR refuses (spec §3/§9, fail-closed)."""
    try:
        payload = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise InstallerError(MANIFEST_FORMAT, f"digest manifest is not valid JSON: {e}") from e
    if not isinstance(payload, dict):
        raise _shape_fail("manifest", "top level must be a JSON object")

    fmt = payload.get("format")
    if not isinstance(fmt, str) or not fmt.startswith("gcw.digest-manifest/"):
        raise _shape_fail("manifest", f"format {fmt!r} is not a gcw.digest-manifest tag")
    major = fmt[len("gcw.digest-manifest/"):]
    if major != str(MANIFEST_FORMAT_MAJOR):
        raise RefusedError(
            MANIFEST_FORMAT,
            f"digest manifest format {fmt!r} has unknown MAJOR {major!r} "
            f"(this installer knows {DIGEST_MANIFEST_FORMAT}) — "
            "refusing per spec §3 (fail-closed, never best-effort)",
        )

    tag = _check_str(payload, "tag", pattern=_TAG_RE)
    created_at = _check_str(payload, "created_at")
    repo_commit = _check_str(payload, "repo_commit", pattern=_REPO_COMMIT_RE)
    algo = _check_str(payload, "digest_algorithm")
    if algo != "sha256-tree-v1":
        raise _shape_fail("manifest", f"digest_algorithm {algo!r} is not sha256-tree-v1")

    gen = payload.get("generator")
    if not isinstance(gen, dict):
        raise _shape_fail("generator", "must be a JSON object")
    generator_name = _check_str(gen, "name", where="generator")
    generator_version = _check_str(gen, "version", pattern=_SEMVER_RE, where="generator")

    artifacts = payload.get("artifacts")
    if not isinstance(artifacts, dict):
        raise _shape_fail("artifacts", "must be a JSON object")
    zip_name = _check_str(artifacts, "zip", where="artifacts")
    if not zip_name.endswith(".zip"):
        raise _shape_fail("artifacts", f"zip asset name {zip_name!r} must end in .zip")
    zip_sha256 = _check_str(artifacts, "zip_sha256", pattern=_RAW_SHA256_RE, where="artifacts")
    if zip_name != f"{tag}.zip":
        raise InstallerError(
            MANIFEST_MISMATCH,
            f"artifacts.zip {zip_name!r} does not follow the asset naming contract "
            f"<tag>.zip for tag {tag!r} (proposal §2)",
        )

    canon = payload.get("canon")
    if not isinstance(canon, dict):
        raise _shape_fail("canon", "must be a JSON object")
    registry_sha256 = _check_str(canon, "registry_sha256", pattern=_RAW_SHA256_RE, where="canon")
    canon_manifest_sha256 = _check_str(canon, "manifest_sha256", pattern=_RAW_SHA256_RE, where="canon")
    cr_count = canon.get("cr_count")
    if not isinstance(cr_count, int) or isinstance(cr_count, bool) or cr_count < 0:
        raise _shape_fail("canon", "cr_count must be a non-negative integer")
    canon_updated = _check_str(canon, "updated", where="canon")

    coverage = payload.get("coverage")
    if coverage is not None and not isinstance(coverage, dict):
        raise _shape_fail("coverage", "must be a JSON object when present (informational)")

    raw_components = payload.get("components")
    if not isinstance(raw_components, list):
        raise _shape_fail("components", "must be a JSON array")
    components: list[ManifestComponent] = []
    seen: set[tuple[str, str]] = set()
    for i, item in enumerate(raw_components):
        where = f"components[{i}]"
        if not isinstance(item, dict):
            raise _shape_fail(where, "must be a JSON object")
        kind = _check_str(item, "kind", where=where)
        if kind not in _COMPONENT_KINDS:
            raise _shape_fail(
                where,
                f"kind {kind!r} is not deployable inventory (kind rule rides the "
                "canon block and never appears in components[])",
            )
        comp_id = _check_str(item, "id", pattern=_SLUG_RE, where=where)
        if len(comp_id) > 64:
            raise _shape_fail(where, f"id {comp_id!r} exceeds the 64-char slug limit")
        version = _check_str(item, "version", pattern=_SEMVER_RE, where=where)
        digest = _check_str(item, "digest", pattern=_TREE_DIGEST_RE, where=where)
        source_path = _check_str(item, "source_path", pattern=_RELPATH_RE, where=where)
        carrier = _check_str(item, "carrier", pattern=_RELPATH_RE, where=where)
        _safe_relpath(source_path, where, "source_path")
        _safe_relpath(carrier, where, "carrier")
        key = (kind, comp_id)
        if key in seen:
            raise _shape_fail(where, f"duplicate component {kind}:{comp_id}")
        seen.add(key)
        components.append(
            ManifestComponent(
                kind=kind, id=comp_id, version=version, digest=digest,
                source_path=source_path, carrier=carrier,
            )
        )

    chain = payload.get("chain")
    previous_tag: str | None = None
    previous_manifest_sha256: str | None = None
    if chain is not None:
        if not isinstance(chain, dict):
            raise _shape_fail("chain", "must be a JSON object when present")
        pt = chain.get("previous_tag")
        pm = chain.get("previous_manifest_sha256")
        if pt is not None:
            if not isinstance(pt, str) or not _TAG_RE.match(pt):
                raise _shape_fail("chain", f"previous_tag {pt!r} violates the schema")
            previous_tag = pt
        if pm is not None:
            if not isinstance(pm, str) or not _RAW_SHA256_RE.match(pm):
                raise _shape_fail("chain", f"previous_manifest_sha256 {pm!r} violates the schema")
            previous_manifest_sha256 = pm

    return DigestManifest(
        tag=tag,
        created_at=created_at,
        repo_commit=repo_commit,
        generator_name=generator_name,
        generator_version=generator_version,
        zip_name=zip_name,
        zip_sha256=zip_sha256,
        registry_sha256=registry_sha256,
        canon_manifest_sha256=canon_manifest_sha256,
        cr_count=cr_count,
        canon_updated=canon_updated,
        components=tuple(components),
        previous_tag=previous_tag,
        previous_manifest_sha256=previous_manifest_sha256,
    )


def _ref(kind: str, comp_id: str) -> str:
    return f"{kind}:{comp_id}"


def match_manifest(
    manifest: DigestManifest,
    index: "SourceIndex",
    plan: list["PlanStep"],
    *,
    tag: str,
) -> None:
    """§1.3 field-by-field verification (schemas/digest-manifest-v1.md §4).

    Rows 1–8 + 11 live here; rows 9–10 (the canon byte pins, Г-3) live in
    ``installer.release.canon_gate_release`` — they hash the unpacked
    canon bytes and refuse (в.9: the release channel never degrades the
    canon gate to a warning).

    Every row failure is a typed refusal; the whole verification runs
    BEFORE any mutation (a release install is all-or-nothing at the
    gate level, the engine's own batch semantics stay underneath).
    """
    # Row 1 — tag exactness.
    if manifest.tag != tag:
        raise InstallerError(
            MANIFEST_MISMATCH,
            f"manifest describes tag {manifest.tag!r}, the requested channel is "
            f"release@{tag} — refusing (§1.3 row 1)",
        )
    # Row 7 (defense in depth; parse_manifest already refuses rule kinds).
    for mc in manifest.components:
        if mc.kind == "rule":
            raise InstallerError(
                MANIFEST_MISMATCH,
                f"manifest lists rule:{mc.id} in components[] — rules ride the "
                "canon block, never the component inventory (§1.3 row 7)",
            )
    # Rows 3–6 — every manifest entry must exist in the unpacked index
    # with equal version / digest / source_path.
    for mc in manifest.components:
        comp = index.component(mc.kind, mc.id)
        if comp is None:
            raise InstallerError(
                MANIFEST_MISMATCH,
                f"manifest component {_ref(mc.kind, mc.id)} does not exist in the "
                f"unpacked release tree (source_path {mc.source_path!r}) — broken "
                "release inventory (§1.3 row 3)",
            )
        if comp.version != mc.version:
            raise InstallerError(
                MANIFEST_MISMATCH,
                f"{_ref(mc.kind, mc.id)}: version mismatch — manifest {mc.version!r}, "
                f"unpacked tree {comp.version!r} (§1.3 row 4)",
            )
        if comp.digest != mc.digest:
            raise InstallerError(
                DIGEST_MISMATCH,
                f"{_ref(mc.kind, mc.id)}: digest mismatch — manifest pins "
                f"{mc.digest}, unpacked tree carries {comp.digest} — the zip bytes "
                "diverge from the published inventory (§1.3 row 5, supply chain)",
            )
        if comp.source_path != mc.source_path:
            raise InstallerError(
                MANIFEST_MISMATCH,
                f"{_ref(mc.kind, mc.id)}: source_path mismatch — manifest "
                f"{mc.source_path!r}, unpacked tree {comp.source_path!r} (§1.3 row 6)",
            )
    # Row 8 — plan coverage: every non-rule component step of THIS install
    # must be covered by the manifest (rules ride the canon block).
    for step in plan:
        if step.is_plugin:
            continue
        kind, comp_id = step.node
        if kind == "rule":
            continue
        if (kind, comp_id) not in manifest.component_map:
            raise InstallerError(
                MANIFEST_MISMATCH,
                f"plan step {_ref(kind, comp_id)} is not covered by the release "
                "manifest components[] — the release cannot supply its bytes "
                "(§1.3 row 8)",
            )
    # Row 11 — canon coverage: cr_count recounts the UNPACKED registry.
    registry_text = index.registry_text or ""
    actual_cr = len(set(_CR_SECTION_RE.findall(registry_text)))
    if actual_cr != manifest.cr_count:
        raise InstallerError(
            MANIFEST_MISMATCH,
            f"canon cr_count mismatch — manifest claims {manifest.cr_count}, the "
            f"unpacked registry carries {actual_cr} CR-id sections (§1.3 row 11)",
        )


def lock_components_from_manifest(manifest: DigestManifest) -> list["LockComponent"]:
    """Synthetic target-lock components for ``rollback --to release@<tag>``.

    The manifest IS the target epoch's inventory (spec §7): kind/id/
    version/digest/source_path map one-to-one onto LockComponent. deps[]
    and provenance are not manifest fields — the rollback via-map takes
    provenance from these records being target-side, deps are re-closed
    by the resolver over the unpacked staging tree."""
    from installer.lock import LockComponent

    return [
        LockComponent(
            id=mc.id,
            kind=mc.kind,
            version=mc.version,
            digest=mc.digest,
            source_path=mc.source_path,
            deps=[],
            installed_at=manifest.created_at,
            installed_via="release",
        )
        for mc in sorted(manifest.components, key=lambda c: (c.kind, c.id))
    ]

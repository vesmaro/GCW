"""Ф3 release-channel units (hub-architecture wave Ф3, lane A).

Covers the brief's unit list over LOCAL fake release objects (the local-dir
transport seam, spec §6 — no network in tests):

- sha256-tree-v1 conformance of installer.index.tree_digest (spec §2 vectors);
- digest manifest parse (frozen `gcw.digest-manifest/1`; unknown MAJOR refuses)
  + JSON Schema draft-07 conformance of generated manifests
  (schemas/digest-manifest.schema.json);
- match_manifest §1.3 field-by-field, every refusal row;
- fetch + zip-digest contour on a fake release object, incl. the zip byte
  flip (supply chain), the .sha256 sidecar disagreement, and cache reuse;
- в.9: the release-channel canon gate REFUSES (dev channel keeps WARNING);
- install_from_release E2E across profiles (lock channel/release/repo_sha,
  cache provenance release:<tag>, idempotent no-churn);
- zip-slip unpack guards;
- rollback from release assets: --to release@<tag> (whole epoch from the
  zip, removals, rollbackable chain), the zip leg of archive rollbacks
  (zip -> cache), and the documented offline fallback (zip unavailable ->
  digest-verified git leg) — the Ф2 git interim scenarios themselves stay
  green in test_hub_f2_must.py (MUST-5).
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TESTS = Path(__file__).resolve().parent
FIXTURE_SUPPORT = TESTS / "fixtures" / "hub_f2" / "support.py"

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("hub_f2_support", FIXTURE_SUPPORT)
support = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(support)

import jsonschema  # noqa: E402

from installer.cache import Cache  # noqa: E402
from installer.channel import parse_channel  # noqa: E402
from installer.errors import (  # noqa: E402
    DIGEST_MISMATCH,
    MANIFEST_FORMAT,
    MANIFEST_MISMATCH,
    PIN_HASH,
    RELEASE_CHANNEL,
    RELEASE_FETCH,
    InstallerError,
    RefusedError,
)
from installer.index import build_index, tree_digest  # noqa: E402
from installer.lock import file_lock_digest, load as load_lock  # noqa: E402
from installer.manifest import (  # noqa: E402
    MANIFEST_FORMAT_MAJOR,
    DigestManifest,
    ManifestComponent,
    lock_components_from_manifest,
    match_manifest,
    parse_manifest,
)
from installer.maintenance import rollback, update  # noqa: E402
from installer.plan import Seed, build_plan  # noqa: E402
from installer.release import (  # noqa: E402
    LocalDirTransport,
    canon_gate_release,
    fetch_release_assets,
    install_from_release,
    make_default_transport,
    prepare_release,
    unpack_zip,
    verify_zip,
    DEFAULT_REPO,
    GitHubTransport,
)
from installer.resolver import resolve  # noqa: E402

REPO_ROOT = support.REPO_ROOT
SCHEMA = json.loads(
    (REPO_ROOT / "schemas" / "digest-manifest.schema.json").read_text(encoding="utf-8")
)

FAKE_COMMIT = "c" * 40
TAG_V1 = "v1.0.0"
TAG_V2 = "v2.0.0"
PROFILES = ("zcode", "copilot", "pi")


# ---------------------------------------------------------------------------
# fake release objects (local, spec §6 transport seam)
# ---------------------------------------------------------------------------

def _zip_tree(src: Path, zip_path: Path) -> bytes:
    """Zip the epoch's source tree (no .git) — the release artifact."""
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(src.rglob("*")):
            if f.is_file() and not f.is_symlink() and ".git" not in f.relative_to(src).parts:
                zf.write(f, f.relative_to(src).as_posix())
    return zip_path.read_bytes()


def build_release_object(src: Path, out_dir: Path, tag: str, *, repo_commit: str) -> dict:
    """Publish the three assets of one fake release (proposal §2 naming)
    with a manifest built from build_index(src) — the honest fixture."""
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_bytes = _zip_tree(src, out_dir / f"{tag}.zip")
    index = build_index(src)
    registry = (src / "canon" / "registry.md").read_bytes()
    canon_man = (src / "canon" / "manifest.json").read_bytes()
    cr_count = len(set(re.findall(r"^### (CR-\d+)\s*$", registry.decode("utf-8"), re.M)))
    payload = {
        "format": f"gcw.digest-manifest/{MANIFEST_FORMAT_MAJOR}",
        "tag": tag,
        "created_at": "2026-11-24T00:00:00Z",
        "repo_commit": repo_commit,
        "digest_algorithm": "sha256-tree-v1",
        "generator": {"name": "gcw-release-train", "version": "1.0.0"},
        "artifacts": {
            "zip": f"{tag}.zip",
            "zip_sha256": hashlib.sha256(zip_bytes).hexdigest(),
        },
        "coverage": {"fixture": True},
        "canon": {
            "registry_sha256": hashlib.sha256(registry).hexdigest(),
            "manifest_sha256": hashlib.sha256(canon_man).hexdigest(),
            "cr_count": cr_count,
            "updated": "2026-11-24",
        },
        "components": [
            {
                "kind": c.kind,
                "id": c.id,
                "version": c.version,
                "digest": c.digest,
                "source_path": c.source_path,
                "carrier": c.carriers[0],
            }
            for c in sorted(index.components.values(), key=lambda x: (x.kind, x.id))
            if c.kind != "rule"
        ],
        "chain": {"previous_tag": None, "previous_manifest_sha256": None},
    }
    (out_dir / f"{tag}.digest-manifest.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / f"{tag}.zip.sha256").write_text(
        f"{hashlib.sha256(zip_bytes).hexdigest()}  {tag}.zip\n", encoding="utf-8"
    )
    return payload


@pytest.fixture()
def epoch(tmp_path: Path):
    """The v1/v2 release epochs: fixture sourcetree with real git history,
    one fake release object per epoch (v2 = the mutate_v2 tree)."""
    src = support.make_source(tmp_path, history=True)
    obj_v1 = tmp_path / "obj-v1"
    build_release_object(src, obj_v1, TAG_V1, repo_commit=support.git_sha(src))
    support.mutate_v2(src)
    obj_v2 = tmp_path / "obj-v2"
    build_release_object(src, obj_v2, TAG_V2, repo_commit=support.git_sha(src))
    return src, obj_v1, obj_v2


def normalized_state(state_root: Path, profile: str) -> dict[str, str]:
    """Ownership record digests keyed by home-relative suffix — the
    cross-tree byte-identity oracle (two tmp homes share the layout)."""
    raw = support.ownership_digests(state_root, profile)
    out: dict[str, str] = {}
    for path, digest in raw.items():
        suffix = None
        for marker in (".zcode/", ".copilot/", ".agents/", ".pi-agent/"):
            if marker in path:
                suffix = path.split(marker, 1)[1]
                break
        assert suffix is not None, f"record path outside known surfaces: {path}"
        out[suffix] = digest
    return out


# ---------------------------------------------------------------------------
# sha256-tree-v1 (spec §2)
# ---------------------------------------------------------------------------

class TestTreeDigestSpec:
    def test_spec_vector(self):
        files = {"b.txt": b"beta", "a.txt": b"alpha"}
        lines = "".join(
            hashlib.sha256(v).hexdigest() + "  " + k + "\n"
            for k, v in sorted(files.items())
        )
        assert tree_digest(files) == "sha256:" + hashlib.sha256(lines.encode()).hexdigest()

    def test_order_is_stable_and_content_sensitive(self):
        assert tree_digest({"a": b"1"}) == tree_digest({"a": b"1"})
        assert tree_digest({"a": b"1"}) != tree_digest({"a": b"2"})
        assert tree_digest({"a": b"1", "b": b"2"}) == tree_digest({"b": b"2", "a": b"1"})
        # relpath is part of the line: same bytes under different names differ
        assert tree_digest({"a": b"1"}) != tree_digest({"b": b"1"})

    def test_file_level_is_plain_sha256_of_bytes(self):
        data = b"payload"
        line = hashlib.sha256(data).hexdigest() + "  SKILL.md\n"
        assert tree_digest({"SKILL.md": data}) == "sha256:" + hashlib.sha256(line.encode()).hexdigest()

    def test_digest_of_path_delegates_to_tree_digest(self, tmp_path):
        # Ф3 regression: atomic.digest_of_path must speak the SAME
        # sha256-tree-v1 formula as the lock/manifest digest space (the
        # F1-era inline \\0-concatenation implementation is gone).
        from installer.atomic import digest_of_path

        d = tmp_path / "comp"
        (d / "sub").mkdir(parents=True)
        (d / "a.txt").write_bytes(b"alpha")
        (d / "sub" / "b.txt").write_bytes(b"beta")
        assert digest_of_path(d) == tree_digest({"a.txt": b"alpha", "sub/b.txt": b"beta"})
        f = tmp_path / "f.md"
        f.write_bytes(b"payload")
        # a FILE carries the spec §2 FILE-level digest: plain sha256 of bytes
        from installer.index import file_digest

        assert digest_of_path(f) == file_digest(b"payload")

    def test_lock_and_manifest_share_the_digest_space(self, epoch):
        # The invariant that matters: the UNPACKED release tree (whose
        # digests the lock will pin) digests exactly as the manifest pins.
        _src, obj_v1, _obj_v2 = epoch
        manifest = parse_manifest((obj_v1 / f"{TAG_V1}.digest-manifest.json").read_bytes())
        prepared = prepare_release(TAG_V1, transport=LocalDirTransport(obj_v1))
        try:
            index = build_index(prepared.staging)
            for mc in manifest.components:
                comp = index.component(mc.kind, mc.id)
                assert comp is not None
                assert comp.digest == mc.digest, "lock-space digests must equal manifest digests"
        finally:
            shutil.rmtree(prepared.staging, ignore_errors=True)


# ---------------------------------------------------------------------------
# manifest parse + schema conformance
# ---------------------------------------------------------------------------

def _manifest_bytes(payload: dict) -> bytes:
    return json.dumps(payload).encode("utf-8")


class TestManifestParse:
    def test_parse_roundtrip(self, epoch):
        _src, obj_v1, _ = epoch
        raw = (obj_v1 / f"{TAG_V1}.digest-manifest.json").read_bytes()
        m = parse_manifest(raw)
        assert m.tag == TAG_V1
        assert len(m.repo_commit) == 40
        assert m.zip_sha256 and m.registry_sha256 and m.cr_count >= 1
        assert all(c.kind != "rule" for c in m.components)
        assert m.component_map[("skill", "base-skill")].version == "1.0.0"

    def test_unknown_major_refuses(self, epoch):
        _src, obj_v1, _ = epoch
        payload = json.loads((obj_v1 / f"{TAG_V1}.digest-manifest.json").read_text(encoding="utf-8"))
        payload["format"] = "gcw.digest-manifest/2"
        with pytest.raises(RefusedError) as e:
            parse_manifest(_manifest_bytes(payload))
        assert e.value.code == MANIFEST_FORMAT
        assert "MAJOR" in e.value.message

    def test_not_json_refuses(self):
        with pytest.raises(InstallerError) as e:
            parse_manifest(b"not json at all {{{")
        assert e.value.code == MANIFEST_FORMAT

    def test_rule_kind_in_components_refuses_at_parse(self, epoch):
        _src, obj_v1, _ = epoch
        payload = json.loads((obj_v1 / f"{TAG_V1}.digest-manifest.json").read_text(encoding="utf-8"))
        payload["components"].append(
            {"kind": "rule", "id": "CR-041", "version": "1.0.0",
             "digest": "sha256:" + "0" * 64, "source_path": "canon/registry.md",
             "carrier": "canon/registry.md"}
        )
        with pytest.raises(InstallerError) as e:
            parse_manifest(_manifest_bytes(payload))
        assert e.value.code == MANIFEST_FORMAT
        assert "canon block" in e.value.message

    def test_zip_name_must_follow_asset_contract(self, epoch):
        _src, obj_v1, _ = epoch
        payload = json.loads((obj_v1 / f"{TAG_V1}.digest-manifest.json").read_text(encoding="utf-8"))
        payload["artifacts"]["zip"] = "other-name.zip"
        with pytest.raises(InstallerError) as e:
            parse_manifest(_manifest_bytes(payload))
        assert e.value.code == MANIFEST_MISMATCH

    def test_duplicate_component_refuses(self, epoch):
        _src, obj_v1, _ = epoch
        payload = json.loads((obj_v1 / f"{TAG_V1}.digest-manifest.json").read_text(encoding="utf-8"))
        payload["components"].append(dict(payload["components"][0]))
        with pytest.raises(InstallerError) as e:
            parse_manifest(_manifest_bytes(payload))
        assert e.value.code == MANIFEST_FORMAT

    def test_digest_forms_enforced(self, epoch):
        _src, obj_v1, _ = epoch
        payload = json.loads((obj_v1 / f"{TAG_V1}.digest-manifest.json").read_text(encoding="utf-8"))
        payload["components"][0]["digest"] = "0" * 64  # bare hex: not the lock space
        with pytest.raises(InstallerError) as e:
            parse_manifest(_manifest_bytes(payload))
        assert e.value.code == MANIFEST_FORMAT


class TestSchemaConformance:
    def test_generated_manifest_validates_draft07(self, epoch):
        _src, obj_v1, _ = epoch
        payload = json.loads((obj_v1 / f"{TAG_V1}.digest-manifest.json").read_text(encoding="utf-8"))
        jsonschema.validate(payload, SCHEMA)

    def test_schema_rejects_unknown_major(self, epoch):
        _src, obj_v1, _ = epoch
        payload = json.loads((obj_v1 / f"{TAG_V1}.digest-manifest.json").read_text(encoding="utf-8"))
        payload["format"] = "gcw.digest-manifest/9"
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(payload, SCHEMA)

    def test_schema_rejects_rule_component_and_bad_digests(self, epoch):
        _src, obj_v1, _ = epoch
        payload = json.loads((obj_v1 / f"{TAG_V1}.digest-manifest.json").read_text(encoding="utf-8"))
        bad = json.loads(json.dumps(payload))
        bad["components"].append(dict(bad["components"][0], kind="rule"))
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(bad, SCHEMA)
        bad2 = json.loads(json.dumps(payload))
        bad2["artifacts"]["zip_sha256"] = bad2["artifacts"]["zip_sha256"].upper()
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(bad2, SCHEMA)

    def test_schema_is_self_consistent_draft07(self):
        assert SCHEMA["$schema"] == "http://json-schema.org/draft-07/schema#"
        jsonschema.Draft7Validator.check_schema(SCHEMA)


# ---------------------------------------------------------------------------
# match_manifest — §1.3 field-by-field, every refusal
# ---------------------------------------------------------------------------

class TestMatchManifest:
    @contextmanager
    def _matched(self, epoch):
        """The §1.3 comparison target is the UNPACKED staging tree (the
        dev-tree epoch may have moved on); yields manifest/index/plan."""
        _src, obj_v1, _ = epoch
        manifest = parse_manifest((obj_v1 / f"{TAG_V1}.digest-manifest.json").read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            prepared = prepare_release(
                TAG_V1, transport=LocalDirTransport(obj_v1), staging_root=Path(tmp)
            )
            index = build_index(prepared.staging)
            plan = build_plan(index, Seed.all())
            yield manifest, index, plan

    def test_positive_full_match(self, epoch):
        with self._matched(epoch) as (manifest, index, plan):
            match_manifest(manifest, index, plan, tag=TAG_V1)  # no raise

    def test_positive_rules_ride_canon_not_components(self, epoch):
        with self._matched(epoch) as (manifest, _index, plan):
            rule_steps = [s for s in plan if not s.is_plugin and s.node[0] == "rule"]
            assert rule_steps, "fixture plan must carry rules (canon-block coverage)"
            assert ("rule", "CR-041") not in manifest.component_map
            assert ("rule", "CR-042") not in manifest.component_map

    def test_row1_tag_exactness(self, epoch):
        with self._matched(epoch) as (manifest, index, plan):
            with pytest.raises(InstallerError) as e:
                match_manifest(manifest, index, plan, tag="v9.9.9")
            assert e.value.code == MANIFEST_MISMATCH

    def test_row3_component_missing_from_tree(self, epoch):
        with self._matched(epoch) as (manifest, index, plan):
            mc = manifest.component_map[("skill", "base-skill")]
            ghost = ManifestComponent(mc.kind, "ghost-skill", "1.0.0", mc.digest, "x/y", "x/y")
            broken = DigestManifest(
                **{**manifest.__dict__, "components": tuple(manifest.components) + (ghost,)}
            )
            with pytest.raises(InstallerError) as e:
                match_manifest(broken, index, plan, tag=TAG_V1)
            assert e.value.code == MANIFEST_MISMATCH
            assert "does not exist" in e.value.message

    def test_row4_version_exactness(self, epoch):
        with self._matched(epoch) as (manifest, index, plan):
            mc = manifest.component_map[("skill", "base-skill")]
            bumped = ManifestComponent(mc.kind, mc.id, "9.9.9", mc.digest, mc.source_path, mc.carrier)
            broken = DigestManifest(
                **{**manifest.__dict__,
                   "components": tuple(bumped if c is mc else c for c in manifest.components)}
            )
            with pytest.raises(InstallerError) as e:
                match_manifest(broken, index, plan, tag=TAG_V1)
            assert e.value.code == MANIFEST_MISMATCH
            assert "version mismatch" in e.value.message

    def test_row5_digest_equality_is_digest_mismatch(self, epoch):
        with self._matched(epoch) as (manifest, index, plan):
            mc = manifest.component_map[("skill", "base-skill")]
            flipped = ManifestComponent(
                mc.kind, mc.id, mc.version, "sha256:" + "f" * 64, mc.source_path, mc.carrier
            )
            broken = DigestManifest(
                **{**manifest.__dict__,
                   "components": tuple(flipped if c is mc else c for c in manifest.components)}
            )
            with pytest.raises(InstallerError) as e:
                match_manifest(broken, index, plan, tag=TAG_V1)
            assert e.value.code == DIGEST_MISMATCH

    def test_row6_source_path_equality(self, epoch):
        with self._matched(epoch) as (manifest, index, plan):
            mc = manifest.component_map[("skill", "base-skill")]
            moved = ManifestComponent(mc.kind, mc.id, mc.version, mc.digest, "somewhere/else", mc.carrier)
            broken = DigestManifest(
                **{**manifest.__dict__,
                   "components": tuple(moved if c is mc else c for c in manifest.components)}
            )
            with pytest.raises(InstallerError) as e:
                match_manifest(broken, index, plan, tag=TAG_V1)
            assert e.value.code == MANIFEST_MISMATCH
            assert "source_path mismatch" in e.value.message

    def test_row7_rule_in_components_refuses_defense_in_depth(self, epoch):
        with self._matched(epoch) as (manifest, index, plan):
            rule_comp = ManifestComponent(
                "rule", "CR-041", "1.0.0", "sha256:" + "0" * 64,
                "canon/registry.md", "canon/registry.md",
            )
            broken = DigestManifest(
                **{**manifest.__dict__, "components": tuple(manifest.components) + (rule_comp,)}
            )
            with pytest.raises(InstallerError) as e:
                match_manifest(broken, index, plan, tag=TAG_V1)
            assert e.value.code == MANIFEST_MISMATCH

    def test_row8_plan_coverage(self, epoch):
        with self._matched(epoch) as (manifest, index, plan):
            trimmed = DigestManifest(
                **{**manifest.__dict__,
                   "components": tuple(c for c in manifest.components if c.id != "dep-skill")}
            )
            with pytest.raises(InstallerError) as e:
                match_manifest(trimmed, index, plan, tag=TAG_V1)
            assert e.value.code == MANIFEST_MISMATCH
            assert "not covered" in e.value.message

    def test_row11_cr_count_recount(self, epoch):
        with self._matched(epoch) as (manifest, index, plan):
            broken = DigestManifest(**{**manifest.__dict__, "cr_count": manifest.cr_count + 1})
            with pytest.raises(InstallerError) as e:
                match_manifest(broken, index, plan, tag=TAG_V1)
            assert e.value.code == MANIFEST_MISMATCH
            assert "cr_count" in e.value.message

    def test_lock_components_from_manifest_map_one_to_one(self, epoch):
        with self._matched(epoch) as (manifest, _index, _plan):
            lcs = lock_components_from_manifest(manifest)
            assert {(c.kind, c.id): (c.version, c.digest, c.source_path) for c in lcs} == {
                (m.kind, m.id): (m.version, m.digest, m.source_path) for m in manifest.components
            }


# ---------------------------------------------------------------------------
# default release repo resolution (supply chain: Korrnals/GCW, not a foreign org)
# ---------------------------------------------------------------------------

class TestDefaultRepoResolution:
    """DEFAULT_REPO pin + GCW_RELEASE_REPO override.

    Regression: the default once pointed at a foreign org (vesmaro/GCW) —
    publishing release assets there leaks artifacts and fails on rights."""

    @pytest.fixture(autouse=True)
    def _clean_env(self, monkeypatch):
        for var in (
            "GCW_RELEASE_REPO",
            "GCW_RELEASE_API_BASE",
            "GCW_RELEASE_TOKEN",
            "GH_TOKEN",
            "GITHUB_TOKEN",
        ):
            monkeypatch.delenv(var, raising=False)

    def test_default_repo_is_korrnals(self):
        assert DEFAULT_REPO == "Korrnals/GCW"
        transport = make_default_transport()
        assert isinstance(transport, GitHubTransport)
        assert transport.repo == "Korrnals/GCW"

    def test_env_override_wins(self, monkeypatch):
        monkeypatch.setenv("GCW_RELEASE_REPO", "acme/other")
        assert make_default_transport().repo == "acme/other"

    def test_blank_env_falls_back_to_default(self, monkeypatch):
        monkeypatch.setenv("GCW_RELEASE_REPO", "   ")
        assert make_default_transport().repo == "Korrnals/GCW"


# ---------------------------------------------------------------------------
# fetch + digest contour (§4 steps 1–3), zip-slip guards (§5)
# ---------------------------------------------------------------------------

class TestFetchContour:
    def test_prepare_release_happy_path(self, epoch, tmp_path):
        _src, obj_v1, _ = epoch
        prepared = prepare_release(TAG_V1, transport=LocalDirTransport(obj_v1))
        try:
            staging_index = build_index(prepared.staging)
            # the v1 epoch tree (the fixture src may already be at v2)
            v1_src = tmp_path / "v1-src"
            shutil.copytree(support.SOURCETREE, v1_src)
            v1_index = build_index(v1_src)
            assert {k: c.digest for k, c in staging_index.components.items()} == {
                k: c.digest for k, c in v1_index.components.items()
            }
            assert prepared.zip_sha256 == prepared.manifest.zip_sha256
        finally:
            shutil.rmtree(prepared.staging, ignore_errors=True)

    def test_zip_byte_flip_is_caught(self, epoch):
        _src, obj_v1, _ = epoch
        assets = fetch_release_assets(TAG_V1, LocalDirTransport(obj_v1))
        corrupted = bytearray(assets.zip_bytes)
        corrupted[len(corrupted) // 2] ^= 0xFF  # flip one byte mid-archive
        assets.zip_bytes = bytes(corrupted)
        assets.zip_sha256 = hashlib.sha256(bytes(corrupted)).hexdigest()
        with pytest.raises(InstallerError) as e:
            verify_zip(assets)
        assert e.value.code == DIGEST_MISMATCH
        assert "supply chain" in e.value.message

    def test_sha_sidecar_disagreement_is_caught(self, epoch):
        _src, obj_v1, _ = epoch
        assets = fetch_release_assets(TAG_V1, LocalDirTransport(obj_v1))
        assets.sha_asset_hex = "0" * 64
        with pytest.raises(InstallerError) as e:
            verify_zip(assets)
        assert e.value.code == MANIFEST_MISMATCH
        assert "disagree" in e.value.message

    def test_missing_manifest_asset_refuses(self, tmp_path):
        empty = tmp_path / "empty-obj"
        empty.mkdir()
        with pytest.raises(InstallerError) as e:
            fetch_release_assets(TAG_V1, LocalDirTransport(empty))
        assert e.value.code == RELEASE_FETCH
        assert "manifest" in e.value.message

    def test_missing_zip_asset_refuses(self, epoch, tmp_path):
        _src, obj_v1, _ = epoch
        partial = tmp_path / "partial-obj"
        partial.mkdir()
        shutil.copy(
            obj_v1 / f"{TAG_V1}.digest-manifest.json",
            partial / f"{TAG_V1}.digest-manifest.json",
        )
        with pytest.raises(InstallerError) as e:
            fetch_release_assets(TAG_V1, LocalDirTransport(partial))
        assert e.value.code == RELEASE_FETCH

    def test_zip_reuse_cache_and_poison_recovery(self, epoch, tmp_path):
        _src, obj_v1, _ = epoch
        cache = Cache(tmp_path / "state")
        prepared = prepare_release(TAG_V1, cache=cache, transport=LocalDirTransport(obj_v1))
        shutil.rmtree(prepared.staging, ignore_errors=True)
        assert (cache.releases_dir / f"{TAG_V1}.zip").is_file()
        prepared2 = prepare_release(TAG_V1, cache=cache, transport=LocalDirTransport(obj_v1))
        shutil.rmtree(prepared2.staging, ignore_errors=True)
        assert prepared2.zip_from_cache is True
        # poisoned slot: the byte gate discards and re-fetches
        slot = cache.releases_dir / f"{TAG_V1}.zip"
        slot.write_bytes(slot.read_bytes()[:-8] + b"poison!!")
        prepared3 = prepare_release(TAG_V1, cache=cache, transport=LocalDirTransport(obj_v1))
        shutil.rmtree(prepared3.staging, ignore_errors=True)
        assert prepared3.zip_from_cache is False
        assert hashlib.sha256(slot.read_bytes()).hexdigest() == prepared3.manifest.zip_sha256


class TestUnpackGuards:
    def _zip_of(self, tmp_path: Path, members: dict[str, bytes]) -> bytes:
        path = tmp_path / "crafted.zip"
        with zipfile.ZipFile(path, "w") as zf:
            for name, data in members.items():
                zf.writestr(name, data)
        return path.read_bytes()

    def test_zip_slip_dotdot_refused(self, tmp_path):
        data = self._zip_of(tmp_path, {"../evil.txt": b"x"})
        staging = tmp_path / "staging"
        with pytest.raises(InstallerError) as e:
            unpack_zip(data, staging)
        assert e.value.code == RELEASE_FETCH
        assert not (tmp_path / "evil.txt").exists()

    def test_absolute_path_refused(self, tmp_path):
        data = self._zip_of(tmp_path, {"/abs/evil.txt": b"x"})
        with pytest.raises(InstallerError) as e:
            unpack_zip(data, tmp_path / "staging")
        assert e.value.code == RELEASE_FETCH

    def test_symlink_member_refused(self, tmp_path):
        path = tmp_path / "link.zip"
        info = zipfile.ZipInfo("evil-link")
        info.external_attr = (0o120777 << 16)  # S_IFLNK
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr(info, "/etc/passwd")
        with pytest.raises(InstallerError) as e:
            unpack_zip(path.read_bytes(), tmp_path / "staging")
        assert e.value.code == RELEASE_FETCH

    def test_not_a_zip_refuses_typed(self, tmp_path):
        with pytest.raises(InstallerError) as e:
            unpack_zip(b"this is not a zip", tmp_path / "staging")
        assert e.value.code == RELEASE_FETCH


# ---------------------------------------------------------------------------
# в.9: release-channel canon gate REFUSES; dev channel keeps WARNING
# ---------------------------------------------------------------------------

class TestCanonGate:
    def _broken_canon_object(self, epoch, tmp_path: Path, mode: str):
        src, obj_v1, _ = epoch
        # A zip whose canon diverges from the manifest pins: mutate the
        # registry (mode registry) or the shipped manifest pin (mode pin).
        broken_src = tmp_path / f"broken-src-{mode}"
        shutil.copytree(src, broken_src)
        shutil.rmtree(broken_src / ".git")
        if mode == "registry":
            reg = broken_src / "canon" / "registry.md"
            reg.write_text(reg.read_text(encoding="utf-8") + "\n<!-- tampered -->\n", encoding="utf-8")
        else:
            (broken_src / "canon" / "manifest.json").write_text(
                json.dumps({"sha256": "0" * 64, "updated": "tampered"}) + "\n", encoding="utf-8"
            )
        obj = tmp_path / f"obj-broken-{mode}"
        obj.mkdir(exist_ok=True)
        # the manifest pins the GOOD canon (from obj_v1); the zip carries broken bytes
        payload = json.loads((obj_v1 / f"{TAG_V1}.digest-manifest.json").read_text(encoding="utf-8"))
        zip_bytes = _zip_tree(broken_src, obj / f"{TAG_V1}.zip")
        payload["artifacts"]["zip_sha256"] = hashlib.sha256(zip_bytes).hexdigest()
        (obj / f"{TAG_V1}.digest-manifest.json").write_text(json.dumps(payload), encoding="utf-8")
        return obj

    @pytest.mark.parametrize("mode", ["registry", "pin"])
    def test_release_channel_refuses_on_canon_divergence(self, epoch, tmp_path, mode):
        obj = self._broken_canon_object(epoch, tmp_path, mode)
        prepared = prepare_release(TAG_V1, transport=LocalDirTransport(obj))
        try:
            with pytest.raises(RefusedError) as e:
                canon_gate_release(prepared.staging, prepared.manifest)
            assert e.value.code == PIN_HASH
        finally:
            shutil.rmtree(prepared.staging, ignore_errors=True)

    def test_dev_channel_keeps_warning(self, epoch):
        # the SAME divergence on the dev tree: build_index warns, never raises
        src, _obj_v1, _ = epoch
        reg = src / "canon" / "registry.md"
        reg.write_text(reg.read_text(encoding="utf-8") + "\n<!-- tampered -->\n", encoding="utf-8")
        index = build_index(src)
        assert any("canon sha256 mismatch" in w for w in index.warnings)

    def test_happy_canon_gate_passes(self, epoch):
        _src, obj_v1, _ = epoch
        prepared = prepare_release(TAG_V1, transport=LocalDirTransport(obj_v1))
        try:
            canon_gate_release(prepared.staging, prepared.manifest)  # no raise
        finally:
            shutil.rmtree(prepared.staging, ignore_errors=True)


# ---------------------------------------------------------------------------
# resolve epoch guard + channel parse
# ---------------------------------------------------------------------------

class TestChannelAndGuard:
    def test_release_channel_parses(self):
        c = parse_channel("release@v0.43.0")
        assert (c.kind, c.pin, c.spec) == ("release", "v0.43.0", "release@v0.43.0")
        with pytest.raises(InstallerError):
            parse_channel("release@")

    def test_resolve_over_dev_index_refuses_release_channel(self, epoch):
        src, _obj_v1, _ = epoch
        index = build_index(src)
        with pytest.raises(RefusedError) as e:
            resolve(index, Seed.all(), channel_spec=f"release@{TAG_V1}")
        assert e.value.code == RELEASE_CHANNEL
        assert "staging" in e.value.message


# ---------------------------------------------------------------------------
# install_from_release E2E (all profiles, temp homes)
# ---------------------------------------------------------------------------

class TestInstallFromRelease:
    @pytest.mark.parametrize("profile", PROFILES)
    def test_install_writes_release_epoch_state(self, epoch, tmp_path, profile):
        _src, _obj_v1, obj_v2 = epoch
        engine = support.make_engine(profile, tmp_path / "src", tmp_path / "state")
        rep = install_from_release(engine, Seed.all(), tag=TAG_V2, transport=LocalDirTransport(obj_v2))
        assert rep.outcome.installed
        assert rep.manifest.tag == TAG_V2
        lock = load_lock(tmp_path / "state" / profile / "gcw.lock")
        assert (lock.channel, lock.release) == ("release", TAG_V2)
        assert lock.repo_sha == rep.manifest.repo_commit
        assert (tmp_path / "state" / "cache" / "releases" / f"{TAG_V2}.zip").is_file()
        cache_index = json.loads(
            (tmp_path / "state" / "cache" / "index.json").read_text(encoding="utf-8")
        )
        assert cache_index["entries"], "release install must fill the component cache"
        assert all(e["fetched_from"] == f"release:{TAG_V2}" for e in cache_index["entries"])
        if profile == "zcode":
            assert (tmp_path / ".zcode" / "skills" / "late-arrival" / "SKILL.md").is_file()
        elif profile == "copilot":
            assert (tmp_path / ".copilot" / "skills" / "late-arrival" / "SKILL.md").is_file()
        else:
            assert (tmp_path / ".agents" / "skills" / "late-arrival" / "SKILL.md").is_file()

    def test_second_install_is_no_churn(self, epoch, tmp_path):
        _src, _obj_v1, obj_v2 = epoch
        engine = support.make_engine("zcode", tmp_path / "src", tmp_path / "state")
        install_from_release(engine, Seed.all(), tag=TAG_V2, transport=LocalDirTransport(obj_v2))
        rep2 = install_from_release(engine, Seed.all(), tag=TAG_V2, transport=LocalDirTransport(obj_v2))
        assert rep2.outcome.skipped_no_churn, "re-install of the same release must not churn"

    def test_dry_run_touches_nothing(self, epoch, tmp_path):
        _src, _obj_v1, obj_v2 = epoch
        engine = support.make_engine("zcode", tmp_path / "src", tmp_path / "state")
        rep = install_from_release(
            engine, Seed.all(), tag=TAG_V2, transport=LocalDirTransport(obj_v2), dry_run=True
        )
        assert rep.outcome.dry_run is True
        assert not (tmp_path / ".zcode" / "skills").exists()
        assert not (tmp_path / "state" / "zcode" / "gcw.lock").exists()

    def test_cli_install_from_release_offline(self, epoch, tmp_path):
        _src, obj_v1, _ = epoch
        src = tmp_path / "cli-src"
        shutil.copytree(support.SOURCETREE, src)
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(tmp_path),
            "GCW_RELEASE_API_BASE": str(obj_v1),
        }
        proc = subprocess.run(
            ["/usr/bin/python3", "-m", "installer", "install", "skill:base-skill",
             "--profile", "zcode", "--from", f"release@{TAG_V1}",
             "--source", str(src),
             "--home", str(tmp_path / ".zcode"), "--state-root", str(tmp_path / "state")],
            capture_output=True, text=True, env=env, cwd=str(REPO_ROOT), timeout=120,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert f"release: {TAG_V1}" in proc.stdout
        assert (tmp_path / ".zcode" / "skills" / "base-skill" / "SKILL.md").is_file()
        lock = load_lock(tmp_path / "state" / "zcode" / "gcw.lock")
        assert lock.release == TAG_V1 and lock.channel == "release"


# ---------------------------------------------------------------------------
# rollback from release assets (spec §7)
# ---------------------------------------------------------------------------

class TestRollbackFromRelease:
    def test_rollback_to_release_epoch_whole_zip(self, epoch, tmp_path):
        _src, obj_v1, obj_v2 = epoch
        state = tmp_path / "state"
        engine = support.make_engine("zcode", tmp_path / "src", state)
        install_from_release(engine, Seed.all(), tag=TAG_V2, transport=LocalDirTransport(obj_v2))
        assert (tmp_path / ".zcode" / "skills" / "late-arrival" / "SKILL.md").is_file()
        v2_lock_digest = file_lock_digest(state / "zcode" / "gcw.lock")

        rb = rollback(engine, to=f"release@{TAG_V1}", transport=LocalDirTransport(obj_v1))
        assert rb.target == f"release@{TAG_V1}"
        assert rb.from_release, "release@ rollback sources bytes from the zip"
        assert "skill:late-arrival" in rb.removed
        assert not (tmp_path / ".zcode" / "skills" / "late-arrival").exists()

        new_lock = load_lock(state / "zcode" / "gcw.lock")
        assert (new_lock.channel, new_lock.release) == ("release", TAG_V1)
        assert new_lock.previous_lock_digest == v2_lock_digest, "rollback must be rollbackable"

        # byte-identity vs a FRESH install of the same release epoch —
        # into the SAME (already deployed) home with a fresh state root:
        # the G1 root-collision gate reads that shape as UNCLAIMED-ROOT
        # (D-MH1: GCW artifacts + zero records), and the named
        # --adopt-root unlock is the documented re-claim (records only);
        # the deploys then no-churn-refresh the adopted records, so the
        # state comparison stays exact.
        fresh_state = tmp_path / "fresh-state"
        fresh_engine = support.make_engine("zcode", tmp_path / "fresh-src", fresh_state)
        install_from_release(
            fresh_engine, Seed.all(), tag=TAG_V1, transport=LocalDirTransport(obj_v1),
            adopt_root=True,
        )
        assert normalized_state(fresh_state, "zcode") == normalized_state(state, "zcode")

    def test_archive_rollback_zip_leg_serves_bytes_into_cache(self, epoch, tmp_path):
        _src, obj_v1, obj_v2 = epoch
        state = tmp_path / "state"
        engine = support.make_engine("zcode", tmp_path / "src", state)
        install_from_release(engine, Seed.all(), tag=TAG_V1, transport=LocalDirTransport(obj_v1))
        install_from_release(engine, Seed.all(), tag=TAG_V2, transport=LocalDirTransport(obj_v2))
        # force the zip leg: drop every component artifact, keep the release slot
        shutil.rmtree(state / "cache" / "artifacts")
        rb = rollback(engine, previous=True)
        assert rb.from_release, "manifest-era archive rollback must use the release zip leg"
        assert rb.from_git == [], "git interim must not fire when the zip leg serves bytes"
        assert not rb.zip_leg_note
        cache_index = json.loads((state / "cache" / "index.json").read_text(encoding="utf-8"))
        refilled = [e for e in cache_index["entries"] if e["fetched_from"] == f"release:{TAG_V1}"]
        assert refilled, "zip-leg bytes must flow into the cache (spec §7)"

    def test_offline_zip_unavailable_falls_back_to_git_with_note(self, epoch, tmp_path, monkeypatch):
        src, obj_v1, obj_v2 = epoch
        state = tmp_path / "state"
        engine = support.make_engine("zcode", src, state)
        install_from_release(engine, Seed.all(), tag=TAG_V1, transport=LocalDirTransport(obj_v1))
        install_from_release(engine, Seed.all(), tag=TAG_V2, transport=LocalDirTransport(obj_v2))
        # offline: no release slot, an empty local transport dir (fetch refuses)
        shutil.rmtree(state / "cache")
        empty = tmp_path / "obj-empty"
        empty.mkdir()
        monkeypatch.setenv("GCW_RELEASE_API_BASE", str(empty))
        rb = rollback(engine, previous=True)
        assert rb.zip_leg_note, "unavailable zip leg must be a recorded note, not silence"
        assert rb.from_git, "digest-verified git interim serves the fallback"
        fresh_state = tmp_path / "fresh-state"
        fresh_engine = support.make_engine("zcode", tmp_path / "fresh-src", fresh_state)
        # same home, fresh state root: the G1 gate's UNCLAIMED-ROOT shape —
        # the named --adopt-root unlock re-claims before the deploys (D-MH1)
        install_from_release(
            fresh_engine, Seed.all(), tag=TAG_V1, transport=LocalDirTransport(obj_v1),
            adopt_root=True,
        )
        assert normalized_state(fresh_state, "zcode") == normalized_state(state, "zcode")

    def test_unknown_release_refuses_fail_closed(self, epoch, tmp_path):
        _src, _obj_v1, _ = epoch
        engine = support.make_engine("zcode", tmp_path / "src", tmp_path / "state")
        engine.install(Seed.all())
        empty = tmp_path / "obj-empty"
        empty.mkdir()
        with pytest.raises(InstallerError) as e:
            rollback(engine, to="release@v0.0.0-nonexistent", transport=LocalDirTransport(empty))
        assert e.value.code == RELEASE_FETCH

    def test_pre_f3_git_interim_untouched(self, tmp_path):
        """MUST-5 regression anchor at the Ф3 boundary: a DEV-channel lock
        (no release pointer) rolls back through cache/git exactly as in Ф2."""
        src = support.make_source(tmp_path, history=True)
        state = tmp_path / "state"
        engine = support.make_engine("zcode", src, state)
        engine.install(Seed.all())
        before = support.ownership_digests(state, "zcode")
        support.mutate_v2(src)
        rep = update(engine)
        assert rep.changed
        shutil.rmtree(state / "cache")
        rb = rollback(engine, previous=True)
        assert rb.from_git, "pre-Ф3 epoch: git interim stays the fallback"
        after = support.ownership_digests(state, "zcode")
        assert before == after, "dev-channel rollback must remain byte-identical"

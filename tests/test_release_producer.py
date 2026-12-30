"""Ф3 producer tooling (release channel, GWS lane).

Covers the TL brief's test list for the digest-manifest producer:

  1. double zip build == byte equality (VG-13 applied to packaging,
     incl. machine-TZ independence via gmtime);
  2. generation from a fixture tree == a schema-valid
     gcw.digest-manifest/1 document (jsonschema + the stdlib structural
     fallback, negative schema cases);
  3. the digest-contour rehearsal is GREEN — which by construction means
     the clean leg verifies AND every tamper leg (zip byte, manifest
     digest, payload byte) is REFUSED;
  4. roundtrip with the validation script (valid passes; a tampered
     manifest and a tampered zip both refuse);
  5. THE FORMULA SEAM: the frozen spec §2 text vs the live engine's
     ``installer.index.tree_digest`` — divergence fails CI in either
     direction (TL brief: «formula divergence is a finding, not silence»);
  6. prepare_payload.sh composition: the ratified allowlist keeps the hub
     + canon + installer, strips legacy carriers (TL verdict 2026-11-24).

Sequential discipline: every check runs its producer CLI in a fresh
``python3 -I`` interpreter (no shared-module leakage, stdlib-only job
parity). No test touches the network; nothing is published.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts" / "release"
PY = sys.executable

COMMIT_40HEX = "b" * 40
FIXED_EPOCH = 315532800  # 1980-01-01Z — fixture zip mtime (commit is not a git object)


def run(script: str | Path, *args: str, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    # Hermetic to the desk: no release credential and no real API endpoint may
    # reach a test. The chain fetch resolves a token from the env and then
    # from the credential store (GH_TOKEN_FILE), so both are neutralised, and
    # a bare --chain-previous-tag fails fast against a dead loopback port.
    for var in ("GCW_RELEASE_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"):
        env.pop(var, None)
    env["GH_TOKEN_FILE"] = "/nonexistent/gh_token-for-tests"
    env.setdefault("GCW_RELEASE_API_BASE", "http://127.0.0.1:9")
    env.update(env_extra or {})
    return subprocess.run(
        [PY, "-I", str(SCRIPTS / script), *[str(a) for a in args]],
        capture_output=True, text=True, env=env, timeout=300, cwd=str(ROOT))


def write_canon(payload: Path) -> None:
    """canon/registry.md + canon/manifest.json pinning it (spec §1: a release
    without its canon epoch is not shippable)."""
    canon = payload / "canon"
    canon.mkdir(parents=True, exist_ok=True)
    registry = canon / "registry.md"
    registry.write_text(
        "# GCW canon registry\n\n"
        "### CR-001\n\n"
        "Rule: producer tests pin the canon gate.\n"
        "Scope: tests. Status: active. Always-on: true. Class: M.\n\n",
        encoding="utf-8")
    reg_sha = hashlib.sha256(registry.read_bytes()).hexdigest()
    (canon / "manifest.json").write_text(
        json.dumps({"sha256": reg_sha, "updated": "2026-11-24T00:00:00Z"}, indent=2) + "\n",
        encoding="utf-8")


@pytest.fixture
def payload(tmp_path: Path) -> Path:
    """Minimal fixture tree: one skill + one agent + canon + installer stub."""
    p = tmp_path / "payload"
    skill = p / "skills" / "demo-skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: demo-skill\n"
        "description: (GCW) demo skill for producer fixtures\n"
        "user-invocable: false\n"
        "kind: skill\n"
        "version: 1.2.3\n---\n\nbody\n", encoding="utf-8")
    agents = p / "agents"
    agents.mkdir(parents=True)
    (agents / "demo-agent.agent.md").write_text(
        "---\nname: \"GCW: Demo Agent\"\n"
        "description: demo agent for producer fixtures\n"
        "kind: agent\n"
        "version: 0.2.0\n---\n\nbody\n", encoding="utf-8")
    write_canon(p)
    return p


def build_assets(payload: Path, out: Path, tag: str, *extra: str,
                 env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    out.mkdir(parents=True, exist_ok=True)
    rc = run("build_release_zip.py", "--payload", payload, "--out", out,
             "--tag", tag, "--commit", COMMIT_40HEX,
             "--source-date-epoch", str(FIXED_EPOCH), env_extra=env_extra)
    if rc.returncode != 0:
        return rc
    # the manifest rides the SAME pinned epoch as the zip (defect #8): a
    # fixture commit is not a git object — the epoch must be pinned here
    # exactly as for build_release_zip (one epoch, two artifacts).
    return run("generate_digest_manifest.py", "--payload", payload, "--zip", out / f"{tag}.zip",
               "--out-dir", out, "--tag", tag, "--commit", COMMIT_40HEX,
               "--source-date-epoch", str(FIXED_EPOCH), *extra,
               env_extra=env_extra)


# ── 1. deterministic packaging (VG-13) ───────────────────────────────────────


def test_double_build_is_byte_identical(payload: Path, tmp_path: Path) -> None:
    out1, out2 = tmp_path / "one", tmp_path / "two"
    for out in (out1, out2):
        rc = build_assets(payload, out, "v9.0.1")
        assert rc.returncode == 0, rc.stderr + rc.stdout
    a = (out1 / "v9.0.1.zip").read_bytes()
    b = (out2 / "v9.0.1.zip").read_bytes()
    assert a == b, "double build diverged — VG-13 packaging determinism is broken"
    # the informational sidecar is a pure function of the zip bytes
    assert (out1 / "v9.0.1.zip.sha256").read_bytes() == (out2 / "v9.0.1.zip.sha256").read_bytes()
    # the manifest too, since defect #8: created_at pins the release epoch,
    # so one payload+commit+epoch is byte-identical — the frozen digest
    # manifest is repeatable and a retry attach reads SKIP, not "differs"
    assert ((out1 / "v9.0.1.digest-manifest.json").read_bytes()
            == (out2 / "v9.0.1.digest-manifest.json").read_bytes()), \
        "digest manifest is not reproducible — created_at must pin the epoch"


def test_build_is_timezone_independent(payload: Path, tmp_path: Path) -> None:
    """gmtime-based date fields: the bytes never depend on the machine TZ."""
    out1, out2 = tmp_path / "tzA", tmp_path / "tzB"
    rc1 = build_assets(payload, out1, "v9.0.2", env_extra={"TZ": "Asia/Tokyo"})
    rc2 = build_assets(payload, out2, "v9.0.2", env_extra={"TZ": "UTC"})
    for rc in (rc1, rc2):
        assert rc.returncode == 0, rc.stderr + rc.stdout
    assert (out1 / "v9.0.2.zip").read_bytes() == (out2 / "v9.0.2.zip").read_bytes()
    assert ((out1 / "v9.0.2.digest-manifest.json").read_bytes()
            == (out2 / "v9.0.2.digest-manifest.json").read_bytes())


def test_commit_time_epoch_resolved_from_git(payload: Path, tmp_path: Path) -> None:
    """Without an override the zip mtime epoch = the release commit's time
    (the TL brief rule); with a fake commit the tool must fail loud."""
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()
    out = tmp_path / "git-epoch"
    rc = run("build_release_zip.py", "--payload", payload, "--out", out,
             "--tag", "v9.0.3", "--commit", head)
    assert rc.returncode == 0, rc.stderr + rc.stdout
    assert "epoch" in rc.stdout
    out2 = tmp_path / "fake-commit"
    rc = run("build_release_zip.py", "--payload", payload, "--out", out2,
             "--tag", "v9.0.4", "--commit", COMMIT_40HEX)
    assert rc.returncode != 0
    assert "source-date-epoch" in (rc.stderr + rc.stdout)


def test_refuses_overwrite_and_bad_inputs(payload: Path, tmp_path: Path) -> None:
    out = tmp_path / "ow"
    rc = build_assets(payload, out, "v9.0.5")
    assert rc.returncode == 0, rc.stderr + rc.stdout
    rc = run("build_release_zip.py", "--payload", payload, "--out", out,
             "--tag", "v9.0.5", "--commit", COMMIT_40HEX, "--source-date-epoch", str(FIXED_EPOCH))
    assert rc.returncode != 0 and "overwrite" in (rc.stderr + rc.stdout)
    rc = run("build_release_zip.py", "--payload", payload, "--out", tmp_path,
             "--tag", "bad tag!", "--commit", COMMIT_40HEX, "--source-date-epoch", str(FIXED_EPOCH))
    assert rc.returncode != 0


# ── 2. schema-valid manifest from a fixture tree ─────────────────────────────


def test_generated_manifest_is_schema_valid(payload: Path, tmp_path: Path) -> None:
    out = tmp_path / "assets"
    rc = build_assets(payload, out, "v9.1.0")
    assert rc.returncode == 0, rc.stderr + rc.stdout
    manifest = json.loads((out / "v9.1.0.digest-manifest.json").read_text())

    schema = json.loads((ROOT / "schemas" / "digest-manifest.schema.json").read_text())
    import jsonschema
    jsonschema.validate(manifest, schema)  # full validator — the CI layer

    sys.path.insert(0, str(SCRIPTS))
    import release_assets as ra
    assert ra.structural_validate(manifest, schema) == []  # stdlib fallback layer agrees

    # field-level contract spots
    assert manifest["format"] == "gcw.digest-manifest/1"
    assert manifest["digest_algorithm"] == "sha256-tree-v1"
    assert manifest["artifacts"]["zip"] == "v9.1.0.zip"
    assert manifest["artifacts"]["zip_sha256"] == ra.sha256_file(out / "v9.1.0.zip")
    assert manifest["generator"]["name"] == "gcw-installer"  # from installer.lock.GENERATOR
    assert manifest["chain"] == {"previous_tag": None, "previous_manifest_sha256": None}
    assert manifest["canon"]["cr_count"] == 1  # the fixture registry carries CR-001
    kinds = {c["kind"] for c in manifest["components"]}
    assert kinds == {"skill", "agent"} and len(manifest["components"]) == 2
    skill = next(c for c in manifest["components"] if c["kind"] == "skill")
    assert (skill["version"], skill["id"]) == ("1.2.3", "demo-skill")
    # engine rendering of a dir carrier (F-06 granularity; no trailing slash)
    assert skill["source_path"] == "skills/demo-skill"


def test_manifest_rules_never_listed_and_canon_pin_enforced(payload: Path, tmp_path: Path) -> None:
    """К-3: rules ride the canon block; a broken canon pin refuses generation."""
    out = tmp_path / "assets"
    rc = build_assets(payload, out, "v9.1.1a")
    assert rc.returncode == 0, rc.stderr + rc.stdout
    manifest = json.loads((out / "v9.1.1a.digest-manifest.json").read_text())
    assert all(c["kind"] != "rule" for c in manifest["components"])
    assert manifest["canon"]["cr_count"] >= 1  # the CR-001 rule lives in the canon block

    broken = tmp_path / "broken"
    shutil.copytree(payload, broken)
    bm = json.loads((broken / "canon" / "manifest.json").read_text())
    bm["sha256"] = "0" * 64
    (broken / "canon" / "manifest.json").write_text(json.dumps(bm))
    broken_out = tmp_path / "broken-out"
    rc = build_assets(broken, broken_out, "v9.1.1b")
    assert rc.returncode != 0
    assert "canon" in (rc.stdout + rc.stderr)


def test_structural_validator_negative_cases(payload: Path, tmp_path: Path) -> None:
    out = tmp_path / "assets"
    rc = build_assets(payload, out, "v9.1.2")
    assert rc.returncode == 0, rc.stderr + rc.stdout
    manifest = json.loads((out / "v9.1.2.digest-manifest.json").read_text())
    schema = json.loads((ROOT / "schemas" / "digest-manifest.schema.json").read_text())
    sys.path.insert(0, str(SCRIPTS))
    import release_assets as ra

    for mutate, frag in (
        (lambda m: m.pop("canon"), "missing required"),
        (lambda m: m.update(digest_algorithm="md5"), "const"),
        (lambda m: m["components"].append({"kind": "rule", "id": "CR-001",
                                           "version": "0.0.0", "digest": "sha256:" + "0" * 64,
                                           "source_path": "canon/registry.md",
                                           "carrier": "canon/registry.md"}), "enum"),
        (lambda m: m.update(unexpected="x"), "additional"),
    ):
        bad = json.loads(json.dumps(manifest))
        mutate(bad)
        errs = ra.structural_validate(bad, schema)
        assert errs, f"structural validator missed a schema violation ({frag})"


def test_chain_from_previous_manifest(payload: Path, tmp_path: Path) -> None:
    out1 = tmp_path / "r1"
    rc = build_assets(payload, out1, "v9.2.0")
    assert rc.returncode == 0, rc.stderr + rc.stdout
    prev = out1 / "v9.2.0.digest-manifest.json"

    out2 = tmp_path / "r2"
    rc = build_assets(payload, out2, "v9.2.1", "--chain-from", prev)
    assert rc.returncode == 0, rc.stderr + rc.stdout
    chain = json.loads((out2 / "v9.2.1.digest-manifest.json").read_text())["chain"]
    assert chain["previous_tag"] == "v9.2.0"  # derived from the previous manifest itself
    assert chain["previous_manifest_sha256"] == hashlib.sha256(prev.read_bytes()).hexdigest()

    out3 = tmp_path / "r3"
    rc = build_assets(payload, out3, "v9.2.2", "--chain-previous-tag", "v9.2.0")
    assert rc.returncode != 0  # REST fetch without a token/network → fail loud, never guess


# ── 3. the rehearsal proves the detector ─────────────────────────────────────


def test_rehearsal_green_means_tamper_legs_caught(payload: Path, tmp_path: Path) -> None:
    rc = run("rehearse_digest_contour.py", "--payload", payload, "--tag", "v9.3.0",
             "--commit", COMMIT_40HEX, "--source-date-epoch", str(FIXED_EPOCH))
    assert rc.returncode == 0, rc.stderr + rc.stdout
    out = rc.stdout
    # by construction a red leg fails the run — a green run asserts all legs
    assert "leg clean: OK" in out
    for leg in ("N1-zip-flip-refused", "N2-digest-flip-refused",
                "N3a-old-manifest-vs-rebuilt-zip", "N3b-flipped-tree-recompute"):
        assert f"leg {leg}: OK" in out, out
    assert "VERDICT — GREEN" in out


# ── 4. roundtrip with the validation script ──────────────────────────────────


def test_validate_roundtrip_accepts_clean_and_refuses_tamper(payload: Path, tmp_path: Path) -> None:
    out = tmp_path / "assets"
    rc = build_assets(payload, out, "v9.4.0")
    assert rc.returncode == 0, rc.stderr + rc.stdout
    manifest = out / "v9.4.0.digest-manifest.json"
    zip_path = out / "v9.4.0.zip"
    sidecar = out / "v9.4.0.zip.sha256"

    rc = run("validate_digest_manifest.py", "--manifest", manifest, "--zip", zip_path,
             "--sha-file", sidecar, "--expected-tag", "v9.4.0")
    assert rc.returncode == 0, rc.stdout + rc.stderr

    # source-tree contour too (staging payload leg)
    rc = run("validate_digest_manifest.py", "--manifest", manifest, "--payload", payload)
    assert rc.returncode == 0, rc.stdout + rc.stderr

    # tampered manifest digest → refuse
    bad = json.loads(manifest.read_text())
    d = bad["components"][0]["digest"]
    bad["components"][0]["digest"] = "sha256:" + ("0" if d[7] != "0" else "1") + d[8:]
    bad_manifest = out / "bad.json"
    bad_manifest.write_text(json.dumps(bad, indent=2))
    rc = run("validate_digest_manifest.py", "--manifest", bad_manifest, "--zip", zip_path)
    assert rc.returncode == 1 and "DIGEST-MISMATCH" in rc.stdout

    # tampered zip byte → refuse
    tzip = out / "tampered.zip"
    tzip.write_bytes(zip_path.read_bytes())
    with tzip.open("r+b") as f:
        size = f.seek(0, 2)
        f.seek(size // 2)
        b = f.read(1)
        f.seek(size // 2)
        f.write(bytes([b[0] ^ 0x01]))
    rc = run("validate_digest_manifest.py", "--manifest", manifest, "--zip", tzip)
    assert rc.returncode == 1 and "REFUSED" in rc.stdout

    # wrong expected tag → refuse (row 1)
    rc = run("validate_digest_manifest.py", "--manifest", manifest, "--zip", zip_path,
             "--expected-tag", "v0.0.0-nope")
    assert rc.returncode == 1 and "MANIFEST-MISMATCH" in rc.stdout

    # schema-only mode works without a tree source
    rc = run("validate_digest_manifest.py", "--manifest", manifest)
    assert rc.returncode == 0


# ── 5. THE FORMULA SEAM — spec §2 text vs the live engine ────────────────────


def test_spec_formula_matches_engine_tree_digest() -> None:
    """The TL brief's «сверь формулы» as a permanent CI pin.

    Renders the §2 formula EXACTLY as the ratified spec text states it
    (relpaths sorted by UTF-8 bytes; sha256 over the line list
    `<file-sha256-hex>  <relpath>\n`, two spaces = the sha256sum output
    form; `sha256:` prefix) and demands byte equality with the engine's
    own installer.index.tree_digest. A drift on EITHER side fails here.
    (History: this pin once refused a producer-wave §2 prose revision
    that wrongly described a NUL-chunk formula — the spec was corrected
    to the ratified line-list form, see digest-manifest-v1.md §2.)
    """
    sys.path.insert(0, str(ROOT))
    from installer.index import tree_digest  # the live engine (origin/main b2c3bf1)

    files = {
        "b.txt": b"second",
        "a/nested.txt": b"",
        "a.txt": "first file with unicode ✓".encode("utf-8"),
        "z/last.bin": bytes(range(256)),
    }
    h = hashlib.sha256()
    for rel in sorted(files, key=lambda r: r.encode("utf-8")):
        h.update(hashlib.sha256(files[rel]).hexdigest().encode("ascii"))
        h.update(b"  ")
        h.update(rel.encode("utf-8"))
        h.update(b"\n")
    spec_rendering = "sha256:" + h.hexdigest()
    assert tree_digest(files) == spec_rendering, (
        "FORMULA DIVERGENCE: installer.index.tree_digest no longer matches the "
        "normative §2 rendering — a finding against either the engine or the spec")
    # empty tree = sha256 of the empty byte string
    assert tree_digest({}) == "sha256:" + hashlib.sha256(b"").hexdigest()


def test_asset_naming_seam() -> None:
    sys.path.insert(0, str(SCRIPTS))
    import release_assets as ra
    zip_name, sha_name, manifest_name = ra.asset_names("v1.2.3")
    assert (zip_name, sha_name, manifest_name) == (
        "v1.2.3.zip", "v1.2.3.zip.sha256", "v1.2.3.digest-manifest.json")
    # the seam notice never lies about what was verified
    note = ra.check_asset_names_seam()
    assert isinstance(note, str) and note


# ── 6. prepare_payload.sh composition (TL verdict allowlist) ─────────────────


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "installer").mkdir(parents=True)
    (repo / "installer" / "__init__.py").write_text("# engine\n")
    write_canon(repo)
    skill = repo / "skills" / "hub-skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: hub-skill\n"
                                    "description: hub\n---\nbody\n", encoding="utf-8")
    (repo / "agents").mkdir()
    (repo / "agents" / "hub.agent.md").write_text(
        "---\nname: Hub\ndescription: hub agent\n---\nbody\n", encoding="utf-8")
    (repo / "models.yaml").write_text("models: []\n", encoding="utf-8")
    (repo / "tool-profiles.yaml").write_text("profiles: []\n", encoding="utf-8")
    (repo / "schemas").mkdir()
    (repo / "schemas" / "x.schema.json").write_text("{}", encoding="utf-8")
    (repo / "templates").mkdir()
    (repo / "templates" / "T.md").write_text("template\n", encoding="utf-8")
    # legacy carriers that MUST be stripped
    (repo / "skills-canonical").mkdir()
    (repo / "skills-canonical" / "old.SKILL.md").write_text("legacy\n", encoding="utf-8")
    plug = repo / "plugins" / "p1"
    (plug / "skills" / "leak").mkdir(parents=True)
    (plug / "skills" / "leak" / "SKILL.md").write_text("legacy copy\n", encoding="utf-8")
    (plug / "agents").mkdir()
    (plug / "agents" / "leak.agent.md").write_text("legacy copy\n", encoding="utf-8")
    (plug / "prompts").mkdir()
    (plug / "prompts" / "keep.prompt.md").write_text("private asset — KEEPS\n", encoding="utf-8")
    (plug / "plugin.json").write_text(json.dumps({
        "name": "p1", "description": "fixture plugin", "version": "1.0.0",
        "skills": [], "agents": []}), encoding="utf-8")
    # dev-tree dirs that MUST be stripped
    for junk in ("docs", "tests", "scripts", "integrations", "drafts"):
        (repo / junk).mkdir()
        (repo / junk / "junk.txt").write_text("junk\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c",
                    "user.name=t", "commit", "-qm", "fixture"], check=True)
    return repo


def test_prepare_payload_composition_allowlist(git_repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "payload"
    head = subprocess.run(["git", "-C", str(git_repo), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()
    rc = subprocess.run(["bash", str(SCRIPTS / "prepare_payload.sh"),
                         "--commit", head, "--out", str(out),
                         "--content-file", str(SCRIPTS / "release-content.txt"),
                         "--repo", str(git_repo)],
                        capture_output=True, text=True, timeout=120)
    assert rc.returncode == 0, rc.stdout + rc.stderr

    # the ratified composition KEEPS
    for kept in ("installer/__init__.py", "canon/registry.md", "canon/manifest.json",
                 "skills/hub-skill/SKILL.md", "agents/hub.agent.md",
                 "models.yaml", "tool-profiles.yaml", "schemas/x.schema.json",
                 "templates/T.md", "plugins/p1/plugin.json",
                 "plugins/p1/prompts/keep.prompt.md"):
        assert (out / kept).is_file(), f"composition lost {kept}"
    # … and STRIPS (TL verdict: integrations/docs/tests/scripts/skills-canonical/
    # legacy plugins carriers)
    for stripped in ("docs", "tests", "scripts", "integrations", "drafts",
                     "skills-canonical", "plugins/p1/skills", "plugins/p1/agents"):
        assert not (out / stripped).exists(), f"composition leaked {stripped}"


def test_prepare_payload_refuses_incomplete_composition(git_repo: Path, tmp_path: Path) -> None:
    """A payload that would ship without canon or installer fails loud here,
    before any downstream gate can build a manifest over it."""
    broken_repo = tmp_path / "broken-repo"
    shutil.copytree(git_repo, broken_repo)
    (broken_repo / "canon" / "registry.md").unlink()
    subprocess.run(["git", "-C", str(broken_repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(broken_repo), "-c", "user.email=t@t", "-c",
                    "user.name=t", "commit", "-qm", "break canon"], check=True)
    head = subprocess.run(["git", "-C", str(broken_repo), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()
    out = tmp_path / "payload-broken"
    rc = subprocess.run(["bash", str(SCRIPTS / "prepare_payload.sh"),
                         "--commit", head, "--out", str(out),
                         "--content-file", str(SCRIPTS / "release-content.txt"),
                         "--repo", str(broken_repo)],
                        capture_output=True, text=True, timeout=120)
    assert rc.returncode != 0 and "canon" in rc.stderr


# ---------------------------------------------------------------------------
# default release repo resolution (supply chain: Korrnals/GCW, not a foreign org)
# mirror of the consumer lane's TestDefaultRepoResolution (test_hub_f3_release.py)
# ---------------------------------------------------------------------------

import importlib.util  # noqa: E402

_ra_spec = importlib.util.spec_from_file_location(
    "release_assets", SCRIPTS / "release_assets.py")
assert _ra_spec and _ra_spec.loader
release_assets = importlib.util.module_from_spec(_ra_spec)
_ra_spec.loader.exec_module(release_assets)


class TestDefaultRepoResolution:
    """DEFAULT_RELEASE_REPO pin + GCW_RELEASE_REPO override (producer leg).

    Regression: the producer default once pointed at a foreign org
    (vesmaro/GCW) — publishing release assets there leaks artifacts and
    fails on rights. Offline discipline kept: the REST fetch leg is
    monkeypatched, the spec §6 resolution line in resolve_chain runs for
    real.
    """

    @pytest.fixture(autouse=True)
    def _clean_env(self, monkeypatch):
        for var in ("GCW_RELEASE_REPO", "GCW_RELEASE_API_BASE",
                    "GCW_RELEASE_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"):
            monkeypatch.delenv(var, raising=False)

    @staticmethod
    def _resolve(captured: list[str], monkeypatch) -> dict:
        def fake_fetch(repo: str, tag: str, token: str) -> bytes:
            captured.append(repo)
            return f'{{"tag": "{tag}"}}'.encode()

        monkeypatch.setattr(release_assets, "fetch_previous_manifest_bytes", fake_fetch)
        return release_assets.resolve_chain(
            chain_from=None, previous_tag="v0.44.0", chain_repo=None)

    def test_default_repo_is_korrnals(self) -> None:
        assert release_assets.DEFAULT_RELEASE_REPO == "Korrnals/GCW"

    def test_default_without_env_is_korrnals(self, monkeypatch) -> None:
        captured: list[str] = []
        chain = self._resolve(captured, monkeypatch)
        assert captured == ["Korrnals/GCW"]
        assert chain == {"previous_tag": "v0.44.0",
                         "previous_manifest_sha256": hashlib.sha256(
                             b'{"tag": "v0.44.0"}').hexdigest()}

    def test_env_override_wins(self, monkeypatch) -> None:
        monkeypatch.setenv("GCW_RELEASE_REPO", "acme/other")
        captured: list[str] = []
        self._resolve(captured, monkeypatch)
        assert captured == ["acme/other"]

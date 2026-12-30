#!/usr/bin/env python3
"""generate_digest_manifest.py — digest manifest generator (Ф3 producer, step 6b).

Produces <tag>.digest-manifest.json + <tag>.zip.sha256 from a staging
payload and the already-built release zip, per the frozen contract
gcw.digest-manifest/1 (schemas/digest-manifest-v1.md — normative).

Reproducibility: created_at is pinned to the release epoch (the commit's
time, or --source-date-epoch) — the same epoch the zip was built with — so
rebuilding one payload+commit yields a byte-identical manifest (defect #8).

Single-source-of-truth discipline:
  - component digests come from the engine package INSIDE the payload
    (installer.index.build_index / tree_digest) — never re-implemented;
  - the generator stamp (name, version) comes from the SAME payload's
    installer.lock.GENERATOR (the released installer is the contract
    authority; spec §9 synchronized-release rule);
  - canon block: byte pins + CR count from the engine's own index;
    a canon pin mismatch refuses here exactly as the release channel
    would refuse at install;
  - chain provenance (--chain-from file | --chain-previous-tag tag via
    REST/Bearer) — never guessed, nulls on the first asset release.

The produced document is validated against the frozen schema before it
is written (jsonschema when importable, stdlib structural validator
otherwise; CI runs the full validator in make test).

Exit: 0 ok; 2 usage; 3 fatal.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Staging hygiene, set BEFORE any import: this tool imports the engine FROM
# the payload (step 6b, after the zip was built at 6a) and must not leave
# .pyc files in the staging tree — a zip rebuilt from that tree would ship
# them. It runs as `python3 -I`, which ignores PYTHONDONTWRITEBYTECODE, so
# the in-process flag is the switch that holds (release_assets sets it too,
# at the engine-import choke point).
sys.dont_write_bytecode = True

sys.path.insert(0, str(Path(__file__).resolve().parent))

import release_assets as ra  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="generate the gcw.digest-manifest/1 document")
    ap.add_argument("--payload", required=True, type=Path, help="staging payload dir")
    ap.add_argument("--zip", required=True, type=Path, help="the built <tag>.zip (byte pin source)")
    ap.add_argument("--out-dir", required=True, type=Path, help="output dir for manifest+sidecar")
    ap.add_argument("--tag", required=True, help="release tag, e.g. v0.44.0")
    ap.add_argument("--commit", required=True, help="release commit sha (40-hex) — repo_commit")
    ap.add_argument("--chain-from", type=Path, default=None,
                    help="path to the PREVIOUS release manifest (chain provenance; "
                         "the previous tag is taken from --chain-previous-tag or "
                         "derived from the file's own tag field)")
    ap.add_argument("--chain-previous-tag", default=None,
                    help="previous release tag — with --chain-from it is the label; "
                         "alone it triggers the REST fetch (spec §6)")
    ap.add_argument("--chain-repo", default=None,
                    help="OWNER/NAME for the REST chain fetch (default GCW_RELEASE_REPO)")
    ap.add_argument("--source-date-epoch", type=int, default=None,
                    help="fixed created_at epoch override — the SAME value the zip builder "
                         "received, so manifest and zip pin one epoch (fixture runs pin it)")
    ap.add_argument("--repo", type=Path, default=ra.REPO_ROOT,
                    help="repo used to resolve the commit time (default: this repo)")
    args = ap.parse_args()

    if not ra.TAG_RE.match(args.tag):
        raise SystemExit(f"generate_digest_manifest: malformed tag {args.tag!r}")
    if not ra.REPO_COMMIT_RE.match(args.commit):
        raise SystemExit(f"generate_digest_manifest: --commit must be 40-hex, got {args.commit!r}")

    payload: Path = args.payload.resolve()
    zip_path: Path = args.zip.resolve()
    if not payload.is_dir():
        raise SystemExit(f"generate_digest_manifest: payload dir missing: {payload}")
    if not zip_path.is_file():
        raise SystemExit(f"generate_digest_manifest: zip missing: {zip_path}")
    out: Path = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)

    _, sha_name, manifest_name = ra.asset_names(args.tag)
    manifest_path = out / manifest_name
    sha_path = out / sha_name
    for p in (manifest_path, sha_path):
        if p.exists():
            raise SystemExit(f"generate_digest_manifest: refusing to overwrite {p}")

    print(ra.check_asset_names_seam())

    index_mod, lock_mod = ra.load_payload_engine(payload, fallback_repo=ra.REPO_ROOT)
    index = index_mod.build_index(payload)

    # created_at is pinned to the SAME epoch the zip's fixed mtime uses
    # (commit time, or the explicit override) — defect #8: a wall-clock stamp
    # made two builds of one payload+zip differ, so retry attaches read
    # "digest differs" on the manifest and the frozen-manifest gate lost its
    # reproducibility. One epoch, two artifacts.
    epoch = ra.resolve_zip_epoch(args.commit, args.repo.resolve(), args.source_date_epoch)
    manifest = ra.build_manifest(tag=args.tag, commit=args.commit, payload=payload,
                                 zip_path=zip_path, index=index, lock_mod=lock_mod,
                                 created_at=ra.created_at_from_epoch(epoch))
    if args.chain_from or args.chain_previous_tag:
        manifest["chain"] = ra.resolve_chain(chain_from=args.chain_from,
                                             previous_tag=args.chain_previous_tag,
                                             chain_repo=args.chain_repo)

    errors = ra.validate_manifest_document(manifest, ra.REPO_ROOT)
    if errors:
        for e in errors:
            print(f"generate_digest_manifest: SCHEMA — {e}", file=sys.stderr)
        raise SystemExit("FATAL — generated manifest violates the frozen schema; refusing to ship")
    jsonschema_note = "jsonschema" if not ra.structural_only() else "stdlib structural"

    manifest_path.write_bytes(ra.manifest_bytes(manifest))
    sha_path.write_bytes(ra.sidecar_bytes(manifest["artifacts"]["zip_sha256"], zip_path.name))
    print(f"generate_digest_manifest: {manifest_name} — {len(manifest['components'])} components, "
          f"canon cr_count={manifest['canon']['cr_count']}, "
          f"zip_sha256 {manifest['artifacts']['zip_sha256'][:19]}…, "
          f"generator {manifest['generator']['name']}/{manifest['generator']['version']}, "
          f"schema check: {jsonschema_note} validator, valid")
    print(f"generate_digest_manifest: {sha_name} written")
    return 0


if __name__ == "__main__":
    sys.exit(main())

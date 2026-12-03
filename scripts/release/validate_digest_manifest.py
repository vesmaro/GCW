#!/usr/bin/env python3
"""validate_digest_manifest.py — manifest validator (Ф3 producer tooling).

Two layers, same frozen contract:
  1. SCHEMA: the manifest document is validated against
     schemas/digest-manifest.schema.json (jsonschema when importable,
     stdlib structural validator otherwise — the cluster job is
     stdlib-only; CI runs the full validator via make test);
  2. CONTOUR: digests are RECOMPUTED from bytes and compared:
       --zip         → zip byte gate + guarded unpack + §1.3 field-by-field
                       comparison against the UNPACKED tree (the engine that
                       ships IN the zip computes the digests);
       --sha-file    → sidecar agreement (two published pins never disagree);
       --payload     → the same comparison against a staging source tree;
       --expected-tag→ row 1 tag equality.
  At least one tree source (--zip or --payload) is required for the
  contour layer; schema-only runs are allowed explicitly.

Exit: 0 valid/intact; 1 REFUSED (any mismatch); 2 usage; 3 fatal.
Prints only paths and digest prefixes — never file contents.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import release_assets as ra  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="validate a digest manifest (schema + contour)")
    ap.add_argument("--manifest", required=True, type=Path)
    ap.add_argument("--zip", type=Path, default=None,
                    help="release zip — enables the zip byte gate + unpacked-tree contour")
    ap.add_argument("--sha-file", type=Path, default=None,
                    help="<tag>.zip.sha256 sidecar — enables the agreement gate")
    ap.add_argument("--payload", type=Path, default=None,
                    help="staging tree — enables the source-tree contour comparison")
    ap.add_argument("--expected-tag", default=None, help="row 1: exact tag equality")
    args = ap.parse_args()

    manifest_path: Path = args.manifest.resolve()
    if not manifest_path.is_file():
        raise SystemExit(f"validate_digest_manifest: manifest not found: {manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text())
    except ValueError as e:
        print(f"validate_digest_manifest: REFUSED — manifest is not valid JSON: {e}")
        return 1

    errors: list[str] = ra.validate_manifest_document(manifest, ra.REPO_ROOT)
    if errors:
        print("validate_digest_manifest: REFUSED — schema violations:")
        for e in errors:
            print(f"  schema: {e}")
        return 1

    zip_path = args.zip.resolve() if args.zip else None
    if zip_path is not None:
        errors.extend(ra.verify_release_assets(
            manifest_path=manifest_path, zip_path=zip_path,
            sha_path=args.sha_file.resolve() if args.sha_file else None,
            expected_tag=args.expected_tag))
    elif args.sha_file:
        print("validate_digest_manifest: --sha-file without --zip is not checkable "
              "(the sidecar pins zip bytes); ignoring")

    if args.payload is not None:
        payload: Path = args.payload.resolve()
        if not payload.is_dir():
            raise SystemExit(f"validate_digest_manifest: payload dir missing: {payload}")
        errors.extend(ra.compare_manifest_to_tree(manifest, payload))

    if not zip_path and not args.payload:
        print("validate_digest_manifest: OK — schema valid (no tree source given; "
              "the contour layer needs --zip or --payload)")
        return 0

    if errors:
        print("validate_digest_manifest: REFUSED — contour verification failed:")
        for e in errors:
            print(f"  {e}")
        return 1
    scope = "unpacked zip" if zip_path else ""
    if zip_path and args.payload:
        scope = "unpacked zip + staging payload"
    elif args.payload:
        scope = "staging payload"
    print(f"validate_digest_manifest: OK — schema valid, contour intact ({scope})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""build_release_zip.py — deterministic release zip builder (Ф3 producer, step 6a).

Determinism contract (VG-13 applied to packaging):
  - entries sorted by path; fixed mtime = the release commit's time
    (override with --source-date-epoch for fixture runs);
  - gmtime-based date fields (bytes independent of machine TZ);
  - stable unix metadata (create_system=3, 0644, empty extra);
  - double build over the same payload + epoch is byte-identical (tested).

The zip carries NO manifest knowledge — the digest manifest is generated
separately by generate_digest_manifest.py, which pins this zip's bytes.

Exit: 0 ok; 2 usage; 3 fatal (environment/contract violation).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import release_assets as ra  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="build the deterministic release zip")
    ap.add_argument("--payload", required=True, type=Path, help="staging payload dir")
    ap.add_argument("--out", required=True, type=Path, help="output dir for <tag>.zip")
    ap.add_argument("--tag", required=True, help="release tag, e.g. v0.44.0")
    ap.add_argument("--commit", required=True, help="release commit sha (40-hex)")
    ap.add_argument("--source-date-epoch", type=int, default=None,
                    help="fixed mtime epoch override (fixture runs MUST pin this)")
    ap.add_argument("--repo", type=Path, default=ra.REPO_ROOT,
                    help="repo used to resolve the commit time (default: this repo)")
    args = ap.parse_args()

    if not ra.TAG_RE.match(args.tag):
        raise SystemExit(f"build_release_zip: malformed tag {args.tag!r}")
    if not ra.REPO_COMMIT_RE.match(args.commit):
        raise SystemExit(f"build_release_zip: --commit must be 40-hex sha1, got {args.commit!r}")

    payload: Path = args.payload.resolve()
    if not payload.is_dir():
        raise SystemExit(f"build_release_zip: payload dir missing: {payload}")
    out: Path = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    zip_name = ra.asset_names(args.tag)[0]
    zip_path = out / zip_name
    if zip_path.exists():
        raise SystemExit(f"build_release_zip: refusing to overwrite existing artifact {zip_path}")

    epoch = ra.resolve_zip_epoch(args.commit, args.repo.resolve(), args.source_date_epoch)
    members = ra.write_zip(payload, zip_path, epoch)
    digest = ra.sha256_file(zip_path)
    print(f"build_release_zip: {zip_name} — {len(members)} files, "
          f"{zip_path.stat().st_size} bytes, epoch {epoch}, sha256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

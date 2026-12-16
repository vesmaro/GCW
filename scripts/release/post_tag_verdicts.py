#!/usr/bin/env python3
"""post_tag_verdicts.py — release train step 9: the CR-020 post-tag probe
with byte-verify merged in, three SEPARATE verdicts (canon CR-076; the З4
conditional item 1, GWS sign-off by the owner's directive 2026-12-15).

  VERDICT[tag]         the remote tag exists and points at the release commit
  VERDICT[publication] the release object exists and is published (not a draft)
  VERDICT[bytes]       the local zip sha256 equals the frozen digest manifest

Fail-loud: the first failed verdict exits non-zero. The re-download contour
equality and the attached-zip engine leg stay in their own gates
(`attach_release_assets.py --verify-only`, `payload_engine_check.py`).

Token: GCW_RELEASE_TOKEN > GH_TOKEN > GITHUB_TOKEN (the attach contract).
Test seam: the producer-hardening suite stubs this script by name (online
steps are never reached in fixtures).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import urllib.request

TOKEN_VARS = ("GCW_RELEASE_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")


def _token() -> str:
    for var in TOKEN_VARS:
        value = os.environ.get(var)
        if value:
            return value
    print("post-tag-verdicts: no token (GCW_RELEASE_TOKEN/GH_TOKEN/GITHUB_TOKEN)", file=sys.stderr)
    raise SystemExit(1)


def verdict_tag(repo: str, tag: str, commit: str) -> None:
    out = subprocess.run(
        ["git", "ls-remote", "origin", f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}"],
        capture_output=True, text=True, check=True,
    ).stdout
    print(out.rstrip())
    if commit not in out:
        print(f"VERDICT[tag]: FAIL — remote tag {tag} does not point at {commit}", file=sys.stderr)
        raise SystemExit(1)
    print("VERDICT[tag]: PASS")


def verdict_publication(repo: str, tag: str) -> None:
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases/tags/{tag}",
        headers={"Authorization": f"Bearer {_token()}", "Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(req) as resp:
        release = json.load(resp)
    if release.get("draft") is not False or release.get("tag_name") != tag:
        print(f"VERDICT[publication]: FAIL — object for {tag} is a draft or mismatched", file=sys.stderr)
        raise SystemExit(1)
    print("VERDICT[publication]: PASS")


def verdict_bytes(assets_dir: str, tag: str) -> None:
    manifest = json.load(open(f"{assets_dir}/{tag}.digest-manifest.json", encoding="utf-8"))
    digest = hashlib.sha256(open(f"{assets_dir}/{tag}.zip", "rb").read()).hexdigest()
    print(f"zip {digest[:12]} vs manifest {manifest['zip_sha256'][:12]}")
    if digest != manifest["zip_sha256"]:
        print("VERDICT[bytes]: FAIL — local zip sha256 does not match the frozen digest manifest", file=sys.stderr)
        raise SystemExit(1)
    print("VERDICT[bytes]: PASS")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--assets-dir", required=True)
    args = parser.parse_args()
    verdict_tag(args.repo, args.tag, args.commit)
    verdict_publication(args.repo, args.tag)
    verdict_bytes(args.assets_dir, args.tag)
    print("post-tag-verdicts: all three verdicts PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

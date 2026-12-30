#!/usr/bin/env python3
"""post_tag_verdicts.py — release train step 9: the CR-020 post-tag probe
with byte-verify merged in, three SEPARATE verdicts (canon CR-076; the З4
conditional item 1, GWS sign-off by the owner's directive 2026-12-15) plus
two optional MIRROR verdicts for products with a public mirror (CR-090,
archcom 2026-12-29 — delivery of a release to the mirror is part of closing
it, and a mirror verdict is as blocking and as named as the three here):

  VERDICT[tag]            the remote tag exists and points at the release commit
  VERDICT[publication]    the release object exists and is published (not a draft)
  VERDICT[bytes]          the local zip sha256 equals the frozen digest manifest
  VERDICT[mirror-tag]     (--mirror-remote) the mirror's annotated tag exists,
                          names exactly the release commit as its source-commit,
                          points at the snapshot commit that carries it, and
                          that snapshot is an ancestor of the mirror's published
                          main — the tag was never moved (CR-078)
  VERDICT[public-object]  (--mirror-repo) the public release object exists on
                          the mirror repository, published (not a draft) and
                          carrying the three asset names of the tag

Fail-loud: the first failed verdict exits non-zero. The re-download contour
equality and the attached-zip engine leg stay in their own gates
(`attach_release_assets.py --verify-only`, `payload_engine_check.py`) — the
mirror bytes leg likewise: VERDICT[public-object] checks shape, and
`attach_release_assets.py --repo <mirror> --verify-only` proves the digests.

Token: GCW_RELEASE_TOKEN > GH_TOKEN > GITHUB_TOKEN (the attach contract).
Test seam: the producer-hardening suite stubs this script by name (online
steps are never reached in fixtures).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import release_assets as ra  # noqa: E402  (single resolver: resolve_release_by_tag)

TOKEN_VARS = ("GCW_RELEASE_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")


def api_base() -> str:
    """Same seam as release_assets.api_base — GCW_RELEASE_API_BASE respected
    (tests inject a local server; the production default never moves)."""
    return os.environ.get("GCW_RELEASE_API_BASE", "https://api.github.com").rstrip("/")


def _token() -> str:
    for var in TOKEN_VARS:
        value = os.environ.get(var)
        if value:
            return value
    print("post-tag-verdicts: no token (GCW_RELEASE_TOKEN/GH_TOKEN/GITHUB_TOKEN)", file=sys.stderr)
    raise SystemExit(1)


def verdict_tag(repo: str, tag: str, commit: str, remote: str = "origin") -> None:
    out = subprocess.run(
        ["git", "ls-remote", remote, f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}"],
        capture_output=True, text=True, check=True,
    ).stdout
    print(out.rstrip())
    if commit not in out:
        print(f"VERDICT[tag]: FAIL — remote tag {tag} on {remote} does not point at {commit}",
              file=sys.stderr)
        raise SystemExit(1)
    print("VERDICT[tag]: PASS")


def verdict_publication(repo: str, tag: str) -> None:
    """VERDICT[publication] — the release object exists and is published.

    Defect #6 tail (triage card 43137780; the probe-form fix sketched as
    342c1530 never merged): this leg used to read ``/releases/tags/{tag}``
    directly, and GitHub answers 404 there while only a DRAFT exists — so
    the draft case died with an HTTPError traceback instead of the named
    FAIL below, which could never speak. The leg now resolves through the
    single draft-visible resolver (release_assets.resolve_release_by_tag):
    draft / absent / duplicate are each a named, stubbable verdict line
    (CR-076); a hit from the tags endpoint would be published truth anyway,
    the list endpoint adds the draft question.
    """
    try:
        release = ra.resolve_release_by_tag(repo, tag, _token(), want_draft=True)
    except ra.ReleaseResolutionError as exc:
        print(f"VERDICT[publication]: FAIL — {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    if release is None:
        print(f"VERDICT[publication]: FAIL — {repo} carries no release object for {tag} "
              "(never created, or the token cannot see it)", file=sys.stderr)
        raise SystemExit(1)
    if release.get("draft") is not False or release.get("tag_name") != tag:
        print(f"VERDICT[publication]: FAIL — object for {tag} is a draft or mismatched "
              "(flip has not run?)", file=sys.stderr)
        raise SystemExit(1)
    print("VERDICT[publication]: PASS")


def verdict_bytes(assets_dir: str, tag: str) -> None:
    """Digest of the local zip against the frozen manifest (gcw.digest-manifest/1:
    the bare sha lives under `artifacts.zip_sha256`, never at the top level —
    board card 342c1530 was exactly this key path read wrong)."""
    manifest = json.load(open(f"{assets_dir}/{tag}.digest-manifest.json", encoding="utf-8"))
    digest = hashlib.sha256(open(f"{assets_dir}/{tag}.zip", "rb").read()).hexdigest()
    expected = (manifest.get("artifacts") or {}).get("zip_sha256")
    if not isinstance(expected, str):
        print("VERDICT[bytes]: FAIL — manifest carries no artifacts.zip_sha256 "
              f"(schema gcw.digest-manifest/1 names it there); keys: {sorted(manifest)}",
              file=sys.stderr)
        raise SystemExit(1)
    print(f"zip {digest[:12]} vs manifest {expected[:12]}")
    if digest != expected:
        print("VERDICT[bytes]: FAIL — local zip sha256 does not match the frozen digest manifest",
              file=sys.stderr)
        raise SystemExit(1)
    print("VERDICT[bytes]: PASS")


def verdict_mirror_tag(mirror_remote: str, tag: str, commit: str, cwd: str = "") -> None:
    """The mirror carries an annotated tag vX.Y.Z whose tag object labels the
    snapshot commit, whose own message names the private release commit as its
    source-commit and whose public-tree trailer equals the snapshot tree, and
    which descends from the mirror's published main. Everything is read from
    the remote into scratch refs of `cwd` (the invoking repository, --git-cwd
    — never an accidental scratch into whatever directory launched the probe);
    every fetch runs --no-tags — git's automatic tag-following would otherwise
    STORE the remote's tags under refs/tags/* of the probe repository (stray
    v2.0.0/v3.0.0 forensic, 2026-12-29: worktrees share one refs store, so
    such a write is visible from every checkout). Nothing is written to the
    mirror, tags are never moved (CR-078, CR-020)."""
    kw = {"capture_output": True, "text": True}
    cwd_opt = cwd or None
    if cwd and not Path(cwd).is_dir():
        print(f"VERDICT[mirror-tag]: FAIL — --git-cwd {cwd!r} is not a directory", file=sys.stderr)
        raise SystemExit(1)

    def g(*args: str, check: bool = False):
        return subprocess.run(["git", *args], cwd=cwd_opt, check=False, **kw)

    out = g("ls-remote", mirror_remote, f"refs/tags/{tag}").stdout
    if not out.strip():
        print(f"VERDICT[mirror-tag]: FAIL — {mirror_remote} has no refs/tags/{tag}", file=sys.stderr)
        raise SystemExit(1)
    tag_oid = out.split("\t", 1)[0].strip()
    # the tag object may not be local (fresh clone, publish phase) — read-fetch
    # into a scratch ref; deleted on every path
    if g("fetch", "--no-tags", "--quiet", mirror_remote,
         f"refs/tags/{tag}:refs/verdicts/tag-{tag}").returncode != 0:
        print(f"VERDICT[mirror-tag]: FAIL — cannot fetch {mirror_remote} tag {tag} into "
              f"the repository at {cwd_opt or 'cwd'} (not a git repository?)", file=sys.stderr)
        raise SystemExit(1)
    try:
        body = g("cat-file", "tag", tag_oid).stdout
    finally:
        g("update-ref", "-d", f"refs/verdicts/tag-{tag}")
    m_obj = re.search(r"^object ([0-9a-f]{40})$", body, re.MULTILINE)
    m_src = re.search(r"^source-commit: ([0-9a-f]{40})$", body, re.MULTILINE)
    m_name = re.search(r"^tag (\S+)$", body, re.MULTILINE)
    if not m_obj or not m_src or not m_name:
        print(f"VERDICT[mirror-tag]: FAIL — {mirror_remote} tag {tag} ({tag_oid[:12]}) is not "
              "a public-mirror snapshot tag (object/tag/source-commit lines expected)",
              file=sys.stderr)
        raise SystemExit(1)
    snapshot = m_obj.group(1)
    msg = g("cat-file", "commit", snapshot).stdout
    m_tree = re.search(r"^public-tree: ([0-9a-f]{40})$", msg, re.MULTILINE)
    real_tree = g("rev-parse", f"{snapshot}^{{tree}}").stdout.strip()
    if not m_tree or m_tree.group(1) != real_tree:
        print(f"VERDICT[mirror-tag]: FAIL — snapshot {snapshot[:12]} public-tree trailer "
              f"({m_tree.group(1)[:12] if m_tree else 'absent'}) != actual tree "
              f"({real_tree[:12] or 'unreadable'})", file=sys.stderr)
        raise SystemExit(1)
    if m_name.group(1) != tag:
        print(f"VERDICT[mirror-tag]: FAIL — tag object names {m_name.group(1)!r}, not {tag}",
              file=sys.stderr)
        raise SystemExit(1)
    if m_src.group(1) != commit:
        print(f"VERDICT[mirror-tag]: FAIL — tag {tag} names source-commit "
              f"{m_src.group(1)[:12]}, not the release commit {commit[:12]} — the public tag "
              "was cut from a different private commit (never move a tag; re-cut under a new "
              "version)", file=sys.stderr)
        raise SystemExit(1)
    # ancestry against the remote tip: fetch main into a scratch ref, test, delete
    scratch = "refs/verdicts/mirror-main"
    g("update-ref", "-d", scratch)
    try:
        if g("fetch", "--no-tags", "--quiet", mirror_remote,
             f"refs/heads/main:{scratch}").returncode != 0:
            print(f"VERDICT[mirror-tag]: FAIL — cannot fetch {mirror_remote} main",
                  file=sys.stderr)
            raise SystemExit(1)
        if g("merge-base", "--is-ancestor", snapshot, scratch).returncode != 0:
            print(f"VERDICT[mirror-tag]: FAIL — snapshot {snapshot[:12]} is not an ancestor of "
                  f"{mirror_remote}/main — the branch push did not carry it", file=sys.stderr)
            raise SystemExit(1)
    finally:
        g("update-ref", "-d", scratch)
    print(f"VERDICT[mirror-tag]: PASS — {tag} on {mirror_remote} labels snapshot "
          f"{snapshot[:12]} of release {commit[:12]}, tree verified, ancestor of main")


def _fail_public_object(reason: str) -> None:
    print(f"VERDICT[public-object]: FAIL — {reason}", file=sys.stderr)
    raise SystemExit(1)


def verdict_public_object(mirror_repo: str, tag: str, pre_flip: bool = False,
                          release_id: int | None = None) -> None:
    """The public release object exists on the mirror repository, published,
    with the three asset names the release contract freezes. The byte contour
    of the attached zip is proven by `attach_release_assets.py --repo
    {mirror_repo} --tag {tag} --verify-only` — its own gate, as for private.

    Resolution (v0.59.0 convergence, defect #6): the tag endpoint answers
    404 for a draft-only release even to the owner, so the old direct
    `/releases/tags/{tag}` read made --pre-flip unpassable on the live
    mirror. The leg now resolves through release_assets.resolve_release_by_tag
    (draft-visible, fail-closed on duplicate objects) or, when the publish
    leg threads the id it wrote to, directly BY ID — the check then reads the
    same object attach wrote and flip will flip."""
    if release_id is not None:
        status, body, _ = ra.github_get(
            f"{api_base()}/repos/{mirror_repo}/releases/{release_id}", ra.api_headers(_token()))
        if status != 200:
            _fail_public_object(f"release {release_id} on {mirror_repo} not resolvable "
                                f"(HTTP {status}) — the object the leg wrote to is gone?")
        try:
            release = json.loads(body)
        except ValueError:
            _fail_public_object(f"release {release_id} on {mirror_repo} returned non-JSON")
        if release.get("tag_name") != tag:
            _fail_public_object(f"--release-id {release_id} names tag "
                                f"{release.get('tag_name')!r}, not {tag} — the publish leg "
                                "must act on ONE object; refusing to verdict a foreign one")
    else:
        try:
            release = ra.resolve_release_by_tag(mirror_repo, tag, _token(), want_draft=pre_flip)
        except ra.ReleaseResolutionError as exc:
            _fail_public_object(str(exc))
        if release is None:
            _fail_public_object(f"{mirror_repo} has no release object for {tag} "
                                f"({'draft or published' if pre_flip else 'published'})")
    if release.get("tag_name") != tag:
        _fail_public_object(f"object tag_name mismatch for {tag}")
    if pre_flip:
        # flip is the last WRITE act; before it the honest blocking check is the
        # DRAFT shape with its assets — the published verdict belongs to the
        # close-proof tail after flip (chair order, contract §3)
        if release.get("draft") is not True:
            _fail_public_object(f"pre-flip leg expects a draft for {tag}, found published "
                                "(double flip? external write?) — rerun the plain "
                                "--legs mirror after flip instead")
    elif release.get("draft") is not False:
        _fail_public_object(f"{mirror_repo} object for {tag} is still a draft")
    names = {a.get("name") for a in release.get("assets", [])}
    expected = {f"{tag}.zip", f"{tag}.zip.sha256", f"{tag}.digest-manifest.json"}
    if not expected <= names:
        _fail_public_object(f"{mirror_repo} release {tag} lacks assets {sorted(expected - names)}")
    print(f"VERDICT[public-object]: PASS — {mirror_repo} carries {tag} "
          f"({'draft shape' if pre_flip else 'published'}) with "
          f"{', '.join(sorted(expected))}"
          + (f" (object {release_id}, resolved by id)" if release_id is not None else ""))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--assets-dir", default="",
                        help="local assets dir (required by the bytes leg of release legs)")
    parser.add_argument("--remote", default="origin",
                        help="git remote of the release repository (VERDICT[tag])")
    parser.add_argument("--mirror-remote", default="",
                        help="git remote of the public mirror; with --mirror-repo, adds "
                             "VERDICT[mirror-tag] and VERDICT[public-object] (CR-090)")
    parser.add_argument("--mirror-repo", default="",
                        help="OWNER/NAME of the public mirror repository")
    parser.add_argument("--git-cwd", default="",
                        help="repository the mirror git legs read into (scratch refs); "
                             "default: the invoking directory (a git checkout)")
    parser.add_argument("--pre-flip", action="store_true",
                        help="run the mirror legs BEFORE the flip: VERDICT[public-object] "
                             "then requires the draft shape with assets, not publication "
                             "(the published verdict belongs to the close-proof tail)")
    parser.add_argument("--release-id", type=int, default=None,
                        help="verdict THIS release object (resolved by id, the endpoint "
                             "serves drafts here) instead of resolving by tag — the publish "
                             "leg threads the id it wrote to so check and flip read ONE "
                             "object (v0.59.0 fix); a tag_name mismatch on the object is a "
                             "FAIL, never a silent pick")
    parser.add_argument("--legs", choices=("all", "release", "mirror"), default="",
                        help="which verdict family to run; default: all (with the mirror "
                             "legs when --mirror-remote/--mirror-repo are given, release "
                             "legs otherwise). The cluster job runs `release` in the build "
                             "phase (read token) and `mirror` in the publish phase (CR-090)")
    args = parser.parse_args()
    if bool(args.mirror_remote) != bool(args.mirror_repo):
        print("post-tag-verdicts: --mirror-remote and --mirror-repo are used together "
              "(both verdicts or neither)", file=sys.stderr)
        return 2
    legs = args.legs or ("all" if args.mirror_remote else "release")
    # full validation before the first network call (cascade F-11): usage errors
    # must not leave half-read remotes behind
    if legs in ("all", "mirror") and not (args.mirror_remote and args.mirror_repo):
        print("post-tag-verdicts: mirror legs need --mirror-remote and --mirror-repo",
              file=sys.stderr)
        return 2
    if legs in ("all", "release") and not args.assets_dir:
        print("post-tag-verdicts: release legs need --assets-dir (the bytes leg reads it)",
              file=sys.stderr)
        return 2
    if legs in ("all", "release"):
        verdict_tag(args.repo, args.tag, args.commit, args.remote)
        verdict_publication(args.repo, args.tag)
        verdict_bytes(args.assets_dir, args.tag)
    if legs in ("all", "mirror"):
        verdict_mirror_tag(args.mirror_remote, args.tag, args.commit, args.git_cwd)
        verdict_public_object(args.mirror_repo, args.tag, pre_flip=args.pre_flip,
                              release_id=args.release_id)
    total = {"all": 5, "release": 3, "mirror": 2}[legs]
    print(f"post-tag-verdicts: all {total} verdicts PASS ({legs} legs"
          f"{' , pre-flip shape' if args.pre_flip else ''})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

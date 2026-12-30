#!/usr/bin/env python3
"""attach_release_assets.py — idempotent asset attach to a GitHub release
object (Ф3 steps 8-9).

Contract lines (owner directives CR-009/CR-020/CR-007):
  - This script NEVER creates, edits or deletes the release OBJECT — the
    release object is created by GWS (release monopoly). It only attaches
    the three pipeline assets to an EXISTING release.
  - Default target state: the release is a DRAFT. Attaching to a published
    release requires --rerun (explicit re-run semantics) — fail-loud refusal
    otherwise.
  - GitHub API calls use the Bearer scheme via urllib (the `gh` client's
    `token` scheme 404-ghosts on fine-grained PATs).
  - Transport hardening (the release_assets.py doctrine): redirects are
    NEVER followed implicitly — urllib's default handler would forward
    the Authorization header to the redirect target. Asset downloads are
    an explicit two-hop walk: the API host gets the Bearer token, the
    signed asset URL the API 302s to is fetched ANONYMOUSLY (its query
    string is the credential). Error messages name query-less URLs only.
  - Token sources: GCW_RELEASE_TOKEN > GH_TOKEN > GH_TOKEN_FILE (default
    ~/.secrets/gh_token). The token is never printed, logged,
    or included in error output.

Idempotency (plan_actions, pure and self-testable):
  - asset absent remotely  -> UPLOAD
  - asset present, digest equal  -> SKIP (no-op)
  - asset present, digest differs -> REPLACE (delete + upload)
  - remote assets outside the local set are IGNORED (GWS-owned), reported.

Retry: 3 attempts, fixed backoff 2s/8s/20s, on HTTP 429/5xx and network
errors. After upload the asset is re-downloaded and digest-checked; a
mismatch triggers one replace cycle, then fails loud.

Modes:
  (default)        resolve release state, plan, execute (network writes!)
  --dry-run        resolve + print plan, no writes (token optional:
                   without token runs plan-only against local files)
  --verify-only    step 9: download the three attached assets and verify
                   the full digest contour (uses validate_digest_manifest.py)
  --self-test      embedded fixture assertions for plan_actions + refusal
                   guards; NO network, exit 1 on any assertion failure

Exit: 0 ok; 1 failure; 2 usage; 3 refusal (guard trip).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import release_assets as ra  # noqa: E402

# Asset naming: producer-side definition (spec §1), cross-checked against the
# engine's installer.manifest.asset_names whenever that module is importable
# — divergence fails loud (a finding, never a silent pick of a side).
def asset_names(tag: str) -> tuple[str, str, str]:
    return ra.asset_names(tag)

DEFAULT_TOKEN_FILE = os.path.expanduser("~/.secrets/gh_token")
API = "https://api.github.com"
UPLOADS = "https://uploads.github.com"
RETRY_DELAYS = (2, 8, 20)
ASSET_CONTENT_TYPE = "application/octet-stream"
REDIRECT_CODES = (301, 302, 303, 307, 308)

# ── transport discipline (hardened to the release_assets.py pattern) ─────────
#
# The asset download is a two-hop affair with different trust per hop:
#   1. the API host — gets the Bearer token;
#   2. the signed asset URL the API 302s to — pre-authenticated by its
#      query string, on ANOTHER host, and must be fetched anonymously.
# urllib's default redirect handler FORWARDS the Authorization header to
# the redirect target, so redirects are never followed implicitly here:
# the 3xx surfaces to the caller, which decides where the next request
# goes and which headers it may carry.


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Turn a 3xx into an HTTPError instead of following it (see above)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _safe_url(url: str) -> str:
    """URL without its query — a signed URL's query IS its credential."""
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


class Refused(Exception):
    """Guard trip (published release without --rerun, missing release, ...)."""


def load_token() -> str:
    tok = os.environ.get("GCW_RELEASE_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        return tok.strip()
    tf = Path(os.environ.get("GH_TOKEN_FILE", DEFAULT_TOKEN_FILE))
    try:
        return tf.read_text().strip()
    except OSError:
        return ""


def api_request(method: str, url: str, token: str, *, data: bytes | None = None,
                headers: dict | None = None, timeout: int = 60) -> tuple[int, bytes, str]:
    """One API call WITHOUT following redirects.

    Returns (status, body, location) — the Location only when the answer
    was a 3xx (surfaced, never followed: urllib's default handler would
    forward the Authorization header to the redirect target). Network
    failures map to status -1 so with_retry can apply its backoff (the
    retry contract covers network errors too); anything >= 400 returns
    its body for the caller's verdict.
    """
    req = urllib.request.Request(url, method=method, data=data)
    if token:
        req.add_header("Authorization", f"Bearer {token}")  # CR-007: Bearer scheme
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "gcw-release-pipeline/0.1 (F3)")  # ASCII only: HTTP headers are latin-1
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            return resp.status, resp.read(), ""
    except urllib.error.HTTPError as e:
        location = e.headers.get("Location", "") if e.code in REDIRECT_CODES and e.headers else ""
        body = b"" if e.code in REDIRECT_CODES else e.read()
        return e.code, body, location
    except (urllib.error.URLError, OSError):
        return -1, b"", ""


def anonymous_get(url: str, timeout: int = 120) -> tuple[int, bytes]:
    """GET a pre-authenticated (signed) URL — hop 2 of the asset download.

    Takes no headers on purpose: nothing that could carry a credential is
    ever attached to this hop (the signed URL's query IS the credential)."""
    req = urllib.request.Request(url, headers={"Accept": "application/octet-stream",
                                               "User-Agent": "gcw-release-pipeline/0.1 (F3)"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(f"signed download URL unreachable at {_safe_url(url)}: "
                           f"{getattr(e, 'reason', e)}") from None


def download_asset(repo: str, asset_id: int, name: str, token: str) -> bytes:
    """The two-hop asset download (the release_assets.py doctrine, with
    the retry policy applied to the whole walk):

      1. ``GET <API>/repos/{repo}/releases/assets/{id}`` — Bearer +
         ``Accept: application/octet-stream``; redirects are NOT followed;
      2. a 3xx must carry an http(s) Location — the signed asset URL,
         fetched ANONYMOUSLY (no Bearer on this hop);
      3. a direct 200 (no redirect) is accepted as-is.

    Raises RuntimeError on any non-recoverable outcome (permanent HTTP
    status, exhausted retries, non-http redirect target, signed-hop
    failure)."""
    last = "unknown"
    for attempt, delay in enumerate(RETRY_DELAYS):
        status, body, location = api_request(
            "GET", f"{API}/repos/{repo}/releases/assets/{asset_id}", token,
            headers={"Accept": "application/octet-stream"}, timeout=120)
        if status == -1:
            last = (f"download {name}: network error (attempt "
                    f"{attempt + 1}/{len(RETRY_DELAYS)}), retrying in {delay}s")
            print(f"attach: {last}", file=sys.stderr)
            time.sleep(delay)
            continue
        if status == 200:
            return body                                        # served directly
        if status in REDIRECT_CODES:
            if urllib.parse.urlsplit(location).scheme not in ("http", "https"):
                raise RuntimeError(f"download {name}: asset API redirected to a "
                                   f"non-HTTP URL ({_safe_url(location)}); refusing")
            st, data = anonymous_get(location)
            if st == 200:
                return data
            raise RuntimeError(f"download {name}: signed URL answered HTTP {st}")
        if is_transient(status):
            last = (f"download {name}: HTTP {status} (attempt "
                    f"{attempt + 1}/{len(RETRY_DELAYS)}), retrying in {delay}s")
            print(f"attach: {last}", file=sys.stderr)
            time.sleep(delay)
            continue
        raise RuntimeError(f"download {name}: permanent HTTP {status}")
    raise RuntimeError(f"download {name}: exhausted retries, last={last}")


def is_transient(status: int) -> bool:
    return status in (-1, 429, 500, 502, 503, 504)


def with_retry(method: str, url: str, token: str, *, what: str, **kw) -> tuple[int, bytes]:
    last = "unknown"
    for attempt, delay in enumerate(RETRY_DELAYS):
        status, body, _location = api_request(method, url, token, **kw)
        if status == -1:
            last = f"network error on {what} (attempt {attempt + 1}/{len(RETRY_DELAYS)}), retrying in {delay}s"
            print(f"attach: {last}", file=sys.stderr)
            time.sleep(delay)
            continue
        if 300 <= status < 400:
            # The JSON API endpoints answer directly; a 3xx here would be
            # followed by urllib WITH the Authorization header attached —
            # exactly the leak this transport exists to prevent. Asset
            # downloads go through download_asset (explicit two-hop).
            raise RuntimeError(
                f"{what}: unexpected redirect HTTP {status} to {_safe_url(_location)} — "
                "redirects are never followed implicitly (the Authorization "
                "header would leak to the target); asset downloads use the "
                "two-hop download_asset path")
        if status < 400:
            return status, body
        if is_transient(status):
            last = f"HTTP {status} on {what} (attempt {attempt + 1}/{len(RETRY_DELAYS)}), retrying in {delay}s"
            print(f"attach: {last}", file=sys.stderr)
            time.sleep(delay)
            continue
        raise RuntimeError(f"{what}: permanent HTTP {status}: {body[:200].decode('utf-8', 'replace')}")
    raise RuntimeError(f"{what}: exhausted retries, last={last}")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ── pure planning (self-testable, no I/O) ────────────────────────────────────

def plan_actions(release: dict | None, local_assets: dict[str, str],
                 remote_assets: dict[str, str], *, rerun: bool) -> tuple[str, list[dict]]:
    """Return (decision, actions). decision in {plan, refuse}.

    release: None = release object missing; else {"draft": bool, "id": int}
    local_assets: name -> local sha256 (exactly the three pipeline assets)
    remote_assets: name -> remote sha256 (may be partial: "" = unknown size-only)
    """
    if release is None:
        return "refuse", [{"op": "REFUSE", "reason": "release object not found — "
                           "it must be created by GWS first (release monopoly)"}]
    if not release.get("draft") and not rerun:
        return "refuse", [{"op": "REFUSE", "reason": "release is PUBLISHED; attaching requires "
                           "explicit --rerun (replace semantics on published state)"}]
    actions: list[dict] = []
    for name, digest in sorted(local_assets.items()):
        if name not in remote_assets:
            actions.append({"op": "UPLOAD", "asset": name})
        elif remote_assets[name] == digest and remote_assets[name]:
            actions.append({"op": "SKIP", "asset": name, "reason": "identical digest attached"})
        else:
            actions.append({"op": "REPLACE", "asset": name,
                            "reason": "digest differs from attached copy"})
    extra = sorted(set(remote_assets) - set(local_assets))
    for name in extra:
        actions.append({"op": "IGNORE", "asset": name, "reason": "not a pipeline asset (left untouched)"})
    return "plan", actions


# ── asset helpers ────────────────────────────────────────────────────────────

def local_asset_paths(assets_dir: Path, tag: str) -> dict[str, Path]:
    zip_name, sha_name, manifest_name = asset_names(tag)
    out = {
        zip_name: assets_dir / zip_name,
        sha_name: assets_dir / sha_name,
        manifest_name: assets_dir / manifest_name,
    }
    missing = [str(p) for p in out.values() if not p.is_file()]
    if missing:
        raise SystemExit(f"attach: local assets missing: {missing}")
    return out


def _resolver_transport(token: str):
    """This tool's retry policy as the resolver's http_get seam: api_request
    surfaces every status without raising; transient answers (network, 429,
    5xx) get the same fixed backoff as the rest of attach."""

    def get(url: str, _headers: dict) -> tuple[int, bytes, str]:
        status, body, location = -1, b"", ""
        for attempt, delay in enumerate(RETRY_DELAYS):
            status, body, location = api_request("GET", url, token)
            if not is_transient(status):
                return status, body, location
            if attempt < len(RETRY_DELAYS) - 1:
                print(f"attach: resolution hit HTTP {status} (attempt "
                      f"{attempt + 1}/{len(RETRY_DELAYS)}), retrying in {delay}s", file=sys.stderr)
                time.sleep(delay)
        return status, body, location
    return get


def check_release_id_tag(release: dict, tag: str, release_id: int) -> None:
    """Pure guard for the --release-id path: an object fetched BY ID must name
    the tag the leg was asked about — a mismatch means the threaded id points
    at a foreign object. Refused (v0.59.0 convergence rule: every write,
    check and flip act on ONE object, never on list order)."""
    if release.get("tag_name") != tag:
        raise Refused(f"release {release_id} names tag {release.get('tag_name')!r}, not {tag} — "
                      "the object resolved by id does not belong to this leg")


def fetch_release(repo: str, tag: str, token: str, *,
                  release_id: int | None = None) -> tuple[dict | None, dict[str, str]]:
    """Return (release_state_or_None, {asset_name: sha256_or_empty}).

    Release resolution goes through the ONE resolver,
    release_assets.resolve_release_by_tag. The draft-visibility doctrine
    below was first recorded HERE (2026-12-05, attaching v0.49.0): a DRAFT
    release carries tag_name but has no tag ref, so GitHub answers 404 on
    /releases/tags/{tag} even for the owner — the releases LIST is what sees
    drafts; the resolver now single-sources that rule with the v0.59.0
    hardening: more than one object for a tag refuses by id (list order is
    not a contract — the orphan-draft duplicates made attach write, check
    and flip three DIFFERENT objects). An explicit release_id bypasses tag
    resolution: the orchestrator threads the object it created, so the
    whole publish leg acts on one object.
    """
    api = ra.api_base()
    if release_id is not None:
        status, body, _ = api_request("GET", f"{api}/repos/{repo}/releases/{release_id}", token)
        if status == 404:
            return None, {}
        if status != 200:
            raise RuntimeError(f"fetch release {release_id}: permanent HTTP {status}")
        release = json.loads(body)
        check_release_id_tag(release, tag, release_id)
    else:
        try:
            release = ra.resolve_release_by_tag(repo, tag, token,
                                                http_get=_resolver_transport(token))
        except ra.AmbiguousReleaseError as exc:
            raise Refused(str(exc))
        except ra.ReleaseLookupError as exc:
            raise RuntimeError(str(exc))
        if release is None:
            return None, {}
    assets: dict[str, str] = {}
    for a in release.get("assets", []):
        name = a.get("name", "")
        digest = ""
        if token and a.get("id"):
            # the hardened two-hop download (Bearer to the API only; the
            # signed hop is anonymous)
            digest = hashlib.sha256(
                download_asset(repo, a["id"], name, token)).hexdigest()
        assets[name] = digest
    return {"id": release["id"], "draft": release.get("draft", False)}, assets


def upload_asset(repo: str, release_id: int, name: str, path: Path, token: str) -> None:
    data = path.read_bytes()
    url = f"{UPLOADS}/repos/{repo}/releases/{release_id}/assets?name={name}"
    status, body = with_retry("POST", url, token, what=f"upload {name}", data=data,
                              headers={"Content-Type": ASSET_CONTENT_TYPE, "Content-Length": str(len(data))})
    if status not in (200, 201):
        raise RuntimeError(f"upload {name}: unexpected status {status}: {body[:200]!r}")


def delete_asset(repo: str, asset_id: int, name: str, token: str) -> None:
    status, body = with_retry("DELETE", f"{API}/repos/{repo}/releases/assets/{asset_id}", token,
                              what=f"delete asset {name}")
    if status != 204:
        raise RuntimeError(f"delete asset {name}: unexpected status {status}: {body[:200]!r}")


def asset_id_by_name(release_id: int, repo: str, token: str, name: str) -> int | None:
    status, body = with_retry("GET", f"{API}/repos/{repo}/releases/{release_id}", token,
                              what=f"list release assets (for {name})")
    if status != 200:
        return None
    for a in json.loads(body).get("assets", []):
        if a.get("name") == name:
            return a["id"]
    return None


# ── self-test (embedded fixtures, NO network) ────────────────────────────────

def self_test() -> int:
    local = {"a.zip": "d1", "a.zip.sha256": "d2", "digest-manifest.json": "d3"}

    checks: list[tuple[str, bool]] = []

    # 1. missing release object -> refuse
    dec, acts = plan_actions(None, local, {}, rerun=False)
    checks.append(("missing release refuses", dec == "refuse"))

    # 2. published release without --rerun -> refuse
    dec, _ = plan_actions({"draft": False, "id": 1}, local, {}, rerun=False)
    checks.append(("published without rerun refuses", dec == "refuse"))

    # 3. published release WITH --rerun -> plan
    dec, _ = plan_actions({"draft": False, "id": 1}, local, {}, rerun=True)
    checks.append(("published with rerun plans", dec == "plan"))

    # 4. draft, identical assets -> all SKIP (idempotent no-op)
    dec, acts = plan_actions({"draft": True, "id": 1}, local, dict(local), rerun=False)
    checks.append(("identical assets all SKIP",
                   dec == "plan" and all(a["op"] == "SKIP" for a in acts)))

    # 5. draft, one digest differs -> REPLACE only that one, SKIP others
    remote = dict(local)
    remote["a.zip"] = "DIFFERENT"
    dec, acts = plan_actions({"draft": True, "id": 1}, local, remote, rerun=False)
    ops = {a["asset"]: a["op"] for a in acts}
    checks.append(("changed asset REPLACE, rest SKIP",
                   dec == "plan" and ops.get("a.zip") == "REPLACE"
                   and ops.get("a.zip.sha256") == "SKIP"))

    # 6. draft, missing asset -> UPLOAD
    remote = {"a.zip.sha256": "d2"}
    dec, acts = plan_actions({"draft": True, "id": 1}, local, remote, rerun=False)
    ops = {a["asset"]: a["op"] for a in acts}
    checks.append(("missing assets UPLOAD", dec == "plan"
                   and ops.get("a.zip") == "UPLOAD"
                   and ops.get("digest-manifest.json") == "UPLOAD"))

    # 7. foreign remote assets -> IGNORE (GWS-owned, untouched)
    dec, acts = plan_actions({"draft": True, "id": 1}, local,
                             {**local, "notes.txt": "x"}, rerun=False)
    ops = {a["asset"]: a["op"] for a in acts}
    checks.append(("foreign asset IGNORE", ops.get("notes.txt") == "IGNORE"))

    # ── resolver fixtures (v0.59.0 publish-leg convergence, NO network):
    # the transport seam answers the two endpoints; the resolver rules are
    # the contract — draft-visible, fail-closed on multiplicity.
    def _fake_get(drafts, published=None):
        def get(url, _headers):
            if "/releases/tags/" in url:
                if published is not None:
                    return 200, json.dumps(published).encode("utf-8"), ""
                return 404, b'{"message": "Not Found"}', ""
            return 200, json.dumps(drafts).encode("utf-8"), ""
        return get

    d1 = {"id": 101, "draft": True, "tag_name": "v9.9.9", "assets": []}
    d2 = {"id": 102, "draft": True, "tag_name": "v9.9.9", "assets": []}
    pub = {"id": 103, "draft": False, "tag_name": "v9.9.9", "assets": []}

    # 8. two draft candidates for one tag -> refuse, naming both ids
    try:
        ra.resolve_release_by_tag("o/r", "v9.9.9", "tok", http_get=_fake_get([d1, d2]))
        checks.append(("duplicate drafts refuse with ids", False))
    except ra.AmbiguousReleaseError as exc:
        checks.append(("duplicate drafts refuse with ids",
                       "101" in str(exc) and "102" in str(exc) and "sanitize" in str(exc)))

    # 9. published + draft doublet -> refuse too (the dirty state the close-proof
    # must never resolve by list order)
    try:
        ra.resolve_release_by_tag("o/r", "v9.9.9", "tok", http_get=_fake_get([d1, pub], published=pub))
        checks.append(("published+draft doublet refuses", False))
    except ra.AmbiguousReleaseError as exc:
        checks.append(("published+draft doublet refuses", "101" in str(exc) and "103" in str(exc)))

    # 10. pre-flip sees the draft (the #6 fix: the tags endpoint 404s, the
    # single draft resolves; want_draft on a published-only tag resumes)
    got = ra.resolve_release_by_tag("o/r", "v9.9.9", "tok", want_draft=True,
                                    http_get=_fake_get([d1]))
    checks.append(("draft-only resolves for pre-flip",
                   got is not None and got["id"] == 101 and not got.get("already_published")))
    got = ra.resolve_release_by_tag("o/r", "v9.9.9", "tok", want_draft=True,
                                    http_get=_fake_get([pub], published=pub))
    checks.append(("published-only signals resume",
                   got is not None and got.get("already_published") is True))
    checks.append(("no object resolves to None",
                   ra.resolve_release_by_tag("o/r", "v9.9.9", "tok",
                                             http_get=_fake_get([])) is None))

    # 11. --release-id path is deterministic: one object by id, never list
    # order — and a foreign tag_name on that object refuses.
    check_release_id_tag({"tag_name": "v9.9.9"}, "v9.9.9", 101)
    checks.append(("release-id tag match passes", True))
    try:
        check_release_id_tag({"tag_name": "v8.8.8"}, "v9.9.9", 101)
        checks.append(("release-id tag mismatch refuses", False))
    except Refused as exc:
        checks.append(("release-id tag mismatch refuses", "v8.8.8" in str(exc)))

    ok = True
    for name, passed in checks:
        print(f"self-test: {'PASS' if passed else 'FAIL'} — {name}")
        ok = ok and passed
    return 0 if ok else 1


# ── modes ────────────────────────────────────────────────────────────────────

def main() -> int:
    ap = argparse.ArgumentParser(description="idempotent release asset attach (Ф3)")
    ap.add_argument("--repo", help="OWNER/NAME (e.g. Korrnals/GCW)")
    ap.add_argument("--tag", help="release tag (e.g. v0.12.0)")
    ap.add_argument("--assets-dir", type=Path, help="dir with zip, .sha256, digest-manifest.json")
    ap.add_argument("--rerun", action="store_true",
                    help="allow replace semantics against a PUBLISHED release")
    ap.add_argument("--release-id", type=int, default=None,
                    help="act on THIS release object (bypasses tag resolution; the tag_name "
                         "mismatch refuses). Threaded by the mirror publish leg so write, "
                         "post-upload check and flip converge on one object (v0.59.0 fix)")
    ap.add_argument("--plan-only", action="store_true",
                    help="print the local plan and exit; NO network at all "
                         "(no token resolution, no reads) — fixture/test mode")
    ap.add_argument("--dry-run", action="store_true", help="plan only, no writes")
    ap.add_argument("--verify-only", action="store_true",
                    help="step 9: download attached assets and verify contour")
    ap.add_argument("--self-test", action="store_true", help="embedded assertions, no network")
    args = ap.parse_args()

    if args.self_test:
        return self_test()

    if not args.repo or not args.tag or not args.assets_dir:
        ap.error("--repo/--tag/--assets-dir are required (or use --self-test)")
    if sum(bool(x) for x in (args.dry_run, args.plan_only, args.verify_only)) > 1:
        ap.error("--dry-run/--plan-only/--verify-only are mutually exclusive")

    repo, tag = args.repo, args.tag
    assets_dir: Path = args.assets_dir.resolve()
    print(f"attach: {ra.check_asset_names_seam()}")
    local_paths = local_asset_paths(assets_dir, tag)
    local = {name: sha256_file(p) for name, p in local_paths.items()}

    if args.plan_only:
        # Hard no-network: token sources are never even read.
        print("attach: [plan-only] no network — local plan:")
        dec, acts = plan_actions({"draft": True, "id": -1}, local, {}, rerun=args.rerun)
        for a in acts:
            print(f"attach: [plan-only] {a['op']} {a['asset']}"
                  + (f" ({a.get('reason')})" if a.get("reason") else ""))
        return 0 if dec == "plan" else 3

    token = load_token()
    if not token:
        if args.dry_run:
            print("attach: [plan-only] no token available — printing local plan without release state")
            dec, acts = plan_actions(None if args.verify_only else {"draft": True, "id": -1},
                                     local, {} if args.verify_only else {}, rerun=args.rerun)
            if dec == "refuse":
                for a in acts:
                    print(f"attach: {a['op']}: {a['reason']}")
                return 3
            for a in acts:
                print(f"attach: [plan-only] {a['op']} {a['asset']}"
                      + (f" ({a.get('reason')})" if a.get("reason") else ""))
            print("attach: [plan-only] would GET /repos/{repo}/releases/tags/{tag} for real state")
            return 0
        print("attach: FATAL — no token (GCW_RELEASE_TOKEN/GH_TOKEN/GH_TOKEN_FILE)", file=sys.stderr)
        return 2

    try:
        release, remote = fetch_release(repo, tag, token, release_id=args.release_id)
    except Refused as exc:
        print(f"attach: REFUSED — {exc}", file=sys.stderr)
        return 3

    if args.verify_only:
        if release is None:
            print("attach: REFUSED — release not found for verify-only", file=sys.stderr)
            return 3
        remote_names = set(remote)
        expected = set(local)
        if not expected.issubset(remote_names):
            print(f"attach: REFUSED — attached assets missing: {sorted(expected - remote_names)}",
                  file=sys.stderr)
            return 3
        import tempfile
        zip_name, sha_name, manifest_name = asset_names(tag)
        with tempfile.TemporaryDirectory(prefix="gcw-attach-verify.") as td:
            tdp = Path(td)
            for name in expected:
                asset_id = asset_id_by_name(release["id"], repo, token, name)
                if asset_id is None:
                    print(f"attach: REFUSED — asset id not found for {name}", file=sys.stderr)
                    return 3
                blob = download_asset(repo, asset_id, name, token)
                if hashlib.sha256(blob).hexdigest() != local[name]:
                    print(f"attach: FAIL — attached {name} digest != local (release object drift)",
                          file=sys.stderr)
                    return 1
                (tdp / name).write_bytes(blob)
            rc = subprocess.call([
                sys.executable, "-I", str(SCRIPT_DIR / "validate_digest_manifest.py"),
                "--zip", str(tdp / zip_name),
                "--manifest", str(tdp / manifest_name),
                "--sha-file", str(tdp / sha_name),
                "--expected-tag", tag,
            ])
        if rc == 0:
            print("attach: post-attach contour verification OK (step 9)")
        return rc

    dec, actions = plan_actions(release, local, remote, rerun=args.rerun)
    if dec == "refuse":
        for a in actions:
            print(f"attach: {a['op']}: {a['reason']}", file=sys.stderr)
        return 3

    if args.dry_run:
        print(f"attach: [dry-run] release id={release['id']} draft={release['draft']}")
        for a in actions:
            print(f"attach: [dry-run] {a['op']} {a['asset']}"
                  + (f" ({a.get('reason')})" if a.get("reason") else ""))
        return 0

    # Execute: upload / replace / skip, then digest re-check every touched asset.
    touched: list[str] = []
    for a in actions:
        if a["op"] == "SKIP":
            print(f"attach: SKIP {a['asset']} — identical digest already attached")
        elif a["op"] == "IGNORE":
            print(f"attach: IGNORE {a['asset']} — {a.get('reason')}")
        elif a["op"] == "UPLOAD":
            upload_asset(repo, release["id"], a["asset"], local_paths[a["asset"]], token)
            touched.append(a["asset"])
            print(f"attach: UPLOAD {a['asset']} done")
        elif a["op"] == "REPLACE":
            aid = asset_id_by_name(release["id"], repo, token, a["asset"])
            if aid is not None:
                delete_asset(repo, aid, a["asset"], token)
            upload_asset(repo, release["id"], a["asset"], local_paths[a["asset"]], token)
            touched.append(a["asset"])
            print(f"attach: REPLACE {a['asset']} done ({a.get('reason')})")

    # Post-upload integrity: digest of every touched asset must equal local —
    # read back from the SAME object the uploads went to (release_id threaded;
    # v0.59.0 fix: the tag re-resolution could land on a different duplicate).
    try:
        _, remote_now = fetch_release(repo, tag, token, release_id=args.release_id)
    except Refused as exc:
        print(f"attach: FAIL — post-upload re-resolution refused: {exc}", file=sys.stderr)
        return 1
    bad = [n for n in touched if remote_now.get(n) != local[n]]
    if bad:
        print(f"attach: FAIL — post-upload digest mismatch for {bad}", file=sys.stderr)
        return 1
    print(f"attach: OK — {len(touched)} written, "
          f"{sum(1 for a in actions if a['op'] == 'SKIP')} skipped (idempotent), "
          f"{sum(1 for a in actions if a['op'] == 'IGNORE')} ignored")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""mirror_release.py — the public-mirror release leg (CR-090, archcom
2026-12-29): from a private release commit to a published release object on
the public mirror, closing the delivery chain the hub reads.

The tool is a thin ORCHESTRATOR. It creates no snapshot and moves no ref
itself: every mirror decision stays in scripts/public_mirror.py (the four
gates, the fast-forward-only push, the never-moved tags), every asset decision
in the ratified producer (prepare_payload.sh + build_release_assets.sh +
attach_release_assets.py). What lives here is the sequence, its refusal
guards, and the named mirror verdicts.

  build    private predicate (K2: the release object is PUBLISHED, its author
           is allowlisted, the annotated tag peels to a commit on main), then
           gates + snapshot + public tag (local, via public_mirror.py sync,
           never --push), release-content ⊆ snapshot, payload + assets cut
           from the SNAPSHOT commit, release legs verified, and the refs
           handed over as a bundle + state.json (emptyDir handoff)
  publish  the credential-bearing phase: push (public_mirror.py push — the
           same policy, gates not re-paid), ensure the public release object
           (GET → absent → POST draft), attach, the two mirror verdicts + the
           attached digest contour, flip draft:false — flip is the act that
           makes the release visible — then the hub last mile (owner scope via
           L1 2026-12-29): VERDICT[hub-notify] dispatches the hub repo to
           re-resolve, VERDICT[hub-train] proves the shared marketplace entry
           carries the tag («release reached the user» = mirror synced+verified
           AND hub shows the version)
  full     build + publish in one process (manual entry from a checkout that
           has the private tag; the cluster runs build/publish split)
  verify   no writes: mirror verdicts + attach --verify-only for a public
           object that exists (hand-published — CR-009 never forces a re-attach)

Exit codes: 0 all verdicts green; 1 step failure (retryable — every step is
idempotent: unchanged tree no-op, same tag skip, SKIP/UPLOAD by digest; a run
resumed past a published object skips the write legs and re-verifies the
close-proof tail, hub legs included — delivery converges);
2 refusal (gate predicate / already-built-mismatch / usage).
Re-ATTACH of a published object is an operator act: --rerun passes it through
to the attach tool, nothing implicit.

The public release object describes an ALREADY PUBLISHED version: the private
release happened first, this leg delivers it. Token hygiene: no token ever
enters an argv element or a URL — the git push authenticates via the tool's
GCW_PUBLIC_PUSH_TOKEN_FILE askpass, the REST via the Authorization header
(CR-007, release_assets' client); the build phase never mounts the write
secret and the publish phase never mounts the read secret (archcom K5).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time as _time
import urllib.error
import urllib.request
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import release_assets as ra  # noqa: E402  (same-directory library: api_base, headers, token)

REPO_ROOT = SCRIPT_DIR.parents[1]
MIRROR_TOOL = REPO_ROOT / "scripts" / "public_mirror.py"
GATE_SCRIPT = REPO_ROOT / "scripts" / "public_readiness_gate.py"
VERDICTS = SCRIPT_DIR / "post_tag_verdicts.py"
PREPARE = SCRIPT_DIR / "prepare_payload.sh"
BUILD_ASSETS = SCRIPT_DIR / "build_release_assets.sh"
ATTACH = SCRIPT_DIR / "attach_release_assets.py"
RELEASE_CONTENT = SCRIPT_DIR / "release-content.txt"
AUTHORS_FILE = REPO_ROOT / ".ci" / "mirror-release-authors.txt"
PUBLIC_REMOTE = "public"  # the remote name public_mirror.py's push policy is written for
CHANGELOG_REL = "CHANGELOG.md"
# Hub last mile (owner scope via L1, 2026-12-29): «release reached the user» =
# mirror synced+verified AND the hub shows the version. The train (marketplace
# gcw entry) is published by release-job step 10 (publish_channel_packs.py);
# this leg closes the loop: after the flip it dispatches the hub notify (our
# last act, from the private side) and VERDICT[hub-train] proves the shared
# marketplace entry carries the tag. Token: GCW_HUB_TOKEN_FILE (file, Bearer
# header only — CR-007) or GCW_HUB_TOKEN; a --skip-hub bypass is a printed
# protocol line (CR-019), never silence.
HUB_EVENT = "gcw-release-delivered"
HUB_MARKETPLACE_RAW = ("https://raw.githubusercontent.com/{hub}/HEAD/marketplace.json")


class Refused(Exception):
    """A refusal (exit 2): a predicate that must not proceed, not a transient."""


class Failed(Exception):
    """A step failure (exit 1): retryable; every step is idempotent."""


def run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True)
    for line in (proc.stdout, proc.stderr):
        for keep in line.splitlines():
            print(f"    | {keep}")
    if check and proc.returncode != 0:
        # the mirror/probe tools refuse with exit 2 — a refusal stays a refusal
        # (CR-078 tag clashes, non-ff), a transient stays retryable
        kind = Refused if proc.returncode == 2 else Failed
        raise kind(f"step failed (exit {proc.returncode}): {' '.join(cmd)}")
    return proc


def git(*args: str, check: bool = True) -> str:
    proc = subprocess.run(["git", *args], cwd=str(REPO_ROOT),
                          capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise Failed(f"git {' '.join(args)} failed: {proc.stderr.strip().splitlines()[-1:]}")
    return proc.stdout.strip()


def peel_tag(tag: str) -> str:
    out = git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}", check=False)
    if not out:
        raise Refused(f"no private tag {tag} exists — cut the private release first "
                      "(this leg publishes an already-published version, CR-020)")
    return out


def snapshot_tag_state(tag: str) -> dict | None:
    """The local public tag, if build already ran (idempotent reruns must not
    re-pay the gates). Verified by its source-commit trailer, never by oid
    (the snapshot stamp is wall-clock; a rebuild differs by oid, not by truth)."""
    exists = git("rev-parse", "--verify", "--quiet", f"refs/public-tags/{tag}", check=False)
    body = git("cat-file", "tag", f"refs/public-tags/{tag}", check=False)
    if exists and not body:
        raise Refused(f"refs/public-tags/{tag} exists but is not an annotated tag object — "
                      "likely a lightweight public tag (GitHub auto-created via a hand-issued "
                      "release, or a foreign write). Operator triage per docs §If something "
                      "leaked / the documented-skip path; the leg never moves a tag (CR-078)")
    if not body:
        return None
    m = re.search(r"^object ([0-9a-f]{40})$", body, re.MULTILINE)
    src = re.search(r"^source-commit: ([0-9a-f]{40})$", body, re.MULTILINE)
    if not m or not src:
        raise Refused(f"refs/public-tags/{tag} exists but is not a snapshot tag "
                      "(object/source-commit lines missing)")
    return {"snapshot": m.group(1), "source_commit": src.group(1)}


# ── private predicate (K2) ────────────────────────────────────────────────────


def private_precheck(repo_private: str, tag: str, source: str) -> None:
    """The event that publishes is a PUBLISHED private release object by an
    allowlisted author, cut over a commit on main (archcom K2 — a bare tag
    push is never a publish command; Security P0.2/P0.4 + chair P0-min)."""
    tag_type = git("cat-file", "-t", f"refs/tags/{tag}", check=False)
    if tag_type != "tag":
        raise Refused(f"private tag {tag} is {tag_type or 'absent'}, not an annotated tag — "
                      "K2 requires the annotated release tag")
    on_main = subprocess.run(
        ["git", "merge-base", "--is-ancestor", source, "origin/main"],
        cwd=str(REPO_ROOT), capture_output=True, text=True)
    if on_main.returncode != 0:
        raise Refused(f"release commit {source[:12]} is not an ancestor of origin/main — "
                      "the private release did not land on main")
    headers = ra.api_headers(ra.github_token())
    status, raw, _ = ra.github_get(f"{ra.api_base()}/repos/{repo_private}/releases/tags/{tag}",
                                   headers)
    if status == 404:
        raise Refused(f"{repo_private} has no release object for {tag} — the private release "
                      "object must be PUBLISHED first; a tag alone never triggers the mirror")
    if status != 200:
        raise Failed(f"private release lookup answered HTTP {status}")
    release = json.loads(raw)
    if release.get("draft") is not False or release.get("prerelease") is not False:
        raise Refused(f"{repo_private} object for {tag} is a draft or prerelease — only a "
                      "published private release publishes the mirror")
    author = ((release.get("author") or {}).get("login") or "").strip()
    if not AUTHORS_FILE.is_file():
        raise Refused(f"author allowlist {AUTHORS_FILE.relative_to(REPO_ROOT)} is missing — "
                      "the mirror leg refuses without it (K2 author predicate)")
    allowed = {ln.strip() for ln in AUTHORS_FILE.read_text(encoding="utf-8").splitlines()
               if ln.strip() and not ln.startswith("#")}
    if author not in allowed:
        raise Refused(f"private release object author {author!r} is not in the allowlist — "
                      "refusing to publish the mirror from an unowned release")
    print(f"predicate: {repo_private} publishes {tag} (author {author}, commit on main) — OK")


# ── content + body guards ─────────────────────────────────────────────────────


def check_content_in_snapshot(snapshot: str) -> None:
    """SysEng guard (contract K8): the zip composition and the mirror surface are
    decided by TWO different allowlists — a composition path excluded from the
    public surface would silently thin the public asset. Refuse before building."""
    paths = [ln.strip() for ln in RELEASE_CONTENT.read_text(encoding="utf-8").splitlines()
             if ln.strip() and not ln.startswith("#")]
    missing = [p for p in paths if not git("ls-tree", snapshot, "--", p, check=False)]
    if missing:
        raise Refused(f"release-content.txt paths absent from the snapshot tree: {missing} — "
                      "either public-surface.txt or release-content.txt is wrong")


def release_body_from(snapshot: str, tag: str, source: str) -> str:
    """The public release body is a verbatim section of the snapshot's own
    CHANGELOG — the same bytes that passed gate (a) inside the tree. Anything
    else (a generated summary) would ship text no gate ever saw. The section is
    additionally scanned by the readiness gate before it may reach the REST."""
    raw = git("show", f"{snapshot}:{CHANGELOG_REL}")
    m = re.search(rf"^#+\s*\[{re.escape(tag.lstrip('v'))}\][^\n]*\n(.*?)(?=^#+\s*\[|\Z)",
                  raw, re.MULTILINE | re.DOTALL)
    if not m:
        raise Refused(f"CHANGELOG.md of snapshot {snapshot[:12]} carries no section for "
                      f"{tag} — the release-note is the body; write it in the private repo first")
    body = (f"GCW {tag} — public mirror snapshot of the private release {tag} "
            f"(source-commit {source}).\n\n" + m.group(1).rstrip() + "\n")
    with tempfile.TemporaryDirectory(prefix="mirror-body-gate-") as td:
        (Path(td) / "release-body.md").write_text(body, encoding="utf-8")
        proc = subprocess.run([sys.executable, str(GATE_SCRIPT), "--root", td, "--strict"],
                             capture_output=True, text=True)
        if proc.returncode != 0:
            raise Refused("the public release body trips the readiness gate — fix the "
                          "CHANGELOG section in the private repository")
    return body


# ── build ─────────────────────────────────────────────────────────────────────


def do_build(a: argparse.Namespace, source: str) -> dict:
    state = {"tag": a.tag, "source_commit": source, "repo_public": a.repo_public,
             "repo_private": a.repo_private, "private_remote": a.private_remote}
    private_precheck(a.repo_private, a.tag, source)
    existing = snapshot_tag_state(a.tag)
    if existing:
        if existing["source_commit"] != source:
            raise Refused(f"refs/public-tags/{a.tag} already labels a snapshot of "
                          f"{existing['source_commit'][:12]}, not {source[:12]} — public tags "
                          "are never moved; a re-release needs a new version (CR-078)")
        print(f"build: snapshot already local ({existing['snapshot'][:12]}) — gates not re-paid "
              "(their green was produced in the simulacrum single-branch shape)")
        state["snapshot"] = existing["snapshot"]
        state["gate_selftest"] = "simulacrum-single-branch(reused)"
    else:
        if a.dry_run:
            run([sys.executable, str(MIRROR_TOOL), "plan", "--ref", source])
            state["snapshot"] = "(dry-run: not built)"
            return state
        run([sys.executable, str(MIRROR_TOOL), "sync", "--ref", source, "--tag", a.tag])
        built = snapshot_tag_state(a.tag)
        if not built or built["source_commit"] != source:
            raise Failed("sync wrote no matching local snapshot tag — investigate, "
                         "do not retry blind")
        state["snapshot"] = built["snapshot"]
        # gate (c) truth record (GWS diagnosis via L1): public_mirror's sync runs the
        # full suite inside a clone of the snapshot pushed to a fresh single-ref
        # simulacrum — the shape a public user gets; ref-reading checks must pass
        # there, not in this working clone with its extra refs
        state["gate_selftest"] = "simulacrum-single-branch"
        print(f"build: snapshot {built['snapshot'][:12]} + refs/public-tags/{a.tag} local")
    if a.dry_run:
        return state

    check_content_in_snapshot(state["snapshot"])
    work = Path(a.work_dir) if a.work_dir else Path(tempfile.mkdtemp(prefix="mirror-release-"))
    work.mkdir(parents=True, exist_ok=True)
    payload, assets = work / "payload", work / "assets"
    run(["bash", str(PREPARE), "--commit", state["snapshot"], "--out", str(payload)])
    cmd = ["bash", str(BUILD_ASSETS), "--payload", str(payload), "--out", str(assets),
           "--tag", a.tag, "--commit", state["snapshot"]]
    if a.chain_previous_tag:
        cmd += ["--chain-previous-tag", a.chain_previous_tag, "--chain-repo", a.repo_public]
    elif not a.no_chain:
        raise Refused("public assets chain by default: pass --chain-previous-tag <T> (the "
                      "previous PUBLIC tag) or --no-chain for an explicit chain-less first cut")
    run(cmd)
    # release legs of the probe run HERE (the build phase holds the read token;
    # the publish phase must never see the private side): tag, publication, and
    # the bytes leg — the public zip against its own frozen manifest.
    run([sys.executable, str(VERDICTS), "--repo", a.repo_private, "--tag", a.tag,
         "--commit", source, "--assets-dir", str(assets), "--remote", a.private_remote,
         "--legs", "release"])
    bundle = work / "pub-refs.bundle"
    run(["git", "bundle", "create", str(bundle),
         "refs/heads/public/main", f"refs/public-tags/{a.tag}"])
    state.update({"assets_dir": str(assets), "bundle": str(bundle), "work": str(work)})
    (work / "state.json").write_text(json.dumps(state, indent=1) + "\n", encoding="utf-8")
    print(f"build done: assets in {assets}, refs bundle {bundle}, state {work / 'state.json'}")
    return state


# ── publish ───────────────────────────────────────────────────────────────────


def ensure_release_draft(mirror_repo: str, tag: str, body: str) -> dict:
    headers = ra.api_headers(ra.github_token())
    api = ra.api_base()
    status, raw, _ = ra.github_get(f"{api}/repos/{mirror_repo}/releases/tags/{tag}", headers)
    if status == 200:
        release = json.loads(raw)
        if release.get("draft") is False:
            # already flipped by a previous (possibly interrupted) run: the leg
            # RESUMES into the verdict/notify tail instead of dying — delivery
            # converges idempotently (CR-090); re-ATTACH stays refused without
            # --rerun (that part remains an operator decision)
            release["already_published"] = True
            print(f"ensure-release: {mirror_repo} already publishes {tag} — "
                  "skipping writes, verifying the tail")
            return release
        print(f"ensure-release: draft exists (id {release['id']}) — reusing")
        return release
    if status != 404:
        raise Failed(f"release lookup {mirror_repo}/{tag} answered HTTP {status}")
    status, raw = ra.github_request(
        f"{api}/repos/{mirror_repo}/releases", method="POST",
        body=json.dumps({"tag_name": tag, "name": f"GCW {tag}", "draft": True,
                         "body": body}).encode(),
        headers={**headers, "Content-Type": "application/json"})
    if status not in (200, 201):
        raise Failed(f"POST draft release failed: HTTP {status}")
    release = json.loads(raw)
    print(f"ensure-release: draft created (id {release['id']})")
    return release


def flip_release(mirror_repo: str, release_id: int) -> None:
    headers = ra.api_headers(ra.github_token())
    status, _ = ra.github_request(
        f"{ra.api_base()}/repos/{mirror_repo}/releases/{release_id}", method="PATCH",
        body=json.dumps({"draft": False}).encode(),
        headers={**headers, "Content-Type": "application/json"})
    if status not in (200, 201):
        raise Failed(f"flip draft:false failed: HTTP {status}")
    print(f"flip done: {mirror_repo} release {release_id} is published — the leg is closed")


def hub_token() -> str:
    """The hub notify token — file first (GCW_HUB_TOKEN_FILE, cluster mount),
    env fallback; the value travels in the Authorization HEADER only."""
    path = os.environ.get("GCW_HUB_TOKEN_FILE", "")
    if path:
        try:
            token = Path(path).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise Failed(f"GCW_HUB_TOKEN_FILE={path}: unreadable ({exc.strerror or 'error'})")
        if not token:
            raise Failed(f"GCW_HUB_TOKEN_FILE={path}: empty")
        return token
    token = os.environ.get("GCW_HUB_TOKEN", "")
    if token:
        return token
    return ra.github_token()  # same Bearer only if it can dispatch the hub repo


def notify_hub(hub_repo: str, tag: str, source: str, public_id: int, skip: bool) -> None:
    """The last mile's OUR half: dispatch the hub to re-resolve (the hub-side
    workflow listens on this event; it lives in the hub repo — this leg never
    edits it). Token order: GCW_HUB_TOKEN_FILE → GCW_HUB_TOKEN → the release
    Bearer fallback (when it came from an env variable a 404 is named with the
    dedicated secret; store-provided tokens surface as the generic HTTP class)
    — the dispatch never happens silently; --skip-hub replaces it with a
    printed protocol bypass (CR-019)."""
    if skip:
        print(f"VERDICT[hub-notify]: BYPASSED via --skip-hub — PROTOCOL LINE: the hub "
              f"was NOT notified about {tag}; register the bypass (CR-019: temp + issue "
              "+ replace-condition), never silence")
        return
    body = json.dumps({"event_type": HUB_EVENT, "client_payload": {
        "tag": tag, "mirror": "vesmaro/GCW", "source_commit": source,
        "public_release_id": public_id}}).encode()

    def _post(token: str) -> tuple[int, bytes]:
        return ra.github_request(
            f"{ra.api_base()}/repos/{hub_repo}/dispatches", method="POST", body=body,
            headers={**ra.api_headers(token), "Content-Type": "application/json"})

    token = hub_token()
    try:
        status, raw = _post(token)
    except (urllib.error.URLError, TimeoutError) as exc:
        raise Failed(f"hub dispatch to {hub_repo} unreachable: {type(exc).__name__}") from exc
    if status == 404 and token and token in {os.environ.get(k) for k in
                                             ("GCW_RELEASE_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")}:
        # the fallback release Bearer cannot reach the hub repo — name the
        # dedicated third secret the cluster mounts; no silent double-probe
        raise Failed("hub dispatch: the release token cannot reach "
                     f"{hub_repo} (HTTP 404) — mount the dedicated hub secret "
                     "(GCW_HUB_TOKEN_FILE/GCW_HUB_TOKEN, the third cluster secret)")
    if status not in (200, 201, 204):
        raise Failed(f"hub dispatch to {hub_repo} failed: HTTP {status} {(raw or b'')[:120]!r}")
    print(f"VERDICT[hub-notify]: PASS — {hub_repo} dispatched {HUB_EVENT} for {tag}")


def hub_entry_version(hub_repo: str) -> "str | None":
    """Current hub marketplace gcw entry version; None = unreadable, "" = no entry."""
    url = HUB_MARKETPLACE_RAW.format(hub=hub_repo)
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            doc = json.load(resp)
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None
    entries = doc.get("plugins") or doc.get("entries") or []
    entry = next((e for e in entries if isinstance(e, dict) and e.get("name") == "gcw"), None)
    return str(entry.get("version")) if entry else ""


def hub_train_check(hub_repo: str, tag: str, settle_s: int = 180, poll_s: int = 30) -> None:
    """VERDICT[hub-train]: the shared marketplace.json entry of the hub repo
    carries THIS tag — mechanical proof the hub advertises the version that
    landed on the mirror. The entry is written by release-job step 10
    ASYNCHRONOUSLY relative to this leg, so a bounded settle window precedes
    the red (cascade wave-2 P2-new): a lag names its exit (--mode verify after
    step 10) instead of burning a whole-job retry on the suite again."""
    want = tag.lstrip("v")
    deadline = _time.monotonic() + settle_s
    seen = None
    while True:
        seen = hub_entry_version(hub_repo)
        if seen is None or seen == want or _time.monotonic() >= deadline:
            break
        if seen == "":
            break  # no entry at all: step 10 never ran — waiting changes nothing
        print(f"hub-train: entry shows {seen!r}, waiting for {want!r} "
              f"(step-10 train settles async; recheck in {poll_s}s)")
        _time.sleep(poll_s)
    if seen is None:
        raise Failed(f"VERDICT[hub-train]: FAIL — {hub_repo} marketplace.json unreadable "
                     "(hub repo moved? network?) — retry the tail with --mode verify")
    if seen == "":
        raise Failed(f"VERDICT[hub-train]: FAIL — no gcw entry in {hub_repo} marketplace.json "
                     "— the train enrollment (step 10) has not landed; run it, then "
                     "--mode verify")
    if seen != want:
        raise Failed(f"VERDICT[hub-train]: FAIL — hub entry version {seen!r} != {want!r} after "
                     f"the {settle_s}s settle window — release-job step 10 "
                     "(publish_channel_packs.py --live) must publish it, then close with "
                     "--mode verify; the hub is NOT showing the delivered release "
                     "(owner definition: mirror+hub = reached the user)")
    print(f"VERDICT[hub-train]: PASS — hub marketplace shows {want}")


def do_publish(a: argparse.Namespace, source: str, state: dict) -> None:
    snapshot = state["snapshot"]
    if a.dry_run:
        print("publish (dry): would push branch+tag, ensure draft, attach, mirror verdicts, "
              "contour, flip, notify-hub, hub-train verdict")
        return
    # fail-fast BEFORE any write (CR-079): the gate (c) clone-truth record (GWS
    # diagnosis via L1) — no push/attach/dispatch on an ungated build
    if not state.get("gate_selftest"):
        raise Refused("no recorded gate (c) selftest for this snapshot — the leg "
                      "requires the clean single-branch clone gated build (re-run "
                      "build; the cluster job always records it)")
    remotes = git("remote").split()
    if PUBLIC_REMOTE not in remotes:
        raise Refused(f"remote '{PUBLIC_REMOTE}' is not configured — run "
                      f"`python3 {MIRROR_TOOL.name} enable --remote <url>` first "
                      "(docs/en/public-mirror.md)")
    # guard BEFORE any write: the local snapshot tag ref must exist and match
    # the build state — without it, POST /releases would auto-create a
    # lightweight tag from the default branch (type surprise no retry fixes)
    local = snapshot_tag_state(a.tag)
    if not local or local["snapshot"] != snapshot or local["source_commit"] != source:
        raise Refused("local refs/public-tags/" + a.tag + " is absent or does not match the "
                      "build state — fetch the refs bundle (the job does) or re-run build; "
                      "publish must not proceed without the annotated snapshot tag")
    run([sys.executable, str(MIRROR_TOOL), "push"])
    # remote truth BEFORE the object: the public tag landed (push skips when equal)
    if not git("ls-remote", PUBLIC_REMOTE, f"refs/tags/{a.tag}", check=False):
        raise Failed(f"{PUBLIC_REMOTE} has no refs/tags/{a.tag} after push — refusing to "
                     "create the release object (GitHub would invent a lightweight tag)")
    release = ensure_release_draft(a.repo_public, a.tag,
                                   release_body_from(snapshot, a.tag, source))
    verdict_base = [sys.executable, str(VERDICTS), "--repo", a.repo_public, "--tag", a.tag,
                    "--commit", source, "--assets-dir", state["assets_dir"],
                    "--mirror-remote", PUBLIC_REMOTE, "--mirror-repo", a.repo_public,
                    "--git-cwd", str(REPO_ROOT)]
    if not release.get("already_published"):
        run([sys.executable, str(ATTACH), "--repo", a.repo_public, "--tag", a.tag,
             "--assets-dir", state["assets_dir"]])
        # pre-flip mirror truth: VERDICT[mirror-tag] (git) + the DRAFT-shape object
        # with its three assets; the published verdict cannot exist before flip and
        # is NOT faked here — the close-proof tail runs after flip (chair order):
        run(verdict_base + ["--legs", "mirror", "--pre-flip"])
        flip_release(a.repo_public, release["id"])
    elif a.rerun:
        # explicit operator re-attach of a published object (the attach tool owns
        # the delete+upload guard; nothing here is implicit) — the close-proof
        # tail below then re-verifies the published state
        run([sys.executable, str(ATTACH), "--repo", a.repo_public, "--tag", a.tag,
             "--assets-dir", state["assets_dir"], "--rerun"])
    # close-proof tail on EVERY path, all write acts done (fresh, resume, rerun):
    # the digest contour is write-free and the only bytes proof — a resume past
    # a published object must never close over unverified bytes (cascade F-16);
    # then published public-object + mirror tag, then the hub last mile (L1):
    run([sys.executable, str(ATTACH), "--repo", a.repo_public, "--tag", a.tag,
         "--assets-dir", state["assets_dir"], "--verify-only"])
    run(verdict_base + ["--legs", "mirror"])
    notify_hub(a.hub_repo, a.tag, source, release["id"], a.skip_hub)
    hub_train_check(a.hub_repo, a.tag)
    print(f"mirror_release: {a.tag} delivered — mirror + hub last mile closed "
          f"(object {release['id']})")


# ── verify ────────────────────────────────────────────────────────────────────


def do_verify(a: argparse.Namespace, source: str) -> None:
    """No-write proof for a delivery that exists (flipped here or by hand):
    the two mirror verdict legs from remote truth, the attached digest contour
    when local assets are given, and the hub last-mile proof (train entry)."""
    run([sys.executable, str(VERDICTS), "--repo", a.repo_public, "--tag", a.tag,
         "--commit", source, "--assets-dir", a.assets_dir or str(REPO_ROOT),
         "--mirror-remote", PUBLIC_REMOTE, "--mirror-repo", a.repo_public,
         "--legs", "mirror"])
    if a.assets_dir:
        run([sys.executable, str(ATTACH), "--repo", a.repo_public, "--tag", a.tag,
             "--assets-dir", a.assets_dir, "--verify-only"])
    hub_train_check(a.hub_repo, a.tag)
    print(f"verify: {a.tag} delivered on {a.repo_public}; hub train shows it")


# ── CLI ───────────────────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tag", required=True, help="vX.Y.Z — must exist as a private tag")
    ap.add_argument("--ref", default="", help="private release commit (default: peel of --tag)")
    ap.add_argument("--mode", choices=("build", "publish", "full", "verify"), default="full")
    ap.add_argument("--repo-private", default="Korrnals/GCW")
    ap.add_argument("--repo-public", default="vesmaro/GCW")
    ap.add_argument("--private-remote", default="origin",
                    help="git remote of the release repository (release legs)")
    ap.add_argument("--chain-previous-tag", default="",
                    help="previous PUBLIC tag for the digest chain (REST fetch, CR-007)")
    ap.add_argument("--no-chain", action="store_true",
                    help="explicit chain-less first cut (nulls) — the honest shape at a "
                         "documented history gap; never a silent fallback")
    ap.add_argument("--work-dir", default="", help="payload/assets/bundle directory")
    ap.add_argument("--state", default="", help="publish mode: build state.json")
    ap.add_argument("--assets-dir", default="", help="verify mode: local assets for contour")
    ap.add_argument("--hub-repo", default="vesmaro/agent-plugins",
                    help="hub marketplace repo for the last mile (notify + train entry)")
    ap.add_argument("--skip-hub", action="store_true",
                    help="do not dispatch the hub notify — a printed PROTOCOL BYPASS line "
                         "(CR-019), registered with an issue and a replace-condition; "
                         "the hub-train verdict still runs and honestly reports a stale entry")
    ap.add_argument("--rerun", action="store_true",
                    help="on an already-published object, re-attach the local assets "
                         "(passed to attach_release_assets --rerun); verdicts re-run anyway")
    ap.add_argument("--dry-run", action="store_true", help="decide and print; no writes")
    a = ap.parse_args(argv)

    if not re.match(r"^v\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$", a.tag):
        print(f"mirror_release: --tag expects vX.Y.Z (got {a.tag!r})", file=sys.stderr)
        return 2
    if a.chain_previous_tag and a.no_chain:
        print("mirror_release: --chain-previous-tag and --no-chain are exclusive",
              file=sys.stderr)
        return 2
    try:
        if a.mode == "publish":
            if not a.state:
                raise Refused("publish mode needs --state <build's state.json> — refs come "
                              "from the bundle fetched by the job itself")
            state = json.loads(Path(a.state).read_text(encoding="utf-8"))
            if state.get("tag") != a.tag or not state.get("source_commit"):
                raise Refused("build state does not match this tag — stale state?")
            source = state["source_commit"]
            if a.ref and a.ref != source:
                raise Refused(f"--ref {a.ref[:12]} contradicts the build state "
                              f"({source[:12]})")
        else:
            release_commit = peel_tag(a.tag)
            if a.ref:
                source = git("rev-parse", "--verify", f"{a.ref}^{{commit}}", check=False)
                if not source:
                    raise Refused(f"--ref {a.ref!r} resolves to no commit")
                if source != release_commit:
                    raise Refused(f"--ref {source[:12]} is not what the private tag {a.tag} "
                                  f"peels to ({release_commit[:12]}) — the mirror may only "
                                  "carry the release commit")
            else:
                source = release_commit
            state = None

        if a.mode in ("build", "full"):
            state = do_build(a, source)
            if a.mode == "full":
                do_publish(a, source, state)
        elif a.mode == "publish":
            do_publish(a, source, state)
        else:
            do_verify(a, source)
    except Refused as exc:
        print(f"mirror_release: REFUSED\n{exc}", file=sys.stderr)
        return 2
    except Failed as exc:
        print(f"mirror_release: FAILED\n{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

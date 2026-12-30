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
           never --push), release-content ⊆ snapshot, payload cut + gate-4
           secret-scan (mirror/assets, shared secret_scan.sh, marker left for
           the builder) + assets cut from the SNAPSHOT commit, release legs
           verified, and the refs handed over as a bundle + state.json
           (emptyDir handoff); the bundle ALSO carries the pinned private
           carrier tools ref (refs/heads/tools/main, defect #11) and
           state.json its oid — both job containers run the delivery scripts
           from that one ref, the published content stays the snapshot tree.
           Convergence over already-written refs (R5,
           defect #10): when the mirror already carries the release tag and
           it validates against the freshly gated tree, the build ADOPTS the
           remote refs — the publish leg then writes no git refs at all
  publish  the credential-bearing phase: notes scanned first (mirror/notes,
           same shared scanner — a red scan refuses before any write), then
           push (public_mirror.py push — the
           same policy, gates not re-paid; on an R5-adopted build the refs
           are already equal and nothing is written), ensure the public
           release object (draft-visible resolution → reuse the existing
           draft / resume a published one / POST once — never a duplicate),
           attach, the two mirror verdicts + the
           attached digest contour, flip draft:false — flip is the act that
           makes the release visible — then the hub last mile (owner scope via
           L1 2026-12-29): VERDICT[hub-notify] dispatches the hub repo to
           re-resolve, VERDICT[hub-train] proves the shared marketplace entry
           carries the tag («release reached the user» = mirror synced+verified
           AND hub shows the version).
           One object for every actor: the id ensure resolved is threaded as
           --release-id into ATTACH and VERDICTS (write, check and flip
           converge, v0.59.0 fix)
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
SECRET_SCAN = SCRIPT_DIR / "secret_scan.sh"
BUILD_ASSETS = SCRIPT_DIR / "build_release_assets.sh"
ATTACH = SCRIPT_DIR / "attach_release_assets.py"
RELEASE_CONTENT = SCRIPT_DIR / "release-content.txt"
AUTHORS_FILE = REPO_ROOT / ".ci" / "mirror-release-authors.txt"
# Ordering marker of gate 4, byte-identical to the private contour: written by
# the orchestrator AFTER a clean scan (release_job.sh:141/181), demanded by
# build_release_assets.sh and stripped by it before the zip — the marker never
# enters an artifact (card 66e46208).
SCAN_MARKER = ".release-scan-done"
PUBLIC_REMOTE = "public"  # the remote name public_mirror.py's push policy is written for
# Delivery tools of BOTH job containers run from this pinned private carrier
# ref (defect #11, L1 2026-12-30): do_build creates it from the build clone's
# HEAD, ships it inside pub-refs.bundle, and pins its oid into state.json;
# the publish leg checks it out and runs the scripts from it. The published
# CONTENT remains the snapshot tree — only the tools are carrier-pinned.
TOOLS_REF = "refs/heads/tools/main"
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


# ── gate 4: secret-scan over the public channel (CR-035, card 66e46208) ───────


def secret_scan(path: Path | str, *, gate_id: str) -> None:
    """The private contour's step 4 applied to the mirror leg: the SAME shared
    scanner (scripts/release/secret_scan.sh — pinned gitleaks from pins.env,
    always --redact'ed findings, one bootstrap) run over the exact bytes about
    to enter the public channel. No scanner logic is duplicated here — this is
    the single-source call.

    A leak OR a scanner error is a NAMED ABORT (exit 2, a refusal — not a
    transient retry: the same bytes reproduce the same verdict; the source
    release must be fixed, CR-078). Nothing is built and nothing uploads on a
    red scan; and skipping the call delivers nothing either, because the
    builder demands the marker a clean scan leaves behind (e5bf01e2-era E2E
    proved the guard alive: FATAL ordering violation → job RED)."""
    if not SECRET_SCAN.is_file():
        raise Refused(f"shared scanner missing: {SECRET_SCAN} — the mirror leg "
                      "refuses to run an upload without the secret gate (CR-035)")
    proc = run(["bash", str(SECRET_SCAN), "--path", str(path), "--gate-id", gate_id],
               check=False)
    if proc.returncode != 0:
        raise Refused(
            f"VERDICT[secret-scan:{gate_id}]: ABORT — pinned gitleaks returned "
            f"rc={proc.returncode} over {path}; the redacted finding list (rule / "
            "file:line) is in the log above. The public channel never carries "
            "unscanned bytes (CR-035) — fix the private source, re-cut, never "
            "retry this leg hoping for a different verdict on the same bytes")


def scan_notes(body: str, tag: str) -> None:
    """The notes half of gate 4: the release body is published text the payload
    scan never covers at all — CHANGELOG.md is not in release-content.txt, and
    the header line is minted here (card 66e46208). Staged into a temp dir and
    run through the same shared scanner before any write act of the publish
    phase."""
    with tempfile.TemporaryDirectory(prefix="mirror-notes-scan-") as td:
        (Path(td) / f"{tag}.release-notes.md").write_text(body, encoding="utf-8")
        secret_scan(Path(td), gate_id="mirror/notes")


# ── build ─────────────────────────────────────────────────────────────────────


def adopt_remote_snapshot(tag: str, source: str, local_tip: str) -> dict | None:
    """R5 convergence over already-written refs (L1 amendment 2026-12-30,
    defect #10 — the v0.59.0 genesis run wrote the mirror's git side BEFORE
    the object leg died): when the mirror already carries refs/tags/{tag},
    the build ADOPTS that tag instead of rendering a snapshot whose push
    would die non-ff / tag-clash (public tags are never moved, CR-078 —
    force is not a fix). Returns None when the remote has no such tag (the
    normal first run).

    The remote is never trusted on its word: the tag is fetched by an
    EXPLICIT refspec into a scratch ref — --no-tags doctrine (FORENSIC V2:
    only the named ref, no auto-following can write refs into this
    repository) — then validated against the freshly built tree: annotated
    type, the source-commit trailer equals THIS release commit, and the
    labeled commit's tree is byte-equal to the tree the gates just went
    green on (a fresh local digest, not a remembered one — a green past
    build is not transitive). Valid → refs/public-tags/{tag} is re-pointed
    to the remote tag object, so public_mirror.py push sees equal oids and
    skips both ref legs (zero ref writes); invalid → a named Refused. This
    function only READS the remote: nothing here can move or add anything."""
    proc = subprocess.run(["git", "ls-remote", PUBLIC_REMOTE, f"refs/tags/{tag}"],
                          cwd=str(REPO_ROOT), capture_output=True, text=True)
    if proc.returncode != 0:
        raise Failed(f"mirror ls-remote {PUBLIC_REMOTE} unreachable: "
                     f"{proc.stderr.strip()[:120] or type(proc).__name__}")
    line = proc.stdout.strip()
    if not line:
        return None
    remote_tag_oid = line.split("\t", 1)[0].strip()
    scratch = f"refs/adopt/{tag}"
    fetch = subprocess.run(["git", "fetch", "--no-tags", "--quiet", PUBLIC_REMOTE,
                            f"refs/tags/{tag}:{scratch}"],
                           cwd=str(REPO_ROOT), capture_output=True, text=True)
    remote_snapshot, why = "", None
    try:
        if fetch.returncode != 0:
            # the tag vanished mid-run (a parallel sanitize?) — the normal
            # build path stays correct; the push leg is loud on its own
            return None
        if git("cat-file", "-t", scratch, check=False) != "tag":
            why = "it is not an annotated tag object (lightweight tag? foreign write?)"
        else:
            body = git("cat-file", "tag", scratch, check=False)
            m_obj = re.search(r"^object ([0-9a-f]{40})$", body, re.MULTILINE)
            m_src = re.search(r"^source-commit: ([0-9a-f]{40})$", body, re.MULTILINE)
            if not m_obj or not m_src:
                why = "its annotation lacks the object/source-commit lines of a snapshot tag"
            elif m_src.group(1) != source:
                remote_snapshot = m_obj.group(1)
                why = (f"it names source-commit {m_src.group(1)[:12]}, not this release "
                       f"commit {source[:12]}")
            else:
                remote_snapshot = m_obj.group(1)
                tree_remote = git("rev-parse", f"{remote_snapshot}^{{tree}}", check=False)
                tree_local = git("rev-parse", f"{local_tip}^{{tree}}", check=False)
                if not tree_remote or not tree_local or tree_remote != tree_local:
                    why = (f"it labels tree {(tree_remote or 'unreadable')[:12]} while the "
                           f"freshly gated snapshot tree is {(tree_local or 'unreadable')[:12]}")
    finally:
        git("update-ref", "-d", scratch, check=False)
    if why:
        raise Refused(f"mirror tag {tag} labels foreign content — {why}; public tags are "
                      "never moved (CR-078): sanitize the mirror tag or re-cut under a new "
                      "version; nothing was written to the remote")
    git("update-ref", "-m", "mirror_release: adopt the validated remote snapshot tag",
        f"refs/public-tags/{tag}", remote_tag_oid)
    print(f"adopt: mirror already carries {tag} (tag {remote_tag_oid[:12]}, snapshot "
          f"{remote_snapshot[:12]}, tree matches the fresh build) — the publish leg writes "
          "no git refs")
    return {"snapshot": remote_snapshot, "tag_oid": remote_tag_oid}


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
        # R5 (defect #10): the gates were just re-paid on the freshly built
        # tree above; if the mirror already carries this tag with the same
        # tree, converge onto the remote refs instead of writing a duplicate
        # snapshot no push can deliver (never-move, CR-078).
        adopted = adopt_remote_snapshot(a.tag, source, built["snapshot"])
        state["snapshot"] = adopted["snapshot"] if adopted else built["snapshot"]
        # gate (c) truth record (GWS diagnosis via L1): public_mirror's sync runs the
        # full suite inside a clone of the snapshot pushed to a fresh single-ref
        # simulacrum — the shape a public user gets; ref-reading checks must pass
        # there, not in this working clone with its extra refs
        state["gate_selftest"] = ("simulacrum-single-branch(remote-ref-adopted)" if adopted
                                  else "simulacrum-single-branch")
        print(f"build: snapshot {state['snapshot'][:12]} + refs/public-tags/{a.tag} local"
              + (" (remote refs adopted, R5)" if adopted else ""))
    if a.dry_run:
        return state

    check_content_in_snapshot(state["snapshot"])
    work = Path(a.work_dir) if a.work_dir else Path(tempfile.mkdtemp(prefix="mirror-release-"))
    work.mkdir(parents=True, exist_ok=True)
    payload, assets = work / "payload", work / "assets"
    run(["bash", str(PREPARE), "--commit", state["snapshot"], "--out", str(payload)])
    # gate 4 BEFORE the zip (card 66e46208 — the delivery leg must run the same
    # secret gate as the private contour, release_job.sh steps 4→6): scan the
    # payload, then leave the marker the builder demands and strips pre-zip.
    secret_scan(payload, gate_id="mirror/assets")
    (payload / SCAN_MARKER).touch()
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
    # Carrier tools (defect #11, L1 decision 2026-12-30): the PUBLISH container
    # must run the delivery tools from the SAME pinned private carrier ref as
    # this build container (the clone it is executing in), not from the
    # snapshot tree. The v0.59.0 genesis rerun died exactly here: the job's
    # publish leg checked out refs/heads/public/main and executed
    # scripts/release/* FROM THE SNAPSHOT — pre-fix code for a tag cut before
    # the fix wave — so a green object leg was unreachable by construction
    # (traceback in a post_tag_verdicts call that no longer exists on main).
    # The bundle is the transport: the publish container holds no read secret
    # (K5 phase split), so the carrier ref rides with the public refs. The
    # PUBLISHED content stays the snapshot tree everywhere — only the tools
    # move to the carrier. The ref is pinned into state.json so the publish
    # leg can prove which tools it is running.
    run(["git", "update-ref", TOOLS_REF, "HEAD"])
    run(["git", "bundle", "create", str(bundle), "refs/heads/public/main",
         f"refs/public-tags/{a.tag}", TOOLS_REF])
    tools_oid = run(["git", "rev-parse", TOOLS_REF]).stdout.strip()
    state.update({"assets_dir": str(assets), "bundle": str(bundle), "work": str(work),
                  "tools_ref": TOOLS_REF, "tools_oid": tools_oid})
    (work / "state.json").write_text(json.dumps(state, indent=1) + "\n", encoding="utf-8")
    print(f"build done: assets in {assets}, refs bundle {bundle} (carrier tools "
          f"{tools_oid[:12] or '?'} pinned as {TOOLS_REF}), state {work / 'state.json'}")
    return state


# ── publish ───────────────────────────────────────────────────────────────────


def ensure_release_draft(mirror_repo: str, tag: str, body: str) -> dict:
    """Exactly one release object for the tag — resolve first, POST only when
    genuinely absent (defect #7, v0.59.0 wave: the old blind
    GET /releases/tags/{tag} 404s for a draft-only tag even to the owner, so
    every retry POSTed a NEW draft — three orphans on the mirror — while
    attach/verdicts/flip each resolved a different one through list order).
    Resolution now goes through the single resolver
    (release_assets.resolve_release_by_tag): an existing draft is REUSED, a
    published-only object is the resume signal, more than one object refuses
    by id (never re-pollutes a dirty state after sanitization)."""
    headers = ra.api_headers(ra.github_token())
    api = ra.api_base()
    try:
        release = ra.resolve_release_by_tag(mirror_repo, tag, ra.github_token(),
                                            want_draft=True)
    except ra.AmbiguousReleaseError as exc:
        raise Refused(f"{exc}; {mirror_repo} carries duplicate release objects for {tag} — "
                      "sanitize them first (delete the orphans, keep the one the leg "
                      "converges on), then rerun; this leg never adds another")
    except ra.ReleaseLookupError as exc:
        raise Failed(str(exc))
    if release is not None:
        if release.get("already_published"):
            # already flipped by a previous (possibly interrupted) run: the leg
            # RESUMES into the verdict/notify tail instead of dying — delivery
            # converges idempotently (CR-090); re-ATTACH stays refused without
            # --rerun (that part remains an operator decision)
            print(f"ensure-release: {mirror_repo} already publishes {tag} — "
                  "skipping writes, verifying the tail")
            return release
        print(f"ensure-release: draft exists (id {release['id']}) — reusing, not duplicating")
        return release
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
    # carrier-tools proof (defect #11): when the build state pinned delivery
    # tools to a private carrier ref, this process must be RUNNING from that
    # oid — checkout of the snapshot tree (refs/heads/public/main) instead of
    # the tools ref would silently resurrect pre-fix scripts and dead-lock
    # the leg (the v0.59.0 genesis rerun: a traceback in a tags-endpoint call
    # that no longer exists on main). Fail before any write.
    tools_oid = str(state.get("tools_oid", "") or "")
    if tools_oid:
        here = git("rev-parse", "HEAD", check=False)
        if here != tools_oid:
            raise Refused(
                f"publish leg runs tools at {(here[:12] or 'unknown')}, but the build state "
                f"pinned carrier tools {TOOLS_REF} = {tools_oid[:12]} — fetch the bundle and "
                "`git checkout -q " + TOOLS_REF + "` before --mode publish (carrier tools "
                "contract, defect #11); nothing was written")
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
    # gate 4, notes half (card 66e46208): the body is built first and scanned
    # through the shared scanner BEFORE any write act — a red notes scan refuses
    # the whole publish (no push, no POST), same semantics as the private step 4.
    body = release_body_from(snapshot, a.tag, source)
    scan_notes(body, a.tag)
    run([sys.executable, str(MIRROR_TOOL), "push"])
    # remote truth BEFORE the object: the public tag landed (push skips when equal)
    if not git("ls-remote", PUBLIC_REMOTE, f"refs/tags/{a.tag}", check=False):
        raise Failed(f"{PUBLIC_REMOTE} has no refs/tags/{a.tag} after push — refusing to "
                     "create the release object (GitHub would invent a lightweight tag)")
    release = ensure_release_draft(a.repo_public, a.tag, body)
    # ONE object for every actor of the publish leg (defect #7, v0.59.0: with
    # duplicate drafts, attach wrote one, the post-upload check read another,
    # the flip targeted a third): the id ensure resolved is threaded into
    # ATTACH and VERDICTS, and flip already goes by it.
    release_id_args = ["--release-id", str(release["id"])]
    verdict_base = [sys.executable, str(VERDICTS), "--repo", a.repo_public, "--tag", a.tag,
                    "--commit", source, "--assets-dir", state["assets_dir"],
                    "--mirror-remote", PUBLIC_REMOTE, "--mirror-repo", a.repo_public,
                    "--git-cwd", str(REPO_ROOT)] + release_id_args
    if not release.get("already_published"):
        run([sys.executable, str(ATTACH), "--repo", a.repo_public, "--tag", a.tag,
             "--assets-dir", state["assets_dir"]] + release_id_args)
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
             "--assets-dir", state["assets_dir"], "--rerun"] + release_id_args)
    # close-proof tail on EVERY path, all write acts done (fresh, resume, rerun):
    # the digest contour is write-free and the only bytes proof — a resume past
    # a published object must never close over unverified bytes (cascade F-16);
    # then published public-object + mirror tag, then the hub last mile (L1):
    run([sys.executable, str(ATTACH), "--repo", a.repo_public, "--tag", a.tag,
         "--assets-dir", state["assets_dir"], "--verify-only"] + release_id_args)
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

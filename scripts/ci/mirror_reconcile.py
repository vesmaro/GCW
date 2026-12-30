#!/usr/bin/env python3
"""mirror_reconcile.py — the CR-090 poller (own-cluster CronJob, archcom
2026-12-29): reconcile the public mirror against the private release train and
create the one mirror-sync Job when a PUBLISHED private release has not been
delivered. The poller is the always-on safety net; the Ф3 step and
`make mirror-release` are the other entrances to the SAME deterministic job
name (the executor-wide lock, K3).

Contract (docs/en/public-mirror.md §Automatic delivery, ADR 0046):

  * event  = the latest PUBLISHED private release object (the GitHub
    /releases/latest endpoint already excludes drafts and prereleases) whose
    author is in .ci/mirror-release-authors.txt (fetched from the private repo
    — single source, not a copy in the CronJob spec), and whose annotated tag
    peels to a commit on main (verified by the job itself, K2);
  * lag    = the mirror lacks the public tag, or the public release object is
    absent/draft while the private one is published;
  * baseline = the CURRENT mirror tip: a lagging tag BELOW the highest public
    tag is a retro-publication — forbidden by rule (the history gap stays a
    documented skip, never a silent hole, K10); it is reported, not fixed;
  * kill-switch = configmap mirror-sync-pause present → no action, honest log;
  * status = configmap mirror-sync-status written every decision (the pod of
    the job holds no cluster credentials; the writers are the runner/poller).

Transport is injectable so the decision core is testable without a cluster or
network (tests/test_mirror_reconcile.py). Stdlib only.

Usage (one tick):  python3 scripts/ci/mirror_reconcile.py [--dry]
Requires (cluster mode): mounted service-account token at the standard
K8s path; secret gcw-mirror-read-token mounted (file). --dry reads only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

REPO_PRIVATE = os.environ.get("MIRROR_REPO_PRIVATE", "Korrnals/GCW")
REPO_PUBLIC = os.environ.get("MIRROR_REPO_PUBLIC", "vesmaro/GCW")
REPO_HUB = os.environ.get("MIRROR_REPO_HUB", "vesmaro/agent-plugins")
AUTHORS_PATH = f".ci/mirror-release-authors.txt"
API = "https://api.github.com"
NS = os.environ.get("MIRROR_NS", "gcw-ci-test")
JOB_IMAGE = os.environ.get("MIRROR_IMAGE", "python:3.12-slim")
SA_DIR = Path("/var/run/secrets/kubernetes.io/serviceaccount")

# Git identity for every container of the delivery job (bug cc5e010e): cluster
# pods carry no git config, so the snapshot creation died inside the build
# container with `git commit-tree` exit 128 — "unable to auto-detect email
# address". The identity is the mirror bot (CR-032), byte-identical to every
# snapshot commit made so far and to the plan-pod env in run_mirror_cluster.sh
# (both entrances, one semantics). It touches the commit/tag objects only —
# never the content tree — so the trailer-based resume logic in
# mirror_release.py is unaffected.
GIT_IDENTITY_ENV = [
    {"name": "GIT_AUTHOR_NAME", "value": "Korrnals"},
    {"name": "GIT_AUTHOR_EMAIL", "value": "Korrnals@users.noreply.github.com"},
    {"name": "GIT_COMMITTER_NAME", "value": "Korrnals"},
    {"name": "GIT_COMMITTER_EMAIL", "value": "Korrnals@users.noreply.github.com"},
]

Transport = Callable[[str, dict[str, str], bytes | None, str], tuple[int, bytes]]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The Bearer header rides API-host requests only — a 3xx must not carry the
    read token to a redirect target (same transport rule as release_assets)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        return None


_GH_OPENER = urllib.request.build_opener(_NoRedirect)


def gh_get(url: str, token: str = "") -> tuple[int, dict | list | None]:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "gcw-mirror-reconcile"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with _GH_OPENER.open(req, timeout=60) as resp:
            return resp.status, json.load(resp)
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, ValueError):
        return 0, None


def k8s(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    token = (SA_DIR / "token").read_text(encoding="utf-8").strip()
    ca = str(SA_DIR / "ca.crt")
    import ssl
    ctx = ssl.create_default_context(cafile=ca)
    base = os.environ.get("KUBERNETES_SERVICE_HOST", "kubernetes.default.svc")
    url = f"https://{base}:443{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        **({"Content-Type": "application/json"} if data else {}),
    })
    try:
        with urllib.request.urlopen(req, timeout=30, context=ctx) as resp:
            return resp.status, json.load(resp)
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.load(exc)
        except Exception:
            return exc.code, {}
    except Exception as exc:  # cluster API unreachable is a red tick, never a silent one
        return 0, {"error": type(exc).__name__}


TAG_FULL_RE = re.compile(r"^v\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")


def _q(value: str) -> str:
    """shell-quote an interpolated release identifier (tag/prev) — defense in
    depth even after regex validation (Security P1-1: the pod runs sh -c)."""
    import shlex
    return shlex.quote(value)


def semver(tag: str) -> tuple:
    m = re.match(r"^v(\d+)\.(\d+)\.(\d+)(?:-(.+))?$", tag)
    return ((int(m.group(1)), int(m.group(2)), int(m.group(3)), 0 if m.group(4) else 1,
             m.group(4) or "") if m else (0, 0, 0, 0, ""))


# ── decision core (pure) ──────────────────────────────────────────────────────


def decide(latest_private: dict | None, authors: set[str], public_tag_exists: bool,
           public_release: dict | None, highest_public_tag: str,
           paused: bool) -> dict:
    """Return {action, tag, reason, chain_prev}. action ∈ noop|pause|retro|create."""
    if paused:
        return {"action": "pause", "reason": "mirror-sync-pause is set; manual owner/TL word "
                                             "only (kill-switch, K6)", "tag": ""}
    if not latest_private:
        return {"action": "noop", "reason": "private latest unreadable — honest red tick "
                                            "(read token revoked? network?)", "tag": ""}
    tag = latest_private.get("tag_name", "")
    if not TAG_FULL_RE.match(tag or ""):
        return {"action": "noop", "reason": f"latest private release tag {tag!r} is not vX.Y.Z",
                "tag": tag}
    author = ((latest_private.get("author") or {}).get("login") or "").strip()
    if author not in authors:
        return {"action": "noop", "reason": f"private object author {author!r} not allowlisted "
                                            "— refusing to publish unowned releases (K2)",
                "tag": tag}
    if public_tag_exists and public_release and public_release.get("draft") is False:
        return {"action": "noop", "reason": f"mirror carries {tag} published — nothing pending",
                "tag": tag}
    if highest_public_tag and semver(tag) < semver(highest_public_tag):
        return {"action": "retro", "tag": tag,
                "reason": f"{tag} is below the mirror tip ({highest_public_tag}) — "
                          "retro-publication is forbidden (K10 baseline); the gap must be a "
                          "documented skip, decided by GWS, not a poller fix"}
    # previous public published tag for the digest chain (K8): the highest
    # published public release strictly below this tag; none → explicit --no-chain
    return {"action": "create", "tag": tag,
            "reason": f"lag: public tag={'yes' if public_tag_exists else 'no'}, "
                      f"public object={'published' if public_release and public_release.get('draft') is False else 'absent/draft'}",
            "chain_prev": highest_public_tag if (highest_public_tag and
                                                 semver(highest_public_tag) < semver(tag)) else ""}


def job_manifest(tag: str, chain_prev: str) -> dict:
    """The single executable source of the mirror job pod-spec (archcom K3; the
    operator runner renders THIS function — no second copy). The declarative
    contract lives in .ci/mirror-pipeline.yml; SYNC NOTE applies to it only.
    Deterministic name = the lock. Identifiers are regex-validated and
    shell-quoted before interpolation into the container scripts."""
    if not TAG_FULL_RE.match(tag):
        raise ValueError(f"refusing to build a job for a non-release tag {tag!r}")
    if chain_prev and not TAG_FULL_RE.match(chain_prev):
        raise ValueError(f"refusing chain-previous {chain_prev!r}: not vX.Y.Z")
    chain_args = " --no-chain" if not chain_prev else f" --chain-previous-tag {_q(chain_prev)}"
    build_script = (
        "set -e; apt-get update -qq >/dev/null 2>&1; "
        # curl is not optional: do_build runs gate 4 (secret_scan.sh →
        # bootstrap_gitleaks, lib_release.sh) which fetches the pinned gitleaks
        # binary — the slim pod image ships without curl (wave-4 defect:
        # "curl: command not found" → scan rc≠0 → correct ABORT).
        "DEBIAN_FRONTEND=noninteractive apt-get install -y -qq git make curl >/dev/null; "
        "ln -sf /usr/local/bin/python3 /usr/bin/python3 || true; "
        "export GCW_RELEASE_TOKEN=$(cat /run/secrets/read/token); "
        "printf '#!/bin/sh\\ncase \"$1\" in\\n *[Uu]sername*) printf Korrnals\\\\n;;\\n"
        " *[Pp]assword*) cat /run/secrets/read/token;;\\n *) exit 1;;\\nesac\\n' "
        "> /tmp/askpass.sh; chmod 700 /tmp/askpass.sh; "
        "export GIT_ASKPASS=/tmp/askpass.sh GIT_TERMINAL_PROMPT=0 LC_ALL=C LANG=C; "
        f"git clone -q https://github.com/{REPO_PRIVATE}.git /gcw; cd /gcw; "
        f"git remote add public https://github.com/{REPO_PUBLIC}.git; "
        "git fetch -q --no-tags public +refs/heads/main:refs/heads/public/main || true; "
        # a rerun must SEE a tag the previous (dead) run already pushed — trailer
        # comparison in mirror_release then skips the gates instead of clashing
        # (--no-tags on every fetch here: git's tag-following would otherwise
        #  STORE the mirror's tags under refs/tags/* of the running repo — the
        #  stray v2.0.0/v3.0.0 forensic class of 2026-12-29, see CR-090 notes)
        f"git fetch -q --no-tags public +refs/tags/{_q(tag)}:refs/public-tags/{_q(tag)} || true; "
        f"python3 scripts/release/mirror_release.py --tag {_q(tag)} --mode build "
        f"{chain_args} --repo-private {REPO_PRIVATE} --repo-public {REPO_PUBLIC} "
        f"--hub-repo {REPO_HUB} --work-dir /work"
    )
    publish_script = (
        "set -e; apt-get update -qq >/dev/null 2>&1; "
        # curl: do_publish runs the notes half of gate 4 (scan_notes →
        # secret_scan.sh → bootstrap_gitleaks) before any push/POST — same
        # bootstrap dependency as the build container (wave-4 defect).
        "DEBIAN_FRONTEND=noninteractive apt-get install -y -qq git curl >/dev/null; "
        "ln -sf /usr/local/bin/python3 /usr/bin/python3 || true; "
        "export GCW_RELEASE_TOKEN=$(cat /run/secrets/write/token); "
        "export GCW_PUBLIC_PUSH_TOKEN_FILE=/run/secrets/write/token; "
        "export GCW_HUB_TOKEN_FILE=/run/secrets/hub/token; "
        "export LC_ALL=C LANG=C; "
        "mkdir -p /publish; cd /publish; git init -q .; "
        # Carrier-tools contract (defect #11, L1 2026-12-30): the delivery
        # scripts run from refs/heads/tools/main — the private carrier ref
        # do_build pinned into the bundle and state.json (same oid as the
        # build container's clone) — NEVER from the snapshot branch: a tag cut
        # before a fix wave would execute pre-fix tools and the object legs
        # could never go green (the v0.59.0 genesis deadlock). The snapshot
        # refs below are push SUBJECTS, not the tools checkout; the published
        # content remains the snapshot tree.
        f"git fetch -q --no-tags /work/pub-refs.bundle +refs/heads/public/main:refs/heads/public/main "
        f"+refs/heads/tools/main:refs/heads/tools/main "
        f"+refs/public-tags/{_q(tag)}:refs/public-tags/{_q(tag)}; "
        "git checkout -q refs/heads/tools/main; "
        f"git remote add public https://github.com/{REPO_PUBLIC}.git; "
        f"python3 scripts/release/mirror_release.py --tag {_q(tag)} --mode publish "
        f"--repo-private {REPO_PRIVATE} --repo-public {REPO_PUBLIC} "
        f"--hub-repo {REPO_HUB} --state /work/state.json"
    )
    return {
        "apiVersion": "batch/v1", "kind": "Job",
        "metadata": {"name": f"gcw-mirror-{tag}", "labels": {"app": "gcw-mirror-sync",
                                                             "gcw-tag": tag}},
        "spec": {"backoffLimit": 2, "activeDeadlineSeconds": 5400, "template": {"metadata": {
            "labels": {"app": "gcw-mirror-sync"}}, "spec": {
            "restartPolicy": "Never", "automountServiceAccountToken": False,
            "shareProcessNamespace": False,
            "initContainers": [{"name": "build", "image": JOB_IMAGE,
                                "securityContext": {"privileged": True},
                                "command": ["sh", "-c", build_script],
                                "env": list(GIT_IDENTITY_ENV),
                                "volumeMounts": [{"name": "work", "mountPath": "/work"},
                                                 {"name": "read-token",
                                                  "mountPath": "/run/secrets/read",
                                                  "readOnly": True}]},
                               ],
            "containers": [{"name": "publish", "image": JOB_IMAGE,
                            "securityContext": {"privileged": False},
                            "command": ["sh", "-c", publish_script],
                            "env": list(GIT_IDENTITY_ENV),
                            "volumeMounts": [{"name": "work", "mountPath": "/work"},
                                             {"name": "write-token",
                                              "mountPath": "/run/secrets/write",
                                              "readOnly": True},
                                             {"name": "hub-token",
                                              "mountPath": "/run/secrets/hub",
                                              "readOnly": True}]}],
            "volumes": [{"name": "work", "emptyDir": {}},
                        {"name": "read-token", "secret": {"secretName": "gcw-mirror-read-token",
                                                          "defaultMode": 0o400}},
                        {"name": "write-token", "secret": {"secretName": "gcw-mirror-write-token",
                                                           "defaultMode": 0o400}},
                        {"name": "hub-token", "secret": {"secretName": "gcw-mirror-hub-token",
                                                         "defaultMode": 0o400}}]}}}}


# ── tick ──────────────────────────────────────────────────────────────────────


def tick(dry: bool, gh: Callable = gh_get, k8s_call: Callable = k8s,
         read_token_path: str = "/run/secrets/read/token") -> dict:
    """One reconcile tick. Returns the decision dict; tick() never raises for
    remote problems — every branch lands in a named outcome the status writer
    records, and main() maps non-green outcomes to a non-zero exit (K6)."""
    token = ""
    try:
        token = Path(read_token_path).read_text(encoding="utf-8").strip()
    except OSError:
        pass  # anonymous reads of a PUBLIC mirror are fine; private reads fail honestly
    st_pause, _ = k8s_call("GET", f"/api/v1/namespaces/{NS}/configmaps/mirror-sync-pause")
    paused = st_pause == 200
    if paused:  # the kill-switch wins over everything, including a broken read token,
        # and is still WRITTEN to status (K6: the pause must be visible on the board)
        decision = {"action": "pause", "tag": "", "rc": 0,
                    "reason": "mirror-sync-pause is set; manual owner/TL word only "
                              "(kill-switch, K6)"}
        return _finalize(dry, decision, k8s_call)

    # the FULL published tail, not just /latest: releases published while a leg
    # was down are queued, the SMALLEST undelivered one goes first (intermediate
    # versions must not vanish silently — CR-090)
    st_list, pend = gh(f"{API}/repos/{REPO_PRIVATE}/releases?per_page=100", token)
    candidates: list[dict] = []
    if st_list == 200 and isinstance(pend, list):
        candidates = [r for r in pend if isinstance(r, dict)
                      and r.get("draft") is False and not r.get("prerelease")
                      and TAG_FULL_RE.match(r.get("tag_name", ""))]
        candidates.sort(key=lambda r: semver(r["tag_name"]))
    elif st_list != 200:
        # Q1 (wave-3 Quality): 401/403/404 from a rotated or unscoped PAT must be a
        # NAMED RED tick — a silently empty tail looks exactly like health, and the
        # poller goes blind precisely in the class CR-090 exists to catch
        decision = {"action": "blind", "tag": "", "rc": 1,
                    "reason": f"private releases list answered HTTP {st_list} — read token "
                              "rotated/revoked or scope lost: the safety net is BLIND "
                              "(named red, not green 'nothing pending')"}
        return _finalize(dry, decision, k8s_call)

    authors: set[str] = set()
    st_auth, raw = gh(f"{API}/repos/{REPO_PRIVATE}/contents/{AUTHORS_PATH}", token)
    if st_auth == 200 and isinstance(raw, dict) and raw.get("content"):
        import base64
        text = base64.b64decode(raw["content"]).decode("utf-8", "replace")
        authors = {ln.strip() for ln in text.splitlines()
                   if ln.strip() and not ln.strip().startswith("#")}
    elif candidates:
        decision = {"action": "blind", "tag": candidates[-1]["tag_name"], "rc": 1,
                    "reason": f"author allowlist {AUTHORS_PATH} unreadable (HTTP {st_auth}) — "
                              "the poller refuses blind publication (K2), fix the read token"}
        return _finalize(dry, decision, k8s_call)

    st_pub, pub_rels = gh(f"{API}/repos/{REPO_PUBLIC}/releases?per_page=100", token="")
    published_public = {r.get("tag_name") for r in (pub_rels or [])
                        if isinstance(r, dict) and r.get("draft") is False
                        and not r.get("prerelease")} if st_pub == 200 else set()
    highest_public = max(published_public, key=semver) if published_public else ""

    decision = {"action": "noop", "tag": "", "rc": 0, "reason": "nothing pending",
                "pending": [r["tag_name"] for r in candidates]}
    skipped: list[str] = []       # named candidates passed over by the scan
    retro_skips: list[str] = []   # subset: below the mirror tip (K10 skip, never a job)
    if True:  # scan pass (pause returned above)
        for rel in candidates:  # ascending: deliver the oldest gap first
            tag = rel["tag_name"]
            st_tag, _ = gh(f"{API}/repos/{REPO_PUBLIC}/git/ref/tags/{tag}", token="")
            st_rel, pub_obj = gh(f"{API}/repos/{REPO_PUBLIC}/releases/tags/{tag}", token="")
            d = decide(rel, authors, st_tag == 200,
                       pub_obj if st_rel == 200 else None, highest_public, paused=False)
            if d["action"] == "create":
                below = [t for t in published_public
                         if t != tag and semver(t) < semver(tag)]
                d["chain_prev"] = max(below, key=semver) if below else ""
                decision = d
                break
            if d["action"] == "retro":
                # CR-090 automation blocker (SRE card 0c62e269, proved by a live --dry
                # tick): a lagging tag BELOW the mirror tip is a documented
                # retro-publication SKIP — forbidden to publish (decide() still reports
                # action "retro"; the poller never turns it into a job). It must NOT end
                # the scan: the old break-on-retro let a single history gap (v0.7.0 under
                # a v0.58.2 tip) mask every newer pending release, so the directive
                # "release published → mirror caught up" was never executed for the real
                # lag (v0.59.0). Record it by name and keep scanning upward.
                retro_skips.append(tag)
                skipped.append(tag)
                continue
            if d["action"] == "noop" and "unreadable" not in d["reason"]:
                skipped.append(tag)
                decision["reason"] = d["reason"]  # latest delivered — but keep scanning
    if retro_skips:  # a retro skip line rides the status whether or not a create follows
        decision["skipped_retro"] = retro_skips
        decision["skipped"] = skipped
        note = "skipped retro: " + ", ".join(
            f"{t} below mirror tip ({highest_public})" for t in retro_skips)
        decision["reason"] = note + "; " + decision["reason"]
    elif skipped:
        decision["skipped"] = skipped
    decision.setdefault("rc", 0)

    # hub last-mile observation (probe only — fixing a lag belongs to the
    # channel-packs stage (release_job.sh step 10 / publish_channel_packs.py),
    # not the mirror leg): marketplace entry version vs the delivered tag
    tag = decision.get("tag", "")
    hub_version, hub_probe = "", "unreadable"
    st_hub, mkt = gh(f"https://raw.githubusercontent.com/{REPO_HUB}/HEAD/marketplace.json")
    if st_hub == 200 and isinstance(mkt, dict):
        entry = next((e for e in (mkt.get("plugins") or mkt.get("entries") or [])
                      if isinstance(e, dict) and e.get("name") == "gcw"), None)
        if entry is not None:
            hub_version = str(entry.get("version", ""))
            hub_probe = ("match" if tag and hub_version == tag.lstrip("v")
                         else "lag" if hub_version else "missing")

    if decision["action"] == "create":
        if dry:
            decision["reason"] += " (dry: job not created)"
        else:
            st_create, resp = k8s_call(
                "POST", f"/apis/batch/v1/namespaces/{NS}/jobs",
                job_manifest(decision["tag"], decision.get("chain_prev", "")))
            if st_create in (201, 200):
                decision["job"] = "created"
            elif st_create == 409:
                # the name lock is held: distinguish ACTIVE (fine, a run is in
                # flight) from terminal-FAILED (delivery is stuck — red, human)
                st_j, job = k8s_call("GET",
                                     f"/apis/batch/v1/namespaces/{NS}/jobs/"
                                     f"gcw-mirror-{decision['tag']}")
                failed = bool((job.get("status") or {}).get("failed"))
                decision["job"] = ("already-exists (active)" if not failed
                                   else "blocked: the locked run for this tag FAILED")
                if failed:
                    decision["action"] = "blocked"
                    decision["rc"] = 1
                    decision["reason"] += " — last run failed; triage its pod, delete " \
                                          "the job to re-arm the lock (runbook)"
            else:
                decision["action"] = "create-failed"
                decision["rc"] = 1
                decision["job"] = f"create-failed HTTP {st_create}: " \
                                  f"{json.dumps(resp)[:200]}"

    decision["hub_entry_version"], decision["hub_probe"] = hub_version, hub_probe
    return _finalize(dry, decision, k8s_call)


def _finalize(dry: bool, decision: dict, k8s_call) -> dict:
    """Single terminal path: success-GC + status write. Never skipped (K6) — the
    pause record, the blind-token red and the create outcomes all land here."""
    # auto-GC of SUCCESSFUL mirror jobs (14-day horizon): failed peaks stay
    # until a human triages and releases the name lock (cascade F-4)
    if not dry:
        st_gc, jobs = k8s_call("GET", f"/apis/batch/v1/namespaces/{NS}/jobs"
                                      "?labelSelector=app%3Dgcw-mirror-sync")
        if st_gc == 200:
            import datetime as _dt
            horizon = _dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=14)
            for job in (jobs or {}).get("items", []):
                meta = job.get("metadata") or {}
                jstat = job.get("status") or {}
                name = meta.get("name", "")
                # success ONLY: a terminal FAILED job also carries completionTime,
                # so GC keys on status.succeeded — a red peak is never collected
                # and its lock stays until a human triages (S4-2)
                if not jstat.get("succeeded") or not name.startswith("gcw-mirror-"):
                    continue
                fin = jstat.get("completionTime", "")
                if not fin:
                    continue
                try:
                    done = _dt.datetime.strptime(fin, "%Y-%m-%dT%H:%M:%SZ").replace(
                        tzinfo=_dt.timezone.utc)
                except ValueError:
                    continue
                if done < horizon:
                    k8s_call("DELETE", f"/apis/batch/v1/namespaces/{NS}/jobs/{name}"
                                       "?propagationPolicy=Background")

    hub_version = str(decision.get("hub_entry_version", "") or "")
    hub_probe = str(decision.get("hub_probe", "") or "unreadable")
    if not dry:
        import datetime as _dt2
        status = {"attempted_tag": decision.get("tag", ""), "result": decision["action"],
                  "detail": decision["reason"][:480],
                  "error_tail": str(decision.get("job", ""))[:480],
                  "hub_entry_version": hub_version, "hub_probe": hub_probe,
                  "timestamp": _dt2.datetime.now(_dt2.timezone.utc).strftime(
                      "%Y-%m-%dT%H:%M:%SZ")}
        body = {"apiVersion": "v1", "kind": "ConfigMap",
                "metadata": {"name": "mirror-sync-status", "namespace": NS},
                "data": {k: str(v) for k, v in status.items()}}
        st_put, _ = k8s_call("PUT", f"/api/v1/namespaces/{NS}/configmaps/mirror-sync-status",
                             body)
        if st_put not in (200, 201):
            k8s_call("POST", f"/api/v1/namespaces/{NS}/configmaps", body)
    return decision


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry", action="store_true", help="decide and print; create no job, "
                                                       "write no status")
    ap.add_argument("--once", action="store_true", help="single tick (the default; the "
                                                        "CronJob schedule owns repetition)")
    ap.add_argument("--print-manifest", action="store_true",
                    help="render the gcw-mirror job pod-spec (the operator runner pipes "
                         "THIS into kubectl — one executable source, no drift, cascade F-6)")
    ap.add_argument("--tag", default="", help="with --print-manifest: vX.Y.Z")
    ap.add_argument("--chain-prev", default="", help="with --print-manifest: previous public tag "
                                                     "(empty = explicit --no-chain cut)")
    a = ap.parse_args(argv)
    if a.print_manifest:
        if not a.tag:
            print("mirror_reconcile: --print-manifest needs --tag", file=sys.stderr)
            return 2
        print(yaml_free_manifest(job_manifest(a.tag, a.chain_prev)))
        return 0
    decision = tick(dry=a.dry)
    print(json.dumps(decision, indent=1))
    return int(decision.get("rc", 0))


def yaml_free_manifest(manifest: dict) -> str:
    """Emit YAML without a third-party dependency: the pod spec is JSON, and
    JSON is valid YAML — kubectl accepts it verbatim (stdlib only)."""
    return json.dumps(manifest)


if __name__ == "__main__":
    raise SystemExit(main())

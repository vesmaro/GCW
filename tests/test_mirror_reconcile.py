"""CR-090 mirror leg tests (archcom 2026-12-29): the poller decision core, the
job manifest hygiene, and the orchestrator/probe guards. Everything runs
against fake git fixtures and injected transports — no cluster, no network,
and never a push to the real mirror."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


rc = _load("scripts/ci/mirror_reconcile.py", "mirror_reconcile")
mr = _load("scripts/release/mirror_release.py", "mirror_release")


# ── poller: decide ────────────────────────────────────────────────────────────

REL = {"tag_name": "v0.59.0", "author": {"login": "Korrnals"}}


def test_decide_pause_wins_over_everything():
    d = rc.decide(REL, {"Korrnals"}, False, None, "", paused=True)
    assert d["action"] == "pause"


def test_decide_noop_when_delivered():
    d = rc.decide(REL, {"Korrnals"}, True, {"draft": False}, "v0.59.0", paused=False)
    assert d["action"] == "noop"


def test_decide_create_on_missing_public_side():
    d = rc.decide(REL, {"Korrnals"}, False, None, "v0.58.1", paused=False)
    assert d["action"] == "create"
    assert d["tag"] == "v0.59.0"
    assert d["chain_prev"] == "v0.58.1"


def test_decide_create_chainless_at_the_first_public_release():
    d = rc.decide(REL, {"Korrnals"}, True, {"draft": True}, "", paused=False)
    assert d["action"] == "create"
    assert d["chain_prev"] == ""  # explicit nulls (K8), never a silent fallback


def test_decide_retro_is_reported_not_fixed():
    d = rc.decide({"tag_name": "v0.57.0", "author": {"login": "Korrnals"}},
                  {"Korrnals"}, False, None, "v0.58.0", paused=False)
    assert d["action"] == "retro"  # K10 baseline: below the mirror tip


def test_decide_refuses_unowned_release():
    d = rc.decide({"tag_name": "v0.59.0", "author": {"login": "someone-else"}},
                  {"Korrnals"}, False, None, "", paused=False)
    assert d["action"] == "noop" and "not allowlisted" in d["reason"]  # K2


def test_decide_honest_red_on_unreadable_latest():
    d = rc.decide(None, {"Korrnals"}, False, None, "", paused=False)
    assert d["action"] == "noop" and "unreadable" in d["reason"]


# ── poller: job manifest hygiene ──────────────────────────────────────────────

def test_job_manifest_name_lock_and_secret_isolation():
    m = rc.job_manifest("v0.59.0", "v0.58.1")
    assert m["metadata"]["name"] == "gcw-mirror-v0.59.0"  # the executor-wide lock (K3)
    pod = m["spec"]["template"]["spec"]
    assert pod["automountServiceAccountToken"] is False
    assert pod["shareProcessNamespace"] is False
    init, main = pod["initContainers"][0], pod["containers"][0]
    assert init["securityContext"]["privileged"] is True   # gate (c) child-kill (K4)
    assert main["securityContext"]["privileged"] is False
    init_mounts = {v["name"] for v in init["volumeMounts"]}
    main_mounts = {v["name"] for v in main["volumeMounts"]}
    assert init_mounts == {"work", "read-token"}           # K5 per-container secrets
    # hub last mile joins the publish container only (L1 scope 2026-12-29)
    assert main_mounts == {"work", "write-token", "hub-token"}
    assert "--chain-previous-tag v0.58.1" in init["command"][2]
    m2 = rc.job_manifest("v0.59.0", "")
    assert "--no-chain" in m2["spec"]["template"]["spec"]["initContainers"][0]["command"][2]


# ── git identity in the pods (bug cc5e010e regression) ────────────────────────

# The CR-032 mirror bot, byte-identical to every snapshot commit so far.
SNAPSHOT_IDENTITY = {"GIT_AUTHOR_NAME": "Korrnals",
                     "GIT_AUTHOR_EMAIL": "Korrnals@users.noreply.github.com",
                     "GIT_COMMITTER_NAME": "Korrnals",
                     "GIT_COMMITTER_EMAIL": "Korrnals@users.noreply.github.com"}


def _env_of(container: dict) -> dict[str, str]:
    return {e["name"]: e["value"] for e in container.get("env", [])}


def test_job_manifest_carries_git_identity():
    """cc5e010e: the cluster pods have no git config anywhere — the snapshot
    creation died in the build container with `git commit-tree` exit 128
    ("unable to auto-detect email address"). Both containers of the delivery
    pod carry the four identity vars with the CR-032 bot values (one semantics
    with the plan-pod test below); credential vars stay out of the env."""
    m = rc.job_manifest("v0.59.0", "v0.58.1")
    pod = m["spec"]["template"]["spec"]
    for container in (*pod["initContainers"], *pod["containers"]):
        env = _env_of(container)
        assert {key: env.get(key) for key in SNAPSHOT_IDENTITY} == SNAPSHOT_IDENTITY, \
            container["name"]
        assert not {"GCW_RELEASE_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"} & set(env)


def test_print_manifest_cli_carries_git_identity(capsys):
    """The --print-manifest path is what the operator runner pipes into kubectl
    (one executable source, cascade F-6) — the rendered document itself must
    carry the identity, not only the in-memory dict."""
    assert rc.main(["--print-manifest", "--tag", "v0.59.0", "--chain-prev", "v0.58.1"]) == 0
    m = json.loads(capsys.readouterr().out)
    pod = m["spec"]["template"]["spec"]
    for container in (*pod["initContainers"], *pod["containers"]):
        env = _env_of(container)
        assert {key: env.get(key) for key in SNAPSHOT_IDENTITY} == SNAPSHOT_IDENTITY


def test_plan_pod_spec_carries_git_identity():
    """The second entrance (the pre-cut plan-pod, rendered inline by
    run_mirror_cluster.sh) — the failed job of the triage (gcw-mirror-plan-*)
    ran THIS spec. The heredoc must carry the same four vars with the same
    values: both entrances, one semantics."""
    import re as _re
    text = (ROOT / "scripts" / "ci" / "run_mirror_cluster.sh").read_text(encoding="utf-8")
    heredoc = text.split("<<PLAN", 1)[1].split("\nPLAN\n", 1)[0]
    env = dict(_re.findall(r'- name: (\S+)\n\s+value: "([^"]*)"', heredoc))
    assert {key: env.get(key) for key in SNAPSHOT_IDENTITY} == SNAPSHOT_IDENTITY


def test_semver_ordering():
    assert rc.semver("v0.58.1") > rc.semver("v0.58.0")
    assert rc.semver("v0.59.0") > rc.semver("v0.58.9")
    assert rc.semver("v1.0.0") > rc.semver("v0.99.99")


# ── orchestrator guards ───────────────────────────────────────────────────────

def gitc(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", f"init.defaultBranch=main", *args],
                          cwd=str(repo), capture_output=True, text=True, check=True).stdout


def test_release_body_section_extract_and_guard(tmp_path, monkeypatch):
    repo = tmp_path / "r"
    repo.mkdir()
    gitc(repo, "init", "-q", ".")
    (repo / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [0.9.0] - 2026-01-01\n\n- old\n\n"
        "## [0.10.0] - 2026-01-02\n\n- feature one\n- feature two\n\n## [Unreleased]\n",
        encoding="utf-8")
    gitc(repo, "add", ".")
    gitc(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "c")
    head = gitc(repo, "rev-parse", "HEAD").strip()
    monkeypatch.setattr(mr, "REPO_ROOT", repo)
    body = mr.release_body_from(head, "v0.10.0", "abcd" * 10)
    assert "feature one" in body and "feature two" in body
    assert "old" not in body and "source-commit" in body
    try:
        mr.release_body_from(head, "v9.9.9", "x" * 40)
        raise AssertionError("expected Refused for a missing CHANGELOG section")
    except mr.Refused as exc:
        assert "no section" in str(exc)


def test_snapshot_tag_state_mismatch_is_refused(tmp_path, monkeypatch):
    repo = tmp_path / "r2"
    repo.mkdir()
    gitc(repo, "init", "-q", ".")
    (repo / "f").write_text("x\n")
    gitc(repo, "add", ".")
    gitc(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "c")
    commit = gitc(repo, "rev-parse", "HEAD").strip()
    tag_body = (f"object {commit}\ntype commit\ntag v1.0.0\ntagger t <t@t> 1760000000 +0000\n\n"
                f"public: release v1.0.0\n\nsource-commit: {'e' * 40}\n")
    tag_oid = subprocess.run(["git", "mktag"], cwd=str(repo), input=tag_body.encode(),
                             capture_output=True, check=True).stdout.decode().strip()
    gitc(repo, "update-ref", f"refs/public-tags/v1.0.0", tag_oid)
    monkeypatch.setattr(mr, "REPO_ROOT", repo)
    state = mr.snapshot_tag_state("v1.0.0")
    assert state["source_commit"] == "e" * 40  # truth is the trailer, not the oid
    assert state["snapshot"] == commit


def test_cli_refusals_are_polite_and_typed(tmp_path, monkeypatch, capsys):
    repo = tmp_path / "r3"
    repo.mkdir()
    gitc(repo, "init", "-q", ".")
    (repo / "f").write_text("x\n")
    gitc(repo, "add", ".")
    gitc(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "c")
    monkeypatch.setattr(mr, "REPO_ROOT", repo)
    # no private tag → refusal (2), not a crash
    assert mr.main(["--tag", "v9.9.9"]) == 2
    # malformed tag → usage (2)
    assert mr.main(["--tag", "9.9.9"]) == 2
    # chain contradiction → usage (2)
    assert mr.main(["--tag", "v1.0.0", "--chain-previous-tag", "v0.9.0", "--no-chain"]) == 2
    out = capsys.readouterr()
    assert "Traceback" not in out.err


# ── probe: mirror legs (CR-090 / K7; 342c1530 regression) ─────────────────────

pv = _load("scripts/release/post_tag_verdicts.py", "post_tag_verdicts")


def test_verdict_bytes_reads_the_artifacts_key_not_top_level(tmp_path):
    """Board card 342c1530: the schema carries the digest at
    artifacts.zip_sha256 — the old top-level read died with a KeyError."""
    import hashlib
    import json as _json
    zip_bytes = b"release-bytes"
    digest = hashlib.sha256(zip_bytes).hexdigest()
    (tmp_path / "v1.2.3.zip").write_bytes(zip_bytes)
    good = {"schema": "gcw.digest-manifest/1", "artifacts": {"zip": "v1.2.3.zip",
                                                             "zip_sha256": digest}}
    (tmp_path / "v1.2.3.digest-manifest.json").write_text(_json.dumps(good))
    pv.verdict_bytes(str(tmp_path), "v1.2.3")  # must not raise
    legacy = {"schema": "gcw.digest-manifest/1", "zip_sha256": digest, "artifacts": {}}
    (tmp_path / "v1.2.3.digest-manifest.json").write_text(_json.dumps(legacy))
    try:
        pv.verdict_bytes(str(tmp_path), "v1.2.3")
        raise AssertionError("expected SystemExit on the legacy top-level key")
    except SystemExit as exc:
        assert exc.code == 1


def test_verdict_mirror_tag_fixture(tmp_path):
    """The mirror tag must label a snapshot naming the release commit AND whose
    public-tree trailer equals the snapshot tree (K7 full formula); a tag
    naming another commit FAILS (never-moved tags make that the only honest
    outcome — CR-078), and a missing tag FAILS."""
    repo = tmp_path / "mirror-fixture"
    repo.mkdir()
    subprocess.run(["git", "-c", "init.defaultBranch=main", "init", "-q", "."], cwd=repo, check=True)
    (repo / "a").write_text("x\n")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "s"],
                   cwd=repo, check=True)
    run = lambda *a: subprocess.run(["git", *a], cwd=str(repo), capture_output=True,
                                    text=True, check=True).stdout.strip()
    tree = run("rev-parse", "HEAD^{tree}")
    # the snapshot commit as public_mirror writes it: message carries public-tree
    snapshot = run("-c", "user.email=t@t", "-c", "user.name=t",
                   "commit-tree", tree, "-p", "HEAD", "-m",
                   f"public: snapshot v2.0.0\n\npublic-tree: {tree}\n")
    subprocess.run(["git", "update-ref", "refs/heads/main", snapshot], cwd=repo, check=True)
    release = "b" * 40
    body = (f"object {snapshot}\ntype commit\ntag v2.0.0\ntagger t <t@t> 1760000000 +0000\n\n"
            f"public: release v2.0.0\n\nsource-commit: {release}\n")
    tag_oid = subprocess.run(["git", "mktag"], cwd=repo, input=body.encode(),
                             capture_output=True, check=True).stdout.decode().strip()
    # a bare remote (the mirror leg wants refs/heads/main too)
    bare = tmp_path / "bare.git"
    subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    subprocess.run(["git", "push", "-q", str(bare), f"HEAD:refs/heads/main"], cwd=repo, check=True)
    subprocess.run(["git", "push", "-q", str(bare), f"{tag_oid}:refs/tags/v2.0.0"], cwd=repo,
                   check=True)
    pv.verdict_mirror_tag(str(bare), "v2.0.0", release, cwd=str(repo))  # PASS
    try:
        pv.verdict_mirror_tag(str(bare), "v2.0.0", "c" * 40, cwd=str(repo))
        raise AssertionError("expected SystemExit for a tag naming another commit")
    except SystemExit as exc:
        assert exc.code == 1
    try:
        pv.verdict_mirror_tag(str(bare), "v9.9.9", release, cwd=str(repo))
        raise AssertionError("expected SystemExit for a missing tag")
    except SystemExit as exc:
        assert exc.code == 1
    # K7: a snapshot whose public-tree trailer lies must not pass the leg
    bad = subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t",
                          "commit-tree", tree, "-p", snapshot, "-m",
                          f"public: bad\n\npublic-tree: {'0' * 40}\n"],
                         cwd=str(repo), capture_output=True, text=True, check=True).stdout.strip()
    bad_tag_body = (f"object {bad}\ntype commit\ntag v3.0.0\ntagger t <t@t> 1760000000 +0000\n\n"
                    f"public: release v3.0.0\n\nsource-commit: {release}\n")
    bad_oid = subprocess.run(["git", "mktag"], cwd=str(repo), input=bad_tag_body.encode(),
                             capture_output=True, check=True).stdout.decode().strip()
    subprocess.run(["git", "push", "-q", str(bare), f"{bad_oid}:refs/tags/v3.0.0"], cwd=repo,
                   check=True)
    try:
        pv.verdict_mirror_tag(str(bare), "v3.0.0", release, cwd=str(repo))
        raise AssertionError("expected SystemExit on a public-tree trailer mismatch")
    except SystemExit as exc:
        assert exc.code == 1


def test_verdict_mirror_leg_never_stores_tags_in_the_probe_repo(tmp_path):
    """Forensic v3.0.0 (2026-12-29): a plain `git fetch` follows the remote's
    tags pointing at downloaded objects and STORES them under refs/tags/* of
    the repository it runs in — an explicit cwd never prevented that (the
    stray v2.0.0 survived its cwd fix exactly this way, then v3.0.0 reappeared
    post-deletion). Worktrees share one refs store, so such a write leaks into
    every checkout on the machine. The mirror legs fetch --no-tags: after a
    PASS verdict the probe repository must hold ZERO refs."""
    probe = tmp_path / "probe-repo"
    probe.mkdir()
    gitc(probe, "init", "-q", ".")
    src = tmp_path / "src"
    src.mkdir()
    gitc(src, "init", "-q", ".")
    (src / "a").write_text("x\n")
    gitc(src, "add", ".")
    gitc(src, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "s")
    tree = gitc(src, "rev-parse", "HEAD^{tree}").strip()
    snap = gitc(src, "-c", "user.email=t@t", "-c", "user.name=t", "commit-tree", tree,
                "-p", "HEAD", "-m", f"public: snapshot v7.7.7\n\npublic-tree: {tree}\n").strip()
    gitc(src, "update-ref", "refs/heads/main", snap)
    release = "b" * 40
    body = (f"object {snap}\ntype commit\ntag v7.7.7\ntagger t <t@t> 1760000000 +0000\n\n"
            f"public: release v7.7.7\n\nsource-commit: {release}\n")
    tag_oid = subprocess.run(["git", "mktag"], cwd=str(src), input=body.encode(),
                             capture_output=True, check=True).stdout.decode().strip()
    bare = tmp_path / "bare-follow.git"
    subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    gitc(src, "push", "-q", str(bare), "HEAD:refs/heads/main")
    gitc(src, "push", "-q", str(bare), f"{tag_oid}:refs/tags/v7.7.7")
    pv.verdict_mirror_tag(str(bare), "v7.7.7", release, cwd=str(probe))  # PASS
    refs = gitc(probe, "for-each-ref", "--format=%(refname)").split()
    assert refs == [], f"the probe repo gained refs from the mirror fetch: {refs}"


# ── hub last mile (L1 scope 2026-12-29) ───────────────────────────────────────


class FakeResp:
    def __init__(self, payload, status=200):
        self._payload, self.status = payload, status

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_notify_hub_skip_is_a_printed_bypass_not_silence(capsys):
    mr.notify_hub("vesmaro/agent-plugins", "v9.9.9", "c" * 40, 1, skip=True)
    out = capsys.readouterr().out
    assert "BYPASSED" in out and "PROTOCOL LINE" in out


def test_hub_train_verdict_matrix(monkeypatch):
    def fake_marketplace(entries):
        # hub_entry_version is the seam; patch it directly (transport is its own)
        class E:
            pass
        ver = next((e.get("version") for e in entries if e.get("name") == "gcw"), "")
        monkeypatch.setattr(mr, "hub_entry_version",
                            lambda repo: "" if ver is None else str(ver))

    fake_marketplace([{"name": "gcw", "version": "0.59.0"}])
    mr.hub_train_check("vesmaro/agent-plugins", "v0.59.0", settle_s=0)  # PASS, no raise
    fake_marketplace([{"name": "gcw", "version": "0.58.1"}])
    try:
        mr.hub_train_check("vesmaro/agent-plugins", "v0.59.0", settle_s=0)
        raise AssertionError("expected Failed on stale train entry")
    except mr.Failed as exc:
        assert "step 10" in str(exc)  # names the train leg that must run
    fake_marketplace([{"name": "other", "version": "1.0"}])
    try:
        mr.hub_train_check("vesmaro/agent-plugins", "v0.59.0", settle_s=0)
        raise AssertionError("expected Failed on missing entry")
    except mr.Failed as exc:
        assert "enrollment" in str(exc)


def test_ensure_release_published_resumes_not_refuses(monkeypatch):
    import json as _json

    class R:
        def __init__(self):
            self.headers = {}

    monkeypatch.setattr(mr.ra, "api_headers", lambda token, **k: {})
    monkeypatch.setattr(mr.ra, "api_base", lambda: "https://api.github.com")
    monkeypatch.setattr(mr.ra, "github_token", lambda: "tok")
    monkeypatch.setattr(
        mr.ra, "github_get",
        lambda url, headers: (200, _json.dumps(
            {"id": 5, "draft": False, "tag_name": "v1.0.0"}).encode(), ""))
    release = mr.ensure_release_draft("vesmaro/GCW", "v1.0.0", "body")
    assert release["already_published"] is True and release["id"] == 5


def test_notify_hub_posts_dispatch(monkeypatch):
    seen = {}

    class Resp(FakeResp):
        pass

    def fake_request(url, *, method, body, headers, timeout=60):
        seen["method"] = method
        seen["url"] = url
        seen["auth"] = headers.get("Authorization")
        import json as _json
        seen["payload"] = _json.loads(body)
        return 204, b""

    monkeypatch.setattr(mr.ra, "github_request", fake_request)
    monkeypatch.setattr(mr.ra, "api_base", lambda: "https://api.github.com")
    monkeypatch.setattr(mr.ra, "api_headers", lambda tok, **kw: {"Authorization": f"Bearer {tok}"})
    monkeypatch.setenv("GCW_HUB_TOKEN", "hubtok")
    mr.notify_hub("vesmaro/agent-plugins", "v0.59.0", "a" * 40, 7, skip=False)
    assert seen["method"] == "POST"
    assert seen["url"].endswith("/repos/vesmaro/agent-plugins/dispatches")
    assert seen["auth"] == "Bearer hubtok"  # header only, never the URL (CR-007)
    assert seen["payload"]["event_type"] == "gcw-release-delivered"
    assert seen["payload"]["client_payload"]["tag"] == "v0.59.0"


# ── cascade wave-1 fixes: wiring, guards, honest outcomes ─────────────────────


def test_publish_wiring_orders_verdicts_and_flip(tmp_path, monkeypatch):
    """Cascade P0-1/F-1 as a live regression: the probe must receive the mirror
    args, pre-flip shape runs BEFORE flip, close-proof mirror+hub legs AFTER."""
    import argparse
    calls = {"run": [], "flip": 0, "notify": 0, "train": 0}

    def fake_run(cmd, check=True):
        calls["run"].append([str(x) for x in cmd])
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(mr, "run", fake_run)
    monkeypatch.setattr(mr, "git", lambda *a, check=True: (
        "public\n" if a[:1] == ("remote",) else f"{'f' * 40}\trefs/tags/v9.9.9\n"))
    monkeypatch.setattr(mr, "snapshot_tag_state",
                        lambda tag: {"snapshot": "s" * 40, "source_commit": "r" * 40})
    monkeypatch.setattr(mr, "release_body_from", lambda *a: "body")
    monkeypatch.setattr(mr, "ensure_release_draft",
                        lambda *a: {"id": 1, "draft": True, "already_published": False})
    monkeypatch.setattr(mr, "flip_release", lambda *a: calls.__setitem__("flip", calls["flip"] + 1))
    monkeypatch.setattr(mr, "notify_hub", lambda *a, **k: calls.__setitem__("notify", calls["notify"] + 1))
    monkeypatch.setattr(mr, "hub_train_check", lambda *a: calls.__setitem__("train", calls["train"] + 1))
    a = argparse.Namespace(tag="v9.9.9", repo_public="vesmaro/GCW", repo_private="Korrnals/GCW",
                           private_remote="origin", hub_repo="vesmaro/agent-plugins",
                           skip_hub=True, dry_run=False, rerun=False,
                           assets_dir=str(tmp_path), work_dir=str(tmp_path), state="",
                           chain_previous_tag="", no_chain=True, mode="publish", ref="")
    state = {"snapshot": "s" * 40, "source_commit": "r" * 40, "assets_dir": str(tmp_path),
             "gate_selftest": "simulacrum-single-branch(test)"}
    mr.do_publish(a, "r" * 40, state)

    verdict_cmds = [c for c in calls["run"] if any("post_tag_verdicts" in x for x in c)]
    assert len(verdict_cmds) == 2, verdict_cmds
    for c in verdict_cmds:
        assert "--mirror-remote" in c and "--mirror-repo" in c  # the F-1 regression
    assert "--pre-flip" in verdict_cmds[0] and "--pre-flip" not in verdict_cmds[1]
    assert calls["flip"] == 1 and calls["notify"] == 1 and calls["train"] == 1


def test_publish_refuses_without_local_tag(tmp_path, monkeypatch):
    """GitHub auto-invents a lightweight tag on POST /releases when the tag is
    absent (Quality F-5) — publish must refuse before any write."""
    import argparse
    monkeypatch.setattr(mr, "git", lambda *a, check=True: "public\n")
    monkeypatch.setattr(mr, "snapshot_tag_state", lambda tag: None)
    pushed = []
    monkeypatch.setattr(mr, "run", lambda cmd, check=True: pushed.append(cmd))
    a = argparse.Namespace(tag="v9.9.9", repo_public="vesmaro/GCW", assets_dir=str(tmp_path),
                           dry_run=False, rerun=False, skip_hub=False, hub_repo="vesmaro/agent-plugins")
    try:
        mr.do_publish(a, "r" * 40, {"snapshot": "s" * 40, "assets_dir": str(tmp_path),
                                    "source_commit": "r" * 40,
                                    "gate_selftest": "simulacrum-single-branch"})
        raise AssertionError("expected Refused before push")
    except mr.Refused as exc:
        assert "refs/public-tags" in str(exc)
    assert pushed == []


def test_tick_create_failure_and_blocked_lock(tmp_path, monkeypatch):
    """Security P2-1 / Quality F-4: creation failure and a terminal-FAILED lock
    are RED ticks (rc 1, named outcome) — never a healthy-looking noop."""

    releases_private = [{"tag_name": "v0.9.0", "draft": False, "prerelease": False,
                         "author": {"login": "Korrnals"}}]

    def gh(url, token=""):
        if "/releases?per_page=100" in url and "Korrnals" in url:
            return 200, releases_private
        if "contents/" in url:
            return 200, {"content": 'S29ycm5hbHMK'}  # b64 "Korrnals"
        if "vesmaro/GCW/git/ref/tags" in url:
            return 404, None
        if "vesmaro/GCW/releases" in url:
            return 200, []
        return 200, None

    def k8s_create_fail(method, path, body=None):
        if method == "POST" and "/jobs" in path:
            return 403, {"reason": "forbidden"}
        if "mirror-sync-pause" in path:
            return 404, {}
        return 200, {}

    d = rc.tick(dry=True, gh=gh, k8s_call=k8s_create_fail,
                read_token_path=str(tmp_path / "notoken"))
    # dry decides create but never POSTs; the outcome stays green-exit
    assert d["action"] == "create" and "dry" in d["reason"] and d["rc"] == 0
    # non-dry with a fake that fails creation:
    calls = []

    def k8s_create_403(method, path, body=None):
        calls.append((method, path))
        if "jobs" in path:
            return 403, {"reason": "forbidden"}
        if "configmaps" in path:
            return 404, {}
        return 200, {}
    d2 = rc.tick(dry=False, gh=gh, k8s_call=k8s_create_403,
                 read_token_path=str(tmp_path / "notoken"))
    assert d2["action"] == "create-failed" and d2["rc"] == 1

    # 409 + the locked job TERMINALLY FAILED = blocked red tick (F-4):
    def k8s_locked_fail(method, path, body=None):
        if method == "POST" and "/jobs" in path:
            return 409, {}
        if method == "GET" and path.endswith("/jobs/gcw-mirror-v0.9.0"):
            return 200, {"status": {"failed": 2}}
        if "mirror-sync-pause" in path:
            return 404, {}
        return 200, {}
    d3 = rc.tick(dry=False, gh=gh, k8s_call=k8s_locked_fail,
                 read_token_path=str(tmp_path / "notoken"))
    assert d3["action"] == "blocked" and d3["rc"] == 1


def test_tick_intermediate_release_smallest_first():
    """Design P2-2: undelivered releases are queued ascending — an intermediate
    version can never be skipped by the poller."""
    releases = [{"tag_name": "v0.60.0", "draft": False, "prerelease": False,
                 "author": {"login": "Korrnals"}},
                {"tag_name": "v0.59.0", "draft": False, "prerelease": False,
                 "author": {"login": "Korrnals"}}]

    def gh(url, token=""):
        if "Korrnals" in url and "/releases?per_page=100" in url:
            return 200, releases
        if "contents/" in url:
            return 200, {"content": 'S29ycm5hbHMK'}
        if "git/ref/tags" in url or "releases/tags" in url:
            return 404, None
        if "vesmaro/GCW/releases?per_page=100" in url:
            return 200, []
        return 200, None

    def k8s_none(method, path, body=None):
        return (404, {}) if "pause" in path else (200, {})

    d = rc.tick(dry=True, gh=gh, k8s_call=k8s_none, read_token_path="/nonexistent")
    assert d["action"] == "create" and d["tag"] == "v0.59.0"  # oldest gap first


def test_poller_rejects_non_release_tag_in_manifest():
    try:
        rc.job_manifest("v1; rm -rf /", "")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass
    try:
        rc.job_manifest("v1.0.0", "evil`x`")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass


def test_publish_tail_runs_contour_on_resume(tmp_path, monkeypatch):
    """Cascade wave-2 F-16/H-P1-1: the digest contour is write-free and must run
    on the RESUME path too — a published object with wrong bytes never closes."""
    import argparse
    calls = []

    def fake_run(cmd, check=True):
        calls.append([str(x) for x in cmd])
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(mr, "run", fake_run)
    monkeypatch.setattr(mr, "git", lambda *a, check=True: "public\n" if a[:1] == ("remote",)
                        else "f" * 40 + "\trefs/tags/v9.9.9\n")
    monkeypatch.setattr(mr, "snapshot_tag_state",
                        lambda tag: {"snapshot": "s" * 40, "source_commit": "r" * 40})
    monkeypatch.setattr(mr, "release_body_from", lambda *a: "body")
    monkeypatch.setattr(mr, "ensure_release_draft",
                        lambda *a: {"id": 1, "draft": False, "already_published": True})
    flips = []
    monkeypatch.setattr(mr, "flip_release", lambda *a: flips.append(a))
    monkeypatch.setattr(mr, "notify_hub", lambda *a, **k: None)
    monkeypatch.setattr(mr, "hub_train_check", lambda *a: None)
    a = argparse.Namespace(tag="v9.9.9", repo_public="vesmaro/GCW", repo_private="Korrnals/GCW",
                           private_remote="origin", hub_repo="vesmaro/agent-plugins",
                           skip_hub=True, dry_run=False, rerun=False,
                           assets_dir=str(tmp_path), work_dir=str(tmp_path), state="",
                           chain_previous_tag="", no_chain=True, mode="publish", ref="")
    mr.do_publish(a, "r" * 40, {"snapshot": "s" * 40, "source_commit": "r" * 40,
                                "assets_dir": str(tmp_path),
                                "gate_selftest": "simulacrum-single-branch"})
    contour = [c for c in calls if "--verify-only" in c]
    attach = [c for c in calls if c[1].endswith("attach_release_assets.py") and "--verify-only" not in c]
    assert contour, "resume must still verify the attached bytes"
    assert attach == [], "resume must not re-attach without --rerun"
    assert flips == [], "resume must not re-flip"
    verdicts = [c for c in calls if "post_tag_verdicts" in c[1]]
    assert len(verdicts) == 1 and "--pre-flip" not in verdicts[0]


def test_hub_train_settle_window(monkeypatch):
    """Design P2-new: bounded settle, then named --mode verify exit."""
    seen = iter(["0.58.1", "0.59.0"])
    monkeypatch.setattr(mr, "hub_entry_version", lambda repo: next(seen))
    import types
    monkeypatch.setattr(mr, "_time", types.SimpleNamespace(
        monotonic=lambda: 0, sleep=lambda _s: None))
    # first read lagging, second matching, deadline never reached because we stub
    # monotonic constant 0 — loop until match
    mr.hub_train_check("vesmaro/agent-plugins", "v0.59.0", settle_s=180, poll_s=0)
    monkeypatch.setattr(mr, "hub_entry_version", lambda repo: "0.58.1")
    try:
        # deadline stubbed at 0 → window expired immediately → named red
        mr.hub_train_check("vesmaro/agent-plugins", "v0.59.0", settle_s=0, poll_s=0)
        raise AssertionError("expected Failed on stale entry after settle window")
    except mr.Failed as exc:
        assert "--mode verify" in str(exc)


# ── live integration: real git push leg + fake REST, full publish ordering ────


def test_publish_end_to_end_git_and_fake_rest(tmp_path, monkeypatch):
    """The seam two cascade waves found dead (orchestrator→public_mirror push→
    probe→REST order), now executed FOR REAL against a local bare mirror and a
    local fake GitHub: build refs → publish → assert the bare carries branch+
    annotated tag and the API saw POST draft → PATCH published → dispatch."""
    import argparse
    import http.server
    import threading

    root = tmp_path / "priv"
    root.mkdir()
    g = lambda *a: subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a],
                                  cwd=str(root), capture_output=True, text=True, check=True)
    g("-c", "init.defaultBranch=main", "init", "-q", ".")
    (root / "CHANGELOG.md").write_text("# Changelog\n\n## [1.0.0] - 2026-01-01\n\n- shipped\n",
                                       encoding="utf-8")
    g("add", ".")
    g("commit", "-qm", "c")
    tree = g("rev-parse", "HEAD^{tree}").stdout.strip()
    src = g("rev-parse", "HEAD").stdout.strip()
    snap = g("commit-tree", tree, "-m",
             f"public: snapshot v1.0.0 from {src}\n\npublic-tree: {tree}\n").stdout.strip()
    g("update-ref", "refs/heads/public/main", snap)
    body = (f"object {snap}\ntype commit\ntag v1.0.0\ntagger t <t@t> 1760000000 +0000\n\n"
            f"public: release v1.0.0\n\nsource-commit: {src}\n")
    tag_oid = subprocess.run(["git", "mktag"], cwd=str(root), input=body.encode(),
                             capture_output=True, check=True).stdout.decode().strip()
    g("update-ref", "refs/public-tags/v1.0.0", tag_oid)
    bare = tmp_path / "mirror.git"
    subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    g("remote", "add", "public", str(bare))

    # fake GitHub: records the API call sequence and serves a minimal release state
    seen = []
    state_box = {"exists": False, "draft": True}
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/repos/vesmaro/GCW/releases/tags/v1.0.0" and state_box["exists"]:
                self._send(200, {"id": 42, "draft": state_box["draft"], "tag_name": "v1.0.0",
                                 "assets": [{"name": n} for n in
                                            ("v1.0.0.zip", "v1.0.0.zip.sha256",
                                             "v1.0.0.digest-manifest.json")]})
            else:
                self._send(404, {})
        def _send(self, code, obj):
            raw = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            auth = self.headers.get("Authorization", "")
            assert auth == "Bearer apitok", "the Bearer must ride the header"
            assert "apitok" not in self.path, "never the URL"
            n = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(n) or b"{}")
            seen.append(("POST", self.path, payload))
            if self.path.endswith("/dispatches"):
                self._send(204, {})
            else:
                state_box["exists"], state_box["draft"] = True, True
                self._send(201, {"id": 42, "draft": True, "tag_name": payload["tag_name"],
                                 "assets": []})

        def do_PATCH(self):
            n = int(self.headers.get("Content-Length", 0))
            seen.append(("PATCH", self.path, json.loads(self.rfile.read(n) or b"{}")))
            state_box["draft"] = False
            self._send(200, {"id": 42, "draft": False, "tag_name": "v1.0.0", "assets": []})

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("GCW_RELEASE_API_BASE", f"http://127.0.0.1:{srv.server_address[1]}")
    monkeypatch.setenv("GCW_RELEASE_TOKEN", "apitok")

    # attach: stub script (the real one is its own gate, covered in producer suite)
    stub = tmp_path / "attach-stub.py"
    stub.write_text("import sys\nprint('attach-stub', *sys.argv[1:])\n", encoding="utf-8")
    monkeypatch.setattr(mr, "REPO_ROOT", root)
    monkeypatch.setattr(mr, "ATTACH", stub)
    # gate (a) body scan would demand the private allowlist context — the body here is
    # authored clean; stub the second belt to keep the test about the seam
    monkeypatch.setattr(mr, "release_body_from",
                        lambda snap, tag, source: "## 1.0.0 — shipped\n")
    monkeypatch.setattr(mr, "hub_entry_version", lambda repo: "1.0.0")

    a = argparse.Namespace(tag="v1.0.0", repo_public="vesmaro/GCW", repo_private="Korrnals/GCW",
                           private_remote="origin", hub_repo="vesmaro/agent-plugins",
                           skip_hub=False, dry_run=False, rerun=False, assets_dir=str(tmp_path),
                           work_dir=str(tmp_path), state="", chain_previous_tag="v0.9.9",
                           no_chain=False, mode="publish", ref="")
    state = {"snapshot": snap, "source_commit": src, "assets_dir": str(tmp_path),
             "gate_selftest": "simulacrum-single-branch(test)"}
    mr.do_publish(a, src, state)
    srv.shutdown()

    refs = subprocess.run(["git", "ls-remote", str(bare)], capture_output=True, text=True).stdout
    assert f"refs/heads/main" in refs and "refs/tags/v1.0.0" in refs
    tag_line = [ln for ln in refs.splitlines() if ln.endswith("refs/tags/v1.0.0")][0]
    assert tag_line.split("\t")[0] == tag_oid  # annotated object, never moved
    methods = [(m, p) for m, p, _ in seen]
    assert ("POST", "/repos/vesmaro/GCW/releases") in methods          # draft created
    assert ("PATCH", "/repos/vesmaro/GCW/releases/42") in methods      # flip published
    assert ("POST", "/repos/vesmaro/agent-plugins/dispatches") in methods  # hub notified
    # ordering: draft POST → flip PATCH → dispatch POST (hub hears only after
    # the object is actually published)
    idx_draft = seen.index(("POST", "/repos/vesmaro/GCW/releases",
                            seen[[x[0:2] for x in seen].index(
                                ("POST", "/repos/vesmaro/GCW/releases"))][2]))
    idx_flip = methods.index(("PATCH", "/repos/vesmaro/GCW/releases/42"))
    idx_dispatch = methods.index(("POST", "/repos/vesmaro/agent-plugins/dispatches"))
    assert idx_draft < idx_flip < idx_dispatch
    assert seen[idx_flip][2].get("draft") is False
    dispatch = [x for x in seen if x[1].endswith("/dispatches")][0]
    assert dispatch[2]["event_type"] == "gcw-release-delivered"
    assert dispatch[2]["client_payload"]["source_commit"] == src


def test_dispatch_refuses_without_clone_gated_build(tmp_path, monkeypatch):
    """GWS diagnosis via L1: no hub dispatch on a snapshot without the recorded
    clean-single-branch gate (c) run."""
    import argparse
    monkeypatch.setattr(mr, "git", lambda *a, check=True: (
        "public\n" if a[:1] == ("remote",) else "f" * 40 + "\trefs/tags/v9.9.9\n"))
    monkeypatch.setattr(mr, "snapshot_tag_state",
                        lambda tag: {"snapshot": "s" * 40, "source_commit": "r" * 40})
    monkeypatch.setattr(mr, "release_body_from", lambda *a: "body")
    monkeypatch.setattr(mr, "run", lambda cmd, check=True: subprocess.CompletedProcess(cmd, 0, "", ""))
    monkeypatch.setattr(mr, "ensure_release_draft",
                        lambda *a: {"id": 9, "draft": True, "already_published": False})
    monkeypatch.setattr(mr, "flip_release", lambda *a: None)
    trained = []
    monkeypatch.setattr(mr, "hub_train_check", lambda *a: trained.append(1))
    a = argparse.Namespace(tag="v9.9.9", repo_public="vesmaro/GCW", repo_private="Korrnals/GCW",
                           private_remote="origin", hub_repo="vesmaro/agent-plugins",
                           skip_hub=False, dry_run=False, rerun=False,
                           assets_dir=str(tmp_path), work_dir=str(tmp_path), state="",
                           chain_previous_tag="", no_chain=True, mode="publish", ref="")
    state = {"snapshot": "s" * 40, "source_commit": "r" * 40, "assets_dir": str(tmp_path)}
    writes = []
    real_run = mr.run
    monkeypatch.setattr(mr, "run",
                        lambda cmd, check=True: writes.append(list(cmd)) or subprocess.CompletedProcess(cmd, 0, "", ""))
    try:
        mr.do_publish(a, "r" * 40, state)
        raise AssertionError("expected Refused at dispatch without gate_selftest record")
    except mr.Refused as exc:
        assert "gate (c) selftest" in str(exc)
    assert trained == []      # the hub never heard from an ungated build
    assert writes == []       # fail-fast: not one write act attempted


def test_tick_public_predicates():
    """S3-1/S3-2 regression: public prereleases are NOT 'published public truth'
    (chain_prev and the retro baseline depend on it), and an empty private tail
    never crashes the hub probe."""
    import base64

    def gh(url, token=""):
        if "Korrnals" in url and "/releases?per_page" in url:
            return 200, []  # nothing pending
        if "contents/" in url:
            return 200, {"content": base64.b64encode(b"Korrnals\n").decode()}
        if "vesmaro/GCW/releases?per_page" in url:
            return 200, [{"tag_name": "v0.9.0", "draft": False, "prerelease": True},
                         {"tag_name": "v0.8.0", "draft": False, "prerelease": False},
                         {"tag_name": "v0.9.1", "draft": True, "prerelease": False}]
        if "marketplace.json" in url:
            return 200, {"plugins": [{"name": "gcw", "version": "0.8.0"}]}
        return 200, None

    def k8s(method, path, body=None):
        return (404, {}) if "pause" in path else (200, {})

    d = rc.tick(dry=True, gh=gh, k8s_call=k8s, read_token_path="/nonexistent")
    assert d["action"] == "noop" and d.get("rc", 0) == 0  # S3-2: no NameError
    # S3-1: v0.9.0 is a prerelease — only v0.8.0 may serve as chain/retro baseline;
    # with no pending private releases the tick must simply pass


def test_tick_paused_and_empty_never_raise(tmp_path, monkeypatch):
    """Design F-2: kill-switch tick and an empty pending tail must land in a
    written status, not an UnboundLocalError; hub fixture answers with a real
    dict so the probe path executes."""
    import base64

    def gh(url, token=""):
        if "contents/" in url:
            return 200, {"content": base64.b64encode(b"Korrnals\n").decode()}
        if "releases?per_page" in url and "Korrnals" in url:
            return 200, []
        if "marketplace.json" in url:
            return 200, {"plugins": [{"name": "gcw", "version": "0.8.0"}]}
        return 200, []

    recorded = {}

    def k8s(method, path, body=None):
        if "mirror-sync-pause" in path:
            return 200, {}          # PAUSED
        if path.endswith("/configmaps/mirror-sync-status") and method in ("PUT", "POST"):
            recorded["status"] = body
        return 200, {}

    d = rc.tick(dry=False, gh=gh, k8s_call=k8s, read_token_path=str(tmp_path / "no"))
    # the kill-switch path returns before any scan (minimal API while paused) and
    # still WRITES the status record (K6 visibility of the pause itself)
    assert d["action"] == "pause" and recorded["status"]["data"]["result"] == "pause"

    def gh2(url, token=""):
        return gh(url, token)
    d2 = rc.tick(dry=False, gh=gh2, k8s_call=lambda m, p, b=None: (404, {})
                 if "pause" in p else (200, {}), read_token_path=str(tmp_path / "no"))
    assert d2["action"] == "noop"


def _mixed_queue_gh(private_releases, public_tip="v0.58.2"):
    """A fake transport for a queue with a stale history tag below the mirror tip,
    the already-delivered tip tag, and a newer lagging tag — the exact live --dry
    shape from SRE card 0c62e269 (CR-090 automation blocker)."""
    import base64
    b64 = base64.b64encode(b"Korrnals\n").decode()

    def gh(url, token=""):
        if "Korrnals" in url and "/releases?per_page=100" in url:
            return 200, private_releases
        if "contents/" in url:
            return 200, {"content": b64}
        if "vesmaro/GCW/git/ref/tags" in url:
            return (200, {}) if url.endswith(public_tip) else (404, None)
        if "vesmaro/GCW/releases/tags" in url:
            if url.endswith(public_tip):
                return 200, {"tag_name": public_tip, "draft": False, "prerelease": False}
            return 404, None
        if "vesmaro/GCW/releases?per_page=100" in url:
            return 200, [{"tag_name": public_tip, "draft": False, "prerelease": False}]
        return 200, None
    return gh


def test_tick_mixed_queue_skips_retro_and_reaches_the_real_lag():
    """CR-090 blocker fix: a stale history tag below the mirror tip must be a
    named SKIP-and-continue, not a break — the poller has to reach and expose the
    genuine lag above the tip. Before the fix the oldest-first scan died on
    v0.7.0 (retro) and never got to v0.59.0."""
    releases = [{"tag_name": "v0.7.0", "draft": False, "prerelease": False,
                 "author": {"login": "Korrnals"}},      # stale history, below tip
                {"tag_name": "v0.58.2", "draft": False, "prerelease": False,
                 "author": {"login": "Korrnals"}},       # already published at the tip
                {"tag_name": "v0.59.0", "draft": False, "prerelease": False,
                 "author": {"login": "Korrnals"}}]       # the real lag
    gh = _mixed_queue_gh(releases)

    def k8s_none(method, path, body=None):
        return (404, {}) if "pause" in path else (200, {})

    d = rc.tick(dry=True, gh=gh, k8s_call=k8s_none, read_token_path="/nonexistent")

    assert d["action"] == "create" and d["tag"] == "v0.59.0", \
        "the scan must reach the newest pending release past the retro gap"
    # the retro tag is a named skip and the already-delivered tip tag too — both
    # recorded by name while the loop kept scanning upward:
    assert d["skipped_retro"] == ["v0.7.0"]
    assert d["skipped"] == ["v0.7.0", "v0.58.2"]
    assert "skipped retro: v0.7.0 below mirror tip (v0.58.2)" in d["reason"]
    # the digest chain continues from the real mirror tip, never from a skipped
    # retro tag (K10/K8):
    assert d["chain_prev"] == "v0.58.2"
    assert d["rc"] == 0


def test_tick_purely_retro_queue_spawns_no_job(tmp_path):
    """Regression: a queue whose only entry is below the mirror tip is a documented
    skip — no job, green tick, but the skip stays named in the status. The old
    break-on-retro reported action 'retro'; now it is a noop carrying the skip."""
    releases = [{"tag_name": "v0.7.0", "draft": False, "prerelease": False,
                 "author": {"login": "Korrnals"}}]
    gh = _mixed_queue_gh(releases)
    posts = []

    def k8s(method, path, body=None):
        if method == "POST" and "/jobs" in path:
            posts.append(path)
        return (404, {}) if "pause" in path else (200, {})

    d = rc.tick(dry=False, gh=gh, k8s_call=k8s, read_token_path=str(tmp_path / "no"))
    assert d["action"] == "noop" and d["tag"] == "" and d["rc"] == 0
    assert posts == [], "a documented retro skip must never spawn a delivery job"
    assert d["skipped_retro"] == ["v0.7.0"]
    assert "skipped retro: v0.7.0 below mirror tip (v0.58.2)" in d["reason"]


def test_tick_empty_queue_no_job_and_zero_pending(tmp_path):
    """Regression (no false trigger): an empty published tail yields a green noop
    with an empty pending list and no job."""
    gh = _mixed_queue_gh([])
    posts = []

    def k8s(method, path, body=None):
        if method == "POST" and "/jobs" in path:
            posts.append(path)
        return (404, {}) if "pause" in path else (200, {})

    d = rc.tick(dry=False, gh=gh, k8s_call=k8s, read_token_path=str(tmp_path / "no"))
    assert d["action"] == "noop" and d["rc"] == 0
    assert d["pending"] == [] and "skipped_retro" not in d
    assert posts == []


def test_tick_gc_deletes_only_old_successful(tmp_path):
    """Design F-4: the poller GC never releases a lock on a red peak —
    only SUCCESSFUL mirror jobs older than the horizon are deleted."""
    import base64
    old_iso = "2020-01-01T00:00:00Z"
    jobs = {"items": [
        {"metadata": {"name": "gcw-mirror-v0.1.0"},
         "status": {"startTime": old_iso, "completionTime": old_iso, "succeeded": 1}},
        {"metadata": {"name": "gcw-mirror-v0.2.0"}, "status": {"startTime": old_iso}},
    ]}
    calls = []

    def k8s(method, path, body=None):
        calls.append((method, path))
        if method == "GET" and path.startswith("/apis/batch"):
            return 200, jobs
        if "mirror-sync-pause" in path:
            return 404, {}
        if "releases?per_page" in path:
            return 200, []
        return 200, {}

    def gh(url, token=""):
        if "releases?per_page" in url:
            return 200, []
        if "marketplace.json" in url:
            return 404, None
        return 200, None

    d = rc.tick(dry=False, gh=gh, k8s_call=k8s, read_token_path=str(tmp_path / "no"))
    assert d["action"] == "noop"
    dels = [p for m, p in calls if m == "DELETE"]
    assert any(p.endswith("/jobs/gcw-mirror-v0.1.0?propagationPolicy=Background") for p in dels)
    assert not any("v0.2.0" in p for p in dels)  # unfinished — never collected


def test_tick_create_happy_path_single_post(tmp_path):
    """Wave-4 consensus (S4-1): exactly ONE job POST per tick; the success path
    lands as job=="created" — no self-masking double block, no doubled reason."""
    import base64
    releases = [{"tag_name": "v0.9.0", "draft": False, "prerelease": False,
                 "author": {"login": "Korrnals"}}]
    posts = []

    def gh(url, token=""):
        if "releases?per_page" in url and "Korrnals" in url:
            return 200, releases
        if "contents/" in url:
            return 200, {"content": base64.b64encode(b"Korrnals\n").decode()}
        if "vesmaro/GCW/releases" in url:
            return 200, []
        return 200, None

    def k8s(method, path, body=None):
        if method == "POST" and "/jobs" in path:
            posts.append(body)
            return 201, {}
        if "pause" in path:
            return 404, {}
        return 200, {}

    d = rc.tick(dry=False, gh=gh, k8s_call=k8s, read_token_path=str(tmp_path / "no"))
    assert d["action"] == "create" and d["job"] == "created"
    assert len(posts) == 1  # the dedupe regression: one POST, not two
    assert d["reason"].count("lag:") == 1


def test_tick_gc_skips_failed_with_completion_time(tmp_path):
    """S4-2: a terminal FAILED job carries completionTime too — GC must key on
    succeeded, never releasing a red peak's lock."""
    old_iso = "2020-01-01T00:00:00Z"
    jobs = {"items": [
        {"metadata": {"name": "gcw-mirror-v0.5.0"},
         "status": {"failed": 3, "completionTime": old_iso}},
        {"metadata": {"name": "gcw-mirror-v0.6.0"},
         "status": {"succeeded": 1, "completionTime": old_iso}},
    ]}
    dels = []

    def k8s(method, path, body=None):
        if method == "DELETE":
            dels.append(path)
        if method == "GET" and path.startswith("/apis/batch"):
            return 200, jobs
        if "releases?per_page" in path:
            return 200, []
        if "pause" in path:
            return 404, {}
        return 200, {}

    def gh(url, token=""):
        if "releases?per_page" in url:
            return 200, []
        if "marketplace.json" in url:
            return 404, None
        return 200, None

    rc.tick(dry=False, gh=gh, k8s_call=k8s, read_token_path=str(tmp_path / "no"))
    assert any("v0.6.0" in d for d in dels)
    assert not any("v0.5.0" in d for d in dels)  # failed peak untouched


def test_makefile_injection_matrix(tmp_path):
    """Wave-4 P1 (Q2 retest): every metacharacter vector for TAG, REF and
    CHAIN_PREV is refused by the Makefile with zero side effects."""
    import os
    import shutil
    if shutil.which("make") is None:
        import pytest
        pytest.skip("make required")
    vectors = [
        ("TAG", "v1.0.0'; touch %s; echo '" % (tmp_path / "a")),
        ("TAG", 'v1.0.0"; touch %s; echo "' % (tmp_path / "b")),
        ("TAG", "v1.0.0`touch %s`" % (tmp_path / "c")),
        # NOTE: a $(...) vector is tested separately below — make expands it
        # before any guard sees the value (wave-5 P2 semantics)
        ("REF", "`touch %s`" % (tmp_path / "e")),
        ("REF", 'x";touch %s;echo "y' % (tmp_path / "f")),
        ("CHAIN_PREV", "`touch %s`" % (tmp_path / "g")),
        ("CHAIN_PREV", "v0.9';touch %s;echo '" % (tmp_path / "h")),
    ]
    repo = Path(__file__).resolve().parents[1]
    env = {**os.environ, "KUBECONFIG": "", "KUBECTL": "/bin/false"}
    for var, value in vectors:
        r = subprocess.run(["make", "mirror-release", f"{var}={value}"],
                           cwd=str(repo), capture_output=True, text=True, env=env)
        combined = r.stdout + r.stderr
        assert r.returncode == 2, (var, value, combined[-200:])
        # rc 2 must come from a NAMED refusal, never from an accidental path
        assert ("rejected" in combined or "must be" in combined
                or "required" in combined), (var, combined[-200:])
    leaked = [p.name for p in tmp_path.iterdir()]
    assert leaked == [], f"side effects: {leaked}"
    # wave-5 P2 semantics: $(...) in a make argument is expanded by MAKE before
    # any guard runs — an unset reference yields the empty string, so the value
    # arrives truncated (v1.0.0), NEVER with the payload in the shell. Pin:
    # (a) the recipe never sees $( or FOO, (b) the real run stops at the runner's
    # NAMED cluster precondition (KUBECONFIG) with KUBECTL=/bin/false, (c) the
    # injected touch payload never executes.
    r = subprocess.run(["make", "-n", "mirror-release", "TAG=v1.0.0$(FOO)"],
                       cwd=str(repo), capture_output=True, text=True, env=env)
    assert "--tag \"v1.0.0\"" in r.stdout.replace("'", '"'), r.stdout[-200:]
    assert "FOO" not in r.stdout and "$(" not in r.stdout
    r2 = subprocess.run(["make", "mirror-release", "TAG=v1.0.0$(touch %s)" % (tmp_path / "d")],
                        cwd=str(repo), capture_output=True, text=True, env=env)
    assert r2.returncode == 2
    assert "KUBECONFIG" in r2.stderr, r2.stderr[-200:]  # named precondition, inert
    assert not (tmp_path / "d").exists()  # make ate the reference; shell never ran

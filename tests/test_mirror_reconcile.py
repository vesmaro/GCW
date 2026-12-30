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
    # v0.59.0 wave operational call: a plan verdict is deterministic (gate red
    # or a named refusal), a job retry only doubles the run's cost — one
    # attempt, one verdict.
    assert "backoffLimit: 0" in heredoc


# ── pod dependency contract (wave-4 defect: curl absent in mirror pods) ───────

def _apt_packages(cmd: str) -> set[str]:
    """The package list of the single `apt-get install -y -qq` line in a pod
    container script (rendered manifest command or plan heredoc)."""
    import re as _re
    hits = _re.findall(r"apt-get install -y -qq ([^\n;>]+)", cmd)
    assert len(hits) == 1, f"expected exactly one apt dependency line, got {len(hits)}"
    return set(hits[0].split())


def test_mirror_pods_install_curl_for_the_gitleaks_bootstrap():
    """Wave-4 defect: the delivery build leg died in the scanner bootstrap —
    lib_release.sh:151 `curl: command not found` — so the pinned gitleaks never
    downloaded, secret_scan rc≠0 → correct ABORT. The slim pod image ships
    without curl, and every consumer of bootstrap_gitleaks in the mirror
    contour runs in a pod: do_build (payload scan, initContainer) and
    do_publish (notes scan, container). Both rendered dependency strings plus
    the plan heredoc (parity, one dependency contract) must carry curl —
    a heredoc/render grep pin, no cluster."""
    # the requirement itself: the shared bootstrap fetches with curl
    lib = (ROOT / "scripts" / "release" / "lib_release.sh").read_text(encoding="utf-8")
    assert "curl -fsSL" in lib

    m = rc.job_manifest("v0.59.0", "v0.58.1")
    pod = m["spec"]["template"]["spec"]
    for container in (*pod["initContainers"], *pod["containers"]):
        assert "curl" in _apt_packages(container["command"][2]), container["name"]

    text = (ROOT / "scripts" / "ci" / "run_mirror_cluster.sh").read_text(encoding="utf-8")
    heredoc = text.split("<<PLAN", 1)[1].split("\nPLAN\n", 1)[0]
    assert "curl" in _apt_packages(heredoc)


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


def _gh_stateful(routes, posts):
    """URL-aware fake for the resolver transport (v0.59.0 fix moved release
    resolution from a single tags-GET to the draft-visible resolver: the
    publish leg reads /releases/tags/{tag} AND /releases?per_page=100, and
    POSTs are counted so the reuse paths can pin zero writes)."""
    import json as _json

    def github_get(url, headers, timeout=60):
        for frag, (status, obj) in routes.items():
            if frag in url:
                return status, _json.dumps(obj).encode(), ""
        return 404, b'{"message":"Not Found"}', ""

    def github_request(url, *, method, body, headers, timeout=60):
        posts.append((method, url))
        return 201, b'{"id": 99, "draft": true, "tag_name": "v1.0.0"}'
    return github_get, github_request


def _stub_transport(monkeypatch, github_get, github_request):
    monkeypatch.setattr(mr.ra, "api_headers", lambda token, **k: {})
    monkeypatch.setattr(mr.ra, "api_base", lambda: "https://api.github.com")
    monkeypatch.setattr(mr.ra, "github_token", lambda: "tok")
    monkeypatch.setattr(mr.ra, "github_get", github_get)
    monkeypatch.setattr(mr.ra, "github_request", github_request)


def test_ensure_release_published_resumes_not_refuses(monkeypatch):
    published = {"id": 5, "draft": False, "tag_name": "v1.0.0"}
    posts = []
    get, req = _gh_stateful({"/releases/tags/": (200, published),
                             "/releases?per_page=100": (200, [published])}, posts)
    _stub_transport(monkeypatch, get, req)
    release = mr.ensure_release_draft("vesmaro/GCW", "v1.0.0", "body")
    assert release["already_published"] is True and release["id"] == 5
    assert posts == []  # resume writes nothing


def test_ensure_release_draft_reuses_instead_of_duplicating(monkeypatch):
    """Defect #7 as a live regression (the v0.59.0 orphan-drafts): the tags
    endpoint 404s for a draft-only release, so the old blind GET POSTed a NEW
    draft on every retry. The resolver sees the existing draft through the
    list endpoint; ensure REUSES it and the POST never fires."""
    draft = {"id": 101, "draft": True, "tag_name": "v1.0.0", "assets": []}
    posts = []
    get, post = _gh_stateful({"/releases/tags/": (404, {}),
                              "/releases?per_page=100": (200, [draft])}, posts)
    _stub_transport(monkeypatch, get, post)
    release = mr.ensure_release_draft("vesmaro/GCW", "v1.0.0", "body")
    assert release["id"] == 101 and release["draft"] is True
    assert not release.get("already_published")
    assert posts == []  # zero new objects — the duplicate genesis is closed


def test_ensure_release_draft_refuses_duplicates_with_ids(monkeypatch):
    """Protection after a sanitize: two objects for one tag is a dirty state —
    Refused by id, never a third POST, never matches[0]."""
    d1 = {"id": 101, "draft": True, "tag_name": "v1.0.0", "assets": []}
    d2 = {"id": 102, "draft": True, "tag_name": "v1.0.0", "assets": []}
    posts = []
    get, post = _gh_stateful({"/releases/tags/": (404, {}),
                              "/releases?per_page=100": (200, [d1, d2])}, posts)
    _stub_transport(monkeypatch, get, post)
    try:
        mr.ensure_release_draft("vesmaro/GCW", "v1.0.0", "body")
        raise AssertionError("expected Refused on duplicate release objects")
    except mr.Refused as exc:
        assert "101" in str(exc) and "102" in str(exc) and "sanitize" in str(exc)
    assert posts == []


def test_verdict_public_object_sees_draft_via_resolver(monkeypatch, capsys):
    """Defect #6: GitHub's /releases/tags/{tag} never serves a DRAFT (404 even
    for the owner), so the old --pre-flip leg could NEVER pass on the live
    mirror. Through the resolver the draft-shape object resolves and the
    pre-flip verdict goes green; the published-only case stays a named FAIL."""
    import json as _json
    assets = [{"name": n} for n in ("v1.0.0.zip", "v1.0.0.zip.sha256",
                                    "v1.0.0.digest-manifest.json")]
    draft = {"id": 101, "draft": True, "tag_name": "v1.0.0", "assets": assets}
    published = {"id": 103, "draft": False, "tag_name": "v1.0.0", "assets": assets}

    def github_get(url, headers, timeout=60):
        if "/releases/tags/" in url:
            return 404, b'{"message":"Not Found"}', ""   # GitHub truth: hidden
        if "/releases?per_page=100" in url:
            return 200, _json.dumps([draft]).encode(), ""
        return 404, b"{}", ""

    monkeypatch.setattr(pv.ra, "github_get", github_get)
    monkeypatch.setenv("GH_TOKEN", "t")
    pv.verdict_public_object("vesmaro/GCW", "v1.0.0", pre_flip=True)
    out = capsys.readouterr().out
    assert "VERDICT[public-object]: PASS" in out and "draft shape" in out
    # published-only under --pre-flip: named FAIL (double flip / external write)
    def github_get2(url, headers, timeout=60):
        if "/releases/tags/" in url:
            return 200, _json.dumps(published).encode(), ""
        if "/releases?per_page=100" in url:
            return 200, _json.dumps([published]).encode(), ""
        return 404, b"{}", ""
    monkeypatch.setattr(pv.ra, "github_get", github_get2)
    try:
        pv.verdict_public_object("vesmaro/GCW", "v1.0.0", pre_flip=True)
        raise AssertionError("expected SystemExit: pre-flip must not pass on published")
    except SystemExit as exc:
        assert exc.code == 1


def test_verdict_publication_draft_absent_duplicate_are_named_fails(monkeypatch, capsys):
    """Defect #6 tail (triage card 43137780; probe-form fix sketched as
    342c1530, never merged): VERDICT[publication] read /releases/tags/{tag}
    through its own urllib opener — GitHub 404s there while only a draft
    exists, so the draft case died with an HTTPError traceback instead of
    the CR-076 verdict line, and the "is a draft" message could never
    print. Through the shared resolver (draft-visible via the list
    endpoint) every failure is a named, stubbable line: draft / absent /
    duplicate FAIL by name, published PASSes. The fakes answer the tags
    endpoint the way GitHub really does."""
    import json as _json
    draft = {"id": 101, "draft": True, "tag_name": "v1.0.0", "assets": []}
    d2 = {"id": 102, "draft": True, "tag_name": "v1.0.0", "assets": []}
    published = {"id": 103, "draft": False, "tag_name": "v1.0.0", "assets": []}
    monkeypatch.setenv("GH_TOKEN", "t")

    def github_get_draft(url, headers, timeout=60):
        if "/releases/tags/" in url:
            return 404, b'{"message":"Not Found"}', ""   # GitHub truth: hidden draft
        if "/releases?per_page=100" in url:
            return 200, _json.dumps([draft]).encode(), ""
        return 404, b"{}", ""

    monkeypatch.setattr(pv.ra, "github_get", github_get_draft)
    capsys.readouterr()
    try:
        pv.verdict_publication("Korrnals/GCW", "v1.0.0")
        raise AssertionError("expected SystemExit: a draft is not a publication")
    except SystemExit as exc:
        assert exc.code == 1
    err = capsys.readouterr().err
    assert "Traceback" not in err
    assert "VERDICT[publication]: FAIL" in err and "draft" in err

    def github_get_absent(url, headers, timeout=60):
        if "/releases/tags/" in url:
            return 404, b'{"message":"Not Found"}', ""
        if "/releases?per_page=100" in url:
            return 200, b"[]", ""
        return 404, b"{}", ""

    monkeypatch.setattr(pv.ra, "github_get", github_get_absent)
    try:
        pv.verdict_publication("Korrnals/GCW", "v1.0.0")
        raise AssertionError("expected SystemExit on absent object")
    except SystemExit as exc:
        assert exc.code == 1
    assert "no release object" in capsys.readouterr().err

    def github_get_dup(url, headers, timeout=60):
        if "/releases/tags/" in url:
            return 404, b'{"message":"Not Found"}', ""
        if "/releases?per_page=100" in url:
            return 200, _json.dumps([draft, d2]).encode(), ""
        return 404, b"{}", ""

    monkeypatch.setattr(pv.ra, "github_get", github_get_dup)
    try:
        pv.verdict_publication("Korrnals/GCW", "v1.0.0")
        raise AssertionError("expected SystemExit on duplicate objects")
    except SystemExit as exc:
        assert exc.code == 1
    err = capsys.readouterr().err
    assert "VERDICT[publication]: FAIL" in err and "101" in err and "102" in err

    def github_get_published(url, headers, timeout=60):
        if "/releases/tags/" in url:
            return 200, _json.dumps(published).encode(), ""
        if "/releases?per_page=100" in url:
            return 200, _json.dumps([published]).encode(), ""
        return 404, b"{}", ""

    monkeypatch.setattr(pv.ra, "github_get", github_get_published)
    pv.verdict_publication("Korrnals/GCW", "v1.0.0")
    assert "VERDICT[publication]: PASS" in capsys.readouterr().out


def test_probe_has_no_private_http_layer():
    """Structural pin for the whole defect #6 class: the post-tag probe must
    not carry its own HTTP opener — every release-object read goes through
    the release_assets seam (github_get / resolve_release_by_tag), which the
    fixtures stub and which serves the draft question correctly. A raw
    opener reintroduced here turns a draft's 404 back into an unnamed
    traceback instead of a verdict."""
    src = (ROOT / "scripts" / "release" / "post_tag_verdicts.py").read_text(encoding="utf-8")
    assert "urllib" not in src, ("the probe reads through release_assets, never its own "
                                 "urllib opener (defect #6 / card 43137780)")


def test_verdict_public_object_release_id_priority(monkeypatch, capsys):
    """--release-id wins over tag resolution and refuses a foreign tag_name on
    that object (the publish leg must verdict ONE object)."""
    import json as _json
    assets = [{"name": n} for n in ("v1.0.0.zip", "v1.0.0.zip.sha256",
                                    "v1.0.0.digest-manifest.json")]

    def github_get(url, headers, timeout=60):
        if url.endswith("/releases/101"):
            return 200, _json.dumps({"id": 101, "draft": True, "tag_name": "v1.0.0",
                                     "assets": assets}).encode(), ""
        if url.endswith("/releases/666"):
            return 200, _json.dumps({"id": 666, "draft": True, "tag_name": "v0.9.9",
                                     "assets": assets}).encode(), ""
        raise AssertionError(f"release-id path must not resolve by tag: {url}")

    monkeypatch.setattr(pv.ra, "github_get", github_get)
    monkeypatch.setenv("GH_TOKEN", "t")
    pv.verdict_public_object("vesmaro/GCW", "v1.0.0", pre_flip=True, release_id=101)
    assert "resolved by id" in capsys.readouterr().out
    try:
        pv.verdict_public_object("vesmaro/GCW", "v1.0.0", pre_flip=True, release_id=666)
        raise AssertionError("expected SystemExit on tag_name mismatch")
    except SystemExit as exc:
        assert exc.code == 1


def test_publish_threads_release_id_into_attach_and_verdicts(tmp_path, monkeypatch):
    """Defect #7 end-to-end on the command builder: every actor of the publish
    leg — ATTACH (write, rerun, verify-only) and both VERDICTS legs — receives
    the id ensure resolved, so write / check / flip converge on ONE object."""
    import argparse
    calls = []
    monkeypatch.setattr(mr, "run", lambda cmd, check=True: (
        calls.append([str(x) for x in cmd]) or subprocess.CompletedProcess(cmd, 0, "", "")))
    monkeypatch.setattr(mr, "git", lambda *a, check=True: (
        "public\n" if a[:1] == ("remote",) else "f" * 40 + "\trefs/tags/v9.9.9\n"))
    monkeypatch.setattr(mr, "snapshot_tag_state",
                        lambda tag: {"snapshot": "s" * 40, "source_commit": "r" * 40})
    monkeypatch.setattr(mr, "release_body_from", lambda *a: "body")
    monkeypatch.setattr(mr, "ensure_release_draft",
                        lambda *a: {"id": 777, "draft": True, "already_published": False})
    monkeypatch.setattr(mr, "flip_release", lambda repo, rid: calls.append(("FLIP", repo, rid)))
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
    for c in calls:
        if len(c) < 2:
            continue  # the FLIP marker tuple
        if "attach_release_assets.py" in c[1] or "post_tag_verdicts.py" in c[1]:
            i = c.index("--release-id")
            assert c[i + 1] == "777", c
    assert ("FLIP", "vesmaro/GCW", 777) in calls  # flip acts on the same id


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

    # fake GitHub: records the API call sequence and serves a minimal release
    # state. The endpoint semantics are GitHub's real ones (v0.59.0 defects
    # #6/#7): /releases/tags/{tag} NEVER serves a draft (404 while only the
    # draft exists), the LIST and the by-id endpoints do — so a pre-flip leg
    # can only pass through the resolver or a threaded --release-id.
    seen = []
    state_box = {"exists": False, "draft": True}

    def _release_obj():
        return {"id": 42, "draft": state_box["draft"], "tag_name": "v1.0.0",
                "assets": [{"name": n} for n in
                           ("v1.0.0.zip", "v1.0.0.zip.sha256",
                            "v1.0.0.digest-manifest.json")]}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(("GET", self.path, {}))
            obj = _release_obj() if state_box["exists"] else None
            if obj is None:
                self._send(404, {})
            elif self.path == "/repos/vesmaro/GCW/releases/tags/v1.0.0":
                self._send(200, obj) if not obj["draft"] else self._send(404, {})
            elif self.path in ("/repos/vesmaro/GCW/releases?per_page=100",
                               "/repos/vesmaro/GCW/releases/42"):
                self._send(200, [obj] if "per_page" in self.path else obj)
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
    # gate 4 notes scan (card 66e46208): this live-seam test must not bootstrap
    # gitleaks over the network — stub the CALL of the shared scanner and pin
    # that the leg invokes it with its named gate id before the writes run.
    scans = []
    def _stub_scan(path, *, gate_id):
        scans.append(gate_id)
        assert (Path(path) / "v1.0.0.release-notes.md").is_file()
    monkeypatch.setattr(mr, "secret_scan", _stub_scan)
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
    # the notes gate ran first, by name (66e46208)
    assert scans == ["mirror/notes"]
    # v0.59.0 convergence (#6/#7): the pre-flip verdict passed while the tags
    # endpoint 404s (only a draft exists — the fake is faithful), which is only
    # possible because the leg reads the object BY THE THREADED ID; both the
    # pre-flip check and the close-proof check hit /releases/42 around the flip
    id_reads = [i for i, (m, p, _) in enumerate(seen)
                if m == "GET" and p == "/repos/vesmaro/GCW/releases/42"]
    assert id_reads, f"verdict legs must read the release object by id, seen: {methods}"
    assert any(i < idx_flip for i in id_reads) and any(i > idx_flip for i in id_reads)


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


# ── fix-wave #3 (card 66e46208): gate 4 (secret-scan) in the mirror leg ───────


def _leg(cmd: list[str]) -> str:
    """Classify an orchestrator command by its carrier script."""
    for p in cmd:
        for name in ("prepare_payload.sh", "secret_scan.sh", "build_release_assets.sh",
                     "post_tag_verdicts.py", "public_mirror.py", "attach_release_assets.py"):
            if str(p).endswith(name):
                return name
    # carrier-tools legs (defect #11): the tools ref is created BEFORE the
    # bundle ships it and read back into the state after
    if "update-ref" in cmd and mr.TOOLS_REF in cmd:
        return "tools-ref"
    if "rev-parse" in cmd and mr.TOOLS_REF in cmd:
        return "tools-oid"
    if "bundle" in cmd:
        return "bundle"
    return "other"


def _build_ns(tmp_path) -> "object":
    import argparse
    return argparse.Namespace(tag="v9.9.9", repo_private="Korrnals/GCW",
                              repo_public="vesmaro/GCW", private_remote="origin",
                              mode="build", ref="", dry_run=False,
                              work_dir=str(tmp_path / "work"),
                              chain_previous_tag="v9.9.8", no_chain=False,
                              state="", assets_dir="", hub_repo="vesmaro/agent-plugins",
                              skip_hub=True, rerun=False)


def test_build_orders_prepare_scan_build_and_leaves_marker(tmp_path, monkeypatch):
    """Clean scan: the delivery leg must run prepare → secret-scan → marker →
    build → verdicts → bundle. The builder is fed a payload that already
    carries .release-scan-done — the exact contract release_job.sh steps
    4→6 established (single-source scanner, marker never fabricated by the
    builder itself)."""
    monkeypatch.setattr(mr, "private_precheck", lambda *a: None)
    monkeypatch.setattr(mr, "snapshot_tag_state",
                        lambda tag: {"snapshot": "s" * 40, "source_commit": "r" * 40})
    monkeypatch.setattr(mr, "check_content_in_snapshot", lambda *a: None)
    calls, marker_at_build = [], []

    def fake_run(cmd, check=True):
        c = [str(x) for x in cmd]
        calls.append(c)
        leg = _leg(c)
        if leg == "prepare_payload.sh":
            Path(c[c.index("--out") + 1]).mkdir(parents=True, exist_ok=True)
        if leg == "build_release_assets.sh":
            payload = Path(c[c.index("--payload") + 1])
            marker_at_build.append((payload / mr.SCAN_MARKER).is_file())
        out = TOOLS_OID if leg == "tools-oid" else ""
        return subprocess.CompletedProcess(c, 0, out, "")

    monkeypatch.setattr(mr, "run", fake_run)
    state = mr.do_build(_build_ns(tmp_path), "r" * 40)
    # carrier-tools legs ride the handoff (defect #11): the tools ref is
    # created BEFORE the bundle, shipped INSIDE it, pinned into state AFTER
    assert [_leg(c) for c in calls] == ["prepare_payload.sh", "secret_scan.sh",
                                        "build_release_assets.sh",
                                        "post_tag_verdicts.py",
                                        "tools-ref", "bundle", "tools-oid"]
    scan = calls[1]
    assert scan[:2] == ["bash", str(ROOT / "scripts" / "release" / "secret_scan.sh")]
    assert "--gate-id" in scan and "mirror/assets" in scan
    assert "--path" in scan and scan[scan.index("--path") + 1] == str(Path(state["work"]) / "payload")
    assert marker_at_build == [True], "the builder must receive the scanned payload"
    # the bundle ships the carrier ref alongside the public refs
    bundle_cmd = calls[_leg_seq_index(calls, "bundle")]
    assert mr.TOOLS_REF in bundle_cmd and "refs/heads/public/main" in bundle_cmd
    assert "--no-tags" not in bundle_cmd  # bundle create does not fetch; refs are exact
    # state.json pins tools_ref + oid — the publish leg proves itself against it
    assert state["tools_ref"] == mr.TOOLS_REF and state["tools_oid"] == TOOLS_OID
    doc = json.loads((Path(state["work"]) / "state.json").read_text(encoding="utf-8"))
    assert doc["tools_ref"] == mr.TOOLS_REF and doc["tools_oid"] == TOOLS_OID


def _leg_seq_index(calls: list, want: str) -> int:
    return next(i for i, c in enumerate(calls) if _leg(c) == want)


# ── fix-wave #11: carrier-pinned delivery tools in both job legs ─────────────
# (L1 decision 2026-12-30, deadlocked v0.59.0 genesis rerun: the publish
# container checked out the SNAPSHOT tree and ran the delivery scripts from it
# — pre-#149 code for a tag cut before the fix wave — so a green object leg
# was unreachable by construction. Tools of both legs now run from ONE pinned
# private carrier ref; the published content stays the snapshot tree.)

TOOLS_OID = "c" * 40


def test_job_manifest_publish_leg_checks_out_carrier_tools_not_snapshot():
    """Structural pin on the rendered pod-spec: the publish container fetches
    refs/heads/tools/main from the bundle and checks IT out; the snapshot
    branch is still fetched (it is the push subject) but is NEVER the tools
    checkout — the dead path `git checkout -q refs/heads/public/main` must be
    gone."""
    m = rc.job_manifest("v0.59.0", "v0.58.1")
    pod = m["spec"]["template"]["spec"]
    pub = pod["containers"][0]["command"][2]
    assert "+refs/heads/tools/main:refs/heads/tools/main" in pub
    assert "git checkout -q refs/heads/tools/main" in pub
    assert "git checkout -q refs/heads/public/main" not in pub
    assert "+refs/heads/public/main:refs/heads/public/main" in pub  # push subject rides on
    assert f"+refs/public-tags/{'v0.59.0'}" in pub


def test_job_manifest_build_leg_clones_carrier_parity():
    """Parity of the tools source (both entrances, one semantics): the build
    container runs mirror_release from the fresh PRIVATE clone (the carrier);
    publish runs the same oid from the bundle — and the pre-cut plan pod runs
    its tools from the same clone shape (defect #11 left it already carrier-
    based: clone main, no snapshot checkout; this pin locks that in)."""
    m = rc.job_manifest("v0.59.0", "v0.58.1")
    pod = m["spec"]["template"]["spec"]
    build = pod["initContainers"][0]["command"][2]
    assert "git clone -q https://github.com/Korrnals/GCW.git /gcw" in build
    assert "cd /gcw" in build
    assert "python3 scripts/release/mirror_release.py" in build
    assert "git checkout" not in build  # build tools = the clone HEAD, never a checkout

    text = (ROOT / "scripts" / "ci" / "run_mirror_cluster.sh").read_text(encoding="utf-8")
    heredoc = text.split("<<PLAN", 1)[1].split("\nPLAN\n", 1)[0]
    assert "git clone" in heredoc and "cd /gcw" in heredoc
    assert "python3 scripts/public_mirror.py plan" in heredoc
    assert "git checkout" not in heredoc  # plan tools = the clone too (carrier parity)


def test_print_manifest_cli_publish_leg_carries_tools_checkout(capsys):
    """The --print-manifest render (what the operator runner pipes into
    kubectl) must carry the carrier checkout, not only the in-memory dict."""
    assert rc.main(["--print-manifest", "--tag", "v0.59.0", "--chain-prev", "v0.58.1"]) == 0
    m = json.loads(capsys.readouterr().out)
    pub = m["spec"]["template"]["spec"]["containers"][0]["command"][2]
    assert "git checkout -q refs/heads/tools/main" in pub


def test_publish_refuses_tools_not_on_pinned_carrier(tmp_path, monkeypatch):
    """Runtime half of #11: when the build state pinned carrier tools, a
    publish process running from a different checkout (e.g. the old snapshot-
    branch flow) refuses BEFORE any write."""
    import argparse
    monkeypatch.setattr(mr, "git", lambda *a, check=True: "b" * 40)  # HEAD != carrier
    a = argparse.Namespace(tag="v9.9.9", repo_public="vesmaro/GCW", repo_private="Korrnals/GCW",
                           private_remote="origin", hub_repo="vesmaro/agent-plugins",
                           skip_hub=True, dry_run=False, rerun=False,
                           assets_dir=str(tmp_path), work_dir=str(tmp_path), state="",
                           chain_previous_tag="", no_chain=True, mode="publish", ref="")
    writes = []
    monkeypatch.setattr(mr, "run", lambda cmd, check=True: writes.append(list(cmd)))
    try:
        mr.do_publish(a, "r" * 40, {"snapshot": "s" * 40, "source_commit": "r" * 40,
                                    "assets_dir": str(tmp_path),
                                    "gate_selftest": "simulacrum-single-branch",
                                    "tools_ref": mr.TOOLS_REF, "tools_oid": "a" * 40})
        raise AssertionError("expected Refused on a carrier-tools mismatch")
    except mr.Refused as exc:
        assert "carrier tools" in str(exc) and "refs/heads/tools/main" in str(exc)
    assert writes == []  # zero write acts before the proof


def test_publish_passes_on_matching_carrier(tmp_path, monkeypatch):
    """The proof is exact, not decorative: equal oids proceed to the normal
    publish legs (no refusal), so a bundle-carrier-correct container runs."""
    import argparse
    monkeypatch.setattr(mr, "git", lambda *a, check=True: (
        "public\n" if a[:1] == ("remote",) else TOOLS_OID))
    monkeypatch.setattr(mr, "snapshot_tag_state",
                        lambda tag: {"snapshot": "s" * 40, "source_commit": "r" * 40})
    monkeypatch.setattr(mr, "release_body_from", lambda *a: "body")
    monkeypatch.setattr(mr, "ensure_release_draft",
                        lambda *a: {"id": 1, "draft": True, "already_published": False})
    monkeypatch.setattr(mr, "flip_release", lambda *a: None)
    monkeypatch.setattr(mr, "notify_hub", lambda *a, **k: None)
    monkeypatch.setattr(mr, "hub_train_check", lambda *a: None)
    calls = []
    monkeypatch.setattr(mr, "run", lambda cmd, check=True: (
        calls.append([str(x) for x in cmd]) or subprocess.CompletedProcess(cmd, 0, "", "")))
    a = argparse.Namespace(tag="v9.9.9", repo_public="vesmaro/GCW", repo_private="Korrnals/GCW",
                           private_remote="origin", hub_repo="vesmaro/agent-plugins",
                           skip_hub=True, dry_run=False, rerun=False,
                           assets_dir=str(tmp_path), work_dir=str(tmp_path), state="",
                           chain_previous_tag="", no_chain=True, mode="publish", ref="")
    mr.do_publish(a, "r" * 40, {"snapshot": "s" * 40, "source_commit": "r" * 40,
                                "assets_dir": str(tmp_path),
                                "gate_selftest": "simulacrum-single-branch",
                                "tools_ref": mr.TOOLS_REF, "tools_oid": TOOLS_OID})
    assert any("attach_release_assets.py" in " ".join(c) for c in calls)  # legs proceeded


def test_build_leak_aborts_by_name_before_assets(tmp_path, monkeypatch):
    """A leak (or scanner error, both rc≠0 from secret_scan.sh) is a NAMED
    ABORT — exit 2 through main(), never a skip: no assets are built, no
    verdicts run, no bundle leaves the build container; and the marker is
    not written over a red scan."""
    monkeypatch.setattr(mr, "private_precheck", lambda *a: None)
    monkeypatch.setattr(mr, "snapshot_tag_state",
                        lambda tag: {"snapshot": "s" * 40, "source_commit": "r" * 40})
    monkeypatch.setattr(mr, "check_content_in_snapshot", lambda *a: None)
    calls = []

    def fake_run(cmd, check=True):
        c = [str(x) for x in cmd]
        calls.append(c)
        leg = _leg(c)
        if leg == "prepare_payload.sh":
            Path(c[c.index("--out") + 1]).mkdir(parents=True, exist_ok=True)
        rc = 1 if leg == "secret_scan.sh" else 0
        return subprocess.CompletedProcess(c, rc, "", "")

    monkeypatch.setattr(mr, "run", fake_run)
    try:
        mr.do_build(_build_ns(tmp_path), "r" * 40)
        raise AssertionError("expected Refused on a red secret scan")
    except mr.Refused as exc:
        assert "VERDICT[secret-scan:mirror/assets]: ABORT" in str(exc)
    legs = [_leg(c) for c in calls]
    assert legs == ["prepare_payload.sh", "secret_scan.sh"], legs
    assert not (tmp_path / "work" / "payload" / mr.SCAN_MARKER).exists()


def test_publish_scans_notes_before_any_write(tmp_path, monkeypatch):
    """Notes half of gate 4: the release body (NOT part of the payload zip —
    release-content.txt excludes CHANGELOG.md) is scanned through the same
    shared scanner BEFORE the push — a red scan refuses the whole publish
    phase with zero write acts (card 66e46208)."""
    import argparse
    calls, drafts = [], []

    def fake_run(cmd, check=True):
        c = [str(x) for x in cmd]
        calls.append(c)
        leg = _leg(c)
        if leg == "secret_scan.sh":
            assert "--gate-id" in c and "mirror/notes" in c
            # the staged notes are really there (tempdir lives past the call)
            assert Path(c[c.index("--path") + 1], "v9.9.9.release-notes.md").is_file()
        return subprocess.CompletedProcess(c, 0, "", "")

    monkeypatch.setattr(mr, "run", fake_run)
    monkeypatch.setattr(mr, "git", lambda *a, check=True: (
        "public\n" if a[:1] == ("remote",) else "f" * 40 + "\trefs/tags/v9.9.9\n"))
    monkeypatch.setattr(mr, "snapshot_tag_state",
                        lambda tag: {"snapshot": "s" * 40, "source_commit": "r" * 40})
    monkeypatch.setattr(mr, "release_body_from", lambda *a: "body with a note")
    monkeypatch.setattr(mr, "ensure_release_draft",
                        lambda repo, tag, body: drafts.append(body) or
                        {"id": 1, "draft": True, "already_published": False})
    monkeypatch.setattr(mr, "flip_release", lambda *a: None)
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
    legs = [_leg(c) for c in calls]
    assert legs[0] == "secret_scan.sh", legs
    assert legs.index("public_mirror.py") > 0, "notes must be clean before the push"
    assert drafts == ["body with a note"]


def test_publish_notes_leak_refuses_push(tmp_path, monkeypatch):
    """Leaked secret in the notes → named ABORT, rc≠0, and the push never
    happens (ConfigMap status is then written by the runner from the failed
    pod — the existing K6 path)."""
    import argparse
    calls, drafts = [], []

    def fake_run(cmd, check=True):
        c = [str(x) for x in cmd]
        calls.append(c)
        return subprocess.CompletedProcess(c, 1 if _leg(c) == "secret_scan.sh" else 0, "", "")

    monkeypatch.setattr(mr, "run", fake_run)
    monkeypatch.setattr(mr, "git", lambda *a, check=True: "public\n" if a[:1] == ("remote",) else "")
    monkeypatch.setattr(mr, "snapshot_tag_state",
                        lambda tag: {"snapshot": "s" * 40, "source_commit": "r" * 40})
    monkeypatch.setattr(mr, "release_body_from", lambda *a: "body carrying ghp_LEAKED")
    monkeypatch.setattr(mr, "ensure_release_draft",
                        lambda *a: drafts.append(a) or {})
    a = argparse.Namespace(tag="v9.9.9", repo_public="vesmaro/GCW", repo_private="Korrnals/GCW",
                           private_remote="origin", hub_repo="vesmaro/agent-plugins",
                           skip_hub=True, dry_run=False, rerun=False,
                           assets_dir=str(tmp_path), work_dir=str(tmp_path), state="",
                           chain_previous_tag="", no_chain=True, mode="publish", ref="")
    try:
        mr.do_publish(a, "r" * 40, {"snapshot": "s" * 40, "source_commit": "r" * 40,
                                    "assets_dir": str(tmp_path),
                                    "gate_selftest": "simulacrum-single-branch"})
        raise AssertionError("expected Refused on a leaked note")
    except mr.Refused as exc:
        assert "VERDICT[secret-scan:mirror/notes]: ABORT" in str(exc)
    assert [_leg(c) for c in calls] == ["secret_scan.sh"]
    assert drafts == []


def test_builder_refuses_payload_without_scan_marker(tmp_path):
    """Skipping the scan delivers NOTHING even if the orchestrator is patched
    out: the RATIFIED builder keeps demanding the gate-4 marker (the live E2E
    proof of e5bf01e2) — the second belt, pinned here. exit 2 from die(),
    no artifacts written."""
    import os
    payload = tmp_path / "payload"
    payload.mkdir()
    (payload / "models.yaml").write_text("x\n", encoding="utf-8")
    env = dict(os.environ)
    env.pop("GCW_ALLOW_UNSCANNED", None)  # the dev escape hatch stays closed
    r = subprocess.run(["bash", str(ROOT / "scripts" / "release" / "build_release_assets.sh"),
                        "--payload", str(payload), "--out", str(tmp_path / "out"),
                        "--tag", "v9.9.9", "--commit", "a" * 40],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 2, r.stderr
    assert "ordering violation" in r.stderr
    assert not (tmp_path / "out").exists() or not list((tmp_path / "out").iterdir())


# ── fix-wave v0.59.0 #8: reproducible manifest created_at ────────────────────


def _manifest_fixture(tmp_path):
    """A minimal legal build_manifest input: stub engine index/lock and a
    payload whose canon block self-pins (the real generator fills these from
    the engine of the tree — the manifest shape is what this test is about)."""
    import hashlib

    payload = tmp_path / "payload"
    (payload / "canon").mkdir(parents=True)
    reg = b"# canon registry fixture\n"
    (payload / "canon" / "registry.md").write_bytes(reg)
    (payload / "canon" / "manifest.json").write_text(json.dumps(
        {"sha256": hashlib.sha256(reg).hexdigest(), "updated": "2026-12-30"}))
    zip_path = tmp_path / "v9.9.9.zip"
    zip_path.write_bytes(b"release-zip-bytes")

    class Comp:
        ref = "skill:demo"
        kind = "skill"
        id = "demo"
        version = "1.2.3"
        digest = "sha256:" + "a" * 64
        source_path = "skills/demo/SKILL.md"
        carriers = ["skills/demo/SKILL.md"]

    class Index:
        components = {("skill", "demo"): Comp()}
        plugins = {}

    class Lock:
        GENERATOR = "gcw-installer/0.59.1"

    return payload, zip_path, Index(), Lock()


def test_build_manifest_created_at_pinned_is_byte_reproducible(tmp_path, monkeypatch):
    """Defect #8: with the wall-clock stamp, two builds of the SAME payload+zip
    differed (the v0.59.0 retried attach read REPLACE "digest differs" on the
    manifest and the GATE 6 frozen digest lost repeatability). A pinned
    created_at — the same epoch the zip was built with — must make the render
    independent of the clock: byte-for-byte."""
    import types

    payload, zip_path, index, lock = _manifest_fixture(tmp_path)
    kwargs = dict(tag="v9.9.9", commit="c" * 40, payload=payload, zip_path=zip_path,
                  index=index, lock_mod=lock)
    pinned = "2026-12-29T12:00:00Z"  # the commit-date epoch of this release

    # clock A
    monkeypatch.setattr(mr.ra, "time", types.SimpleNamespace(
        gmtime=lambda *_a: (2026, 1, 1, 0, 0, 0, 0, 1, 0),
        strftime=lambda fmt, _g: "2026-01-01T00:00:00Z"))
    b1 = mr.ra.manifest_bytes(mr.ra.build_manifest(created_at=pinned, **kwargs))
    # clock B — a different wall time; the pinned builds must still match
    monkeypatch.setattr(mr.ra, "time", types.SimpleNamespace(
        gmtime=lambda *_a: (2027, 7, 7, 7, 7, 7, 0, 1, 0),
        strftime=lambda fmt, _g: "2027-07-07T07:07:07Z"))
    b2 = mr.ra.manifest_bytes(mr.ra.build_manifest(created_at=pinned, **kwargs))
    assert b1 == b2, "a pinned created_at must not consult the clock"
    assert json.loads(b1)["created_at"] == pinned

    # backward compatibility: with no pin the default stays the wall clock
    m3 = json.loads(mr.ra.manifest_bytes(mr.ra.build_manifest(**kwargs)))
    assert m3["created_at"] == "2027-07-07T07:07:07Z"


def test_created_at_from_epoch_rendering_and_floor():
    import time as _t

    assert mr.ra.created_at_from_epoch(1760000000) == _t.strftime(
        "%Y-%m-%dT%H:%M:%SZ", _t.gmtime(1760000000))
    try:
        mr.ra.created_at_from_epoch(100000)  # predates 1980 — same floor as the zip
        raise AssertionError("expected SystemExit below the zip date floor")
    except SystemExit as exc:
        assert "1980" in str(exc)


def test_manifest_epoch_cli_wiring_pins():
    """The generator CLI pins created_at to the release epoch (the same
    --source-date-epoch seam as build_release_zip.py), and the builder
    forwards the override to both artifacts — one epoch, two artifacts."""
    gen = (ROOT / "scripts" / "release" / "generate_digest_manifest.py").read_text(encoding="utf-8")
    assert "--source-date-epoch" in gen and "created_at_from_epoch" in gen
    assert "resolve_zip_epoch" in gen
    sh = (ROOT / "scripts" / "release" / "build_release_assets.sh").read_text(encoding="utf-8")
    # the INVOCATION (the header comment also names the tool — rsplit)
    manifest_call = sh.rsplit("generate_digest_manifest.py", 1)[1].split("for f in")[0]
    assert "EPOCH_ARGS" in manifest_call


# ── fix-wave v0.59.0 #9: runner wait contract (text pins — the shell has no
#    interpreter harness; same pattern as the plan-heredoc pins above) ────────


def test_mirror_runner_waits_on_job_conditions_not_one_captured_pod():
    """Defect #9 structural pins (the live case: v0.59.0 runner hung >50 min —
    a Terminating pod of the deleted same-name job was captured once, and
    `kc get pod … || echo Pending` swallowed every error forever). The wait
    must read the JOB CONDITIONS, re-resolve the pod by label per use, abort
    by name on consecutive kubectl errors, and guard the delete race before
    the delivery apply."""
    text = (ROOT / "scripts" / "ci" / "run_mirror_cluster.sh").read_text(encoding="utf-8")
    # the terminal truth of a batch/v1 Job, not a pod phase — one condition
    # reader ($2 = the quoted-escaped type name) probed for BOTH verdicts
    assert '{.status.conditions[?(@.type==\\"$2\\")].status}' in text
    assert 'job_condition "$job" Complete' in text
    assert 'job_condition "$job" Failed' in text
    # the swallowing one-pod poll is gone FROM THE CODE (the doctrine comment
    # may quote the old shape — it names the defect it closes).
    code = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    assert "|| echo Pending" not in code
    assert "{.status.phase}" not in code
    assert "{.items[0].metadata.name}" not in code
    # named error budget instead of endless Pending
    assert "5 consecutive kubectl errors" in text
    assert "cluster unreachable" in text
    # delete-race guard BEFORE the delivery apply, with the explicit delete word
    assert "deletionTimestamp" in text
    assert "delete job $JOB --wait=true" in text
    # both wait cycles converted (plan + delivery), pod re-resolved for logs
    assert text.count("wait_job ") >= 2
    assert "resolve_pod" in text
    # the guard precedes the generator apply, not follows it (CODE text — the
    # header comment mentions the generator first)
    assert code.index("deletionTimestamp") < code.index("--print-manifest")


# ── fix-wave v0.59.0 #10 / R5: convergence over already-written refs ─────────
# (L1 amendment 2026-12-30: the genesis run wrote the mirror's git side BEFORE
# the red object leg — vesmaro/GCW main=1c6212e9, annotated v0.59.0=fa54eb34;
# a fresh build must adopt, never fight the never-move tags)


def _mirror_refs_fixture(tmp_path):
    """A local repository plus a bare mirror carrying the git side of a
    release: main = snapshot commit (public-tree trailer in its message),
    annotated tag with the source-commit trailer — the shape the v0.59.0
    genesis left behind."""
    repo = tmp_path / "conv"
    repo.mkdir()
    gitc(repo, "init", "-q", ".")
    (repo / "f").write_text("content\n", encoding="utf-8")
    gitc(repo, "add", ".")
    gitc(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "rel")
    release = gitc(repo, "rev-parse", "HEAD").strip()
    tree = gitc(repo, "rev-parse", "HEAD^{tree}").strip()
    snap = gitc(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit-tree", tree,
                "-m", f"public: snapshot v8.0.0\n\npublic-tree: {tree}\n").strip()
    body = (f"object {snap}\ntype commit\ntag v8.0.0\ntagger t <t@t> 1760000000 +0000\n\n"
            f"public: release v8.0.0\n\nsource-commit: {release}\n")
    tag_oid = subprocess.run(["git", "mktag"], cwd=str(repo), input=body.encode(),
                             capture_output=True, check=True).stdout.decode().strip()
    bare = tmp_path / "mirror.git"
    subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True)
    gitc(repo, "push", "-q", str(bare), f"{snap}:refs/heads/main")
    gitc(repo, "push", "-q", str(bare), f"{tag_oid}:refs/tags/v8.0.0")
    gitc(repo, "remote", "add", "public", str(bare))
    return repo, bare, snap, tag_oid, release, tree


def _refs_of(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=str(repo), capture_output=True,
                          text=True).stdout


def test_adopt_remote_snapshot_reuses_validated_refs(tmp_path, monkeypatch):
    """R5 happy path: the remote tag validates (annotated, source-commit
    matches, tree equals the freshly computed local tree) → the local
    refs/public-tags/{tag} is re-pointed to the REMOTE tag object, so
    public_mirror.py push sees equal oids on both legs and writes zero refs.
    The remote is read-only throughout (fetch into a scratch ref, explicit
    refspec, --no-tags doctrine — no auto-following stores refs)."""
    repo, bare, snap, tag_oid, release, tree = _mirror_refs_fixture(tmp_path)
    # the fresh local build produced its own snapshot commit: same tree,
    # different oid (the stamp is wall-clock) — what sync writes pre-adopt
    local_snap = gitc(repo, "-c", "user.email=t@t", "-c", "user.name=t",
                      "commit-tree", tree, "-m", "public: fresh local snapshot\n").strip()
    monkeypatch.setattr(mr, "REPO_ROOT", repo)
    got = mr.adopt_remote_snapshot("v8.0.0", release, local_snap)
    assert got == {"snapshot": snap, "tag_oid": tag_oid}
    assert _refs_of(repo, "rev-parse", "refs/public-tags/v8.0.0").strip() == tag_oid
    assert _refs_of(repo, "for-each-ref", "refs/adopt").strip() == ""  # scratch cleaned
    # zero remote writes: the bare still carries exactly the fixture refs
    ls = _refs_of(repo, "ls-remote", str(bare))
    assert f"{snap}\trefs/heads/main" in ls and f"{tag_oid}\trefs/tags/v8.0.0" in ls


def test_adopt_remote_snapshot_foreign_tree_refuses_no_writes(tmp_path, monkeypatch):
    """R5 refusal: the remote tag labels FOREIGN content (tree differs from
    the gated build) → a named Refused, nothing adopted, nothing written —
    sanitize or re-cut under a new version (CR-078)."""
    repo, bare, snap, tag_oid, release, _tree = _mirror_refs_fixture(tmp_path)
    (repo / "other").write_text("drifted\n", encoding="utf-8")
    gitc(repo, "add", ".")
    gitc(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "changed")
    tree2 = gitc(repo, "rev-parse", "HEAD^{tree}").strip()
    local_snap = gitc(repo, "-c", "user.email=t@t", "-c", "user.name=t",
                      "commit-tree", tree2, "-m", "public: fresh local snapshot\n").strip()
    monkeypatch.setattr(mr, "REPO_ROOT", repo)
    try:
        mr.adopt_remote_snapshot("v8.0.0", release, local_snap)
        raise AssertionError("expected Refused on a foreign tree under the tag")
    except mr.Refused as exc:
        assert "labels foreign content" in str(exc) and "CR-078" in str(exc)
    assert _refs_of(repo, "rev-parse", "--verify", "--quiet",
                    "refs/public-tags/v8.0.0").strip() == ""  # nothing adopted
    ls = _refs_of(repo, "ls-remote", str(bare))
    assert f"{tag_oid}\trefs/tags/v8.0.0" in ls  # remote untouched


def test_adopt_remote_snapshot_lightweight_and_source_mismatch_refuse(tmp_path, monkeypatch):
    """A lightweight tag (GitHub auto-created — the documented leak shape) and
    an annotated tag naming ANOTHER release commit both refuse by name; an
    absent tag is the normal first run (None)."""
    repo, bare, snap, tag_oid, release, tree = _mirror_refs_fixture(tmp_path)
    # a second tag: lightweight under v8.1.0, and an annotated v8.2.0 whose
    # source-commit trailer names a foreign release
    gitc(repo, "push", "-q", str(bare), f"{snap}:refs/tags/v8.1.0")
    body = (f"object {snap}\ntype commit\ntag v8.2.0\ntagger t <t@t> 1760000000 +0000\n\n"
            f"public: release v8.2.0\n\nsource-commit: {'e' * 40}\n")
    bad_oid = subprocess.run(["git", "mktag"], cwd=str(repo), input=body.encode(),
                             capture_output=True, check=True).stdout.decode().strip()
    gitc(repo, "push", "-q", str(bare), f"{bad_oid}:refs/tags/v8.2.0")
    local_snap = gitc(repo, "-c", "user.email=t@t", "-c", "user.name=t",
                      "commit-tree", tree, "-m", "public: fresh local snapshot\n").strip()
    monkeypatch.setattr(mr, "REPO_ROOT", repo)
    for tag in ("v8.1.0", "v8.2.0"):
        try:
            mr.adopt_remote_snapshot(tag, release, local_snap)
            raise AssertionError(f"expected Refused for {tag}")
        except mr.Refused as exc:
            assert "labels foreign content" in str(exc)
    assert mr.adopt_remote_snapshot("v7.0.0", release, local_snap) is None


def test_build_adopts_remote_snapshot_on_fresh_sync(tmp_path, monkeypatch):
    """R5 wiring: after sync re-paid the gates, the fresh-build branch of
    do_build validates+adopts — the state carries the REMOTE snapshot and the
    truth record names the adoption (the publish leg then skips the refs)."""
    monkeypatch.setattr(mr, "private_precheck", lambda *a: None)
    seq = iter([None, {"snapshot": "a" * 40, "source_commit": "r" * 40}])
    monkeypatch.setattr(mr, "snapshot_tag_state", lambda tag: next(seq))
    seen = []

    def fake_adopt(tag, source, local):
        seen.append((tag, source, local))
        return {"snapshot": "d" * 40, "tag_oid": "e" * 40}

    monkeypatch.setattr(mr, "adopt_remote_snapshot", fake_adopt)
    monkeypatch.setattr(mr, "check_content_in_snapshot", lambda *a: None)

    def fake_run(cmd, check=True):
        c = [str(x) for x in cmd]
        if "prepare_payload.sh" in c[1]:
            Path(c[c.index("--out") + 1]).mkdir(parents=True, exist_ok=True)
        return subprocess.CompletedProcess(c, 0, "", "")

    monkeypatch.setattr(mr, "run", fake_run)
    state = mr.do_build(_build_ns(tmp_path), "r" * 40)
    assert seen == [("v9.9.9", "r" * 40, "a" * 40)]
    assert state["snapshot"] == "d" * 40          # the REMOTE snapshot rides on
    assert "remote-ref-adopted" in state["gate_selftest"]
    assert state["source_commit"] == "r" * 40

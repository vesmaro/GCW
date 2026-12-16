"""Upstream watch tests (sync S4): N4 statuses, exit semantics, honest
degradation, provenance resolvers, card drafts.

Fixtures are temporary vendor-state roots and a temporary jtm dev repo
(never the live environment); the network is a stub fetcher. Every N4
status (СОШЛОСЬ / АПСТРИМ ВПЕРЕДИ ХАБА / ХАБ ВПЕРЕДИ АПСТРИМА / UNKNOWN /
ERROR), every exit code (0/1/2/3) with the drift>degradation priority,
the preflight resolvers (git-config, market-clone README), the token-in-
header regression (F6), the card emission contract and the engine-root
leak guard are pinned here.
"""
from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from installer import drift_board as db
from installer import upstream_watch as uw
from installer.profiles import zcode_plugin  # SY-10: the ONLY version bridge


# ── fixtures / helpers ───────────────────────────────────────────────────────

DEFAULT_HUB_VERSIONS = {"bathys": "0.15.0", "jira-tempo-mcp": "0.9.0", "vesma": "6.22.0"}
UPSTREAM_REPOS = {
    "bathys": "Korrnals/bathys",
    "jira-tempo-mcp": "Korrnals/jira-tempo-mcp",
    "vesma": "vesmaro/vesma",
}
BATHYS_README = (
    "# Bathys Deep Research\n"
    "powered by [Bathys](https://github.com/Korrnals/bathys) (PyPI package `bathys`)\n"
    "hub page: https://github.com/Korrnals/agent-plugins/tree/main/plugins/bathys/zcode\n"
    "curl -fsSL https://raw.githubusercontent.com/Korrnals/bathys/main/install.sh | bash\n"
)


def _iso_hours_ago(hours: float) -> str:
    stamp = datetime.now(timezone.utc) - timedelta(hours=hours)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def make_state_root(
    tmp_path: Path,
    hub_versions: dict[str, str] | None = None,
    *,
    marketplace_raw: str | None = None,
    bathys_readme: str | None = BATHYS_README,
    shallow: bool = True,
) -> Path:
    """A fake vendor plugin-state root: the agent-plugins clone with the
    three hub entries, its .git (origin/HEAD/shallow), known_marketplaces,
    and the bathys zcode instance README (the resolver fact-base)."""
    root = tmp_path / "plugins-state"
    clone = root / "marketplaces" / "agent-plugins"
    git_dir = clone / ".git"
    (git_dir / "refs" / "heads").mkdir(parents=True)
    versions = hub_versions or DEFAULT_HUB_VERSIONS
    if marketplace_raw is None:
        entries = [
            {"name": name, "version": version, "source": f"./plugins/{name}/zcode"}
            for name, version in versions.items()
        ]
        marketplace_raw = json.dumps({"name": "agent-plugins", "plugins": entries})
    (clone / "marketplace.json").write_text(marketplace_raw, encoding="utf-8")
    (git_dir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (git_dir / "refs" / "heads" / "main").write_text("b" * 40 + "\n", encoding="utf-8")
    (git_dir / "config").write_text(
        '[remote "origin"]\n\turl = https://github.com/Korrnals/agent-plugins.git\n',
        encoding="utf-8",
    )
    if shallow:
        (git_dir / "shallow").touch()
    (root / "known_marketplaces.json").write_text(
        json.dumps({"marketplaces": [{"id": "agent-plugins", "lastUpdated": _iso_hours_ago(2.0)}]}),
        encoding="utf-8",
    )
    instance = clone / "plugins" / "bathys" / "zcode" / ".zcode-plugin"
    instance.mkdir(parents=True)
    if bathys_readme is not None:
        (instance.parent / "README.md").write_text(bathys_readme, encoding="utf-8")
    (instance / "plugin.json").write_text(
        json.dumps({"name": "bathys", "version": "0.15.0", "author": {"name": "Korrnals"}}),
        encoding="utf-8",
    )
    return root


def make_jtm_git_repo(tmp_path: Path, remote_url: str) -> Path:
    """A temporary jtm dev repo with a pinned origin (real git, tmp only)."""
    repo = tmp_path / "jira-tempo-mcp"
    repo.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(repo), "remote", "add", "origin", remote_url],
        check=True,
        capture_output=True,
    )
    return repo


def stub_fetch(responses: dict[str, object] | None = None, *, fail: bool = False):
    """A fetch_json stub: canned payloads per URL substring, or raising."""

    def fetch(url: str) -> object:
        if fail:
            raise ConnectionError("network down (stub)")
        for needle, payload in (responses or {}).items():
            if needle in url:
                if isinstance(payload, Exception):
                    raise payload
                return payload
        raise AssertionError(f"stub fetch got unexpected url: {url}")

    return fetch


def upstream_responses(**versions: str) -> dict[str, object]:
    """releases/latest payloads for the given {upstream_key: version}."""
    return {
        f"https://api.github.com/repos/{UPSTREAM_REPOS[key]}/releases/latest": {"tag_name": f"v{version}"}
        for key, version in versions.items()
    }


@pytest.fixture
def stub_jtm(monkeypatch):
    """Board-level jtm resolver stub (the real resolver is covered by its
    own tests — no git subprocesses inside board tests)."""

    def fake(dev_repo: Path) -> tuple[str | None, str]:
        return "Korrnals/jira-tempo-mcp", f"git config stub → Korrnals/jira-tempo-mcp ({dev_repo})"

    monkeypatch.setattr(uw, "resolve_jtm_repo", fake)


def row_of(rows: list[uw.Row], surface_prefix: str) -> uw.Row:
    return next(row for row in rows if row.surface.startswith(surface_prefix))


# ── reuse pins (same-package reuse, not duplication) ─────────────────────────


def test_reuse_same_package_not_duplicates():
    """The wave pattern: shared helpers are imported from drift_board /
    the S2 profile — never re-implemented locally."""
    assert uw._load_strict is db._load_strict
    assert uw.fetch_json_urllib is db.fetch_json_urllib
    assert uw._github_token is db._github_token
    assert uw.Row is db.Row
    assert uw._clone_head is db._clone_head
    assert uw._clone_freshness is db._clone_freshness
    assert uw.MARKETPLACE_ID == db.MARKETPLACE_ID
    assert uw.normalize_version is zcode_plugin.normalize_version
    assert uw._version_key is zcode_plugin._version_key
    assert uw._mask is zcode_plugin._mask


# ── token rides header, never URL (F6 regression) ────────────────────────────


def test_github_token_rides_header_never_url(monkeypatch):
    """F6 regression: the default fetcher carries the token in the
    Authorization header ONLY — never in the URL, never in the output."""
    import urllib.request

    token = "ghs_test_token_do_not_leak_1234567890"
    seen: dict = {}

    class _FakeResponse:
        def __init__(self, payload: bytes) -> None:
            self._payload = payload

        def read(self) -> bytes:
            return self._payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(request, timeout=None):
        seen["url"] = request.full_url
        seen["headers"] = {key.lower(): value for key, value in request.header_items()}
        return _FakeResponse(json.dumps({"tag_name": "v0.15.0"}).encode())

    monkeypatch.setenv("GCW_RELEASE_TOKEN", token)
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    result = uw.read_upstream("Korrnals/bathys")
    assert result["version"] == "0.15.0"
    assert seen["headers"].get("authorization") == f"Bearer {token}"
    assert token not in seen["url"]
    assert token not in repr(result)


def test_anonymous_request_carries_no_authorization_header(monkeypatch):
    """Anonymous access is legitimate for public repos — no token, no
    Authorization header at all."""
    import urllib.request

    seen: dict = {}

    class _FakeResponse:
        payload = json.dumps({"tag_name": "v6.22.0"}).encode()

        def read(self) -> bytes:
            return self.payload

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(request, timeout=None):
        seen["headers"] = {key.lower(): value for key, value in request.header_items()}
        return _FakeResponse()

    monkeypatch.delenv("GCW_RELEASE_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    result = uw.read_upstream("vesmaro/vesma")
    assert result["version"] == "6.22.0"
    assert "authorization" not in seen["headers"]


# ── UPSTREAM surface honesty (UNKNOWN vs ERROR) ──────────────────────────────


def test_upstream_http_error_is_unknown_with_token_hint():
    """A private/unreachable repo is an honest UNKNOWN naming the token
    channel (the secret itself never appears anywhere)."""
    fetch = stub_fetch(fail=True)
    result = uw.read_upstream("Korrnals/bathys", fetch)
    assert result["status"] == uw.ST_UNKNOWN
    assert result["version"] is None
    assert "GCW_RELEASE_TOKEN" in result["detail"]


def test_upstream_non_dict_payload_is_error():
    result = uw.read_upstream("Korrnals/bathys", stub_fetch({"releases/latest": {"status": "oops"}}))
    assert result["status"] == uw.ST_ERROR
    assert "payload" in result["detail"]


def test_upstream_missing_tag_name_is_error():
    result = uw.read_upstream("Korrnals/bathys", stub_fetch({"releases/latest": {"name": "no tag"}}))
    assert result["status"] == uw.ST_ERROR


def test_upstream_unnormalizable_tag_is_error():
    """SY-10 fail-closed: a tag the bridge refuses is an ERROR row, never
    a faked comparison."""
    result = uw.read_upstream("Korrnals/bathys", stub_fetch({"releases/latest": {"tag_name": "0.16"}}))
    assert result["status"] == uw.ST_ERROR
    assert "SY-10" in result["detail"]


# ── pinned registry + preflight resolvers (provenance, no guessing) ──────────


def test_registry_pins_three_upstreams_with_provenance():
    pins = {pin.key: pin for pin in uw.UPSTREAM_REGISTRY}
    assert set(pins) == {"bathys", "jira-tempo-mcp", "vesma"}
    assert pins["vesma"].repo == "vesmaro/vesma"
    assert pins["vesma"].resolver == "pinned"
    assert "AGENTS.md" in pins["vesma"].provenance
    assert pins["bathys"].resolver == "market-clone-readme"
    assert pins["jira-tempo-mcp"].resolver == "git-config"


def test_jtm_resolver_from_git_config(tmp_path):
    repo = make_jtm_git_repo(tmp_path, "https://github.com/Korrnals/jira-tempo-mcp.git")
    got, provenance = uw.resolve_jtm_repo(repo)
    assert got == "Korrnals/jira-tempo-mcp"
    assert str(repo) in provenance
    assert got in provenance


def test_github_repo_from_url_forms():
    assert uw._github_repo_from_url("git@github.com:Korrnals/jira-tempo-mcp.git") == "Korrnals/jira-tempo-mcp"
    assert uw._github_repo_from_url("https://user:pass@github.com/Korrnals/bathys/") == "Korrnals/bathys"
    assert uw._github_repo_from_url("https://gitlab.com/korrnals/x.git") is None
    assert uw._github_repo_from_url("not a remote at all") is None


def test_jtm_resolver_non_github_remote_is_unknown_and_masked(tmp_path):
    """A non-GitHub remote degrades to UNKNOWN (never a guess), and a
    credential-bearing URL is masked before it reaches the provenance
    line (CR-055)."""
    repo = make_jtm_git_repo(tmp_path, "https://user:sup3rsecret@gitlab.example.com/korrnals/x.git")
    got, provenance = uw.resolve_jtm_repo(repo)
    assert got is None
    assert "однозначного owner/repo" in provenance
    assert "sup3rsecret" not in provenance


def test_jtm_resolver_missing_path_is_unknown():
    got, provenance = uw.resolve_jtm_repo(Path("/nonexistent/jira-tempo-mcp"))
    assert got is None
    assert "путь отсутствует" in provenance


def test_bathys_resolver_from_clone_readme(tmp_path):
    instance = tmp_path / "bathys" / "zcode"
    instance.mkdir(parents=True)
    (instance / "README.md").write_text(BATHYS_README, encoding="utf-8")
    got, provenance = uw.resolve_bathys_repo(instance, "Korrnals/agent-plugins")
    assert got == "Korrnals/bathys"
    assert got in provenance


def test_bathys_resolver_hub_only_links_is_unknown(tmp_path):
    """Only hub self-references in the fact-base → honest UNKNOWN, no
    guessed upstream (the hub is not an upstream)."""
    instance = tmp_path / "bathys" / "zcode"
    instance.mkdir(parents=True)
    (instance / "README.md").write_text(
        "hub page: https://github.com/Korrnals/agent-plugins/tree/main/plugins/bathys/zcode\n",
        encoding="utf-8",
    )
    got, provenance = uw.resolve_bathys_repo(instance, "Korrnals/agent-plugins")
    assert got is None
    assert "однозначных ссылок" in provenance


def test_bathys_resolver_ambiguous_is_unknown(tmp_path):
    instance = tmp_path / "bathys" / "zcode"
    instance.mkdir(parents=True)
    (instance / "README.md").write_text(
        "see https://github.com/Korrnals/bathys and https://github.com/Other/repo2\n",
        encoding="utf-8",
    )
    got, provenance = uw.resolve_bathys_repo(instance, "Korrnals/agent-plugins")
    assert got is None
    assert "неоднозначно" in provenance
    assert "Other/repo2" in provenance


def test_bathys_resolver_missing_instance_is_unknown(tmp_path):
    got, provenance = uw.resolve_bathys_repo(tmp_path / "missing", None)
    assert got is None
    assert "каталог инстанса отсутствует" in provenance


def test_bathys_resolver_unreadable_readme_is_unknown(tmp_path):
    """W3-F3: exists() passed but the read fails (rights/race) — honest
    UNKNOWN degradation naming the unreadable file and the fault type,
    never a crash through resolve_registry (the sibling resolvers'
    contract: any resolver failure degrades, doesn't crash)."""
    instance = tmp_path / "bathys" / "zcode"
    instance.mkdir(parents=True)
    (instance / "README.md").mkdir()  # exists() → True; read_text → IsADirectoryError (OSError)
    got, provenance = uw.resolve_bathys_repo(instance, "Korrnals/agent-plugins")
    assert got is None
    assert "README.md нечитаем" in provenance
    assert "IsADirectoryError" in provenance


def test_resolve_registry_caches_resolutions_with_provenance(tmp_path):
    """The built registry caches the preflight resolutions: bathys from
    the clone README, jtm from git config, vesma pinned — each with its
    own provenance line, registry order preserved."""
    root = make_state_root(tmp_path)
    jtm_repo = make_jtm_git_repo(tmp_path, "https://github.com/Korrnals/jira-tempo-mcp.git")
    resolved = uw.resolve_registry(root, jtm_repo)
    assert [r.key for r in resolved] == [p.key for p in uw.UPSTREAM_REGISTRY]
    by_key = {r.key: r for r in resolved}
    assert by_key["bathys"].repo == "Korrnals/bathys"
    assert "→" in by_key["bathys"].provenance
    assert by_key["jira-tempo-mcp"].repo == "Korrnals/jira-tempo-mcp"
    assert by_key["vesma"].repo == "vesmaro/vesma"
    assert by_key["vesma"].provenance == uw.VESMA_PROVENANCE


# ── HUB surface (three marketplace.json entries) ─────────────────────────────


def test_hub_reader_three_entries(tmp_path):
    root = make_state_root(tmp_path)
    hub_map = uw.read_hub_versions(root / "marketplaces" / "agent-plugins")
    assert set(hub_map) == {"bathys", "jira-tempo-mcp", "vesma"}
    assert hub_map["bathys"]["version"] == "0.15.0"
    assert hub_map["jira-tempo-mcp"]["version"] == "0.9.0"
    assert hub_map["vesma"]["version"] == "6.22.0"
    assert all(hub_map[name]["status"] == uw.ST_OK for name in hub_map)


def test_hub_reader_missing_entry_is_error_only_for_it(tmp_path):
    root = make_state_root(tmp_path, {"bathys": "0.15.0", "jira-tempo-mcp": "0.9.0"})
    hub_map = uw.read_hub_versions(root / "marketplaces" / "agent-plugins")
    assert hub_map["vesma"]["status"] == uw.ST_ERROR
    assert "отсутствует" in hub_map["vesma"]["detail"]
    assert hub_map["bathys"]["status"] == uw.ST_OK


def test_hub_reader_broken_json_is_error_for_all(tmp_path):
    root = make_state_root(tmp_path, marketplace_raw="{not json at all")
    hub_map = uw.read_hub_versions(root / "marketplaces" / "agent-plugins")
    assert all(hub_map[name]["status"] == uw.ST_ERROR for name in hub_map)


def test_hub_reader_duplicate_keys_is_error_for_all(tmp_path):
    root = make_state_root(
        tmp_path,
        marketplace_raw='{"name": "agent-plugins", "plugins": [], "plugins": []}',
    )
    hub_map = uw.read_hub_versions(root / "marketplaces" / "agent-plugins")
    assert all(hub_map[name]["status"] == uw.ST_ERROR for name in hub_map)


def test_hub_reader_missing_file_is_unknown_for_all(tmp_path):
    hub_map = uw.read_hub_versions(tmp_path / "no-such-clone")
    assert all(hub_map[name]["status"] == uw.ST_UNKNOWN for name in hub_map)


def test_hub_reader_unnormalizable_version_is_error_fail_closed(tmp_path):
    """SY-10: a hub version like 1.2 refuses the bridge → ERROR for that
    entry, the other entries stay comparable."""
    root = make_state_root(tmp_path, {"bathys": "0.15.0", "jira-tempo-mcp": "1.2", "vesma": "6.22.0"})
    hub_map = uw.read_hub_versions(root / "marketplaces" / "agent-plugins")
    assert hub_map["jira-tempo-mcp"]["status"] == uw.ST_ERROR
    assert "SY-10" in hub_map["jira-tempo-mcp"]["detail"]
    assert hub_map["bathys"]["status"] == uw.ST_OK


# ── N4 status matrix (ratified statuses, one leg at a time) ──────────────────


def test_converged_leg_is_soshlos_exit_0(tmp_path, stub_jtm):
    root = make_state_root(tmp_path)
    rows, code, cards = uw.build_board(root, fetch_json=stub_fetch(upstream_responses(**DEFAULT_HUB_VERSIONS)))
    bathys = row_of(rows, "UPSTREAM/HUB (bathys)")
    assert bathys.status == uw.ST_CONVERGED
    assert bathys.version == "0.15.0"
    assert code == uw.EXIT_OK
    assert cards == ""


def test_upstream_ahead_is_drift_exit_1(tmp_path, stub_jtm):
    root = make_state_root(tmp_path)
    rows, code, cards = uw.build_board(
        root, fetch_json=stub_fetch(upstream_responses(bathys="0.16.0", **{"jira-tempo-mcp": "0.9.0", "vesma": "6.22.0"}))
    )
    bathys = row_of(rows, "UPSTREAM/HUB (bathys)")
    assert bathys.status == uw.ST_UPSTREAM_AHEAD
    assert "0.16.0" in bathys.version and "0.15.0" in bathys.version
    assert "карточка" in bathys.detail
    assert code == uw.EXIT_DRIFT


def test_numeric_not_lexicographic_direction(tmp_path, stub_jtm):
    """0.100.0 > 0.52.0 numerically — the F-1 comparator must keep the
    drift direction (lexicographic would wrongly read hub-ahead)."""
    root = make_state_root(tmp_path, {"bathys": "0.52.0", "jira-tempo-mcp": "0.9.0", "vesma": "6.22.0"})
    rows, code, _ = uw.build_board(
        root, fetch_json=stub_fetch(upstream_responses(bathys="0.100.0", **{"jira-tempo-mcp": "0.9.0", "vesma": "6.22.0"}))
    )
    assert row_of(rows, "UPSTREAM/HUB (bathys)").status == uw.ST_UPSTREAM_AHEAD
    assert code == uw.EXIT_DRIFT


def test_hub_ahead_is_informational_exit_neutral(tmp_path, stub_jtm):
    """Hub hotfixes are legitimate — NOT drift: informational line, the
    exit stays green when every comparable leg is converged/neutral."""
    root = make_state_root(tmp_path, {"bathys": "0.15.1", "jira-tempo-mcp": "0.9.0", "vesma": "6.22.0"})
    rows, code, cards = uw.build_board(
        root, fetch_json=stub_fetch(upstream_responses(**{"jira-tempo-mcp": "0.9.0", "vesma": "6.22.0", "bathys": "0.15.0"}))
    )
    bathys = row_of(rows, "UPSTREAM/HUB (bathys)")
    assert bathys.status == uw.ST_HUB_AHEAD
    assert bathys.informational is True
    assert "НЕ дрейф" in bathys.detail
    assert code == uw.EXIT_OK
    assert cards == ""


def test_unresolved_repo_is_unknown_exit_2(tmp_path, stub_jtm, monkeypatch):
    """An unresolvable upstream stays UNKNOWN (honest degradation) — the
    registry never guesses a repo."""
    root = make_state_root(tmp_path)

    def unresolved(instance_dir, hub_repo=None):
        return None, "README/plugin.json zcode-инстанса клона маркета (plugins/bathys/zcode) — однозначных ссылок нет"

    monkeypatch.setattr(uw, "resolve_bathys_repo", unresolved)
    rows, code, _ = uw.build_board(root, fetch_json=stub_fetch(upstream_responses(**DEFAULT_HUB_VERSIONS)))
    bathys = row_of(rows, "UPSTREAM/HUB (bathys)")
    assert bathys.status == uw.ST_UNKNOWN
    assert "repo не резолвлен" in bathys.detail
    assert code == uw.EXIT_DEGRADED


def test_network_down_is_unknown_exit_2_not_crash(tmp_path, stub_jtm):
    root = make_state_root(tmp_path)
    rows, code, _ = uw.build_board(root, fetch_json=stub_fetch(fail=True))
    upstream_rows = [row for row in rows if row.surface.startswith("UPSTREAM/HUB")]
    assert len(upstream_rows) == 3
    assert all(row.status == uw.ST_UNKNOWN for row in upstream_rows)
    assert code == uw.EXIT_DEGRADED


def test_hub_surface_error_is_error_rows_exit_2(tmp_path, stub_jtm):
    root = make_state_root(tmp_path, marketplace_raw="{broken")
    rows, code, _ = uw.build_board(root, fetch_json=stub_fetch(upstream_responses(**DEFAULT_HUB_VERSIONS)))
    bathys = row_of(rows, "UPSTREAM/HUB (bathys)")
    assert bathys.status == uw.ST_ERROR
    assert code == uw.EXIT_DEGRADED


def test_clone_metadata_row_is_informational(tmp_path, stub_jtm):
    """Freshness/HEAD/shallow are clone-level facts on a separate
    informational row — never part of the exit aggregation."""
    root = make_state_root(tmp_path)
    rows, _, _ = uw.build_board(root, fetch_json=stub_fetch(upstream_responses(**DEFAULT_HUB_VERSIONS)))
    clone_row = row_of(rows, "HUB-клон")
    assert clone_row.informational is True
    assert "клон обновлён" in clone_row.detail
    assert "shallow" in clone_row.detail
    assert "HEAD" in clone_row.detail


# ── exit matrix: priority drift > degradation > green ────────────────────────


def test_drift_beats_degradation(tmp_path, stub_jtm):
    """One drifting leg + one degraded leg → exit 1 (drift wins), the
    UNKNOWN leg stays visible as its own row."""
    root = make_state_root(tmp_path)
    responses = upstream_responses(bathys="0.16.0", **{"jira-tempo-mcp": "0.9.0", "vesma": "6.22.0"})
    responses["https://api.github.com/repos/vesmaro/vesma/releases/latest"] = ConnectionError("down")
    rows, code, _ = uw.build_board(root, fetch_json=stub_fetch(responses))
    assert row_of(rows, "UPSTREAM/HUB (bathys)").status == uw.ST_UPSTREAM_AHEAD
    assert row_of(rows, "UPSTREAM/HUB (vesma)").status == uw.ST_UNKNOWN
    assert code == uw.EXIT_DRIFT


def test_crash_net_exit_3(tmp_path, monkeypatch):
    """A crash never reads as drift or green: exit 3, «не вердикт» on
    stderr."""
    def broken(*args, **kwargs):
        raise RuntimeError("internal explosion (stub)")

    monkeypatch.setattr(uw, "build_board", broken)
    code = uw.main(["--state-root", str(tmp_path)])
    assert code == uw.EXIT_CRASH


def test_broken_pipe_on_output_is_crash_class(tmp_path, stub_jtm, monkeypatch, capsys):
    """F3 lesson: the OUTPUT is under the same net — a BrokenPipeError
    must exit 3, never machine-readable drift."""
    root = make_state_root(tmp_path)

    def broken_render(rows, exit_code):
        raise BrokenPipeError("reader closed the pipe")

    monkeypatch.setattr(uw, "render", broken_render)
    code = uw.main(["--state-root", str(root)])
    assert code == uw.EXIT_CRASH
    assert "не вердикт" in capsys.readouterr().err


def test_usage_error_exits_2():
    """Argparse usage errors land on exit 2 natively — the same
    «нет вердикта» contract for automations (board parity)."""
    with pytest.raises(SystemExit) as excinfo:
        uw.main(["--no-such-flag"])
    assert excinfo.value.code == 2


# ── card drafts (v1 = notification; filing is outside the module) ────────────


def test_card_on_drift_contains_versions_repo_and_checklist(tmp_path, stub_jtm):
    root = make_state_root(tmp_path)
    _, code, cards = uw.build_board(
        root, fetch_json=stub_fetch(upstream_responses(bathys="0.16.0", **{"jira-tempo-mcp": "0.9.0", "vesma": "6.22.0"}))
    )
    assert code == uw.EXIT_DRIFT
    assert "Карточка трекера (черновик" in cards
    assert "upstream-drift: bathys" in cards
    assert "0.16.0" in cards and "0.15.0" in cards
    assert "Korrnals/bathys" in cards
    assert "title:" in cards and "tags:" in cards and "content:" in cards
    assert "перенести zcode-конверсии в апстрим, либо принять хаб-вариант как канон канала" in cards
    assert uw.CARD_DECISION_CONVERSIONS in cards


def test_jtm_card_carries_inventory_mark(tmp_path, stub_jtm):
    root = make_state_root(tmp_path)
    _, _, cards = uw.build_board(
        root,
        fetch_json=stub_fetch(
            upstream_responses(**{"jira-tempo-mcp": "0.10.0", "bathys": "0.15.0", "vesma": "6.22.0"})
        ),
    )
    assert "jira-tempo-mcp" in cards
    assert uw.CARD_JTM_INVENTORY in cards
    assert "инвентарь-сверка" in cards


def test_bathys_card_has_no_inventory_mark(tmp_path, stub_jtm):
    """The inventory mark is jtm-specific (card c939b6d2) — a bathys-only
    drift must not carry it."""
    root = make_state_root(tmp_path)
    _, _, cards = uw.build_board(
        root,
        fetch_json=stub_fetch(upstream_responses(bathys="0.16.0", **{"jira-tempo-mcp": "0.9.0", "vesma": "6.22.0"})),
    )
    assert "bathys" in cards
    assert uw.CARD_JTM_INVENTORY not in cards


def test_two_drift_legs_produce_two_cards(tmp_path, stub_jtm):
    root = make_state_root(tmp_path)
    _, _, cards = uw.build_board(
        root,
        fetch_json=stub_fetch(upstream_responses(bathys="0.16.0", **{"jira-tempo-mcp": "0.10.0", "vesma": "6.22.0"})),
    )
    assert cards.count("### Карточка трекера") == 2


def test_emit_card_writes_file(tmp_path, stub_jtm, monkeypatch, capsys):
    """--emit-card PATH: the automation layer gets the SAME card text in
    a file; stdout still carries the section (v1 = notification)."""
    root = make_state_root(tmp_path)
    responses = upstream_responses(bathys="0.16.0", **{"jira-tempo-mcp": "0.9.0", "vesma": "6.22.0"})
    monkeypatch.setattr(uw, "fetch_json_urllib", stub_fetch(responses))
    card_path = tmp_path / "card-draft.txt"
    code = uw.main(["--state-root", str(root), "--emit-card", str(card_path)])
    assert code == uw.EXIT_DRIFT
    written = card_path.read_text(encoding="utf-8")
    assert "Карточка трекера (черновик" in written
    assert "0.16.0" in written
    out = capsys.readouterr().out
    assert "Карточка трекера (черновик" in out


def test_emit_card_without_drift_creates_no_file(tmp_path, stub_jtm, monkeypatch, capsys):
    root = make_state_root(tmp_path)
    monkeypatch.setattr(uw, "fetch_json_urllib", stub_fetch(upstream_responses(**DEFAULT_HUB_VERSIONS)))
    card_path = tmp_path / "should-not-exist.txt"
    code = uw.main(["--state-root", str(root), "--emit-card", str(card_path)])
    assert code == uw.EXIT_OK
    assert not card_path.exists()
    assert "карточка не эмится" in capsys.readouterr().out


def test_json_emit_card_without_drift_stdout_is_pure_json(tmp_path, stub_jtm, monkeypatch, capsys):
    """W3-F4: --json + --emit-card with no drift — stdout stays pure JSON
    (json.loads-able, no trailing human line): the «карточка не эмится»
    note is suppressed under --json; the payload's ``cards: ""`` already
    states the no-card fact to a machine consumer. Human mode keeps the
    note (the test above pins it)."""
    root = make_state_root(tmp_path)
    monkeypatch.setattr(uw, "fetch_json_urllib", stub_fetch(upstream_responses(**DEFAULT_HUB_VERSIONS)))
    card_path = tmp_path / "should-not-exist.json"
    code = uw.main(["--state-root", str(root), "--json", "--emit-card", str(card_path)])
    out = capsys.readouterr().out
    assert code == uw.EXIT_OK
    payload = json.loads(out)  # THE pin: nothing after the JSON payload
    assert payload["exit_code"] == 0 and payload["cards"] == ""
    assert "карточка не эмится" not in out
    assert not card_path.exists()


# ── engine-root leak guard (S3 §3.6 lesson) ──────────────────────────────────


def test_default_state_root_is_vendor_root_not_engine(tmp_path, monkeypatch):
    """The default state root is the VENDOR root (~/.zcode/cli/plugins);
    the engine's root (~/.gcw / $GCW_STATE_ROOT) must never leak here."""
    seen: dict = {}

    def fake_build_board(state_root, jtm_dev_repo, **kwargs):
        seen["state_root"] = state_root
        seen["jtm_dev_repo"] = jtm_dev_repo
        return [], uw.EXIT_OK, ""

    monkeypatch.setattr(uw, "build_board", fake_build_board)
    code = uw.main([])
    assert code == uw.EXIT_OK
    vendor_root = Path.home() / ".zcode/cli/plugins"
    assert seen["state_root"] == vendor_root
    assert ".gcw" not in str(seen["state_root"])
    assert seen["state_root"] != zcode_plugin.default_state_root()
    # the explicit --state-root wins over the default
    code = uw.main(["--state-root", str(tmp_path)])
    assert code == uw.EXIT_OK
    assert seen["state_root"] == tmp_path


# ── JSON output smoke ────────────────────────────────────────────────────────


def test_json_output_smoke(tmp_path, stub_jtm, monkeypatch, capsys):
    root = make_state_root(tmp_path)
    monkeypatch.setattr(uw, "fetch_json_urllib", stub_fetch(upstream_responses(**DEFAULT_HUB_VERSIONS)))
    code = uw.main(["--state-root", str(root), "--json"])
    assert code == uw.EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert payload["exit_code"] == 0
    assert payload["cards"] == ""
    assert len(payload["rows"]) == 4  # clone metadata + three legs
    assert {row["surface"] for row in payload["rows"] if row["surface"].startswith("UPSTREAM/HUB")} == {
        "UPSTREAM/HUB (bathys)",
        "UPSTREAM/HUB (jira-tempo-mcp)",
        "UPSTREAM/HUB (vesma)",
    }

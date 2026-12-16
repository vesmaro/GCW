"""Drift board tests (sync S3): SY-12 statuses, exit semantics, honest degradation.

Fixtures are temporary vendor-state roots (never the live environment);
network is a stub fetcher. Every status of the SY-12 table, every exit code
(0/1/2/3), and the degradations (no network, broken JSON, malformed version)
are pinned here.
"""
from __future__ import annotations

import base64
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from installer import drift_board as db
from installer.profiles import zcode_plugin  # SY-10: the ONLY version bridge


RELEASE_VERSION = "0.53.0"


# ── fixtures ─────────────────────────────────────────────────────────────────


def _iso_hours_ago(hours: float) -> str:
    stamp = datetime.now(timezone.utc) - timedelta(hours=hours)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def make_state_root(
    tmp_path: Path,
    *,
    hub_version: str = RELEASE_VERSION,
    installed_version: str = RELEASE_VERSION,
    cache_versions: tuple[str, ...] = (RELEASE_VERSION,),
    install_path_version: str | None = None,
    clone_head: str = "a" * 40,
    shallow: bool = True,
    marketplace_raw: str | None = None,
    installed_raw: str | None = None,
    with_known_marketplaces: bool = True,
    last_updated_hours: float = 2.0,
) -> Path:
    """A fake vendor plugin-state root (read-only fixture, never live)."""
    root = tmp_path / "plugins-state"
    clone = root / "marketplaces" / "agent-plugins"
    clone.mkdir(parents=True)
    if marketplace_raw is None:
        marketplace_raw = json.dumps(
            {
                "name": "agent-plugins",
                "plugins": [
                    {"name": "gcw", "version": hub_version, "source": "./plugins/gcw/zcode"},
                    {"name": "vesma", "version": "6.22.0", "source": "./plugins/vesma/zcode"},
                ],
            }
        )
    (clone / "marketplace.json").write_text(marketplace_raw, encoding="utf-8")
    git_dir = clone / ".git"
    (git_dir / "refs" / "heads").mkdir(parents=True)
    (git_dir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (git_dir / "refs" / "heads" / "main").write_text(clone_head + "\n", encoding="utf-8")
    if shallow:
        (git_dir / "shallow").write_text(clone_head + "\n", encoding="utf-8")
    if with_known_marketplaces:
        (root / "known_marketplaces.json").write_text(
            json.dumps(
                {
                    "marketplaces": [
                        {
                            "id": "agent-plugins",
                            "name": "agent-plugins",
                            "lastUpdated": _iso_hours_ago(last_updated_hours),
                            "pluginCount": 6,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
    if installed_raw is None:
        install_version = install_path_version or installed_version
        installed_raw = json.dumps(
            {
                "plugins": [
                    {
                        "id": "gcw@agent-plugins",
                        "name": "gcw",
                        "marketplace": "agent-plugins",
                        "version": installed_version,
                        "installPath": str(root / "cache/agent-plugins/gcw" / install_version),
                        "installedAt": _iso_hours_ago(48.0),
                        "updatedAt": _iso_hours_ago(1.0),
                        "scope": "user",
                    }
                ]
            }
        )
    (root / "installed_plugins.json").write_text(installed_raw, encoding="utf-8")
    cache = root / "cache" / "agent-plugins" / "gcw"
    cache.mkdir(parents=True)
    for version in cache_versions:
        (cache / version).mkdir()
    return root


def stub_fetch(responses: dict[str, object] | None = None, *, fail: bool = False):
    """A fetch_json stub: canned responses per URL substring, or raising."""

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


def release_payload(version: str, extra_versions: tuple[str, ...] = ()) -> dict:
    tags = [f"v{version}", *(f"v{v}" for v in extra_versions)]
    return {
        "https://api.github.com/repos/Korrnals/GCW/releases/latest": {
            "tag_name": f"v{version}", "name": f"GCW v{version}",
        },
        "https://api.github.com/repos/Korrnals/GCW/releases?per_page=100": [
            {"tag_name": tag} for tag in tags
        ],
        "https://api.github.com/repos/Korrnals/vscode-plugins": {
            "content": base64.b64encode(
                json.dumps({"name": "gcw", "version": version}).encode()
            ).decode(),
        },
    }


def row_of(rows: list[db.Row], surface_prefix: str) -> db.Row:
    return next(row for row in rows if row.surface.startswith(surface_prefix))


# ── SY-10 reuse pin ──────────────────────────────────────────────────────────


def test_normalize_version_is_the_s2_bridge_not_a_duplicate():
    """SY-10 + F4: the board reuses the S2 profile's normalize_version AND
    the F-1 numeric comparator (_version_key) — no local duplicates."""
    assert db.normalize_version is zcode_plugin.normalize_version
    assert db._version_key is zcode_plugin._version_key


# ── status table (SY-12) ─────────────────────────────────────────────────────


def test_green_chain_exit_zero(tmp_path):
    root = make_state_root(tmp_path, cache_versions=("0.52.0", RELEASE_VERSION))
    rows, code = db.build_board(root, fetch_json=stub_fetch(release_payload(RELEASE_VERSION)))
    assert row_of(rows, "REPO").status == db.ST_OK
    assert row_of(rows, "REPO").version == RELEASE_VERSION
    assert row_of(rows, "HUB").status == db.ST_GREEN
    assert row_of(rows, "CACHE").status == db.ST_GREEN
    # exactly active + N-1 → no hygiene row
    assert not any(row.status == db.ST_CACHE_OLD for row in rows)
    assert code == db.EXIT_OK


def test_pipeline_fell_on_distribution_leg(tmp_path):
    """SY-12: release published, hub lags at an older PUBLISHED release
    (the releases page carries the historical train, as the real API does)."""
    root = make_state_root(tmp_path, hub_version="0.52.0", installed_version="0.52.0",
                           cache_versions=("0.52.0",))
    responses = release_payload(
        RELEASE_VERSION, extra_versions=("0.49.0", "0.50.0", "0.51.0", "0.52.0")
    )
    rows, code = db.build_board(root, fetch_json=stub_fetch(responses))
    hub = row_of(rows, "HUB")
    assert hub.status == db.ST_PIPELINE_FELL
    assert hub.version == "0.52.0"
    assert code == db.EXIT_DRIFT


def test_manual_drift_when_hub_matches_no_published_release(tmp_path):
    root = make_state_root(tmp_path, hub_version="0.51.1", installed_version="0.51.1",
                           cache_versions=("0.51.1",))
    rows, code = db.build_board(root, fetch_json=stub_fetch(release_payload(RELEASE_VERSION)))
    assert row_of(rows, "HUB").status == db.ST_MANUAL_DRIFT
    assert code == db.EXIT_DRIFT


def test_manual_drift_when_hub_ahead_and_list_unavailable(tmp_path):
    """No published set (list fetch failed): hub > latest → manual drift."""
    root = make_state_root(tmp_path, hub_version="0.54.0", installed_version="0.54.0",
                           cache_versions=("0.54.0",))
    responses = release_payload(RELEASE_VERSION)
    responses["https://api.github.com/repos/Korrnals/GCW/releases?per_page=100"] = ConnectionError("list down")
    rows, code = db.build_board(root, fetch_json=stub_fetch(responses))
    assert row_of(rows, "HUB").status == db.ST_MANUAL_DRIFT
    assert code == db.EXIT_DRIFT


def test_pipeline_fell_by_direction_when_list_unavailable(tmp_path):
    root = make_state_root(tmp_path, hub_version="0.52.0", installed_version="0.52.0",
                           cache_versions=("0.52.0",))
    responses = release_payload(RELEASE_VERSION)
    responses["https://api.github.com/repos/Korrnals/GCW/releases?per_page=100"] = ConnectionError("list down")
    rows, code = db.build_board(root, fetch_json=stub_fetch(responses))
    assert row_of(rows, "HUB").status == db.ST_PIPELINE_FELL
    assert "направлению" in row_of(rows, "HUB").detail
    assert code == db.EXIT_DRIFT


def test_hub_on_published_newer_version_is_manual_drift(tmp_path):
    """F2 (review 2026-12-15): direction routes the runbook — a hub sitting
    on a PUBLISHED version NEWER than releases/latest (plain-semver
    prerelease tag) is MANUAL_DRIFT, never «pipeline fell on an older
    release» (exit stays 1)."""
    root = make_state_root(tmp_path, hub_version="0.54.0", installed_version="0.54.0",
                           cache_versions=("0.54.0",))
    responses = release_payload(RELEASE_VERSION, extra_versions=("0.54.0",))
    rows, code = db.build_board(root, fetch_json=stub_fetch(responses))
    hub = row_of(rows, "HUB")
    assert hub.status == db.ST_MANUAL_DRIFT
    assert "новее releases/latest" in hub.detail
    assert code == db.EXIT_DRIFT


def test_cache_behind_update_pending(tmp_path):
    root = make_state_root(tmp_path, installed_version="0.52.0", cache_versions=("0.52.0",))
    rows, code = db.build_board(root, fetch_json=stub_fetch(release_payload(RELEASE_VERSION)))
    cache_row = row_of(rows, "CACHE (gcw")
    assert cache_row.status == db.ST_CACHE_BEHIND
    assert "новой сессией" in cache_row.detail
    assert code == db.EXIT_DRIFT


def test_cache_ahead_of_hub_is_drift(tmp_path):
    root = make_state_root(tmp_path, hub_version="0.52.0", installed_version=RELEASE_VERSION,
                           cache_versions=(RELEASE_VERSION,))
    rows, code = db.build_board(root, fetch_json=stub_fetch(release_payload(RELEASE_VERSION)))
    assert row_of(rows, "CACHE (gcw").status == db.ST_CACHE_AHEAD
    assert code == db.EXIT_DRIFT


def test_old_cache_versions_hygiene_is_informational(tmp_path):
    """N5: versions beyond active + N-1 → informational row, exit unaffected."""
    root = make_state_root(
        tmp_path, hub_version="0.52.0", installed_version="0.52.0",
        cache_versions=("0.49.0", "0.51.0", "0.52.0"),
    )
    responses = release_payload("0.52.0")
    responses["https://api.github.com/repos/Korrnals/GCW/releases/latest"] = {"tag_name": "v0.52.0"}
    rows, code = db.build_board(root, fetch_json=stub_fetch(responses))
    hygiene = row_of(rows, "CACHE/гигиена")
    assert hygiene.status == db.ST_CACHE_OLD
    assert hygiene.informational is True
    assert "0.49.0" in hygiene.version and "0.51.0" not in hygiene.version
    assert code == db.EXIT_OK


# ── degradation honesty ──────────────────────────────────────────────────────


def test_no_network_degrades_repo_row_not_a_crash(tmp_path):
    """No network → repo UNKNOWN; hub==cache still compared; exit 2 (no verdict)."""
    root = make_state_root(tmp_path)
    rows, code = db.build_board(root, fetch_json=stub_fetch(fail=True))
    assert row_of(rows, "REPO").status == db.ST_UNKNOWN
    assert row_of(rows, "HUB").status == db.ST_UNKNOWN
    assert "релиз недоступен" in row_of(rows, "HUB").detail
    assert row_of(rows, "CACHE").status == db.ST_GREEN  # hub known → cache==hub compared
    assert code == db.EXIT_DEGRADED


def test_no_network_with_hub_cache_divergence_still_reports_drift(tmp_path):
    """Drift beats degradation: hub unknown to release, but cache != hub."""
    root = make_state_root(tmp_path, installed_version="0.51.0", cache_versions=("0.51.0",))
    rows, code = db.build_board(root, fetch_json=stub_fetch(fail=True))
    assert row_of(rows, "CACHE").status == db.ST_CACHE_BEHIND
    assert code == db.EXIT_DRIFT


def test_no_network_cache_matches_hub_green_row_degraded_exit(tmp_path):
    """Release unknown, hub known, cache == hub → cache row green, exit 2:
    the hub→cache leg verified, the release→hub leg honestly unverifiable."""
    root = make_state_root(tmp_path)  # hub/cache at RELEASE_VERSION, network dead
    rows, code = db.build_board(root, fetch_json=stub_fetch(fail=True))
    assert row_of(rows, "CACHE").status == db.ST_GREEN  # == hub (both RELEASE_VERSION)
    assert code == db.EXIT_DEGRADED


def test_broken_hub_marketplace_json_is_error_row(tmp_path):
    root = make_state_root(tmp_path, marketplace_raw="{not json at all")
    rows, code = db.build_board(root, fetch_json=stub_fetch(release_payload(RELEASE_VERSION)))
    hub = row_of(rows, "HUB")
    assert hub.status == db.ST_ERROR
    assert hub.version == "—"
    assert code == db.EXIT_DEGRADED


def test_duplicate_json_key_refused(tmp_path):
    raw = json.dumps({"name": "agent-plugins", "plugins": []})[:-1] + ', "name": "x"}'
    root = make_state_root(tmp_path, marketplace_raw=raw)
    rows, code = db.build_board(root, fetch_json=stub_fetch(release_payload(RELEASE_VERSION)))
    assert row_of(rows, "HUB").status == db.ST_ERROR
    assert "duplicate JSON key" in row_of(rows, "HUB").detail


def test_malformed_hub_version_refuses_fail_closed(tmp_path):
    """SY-10 discipline: a version the bridge refuses becomes ERROR, never a fake comparison."""
    root = make_state_root(tmp_path, hub_version="1.2", installed_version="1.2",
                           cache_versions=("1.2",))
    rows, code = db.build_board(root, fetch_json=stub_fetch(release_payload(RELEASE_VERSION)))
    assert row_of(rows, "HUB").status == db.ST_ERROR
    assert "SY-10" in row_of(rows, "HUB").detail


def test_missing_state_files_degrade(tmp_path):
    root = make_state_root(tmp_path)
    (root / "installed_plugins.json").unlink()
    (root / "known_marketplaces.json").unlink()
    rows, code = db.build_board(root, fetch_json=stub_fetch(release_payload(RELEASE_VERSION)))
    assert row_of(rows, "CACHE").status == db.ST_UNKNOWN
    assert "свежесть" in row_of(rows, "HUB").detail
    assert code == db.EXIT_DEGRADED


def test_unparseable_cache_version_dir_is_listed_not_compared(tmp_path):
    root = make_state_root(tmp_path, cache_versions=(RELEASE_VERSION, "garbage"))
    rows, code = db.build_board(root, fetch_json=stub_fetch(release_payload(RELEASE_VERSION)))
    cache_row = row_of(rows, "CACHE (gcw")
    assert cache_row.status == db.ST_GREEN
    assert "garbage" in cache_row.detail


def test_install_path_mismatch_is_unknown_not_green(tmp_path):
    """F1 (review 2026-12-15) repin: the vendor executes the CONTENT at
    installPath — a record whose version field disagrees with installPath
    must degrade the CACHE row to UNKNOWN (exit 2), never compare by the
    record version (the old note+GREEN pinned the defect)."""
    root = make_state_root(tmp_path, install_path_version="0.51.0")
    rows, code = db.build_board(root, fetch_json=stub_fetch(release_payload(RELEASE_VERSION)))
    cache_row = row_of(rows, "CACHE (gcw")
    assert cache_row.status == db.ST_UNKNOWN
    assert "installPath" in cache_row.detail
    assert "верифицировать нельзя" in cache_row.detail
    assert code == db.EXIT_DEGRADED


def test_install_path_v_prefixed_matching_version_is_clean(tmp_path):
    """F1 bonus: basename ``v0.53.0`` normalizes through the SY-10 bridge to
    the active version — NO false note (the removed string comparison
    produced one), CACHE stays green."""
    root = make_state_root(tmp_path, install_path_version="v0.53.0")
    rows, code = db.build_board(root, fetch_json=stub_fetch(release_payload(RELEASE_VERSION)))
    cache_row = row_of(rows, "CACHE (gcw")
    assert cache_row.status == db.ST_GREEN
    assert "расходится" not in cache_row.detail
    assert code == db.EXIT_OK


def test_install_path_unnormalizable_basename_is_tolerant_note(tmp_path):
    """F1 tolerance: a basename the SY-10 bridge refuses must not crash and
    must not fake a verdict — honest note, comparison stays by the record."""
    root = make_state_root(tmp_path, install_path_version="garbage")
    rows, code = db.build_board(root, fetch_json=stub_fetch(release_payload(RELEASE_VERSION)))
    cache_row = row_of(rows, "CACHE (gcw")
    assert cache_row.status == db.ST_GREEN
    assert "не нормализуется" in cache_row.detail
    assert code == db.EXIT_OK


def test_vscode_row_is_informational_and_never_moves_exit(tmp_path):
    """The private vscode market degrades to UNKNOWN without touching the verdict."""
    root = make_state_root(tmp_path)

    def fetch(url: str) -> object:
        if "vscode-plugins" in url:
            raise ConnectionError("private repo, anonymous")
        return release_payload(RELEASE_VERSION)["https://api.github.com/repos/Korrnals/GCW/releases/latest"]

    rows, code = db.build_board(root, fetch_json=fetch)
    vscode = row_of(rows, "VSCODE")
    assert vscode.status == db.ST_UNKNOWN
    assert vscode.informational is True
    assert code == db.EXIT_OK


# ── unit edges ───────────────────────────────────────────────────────────────


def test_hygiene_extras_retain_rule():
    assert db._hygiene_extras(["0.49.0", "0.51.0", "0.52.0"], "0.52.0") == ["0.49.0"]
    assert db._hygiene_extras(["0.52.0"], "0.52.0") == []
    assert db._hygiene_extras([], "0.52.0") == []
    # active is not the max (rollback slot occupied by a newer dir): keep active + max other
    assert db._hygiene_extras(["0.51.0", "0.53.0"], "0.51.0") == []


def test_render_smoke():
    rows = [db.Row(surface="REPO (релиз)", version="0.53.0", status=db.ST_OK, detail="d")]
    text = db.render(rows, db.EXIT_OK)
    assert "Поверхность" in text and "Вердикт" in text and "exit 0" in text


# ── CLI surface ──────────────────────────────────────────────────────────────


def test_main_exit_codes_and_json(tmp_path, capsys, monkeypatch):
    root = make_state_root(tmp_path, hub_version="0.52.0", installed_version="0.52.0",
                           cache_versions=("0.52.0",))
    monkeypatch.setattr(db, "fetch_json_urllib", stub_fetch(release_payload(RELEASE_VERSION)))
    code = db.main(["--state-root", str(root), "--json"])
    assert code == db.EXIT_DRIFT
    payload = json.loads(capsys.readouterr().out)
    assert payload["exit_code"] == db.EXIT_DRIFT
    assert any(row["surface"].startswith("HUB") for row in payload["rows"])

    monkeypatch.setattr(db, "fetch_json_urllib", stub_fetch(fail=True))
    code = db.main(["--state-root", str(root), "--json"])
    assert code == db.EXIT_DEGRADED


def test_main_crash_net_exit_three(tmp_path, capsys, monkeypatch):
    """A crash must never be readable as drift (1) or green (0) — exit 3."""
    root = make_state_root(tmp_path)

    def boom(*a, **k):
        raise RuntimeError("unexpected internal state")

    monkeypatch.setattr(db, "build_board", boom)
    code = db.main(["--state-root", str(root)])
    assert code == db.EXIT_CRASH


# ── §3.6 wiring: installer verify --profile zcode-plugin ─────────────────────


def test_verify_profile_zcode_plugin_dispatch(tmp_path, capsys, monkeypatch):
    """`installer verify --profile zcode-plugin` dispatches into the drift
    board; a forwarded --state-root reaches it (VG flags stay behind)."""
    from installer import __main__ as cli_main

    root = make_state_root(tmp_path, hub_version="0.52.0", installed_version="0.52.0",
                           cache_versions=("0.52.0",))
    monkeypatch.setattr(db, "fetch_json_urllib", stub_fetch(release_payload("0.52.0")))
    code = cli_main.main(["verify", "--profile", "zcode-plugin", "--state-root", str(root)])
    assert code == db.EXIT_OK
    out = capsys.readouterr().out
    assert "Вердикт" in out and "GREEN" in out


def test_verify_profile_zcode_plugin_no_engine_root_leak(tmp_path, monkeypatch, capsys):
    """Without an explicit --state-root the dispatch forwards NO state root:
    the board keeps its VENDOR default (~/.zcode/cli/plugins); the engine's
    _default_state_root() (~/.gcw) must not leak into the board call."""
    from installer import __main__ as cli_main

    called: dict = {}

    def spy(argv=None):
        called["argv"] = list(argv or [])
        return db.EXIT_OK

    monkeypatch.setattr(db, "main", spy)
    code = cli_main.main(["verify", "--profile", "zcode-plugin"])
    assert code == db.EXIT_OK
    assert called["argv"] == []


def test_verify_vscode_branch_untouched(tmp_path, monkeypatch):
    """The vscode branch still dispatches into run_mode('verify', ...) with
    the ENGINE state root — the S3 wiring must not have moved it."""
    from installer import __main__ as cli_main
    from installer.profiles import vscode_plugin as vsp

    captured: dict = {}

    def spy_run_mode(mode, *, home=None, source_root=None, state_root=None):
        captured["mode"] = mode
        captured["state_root"] = state_root
        return 0

    monkeypatch.setattr(vsp, "run_mode", spy_run_mode)
    code = cli_main.main(["verify", "--profile", "vscode-plugin", "--home", str(tmp_path)])
    assert code == 0
    assert captured["mode"] == "verify"
    assert str(captured["state_root"]) == str(cli_main._default_state_root())


def test_broken_pipe_on_output_is_crash_class(tmp_path, capsys, monkeypatch):
    """F3 (review 2026-12-15): a BrokenPipeError while PRINTING the board
    used to escape uncaught → exit 1, machine-readable DRIFT. The output is
    under the net now: crash class (3), never drift/green."""
    root = make_state_root(tmp_path)

    def broken_render(rows, exit_code):
        raise BrokenPipeError("reader closed the pipe")

    monkeypatch.setattr(db, "render", broken_render)
    code = db.main(["--state-root", str(root)])
    assert code == db.EXIT_CRASH
    assert "не вердикт" in capsys.readouterr().err


def test_github_token_rides_header_never_url(monkeypatch):
    """F6 (review 2026-12-15): the default fetcher must carry the token in
    the Authorization header ONLY — never in the URL, never in the output.
    The «token went into the URL» regression must fail this suite (CR-055)."""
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
        return _FakeResponse(json.dumps({"tag_name": "v0.53.0"}).encode())

    monkeypatch.setenv("GCW_RELEASE_TOKEN", token)
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    result = db.read_release_repo("Korrnals/GCW")
    assert result["version"] == "0.53.0"
    assert seen["headers"].get("authorization") == f"Bearer {token}"
    assert token not in seen["url"]
    assert token not in repr(result)


def test_repo_surface_non_dict_payload_is_error(tmp_path):
    """F6: REPO-leg honesty — a payload without a string tag_name is an
    ERROR row (exit 2), not a fake comparison and not a crash."""
    root = make_state_root(tmp_path)
    responses = release_payload(RELEASE_VERSION)
    responses["https://api.github.com/repos/Korrnals/GCW/releases/latest"] = {"status": "oops"}
    rows, code = db.build_board(root, fetch_json=stub_fetch(responses))
    repo = row_of(rows, "REPO")
    assert repo.status == db.ST_ERROR
    assert "payload" in repo.detail
    assert code == db.EXIT_DEGRADED


def test_repo_surface_unnormalizable_tag_is_error(tmp_path):
    """F6: REPO-leg honesty — a tag the SY-10 bridge refuses is an ERROR
    row carrying the refusal, exit 2."""
    root = make_state_root(tmp_path)
    responses = release_payload(RELEASE_VERSION)
    responses["https://api.github.com/repos/Korrnals/GCW/releases/latest"] = {"tag_name": "v1.2"}
    rows, code = db.build_board(root, fetch_json=stub_fetch(responses))
    repo = row_of(rows, "REPO")
    assert repo.status == db.ST_ERROR
    assert "SY-10" in repo.detail
    assert code == db.EXIT_DEGRADED

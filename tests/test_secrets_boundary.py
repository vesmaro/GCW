"""Units for the secrets_boundary masking core (wave-1).

Synthetic fixtures ONLY — no real credential values anywhere. Covers:
registry build (env markers, well-known files, ssh keys), admission gate,
canary injection, literal masking (purity, threshold, attribution, no
false masks on a clean corpus), fingerprint sidecar (0600, no values on
disk), leak-form detection (split/json/base64/hex/concat/vendor forms,
read-only, clean-text silence) and the pinned performance budget
(<50 ms mask on a ~100 KB transcript).
"""
from __future__ import annotations

import base64
import datetime
import hashlib
import json
import os
import stat as stat_mod
import subprocess
import sys
import time
from pathlib import Path

import pytest

from secrets_boundary import (
    DEFAULT_PURGE_DAYS,
    MASK_TOKEN,
    MIN_VALUE_LENGTH,
    MaskResult,
    Registry,
    build_registry,
    detect_forms,
    purge_fingerprints,
)
from secrets_boundary.detect_forms import (
    FORM_BASE64,
    FORM_CONCAT_SPLIT,
    FORM_HEX,
    FORM_JSON_ESCAPE,
    FORM_LITERAL,
    FORM_VENDOR_PREFIXED,
    FORM_WHITESPACE_SPLIT,
)
from secrets_boundary.registry import ENV_NAME_MARKER, WELL_KNOWN_ENV_NAMES

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"

# ── synthetic fixture values (never real secrets) ────────────────────────
FAKE_ENV_VALUE = "fake-env-secret-0001"
FAKE_JSON_KEY = "fake-api-key-value-0002"
FAKE_JSON_SECRET = "fake-client-secret-0003"
FAKE_NETRC_LOGIN = "fakeuser999"
FAKE_NETRC_PASS = "fake-netrc-pass-0004"
FAKE_GIT_PASS = "fake-git-pass-0006"
FAKE_SSH_LINE = "ZmFrZXNzaGJvZHlsaW5lMDAwMDAwMDAwMDAwMDAK"
FAKE_PUB_MATERIAL = "fake-public-key-material-0009"
VALUE_A = "Zq7kP2wR9tXv4Nm6"        # synthetic alphanumeric canary
VALUE_B = 'aB"cd\nefgh1234'          # 14 chars, contains escapable chars

CLEAN_CORPUS = [
    "the quick brown fox jumps over the lazy dog",
    "token: (none)",
    "password = None",
    "api_key = os.environ.get('API_KEY')",
    "def authenticate(user, credentials): return check(user)",
    "https://example.com/api/v1/items?limit=10",
    "Authorization: Bearer <none>",
    "configuration value authentication_manager = default",
    '{"access_token": "<absent>"}',
    "# credential store is empty",
    "git push origin main",
]


def mode_of(path: Path) -> int:
    return stat_mod.S_IMODE(path.stat().st_mode)


@pytest.fixture()
def sandbox_home(tmp_path, monkeypatch) -> Path:
    """HOME redirected to tmp; marker/well-known env vars scrubbed."""
    home = tmp_path / "home"
    home.mkdir()
    for name in list(os.environ):
        if ENV_NAME_MARKER.search(name) or name in WELL_KNOWN_ENV_NAMES:
            monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(home))
    return home


@pytest.fixture()
def seeded_home(sandbox_home) -> Path:
    """sandbox_home with synthetic credential files."""
    home = sandbox_home
    zcode_dir = home / ".zcode" / "v2"
    zcode_dir.mkdir(parents=True)
    (zcode_dir / "credentials.json").write_text(json.dumps({
        "api_key": FAKE_JSON_KEY,
        "client_secret": FAKE_JSON_SECRET,
        "region": "eu-central-1",  # no credential marker, short — NOT registered
        "user_id": 42,
    }), encoding="utf-8")
    (home / ".netrc").write_text(
        f"machine fake.example.com login {FAKE_NETRC_LOGIN} password {FAKE_NETRC_PASS}\n",
        encoding="utf-8",
    )
    (home / ".git-credentials").write_text(
        f"https://fakeuser:{FAKE_GIT_PASS}@example.invalid\n", encoding="utf-8"
    )
    ssh_dir = home / ".ssh"
    ssh_dir.mkdir()
    (ssh_dir / "id_ed25519").write_text(
        "-----BEGIN OPENSSH PRIVATE KEY-----\n"
        f"{FAKE_SSH_LINE}\n"
        "-----END OPENSSH PRIVATE KEY-----\n",
        encoding="utf-8",
    )
    (ssh_dir / "id_ed25519.pub").write_text(FAKE_PUB_MATERIAL + "\n", encoding="utf-8")
    return home


# ── registry build: env ──────────────────────────────────────────────────
def test_env_marker_value_registered_and_masked(sandbox_home, monkeypatch):
    monkeypatch.setenv("GCW_TEST_API_KEY", FAKE_ENV_VALUE)
    registry = build_registry()
    result = registry.mask(f"leak attempt: {FAKE_ENV_VALUE} end")
    assert result.replacements == 1
    assert MASK_TOKEN in result.text
    assert FAKE_ENV_VALUE not in result.text
    assert list(result.hits) == [("env:GCW_TEST_API_KEY", 1)]


def test_env_path_suffix_names_denied(sandbox_home, monkeypatch):
    monkeypatch.setenv("FAKE_CREDENTIALS_PATH", "/fake/credentials/location")
    monkeypatch.setenv("FAKE_CREDENTIALS", "/fake/credentials/location")
    registry = build_registry()
    assert registry.mask("/fake/credentials/location").replacements == 0


def test_short_values_never_registered(sandbox_home, monkeypatch):
    monkeypatch.setenv("GCW_TEST_TOKEN", "short7c")  # 7 chars < threshold
    registry = build_registry()
    assert registry.mask("short7c").replacements == 0
    assert registry.stats["skipped_short"] >= 1
    assert not registry.add_value("1234567", "test:short")


# ── registry build: credential files ─────────────────────────────────────
def test_credential_files_harvested(seeded_home):
    registry = build_registry()
    leaked = " ".join([FAKE_JSON_KEY, FAKE_JSON_SECRET, FAKE_NETRC_LOGIN,
                       FAKE_NETRC_PASS, FAKE_GIT_PASS, FAKE_SSH_LINE])
    result = registry.mask(f"output: {leaked}")
    assert result.replacements == 6
    labels = {label for label, _count in result.hits}
    assert any(label.endswith(".zcode/v2/credentials.json") for label in labels)
    # deliberately NOT registered: netrc machine, git-credential username,
    # short non-marker JSON leaves, public key material
    untouched = registry.mask(
        "fake.example.com fakeuser eu-central-1 " + FAKE_PUB_MATERIAL
    )
    assert untouched.replacements == 0


# ── wave-3: ~/.secrets single-credential-per-file directory ─────────
def test_secrets_dir_tokens_registered_whole(sandbox_home):
    sec = sandbox_home / ".secrets"
    sec.mkdir()
    (sec / "bb_token").write_text("  bb-raw-token-0001  \n", encoding="utf-8")
    # a bot-token must fingerprint WHOLE — not split on the earliest ':'
    (sec / "telegram_bot_token").write_text("123456:ABC-DEF-0002\n", encoding="utf-8")
    reg = build_registry()
    result = reg.mask("x bb-raw-token-0001 y 123456:ABC-DEF-0002 z")
    assert result.replacements == 2
    labels = {label for label, _count in result.hits}
    assert any(label.endswith(".secrets/bb_token") for label in labels)
    assert any(label.endswith(".secrets/telegram_bot_token") for label in labels)


def test_secrets_dir_env_file_also_harvests_leaves(sandbox_home):
    sec = sandbox_home / ".secrets"
    sec.mkdir()
    (sec / "multi.env").write_text(
        "GCW_FAKE_A=multi-line-secret-aaaa\nGCW_FAKE_B=multi-line-secret-bbbb\n",
        encoding="utf-8",
    )
    reg = build_registry()
    # whole file content AND each KEY=VALUE leaf
    result = reg.mask("multi-line-secret-aaaa multi-line-secret-bbbb "
                      "GCW_FAKE_A=multi-line-secret-aaaa\nGCW_FAKE_B=multi-line-secret-bbbb")
    assert result.replacements >= 2


def test_secrets_dir_skips_public_and_missing_is_silent(sandbox_home):
    sec = sandbox_home / ".secrets"
    sec.mkdir()
    (sec / "key.pub").write_text("ssh-ed25519 AAAAC3-public-material-0001 x\n",
                                 encoding="utf-8")
    reg = build_registry()
    assert reg.mask("AAAAC3-public-material-0001").replacements == 0
    # absent directory: build succeeds, no parse failures reported for it
    (sec / "key.pub").unlink()
    sec.rmdir()
    reg2 = build_registry()
    assert not [p for p in reg2.stats["parse_failures"]
                if ".secrets" in p["path"] and p["path"].endswith("key.pub")]


def test_unparseable_file_does_not_abort_build(sandbox_home):
    zcode_dir = sandbox_home / ".zcode" / "v2"
    zcode_dir.mkdir(parents=True)
    (zcode_dir / "credentials.json").write_text("{ broken json", encoding="utf-8")
    (sandbox_home / ".netrc").write_text(
        "machine fake.example.com login fakeuser999 password fake-netrc-pass-0004\n",
        encoding="utf-8",
    )
    registry = build_registry()  # must not raise
    failed_paths = " | ".join(f["path"] for f in registry.stats["parse_failures"])
    assert any(".zcode/v2/credentials.json" in f["path"]
               for f in registry.stats["parse_failures"])
    assert registry.mask("fake-netrc-pass-0004").replacements == 1
    assert "credentials.json" in failed_paths


def test_absent_standard_files_are_silent(sandbox_home):
    registry = build_registry()
    assert registry.stats["files_scanned"] == 0
    assert registry.stats["parse_failures"] == []


def test_keyed_line_separator_picks_earliest_occurrence(sandbox_home):
    """`fake_password = value:with:colons` must split on `=` (the earliest
    separator), not on the first `:` — the whole colon-bearing value is what
    registers; splitting on `:` would register a wrong fragment instead."""
    gh_dir = sandbox_home / ".config" / "gh"
    gh_dir.mkdir(parents=True)
    (gh_dir / "hosts.yml").write_text(
        "github.com:\n"
        "    fake_password = value:with:colons\n"
        "    user: fakeuser\n",
        encoding="utf-8",
    )
    registry = build_registry()
    assert registry.mask("value:with:colons").replacements == 1
    assert registry.mask("with:colons").replacements == 0  # fragment is not registered


# ── canary injection and attribution ─────────────────────────────────────
def test_add_value_canary_registered_and_masked(sandbox_home):
    registry = build_registry()
    canary = "GCPROBE-CANARY-abcdef1234567890"
    assert registry.add_value(canary, "ring-canary") is True
    result = registry.mask(f"quoted canary: {canary}")
    assert result.replacements == 1
    assert list(result.hits) == [("ring-canary", 1)]


def test_same_value_two_sources_both_attributed(sandbox_home):
    registry = Registry()
    assert registry.add_value(FAKE_ENV_VALUE, "env:X")
    assert registry.add_value(FAKE_ENV_VALUE, "ring-canary")
    result = registry.mask(f"{FAKE_ENV_VALUE} {FAKE_ENV_VALUE}")
    assert result.replacements == 2
    assert list(result.hits) == [("env:X", 2), ("ring-canary", 2)]


# ── masking semantics ────────────────────────────────────────────────────
def test_mask_is_literal_whole_value_only(sandbox_home):
    registry = Registry()
    registry.add_value(FAKE_ENV_VALUE, "test")
    value_len = len(FAKE_ENV_VALUE)
    result = registry.mask(FAKE_ENV_VALUE[:value_len - 2])  # partial value
    assert result.replacements == 0


def test_mask_handles_regex_metacharacters():
    registry = Registry()
    value = "a+b(c)$1^0000"
    registry.add_value(value, "test")
    assert registry.mask(f"x {value} y").replacements == 1


def test_mask_is_pure_and_deterministic(sandbox_home):
    registry = build_registry()
    registry.add_value(FAKE_ENV_VALUE, "test")
    text = f"once {FAKE_ENV_VALUE} twice {FAKE_ENV_VALUE}"
    snapshot = str(text)
    first = registry.mask(text)
    second = registry.mask(text)
    assert text == snapshot
    assert first == second
    assert len(registry) == len(registry.values())
    assert isinstance(first, MaskResult)


def test_mask_empty_registry_passthrough(sandbox_home):
    registry = build_registry()
    text = "nothing registered here"
    result = registry.mask(text)
    assert result.replacements == 0 and result.text == text and result.hits == []


def test_no_false_masks_on_clean_corpus(seeded_home, monkeypatch):
    monkeypatch.setenv("GCW_TEST_API_KEY", FAKE_ENV_VALUE)
    registry = build_registry()
    total = sum(registry.mask(line).replacements for line in CLEAN_CORPUS)
    assert total == 0


# ── fingerprint sidecar ──────────────────────────────────────────────────
def test_fingerprints_written_private_and_value_free(seeded_home):
    registry = build_registry()
    fp_path = (seeded_home / ".local" / "state" / "gcw" / "secrets-boundary"
               / "fingerprints.json")
    assert fp_path.is_file()
    assert mode_of(fp_path) == 0o600
    assert mode_of(fp_path.parent) == 0o700
    raw = fp_path.read_text(encoding="utf-8")
    doc = json.loads(raw)
    expected_sha = hashlib.sha256(FAKE_JSON_KEY.encode()).hexdigest()[:16]
    match = [r for r in doc["records"] if r["sha256"] == expected_sha]
    assert match and match[0]["length"] == len(FAKE_JSON_KEY)
    assert match[0]["source"].endswith("credentials.json")
    # no value or reversible derivative on disk
    for value in (FAKE_JSON_KEY, FAKE_JSON_SECRET, FAKE_NETRC_PASS):
        assert value not in raw


def test_canary_add_value_updates_fingerprints(seeded_home):
    registry = build_registry()
    canary = "GCPROBE-CANARY-abcdef1234567890"
    registry.add_value(canary, "ring-canary")
    fp_path = (seeded_home / ".local" / "state" / "gcw" / "secrets-boundary"
               / "fingerprints.json")
    doc = json.loads(fp_path.read_text(encoding="utf-8"))
    expected_sha = hashlib.sha256(canary.encode()).hexdigest()[:16]
    match = [r for r in doc["records"] if r["sha256"] == expected_sha]
    assert match and match[0]["source"] == "ring-canary"
    assert canary not in fp_path.read_text(encoding="utf-8")


# ── rotation hygiene: stamps + purge (v2, last_seen semantics) ───────────
def _fp_path(home: Path) -> Path:
    return (home / ".local" / "state" / "gcw" / "secrets-boundary"
            / "fingerprints.json")


def _today() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


def _days_before(iso_day: str, days: int) -> str:
    """Relative date helper: keeps every purge test date-independent."""
    parsed = time.strptime(iso_day, "%Y-%m-%d")
    day = datetime.date(parsed.tm_year, parsed.tm_mon, parsed.tm_mday)
    return (day - datetime.timedelta(days=days)).isoformat()


def test_sidecar_records_carry_kind_and_stamps_today(seeded_home):
    build_registry()
    doc = json.loads(_fp_path(seeded_home).read_text(encoding="utf-8"))
    assert doc["records"]
    today = _today()
    assert all(r.get("first_seen") == today for r in doc["records"])
    assert all(r.get("last_seen") == today for r in doc["records"])
    assert {r.get("kind") for r in doc["records"]} <= {"literal", "base64", "hex"}
    assert "literal" in {r.get("kind") for r in doc["records"]}
    raw = _fp_path(seeded_home).read_text(encoding="utf-8")
    for value in (FAKE_JSON_KEY, FAKE_JSON_SECRET, FAKE_NETRC_PASS):
        assert value not in raw  # stamps and kinds only, still value-free


def test_merge_keeps_earliest_first_seen_and_refreshes_last_seen(seeded_home):
    build_registry()
    path = _fp_path(seeded_home)
    doc = json.loads(path.read_text(encoding="utf-8"))
    target = doc["records"][0]
    target["first_seen"] = "2020-01-01"
    target["last_seen"] = "2020-01-01"
    path.write_text(json.dumps(doc), encoding="utf-8")
    build_registry()  # re-registers the current values
    doc2 = json.loads(path.read_text(encoding="utf-8"))
    kept = [r for r in doc2["records"]
            if (r["sha256"], r["source"], r["length"], r["kind"])
            == (target["sha256"], target["source"], target["length"], target["kind"])]
    assert kept and kept[0]["first_seen"] == "2020-01-01"   # earliest, informational
    assert kept[0]["last_seen"] == _today()                 # refresh: confirmed again


def test_carried_over_unstamped_record_stays_unknown_age(seeded_home):
    """A record whose value is no longer registered (rotated away) is
    carried over by the merge-only build but never gains a fake age."""
    build_registry()
    path = _fp_path(seeded_home)
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["records"].append({"sha256": "0123456789abcdef",
                           "source": "env:GHOST_ROTATED", "length": 24,
                           "kind": "literal"})  # no stamps at all
    path.write_text(json.dumps(doc), encoding="utf-8")
    build_registry()
    doc2 = json.loads(path.read_text(encoding="utf-8"))
    ghosts = [r for r in doc2["records"] if r["source"] == "env:GHOST_ROTATED"]
    assert ghosts
    assert "first_seen" not in ghosts[0] and "last_seen" not in ghosts[0]


def test_live_value_any_age_survives_purge(seeded_home):
    """P1 invariant (security verdict 2026-12-05): a live value of ANY age
    survives purge. Every build re-registers still-current values with a
    fresh last_seen; purge cuts on last_seen. All dates injected or
    relative — no wall-clock-dependent asserts."""
    build_registry()
    path = _fp_path(seeded_home)
    doc = json.loads(path.read_text(encoding="utf-8"))
    literal_sources = {r["source"] for r in doc["records"] if r["kind"] == "literal"}
    # simulate: registered long ago, last confirmed long ago (any real age)
    for record in doc["records"]:
        record["first_seen"] = "2020-01-01"
        record["last_seen"] = "2020-01-01"
    path.write_text(json.dumps(doc), encoding="utf-8")
    build_registry()  # the next build re-registers every still-current value
    doc2 = json.loads(path.read_text(encoding="utf-8"))
    today = _today()
    refreshed = [r for r in doc2["records"]
                 if r["kind"] == "literal" and r["source"] in literal_sources]
    assert refreshed
    assert all(r["last_seen"] == today for r in refreshed)
    assert all(r["first_seen"] == "2020-01-01" for r in refreshed)
    report = purge_fingerprints(30, path=path, today=today)
    assert report["removed"] == 0
    assert report["retained_unknown_age"] == 0
    doc3 = json.loads(path.read_text(encoding="utf-8"))
    assert {r["source"] for r in doc3["records"] if r["kind"] == "literal"} \
        == literal_sources  # nothing was dropped


def test_purge_cuts_on_last_seen_never_on_first_seen(seeded_home):
    build_registry()
    path = _fp_path(seeded_home)
    doc = json.loads(path.read_text(encoding="utf-8"))
    today = _today()
    for record in doc["records"]:
        record["first_seen"] = "2020-01-01"   # ancient first registration
        record["last_seen"] = today           # confirmed by a recent build
    path.write_text(json.dumps(doc), encoding="utf-8")
    report = purge_fingerprints(30, path=path, today=today)
    assert report["removed"] == 0
    assert report["retained"] == len(doc["records"])
    assert report["retained_unknown_age"] == 0


def test_rotated_value_is_removed_by_purge(seeded_home):
    """The other half of the invariant: a value NOT re-registered since a
    build older than the window (rotated) is removed, despite any
    first_seen."""
    build_registry()
    path = _fp_path(seeded_home)
    doc = json.loads(path.read_text(encoding="utf-8"))
    today = _today()
    stale_day = _days_before(today, 31)
    for record in doc["records"]:
        record["first_seen"] = _days_before(today, 90)
        record["last_seen"] = stale_day       # no build confirmed it since
    path.write_text(json.dumps(doc), encoding="utf-8")
    report = purge_fingerprints(30, path=path, today=today)
    assert report["removed"] == len(doc["records"])
    assert report["retained"] == 0 and report["retained_unknown_age"] == 0
    assert json.loads(path.read_text(encoding="utf-8"))["records"] == []


def test_stamped_carried_over_record_keeps_stamp_through_build(seeded_home):
    """Regression (security re-verdict 2026-12-05): a carried-over record
    WITH a valid old last_seen must NOT be refreshed by a build that did
    not re-register its value — otherwise rotated values would never age
    out. Retention direction: build keeps the stamp, the next purge cuts
    it. Dates injected or relative — no wall-clock-dependent asserts."""
    build_registry()
    path = _fp_path(seeded_home)
    doc = json.loads(path.read_text(encoding="utf-8"))
    today = _today()
    old_seen = _days_before(today, 40)
    doc["records"].append({"sha256": "fedcba9876543210",
                           "source": "env:GHOST_STAMPED_ROTATED", "length": 24,
                           "kind": "literal",
                           "first_seen": _days_before(today, 90),
                           "last_seen": old_seen})
    path.write_text(json.dumps(doc), encoding="utf-8")
    build_registry()  # the value is absent from env/files: carried over as-is
    doc2 = json.loads(path.read_text(encoding="utf-8"))
    ghosts = [r for r in doc2["records"] if r["source"] == "env:GHOST_STAMPED_ROTATED"]
    assert ghosts and ghosts[0]["last_seen"] == old_seen       # NOT refreshed
    assert ghosts[0]["first_seen"] == _days_before(today, 90)
    report = purge_fingerprints(30, path=path, today=today)     # retention holds
    assert report["removed"] >= 1
    assert not [r for r in json.loads(path.read_text(encoding="utf-8"))["records"]
                if r["source"] == "env:GHOST_STAMPED_ROTATED"]


@pytest.mark.parametrize("today", ["2020-03-15", "2024-02-29",
                                   "2026-12-05", "2030-07-01", "2099-12-31"])
def test_purge_semantics_across_injected_todays(seeded_home, today):
    """Evidence pin (security re-verdict 2026-12-05): the purge semantics
    hold under five injected 'todays' — live (confirmed yesterday) always
    survives, rotated (last confirmed 40 days ago) always removed,
    regardless of the wall clock."""
    build_registry()
    path = _fp_path(seeded_home)
    doc = json.loads(path.read_text(encoding="utf-8"))
    live_sources = {r["source"] for r in doc["records"] if r["kind"] == "literal"}
    for record in doc["records"]:
        record["first_seen"] = _days_before(today, 90)
        record["last_seen"] = _days_before(today, 1)   # confirmed yesterday
    doc["records"].append({"sha256": "aaaaaaaaaaaaaaaa",
                           "source": "env:ROTATED_GHOST", "length": 24,
                           "kind": "literal",
                           "first_seen": _days_before(today, 90),
                           "last_seen": _days_before(today, 40)})
    path.write_text(json.dumps(doc), encoding="utf-8")
    report = purge_fingerprints(30, path=path, today=today)
    assert report["removed"] == 1
    doc2 = json.loads(path.read_text(encoding="utf-8"))
    kept = {r["source"] for r in doc2["records"] if r["kind"] == "literal"}
    assert live_sources <= kept
    assert "env:ROTATED_GHOST" not in kept


def test_purge_removes_stale_keeps_recent_and_unknown(seeded_home):
    build_registry()
    path = _fp_path(seeded_home)
    doc = json.loads(path.read_text(encoding="utf-8"))
    today = _today()
    stale_day = _days_before(today, 40)
    for record in doc["records"]:
        record["first_seen"] = stale_day
        record["last_seen"] = stale_day       # everything stale (rotated)
    doc["records"].append({"sha256": "a" * 16, "source": "env:RECENT",
                           "length": 20, "kind": "literal", "first_seen": today,
                           "last_seen": today})
    doc["records"].append({"sha256": "b" * 16, "source": "env:UNKNOWN",
                           "length": 20, "kind": "literal"})  # unknown age
    path.write_text(json.dumps(doc), encoding="utf-8")
    stale_total = len(doc["records"]) - 2
    report = purge_fingerprints(30, path=path, today=today)
    assert report["removed"] == stale_total
    assert report["retained_unknown_age"] == 1
    assert report["retained"] == 1
    assert report["records_after"] == 2
    assert report["cutoff"] == _days_before(today, 30)   # relative, never hardcoded
    doc2 = json.loads(path.read_text(encoding="utf-8"))
    assert {r["source"] for r in doc2["records"]} == {"env:RECENT", "env:UNKNOWN"}
    assert mode_of(path) == 0o600                 # purge keeps the 0600 discipline
    assert FAKE_JSON_KEY not in path.read_text(encoding="utf-8")


def test_purge_zero_removals_leaves_file_untouched(seeded_home):
    build_registry()
    path = _fp_path(seeded_home)
    before = path.stat().st_mtime_ns
    report = purge_fingerprints(30, path=path)
    assert report["removed"] == 0
    assert path.stat().st_mtime_ns == before      # no rewrite churn


def test_purge_missing_store_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        purge_fingerprints(path=tmp_path / "absent.json")


def test_purge_negative_window_raises_value_error(seeded_home):
    build_registry()
    with pytest.raises(ValueError):
        purge_fingerprints(-1, path=_fp_path(seeded_home))


def test_purge_corrupt_store_raises_value_error(tmp_path):
    path = tmp_path / "fingerprints.json"
    path.write_text("{ not json", encoding="utf-8")
    with pytest.raises(ValueError):
        purge_fingerprints(path=path)


def test_cli_purge_reports_and_removes(tmp_path):
    home = tmp_path / "home"
    zcode_dir = home / ".zcode" / "v2"
    zcode_dir.mkdir(parents=True)
    (zcode_dir / "credentials.json").write_text(
        json.dumps({"api_key": FAKE_JSON_KEY}), encoding="utf-8")
    fp_path = _fp_path(home)
    build = subprocess.run(
        [sys.executable, "-m", "secrets_boundary", "build"],
        env=_cli_env(home), capture_output=True, text=True, timeout=60,
        cwd=str(tmp_path),
    )
    assert build.returncode == 0, build.stderr
    doc = json.loads(fp_path.read_text(encoding="utf-8"))
    for record in doc["records"]:
        # rotated long ago and never re-registered since (injected stamps,
        # safe against any real clock later than 2020-07-01)
        record["first_seen"] = "2020-06-01"
        record["last_seen"] = "2020-06-01"
    fp_path.write_text(json.dumps(doc), encoding="utf-8")
    purge = subprocess.run(
        [sys.executable, "-m", "secrets_boundary", "purge", "--older-than", "30"],
        env=_cli_env(home), capture_output=True, text=True, timeout=60,
        cwd=str(tmp_path),
    )
    assert purge.returncode == 0, purge.stderr
    report = json.loads(purge.stdout)
    assert report["removed"] == len(doc["records"])
    assert report["retained"] == 0
    assert report["retained_unknown_age"] == 0
    assert json.loads(fp_path.read_text(encoding="utf-8"))["records"] == []
    assert mode_of(fp_path) == 0o600


def test_cli_purge_missing_store_exit_one(tmp_path):
    home = tmp_path / "empty"
    home.mkdir()
    proc = subprocess.run(
        [sys.executable, "-m", "secrets_boundary", "purge"],
        env=_cli_env(home), capture_output=True, text=True, timeout=60,
        cwd=str(tmp_path),
    )
    assert proc.returncode == 1
    assert "missing" in proc.stderr
    assert "Traceback" not in proc.stderr


def test_purge_default_window_is_30_days():
    assert DEFAULT_PURGE_DAYS == 30


# ── leak-form detection ──────────────────────────────────────────────────
def _detector_registry() -> Registry:
    registry = Registry()
    registry.add_value(VALUE_A, "test:a")
    registry.add_value(VALUE_B, "test:b")
    return registry


def test_detect_forms_literal_span_exact():
    registry = _detector_registry()
    text = f"leak: {VALUE_A} end"
    spans = detect_forms(text, registry)
    kinds = {kind for kind, _s, _e in spans}
    assert FORM_LITERAL in kinds
    literal_spans = [(s, e) for k, s, e in spans if k == FORM_LITERAL]
    assert (text.index(VALUE_A), text.index(VALUE_A) + len(VALUE_A)) in literal_spans


def test_detect_forms_whitespace_split():
    registry = _detector_registry()
    text = "Zq7k\nP2wR\n9tXv\n4Nm6"
    kinds = {kind for kind, _s, _e in detect_forms(text, registry)}
    assert FORM_WHITESPACE_SPLIT in kinds


def test_detect_forms_json_escape():
    registry = _detector_registry()
    text = json.dumps({"note": VALUE_B})  # quote and newline become \" and \n
    assert VALUE_B not in text  # the literal form is genuinely absent
    spans = detect_forms(text, registry)
    kinds = {kind for kind, _s, _e in spans}
    assert FORM_JSON_ESCAPE in kinds
    assert FORM_LITERAL not in kinds
    b_spans = [(s, e) for k, s, e in spans
               if k == FORM_JSON_ESCAPE and text[s:s + 2] == "aB"]
    assert b_spans and text[b_spans[0][1] - 1] == "4"


def test_detect_forms_base64_and_hex():
    registry = _detector_registry()
    b64 = base64.b64encode(VALUE_A.encode()).decode("ascii")
    kinds_b64 = {k for k, _s, _e in detect_forms(f"payload {b64}", registry)}
    assert FORM_BASE64 in kinds_b64
    hexed = VALUE_A.encode().hex()
    kinds_hex = {k for k, _s, _e in detect_forms(f"payload {hexed}", registry)}
    assert FORM_HEX in kinds_hex


def test_detect_forms_concat_split():
    registry = _detector_registry()
    text = f'"{VALUE_A[:6]}" + "{VALUE_A[6:]}"'
    kinds = {kind for kind, _s, _e in detect_forms(text, registry)}
    assert FORM_CONCAT_SPLIT in kinds


def test_detect_forms_vendor_prefix_from_config(sandbox_home):
    state_dir = (sandbox_home / ".local" / "state" / "gcw" / "secrets-boundary")
    state_dir.mkdir(parents=True)
    (state_dir / "config.json").write_text(
        json.dumps({"vendor_prefixes": ["sk-test-"]}), encoding="utf-8"
    )
    registry = build_registry()
    assert registry.vendor_prefixes == ("sk-test-",)
    registry.add_value(VALUE_A, "test")
    kinds = {k for k, _s, _e in detect_forms(f"key: sk-test-{VALUE_A}", registry)}
    assert FORM_VENDOR_PREFIXED in kinds


def test_detect_forms_is_read_only():
    registry = _detector_registry()
    text = f"data {VALUE_A} {base64.b64encode(VALUE_A.encode()).decode()}"
    snapshot = str(text)
    spans = detect_forms(text, registry)
    assert text == snapshot
    assert spans == sorted(spans, key=lambda s: (s[1], s[2], s[0]))
    for _kind, start, end in spans:
        assert 0 <= start < end <= len(text)


def test_detect_forms_silent_on_clean_corpus():
    registry = Registry()
    registry.add_value(VALUE_A, "test")
    registry.add_value("Xw4nQ8kJ5rT2yB7m", "test")
    for line in CLEAN_CORPUS:
        assert detect_forms(line, registry) == []


# ── performance (pinned budget, contract 2026-12-04 §4) ─────────────────
def _perf_registry(count: int = 250) -> Registry:
    registry = Registry()
    for i in range(count):
        value = "fv-" + hashlib.sha256(f"perf-{i}".encode()).hexdigest()[:24]
        assert registry.add_value(value, f"perf:{i}")
    return registry


def _perf_transcript(positions: list[int], indices: list[int]) -> tuple[str, list[str]]:
    """~100 KB transcript with registry values ``indices`` embedded at ``positions``."""
    filler = ("reviewing module authentication_manager: the function validate_token("
              "user, credentials, scope) returns audit_record for the compliance "
              "registry and writes structured log lines; ")
    body = filler * (100_000 // len(filler) + 1)
    embedded = ["fv-" + hashlib.sha256(f"perf-{i}".encode()).hexdigest()[:24]
                for i in indices]
    text = body
    for pos, value in zip(positions, embedded):
        text = text[:pos] + value + text[pos:]
    return text, embedded


def test_mask_performance_100kb_under_50ms():
    registry = _perf_registry()
    text, _embedded = _perf_transcript([1000, 50_000, 98_000], [7, 111, 222])
    assert len(text) >= 90_000
    start = time.perf_counter()
    result = registry.mask(text)
    elapsed = time.perf_counter() - start
    assert result.replacements == 3
    assert elapsed < 0.050, f"mask took {elapsed * 1000:.1f} ms (budget 50 ms)"


def test_detect_forms_performance_100kb():
    registry = _perf_registry()
    text, _embedded = _perf_transcript([50_000], [111])
    start = time.perf_counter()
    spans = detect_forms(text, registry)
    elapsed = time.perf_counter() - start
    assert any(kind == FORM_LITERAL for kind, _s, _e in spans)
    # Detector budget is the runner's second signal (not the pinned mask
    # budget): generous CI margin around the measured ~tens-of-ms cost.
    assert elapsed < 0.250, f"detect_forms took {elapsed * 1000:.1f} ms"


# ── CLI ──────────────────────────────────────────────────────────────────
def _cli_env(home: Path) -> dict:
    return {
        "HOME": str(home),
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONPATH": str(SCRIPTS_DIR),
    }


def test_cli_selftest(tmp_path):
    proc = subprocess.run(
        [sys.executable, "-m", "secrets_boundary", "selftest"],
        env=_cli_env(tmp_path), capture_output=True, text=True, timeout=60,
        cwd=str(tmp_path),
    )
    assert proc.returncode == 0, proc.stderr
    assert "selftest OK" in proc.stdout


def test_cli_build_summary_and_sidecar(tmp_path):
    home = tmp_path / "home"
    zcode_dir = home / ".zcode" / "v2"
    zcode_dir.mkdir(parents=True)
    (zcode_dir / "credentials.json").write_text(
        json.dumps({"api_key": FAKE_JSON_KEY}), encoding="utf-8"
    )
    proc = subprocess.run(
        [sys.executable, "-m", "secrets_boundary", "build"],
        env=_cli_env(home), capture_output=True, text=True, timeout=60,
        cwd=str(tmp_path),
    )
    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout)
    assert summary["unique_values"] >= 1
    assert summary["values_persisted"] is False
    assert FAKE_JSON_KEY not in proc.stdout  # values never printed
    fp_path = home / ".local" / "state" / "gcw" / "secrets-boundary" / "fingerprints.json"
    assert fp_path.is_file() and mode_of(fp_path) == 0o600

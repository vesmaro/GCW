"""Units for the argv_shield package (wave-2 + wave-3, incident #103 and
the distrobox-enter --env=K=v cmdline class).

Synthetic fixtures ONLY — no real credential values anywhere. Covers:
fingerprint matching (literal whole-token, key-value compositions,
opt-in derived base64/hex forms, length pre-filter, multi-label
attribution, malformed records, value-free errors), the TTL metadata
cache (fresh/stale/corrupt/missing, source-stat keying, refresh flag,
0600 + value-free on disk, TTL env override, derived env override),
the /proc sweep on fake proc trees (hit kinds, occurrences, uid filter,
unreadable entries, own-pid skip, comm sanitization, environ surface,
values never printed; plus one live /proc boundary test), CLI exit
codes 0/1/2 and the direct-file bootstrap mode, shell wrapper logic
(WARN default / strict opt-in / hook failure) via subprocess with a
stubbed PATH, the pinned pre-spawn budget (< 100 ms of CPU, in-process
and end-to-end) and the pinned environ-sweep budget (< 250 ms of CPU on
750 pids). The pins measure CPU time, not wall time: a median wall-clock
assert fails under scheduler contention (full suite on a pinned core set,
neighbouring sessions) while the guarded work is unchanged — CPU time
counts the work itself and stays stable when the process is preempted.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import resource
import stat as stat_mod
import subprocess
import sys
import time
from pathlib import Path

import pytest

from argv_shield import (
    ArgHit,
    DEFAULT_TTL_S,
    MATCH_BASE64,
    MATCH_HEX,
    MATCH_KV_BASE64,
    MATCH_KV_BASE64_NESTED,
    MATCH_KV_HEX,
    MATCH_KV_NESTED,
    MATCH_KEY_VALUE,
    MATCH_LITERAL,
    SURFACE_ARGV,
    SURFACE_ENVIRON,
    ShieldError,
    ShieldIndex,
    apply_rewrite,
    check_argv,
    env_file_text,
    load_index,
    parse_env_flags,
    plan_rewrite,
    resolve_derived,
    resolve_ttl,
    sweep_proc,
)
from argv_shield.cli import REAP_ENV, RUN_DIR, SHIM_GUARD_ENV
from argv_shield.registry_cache import (
    CACHE_VERSION,
    DERIVED_ENV,
    cache_path,
    source_path,
)
from argv_shield.rewrite import write_env_file
from argv_shield.scanner import ProcHit
from secrets_boundary.registry import (
    ENV_NAME_MARKER,
    WELL_KNOWN_ENV_NAMES,
    build_registry,
)

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
PKG_DIR = SCRIPTS_DIR / "argv_shield"
SHELL_SCRIPT = PKG_DIR / "shell" / "argv_shield.sh"

# ── synthetic fixture values (never real secrets) ────────────────────────
SECRET_FILE = "fake-provider-key-0042"
SECRET_ENV = "fake-env-token-0099"
SECRET_UNI = "фейк-ключ-0042"  # non-ascii synthetic, ≥ 8 chars
LABEL_FILE = "file:fake/credentials.json"  # unit-index label (not the store's)
LABEL_ENV = "env:FAKE_SHIELD_TOKEN"


def _store_file_label(home: Path) -> str:
    """The label the wave-1 store gives the synthetic credentials.json."""
    return f"file:{home}/.zcode/v2/credentials.json"


def sha16(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()[:16]


def _records() -> list[dict]:
    return [
        {"sha256": sha16(SECRET_FILE), "source": LABEL_FILE, "length": len(SECRET_FILE)},
        {"sha256": sha16(SECRET_ENV), "source": LABEL_ENV, "length": len(SECRET_ENV)},
        {"sha256": sha16(SECRET_UNI), "source": "file:fake/unicode.json", "length": len(SECRET_UNI)},
    ]


def mode_of(path: Path) -> int:
    return stat_mod.S_IMODE(path.stat().st_mode)


@pytest.fixture()
def sandbox_home(tmp_path, monkeypatch) -> Path:
    """HOME redirected to tmp; marker/well-known credential env scrubbed."""
    home = tmp_path / "home"
    home.mkdir()
    for name in list(os.environ):
        if ENV_NAME_MARKER.search(name) or name in WELL_KNOWN_ENV_NAMES:
            monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(home))
    return home


@pytest.fixture()
def shield_home(sandbox_home, monkeypatch) -> Path:
    """sandbox_home with the wave-1 store built from synthetic material:
    one value registered under two labels (file + env), one env-only."""
    home = sandbox_home
    zcode_dir = home / ".zcode" / "v2"
    zcode_dir.mkdir(parents=True)
    (zcode_dir / "credentials.json").write_text(
        json.dumps({"api_key": SECRET_FILE, "region": "eu-central-1"}),
        encoding="utf-8",
    )
    monkeypatch.setenv("FAKE_SHIELD_TOKEN", SECRET_ENV)
    monkeypatch.setenv("FAKE_DUP_TOKEN", SECRET_FILE)  # second label, same value
    build_registry()
    return home


# ── matcher ──────────────────────────────────────────────────────────────
def test_match_literal_whole_token_only():
    index = ShieldIndex.from_records(_records())
    assert index.match_str(SECRET_FILE) == ((LABEL_FILE, MATCH_LITERAL),)
    assert index.match_str(SECRET_FILE[:-1]) == ()   # fragment
    assert index.match_str("x" + SECRET_FILE) == ()  # prefix
    assert index.match_str(SECRET_FILE + "x") == ()  # suffix
    assert index.match_str("") == ()


def test_match_key_value_composition():
    index = ShieldIndex.from_records(_records())
    token = f"FAKE_API_KEY={SECRET_FILE}"
    assert index.match_str(token) == ((LABEL_FILE, MATCH_KEY_VALUE),)
    flag = f"--opt={SECRET_ENV}"
    assert index.match_str(flag) == ((LABEL_ENV, MATCH_KEY_VALUE),)
    # value part is a fragment -> nothing
    assert index.match_str(f"FAKE_API_KEY={SECRET_FILE[:-2]}") == ()
    # empty value part -> nothing
    assert index.match_str("FAKE_API_KEY=") == ()


def test_match_bytes_raw_cmdline_token_including_non_ascii():
    index = ShieldIndex.from_records(_records())
    assert index.match_bytes(SECRET_FILE.encode()) == ((LABEL_FILE, MATCH_LITERAL),)
    uni_label = "file:fake/unicode.json"
    assert index.match_bytes(SECRET_UNI.encode("utf-8")) == ((uni_label, MATCH_LITERAL),)
    assert index.match_bytes(f"K={SECRET_ENV}".encode()) == ((LABEL_ENV, MATCH_KEY_VALUE),)


def test_match_argv_positions_and_multi_label_attribution():
    records = _records() + [{"sha256": sha16(SECRET_FILE),
                             "source": "env:FAKE_DUP_TOKEN",
                             "length": len(SECRET_FILE)}]
    index = ShieldIndex.from_records(records)
    hits = index.match_argv(["podman", "run", SECRET_FILE, "img"])
    assert hits == [
        ArgHit(index=2, label=LABEL_FILE, match=MATCH_LITERAL),
        ArgHit(index=2, label="env:FAKE_DUP_TOKEN", match=MATCH_LITERAL),
    ]


def test_match_argv_rejects_non_string_without_embedding_value():
    class _Boom:
        def __repr__(self) -> str:
            return SECRET_FILE

        def __str__(self) -> str:
            return SECRET_FILE

    index = ShieldIndex.from_records(_records())
    with pytest.raises(TypeError) as excinfo:
        index.match_argv(["ok", _Boom()])
    assert SECRET_FILE not in str(excinfo.value)
    assert "must be str" in str(excinfo.value)


def test_malformed_records_skipped_and_counted():
    records = [
        "not-a-dict",
        None,
        {"sha256": "zzzz", "source": "x", "length": 5},          # bad fp
        {"sha256": sha16(SECRET_FILE), "source": "", "length": 5},  # empty label
        {"sha256": sha16(SECRET_FILE), "source": "env:OK", "length": True},  # bool length
        {"sha256": sha16(SECRET_FILE), "source": "env:OK", "length": -1},    # negative
        {"sha256": sha16(SECRET_FILE), "source": "env:OK", "length": len(SECRET_FILE)},
    ]
    index = ShieldIndex.from_records(records)
    assert index.skipped_records == 6
    assert index.value_count == 1
    assert index.match_str(SECRET_FILE) == (("env:OK", MATCH_LITERAL),)


def test_min_length_prefilter_blocks_short_tokens():
    long_value = "longenoughvalue-0042"
    index = ShieldIndex.from_records([
        {"sha256": sha16(long_value), "source": "env:X", "length": len(long_value)}
    ])
    assert index.match_str("short") == ()
    assert index.match_str(long_value) == (("env:X", MATCH_LITERAL),)


def test_empty_index_matches_nothing():
    index = ShieldIndex.from_records([])
    assert index.value_count == 0
    assert index.match_str(SECRET_FILE) == ()
    assert index.match_argv(["podman", SECRET_FILE]) == []


def test_check_argv_with_explicit_index_no_disk():
    index = ShieldIndex.from_records(_records())
    hits = check_argv(["podman", "-e", f"K={SECRET_ENV}", "img"], index=index)
    assert hits == [ArgHit(index=2, label=LABEL_ENV, match=MATCH_KEY_VALUE)]


def test_check_argv_uses_ttl_cached_store(shield_home):
    load_index()  # warm the cache
    hits = check_argv(["podman", SECRET_ENV])
    assert hits == [ArgHit(index=1, label=LABEL_ENV, match=MATCH_LITERAL)]
    dup = check_argv(["x", SECRET_FILE])
    labels = {hit.label for hit in dup}
    assert labels == {_store_file_label(shield_home), "env:FAKE_DUP_TOKEN"}


# ── derived forms (base64/hex), opt-in ───────────────────────────────────
def _b64(value: str) -> str:
    return base64.b64encode(value.encode()).decode("ascii")


def _hex(value: str, upper: bool = False) -> str:
    out = value.encode().hex()
    return out.upper() if upper else out


def _derived_records() -> list[dict]:
    return _records() + [
        {"sha256": sha16(_b64(SECRET_FILE)), "source": LABEL_FILE,
         "length": len(_b64(SECRET_FILE)), "kind": "base64"},
        {"sha256": sha16(_hex(SECRET_FILE)), "source": LABEL_FILE,
         "length": len(_hex(SECRET_FILE)), "kind": "hex"},
        {"sha256": sha16(_hex(SECRET_FILE, upper=True)), "source": LABEL_FILE,
         "length": len(_hex(SECRET_FILE, upper=True)), "kind": "hex"},
        {"sha256": sha16(_b64(SECRET_ENV)), "source": LABEL_ENV,
         "length": len(_b64(SECRET_ENV)), "kind": "base64"},
        {"sha256": sha16(_hex(SECRET_ENV)), "source": LABEL_ENV,
         "length": len(_hex(SECRET_ENV)), "kind": "hex"},
        {"sha256": sha16(_hex(SECRET_ENV, upper=True)), "source": LABEL_ENV,
         "length": len(_hex(SECRET_ENV, upper=True)), "kind": "hex"},
    ]


def test_derived_resolves_default_on_and_off_with_flag():
    """The index itself is flag-neutral; the PRODUCT default (ON since
    v2, measured FP=0) lives in resolve_derived and is applied by
    load_index (see test_resolve_derived_env_and_explicit)."""
    b64_token = _b64(SECRET_FILE)
    hex_token = _hex(SECRET_ENV)
    assert resolve_derived() is True              # product default: ON
    index_off = ShieldIndex.from_records(_derived_records(), derived=False)
    assert index_off.derived is False
    assert index_off.match_str(b64_token) == ()
    assert index_off.match_str(hex_token) == ()
    index_on = ShieldIndex.from_records(_derived_records(), derived=True)
    assert index_on.derived is True
    assert index_on.match_str(b64_token) == ((LABEL_FILE, MATCH_BASE64),)
    assert index_on.match_str(_hex(SECRET_FILE)) == ((LABEL_FILE, MATCH_HEX),)
    assert index_on.match_str(_hex(SECRET_FILE, upper=True)) == \
        ((LABEL_FILE, MATCH_HEX),)
    # a different registered value's hex form attributes its own label
    assert index_on.match_str(hex_token) == ((LABEL_ENV, MATCH_HEX),)
    # literal matching is unchanged by the flag
    assert index_on.match_str(SECRET_FILE) == ((LABEL_FILE, MATCH_LITERAL),)


def test_derived_key_value_composition_kinds():
    index = ShieldIndex.from_records(_derived_records(), derived=True)
    assert index.match_str(f"FAKE_API_KEY={_b64(SECRET_FILE)}") == \
        ((LABEL_FILE, MATCH_KV_BASE64),)
    assert index.match_str(f"--opt={_hex(SECRET_ENV)}") == \
        ((LABEL_ENV, MATCH_KV_HEX),)
    off = ShieldIndex.from_records(_derived_records())
    assert off.match_str(f"FAKE_API_KEY={_b64(SECRET_FILE)}") == ()


def test_derived_unknown_kind_record_skipped():
    records = _records() + [
        {"sha256": sha16("whatever-unknown"), "source": "env:X",
         "length": 10, "kind": "rot13"},
    ]
    index = ShieldIndex.from_records(records)
    assert index.skipped_records == 1
    assert index.record_count == 3


def test_legacy_records_without_kind_stay_literal():
    index = ShieldIndex.from_records(_records(), derived=True)
    assert index.derived_record_count == 0
    assert index.match_str(SECRET_FILE) == ((LABEL_FILE, MATCH_LITERAL),)
    # derived flag on a literal-only index matches nothing extra
    assert index.match_str(_b64(SECRET_FILE)) == ()


def test_derived_count_and_min_length():
    index = ShieldIndex.from_records(_derived_records(), derived=True)
    assert index.derived_record_count == 6
    assert index.record_count == 9
    assert index.value_count == 9  # all fingerprints distinct (3 values × forms)


def test_resolve_derived_env_and_explicit(monkeypatch):
    monkeypatch.delenv(DERIVED_ENV, raising=False)
    assert resolve_derived() is True          # measured-0 corpus -> default on
    monkeypatch.setenv(DERIVED_ENV, "0")
    assert resolve_derived() is False
    monkeypatch.setenv(DERIVED_ENV, "1")
    assert resolve_derived() is True
    monkeypatch.setenv(DERIVED_ENV, "garbage")
    assert resolve_derived() is False
    monkeypatch.setenv(DERIVED_ENV, "1")
    assert resolve_derived(False) is False    # explicit argument wins
    assert resolve_derived(True) is True


def test_load_index_derived_gating_is_match_time_not_cache(tmp_path):
    source = tmp_path / "fingerprints.json"
    _write_sidecar(source, _derived_records())
    cache = tmp_path / "cache.json"
    on = load_index(cache_file=cache, source_file=source, derived=True,
                    now=1000.0)
    assert on.index.derived is True
    assert on.index.match_str(_b64(SECRET_FILE)) == ((LABEL_FILE, MATCH_BASE64),)
    off = load_index(cache_file=cache, source_file=source, derived=False,
                     now=1000.0 + DEFAULT_TTL_S - 1)
    assert off.from_cache is True             # same cache serves both flags
    assert off.index.derived is False
    assert off.index.match_str(_b64(SECRET_FILE)) == ()


def test_build_registry_sidecar_has_kinds_and_first_seen_value_free(shield_home):
    sidecar = source_path()
    raw = sidecar.read_text(encoding="utf-8")
    doc = json.loads(raw)
    literal = [r for r in doc["records"]
               if r["sha256"] == sha16(SECRET_FILE) and r["kind"] == "literal"]
    assert literal and literal[0]["length"] == len(SECRET_FILE)
    # the value is registered under two labels (file + dup env)
    assert {r["source"] for r in literal} == {
        _store_file_label(shield_home), "env:FAKE_DUP_TOKEN",
    }
    b64_recs = [r for r in doc["records"]
                if r["sha256"] == sha16(_b64(SECRET_FILE)) and r["kind"] == "base64"]
    assert b64_recs and b64_recs[0]["length"] == len(_b64(SECRET_FILE))
    hex_recs = [r for r in doc["records"] if r["kind"] == "hex"]
    assert hex_recs
    today = time.strftime("%Y-%m-%d", time.gmtime())
    assert all(r.get("first_seen") == today for r in doc["records"])
    # neither the value nor any reversible derivative reaches disk
    for leak in (SECRET_FILE, SECRET_ENV, _b64(SECRET_FILE), _hex(SECRET_FILE)):
        assert leak not in raw


def test_rebuild_summary_reports_derived_records(tmp_path):
    home = tmp_path / "home"
    zcode_dir = home / ".zcode" / "v2"
    zcode_dir.mkdir(parents=True)
    (zcode_dir / "credentials.json").write_text(
        json.dumps({"api_key": SECRET_FILE}), encoding="utf-8")
    proc = _run_cli(["rebuild"], home, tmp_path)
    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout)
    assert summary["derived_records"] >= 1
    assert summary["records"] > summary["derived_records"]
    assert summary["values"] == 1          # one registered VALUE, not fps
    assert summary["records"] == summary["values"] + summary["derived_records"]


def test_cli_check_derived_flag_and_default_off_env(monkeypatch, shield_home, tmp_path):
    def _run_with_env(args: list[str], extra: dict[str, str]):
        env = _cli_env(shield_home) | extra
        return subprocess.run([sys.executable, "-m", "argv_shield", *args],
                              env=env, capture_output=True, text=True,
                              timeout=120, cwd=str(tmp_path))
    proc = _run_with_env(["check", "--", "podman", _b64(SECRET_FILE)],
                         {DERIVED_ENV: "0"})
    assert proc.returncode == 0, proc.stderr          # derived disabled via env
    proc = _run_with_env(["check", "--", "podman", _b64(SECRET_FILE)],
                         {DERIVED_ENV: "1"})
    assert proc.returncode == 1
    assert "(base64)" in proc.stderr
    assert _b64(SECRET_FILE) not in proc.stdout + proc.stderr
    proc = _run_with_env(["check", "--no-derived", "--", "podman",
                          _b64(SECRET_FILE)], {DERIVED_ENV: "1"})
    assert proc.returncode == 0                       # explicit flag wins over env
    proc = _run_with_env(["check", "--derived", "--json", "--",
                          "podman", "-e", f"K={_hex(SECRET_FILE)}", "img"], {})
    assert proc.returncode == 1
    payload = json.loads(proc.stdout)
    assert payload["hits"][0]["match"] == MATCH_KV_HEX


def test_derived_no_false_hits_on_clean_corpus():
    """The measured-FP contract as a unit: none of the derived forms of the
    synthetic values equals any token of a benign argv corpus (full live
    measurement: 770 real /proc + 791 synthetic tokens -> 0 hits)."""
    clean_tokens = [
        "/usr/bin/podman", "--privileged", "--rm", "-it", "run", "img",
        "IMAGE=registry.example/gcw:v1.2.3", "-e", "PATH=/usr/local/bin",
        "a3f9c2e81b47d605", "A3F9C2E81B47D605",
        hashlib.md5(b"corpus").hexdigest(), hashlib.sha1(b"corpus").hexdigest(),
        "cGFzc3dvcmQ=", "deadbeefdeadbeef", "0123456789abcdef",
        "ghcr.io/org/app@sha256:abcdef", "--opt=value", "K=V", "TOKEN=<none>",
        base64.b64encode(b"benign-payload!").decode(),
    ]
    universe = {_b64(SECRET_FILE), _b64(SECRET_FILE).rstrip("="),
                _b64(SECRET_ENV), _hex(SECRET_FILE), _hex(SECRET_ENV),
                _hex(SECRET_FILE, upper=True), _hex(SECRET_ENV, upper=True)}
    assert not (set(clean_tokens) & universe)


# ── registry cache ───────────────────────────────────────────────────────
def test_cache_written_private_and_value_free(shield_home):
    load = load_index()
    assert load.from_cache is False and load.cache_written is True
    cache_file = cache_path()
    assert cache_file.is_file()
    assert mode_of(cache_file) == 0o600
    assert mode_of(cache_file.parent) == 0o700
    raw = cache_file.read_text(encoding="utf-8")
    assert SECRET_FILE not in raw and SECRET_ENV not in raw
    assert "env:FAKE_SHIELD_TOKEN" in raw
    assert load.index.value_count >= 2


def test_fresh_cache_ignores_source_change_until_ttl(shield_home):
    first = load_index()
    assert first.from_cache is False
    new_secret = "fake-rotated-token-0777"
    sidecar = source_path()
    doc = json.loads(sidecar.read_text(encoding="utf-8"))
    doc["records"].append({"sha256": sha16(new_secret),
                           "source": "env:NEW_TOKEN", "length": len(new_secret)})
    sidecar.write_text(json.dumps(doc), encoding="utf-8")
    st = sidecar.stat()
    delta = 2_000_000_000
    os.utime(sidecar, ns=(st.st_atime_ns + delta, st.st_mtime_ns + delta))
    second = load_index()  # cache built moments ago, TTL not elapsed
    assert second.from_cache is True
    assert second.index.match_str(new_secret) == ()
    third = load_index(ttl=0)
    assert third.from_cache is False
    assert third.index.match_str(new_secret) == (("env:NEW_TOKEN", MATCH_LITERAL),)


def test_refresh_flag_bypasses_fresh_cache(shield_home):
    load_index()
    load = load_index(refresh=True)
    assert load.from_cache is False
    assert load.cache_written is True


def test_corrupt_cache_self_heals_from_source(shield_home):
    load_index()
    cache_path().write_text("{ broken json", encoding="utf-8")
    load = load_index()
    assert load.from_cache is False
    assert load.index.value_count >= 2
    assert json.loads(cache_path().read_text(encoding="utf-8"))["version"] == CACHE_VERSION


def test_missing_store_raises_shielderror_with_fix_hint(sandbox_home):
    with pytest.raises(ShieldError) as excinfo:
        load_index()
    message = str(excinfo.value)
    assert "fingerprint store missing" in message
    assert "rebuild" in message
    assert str(source_path()) in message


def test_missing_store_served_from_fresh_cache_within_ttl(shield_home):
    load_index()
    source_path().unlink()
    served = load_index()
    assert served.from_cache is True
    assert served.index.value_count >= 2
    with pytest.raises(ShieldError):
        load_index(ttl=0, now=time.time() + 10)  # stale + source gone


def _write_sidecar(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "updated_at": "synthetic",
                                "records": records}), encoding="utf-8")


def test_load_index_explicit_paths_and_stat_invalidation(tmp_path):
    source_a = tmp_path / "state-a" / "fingerprints.json"
    source_b = tmp_path / "state-b" / "fingerprints.json"
    cache_file = tmp_path / "cache" / "cache.json"
    _write_sidecar(source_a, _records())
    _write_sidecar(source_b, _records()[:1])
    first = load_index(cache_file=cache_file, source_file=source_a, now=1000.0)
    assert first.from_cache is False
    assert mode_of(cache_file) == 0o600
    assert mode_of(cache_file.parent) == 0o700
    second = load_index(cache_file=cache_file, source_file=source_a,
                        now=1000.0 + DEFAULT_TTL_S - 1)
    assert second.from_cache is True
    # different source path -> cache key mismatch -> reparse
    third = load_index(cache_file=cache_file, source_file=source_b, now=1001.0)
    assert third.from_cache is False
    assert third.index.value_count == 1


def test_ttl_env_override_and_garbage_fallback(monkeypatch):
    monkeypatch.setenv("GCW_ARGV_SHIELD_TTL", "42")
    assert resolve_ttl() == 42
    monkeypatch.setenv("GCW_ARGV_SHIELD_TTL", "abc")
    assert resolve_ttl() == DEFAULT_TTL_S
    monkeypatch.setenv("GCW_ARGV_SHIELD_TTL", "-5")
    assert resolve_ttl() == 0
    monkeypatch.delenv("GCW_ARGV_SHIELD_TTL")
    assert resolve_ttl() == DEFAULT_TTL_S
    assert resolve_ttl(7) == 7


@pytest.mark.parametrize("raw,expectation", [
    ("{ not json", "corrupt"),
    ('{"version": 1, "records": "x"}', "malformed"),
])
def test_corrupt_source_raises_with_rebuild_hint(tmp_path, raw, expectation):
    source_file = tmp_path / "fingerprints.json"
    source_file.write_text(raw, encoding="utf-8")
    with pytest.raises(ShieldError) as excinfo:
        load_index(cache_file=tmp_path / "cache.json", source_file=source_file)
    assert expectation in str(excinfo.value)
    assert "rebuild" in str(excinfo.value)


def test_empty_records_is_a_valid_empty_index(tmp_path):
    source_file = tmp_path / "fingerprints.json"
    _write_sidecar(source_file, [])
    load = load_index(cache_file=tmp_path / "cache.json", source_file=source_file)
    assert load.index.value_count == 0
    assert load.index.record_count == 0
    assert load.index.match_str(SECRET_FILE) == ()


# ── /proc sweep ──────────────────────────────────────────────────────────
def _make_fake_proc(base: Path, specs: dict[int, dict]) -> Path:
    proc = base / "proc"
    proc.mkdir()
    (proc / "notapid").mkdir()  # non-numeric entry: ignored
    (proc / "99999").write_text("junk", encoding="utf-8")  # numeric-named file
    for pid, spec in specs.items():
        proc_dir = proc / str(pid)
        proc_dir.mkdir()
        if "cmdline" in spec:
            args = spec["cmdline"]
            if isinstance(args, bytes):
                data = args
            else:
                data = b"".join(arg.encode("utf-8") + b"\0" for arg in args)
            (proc_dir / "cmdline").write_bytes(data)
        if "environ" in spec:
            entries = spec["environ"]
            if isinstance(entries, bytes):
                data = entries
            else:
                data = b"".join(item.encode("utf-8") + b"\0" for item in entries)
            (proc_dir / "environ").write_bytes(data)
        if "comm" in spec:
            (proc_dir / "comm").write_text(spec["comm"], encoding="utf-8")
    return proc


def test_sweep_reports_match_without_value(tmp_path):
    proc = _make_fake_proc(tmp_path, {
        4242: {"cmdline": ["podman", "run", SECRET_FILE, "img"], "comm": "podman"},
    })
    report = sweep_proc(ShieldIndex.from_records(_records()), root=proc)
    assert report.hits == [
        ProcHit(pid=4242, comm="podman", label=LABEL_FILE, occurrences=1,
                match=MATCH_LITERAL)
    ]
    assert report.args_checked == 4
    assert report.pids_scanned == 1
    assert report.own_pid == os.getpid()
    rendered = json.dumps([hit._asdict() for hit in report.hits])
    assert SECRET_FILE not in rendered


def test_sweep_counts_occurrences_per_kind(tmp_path):
    proc = _make_fake_proc(tmp_path, {
        4242: {"cmdline": ["podman", SECRET_FILE, "-e", f"K={SECRET_FILE}",
                           SECRET_FILE], "comm": "podman"},
    })
    report = sweep_proc(ShieldIndex.from_records(_records()), root=proc)
    # deterministic order: sorted by (pid, label, kind) — key-value < literal
    assert report.hits == [
        ProcHit(pid=4242, comm="podman", label=LABEL_FILE, occurrences=1,
                match=MATCH_KEY_VALUE),
        ProcHit(pid=4242, comm="podman", label=LABEL_FILE, occurrences=2,
                match=MATCH_LITERAL),
    ]


def test_sweep_hits_sorted_by_pid(tmp_path):
    proc = _make_fake_proc(tmp_path, {
        3000: {"cmdline": [SECRET_ENV], "comm": "b"},
        2000: {"cmdline": [SECRET_FILE], "comm": "a"},
    })
    report = sweep_proc(ShieldIndex.from_records(_records()), root=proc)
    assert [hit.pid for hit in report.hits] == [2000, 3000]


def test_sweep_filters_other_uid(tmp_path):
    proc = _make_fake_proc(tmp_path, {4242: {"cmdline": [SECRET_FILE]}})
    report = sweep_proc(ShieldIndex.from_records(_records()), root=proc,
                        uid=os.getuid() + 4242)
    # both numeric entries (the pid dir and the numeric junk file) are
    # foreign under this scan uid
    assert report.pids_other_uid == 2
    assert report.pids_scanned == 0
    assert report.hits == []


def test_sweep_counts_unreadable_and_missing_cmdline(tmp_path):
    proc = _make_fake_proc(tmp_path, {
        7: {"comm": "nocmdline"},            # cmdline file absent
        8: {"cmdline": [SECRET_FILE]},       # cmdline made unreadable below
    })
    (proc / "8" / "cmdline").chmod(0o000)
    report = sweep_proc(ShieldIndex.from_records(_records()), root=proc)
    assert report.pids_unreadable == 3  # pid 7, pid 8, and the "99999" file
    assert report.pids_scanned == 0
    assert report.hits == []


def test_sweep_empty_cmdline_is_scanned_clean(tmp_path):
    proc = _make_fake_proc(tmp_path, {9: {"cmdline": b"", "comm": "kthread"}})
    report = sweep_proc(ShieldIndex.from_records(_records()), root=proc)
    assert report.pids_scanned == 1
    assert report.args_checked == 0
    assert report.hits == []


def test_sweep_skips_own_pid(tmp_path):
    proc = _make_fake_proc(tmp_path, {4242: {"cmdline": [SECRET_FILE]}})
    report = sweep_proc(ShieldIndex.from_records(_records()), root=proc,
                        own_pid=4242)
    assert report.hits == []
    assert report.pids_scanned == 0


def test_sweep_sanitizes_comm(tmp_path):
    proc = _make_fake_proc(tmp_path, {
        5430: {"cmdline": [SECRET_FILE], "comm": "we\nird\tname"},
    })
    report = sweep_proc(ShieldIndex.from_records(_records()), root=proc)
    assert len(report.hits) == 1
    comm = report.hits[0].comm
    assert "\n" not in comm and "\t" not in comm
    assert comm == "we?ird?name"


def test_sweep_missing_proc_root_raises(tmp_path):
    with pytest.raises(ShieldError):
        sweep_proc(ShieldIndex.from_records(_records()),
                   root=tmp_path / "nonexistent")


def test_sweep_live_proc_read_only_boundary():
    report = sweep_proc(ShieldIndex.from_records([]), root="/proc")
    assert report.pids_seen >= 1
    assert report.hits == []
    assert report.uid == os.getuid()
    assert report.root == "/proc"


# ── /proc sweep: environ surface (v2) ────────────────────────────────────
def test_sweep_environ_key_value_hit(tmp_path):
    proc = _make_fake_proc(tmp_path, {
        4242: {"cmdline": ["podman", "server"],
               "environ": ["PATH=/usr/bin", f"FAKE_API_KEY={SECRET_FILE}",
                           "HOME=/srv/fake-home"], "comm": "server"},
    })
    report = sweep_proc(ShieldIndex.from_records(_records()), root=proc)
    assert report.hits == [
        ProcHit(pid=4242, comm="server", label=LABEL_FILE, occurrences=1,
                match=MATCH_KEY_VALUE, surface=SURFACE_ENVIRON)
    ]
    assert report.environ_checked == 3
    assert report.args_checked == 2
    assert report.environ_unreadable == 0
    rendered = json.dumps([hit._asdict() for hit in report.hits])
    assert SECRET_FILE not in rendered      # the value never surfaces


def test_sweep_environ_literal_entry_and_argv_same_pid_order(tmp_path):
    proc = _make_fake_proc(tmp_path, {
        500: {"cmdline": [SECRET_ENV, SECRET_FILE],
              "environ": [SECRET_FILE],  # entry without '=' matches literal
              "comm": "x"},
    })
    report = sweep_proc(ShieldIndex.from_records(_records()), root=proc)
    assert report.hits == [
        ProcHit(pid=500, comm="x", label=LABEL_ENV, occurrences=1,
                match=MATCH_LITERAL, surface=SURFACE_ARGV),
        ProcHit(pid=500, comm="x", label=LABEL_FILE, occurrences=1,
                match=MATCH_LITERAL, surface=SURFACE_ARGV),
        ProcHit(pid=500, comm="x", label=LABEL_FILE, occurrences=1,
                match=MATCH_LITERAL, surface=SURFACE_ENVIRON),
    ]  # same pid+label+kind: argv surface sorts before environ


def test_sweep_include_environ_false(tmp_path):
    proc = _make_fake_proc(tmp_path, {
        4242: {"cmdline": ["run"], "environ": [f"K={SECRET_FILE}"]},
    })
    report = sweep_proc(ShieldIndex.from_records(_records()), root=proc,
                        include_environ=False)
    assert report.hits == []
    assert report.environ_checked == 0
    assert report.pids_scanned == 1


def test_sweep_environ_own_pid_skipped(tmp_path):
    proc = _make_fake_proc(tmp_path, {
        4242: {"cmdline": ["x"], "environ": [f"K={SECRET_FILE}"]},
    })
    report = sweep_proc(ShieldIndex.from_records(_records()), root=proc,
                        own_pid=4242)
    assert report.hits == []
    assert report.pids_scanned == 0


def test_sweep_environ_unreadable_counted_not_fatal(tmp_path):
    proc = _make_fake_proc(tmp_path, {
        8: {"cmdline": ["ok"], "environ": [f"K={SECRET_FILE}"]},
    })
    (proc / "8" / "environ").chmod(0o000)
    report = sweep_proc(ShieldIndex.from_records(_records()), root=proc)
    assert report.environ_unreadable == 1
    assert report.pids_scanned == 1
    assert report.hits == []


def test_sweep_environ_missing_or_empty_is_scanned_clean(tmp_path):
    proc = _make_fake_proc(tmp_path, {
        7: {"cmdline": ["kthread"]},                    # raced-away environ
        9: {"cmdline": ["kernel"], "environ": b""},     # empty (kernel-like)
    })
    report = sweep_proc(ShieldIndex.from_records(_records()), root=proc)
    assert report.pids_scanned == 2
    assert report.environ_checked == 0
    # missing environ file = mid-sweep race: counted, never fatal;
    # an EMPTY environ (kernel threads, zombies) is a normal clean read
    assert report.environ_unreadable == 1
    assert report.hits == []


# ── CLI ──────────────────────────────────────────────────────────────────
def _cli_env(home: Path) -> dict:
    return {
        "HOME": str(home),
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONPATH": str(SCRIPTS_DIR),
    }


def _run_cli(args: list[str], home: Path, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "argv_shield", *args],
        env=_cli_env(home), capture_output=True, text=True, timeout=120,
        cwd=str(cwd),
    )


def test_cli_sweep_clean_exit_zero(shield_home, tmp_path):
    proc = _run_cli(["sweep"], shield_home, tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert "0 hit(s)" in proc.stdout
    assert SECRET_FILE not in proc.stdout and SECRET_ENV not in proc.stdout


def test_cli_sweep_json_clean(shield_home, tmp_path):
    proc = _run_cli(["sweep", "--json"], shield_home, tmp_path)
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["hits"] == []
    assert payload["registry_values"] >= 2
    assert payload["uid"] == os.getuid()
    for field in ("pids_seen", "pids_scanned", "pids_other_uid",
                  "pids_unreadable", "args_checked", "own_pid", "root"):
        assert field in payload


def _wait_cmdline_token(pid: int, token: bytes, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as fh:
                if token in fh.read().split(b"\0"):
                    return
        except OSError:
            pass
        time.sleep(0.05)
    pytest.fail(f"child pid {pid} argv never exposed the synthetic token")


def test_cli_sweep_detects_live_process_and_never_prints_value(
        shield_home, tmp_path):
    child = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)", SECRET_ENV],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        _wait_cmdline_token(child.pid, SECRET_ENV.encode())
        proc = _run_cli(["sweep"], shield_home, tmp_path)
        assert proc.returncode == 1, proc.stderr
        assert f"pid={child.pid}" in proc.stdout
        assert LABEL_ENV in proc.stdout
        assert "MATCH" in proc.stdout
        combined = proc.stdout + proc.stderr
        assert SECRET_ENV not in combined
        assert SECRET_FILE not in combined
    finally:
        child.terminate()
        child.wait(timeout=15)


def test_cli_sweep_missing_store_exit_two(sandbox_home, tmp_path):
    proc = _run_cli(["sweep"], sandbox_home, tmp_path)
    assert proc.returncode == 2
    assert "fingerprint store missing" in proc.stderr
    assert "Traceback" not in proc.stderr


def test_cli_check_clean_is_silent_exit_zero(shield_home, tmp_path):
    proc = _run_cli(["check", "--", "podman", "ps"], shield_home, tmp_path)
    assert proc.returncode == 0
    assert proc.stdout == "" and proc.stderr == ""


def test_cli_check_literal_hit_exit_one(shield_home, tmp_path):
    proc = _run_cli(["check", "--", "podman", "run", SECRET_ENV],
                    shield_home, tmp_path)
    assert proc.returncode == 1
    assert "argv[2]" in proc.stderr
    assert LABEL_ENV in proc.stderr
    assert "(literal)" in proc.stderr
    assert proc.stdout == ""
    assert SECRET_ENV not in proc.stdout + proc.stderr


def test_cli_check_key_value_hit_exit_one(shield_home, tmp_path):
    proc = _run_cli(["check", "--", "podman", "-e", f"K={SECRET_FILE}", "img"],
                    shield_home, tmp_path)
    assert proc.returncode == 1
    assert "argv[2]" in proc.stderr
    assert "(key-value)" in proc.stderr
    assert SECRET_FILE not in proc.stdout + proc.stderr


def test_cli_check_json_hit(shield_home, tmp_path):
    proc = _run_cli(["check", "--json", "--", "podman", "-e",
                     f"K={SECRET_FILE}", "img"], shield_home, tmp_path)
    assert proc.returncode == 1
    payload = json.loads(proc.stdout)
    # the synthetic value is registered under two source labels
    assert payload["count"] == 2
    assert all(hit["index"] == 2 and hit["match"] == MATCH_KEY_VALUE
               for hit in payload["hits"])
    assert {hit["label"] for hit in payload["hits"]} == {
        _store_file_label(shield_home), "env:FAKE_DUP_TOKEN",
    }
    assert SECRET_FILE not in proc.stdout


def test_cli_check_clean_args_with_leading_dashes(shield_home, tmp_path):
    proc = _run_cli(["check", "--", "podman", "--privileged", "--rm", "-it"],
                    shield_home, tmp_path)
    assert proc.returncode == 0
    assert proc.stdout == "" and proc.stderr == ""


def test_cli_check_missing_store_exit_two(sandbox_home, tmp_path):
    proc = _run_cli(["check", "--", "podman", "ps"], sandbox_home, tmp_path)
    assert proc.returncode == 2
    assert "fingerprint store missing" in proc.stderr
    assert "Traceback" not in proc.stderr


def test_cli_rebuild_builds_store_and_cache(tmp_path):
    home = tmp_path / "home"
    zcode_dir = home / ".zcode" / "v2"
    zcode_dir.mkdir(parents=True)
    (zcode_dir / "credentials.json").write_text(
        json.dumps({"api_key": SECRET_FILE}), encoding="utf-8")
    proc = _run_cli(["rebuild"], home, tmp_path)
    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout)
    assert summary["values"] >= 1
    assert summary["cache_written"] is True
    assert summary["values_persisted"] is False
    cache_file = home / ".local" / "state" / "gcw" / "argv-shield" / \
        "fingerprints-cache.json"
    assert cache_file.is_file() and mode_of(cache_file) == 0o600
    assert SECRET_FILE not in cache_file.read_text(encoding="utf-8")
    sweep = _run_cli(["sweep"], home, tmp_path)
    assert sweep.returncode == 0, sweep.stderr


def test_direct_file_mode_rebuild_bootstraps_without_pythonpath(tmp_path):
    """`python3 -I .../__main__.py` must self-bootstrap scripts/ (the -I
    mode ignores PYTHONPATH and sys.path[0]) — the shell-hook path."""
    home = tmp_path / "home"
    zcode_dir = home / ".zcode" / "v2"
    zcode_dir.mkdir(parents=True)
    (zcode_dir / "credentials.json").write_text(
        json.dumps({"api_key": SECRET_FILE}), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-I", str(PKG_DIR / "__main__.py"), "rebuild"],
        env={"HOME": str(home), "PATH": os.environ.get("PATH", "/usr/bin:/bin")},
        capture_output=True, text=True, timeout=120, cwd=str(tmp_path),
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["values"] >= 1


# ── shell wrappers ───────────────────────────────────────────────────────
@pytest.fixture()
def stub_bin(tmp_path) -> Path:
    """Stub podman/distrobox that never echoes arguments (only $1 + argc),
    so leaked values cannot hide in the stub output itself."""
    bindir = tmp_path / "stubbin"
    bindir.mkdir()
    for name in ("podman", "distrobox"):
        stub = bindir / name
        stub.write_text(
            '#!/usr/bin/env bash\nprintf \'STUB %s argc=%d\\n\' "$1" "$#"\n',
            encoding="utf-8",
        )
        stub.chmod(0o755)
    return bindir


def _run_shell(body: str, home: Path, stub: Path) -> subprocess.CompletedProcess:
    env = {
        "HOME": str(home),
        # PYTHONPATH deliberately NOT set: the hook bootstraps itself and
        # runs under -I, which ignores PYTHONPATH anyway.
        "PATH": f"{stub}:{os.environ.get('PATH', '/usr/bin:/bin')}",
    }
    return subprocess.run(["bash", "-c", body], env=env, capture_output=True,
                          text=True, timeout=120)


def test_wrapper_warn_default_reports_and_runs(shield_home, stub_bin):
    body = (f'source "{SHELL_SCRIPT}"; '
            f"podman run -e FAKE_API_KEY={SECRET_FILE} img")
    proc = _run_shell(body, shield_home, stub_bin)
    assert proc.returncode == 0, proc.stderr
    assert "STUB run argc=4" in proc.stdout          # the real binary ran
    assert "[argv_shield]" in proc.stderr
    assert "WARN" in proc.stderr
    assert "(key-value)" in proc.stderr
    assert _store_file_label(shield_home) in proc.stderr
    assert SECRET_FILE not in proc.stdout + proc.stderr


def test_wrapper_strict_refuses_before_spawn(shield_home, stub_bin):
    body = (f'source "{SHELL_SCRIPT}"; GCW_ARGV_SHIELD=strict '
            f"podman run -e FAKE_API_KEY={SECRET_FILE} img")
    proc = _run_shell(body, shield_home, stub_bin)
    assert proc.returncode == 1
    assert "STUB" not in proc.stdout                 # never spawned
    assert "strict" in proc.stderr
    assert "refusing" in proc.stderr
    assert _store_file_label(shield_home) in proc.stderr
    assert SECRET_FILE not in proc.stdout + proc.stderr


def test_wrapper_clean_call_is_silent(shield_home, stub_bin):
    body = f'source "{SHELL_SCRIPT}"; podman --version'
    proc = _run_shell(body, shield_home, stub_bin)
    assert proc.returncode == 0
    assert "STUB" in proc.stdout
    assert "[argv_shield]" not in proc.stderr


def test_wrapper_distrobox_literal_hit(shield_home, stub_bin):
    body = f'source "{SHELL_SCRIPT}"; distrobox enter {SECRET_ENV}'
    proc = _run_shell(body, shield_home, stub_bin)
    assert proc.returncode == 0
    assert "STUB enter argc=2" in proc.stdout
    assert LABEL_ENV in proc.stderr
    assert "(literal)" in proc.stderr
    assert SECRET_ENV not in proc.stdout + proc.stderr


def test_wrapper_hook_failure_warn_runs_unchecked(tmp_path, stub_bin):
    empty_home = tmp_path / "nohome"
    empty_home.mkdir()
    body = f'source "{SHELL_SCRIPT}"; podman ps'
    proc = _run_shell(body, empty_home, stub_bin)
    assert proc.returncode == 0
    assert "STUB" in proc.stdout                     # fail-open in WARN
    assert "hook failure" in proc.stderr


def test_wrapper_hook_failure_strict_refuses(tmp_path, stub_bin):
    empty_home = tmp_path / "nohome"
    empty_home.mkdir()
    body = f'source "{SHELL_SCRIPT}"; GCW_ARGV_SHIELD=strict podman ps'
    proc = _run_shell(body, empty_home, stub_bin)
    assert proc.returncode == 1
    assert "STUB" not in proc.stdout                 # fail-closed in strict
    assert "hook failure" in proc.stderr


# ── v3: nested --env=KEY=value composition (matcher + sweep) ─────────────
def test_match_nested_env_composition():
    """The distrobox-enter shape: wave-2 saw 0 here — the regression."""
    index = ShieldIndex.from_records(_records())
    hits = index.match_argv(["podman", "exec", f"--env=VAULT_TOKEN={SECRET_FILE}",
                             "ctr", "sh"])
    assert hits == [ArgHit(index=2, label=LABEL_FILE, match=MATCH_KV_NESTED)]


def test_match_key_value_level_unchanged():
    """Single composition keeps the wave-2 key-value level; the
    flag-prefixed double composition lands one level deeper (nested)."""
    index = ShieldIndex.from_records(_records())
    hits = index.match_argv([f"K={SECRET_FILE}", f"-e=K={SECRET_FILE}"])
    assert [h.match for h in hits] == [MATCH_KEY_VALUE, MATCH_KV_NESTED]


def test_match_nested_value_containing_equals():
    """--env=K=A=B: the value is A=B — found at the KEY boundary."""
    value = "AA==BB-cc-DD"
    index = ShieldIndex.from_records(
        [{"sha256": sha16(value), "source": "file:x.json", "length": len(value)}])
    hits = index.match_argv([f"--env=K={value}"])
    assert len(hits) == 1 and hits[0].match == MATCH_KV_NESTED


def test_match_nested_derived_gating():
    value = SECRET_ENV
    b64 = base64.b64encode(value.encode()).decode()
    rec = {"sha256": sha16(b64), "source": LABEL_ENV, "length": len(b64),
           "kind": "base64"}
    index = ShieldIndex.from_records([rec], derived=True)
    hits = index.match_argv([f"--env=X={b64}"])
    assert hits == [ArgHit(index=0, label=LABEL_ENV,
                           match=MATCH_KV_BASE64_NESTED)]
    assert ShieldIndex.from_records([rec], derived=False).match_argv(
        [f"--env=X={b64}"]) == []


def test_sweep_detects_distrobox_env_argv_without_printing_value(tmp_path):
    proc = _make_fake_proc(tmp_path, {
        4242: {"cmdline": ["podman", "exec", "--interactive",
                           f"--env=VAULT_TOKEN={SECRET_FILE}", "ctr"],
               "comm": "podman"},
    })
    report = sweep_proc(ShieldIndex.from_records(_records()), root=proc)
    assert report.hits == [
        ProcHit(pid=4242, comm="podman", label=LABEL_FILE, occurrences=1,
                match=MATCH_KV_NESTED)
    ]
    rendered = json.dumps([hit._asdict() for hit in report.hits])
    assert SECRET_FILE not in rendered


# ── v3: env-flag -> env-file rewrite plan ────────────────────────────────
def _index() -> ShieldIndex:
    return ShieldIndex.from_records(_records())


def test_parse_env_flags_forms():
    argv = ["podman", "exec", "--env=A=1", "-e", "B=2", "-e=C=3", "-eD=4",
            "--env=E", "--env-file", "f.env", "ctr", "sh", "-c", "--env=INNER=x"]
    flags = parse_env_flags(argv)
    # -eD=4: merged short form (-eKEY=value), GNU glued style — parsed
    # like every other form (never silently skipped); -env=E pass-through
    # carries no value; INNER (after CONTAINER) is not podman's option.
    assert [(f.key, f.span) for f in flags] == [("A", 1), ("B", 2), ("C", 1),
                                                ("D", 1)]
    assert all(f.value != "x" for f in flags)


def test_plan_moves_merged_short_form():
    argv = ["podman", "run", f"-eVAULT={SECRET_FILE}", "--env", "LANG=x", "img"]
    plan = plan_rewrite(_index(), argv)
    assert [(e.key, e.span) for e in plan.moved] == [("VAULT", 1)]
    assert plan.values == (("VAULT", SECRET_FILE),)


def test_plan_moves_only_registered_values():
    argv = ["podman", "exec", f"--env=VAULT_TOKEN={SECRET_FILE}",
            "--env=LANG=en_US.UTF-8", "-e", f"T={SECRET_ENV}", "ctr"]
    plan = plan_rewrite(_index(), argv)
    assert [e.key for e in plan.moved] == ["VAULT_TOKEN", "T"]
    assert plan.values == (("VAULT_TOKEN", SECRET_FILE), ("T", SECRET_ENV))
    assert plan.insert_at == 2
    assert plan.kept_hits == ()


def test_plan_key_collision_stays_unmoved():
    """A registered key re-assigned later by a plain flag: moving it would
    invert precedence — so nothing moves, kept_hits reports it."""
    argv = ["podman", "run", f"--env=K={SECRET_FILE}", "--env", "K=safe", "img"]
    plan = plan_rewrite(_index(), argv)
    assert plan.moved == ()
    assert [e.key for e in plan.kept_hits] == ["K"]
    assert plan.empty


def test_apply_rewrite_shape_and_precedence():
    argv = ["podman", "exec", f"--env=A={SECRET_FILE}", "--env=LANG=x",
            f"-e", f"B={SECRET_ENV}", "ctr", "echo", "hi"]
    plan = plan_rewrite(_index(), argv)
    out = apply_rewrite(argv, plan, Path("/run/private.env"))
    assert out == ["podman", "exec", "--env-file=/run/private.env",
                   "--env=LANG=x", "ctr", "echo", "hi"]
    # a KEPT flag of a moved key would win over the file — the plan never
    # creates that situation (collision rule), and unrelated order is
    # byte-identical:
    assert SECRET_FILE not in " ".join(out) and SECRET_ENV not in " ".join(out)


def test_env_file_text_and_private_permissions(tmp_path):
    run_dir = tmp_path / "run"
    text = env_file_text([("A", "1"), ("B", "x=y")])
    assert text == "A=1\nB=x=y\n"
    path = write_env_file([("A", SECRET_FILE)], run_dir)
    assert mode_of(path) == 0o600
    assert mode_of(run_dir) == 0o700
    assert path.read_text(encoding="utf-8") == f"A={SECRET_FILE}\n"


# ── v3: exec command (end-to-end against a stub real binary) ────────────
@pytest.fixture()
def real_stub(tmp_path) -> tuple[Path, Path]:
    """Fake "real podman": records its argv (and the env-file content while
    the guarded process is alive) into a dump, exits 7 to test rc
    propagation."""
    dump = tmp_path / "dump.txt"
    stub = tmp_path / "realpodman"
    stub.write_text(
        "#!/bin/sh\n"
        'i=0; for a in "$@"; do printf "argv[%d]=%s\\n" "$i" "$a" >> "$DUMP"; '
        "i=$((i+1)); done\n"
        'for a in "$@"; do case "$a" in --env-file=*) '
        'printf "envfile:" >> "$DUMP"; cat "${a#--env-file=}" >> "$DUMP";; esac; done\n'
        'printf "guard=%s\\n" "${GCW_ARGV_SHIELD_SHIM:-}" >> "$DUMP"\n'
        "exit 7\n",
        encoding="utf-8",
    )
    stub.chmod(0o755)
    return stub, dump


def _run_exec(home: Path, stub: Path, args: list[str],
              extra_env: dict[str, str] | None = None,
              dump: Path | None = None) -> subprocess.CompletedProcess:
    env = {
        "HOME": str(home),
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "DUMP": str(dump) if dump is not None else "",
    }
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-I", str(PKG_DIR / "__main__.py"), "exec", "--",
         str(stub), *args],
        env=env, capture_output=True, text=True, timeout=120,
    )


def test_exec_moves_registered_env_and_propagates_rc(shield_home, real_stub):
    stub, dump = real_stub
    dump.parent.mkdir(parents=True, exist_ok=True)
    proc = _run_exec(shield_home, stub, [
        "exec", "--interactive", f"--env=VAULT_TOKEN={SECRET_FILE}",
        "--env=LANG=en_US.UTF-8", f"--env=DISTROBOX_ENTER_PATH=/p", "ctr", "sh",
    ], dump=dump)
    assert proc.returncode == 7                      # child rc propagated
    assert dump.exists()
    recorded = dump.read_text(encoding="utf-8")
    argv_part = "\n".join(l for l in recorded.splitlines() if l.startswith("argv["))
    assert SECRET_FILE not in argv_part              # value gone from argv
    assert "--env-file=" in argv_part                # replaced in place
    assert f"envfile:VAULT_TOKEN={SECRET_FILE}" in recorded  # moved, intact
    assert f"--env=LANG=en_US.UTF-8" in argv_part    # non-secret kept
    assert "guard=1" in recorded                     # loop guard on the child
    assert "[argv_shield]" in proc.stderr and "moved" in proc.stderr
    assert SECRET_FILE not in proc.stdout + proc.stderr
    # env-file removed once the guarded process exited:
    run_dir = Path(RUN_DIR).expanduser()
    assert run_dir.is_dir() and list(run_dir.glob("env-*.env")) == []


def test_exec_clean_argv_passthrough(shield_home, real_stub):
    stub, dump = real_stub
    proc = _run_exec(shield_home, stub, ["exec", "--env=LANG=x", "ctr"],
                     dump=dump)
    assert proc.returncode == 7
    recorded = dump.read_text(encoding="utf-8")
    assert "--env-file=" not in recorded
    assert "--env=LANG=x" in recorded
    assert proc.stderr == ""


def test_exec_off_env_skips_rewrite(shield_home, real_stub):
    stub, dump = real_stub
    proc = _run_exec(shield_home, stub, ["exec", f"--env=K={SECRET_FILE}", "ctr"],
                     extra_env={"GCW_ARGV_SHIELD": "off"}, dump=dump)
    assert proc.returncode == 7
    assert f"argv[1]=--env=K={SECRET_FILE}" in dump.read_text(encoding="utf-8")
    assert proc.stderr == ""


def test_exec_loop_guard_skips_rewrite(shield_home, real_stub):
    """Already-guarded child reaching another shim must exec verbatim —
    no fork chain, no double env-file."""
    stub, dump = real_stub
    _run_exec(shield_home, stub, ["exec", f"--env=K={SECRET_FILE}", "ctr"],
              extra_env={SHIM_GUARD_ENV: "1"}, dump=dump)
    recorded = dump.read_text(encoding="utf-8")
    assert f"argv[1]=--env=K={SECRET_FILE}" in recorded  # verbatim
    assert "--env-file=" not in recorded


def test_exec_missing_store_warns_and_runs(tmp_path, real_stub):
    empty_home = tmp_path / "nohome"
    empty_home.mkdir()
    stub, dump = real_stub
    proc = _run_exec(empty_home, stub, ["exec", "ps"], dump=dump)
    assert proc.returncode == 7
    assert dump.exists()
    assert "hook failure" in proc.stderr


def test_exec_missing_store_strict_refuses(tmp_path, real_stub):
    empty_home = tmp_path / "nohome"
    empty_home.mkdir()
    stub, dump = real_stub
    proc = _run_exec(empty_home, stub, ["exec", "ps"],
                     extra_env={"GCW_ARGV_SHIELD": "strict"}, dump=dump)
    assert proc.returncode == 2
    assert not dump.exists()


# ── v3 exec exit-code contract (README: load-bearing against re-entry
# retry loops — pinned by tests, not prose) ────────────────────────────
def test_exec_missing_binary_exits_127(shield_home):
    """Absent exec target -> EXACTLY 127, the shell not-found code that
    host-spawn / distrobox-host-exec retry loops key on."""
    proc = subprocess.run(
        [sys.executable, "-I", str(PKG_DIR / "__main__.py"), "exec", "--",
         str(shield_home / "no-such-podman"), "ps"],
        env={"HOME": str(shield_home),
             "PATH": os.environ.get("PATH", "/usr/bin:/bin")},
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 127
    assert "command not found" in proc.stderr


def test_exec_not_executable_exits_126(shield_home, tmp_path):
    """Non-executable target -> EXACTLY 126 (no fork: nothing ran)."""
    nonexec = tmp_path / "podman-noexec"
    nonexec.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    nonexec.chmod(0o644)
    proc = subprocess.run(
        [sys.executable, "-I", str(PKG_DIR / "__main__.py"), "exec", "--",
         str(nonexec), "ps"],
        env={"HOME": str(shield_home),
             "PATH": os.environ.get("PATH", "/usr/bin:/bin")},
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 126


def test_exec_not_executable_after_move_exits_126(shield_home, tmp_path):
    """Fork path (env-file written, then the guarded exec fails): the
    conduit must propagate 126 and still unlink the env-file."""
    nonexec = tmp_path / "podman-noexec2"
    nonexec.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    nonexec.chmod(0o644)
    proc = subprocess.run(
        [sys.executable, "-I", str(PKG_DIR / "__main__.py"), "exec", "--",
         str(nonexec), "exec", f"--env=VAULT_TOKEN={SECRET_FILE}", "ctr"],
        env={"HOME": str(shield_home),
             "PATH": os.environ.get("PATH", "/usr/bin:/bin")},
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 126
    run_dir = Path(RUN_DIR).expanduser()
    assert list(run_dir.glob("env-*.env")) == []
    assert SECRET_FILE not in proc.stdout + proc.stderr


def test_exec_strict_refuses_uncollidable_move(shield_home, real_stub):
    """Collision + strict: the value cannot be moved safely — refuse."""
    stub, dump = real_stub
    proc = _run_exec(shield_home, stub,
                     ["run", f"--env=K={SECRET_FILE}", "--env", "K=safe", "img"],
                     extra_env={"GCW_ARGV_SHIELD": "strict"}, dump=dump)
    assert proc.returncode == 1
    assert not dump.exists()


def test_exec_reaps_stale_env_files(shield_home, real_stub):
    stub, dump = real_stub
    run_dir = Path(RUN_DIR).expanduser()
    run_dir.mkdir(parents=True, exist_ok=True)
    stale = run_dir / "env-old.env"
    stale.write_text("A=1\n", encoding="utf-8")
    old = time.time() - 999_999
    os.utime(stale, (old, old))
    proc = _run_exec(shield_home, stub, ["exec", "ps"],
                     extra_env={REAP_ENV: "3600"}, dump=dump)
    assert proc.returncode == 7
    assert not stale.exists()


# ── v3: shield-env export (compose-side distrobox-enter patch) ──────────
def _run_shield_env(home: Path, extra: dict[str, str]) -> subprocess.CompletedProcess:
    env = {"HOME": str(home), "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    env.update(extra)
    return subprocess.run(
        [sys.executable, "-I", str(PKG_DIR / "__main__.py"), "shield-env"],
        env=env, capture_output=True, text=True, timeout=60,
    )


def test_shield_env_moves_registered_and_lists_names(shield_home):
    proc = _run_shield_env(shield_home, {
        "VAULT_TESTK": SECRET_FILE, "PLAIN_VAR": "nothing-special",
        # a denied name (SHELL is in distrobox's own dump denylist)
        # carrying a registered value must NOT move; HOME stays intact:
        "SHELL": SECRET_ENV,
    })
    assert proc.returncode == 0
    lines = proc.stdout.splitlines()
    path, names = lines[0], lines[1] if len(lines) > 1 else ""
    assert names.split() == ["VAULT_TESTK"]        # denied/noneval skipped
    p = Path(path)
    assert p.is_file() and mode_of(p) == 0o600
    assert p.read_text(encoding="utf-8") == f"VAULT_TESTK={SECRET_FILE}\n"
    assert SECRET_FILE not in proc.stdout + proc.stderr


def test_shield_env_clean_is_quiet_two_empty_lines(shield_home):
    proc = _run_shield_env(shield_home, {"PLAIN_VAR": "nothing-special"})
    assert proc.returncode == 0
    assert proc.stdout.splitlines()[:2] == ["", ""]


def test_shield_env_missing_store_degrades_empty(sandbox_home):
    proc = _run_shield_env(sandbox_home, {"VAULT_TESTK": SECRET_FILE})
    assert proc.returncode == 0
    assert proc.stdout.splitlines()[:2] == ["", ""]


# ── v3: distrobox-enter patcher (compose-side choke point) ──────────────
ENVPATCH = PKG_DIR / "shell" / "install_distrobox_envfile.sh"

FAKE_ENTER = """#!/bin/sh
set -eu
container_name="$1"
result_command="exec"
	result_command="${result_command}
		--interactive"
	set +o xtrace
	# filter the environment so that we do not have strange variables
	result_command="${result_command}
		$(printenv | grep '=' | grep -Ev '"|`|\\$' |
		grep -Ev '^(CONTAINER_ID|FPATH|HOST|HOSTNAME|HOME|PATH|PROFILEREAD|PWD|SHELL|XDG_SEAT|XDG_VTNR|XDG_.*_DIRS|^_)' |
		sed 's/ /\\ /g' | sed 's/^\\(.*\\)$/--env=\\1/g')"
	result_command="${result_command}
		${container_name}"
printf '%s\\n' "$result_command" | tr -d '\\t'
"""


def _fake_enter(tmp_path) -> Path:
    f = tmp_path / "distrobox-enter"
    f.write_text(FAKE_ENTER, encoding="utf-8")
    f.chmod(0o755)
    return f


def test_envfile_patch_round_trip_and_semantics(shield_home, tmp_path):
    fake = _fake_enter(tmp_path)
    original = fake.read_text(encoding="utf-8")
    r = subprocess.run(["sh", str(ENVPATCH), "--file", str(fake)],
                       env={"HOME": str(shield_home), "PATH": os.environ.get("PATH", "/usr/bin:/bin")},
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    patched = fake.read_text()
    assert "GCW-ARGV-SHIELD-ENVFILE v3 BEGIN" in patched
    assert (tmp_path / "distrobox-enter.pre-gcw-envfile").read_text() == original
    # the composer block must be builtin-only: no PATH sed/awk/head
    # (same re-entry hazard class as a proxy python3), and the protocol
    # parsed by parameter expansion
    block = patched.split("ENVFILE v3 BEGIN", 1)[1].split("ENVFILE v3 END", 1)[0]
    assert " sed" not in block and "| sed" not in block and "awk" not in block
    assert "head" not in block and "tail" not in block
    assert "${gcw_shield_out%%" in block and "${gcw_shield_out#*" in block

    # run the patched composer: the secret moves to the env-file, the
    # classic printenv dump loses it, non-secrets survive
    out = subprocess.run(
        ["sh", str(fake), "ctrname"],
        env={"HOME": str(shield_home), "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
             "VAULT_TESTK": SECRET_FILE, "PLAIN_VAR": "ok-1"},
        capture_output=True, text=True, timeout=60,
    )
    assert out.returncode == 0, out.stderr
    assert "--env-file=" in out.stdout
    assert f"--env=VAULT_TESTK={SECRET_FILE}" not in out.stdout
    assert "--env=PLAIN_VAR=ok-1" in out.stdout
    assert SECRET_FILE not in out.stdout
    ef = [w.split("=", 1)[1] for w in out.stdout.split() if w.startswith("--env-file=")][0]
    p = Path(ef)
    assert mode_of(p) == 0o600 and p.read_text(encoding="utf-8") == f"VAULT_TESTK={SECRET_FILE}\n"

    # idempotent re-apply: still exactly one block, semantics unchanged
    subprocess.run(["sh", str(ENVPATCH), "--file", str(fake)],
                   env={"HOME": str(shield_home)}, capture_output=True, timeout=60, check=True)
    assert patched.count("ENVFILE v3 BEGIN") == fake.read_text().count("ENVFILE v3 BEGIN") == 1

    # uninstall restores
    r = subprocess.run(["sh", str(ENVPATCH), "--uninstall", "--file", str(fake)],
                       env={"HOME": str(shield_home)}, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0
    assert fake.read_text() == original


def test_envfile_patch_refuses_when_anchor_missing(tmp_path, shield_home):
    fake = tmp_path / "distrobox-enter"
    fake.write_text("#!/bin/sh\necho different upstream\n", encoding="utf-8")
    r = subprocess.run(["sh", str(ENVPATCH), "--file", str(fake)],
                       env={"HOME": str(shield_home), "PATH": "/usr/bin:/bin"},
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 2
    assert "anchor" in r.stderr
    assert fake.read_text() == "#!/bin/sh\necho different upstream\n"


# ── performance (pinned budget, wave-2 spec: < 100 ms of CPU per guarded
# call; CPU time keeps the pin deterministic under scheduler contention) ──
def _perf_records(count: int) -> list[dict]:
    records = []
    for i in range(count):
        value = "fv-" + hashlib.sha256(f"perf-{i}".encode()).hexdigest()[:24]
        records.append({"sha256": sha16(value), "source": f"perf:{i}",
                        "length": len(value)})
    return records


def test_check_argv_budget_under_100ms_in_process():
    records = _perf_records(250) + [
        {"sha256": sha16(SECRET_FILE), "source": LABEL_FILE,
         "length": len(SECRET_FILE)},
    ]
    index = ShieldIndex.from_records(records)
    argv = [f"arg{i}" for i in range(23)] + [SECRET_FILE]
    timings = []
    for _ in range(5):
        start = time.process_time()
        hits = index.match_argv(argv)
        timings.append(time.process_time() - start)
    assert hits == [ArgHit(index=23, label=LABEL_FILE, match=MATCH_LITERAL)]
    median = sorted(timings)[2]
    assert median < 0.100, f"check_argv took {median * 1000:.1f} ms CPU (budget 100 ms)"


def test_hook_end_to_end_budget_under_100ms(shield_home):
    load_index()  # warm the cache before timing
    tokens = [f"arg{i}" for i in range(20)]
    cmd = [sys.executable, "-I", str(PKG_DIR / "__main__.py"),
           "check", "--", *tokens]
    env = {"HOME": str(shield_home),
           "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    timings = []
    for _ in range(5):
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        proc = subprocess.run(cmd, env=env, capture_output=True, timeout=30)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        timings.append((after.ru_utime - before.ru_utime)
                       + (after.ru_stime - before.ru_stime))
        assert proc.returncode == 0
    median = sorted(timings)[2]
    assert median < 0.100, f"hook e2e median {median * 1000:.1f} ms CPU (budget 100 ms)"


# ── performance: environ sweep budget (v2 spec: < 250 ms of CPU on 750 pids) ──
def test_sweep_environ_budget_under_250ms_on_750_pids(tmp_path):
    """Pinned v2 budget: full sweep (argv + environ) over a synthetic
    750-process proc tree must stay under 250 ms of CPU (median of 3)."""
    specs = {pid: {"cmdline": ["podman", "run", f"img-{pid}"],
                   "environ": ["PATH=/usr/bin", "HOME=/srv/fake-home",
                               f"VAR_{pid}=value-{pid}"]}
             for pid in range(1, 751)}
    proc = _make_fake_proc(tmp_path, specs)
    index = ShieldIndex.from_records(_records())
    timings = []
    for _ in range(3):
        start = time.process_time()
        report = sweep_proc(index, root=proc, own_pid=-1)
        timings.append(time.process_time() - start)
    median = sorted(timings)[1]
    assert report.pids_scanned == 750
    assert report.environ_checked == 750 * 3
    assert report.hits == []
    assert median < 0.250, f"environ sweep median {median * 1000:.1f} ms CPU (budget 250 ms)"

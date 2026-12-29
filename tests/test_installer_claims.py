"""Install-claims manifest (board card ffeabe0d; contract
drafts/installer-claims-contract-2026-12-19.md §7 test matrix).

Covers the six mandated cases (§7.1) and the fail-closed extras (§7.2):
the canary EXCLUDE (byte-for-byte zero ops), expired-TTL REFUSE,
glob/traversal/abs REFUSE, vanished WARN + proceed, report wiring,
default-unchanged pin, corrupt/version refusals, add-time
engine-content refusals, remove + re-arm, fingerprint drift WARN,
(а)/(б)/(б') scope pins, the absent-file fast path, confirm semantics,
duplicate add, TTL bounds, the pinned fingerprint formula, and the
dry-run report.

Test hygiene: every manifest lives under ``tmp_path`` via
``XDG_CONFIG_HOME`` (monkeypatch) — the REAL profile at
~/.distrobox/ubuntu/home/.zcode and ~/.config/gcw get ZERO operations;
CLI add tests additionally pin ALL profile-home env overrides to tmp
(the add-time validation resolves every engine profile's roots from the
current environment).
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from installer import claims as claims_mod
from installer import root_gate
from installer.__main__ import main
from installer.claims import (
    CLAIMS_SCHEMA_VERSION,
    Claim,
    ClaimsDocument,
    claim_expiry_date,
    claims_file_path,
    listing_fingerprint,
    load_claims_for_gate,
    load_document,
)
from installer.errors import (
    INSTALL_CLAIMS,
    ROOT_COLLISION,
    UNCLAIMED_ROOT,
    InstallerError,
)
from installer.ownership import REGISTRY_VERSION, Ownership, resolve_key
from installer.plan import Seed
from installer.profiles.zcode import ZcodeTargets
from installer.translations import MARKER_BEGIN

TESTS = Path(__file__).resolve().parent
FIXTURE_SUPPORT = TESTS / "fixtures" / "hub_f2" / "support.py"

_spec = importlib.util.spec_from_file_location("hub_f2_support", FIXTURE_SUPPORT)
support = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(support)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

CLAIMED_AT = "2026-12-19T12:00:00+00:00"


def claim_rec(name: str, fp: str, *, claimed_at: str = CLAIMED_AT, ttl: int = 90,
              reason: str = "foreign harness territory (test fixture)") -> dict:
    return {
        "path": name,
        "reason": reason,
        "claimed_at": claimed_at,
        "ttl_days": ttl,
        "fingerprint": fp,
    }


def write_manifest(xdg: Path, doc: dict) -> Path:
    path = xdg / "gcw" / "install-claims.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path


def foreign_dir(zhome: Path, name: str = "workspace") -> Path:
    """A foreign top-level dir with a file AND a subdir with content."""
    d = zhome / name
    (d / "nested").mkdir(parents=True, exist_ok=True)
    (d / "state.json").write_text("{\"mode\": \"foreign\"}\n", encoding="utf-8")
    (d / "nested" / "deep.txt").write_text("foreign bytes\n", encoding="utf-8")
    return d


def snapshot(root: Path) -> dict[str, str]:
    """Recursive identity: sorted relpath -> sha256(bytes) for files,
    marker for dirs (catches added/removed entries and any byte change)."""
    out: dict[str, str] = {}
    if not root.exists():
        return {"<absent>": "true"}
    for p in sorted(root.rglob("*")):
        rel = str(p.relative_to(root))
        if p.is_dir() and not p.is_symlink():
            out[rel + "/"] = "dir"
        else:
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def zcode_targets(tmp: Path) -> ZcodeTargets:
    return ZcodeTargets(zhome=tmp / ".zcode")


def _preflight(tmp: Path, *, claims=None, ownership: Ownership | None = None):
    targets = zcode_targets(tmp)
    return root_gate.run_preflight(
        profile_name="zcode",
        targets=targets,
        target_dirs=targets.target_dirs(),
        ownership=ownership or Ownership(),
        finals={},
        claims=claims,
    )


def _rec(path: Path, *, profile: str = "copilot", surface: str = "copilot",
         kind: str = "skill", rec_id: str = "intruder",
         digest: str = "sha256:x") -> dict:
    return {
        "path": str(path),
        "profile": profile,
        "surface": surface,
        "kind": kind,
        "id": rec_id,
        "digest": digest,
        "installed_at": "2026-12-17T00:00:00Z",
        "installed_via": "standalone",
    }


def _write_registry(state: Path, records: list[dict]) -> None:
    state.mkdir(parents=True, exist_ok=True)
    doc = {"version": REGISTRY_VERSION, "records": records}
    (state / "ownership.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


class _FakeTTY:
    """stdin double: isatty() True, one scripted line for input()."""

    def __init__(self, line: str) -> None:
        self._buf = io.StringIO(line)

    def isatty(self) -> bool:  # pragma: no cover - trivial
        return True

    def readline(self) -> str:
        return self._buf.readline()


@pytest.fixture()
def f2_src(tmp_path: Path) -> Path:
    return support.make_source(tmp_path, history=False)


def _engine_for(tmp_path: Path, src: Path):
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    return support.make_engine("zcode", src, state)


@pytest.fixture()
def isolated_homes(monkeypatch, tmp_path: Path) -> Path:
    """ALL profile-home env overrides pinned to tmp — the add-time
    validation resolves every engine profile's roots from the CURRENT
    environment, so an unpinned override would stat the REAL profile."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("ZCODE_HOME", str(tmp_path / ".zcode"))
    monkeypatch.setenv("COPILOT_HOME", str(tmp_path / ".copilot"))
    monkeypatch.setenv("PI_AGENTS_DIR", str(tmp_path / ".agents"))
    monkeypatch.setenv("PI_AGENT_DIR", str(tmp_path / ".pi-agent"))
    return tmp_path


# ---------------------------------------------------------------------------
# §7.1 — the six mandated cases
# ---------------------------------------------------------------------------


def test_canary_claimed_dir_excluded_byte_for_byte(tmp_path, f2_src, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    engine = _engine_for(tmp_path, f2_src)
    zhome = engine.targets.zhome
    workspace = foreign_dir(zhome)
    write_manifest(
        tmp_path / "xdg",
        {
            "schema_version": CLAIMS_SCHEMA_VERSION,
            "claims": [claim_rec("workspace", listing_fingerprint(workspace))],
        },
    )
    before = snapshot(workspace)
    outcome = engine.install(Seed.all())
    assert outcome.rolled_back == []
    assert outcome.installed
    assert snapshot(workspace) == before, "a claimed dir is EXCLUDE: zero ops"
    assert not (workspace / ".gcw-backup").exists()
    assert outcome.claims_applied == [f"workspace @ {zhome}"]


def test_expired_ttl_refuses(tmp_path, f2_src, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    engine = _engine_for(tmp_path, f2_src)
    zhome = engine.targets.zhome
    workspace = foreign_dir(zhome)
    expired_at = (
        datetime.now(timezone.utc) - timedelta(days=95)
    ).isoformat()
    ttl = 90
    expiry_date = claim_expiry_date(
        Claim(
            path="workspace", reason="r", claimed_at=expired_at, ttl_days=ttl,
            fingerprint=listing_fingerprint(workspace),
        )
    )
    write_manifest(
        tmp_path / "xdg",
        {
            "schema_version": CLAIMS_SCHEMA_VERSION,
            "claims": [claim_rec("workspace", listing_fingerprint(workspace),
                                 claimed_at=expired_at, ttl=ttl)],
        },
    )
    before = snapshot(zhome)
    with pytest.raises(InstallerError) as e:
        engine.install(Seed.all())
    assert e.value.code == INSTALL_CLAIMS
    assert expiry_date in e.value.message
    with pytest.raises(InstallerError) as e2:
        engine.install(Seed.all(), dry_run=True)
    assert e2.value.code == INSTALL_CLAIMS
    assert snapshot(zhome) == before, "the refusal must precede any mutation"


def test_glob_and_traversal_and_abs_refuse(tmp_path, f2_src, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    engine = _engine_for(tmp_path, f2_src)
    foreign_dir(engine.targets.zhome)
    for bad in ("*.md", "../escape", "/etc/escape"):
        write_manifest(
            tmp_path / "xdg",
            {
                "schema_version": CLAIMS_SCHEMA_VERSION,
                "claims": [claim_rec(bad, "sha256:" + "0" * 64)],
            },
        )
        with pytest.raises(InstallerError) as e:
            load_document(claims_file_path())
        assert e.value.code == INSTALL_CLAIMS
        with pytest.raises(InstallerError) as e2:
            engine.install(Seed.all())
        assert e2.value.code == INSTALL_CLAIMS


def test_vanished_claim_warns_and_install_proceeds(tmp_path, f2_src, monkeypatch,
                                                   capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    engine = _engine_for(tmp_path, f2_src)
    zhome = engine.targets.zhome
    workspace = foreign_dir(zhome)
    fp = listing_fingerprint(workspace)
    write_manifest(
        tmp_path / "xdg",
        {
            "schema_version": CLAIMS_SCHEMA_VERSION,
            "claims": [claim_rec("workspace", fp)],
        },
    )
    import shutil

    shutil.rmtree(workspace)  # the claimed dir vanished after the claim
    outcome = engine.install(Seed.all())
    assert outcome.rolled_back == []
    assert outcome.installed
    assert any(
        "installer claims remove" in w and "vanished" in w
        for w in outcome.warnings
    ), "W1 prune hint must ride the warning channel"
    assert "claims=" not in outcome.summary(), "a vanished claim never applied"
    from installer.__main__ import _print_outcome

    _print_outcome(outcome)
    captured = capsys.readouterr()
    assert "installer claims remove" in captured.err


def test_claims_in_report(tmp_path, f2_src, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    engine = _engine_for(tmp_path, f2_src)
    zhome = engine.targets.zhome
    workspace = foreign_dir(zhome)
    hooks = zhome / "hooks"
    hooks.mkdir()
    (hooks / "pre.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    write_manifest(
        tmp_path / "xdg",
        {
            "schema_version": CLAIMS_SCHEMA_VERSION,
            "claims": [
                claim_rec("workspace", listing_fingerprint(workspace)),
                claim_rec("hooks", listing_fingerprint(hooks)),
            ],
        },
    )
    outcome = engine.install(Seed.all())
    assert "claims=2" in outcome.summary()
    assert sorted(outcome.claims_applied) == sorted(
        [f"workspace @ {zhome}", f"hooks @ {zhome}"]
    )
    from installer.__main__ import _print_outcome

    _print_outcome(outcome)
    out = capsys.readouterr().out
    assert out.count("claimed-exclude:") == 2
    # dry run reports the same would-apply set
    dry = engine.install(Seed.all(), dry_run=True)
    assert sorted(dry.claims_applied) == sorted(outcome.claims_applied)
    assert "claims=2" in dry.summary()
    # GateReport.checks gains the excluded-N line (after the (г) line);
    # the registry the install saved keeps (б') quiet on the re-run
    saved = Ownership.load(engine.state_root / "ownership.json")
    report = _preflight(tmp_path, claims=load_claims_for_gate(), ownership=saved)
    assert report.checks[-2] == "(г) native/foreign content: clean"
    assert report.checks[-1] == (
        "claims: excluded 2 claimed dir(s) (EXCLUDE, zero ops)"
    )


def test_no_manifest_default_refuse_unchanged(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    zhome = tmp_path / ".zcode"
    foreign_dir(zhome)
    assert load_claims_for_gate() is None  # absent file fast path
    with pytest.raises(InstallerError) as e:
        _preflight(tmp_path)
    assert e.value.code == UNCLAIMED_ROOT
    # the today-verbatim message shape
    assert "[G1-UNCLAIMED-ROOT]" in e.value.message
    assert "non-GCW non-native content" in e.value.message
    # byte-identical-behavior pin on a CLEAN root: claims=None vs an
    # empty document produce identical GateReports
    clean_root = tmp_path / "clean"
    clean_root.joinpath(".zcode").mkdir(parents=True)
    r_none = _preflight(clean_root, claims=None)
    r_empty = _preflight(
        clean_root,
        claims=ClaimsDocument(schema_version=CLAIMS_SCHEMA_VERSION, claims={}),
    )
    assert r_none.checks == r_empty.checks
    assert r_none.claims_applied == r_empty.claims_applied == []
    assert r_none.claims_warn == r_empty.claims_warn == []


# ---------------------------------------------------------------------------
# §7.2 — fail-closed extras
# ---------------------------------------------------------------------------


def test_corrupt_json_refuses(tmp_path, f2_src, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    engine = _engine_for(tmp_path, f2_src)
    zhome = engine.targets.zhome
    foreign_dir(zhome)
    path = write_manifest(
        tmp_path / "xdg",
        {"schema_version": CLAIMS_SCHEMA_VERSION, "claims": []},
    )
    path.write_text('{"schema_version": 1,', encoding="utf-8")  # truncated
    before = snapshot(zhome)
    with pytest.raises(InstallerError) as e:
        engine.install(Seed.all())
    assert e.value.code == INSTALL_CLAIMS
    assert snapshot(zhome) == before, "nothing mutated on a corrupt manifest"


def test_schema_version_mismatch_refuses(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    base = {"claims": [claim_rec("workspace", "sha256:" + "0" * 64)]}
    # newer version -> the pinned NEWER message
    path = write_manifest(tmp_path / "xdg", {**base, "schema_version": 2})
    with pytest.raises(InstallerError) as e:
        load_document(path)
    assert e.value.code == INSTALL_CLAIMS
    assert "NEWER than this engine understands" in e.value.message
    # non-int version -> refuse
    path = write_manifest(tmp_path / "xdg", {**base, "schema_version": "1"})
    with pytest.raises(InstallerError) as e:
        load_document(path)
    assert e.value.code == INSTALL_CLAIMS
    # missing version -> accepted as 1 (registry precedent)
    path = write_manifest(tmp_path / "xdg", base)
    doc = load_document(path)
    assert doc.schema_version == CLAIMS_SCHEMA_VERSION


def test_claiming_engine_content_refuses_add(isolated_homes, monkeypatch):
    tmp_path = isolated_homes
    state = tmp_path / "state"
    zhome = tmp_path / ".zcode"
    (zhome / "skills").mkdir(parents=True)  # native
    recorded = zhome / "skills" / "rec-target"
    recorded.mkdir(parents=True)
    _write_registry(
        state,
        [_rec(Path(resolve_key(recorded)), profile="zcode", surface="zcode")],
    )
    (tmp_path / ".agents" / "sig.md").mkdir(parents=True)  # signature-shaped dir (pi shelf *.md)
    manifest = claims_file_path()
    cases = [
        # native
        ["claims", "add", "--path", "skills", "--reason", "r", "--yes",
         "--state-root", str(state)],
        # recorded in the ownership registry
        ["claims", "add", "--path", "rec-target", "--reason", "r", "--yes",
         "--state-root", str(state)],
        # signature-shaped (pi shelf *.md)
        ["claims", "add", "--path", "sig.md", "--reason", "r", "--yes",
         "--state-root", str(state)],
        # engine-internal names (schema-level)
        ["claims", "add", "--path", ".gcw-backup", "--reason", "r", "--yes",
         "--state-root", str(state)],
        ["claims", "add", "--path", ".gcw-stage-x", "--reason", "r", "--yes",
         "--state-root", str(state)],
        # nonexistent under any profile root
        ["claims", "add", "--path", "ghost-dir", "--reason", "r", "--yes",
         "--state-root", str(state)],
    ]
    for argv in cases:
        with pytest.raises(InstallerError) as e:
            main(argv)
        assert e.value.code == INSTALL_CLAIMS
    assert not manifest.exists(), "nothing written on refusals"


def test_add_nonexistent_target_refuses(isolated_homes):
    tmp_path = isolated_homes
    with pytest.raises(InstallerError) as e:
        main(["claims", "add", "--path", "nowhere", "--reason", "r", "--yes",
              "--state-root", str(tmp_path / "state")])
    assert e.value.code == INSTALL_CLAIMS
    assert "claims document existing foreign territory" in e.value.message
    assert "nothing named 'nowhere'" in e.value.message


def test_remove_then_rearm(tmp_path, f2_src, isolated_homes):
    # isolated_homes pins XDG AND every profile-home override: the add-time
    # validation resolves all engine roots from the CURRENT environment
    tmp_path = isolated_homes
    engine = _engine_for(tmp_path, f2_src)
    zhome = engine.targets.zhome
    workspace = foreign_dir(zhome)
    state = str(engine.state_root)
    rc = main(["claims", "add", "--path", "workspace", "--reason", "legacy dir",
               "--yes", "--state-root", state])
    assert rc == 0
    outcome = engine.install(Seed.all())
    assert outcome.claims_applied == [f"workspace @ {zhome}"]
    assert main(["claims", "remove", "--path", "workspace", "--yes",
                 "--state-root", state]) == 0
    with pytest.raises(InstallerError) as e:
        engine.install(Seed.all())
    assert e.value.code == UNCLAIMED_ROOT, "remove re-arms the default"
    with pytest.raises(InstallerError) as e2:
        main(["claims", "remove", "--path", "workspace", "--yes",
              "--state-root", state])
    assert e2.value.code == INSTALL_CLAIMS
    assert "no claim for 'workspace'" in e2.value.message


def test_fingerprint_drift_warns_but_excludes(tmp_path, f2_src, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    engine = _engine_for(tmp_path, f2_src)
    zhome = engine.targets.zhome
    workspace = foreign_dir(zhome)
    fp = listing_fingerprint(workspace)
    write_manifest(
        tmp_path / "xdg",
        {
            "schema_version": CLAIMS_SCHEMA_VERSION,
            "claims": [claim_rec("workspace", fp)],
        },
    )
    (workspace / "churn.txt").write_text("harness churn\n", encoding="utf-8")
    drifted = listing_fingerprint(workspace)
    outcome = engine.install(Seed.all())
    assert outcome.rolled_back == []
    assert outcome.installed, "drift warns, install proceeds"
    w = [x for x in outcome.warnings if "fingerprint drift" in x]
    assert w, "W2 warning expected"
    assert fp[:12] in w[0] and drifted[:12] in w[0]
    assert (workspace / "churn.txt").read_text(encoding="utf-8") == "harness churn\n"
    assert outcome.claims_applied == [], "a drifted claim is not counted applied"


def test_inert_claim_recorded_name_not_counted(tmp_path, f2_src, monkeypatch):
    """Pin (а): a claim whose name the registry records AFTER the add
    (the D-MH1 migration shape) is INERT — the install proceeds, the
    claim is not counted applied, no `claims:` report line, no W2 even
    when the listing drifted (contract §3.3 property 1 + addendum
    2026-12-20: the registry holds the truth about engine-attributed
    bytes)."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    engine = _engine_for(tmp_path, f2_src)
    zhome = engine.targets.zhome
    workspace = foreign_dir(zhome)
    fp = listing_fingerprint(workspace)
    write_manifest(
        tmp_path / "xdg",
        {
            "schema_version": CLAIMS_SCHEMA_VERSION,
            "claims": [claim_rec("workspace", fp)],
        },
    )
    # the migration records the claimed dir (AT it) after the claim...
    _write_registry(
        engine.state_root,
        [_rec(Path(resolve_key(workspace)), profile="zcode", surface="zcode",
              rec_id="workspace")],
    )
    # ...and the listing drifts — inert must skip BEFORE the fp check
    (workspace / "churn.txt").write_text("drift\n", encoding="utf-8")
    outcome = engine.install(Seed.all())
    assert outcome.rolled_back == []
    assert outcome.installed
    assert outcome.claims_applied == [], "inert claim never counts applied"
    assert not any("fingerprint drift" in w for w in outcome.warnings), "no W2 on engine-attributed bytes"
    assert "claims=" not in outcome.summary()
    saved = Ownership.load(engine.state_root / "ownership.json")
    report = _preflight(tmp_path, claims=load_claims_for_gate(), ownership=saved)
    assert not any(c.startswith("claims:") for c in report.checks)


def test_inert_claim_native_name_silent(tmp_path, monkeypatch):
    """Pin (б): a HAND-WRITTEN manifest claiming a NATIVE name
    (schema-valid at load — only the CLI refuses it at add time) is
    inert: not counted, no W2, no `claims:` line; the (г) line stays
    today's shape."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    zhome = tmp_path / ".zcode"
    skills = zhome / "skills"
    skills.mkdir(parents=True)  # empty: the skills ROLE dir is a separate (г) subject with no native set — clean slate
    write_manifest(
        tmp_path / "xdg",
        {
            "schema_version": CLAIMS_SCHEMA_VERSION,
            "claims": [claim_rec("skills", listing_fingerprint(skills))],
        },
    )
    report = _preflight(tmp_path, claims=load_claims_for_gate())
    assert report.claims_applied == []
    assert report.claims_warn == []
    assert not any(c.startswith("claims:") for c in report.checks)
    assert "(г) native/foreign content: clean" in report.checks


def test_expired_ttl_refuses_even_for_native_name(tmp_path, monkeypatch):
    """Pin (в): verdict-order pin — TTL expiry REFUSES BEFORE the inert
    skip: attribution never legitimizes an expired document entry
    (contract §3.3 property 4, addendum 2026-12-20)."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    zhome = tmp_path / ".zcode"
    skills = zhome / "skills"
    skills.mkdir(parents=True)  # empty: the claim targets the ROOT-role name
    expired_at = (datetime.now(timezone.utc) - timedelta(days=95)).isoformat()
    write_manifest(
        tmp_path / "xdg",
        {
            "schema_version": CLAIMS_SCHEMA_VERSION,
            "claims": [
                claim_rec(
                    "skills", listing_fingerprint(skills),
                    claimed_at=expired_at, ttl=90,
                )
            ],
        },
    )
    with pytest.raises(InstallerError) as e:
        _preflight(tmp_path, claims=load_claims_for_gate())
    assert e.value.code == INSTALL_CLAIMS
    assert "[G1-CLAIMS]" in e.value.message
    assert "expired" in e.value.message


def test_scope_pin_passes_ab_unchanged(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    zhome = tmp_path / ".zcode"
    workspace = foreign_dir(zhome)
    write_manifest(
        tmp_path / "xdg",
        {
            "schema_version": CLAIMS_SCHEMA_VERSION,
            "claims": [claim_rec("workspace", listing_fingerprint(workspace))],
        },
    )
    # (б): a foreign GCW marker block in the same root refuses DESPITE the
    # manifest — claims never whitelist GCW-writer evidence
    (zhome / "FOREIGN.md").write_text(
        f"{MARKER_BEGIN}\nforeign block\n<!-- gcw:end -->\n", encoding="utf-8"
    )
    with pytest.raises(InstallerError) as e:
        _preflight(tmp_path, claims=load_claims_for_gate())
    assert e.value.code == ROOT_COLLISION
    (zhome / "FOREIGN.md").unlink()
    # (б'): this profile's unrecorded GCW signature refuses with a claims
    # file present — claims apply to root roles only
    sig = zhome / "skills" / "intruder-skill"
    sig.mkdir(parents=True)
    (sig / "SKILL.md").write_text("---\nname: intruder\n---\n", encoding="utf-8")
    with pytest.raises(InstallerError) as e2:
        _preflight(tmp_path, claims=load_claims_for_gate())
    assert e2.value.code == UNCLAIMED_ROOT


def test_fast_path_absent_file(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert load_claims_for_gate() is None
    tmp_path.joinpath(".zcode").mkdir(parents=True)  # clean root
    report = _preflight(tmp_path, claims=None)
    assert report.claims_applied == []
    assert report.claims_warn == []
    assert not any(c.startswith("claims:") for c in report.checks)
    # the (г) line stays exactly today's shape
    assert "(г) native/foreign content: clean" in report.checks


def test_confirm_semantics_add(monkeypatch, capsys, isolated_homes):
    tmp_path = isolated_homes
    zhome = tmp_path / ".zcode" / "workspace"
    zhome.mkdir(parents=True)
    (zhome / "f.txt").write_text("x\n", encoding="utf-8")
    argv = ["claims", "add", "--path", "workspace", "--reason", "r",
            "--state-root", str(tmp_path / "state")]
    manifest = claims_file_path()
    # non-TTY without --yes -> exit 2, record printed, NOT written
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    assert main(argv) == 2
    assert "claim record:" in capsys.readouterr().out
    assert not manifest.exists()
    # non-TTY with --yes -> written
    assert main(argv + ["--yes"]) == 0
    assert manifest.exists()
    stored = manifest.read_bytes()
    # interactive decline -> 2, unchanged
    monkeypatch.setattr(sys, "stdin", _FakeTTY("n\n"))
    capsys.readouterr()
    assert main(["claims", "remove", "--path", "workspace",
                 "--state-root", str(tmp_path / "state")]) == 2
    assert manifest.read_bytes() == stored
    # interactive y -> 0, removed
    monkeypatch.setattr(sys, "stdin", _FakeTTY("y\n"))
    assert main(["claims", "remove", "--path", "workspace",
                 "--state-root", str(tmp_path / "state")]) == 0
    assert json.loads(manifest.read_text(encoding="utf-8"))["claims"] == []


def test_confirm_semantics_non_tty_remove(monkeypatch, capsys, isolated_homes):
    """Non-TTY remove without --yes refuses with exit 2 and the pinned
    line; --yes proceeds."""
    tmp_path = isolated_homes
    zhome = tmp_path / ".zcode" / "workspace"
    zhome.mkdir(parents=True)
    assert main(["claims", "add", "--path", "workspace", "--reason", "r",
                 "--yes", "--state-root", str(tmp_path / "state")]) == 0
    manifest = claims_file_path()
    before = manifest.read_bytes()
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    rc = main(["claims", "remove", "--path", "workspace",
               "--state-root", str(tmp_path / "state")])
    assert rc == 2
    err_out = capsys.readouterr().out
    assert "refusing to remove without --yes (non-interactive)" in err_out
    assert manifest.read_bytes() == before


def test_duplicate_add_refuses(monkeypatch, capsys, isolated_homes):
    tmp_path = isolated_homes
    zhome = tmp_path / ".zcode" / "workspace"
    zhome.mkdir(parents=True)
    state = str(tmp_path / "state")
    argv = ["claims", "add", "--path", "workspace", "--reason", "r", "--yes",
            "--state-root", state]
    assert main(argv) == 0
    manifest = claims_file_path()
    original = manifest.read_bytes()
    with pytest.raises(InstallerError) as e:
        main(argv)
    assert e.value.code == INSTALL_CLAIMS
    assert "already exists; remove it first" in e.value.message
    assert manifest.read_bytes() == original, "the original record is unchanged"


def test_ttl_bounds(monkeypatch, isolated_homes):
    tmp_path = isolated_homes
    zhome = tmp_path / ".zcode"
    state = str(tmp_path / "state")
    foreign_dir(zhome)
    hooks = zhome / "hooks"
    hooks.mkdir()
    manifest = claims_file_path()
    # out of bounds -> INSTALL-CLAIMS refusals, nothing written
    for bad in ("0", "3651"):
        with pytest.raises(InstallerError) as e:
            main(["claims", "add", "--path", "workspace", "--reason", "r",
                  "--ttl-days", bad, "--yes", "--state-root", state])
        assert e.value.code == INSTALL_CLAIMS
    assert not manifest.exists()
    # non-int -> argparse usage error (exit 2)
    with pytest.raises(SystemExit) as se:
        main(["claims", "add", "--path", "workspace", "--reason", "r",
              "--ttl-days", "abc", "--yes", "--state-root", state])
    assert se.value.code == 2
    # bounds 1 and 3650 accepted
    assert main(["claims", "add", "--path", "workspace", "--reason", "r",
                 "--ttl-days", "1", "--yes", "--state-root", state]) == 0
    assert main(["claims", "remove", "--path", "workspace", "--yes",
                 "--state-root", state]) == 0
    assert main(["claims", "add", "--path", "hooks", "--reason", "r",
                 "--ttl-days", "3650", "--yes", "--state-root", state]) == 0
    doc = load_document(manifest)
    assert [c.ttl_days for c in doc.claims.values()] == [3650]


def test_listing_fingerprint_formula(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    empty = hashlib.sha256(b"").hexdigest()
    assert listing_fingerprint(d) == f"sha256:{empty}"
    (d / "a.txt").write_text("1\n", encoding="utf-8")
    fp_a = listing_fingerprint(d)
    # add an entry -> different
    (d / "b.txt").write_text("2\n", encoding="utf-8")
    fp_ab = listing_fingerprint(d)
    assert fp_ab != fp_a
    # remove it -> the original names set -> the original fingerprint
    (d / "b.txt").unlink()
    assert listing_fingerprint(d) == fp_a
    # rename -> different
    (d / "a.txt").rename(d / "c.txt")
    assert listing_fingerprint(d) != fp_a
    # file-vs-dir with the same name -> the SAME fingerprint (names only)
    (d / "c.txt").unlink()
    (d / "a.txt").write_text("1\n", encoding="utf-8")
    assert listing_fingerprint(d) == fp_a
    (d / "a.txt").unlink()
    (d / "a.txt").mkdir()
    assert listing_fingerprint(d) == fp_a
    # dot-entries count (nothing filtered out)
    (d / ".hidden").write_text("h\n", encoding="utf-8")
    assert listing_fingerprint(d) != fp_a


def test_dry_run_reports_claims(tmp_path, f2_src, monkeypatch, capsys):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    engine = _engine_for(tmp_path, f2_src)
    zhome = engine.targets.zhome
    workspace = foreign_dir(zhome)
    write_manifest(
        tmp_path / "xdg",
        {
            "schema_version": CLAIMS_SCHEMA_VERSION,
            "claims": [claim_rec("workspace", listing_fingerprint(workspace))],
        },
    )
    before = snapshot(workspace)
    outcome = engine.install(Seed.all(), dry_run=True)
    assert outcome.dry_run
    assert "claims=1" in outcome.summary()
    assert outcome.claims_applied == [f"workspace @ {zhome}"]
    from installer.__main__ import _print_outcome

    _print_outcome(outcome)
    out = capsys.readouterr().out
    assert "claimed-exclude: workspace @" in out
    assert snapshot(workspace) == before, "a dry run mutates nothing"

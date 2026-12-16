"""Tests of the gcw-cascade instrument, lane A1: ledger, zones, verdict, decisions.

Bytecode rule (design section 4.9): nothing here imports the package from the
carrier. The ``pkg`` fixture copies ``tool/`` into the test's ``tmp_path`` and
imports from there with ``sys.dont_write_bytecode`` set; ``run_tool`` runs the
entry as a process, ``python3 -I -B <tmp>/tool/gcw_cascade.py``.

Synthetic ledger states are written through the ledger API (the run layer of
lane A2 owns the commands that produce runs); the verdict is then asked
through the real command line.

Zones.  The table of a synthetic reference tree is pinned hermetically —
the paths and line counts of zones.expected are rebuilt as bytes in a
disposable repository, since the prototype output depends on nothing
else. The fixture's names, numbers and tree are synthetic: it carries no
real project's identity.
"""

from __future__ import annotations

import fcntl
import hashlib
import importlib
import json
import os
import random
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CARRIER = ROOT / "plugins" / "gcw-cascade" / "skills" / "cascade-review" / "tool"
FIXTURE = ROOT / "tests" / "fixtures" / "cascade_mini"
REFERENCE_FIXTURE = ROOT / "tests" / "fixtures" / "cascade_reference"
STEP1_COMMANDS = (
    "zones",
    "init",
    "open",
    "close",
    "attest",
    "status",
    "diff",
    "verdict",
    "decisions",
    "probe",
    "defer",
    "undefer",
    "reopen",
    "export",
)
A2_COMMANDS = ("open", "close", "attest", "probe", "export")

#: A minimal environment for every child process: no inherited git redirect,
#: no inherited configuration, no bytecode.
ENV = {
    "PATH": "/usr/bin:/bin",
    "HOME": "/nonexistent-home-of-the-gcw-cascade-tests",
    "LANG": "C.UTF-8",
    "LC_ALL": "C.UTF-8",
    "TZ": "UTC",
    "PYTHONDONTWRITEBYTECODE": "1",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_SYSTEM": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Cascade Test",
    "GIT_AUTHOR_EMAIL": "cascade@example.invalid",
    "GIT_COMMITTER_NAME": "Cascade Test",
    "GIT_COMMITTER_EMAIL": "cascade@example.invalid",
    "GIT_AUTHOR_DATE": "2026-11-24T10:00:00+00:00",
    "GIT_COMMITTER_DATE": "2026-11-24T10:00:00+00:00",
}

PIN = "1" * 40
PIN_NEXT = "2" * 40
OTHER = "a" * 40


def d(tag: str) -> str:
    """A well-formed digest value, distinct per tag."""
    return "sha256:" + hashlib.sha256(tag.encode("utf-8")).hexdigest()


ZONE_HASH = d("z")
#: Every temporary directory a test of this module created: the last test
#: asserts that none holds bytecode.
USED_TMP: list[Path] = []


# --- helpers: bytecode-free imports, the entry as a process, a git repository ---


@contextmanager
def no_bytecode():
    """Import something without leaving ``__pycache__`` behind."""
    before = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        yield
    finally:
        sys.dont_write_bytecode = before


@pytest.fixture
def pkg(tmp_path: Path):
    """The package imported from a copy of ``tool/`` — never from the carrier."""
    USED_TMP.append(tmp_path)
    tool = tmp_path / "tool"
    shutil.copytree(CARRIER, tool)
    saved = {name: module for name, module in sys.modules.items() if name.split(".")[0] == "gcw_cascade"}
    for name in saved:
        del sys.modules[name]
    before = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(tool))
    try:
        package = importlib.import_module("gcw_cascade")
        yield SimpleNamespace(
            root=tmp_path,
            tool=tool,
            gcw=package,
            cli=importlib.import_module("gcw_cascade.cli"),
            ledger=importlib.import_module("gcw_cascade.ledger"),
            rules=importlib.import_module("gcw_cascade.rules"),
            gitutil=importlib.import_module("gcw_cascade.gitutil"),
        )
    finally:
        sys.path.remove(str(tool))
        for name in [name for name in sys.modules if name.split(".")[0] == "gcw_cascade"]:
            del sys.modules[name]
        sys.modules.update(saved)
        sys.dont_write_bytecode = before


def run_tool(tool: Path, *args: object, env: dict[str, str] | None = None) -> SimpleNamespace:
    """Run the entry exactly as the skill invokes it."""
    command = [sys.executable, "-I", "-B", str(tool / "gcw_cascade.py"), *(str(arg) for arg in args)]
    done = subprocess.run(command, capture_output=True, text=True, env=ENV if env is None else env, cwd=str(ROOT), timeout=240)
    lines = done.stdout.splitlines()
    return SimpleNamespace(
        rc=done.returncode,
        out=done.stdout,
        err=done.stderr,
        lines=lines,
        body="\n".join(lines[:-1]),
        state=lines[-1] if lines else "",
        document=lambda: json.loads("\n".join(lines[:-1])),
    )


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    done = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "core.hooksPath=/dev/null",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "user.name=Cascade Test",
            "-c",
            "user.email=cascade@example.invalid",
            *args,
        ],
        capture_output=True,
        text=True,
        env=ENV,
        check=False,
    )
    if check and done.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {done.stderr}")
    return done


def commit_all(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def make_repo(path: Path, *, unclassified: bool = False) -> Path:
    """A git repository holding the synthetic tree, one commit, on ``main``."""
    USED_TMP.append(path)
    repo = path / "repo"
    tree = FIXTURE / "tree"

    def skip_stray(directory: str, names: list[str]) -> list[str]:
        if not unclassified and Path(directory).resolve() == tree.resolve():
            return ["stray"]
        return []

    shutil.copytree(tree, repo, ignore=skip_stray)
    git(repo, "init", "-q", "-b", "main")
    commit_all(repo, "base")
    return repo


@pytest.fixture
def mini(tmp_path: Path) -> SimpleNamespace:
    """The synthetic repository with the commit it stands on."""
    repo = make_repo(tmp_path)
    return SimpleNamespace(repo=repo, pin=git(repo, "rev-parse", "HEAD").stdout.strip())


class Ev:
    """Event data of synthetic ledger states, built with the origin pair."""

    def __init__(self, ledger) -> None:
        self.L = ledger

    def i(self, value):
        return self.L.v("instrument", value)

    def r(self, value):
        return self.L.v("reported", value)

    def init(self, tool, *, pin: str = PIN, zones: dict[str, str] | None = None, analyzers=(), backup_dir: str = "") -> dict:
        record = {
            "schema": self.i(self.L.SCHEMA),
            "pin": self.i(pin),
            "rules_sha256": self.i(d("r")),
            "rules_origin": self.i("tl"),
            "zones": self.i(zones or {}),
            "zones_non_empty_at_init": self.i(sorted(name for name, h in (zones or {}).items() if h != self.L.EMPTY_ZONE_HASH)),
            "tool": self.i({"path": tool.path, "version": tool.version, "digest": tool.digest}),
            "analyzers": self.i(list(analyzers)),
            "scanner_config_sha256": self.i(""),
            "max_open": self.i(4),
        }
        if backup_dir:
            record["backup_dir"] = self.i(backup_dir)  # optional field
        return record

    def run_opened(self, run: str, zones=("z",), *, wave: int = 1, pass_: str = "R", leg: str = "security") -> dict:
        return {
            "run": self.i(run),
            "wave": self.r(wave),
            "pass": self.r(pass_),
            "leg": self.r(leg),
            "pack": self.r("all"),
            "zones": self.i(list(zones)),
            "commit": self.i(PIN),
            "worktree": self.i(f"/project/wt/cas-{run}"),
            "brief": self.i({"path": f"briefs/{run}.md", "sha256": d("b")}),
            "inlined": self.i({"references/scenario-matrix.md": d("m")}),
            "catalogue_sha256": self.i(d("c")),
            "model": self.r("model (z)"),
            "consent": self.r("owner's word, card cascade-fullproject"),
            "shared_git": self.i({"config": d("1"), "hooks": d("2"), "info/exclude": d("3")}),
        }

    def attestation(self, run: str, ordinal: int) -> dict:
        return {
            "run": self.i(run),
            "ordinal": self.i(ordinal),
            "head": self.i(PIN),
            "head_match": self.i(True),
            "file": self.i("z/conn.go"),
            "line": self.i(412),
            "line_sha256": self.i(d("l")),
            "worktree_match": self.i(True),
            "pid": self.i(48213),
            "ppid": self.i(48100),
        }

    def run_closed(self, run: str, looks=(), findings=()) -> dict:
        return {
            "run": self.i(run),
            "result": self.i("credited"),
            "attestations": self.i(2),
            "rows": self.i({"accepted": 1, "rejected": 0}),
            "looks": self.i(list(looks)),
            "findings": self.i(list(findings)),
            "tree": self.i("probes-only"),
            "probes_harvested": self.i({}),
            "secrets": self.i("clean"),
            "shared_git": self.i("clean"),
            "warnings": self.i([]),
        }

    def look(self, run: str, zone: str, leg: str, pass_: str, *, files_hash: str = ZONE_HASH, outcome: str = "clean") -> dict:
        return {
            "run": self.i(run),
            "zone": self.i(zone),
            "leg": self.i(leg),
            "pass": self.i(pass_),
            "commit": self.i(PIN),
            "files_hash": self.i(files_hash),
            "files_total": self.i(3),
            "files_read": self.r(3),
            "outcome": self.i(outcome),
            "evidence_origin": self.i("reported"),
        }

    def finding(self, fid: str, run: str = "w1-r-security-A", zone: str = "z", severity: str = "P1") -> dict:
        return {
            "id": self.i(fid),
            "run": self.i(run),
            "zone": self.i(zone),
            "leg": self.i("security"),
            "pass": self.i("P"),
            "severity": self.r(severity),
            "file": self.i("z/conn.go"),
            "line": self.i(88),
            "title": self.r(f"{fid}: a blocked writer is never drained"),
            "class": self.r("DC-11"),
            "same_pattern_elsewhere": self.r("none — searched: grep -n 'ch <-' z/"),
            "proof": self.r("probes/cas/conn_block_test.go: red"),
            "confidence": self.r("high"),
        }

    def decision(self, did: str, fid: str, *, severity: str = "P1", authority: str = "owner") -> dict:
        return {
            "id": self.i(did),
            "finding": self.i(fid),
            "outcome": self.r("risk_accepted"),
            "severity": self.i(severity),
            "authority": self.r(authority),
            "evidence": self.r("card cascade-fullproject, owner's comment"),
            "by": self.r(authority),
        }

    def probe(self, analyzer: str, *, wave: int = 1, green: bool = True, commit: str = PIN) -> dict:
        return {
            "wave": self.r(wave),
            "analyzer": self.i(analyzer),
            "version": self.i("1.2.3"),
            "commit": self.i(commit),
            "exit_code": self.i(0 if green else 1),
            "stats": self.i({"files": 3, "found": 0, "new": 0}),
            "report_sha256": self.i(d("p")),
            "green": self.i(green),
        }


def new_ledger(pkg, tool=None, *, where: str = "", **init) -> SimpleNamespace:
    """A state directory with a freshly created ledger.

    ``where`` names a second state directory of the same test (``<tmp>/<where>/state``).
    """
    tool = tool or pkg.ledger.tool_identity(pkg.tool / "gcw_cascade.py")
    ledger = pkg.ledger.open_ledger(pkg.root / where / "state", tool=tool, create=True, command="test")
    ctx = ledger.create(tool, Ev(pkg.ledger).init(tool, **init))
    return SimpleNamespace(tool=tool, ledger=ledger, state=ledger.state, ctx=ctx)


def read_document(state: Path) -> dict:
    return json.loads((state / "ledger.json").read_text(encoding="utf-8"))


def write_document(state: Path, document: dict) -> None:
    (state / "ledger.json").write_text(json.dumps(document), encoding="utf-8")


def events_of(document: dict) -> list[tuple[str, str]]:
    """``(kind, actor)`` of every event, in order."""
    return [(event["kind"], event["actor"]) for event in document["events"]]


# --- the entry and the bytecode rule ---


def test_entry_sets_dont_write_bytecode_before_the_first_import(pkg):
    source = (CARRIER / "gcw_cascade.py").read_text(encoding="utf-8")
    flag = source.index("sys.dont_write_bytecode = True")
    on_path = source.index("sys.path.insert(0, _HERE)")
    first_import = source.index("from gcw_cascade.cli import main")
    assert flag < first_import, "the flag must precede the first import of the package"
    assert on_path < first_import, "the tool directory must be on sys.path before the import"
    assert not list(pkg.tool.rglob("__pycache__")), "copying tool/ must not carry bytecode"
    assert run_tool(pkg.tool, "--version").rc == 0
    assert not list(pkg.tool.rglob("__pycache__")), "a run of the entry must not write bytecode"
    assert not list(pkg.tool.rglob("*.pyc"))


def test_stray_bytecode_changes_the_instrument_digest(pkg):
    before = pkg.ledger.tool_identity(pkg.tool / "gcw_cascade.py")
    cache = pkg.tool / "gcw_cascade" / "__pycache__"
    cache.mkdir()
    (cache / "ledger.cpython-312.pyc").write_bytes(b"\x00stray")
    after = pkg.ledger.tool_identity(pkg.tool / "gcw_cascade.py")
    assert before.digest != after.digest
    shutil.rmtree(cache)
    assert pkg.ledger.tool_identity(pkg.tool / "gcw_cascade.py") == before


# --- digests: parity with the hub's digest catalog ---


def test_digest_formula_from_first_principles(pkg):
    empty = pkg.ledger.digest_tree({})
    assert empty == "sha256:" + hashlib.sha256(b"").hexdigest()
    one = pkg.ledger.digest_tree({"a": b""})
    line = hashlib.sha256(b"").hexdigest().encode("ascii") + b"  a\n"
    assert one == "sha256:" + hashlib.sha256(line).hexdigest()
    assert pkg.ledger.digest_file(b"") == "sha256:" + hashlib.sha256(b"").hexdigest()


def test_digest_parity_with_installer_index(pkg):
    """sha256-tree-v1: the instrument's re-implementation equals the hub's function."""
    with no_bytecode():
        from installer.index import file_digest, tree_digest

    rng = random.Random(2026_11_24)
    names = ["a.py", "b/c.txt", "док.md", "x y", "Z", "aa", "a-b", "tool/gcw_cascade.py", "é.md", "a"]
    for _ in range(40):
        files = {}
        for _ in range(rng.choice([0, 1, 2, 5, 40])):
            files[rng.choice(names) + str(rng.randint(0, 9))] = rng.randbytes(rng.randint(0, 300))
        assert pkg.ledger.digest_tree(files) == tree_digest(files)
    for data in (b"", b"x", bytes(range(256)), "каскад".encode("utf-8")):
        assert pkg.ledger.digest_file(data) == file_digest(data)


def test_tool_identity_is_the_hub_digest_of_the_tool_directory(pkg):
    """One implementation, many readers: the hub's own reader over tool/ gives the same digest."""
    with no_bytecode():
        from installer import index

    files = index._read_component_files(CARRIER, is_dir=True)
    identity = pkg.ledger.tool_identity(CARRIER / "gcw_cascade.py")
    assert identity.digest == index.tree_digest(files)
    assert identity.version == "0.1.0" == pkg.gcw.__version__
    assert identity.path == str((CARRIER / "gcw_cascade.py").resolve())
    assert set(files) >= {"gcw_cascade.py", "gcw_cascade/ledger.py", "gcw_cascade/cli.py"}


# --- the chain ---


def test_chain_verifies_on_open_and_the_ledger_round_trips(pkg):
    state = new_ledger(pkg)
    ev = Ev(pkg.ledger)
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("zone_deferred", {"zone": ev.i("z"), "reason": ev.r("later"), "until": ev.r("2026-12-10"), "who": ev.r("GCW: Tech Lead")})
        tx.append("zone_undeferred", {"zone": ev.i("z"), "reason": ev.r("now")})
    document = read_document(state.state)
    assert [event["seq"] for event in document["events"]] == [1, 2, 3]
    assert document["events"][0]["prev"] == "sha256:" + hashlib.sha256(b"").hexdigest()
    assert document["schema"] == pkg.ledger.SCHEMA
    assert set(document) == {"schema", "tool", "events"}
    again = pkg.ledger.open_ledger(state.state, tool=state.tool)
    ctx = again.read()
    assert ctx.last_seq == 3
    assert events_of(document) == [("ledger_init", "tech-lead"), ("zone_deferred", "tech-lead"), ("zone_undeferred", "tech-lead")]
    # one event per line: the file is greppable by a human
    raw = (state.state / "ledger.json").read_text(encoding="utf-8")
    assert raw.count('"kind"') == 3 and raw.endswith("}\n")


def _resign(document: dict) -> None:
    """Recompute every hash from scratch — what a forger would do."""
    import hashlib as _hashlib

    prev = "sha256:" + _hashlib.sha256(b"").hexdigest()
    for event in document["events"]:
        body = json.dumps(
            {key: event[key] for key in ("seq", "kind", "time", "actor", "data")},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        event["prev"] = prev
        event["hash"] = "sha256:" + _hashlib.sha256(prev.encode("utf-8") + body).hexdigest()
        prev = event["hash"]


@pytest.mark.parametrize(
    "damage",
    [
        "value-changed",
        "events-swapped",
        "one-event-rehashed",
        "middle-event-dropped",
        "actor-changed",
        "time-changed",
        "prev-forged",
    ],
)
def test_chain_refuses_every_tampering_and_writes_nothing(pkg, damage: str):
    state = new_ledger(pkg)
    ev = Ev(pkg.ledger)
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("zone_deferred", {"zone": ev.i("z"), "reason": ev.r("later"), "until": ev.r("2026-12-10"), "who": ev.r("GCW: Tech Lead")})
        tx.append("zone_reopened", {"zone": ev.i("z"), "reason": ev.r("again")})
    document = read_document(state.state)
    events = document["events"]
    if damage == "value-changed":
        events[1]["data"]["until"]["value"] = "2027-01-01"
    elif damage == "events-swapped":
        events[1], events[2] = events[2], events[1]
        for number, event in enumerate(events, start=1):  # numbers made consistent again
            event["seq"] = number
    elif damage == "one-event-rehashed":
        events[1]["data"]["until"]["value"] = "2027-01-01"
        _resign({"events": events[1:2]})
    elif damage == "middle-event-dropped":
        del events[1]
        for number, event in enumerate(events, start=1):
            event["seq"] = number
    elif damage == "actor-changed":
        events[2]["actor"] = "leg"
    elif damage == "time-changed":
        events[2]["time"] = "2026-11-25T00:00:00Z"
    elif damage == "prev-forged":
        # Only the link is rewritten; the hash of the event is left as it was,
        # so it still equals the hash of the content over the true link: the
        # hash check alone would let this document through.
        events[2]["prev"] = d("not the hash of the event before")
    write_document(state.state, document)
    files = {name: (state.state / name).read_bytes() for name in ("ledger.json", "ledger.json.1")}
    ledger = pkg.ledger.Ledger(state.state, state.tool)
    with pytest.raises(pkg.ledger.LedgerError) as info:
        ledger.read()
    assert info.value.code == "CHAIN-BROKEN", info.value
    assert "event" in info.value.detail
    for name, payload in files.items():
        assert (state.state / name).read_bytes() == payload, f"a broken chain is never written to ({name})"


def test_a_truncated_tail_is_a_valid_chain_and_the_backup_shows_it(pkg):
    """A hash chain cannot see a removed LAST event; the previous copy can."""
    state = new_ledger(pkg)
    ev = Ev(pkg.ledger)
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("zone_deferred", {"zone": ev.i("z"), "reason": ev.r("later"), "until": ev.r("2026-12-10"), "who": ev.r("GCW: Tech Lead")})
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("zone_undeferred", {"zone": ev.i("z"), "reason": ev.r("now")})
    document = read_document(state.state)
    document["events"] = document["events"][:1]
    write_document(state.state, document)
    assert state.ledger.read().last_seq == 1, "the accepted limit: the same user is outside the threat model"
    backup = json.loads((state.state / "ledger.json.1").read_text(encoding="utf-8"))
    assert [event["kind"] for event in backup["events"]] == ["ledger_init", "zone_deferred"]


@pytest.mark.parametrize(
    "damage",
    ["field-dropped", "extra-field", "unknown-kind", "seq-gap", "bad-time", "bare-fact"],
)
def test_malformed_events_are_schema_errors(pkg, damage: str):
    state = new_ledger(pkg)
    document = read_document(state.state)
    first = document["events"][0]
    if damage == "unknown-kind":
        first["kind"] = "run_close"
    elif damage == "seq-gap":
        first["seq"] = 7
    elif damage == "bad-time":
        first["time"] = "2026-11-24 10:00:00"
    elif damage == "bare-fact":
        first["data"]["pin"] = PIN
    elif damage == "extra-field":
        first["note"] = "x"
    _resign(document)  # a structurally broken event is refused even when chained
    if damage == "field-dropped":  # no chain covers the shape of the envelope
        del first["prev"]
    write_document(state.state, document)
    with pytest.raises(pkg.ledger.LedgerError) as info:
        pkg.ledger.Ledger(state.state, state.tool).read()
    assert info.value.code == "SCHEMA"


@pytest.mark.parametrize(
    "damage",
    ["not-json", "wrong-schema", "extra-top-key", "events-not-a-list", "tool-shape"],
)
def test_malformed_documents_are_schema_errors(pkg, damage: str):
    state = new_ledger(pkg)
    path = state.state / "ledger.json"
    document = read_document(state.state)
    if damage == "not-json":
        path.write_text("{not json", encoding="utf-8")
    else:
        if damage == "wrong-schema":
            document["schema"] = "gcw-cascade-ledger/2"
        elif damage == "extra-top-key":
            document["counter"] = 1
        elif damage == "events-not-a-list":
            document["events"] = {}
        elif damage == "tool-shape":
            document["tool"] = {"digest": d("t")}
        write_document(state.state, document)
    with pytest.raises(pkg.ledger.LedgerError) as info:
        pkg.ledger.Ledger(state.state, state.tool).read()
    assert info.value.code == "SCHEMA"


# --- the origin pair ---


def test_the_origin_pair_is_the_only_way_into_data(pkg):
    L = pkg.ledger
    assert L.v("instrument", 1) == {"origin": "instrument", "value": 1}
    assert L.v("reported", "x") == {"origin": "reported", "value": "x"}
    assert L.v("instrument", (1, 2)) == {"origin": "instrument", "value": [1, 2]}
    for origin in ("tl", "i", "r", "Instrument", ""):
        with pytest.raises(L.LedgerError) as info:
            L.v(origin, 1)
        assert info.value.code == "SCHEMA"
    for value in (Path("/x"), {1: "int key"}, {object()}, b"bytes", float("nan"), float("inf")):
        with pytest.raises(L.LedgerError) as info:
            L.v("instrument", value)
        assert info.value.code == "SCHEMA"


def test_every_field_of_every_event_is_an_origin_pair(pkg):
    state = new_ledger(pkg, zones={"z": ZONE_HASH})
    ev = Ev(pkg.ledger)
    with state.ledger.transaction("instrument") as tx:
        tx.append("run_opened", ev.run_opened("w1-r-security-A"))
        tx.append("attestation", ev.attestation("w1-r-security-A", 1))
        tx.append("look_credited", ev.look("w1-r-security-A", "z", "security", "R"))
        tx.append("finding_opened", ev.finding("F-1"))
        tx.append("run_closed", ev.run_closed("w1-r-security-A", ["z"], ["F-1"]))
        tx.append("secret_hit", {"source": ev.i("close"), "run": ev.i("w1-r-security-A"), "file": ev.i("runs/x/report.md"), "line": ev.i(44), "rule": ev.i("generic-api-key")})
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("decision_recorded", ev.decision("D-1", "F-1"))
        tx.append("pin_moved", {"from": ev.i(PIN), "to": ev.i(PIN_NEXT), "changed": ev.i({"z": d("y")}), "opened_test_zones": ev.i(["z (test)"]), "emptied": ev.i([{"zone": "gone", "reason": ev.r("package removed")}]), "rules_sha256": ev.i(d("r"))})
    for event in read_document(state.state)["events"]:
        assert event["data"], "an event without data carries no fact"
        for field, pair in event["data"].items():
            assert set(pair) == {"origin", "value"}, (event["kind"], field)
            assert pair["origin"] in pkg.ledger.ORIGINS


def test_the_origin_of_a_field_is_fixed_by_its_kind(pkg):
    """A handler bug cannot mark the leg's word as computed by the instrument."""
    state = new_ledger(pkg, zones={"z": ZONE_HASH})
    ev = Ev(pkg.ledger)
    with state.ledger.transaction("instrument") as tx:
        tx.append("run_opened", ev.run_opened("w1-r-security-A"))

    def refusal(kind: str, data: dict) -> str:
        with pytest.raises(pkg.ledger.LedgerError) as info:
            with state.ledger.transaction("instrument") as tx:
                tx.append(kind, data)
        assert info.value.code == "SCHEMA"
        return info.value.detail

    look = ev.look("w1-r-security-A", "z", "security", "R")
    look["files_read"] = ev.i(3)
    assert "files_read" in refusal("look_credited", look)
    assert "expected reported" in refusal("look_credited", look)
    finding = ev.finding("F-1")
    finding["line"] = ev.r(88)
    assert "expected instrument" in refusal("finding_opened", finding)
    opened = ev.run_opened("w1-r-security-A")
    opened["model"] = ev.i("model")
    assert "expected reported" in refusal("run_opened", opened)
    moved = {
        "from": ev.i(PIN),
        "to": ev.i(PIN_NEXT),
        "changed": ev.i({}),
        "opened_test_zones": ev.i([]),
        "emptied": ev.i([{"zone": "gone", "reason": ev.i("not the Tech Lead's text")}]),
        "rules_sha256": ev.i(d("r")),
    }
    assert "expected reported" in refusal("pin_moved", moved)
    look["files_read"] = ev.r(3)
    look["leg"] = ev.i("architect")
    assert "must be one of" in refusal("look_credited", look)
    look["leg"] = ev.i("security")
    look["surprise"] = ev.i(1)
    assert "no field 'surprise'" in refusal("look_credited", look)
    del look["surprise"]
    del look["outcome"]
    assert "lacks outcome" in refusal("look_credited", look)
    assert [kind for kind, _ in events_of(read_document(state.state))] == [
        "ledger_init",
        "run_opened",
    ], "a refused append writes nothing"


def test_the_brief_path_and_inlined_keys_stay_in_the_skills_root(pkg):
    """CASC-13-3: the brief path of ``run_opened`` is always
    ``briefs/<run id>.md`` — exactly one segment, the _RUN_ID charset, so
    no second segment, no leading dot and never the ``..`` segment — and
    every ``inlined`` key is a relative path inside the skills root: the
    ledger is cross-boundary data (SEC-11-1), and a crafted ``wt/run.md``,
    an absolute path or a ``..``-escape must refuse at the schema, before
    any command resolves it against the disk. The ONE sanctioned ``..`` is
    a single leading step with at least one segment further, whose
    resolution must land inside the skills root — the
    ``../stack-profile/<lang>.md`` keys of the plugin install are the
    shape this exists for (Q4-1: the canonical layout keeps
    ``skills/stack-profile`` one level above the skill), not a
    stack-profile monopoly; everything beyond that step is an escape, and
    a mid-path ``.`` segment is normalized away by PurePosixPath before
    the parts check. Mutation check: drop the _BRIEF_PATH
    fullmatch, or the parts check of _inlined, and the crafted records
    load, which turns this red."""
    state = new_ledger(pkg, zones={"z": ZONE_HASH})
    ev = Ev(pkg.ledger)
    with state.ledger.transaction("instrument") as tx:
        tx.append("run_opened", ev.run_opened("w1-r-security-A"))

    def refusal(kind: str, data: dict) -> str:
        with pytest.raises(pkg.ledger.LedgerError) as info:
            with state.ledger.transaction("instrument") as tx:
                tx.append(kind, data)
        assert info.value.code == "SCHEMA"
        return info.value.detail

    opened = ev.run_opened("w2-r-security-B")
    # The brief path: not briefs/<one segment>.md — refused, each way.
    opened["brief"]["value"]["path"] = "wt/cas-w2-r-security-B.md"
    assert "must be briefs/<run id>.md" in refusal("run_opened", opened)
    opened["brief"]["value"]["path"] = "briefs/../ledger.json"
    assert "must be briefs/<run id>.md" in refusal("run_opened", opened)
    opened["brief"]["value"]["path"] = "briefs/./w2-r-security-B.md"
    assert "must be briefs/<run id>.md" in refusal("run_opened", opened)
    opened["brief"]["value"]["path"] = "/project/state/briefs/w2-r-security-B.md"
    assert "must be briefs/<run id>.md" in refusal("run_opened", opened)
    # The inlined keys: absolute, a mid-path ``..``, an escape beyond the
    # one sanctioned step, a bare ``..`` — refused, each way.
    opened["brief"]["value"]["path"] = "briefs/w2-r-security-B.md"
    opened["inlined"]["value"] = {"/etc/gcw/leak.md": d("x")}
    assert "must be a relative path inside the skills root" in refusal("run_opened", opened)
    opened["inlined"]["value"] = {"references/../ledger.json": d("x")}
    assert "must be a relative path inside the skills root" in refusal("run_opened", opened)
    opened["inlined"]["value"] = {"../../outside/escape.md": d("x")}
    assert "must be a relative path inside the skills root" in refusal("run_opened", opened)
    opened["inlined"]["value"] = {"..": d("x")}
    assert "must be a relative path inside the skills root" in refusal("run_opened", opened)
    # The honest forms load: the clean reference key and the sanctioned
    # Q4-1 stack-profile step. R14-4, the ratified compromise spelled out
    # at the boundaries: the single leading ``..`` is not a stack-profile
    # monopoly — any one-step key is a valid shape here (the one-leading-
    # step shape rule is what confines the resolution; the re-hash checks
    # existence and digest, not containment — R15-7) — and a mid-path
    # ``.`` segment is normalized away by PurePosixPath before the parts
    # check, so it loads exactly like its clean spelling.
    opened["inlined"]["value"] = {
        "../stack-profile/go.md": d("x"),
        "references/scenario-matrix.md": d("m"),
        "../cascade-review/SKILL.md": d("s"),
        "references/./x.md": d("x2"),
    }
    with state.ledger.transaction("instrument") as tx:
        tx.append("run_opened", opened)
    recorded = read_document(state.state)["events"][-1]["data"]["inlined"]["value"]
    assert set(recorded) == {
        "../stack-profile/go.md",
        "references/scenario-matrix.md",
        "../cascade-review/SKILL.md",
        "references/./x.md",
    }, "the raw keys stand: the ``.`` is a validation spelling, never a rewrite"


def test_no_transaction_but_the_tech_lead_s_closes_or_disputes_a_finding(pkg):
    """A leg cannot close a finding — whatever transaction it runs in."""
    state = new_ledger(pkg)
    ev = Ev(pkg.ledger)

    def kinds() -> list[str]:
        return [kind for kind, _ in events_of(read_document(state.state))]

    with state.ledger.transaction("instrument") as tx:
        tx.append("finding_opened", ev.finding("F-1"))
    for actor in ("leg", "instrument"):
        for kind in ("decision_recorded", "decision_disputed", "decision_settled"):
            with pytest.raises(pkg.ledger.LedgerError) as info:
                with state.ledger.transaction(actor) as tx:
                    tx.append(kind, ev.decision("D-1", "F-1"))
            assert info.value.code == "SCHEMA" and "Tech Lead" in info.value.detail
    with pytest.raises(pkg.ledger.LedgerError):
        with state.ledger.transaction("owner") as tx:
            tx.append("decision_recorded", ev.decision("D-1", "F-1"))
    assert kinds() == ["ledger_init", "finding_opened"]
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("decision_recorded", ev.decision("D-1", "F-1"))
    assert kinds() == ["ledger_init", "finding_opened", "decision_recorded"]


def valid_records(ev) -> dict[str, tuple[str, dict]]:
    """One well-formed record per event kind, with the actor that writes it.

    ``ledger_init`` is left out: it is the first event and is written by
    ``Ledger.create`` (every ``new_ledger`` of this module writes one).
    """
    return {
        "pin_moved": (
            "tech-lead",
            {
                "from": ev.i(PIN),
                "to": ev.i(PIN_NEXT),
                "changed": ev.i({}),
                "opened_test_zones": ev.i([]),
                "emptied": ev.i([]),
                "rules_sha256": ev.i(d("r")),
            },
        ),
        "zone_deferred": ("tech-lead", {"zone": ev.i("z"), "reason": ev.r("later"), "until": ev.r("2026-12-10"), "who": ev.r("GCW: Tech Lead")}),
        "zone_undeferred": ("tech-lead", {"zone": ev.i("z"), "reason": ev.r("now")}),
        "zone_reopened": ("tech-lead", {"zone": ev.i("z"), "reason": ev.r("again"), "from_finding": ev.i("F-1")}),
        "run_opened": ("instrument", ev.run_opened("w1")),
        "attestation": ("instrument", ev.attestation("w1", 1)),
        "run_refused": (
            "instrument",
            {"run": ev.i("w1"), "checks": ev.i([{"code": "NO-SHELL"}, {"code": "TREE-DIRTY", "detail": "modified: z/conn.go"}])},
        ),
        "run_closed": ("instrument", ev.run_closed("w1", ["z"], ["F-1"])),
        "look_credited": ("instrument", ev.look("w1", "z", "security", "R")),
        "finding_opened": ("instrument", ev.finding("F-1")),
        "decision_recorded": ("tech-lead", ev.decision("D-1", "F-1")),
        "decision_disputed": (
            "tech-lead",
            {"decision": ev.i("D-1"), "by": ev.r("tech-lead"), "reason": ev.r("out of context"), "evidence": ev.r("the quote")},
        ),
        "decision_settled": (
            "tech-lead",
            {"decision": ev.i("D-1"), "outcome": ev.r("upheld"), "by": ev.r("owner"), "reference": ev.r("owner's comment")},
        ),
        "probe_result": ("instrument", ev.probe("stub")),
        "secret_hit": (
            "instrument",
            {"source": ev.i("close"), "run": ev.i("w1"), "file": ev.i("runs/w1/report.md"), "line": ev.i(44), "rule": ev.i("generic-api-key")},
        ),
        "exported": (
            "instrument",
            {"id": ev.i("E-1"), "dest": ev.i("/x/exports/E-1"), "files": ev.i({"coverage.md": d("f")}), "secrets": ev.i("clean")},
        ),
        "ledger_restored": (
            "instrument",
            {"from_export": ev.i("E-2"), "chain_valid": ev.i(True), "tool_digest_valid": ev.i(True), "last_seq": ev.i(410)},
        ),
        "tool_mismatch": ("instrument", {"command": ev.i("verdict"), "expected": ev.i(d("a")), "actual": ev.i(d("b"))}),
    }


def test_an_id_is_never_reused(pkg):
    """A finding or a decision is not recorded twice under one id.

    Two commands that read the same state and both computed "the next id"
    would otherwise overwrite the first record without a word. The refusal
    comes from ``Tx.append``, under the lock; the whole transaction is then
    written not at all.
    """
    state = new_ledger(pkg, zones={"z": ZONE_HASH})
    ev = Ev(pkg.ledger)
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("finding_opened", ev.finding("F-1"))
        tx.append("decision_recorded", ev.decision("D-1", "F-1"))
    before = (state.state / "ledger.json").read_bytes()
    for kind, record, ident in (
        ("finding_opened", ev.finding("F-1", run="w1-r-security-B"), "F-1"),
        ("decision_recorded", ev.decision("D-1", "F-1", authority="tech-lead"), "D-1"),
    ):
        with pytest.raises(pkg.ledger.LedgerError) as info:
            with state.ledger.transaction("tech-lead") as tx:
                tx.append("zone_reopened", {"zone": ev.i("z"), "reason": ev.r("written only with the rest of its transaction")})
                tx.append(kind, record)
        assert info.value.code == "SCHEMA" and ident in info.value.detail, info.value
        assert (state.state / "ledger.json").read_bytes() == before, "a refused transaction writes nothing"
    ctx = state.ledger.read()
    assert ctx.findings["F-1"].run == "w1-r-security-A" and ctx.decisions[0].id == "D-1"
    assert ctx.zones["z"].voided_seq == 0, "the event before the refused one was not written either"
    # the same inside one transaction
    with pytest.raises(pkg.ledger.LedgerError) as info:
        with state.ledger.transaction("tech-lead") as tx:
            tx.append("finding_opened", ev.finding("F-2"))
            tx.append("finding_opened", ev.finding("F-2"))
    assert info.value.code == "SCHEMA" and "F-2" in info.value.detail
    assert "F-2" not in state.ledger.read().findings


def test_every_event_kind_accepts_a_valid_record_through_append(pkg):
    """The sweep after a caught defect (lane A2, 2026-11-24): a validator that no
    test wrote a valid record through can reject every valid record and stay
    green. Every kind of the module's own table is written here through the
    public path, and read back through the chain.
    """
    L = pkg.ledger
    records = valid_records(Ev(L))
    assert set(records) == set(L._KINDS) - {"ledger_init"}, "a new event kind needs its valid record here"
    for kind, (actor, data) in records.items():
        state = new_ledger(pkg, where=f"case-{kind}", zones={"z": ZONE_HASH})
        with state.ledger.transaction(actor) as tx:
            event = tx.append(kind, dict(data))
        assert event["kind"] == kind and event["seq"] == 2, kind
        assert L.open_ledger(state.state, tool=state.tool).read().last_seq == 2, kind
    # the optional fields may be absent too
    state = new_ledger(pkg, zones={"z": ZONE_HASH})
    ev = Ev(L)
    optional = {
        "pin_moved": ("tech-lead", {"from": ev.i(PIN), "to": ev.i(PIN), "changed": ev.i({}), "opened_test_zones": ev.i([]), "emptied": ev.i([]), "rules_sha256": ev.i(d("r"))}),
        "zone_reopened": ("tech-lead", {"zone": ev.i("z"), "reason": ev.r("again")}),
        "decision_disputed": ("tech-lead", {"decision": ev.i("D-1"), "by": ev.r("tech-lead"), "reason": ev.r("out of context")}),
        "secret_hit": ("instrument", {"source": ev.i("export"), "file": ev.i("exports/E-1/report.md"), "line": ev.i(44), "rule": ev.i("generic-api-key")}),
    }
    # decision_recorded: the fixed form is the other shape (its own test);
    # run_opened.resumes is `open --resume` (lane A2); ledger_init.backup_dir: below.
    assert set(optional) == set(L._OPTIONAL) - {"decision_recorded", "run_opened", "ledger_init"}
    for kind, (actor, data) in optional.items():
        with state.ledger.transaction(actor) as tx:
            tx.append(kind, dict(data))
    assert state.ledger.read().last_seq == 1 + len(optional)
    with_backup = new_ledger(pkg, where="with-backup", backup_dir="/backups")
    plain = new_ledger(pkg, where="plain")
    assert with_backup.ctx.backup_dir == "/backups" and plain.ctx.backup_dir == ""


def test_run_refused_accepts_its_checks_and_refuses_anything_else(pkg):
    """``{code}`` and ``{code, detail}`` are checks; nothing else is."""
    state = new_ledger(pkg, zones={"z": ZONE_HASH})
    ev = Ev(pkg.ledger)

    def append(checks) -> None:
        with state.ledger.transaction("instrument") as tx:
            tx.append("run_refused", {"run": ev.i("w1"), "checks": ev.i(checks)})

    with state.ledger.transaction("instrument") as tx:
        tx.append("run_opened", ev.run_opened("w1"))
    append([{"code": "NO-SHELL"}])
    append([{"code": "TREE-DIRTY", "detail": "modified: z/conn.go"}, {"code": "PARTIAL-READ", "detail": ""}])
    append([])
    for bad in ([{"code": "X", "extra": 1}], [{"detail": "no code"}], ["NO-SHELL"], [{"code": ""}], [{"code": "X", "detail": 3}], ["X", "Y"]):
        with pytest.raises(pkg.ledger.LedgerError) as info:
            append(bad)
        assert info.value.code == "SCHEMA", bad
    assert state.ledger.read().last_seq == 5, "a refused append writes nothing"
    checks = [event["data"]["checks"]["value"] for event in read_document(state.state)["events"][2:]]
    assert checks == [[{"code": "NO-SHELL"}], [{"code": "TREE-DIRTY", "detail": "modified: z/conn.go"}, {"code": "PARTIAL-READ", "detail": ""}], []]
    # the codes reach the run they name, in order
    run = state.ledger.read().runs["w1"]
    assert run.is_open and run.refusals == ("NO-SHELL", "TREE-DIRTY", "PARTIAL-READ")


# --- the instrument digest ---


def test_instrument_digest_mismatch_is_recorded_and_refuses(pkg):
    state = new_ledger(pkg)
    before = read_document(state.state)["events"][0]["data"]["tool"]["value"]["digest"]
    (pkg.tool / "gcw_cascade" / "extra.py").write_text("x = 1\n", encoding="utf-8")
    changed = pkg.ledger.tool_identity(pkg.tool / "gcw_cascade.py")
    assert changed.digest != before
    for _ in range(2):
        with pytest.raises(pkg.ledger.LedgerError) as info:
            pkg.ledger.open_ledger(state.state, tool=changed, command="verdict")
        assert info.value.code == "TOOL-DIGEST-MISMATCH"
    kinds = [event["kind"] for event in read_document(state.state)["events"]]
    assert kinds == ["ledger_init", "tool_mismatch", "tool_mismatch"]
    mismatch = read_document(state.state)["events"][1]["data"]
    assert mismatch["command"]["value"] == "verdict"
    assert mismatch["expected"]["value"] == before
    assert mismatch["actual"]["value"] == changed.digest
    assert (state.state / "ledger.json.1").exists()
    assert "sha256:" in mismatch["expected"]["value"]


# --- lock, atomic write, the state directory ---


def test_the_lock_is_held_for_the_whole_cycle(pkg, monkeypatch):
    state = new_ledger(pkg)
    assert pkg.ledger.LOCK_WAIT_S == 30.0
    fd = os.open(state.state / "lock", os.O_RDWR)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        monkeypatch.setattr(pkg.ledger, "LOCK_WAIT_S", 0.3)
        started = time.monotonic()
        with pytest.raises(pkg.ledger.LedgerError) as info:
            state.ledger.read()
        elapsed = time.monotonic() - started
        assert info.value.code == "LOCKED"
        assert 0.3 <= elapsed < 5
        with pytest.raises(pkg.ledger.LedgerError) as info:
            with state.ledger.transaction("tech-lead"):
                pass
        assert info.value.code == "LOCKED"
    finally:
        os.close(fd)
    assert state.ledger.read().last_seq == 1


def test_a_transaction_writes_once_atomically_and_keeps_the_previous_copy(pkg):
    state = new_ledger(pkg)
    ev = Ev(pkg.ledger)
    first = (state.state / "ledger.json").read_bytes()
    assert not (state.state / "ledger.json.1").exists()
    with pytest.raises(RuntimeError):
        with state.ledger.transaction("tech-lead") as tx:
            tx.append("zone_deferred", {"zone": ev.i("z"), "reason": ev.r("later"), "until": ev.r("2026-12-10"), "who": ev.r("GCW: Tech Lead")})
            raise RuntimeError("cut in the middle")
    assert (state.state / "ledger.json").read_bytes() == first, "nothing on exception"
    assert not (state.state / "ledger.json.1").exists()
    assert sorted(p.name for p in state.state.iterdir()) == ["ledger.json", "lock"]
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("zone_deferred", {"zone": ev.i("z"), "reason": ev.r("later"), "until": ev.r("2026-12-10"), "who": ev.r("GCW: Tech Lead")})
    second = (state.state / "ledger.json").read_bytes()
    assert (state.state / "ledger.json.1").read_bytes() == first
    assert second != first
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("zone_undeferred", {"zone": ev.i("z"), "reason": ev.r("now")})
    assert (state.state / "ledger.json.1").read_bytes() == second
    assert len(read_document(state.state)["events"]) == 3
    assert not (state.state / "ledger.json.tmp").exists()


def test_an_empty_transaction_writes_nothing(pkg):
    state = new_ledger(pkg)
    before = (state.state / "ledger.json").read_bytes()
    with state.ledger.transaction("tech-lead"):
        pass
    assert (state.state / "ledger.json").read_bytes() == before
    assert not (state.state / "ledger.json.1").exists()


def test_the_state_directory_is_created_0700_and_a_missing_ledger_is_named(pkg, capsys):
    state = pkg.root / "fresh" / "state"
    with pytest.raises(pkg.ledger.LedgerError) as info:
        pkg.ledger.open_ledger(state, tool=None)
    assert info.value.code == "NO-LEDGER"
    assert not state.exists(), "a command that only reads never creates the state directory"
    ledger = pkg.ledger.open_ledger(state, tool=None, create=True)
    assert stat.S_IMODE(state.stat().st_mode) == 0o700
    with pytest.raises(pkg.ledger.LedgerError) as info:
        ledger.read()
    assert info.value.code == "NO-LEDGER"
    os.chmod(state, 0o755)
    pkg.ledger.open_ledger(state, tool=None, create=True)
    assert "wider than 0700" in capsys.readouterr().err
    os.chmod(state, 0o700)


def test_init_over_an_existing_ledger_is_refused(pkg):
    state = new_ledger(pkg)
    before = (state.state / "ledger.json").read_bytes()
    with pytest.raises(pkg.ledger.LedgerError) as info:
        state.ledger.create(state.tool, Ev(pkg.ledger).init(state.tool))
    assert info.value.code == "LEDGER-EXISTS"
    with pytest.raises(pkg.ledger.LedgerError) as info:
        state.ledger.install(read_document(state.state))
    assert info.value.code == "LEDGER-EXISTS"
    assert (state.state / "ledger.json").read_bytes() == before


def test_restore_installs_a_verified_document(pkg):
    state = new_ledger(pkg)
    exported = read_document(state.state)
    target = pkg.root / "elsewhere"
    ledger = pkg.ledger.open_ledger(target, tool=state.tool, create=True)
    ctx = ledger.install(exported)
    assert ctx.pin == PIN and ctx.last_seq == 1
    exported["tool"]["digest"] = d("f")
    other = pkg.root / "third"
    forged = pkg.ledger.open_ledger(other, tool=state.tool, create=True)
    with pytest.raises(pkg.ledger.LedgerError) as info:
        forged.install(exported)
    assert info.value.code == "SCHEMA"  # the envelope no longer matches the ledger_init record
    assert not (other / "ledger.json").exists(), "a refused install writes nothing"


def test_restore_refuses_the_document_of_another_instrument(pkg):
    """A whole, valid ledger written by an instrument of another digest is not installed."""
    other_tree = pkg.root / "other-tool"
    shutil.copytree(pkg.tool, other_tree)
    (other_tree / "gcw_cascade" / "another_build.py").write_text("# another build\n", encoding="utf-8")
    other_tool = pkg.ledger.tool_identity(other_tree / "gcw_cascade.py")
    mine = pkg.ledger.tool_identity(pkg.tool / "gcw_cascade.py")
    assert other_tool.digest != mine.digest
    foreign = new_ledger(pkg, tool=other_tool, where="foreign")
    exported = read_document(foreign.state)
    assert exported["tool"]["digest"] == other_tool.digest
    target = pkg.root / "target"
    ledger = pkg.ledger.open_ledger(target, tool=mine, create=True)
    with pytest.raises(pkg.ledger.LedgerError) as info:
        ledger.install(exported)
    assert info.value.code == "TOOL-DIGEST-MISMATCH", info.value
    assert other_tool.digest in info.value.detail and mine.digest in info.value.detail
    assert not (target / "ledger.json").exists(), "a refused install writes nothing"


# --- derived state ---


def test_context_derives_runs_looks_findings_and_decisions(pkg):
    state = new_ledger(pkg, zones={"z": ZONE_HASH, "empty": pkg.ledger.EMPTY_ZONE_HASH})
    ev = Ev(pkg.ledger)
    with state.ledger.transaction("instrument") as tx:
        tx.append("run_opened", ev.run_opened("w1-r-security-A"))
        tx.append("attestation", ev.attestation("w1-r-security-A", 1))
        tx.append("attestation", ev.attestation("w1-r-security-A", 2))
        tx.append("look_credited", ev.look("w1-r-security-A", "z", "security", "R"))
        tx.append("look_credited", ev.look("w1-r-security-A", "z", "quality", "R", outcome="findings"))
        tx.append("finding_opened", ev.finding("F-1"))
        tx.append("run_closed", ev.run_closed("w1-r-security-A", ["z"], ["F-1"]))
        tx.append("run_opened", ev.run_opened("w1-p-quality-B", wave=1, pass_="P", leg="quality"))
        tx.append("attestation", ev.attestation("w1-p-quality-B", 1))
    ctx = state.ledger.read()
    assert ctx.pin == PIN and ctx.wave == 1 and ctx.rules_sha256 == d("r")
    assert ctx.open_runs()[0].id == "w1-p-quality-B"
    run = ctx.runs["w1-r-security-A"]
    assert not run.is_open and run.result == "credited" and run.attestations == 2 and run.leg == "security"
    assert ctx.runs["w1-p-quality-B"].attestations == 1
    empty = {key: 0 for key in ctx.coverage("z")}
    # a look with findings is a credited look, but not a clean one
    assert ctx.coverage("z") == {**empty, ("security", "R"): 1}
    assert ctx.coverage("no-such-zone") == empty
    assert [look.leg for look in ctx.valid_looks("z")] == ["security"]
    assert ctx.figure("R") == (0, 1) and ctx.figure("P") == (0, 0)
    assert ctx.open_findings()[0].id == "F-1" and ctx.next_finding_id == "F-2"
    assert ctx.next_decision_id == "D-1" and ctx.closures() == ()
    assert ctx.zones["z"].hash == ZONE_HASH and not ctx.zones["z"].empty
    assert ctx.zones["empty"].empty and not ctx.zones["empty"].non_empty_at_init
    assert ctx.consent == "owner's word, card cascade-fullproject"
    assert ctx.max_open == 4 and ctx.rules_problem, "no rules file sits beside this synthetic ledger"


def test_context_derives_the_closure_state_machine(pkg):
    state = new_ledger(pkg, zones={"z": ZONE_HASH})
    ev = Ev(pkg.ledger)
    with state.ledger.transaction("instrument") as tx:
        tx.append("run_opened", ev.run_opened("w1"))
        tx.append("finding_opened", ev.finding("F-1"))
        tx.append("run_closed", ev.run_closed("w1", [], ["F-1"]))
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("decision_recorded", ev.decision("D-1", "F-1"))
    ctx = state.ledger.read()
    assert ctx.open_findings() == () and ctx.live_disputes() == ()
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("decision_disputed", {"decision": ev.i("D-1"), "by": ev.r("tech-lead"), "reason": ev.r("quote is out of context")})
    ctx = state.ledger.read()
    assert [item.id for item in ctx.live_disputes()] == ["D-1"] and ctx.open_findings() == ()
    assert ctx.decisions[0].disputes == 1
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("decision_settled", {"decision": ev.i("D-1"), "outcome": ev.r("upheld"), "by": ev.r("tech-lead"), "reference": ev.r("owner, comment")})
    ctx = state.ledger.read()
    assert ctx.live_disputes() == () and ctx.decisions[0].state == "closed" and ctx.decisions[0].settled == "upheld"
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("decision_disputed", {"decision": ev.i("D-1"), "by": ev.r("tech-lead"), "reason": ev.r("new evidence")})
        tx.append("decision_settled", {"decision": ev.i("D-1"), "outcome": ev.r("reverted"), "by": ev.r("tech-lead"), "reference": ev.r("owner, comment")})
    ctx = state.ledger.read()
    assert [item.id for item in ctx.open_findings()] == ["F-1"], "reverted returns the finding to open"
    assert ctx.decisions[0].state == "reverted" and ctx.decisions[0].disputes == 2
    assert ctx.closures() == () and ctx.next_decision_id == "D-2"
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("decision_recorded", {**ev.decision("D-2", "F-1"), "outcome": ev.r("refuted"), "authority": ev.r("tech-lead"), "by": ev.r("tech-lead")})
    ctx = state.ledger.read()
    assert ctx.open_findings() == () and ctx.findings["F-1"].closure.id == "D-2"
    assert ctx.next_decision_id == "D-3"


def test_a_fix_is_the_third_closure_and_needs_its_commit(pkg):
    """`fixed` (Tech Lead, 2026-11-24): a true finding that is fixed closes like the other two."""
    state = new_ledger(pkg, zones={"z": ZONE_HASH})
    ev = Ev(pkg.ledger)
    with state.ledger.transaction("instrument") as tx:
        tx.append("run_opened", ev.run_opened("w1"))
        tx.append("finding_opened", ev.finding("F-1"))
        tx.append("run_closed", ev.run_closed("w1", [], ["F-1"]))
    fixed = {
        "id": ev.i("D-1"),
        "finding": ev.i("F-1"),
        "outcome": ev.r("fixed"),
        "commit": ev.i(PIN_NEXT),
        "evidence": ev.r("probes/conn_block_test.go: red at the pin, green after; mutation table 2/2"),
        "by": ev.r("tech-lead"),
        "severity": ev.i("P1"),
    }
    with pytest.raises(pkg.ledger.LedgerError) as info:
        with state.ledger.transaction("tech-lead") as tx:
            tx.append("decision_recorded", {**fixed, "commit": ev.i("not-a-commit")})
    assert info.value.code == "SCHEMA"
    with pytest.raises(pkg.ledger.LedgerError) as info:
        with state.ledger.transaction("tech-lead") as tx:
            tx.append("decision_recorded", {key: value for key, value in fixed.items() if key != "commit"})
    assert "names the commit of the fix" in info.value.detail
    with pytest.raises(pkg.ledger.LedgerError) as info:
        with state.ledger.transaction("tech-lead") as tx:
            tx.append("decision_recorded", {**fixed, "authority": ev.r("owner")})
    assert "carries no authority" in info.value.detail
    with pytest.raises(pkg.ledger.LedgerError) as info:
        with state.ledger.transaction("tech-lead") as tx:
            tx.append("decision_recorded", {**ev.decision("D-1", "F-1"), "authority": ev.i("owner")})
    assert info.value.code == "SCHEMA", "authority is reported, and absent only on a fix"
    with pytest.raises(pkg.ledger.LedgerError) as info:
        with state.ledger.transaction("tech-lead") as tx:
            tx.append("decision_recorded", {key: value for key, value in ev.decision("D-1", "F-1").items() if key != "authority"})
    assert "names the authority" in info.value.detail
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("decision_recorded", fixed)
    ctx = state.ledger.read()
    assert ctx.open_findings() == () and ctx.live_disputes() == ()
    closure = ctx.findings["F-1"].closure
    assert (closure.id, closure.outcome, closure.commit, closure.authority) == ("D-1", "fixed", PIN_NEXT, "")
    assert ctx.next_decision_id == "D-2"
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("decision_disputed", {"decision": ev.i("D-1"), "by": ev.r("tech-lead"), "reason": ev.r("the probe is green for the wrong reason")})
    assert [item.id for item in state.ledger.read().live_disputes()] == ["D-1"], "a fix can be disputed like any closure"


def test_context_voids_looks_by_change_and_by_reopen(pkg):
    state = new_ledger(pkg, zones={"z": ZONE_HASH})
    ev = Ev(pkg.ledger)

    def credited(run: str) -> None:
        with state.ledger.transaction("instrument") as tx:
            tx.append("run_opened", ev.run_opened(run))
            tx.append("run_closed", ev.run_closed(run, ["z"]))
            tx.append("look_credited", ev.look(run, "z", "security", "R"))

    credited("w1")
    assert state.ledger.read().coverage("z")[("security", "R")] == 1
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("zone_reopened", {"zone": ev.i("z"), "reason": ev.r("a finding touched the zone")})
    assert state.ledger.read().coverage("z") == {key: 0 for key in ctx_cells()}, "reopen stops the credited looks"
    credited("w2")
    assert state.ledger.read().coverage("z")[("security", "R")] == 1, "a look credited after the reopen counts"
    with state.ledger.transaction("tech-lead") as tx:
        tx.append("pin_moved", {"from": ev.i(PIN), "to": ev.i(PIN_NEXT), "changed": ev.i({"z": d("y")}), "opened_test_zones": ev.i([]), "emptied": ev.i([]), "rules_sha256": ev.i(d("r"))})
    moved = state.ledger.read()
    assert moved.pin == PIN_NEXT and moved.zones["z"].hash == d("y") and moved.zones["z"].changed
    assert moved.coverage("z") == {key: 0 for key in ctx_cells()}, "a changed zone loses its looks"
    with state.ledger.transaction("instrument") as tx:
        tx.append("run_opened", ev.run_opened("w3"))
        tx.append("run_closed", ev.run_closed("w3", ["z"]))
        tx.append("look_credited", ev.look("w3", "z", "security", "R", files_hash=d("y")))
    assert state.ledger.read().coverage("z")[("security", "R")] == 1


def ctx_cells() -> list[tuple[str, str]]:
    ledger = importlib.import_module("gcw_cascade.ledger")
    return [(leg, kind) for leg in ledger.LEGS for kind in ledger.PASSES]


def test_a_look_of_a_run_that_was_not_credited_never_counts(pkg):
    state = new_ledger(pkg, zones={"z": ZONE_HASH})
    ev = Ev(pkg.ledger)
    with state.ledger.transaction("instrument") as tx:
        tx.append("run_opened", ev.run_opened("w1"))
        tx.append("look_credited", ev.look("w1", "z", "security", "R"))
    assert state.ledger.read().coverage("z")[("security", "R")] == 0, "the run is still open"


# --- the rules file ---


def rules_text(name: str = "rules.toml") -> str:
    return (FIXTURE / name).read_text(encoding="utf-8")


MINIMAL_RULES = """
[[class]]
name = "go"
include = ["**/*.go"]
group = "directory"
test = "**/*_test.go"

[[class]]
name = "docs"
include = ["docs/**"]
group = "one"
title = "documentation"

[[pack]]
name = "all"
zones = ["app"]

[[analyzer]]
name = "stub"
argv = ["true"]
version_argv = ["true", "--version"]
report = "json"

[[baseline]]
analyzer = "stub"
rule = "R1"
path = "app/a.go"
line = 3
reason = "known and accepted: the index is checked by the caller"

[limits]
max_open = 4
brief_tokens = 13000
cores = 1
memory_gb = 1
"""


def write_rules(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "under-test.toml"
    path.write_text(text, encoding="utf-8")
    return path


def install_rules(tmp_path: Path, state: Path, text: str | None = None) -> Path:
    """The mini rules installed into ``state`` as ``init`` would find them.

    The placeholders of the fixture (@PYTHON@, @STUB_SCANNER@, @STUB_RULES@)
    become the interpreter of the test and the stub scanner with its rules,
    both copied into the test's own directory.
    """
    stubs = tmp_path / "stubs"
    stubs.mkdir(exist_ok=True)
    scanner = stubs / "stub_scanner.py"
    scanner_rules = stubs / "stub_scanner_rules.json"
    shutil.copy2(FIXTURE / "stub_scanner.py", scanner)
    shutil.copy2(FIXTURE / "stub_scanner_rules.json", scanner_rules)
    body = rules_text() if text is None else text
    body = (
        body.replace("@PYTHON@", sys.executable)
        .replace("@STUB_SCANNER@", str(scanner))
        .replace("@STUB_RULES@", str(scanner_rules))
    )
    state.mkdir(parents=True, exist_ok=True)
    os.chmod(state, 0o700)  # what `init` creates
    (state / "rules.toml").write_text(body, encoding="utf-8")
    return state / "rules.toml"


def test_rules_load_and_are_digested(pkg, tmp_path):
    rules = pkg.rules.load_rules(write_rules(tmp_path, MINIMAL_RULES))
    assert [klass.name for klass in rules.classes] == ["go", "docs"]
    assert rules.classes[0].group == "directory" and rules.classes[0].test == "**/*_test.go"
    assert rules.packs[0].name == "all" and rules.packs[0].zones == ("app",)
    assert rules.analyzers[0].name == "stub" and rules.analyzers[0].report == "json"
    assert rules.baseline[0].reason.startswith("known") and rules.baseline[0].line == 3
    assert rules.secrets is None, "no scanner declared: close will refuse, init does not"
    assert rules.limits.max_open == 4 and rules.limits.memory_gb == 1.0
    assert rules.sha256 == "sha256:" + hashlib.sha256(MINIMAL_RULES.encode("utf-8")).hexdigest()
    assert rules.origin == "tl"
    assert pkg.rules.load_rules(write_rules(tmp_path, MINIMAL_RULES), origin="repo").origin == "repo"
    installed = pkg.rules.load_rules(install_rules(tmp_path, tmp_path / "state"))
    assert installed.secrets is not None and installed.secrets.argv[0] == sys.executable
    assert installed.secrets.config == tmp_path / "stubs" / "stub_scanner_rules.json"
    assert installed.secrets.config_sha256.startswith("sha256:")
    # The fixture as it stands loads too, with its interpreter placeholder
    # intact. Only the config placeholder is resolved: a declared config is
    # read and hashed at load, so it has to exist (RULES-INVALID otherwise).
    raw = rules_text().replace("@STUB_RULES@", str(FIXTURE / "stub_scanner_rules.json"))
    assert pkg.rules.load_rules(write_rules(tmp_path, raw)).secrets.argv[0] == "@PYTHON@"
    with pytest.raises(pkg.rules.RulesError) as info:
        pkg.rules.load_rules(FIXTURE / "rules.toml")
    assert info.value.code == "RULES-INVALID" and "config" in info.value.detail


@pytest.mark.parametrize(
    "text, code",
    [
        ("[[class]", "RULES-INVALID"),
        (MINIMAL_RULES.replace("memory_gb = 1\n", ""), "LIMITS-MISSING"),
        (MINIMAL_RULES.replace("cores = 1\n", "cores = 0\n"), "LIMITS-MISSING"),
        (MINIMAL_RULES.replace('reason = "known and accepted: the index is checked by the caller"\n', ""), "BASELINE-REASON"),
        (MINIMAL_RULES.replace('analyzer = "stub"\nrule = "R1"', 'analyzer = "nobody"\nrule = "R1"'), "BASELINE-REASON"),
        (MINIMAL_RULES.replace('report = "json"', 'report = "gosec"'), "ANALYZER-FORMAT"),
        (MINIMAL_RULES.replace('report = "json"\n', ""), "ANALYZER-FORMAT"),
        (MINIMAL_RULES + '[analyzers]\nnone_declared_reason = "none"\n', "ANALYZER-FORMAT"),
        (MINIMAL_RULES.replace('title = "documentation"\n', ""), "RULES-INVALID"),
        (MINIMAL_RULES.replace('name = "docs"', 'name = "go"'), "RULES-INVALID"),
        (MINIMAL_RULES.replace("group = \"one\"", 'group = "many"'), "RULES-INVALID"),
        # the pack name becomes a run-id (and run-dir) component: the pack walks nowhere
        (MINIMAL_RULES.replace('name = "all"', 'name = "../outside"'), "RULES-INVALID"),
        (MINIMAL_RULES + "[unknown]\nx = 1\n", "RULES-INVALID"),
        (MINIMAL_RULES.replace('include = ["docs/**"]\n', 'include = []\n'), "RULES-INVALID"),
        (
            MINIMAL_RULES + '[secrets]\nargv = ["gitleaks", "dir", "--config", "{config}", "--report-path", "{report}", "{dir}"]\nversion_argv = ["gitleaks", "version"]\n',
            "RULES-INVALID",
        ),
    ],
)
def test_rules_file_refusals(pkg, tmp_path, text, code):
    with pytest.raises(pkg.rules.RulesError) as info:
        pkg.rules.load_rules(write_rules(tmp_path, text))
    assert info.value.code == code, info.value


def test_a_scanner_argv_that_uses_config_needs_the_config(pkg, tmp_path):
    """``{config}`` stands for the scanner's own rule file.

    Declared, the file is read and hashed at load. Undeclared, the placeholder
    would reach the scanner as an empty argument — a scanner error at close,
    named too late to be useful — so the rules file is refused instead.
    """
    table = '[secrets]\nargv = ["gitleaks", "dir", "--config", "{config}", "--report-path", "{report}", "{dir}"]\nversion_argv = ["gitleaks", "version"]\n'
    with pytest.raises(pkg.rules.RulesError) as info:
        pkg.rules.load_rules(write_rules(tmp_path, MINIMAL_RULES + table))
    assert info.value.code == "RULES-INVALID" and info.value.detail.endswith("argv uses {config} but no config is declared"), info.value
    own = tmp_path / "gitleaks.toml"
    own.write_text("[allowlist]\n", encoding="utf-8")
    loaded = pkg.rules.load_rules(write_rules(tmp_path, MINIMAL_RULES + table + f"config = {json.dumps(str(own))}\n"))
    assert loaded.secrets.config == own.resolve()
    assert loaded.secrets.config_sha256 == "sha256:" + hashlib.sha256(own.read_bytes()).hexdigest()


def test_no_analyzer_needs_a_reason_and_a_missing_rules_file_is_named(pkg, tmp_path):
    text = MINIMAL_RULES.split("[[analyzer]]")[0] + '[analyzers]\nnone_declared_reason = "a repository without code"\n[limits]\nmax_open = 1\nbrief_tokens = 1\ncores = 1\nmemory_gb = 1\n'
    rules = pkg.rules.load_rules(write_rules(tmp_path, text))
    assert rules.analyzers == () and rules.baseline == ()
    with pytest.raises(pkg.rules.RulesError) as info:
        pkg.rules.load_rules(tmp_path / "absent.toml")
    assert info.value.code == "RULES-MISSING"


def test_additive_fields_brief_budget_per_leg_and_web_facing(pkg, tmp_path):
    """Additive items (b) and (c) of the Tech Lead, 2026-11-24: nothing existing moved."""
    text = MINIMAL_RULES.replace('name = "docs"\n', 'name = "docs"\nweb_facing = true\n')
    text = text.replace('name = "all"\n', 'name = "all"\nweb_facing = true\n')
    text += "\n[limits.security]\nbrief_tokens = 15000\n"
    rules = pkg.rules.load_rules(write_rules(tmp_path, text))
    assert rules.limits.brief_tokens == 13000 == pkg.rules.DEFAULT_BRIEF_TOKENS
    assert rules.limits.brief_tokens_by_leg == {"security": 15000}
    assert [klass.web_facing for klass in rules.classes] == [False, True]
    assert rules.packs[0].web_facing is True
    budget = pkg.rules.brief_budget
    assert budget(rules.limits, "security") == 15000 and budget(rules.limits, "quality") == 13000
    plain = pkg.rules.load_rules(write_rules(tmp_path, MINIMAL_RULES))
    assert plain.limits.brief_tokens_by_leg == {} and not plain.packs[0].web_facing
    assert not any(klass.web_facing for klass in plain.classes)
    # the absent line means the default
    default = pkg.rules.load_rules(write_rules(tmp_path, MINIMAL_RULES.replace("brief_tokens = 13000\n", "")))
    assert default.limits.brief_tokens == 13000
    for broken, code in [
        (MINIMAL_RULES + "\n[limits.nobody]\nbrief_tokens = 1\n", "LIMITS-MISSING"),
        (MINIMAL_RULES + "\n[limits.security]\nbrief_tokens = 0\n", "LIMITS-MISSING"),
        (MINIMAL_RULES + "\n[limits.security]\nmax_open = 1\n", "LIMITS-MISSING"),
        (MINIMAL_RULES.replace('name = "docs"\n', 'name = "docs"\nweb_facing = "yes"\n'), "RULES-INVALID"),
        (MINIMAL_RULES.replace('name = "all"\n', 'name = "all"\nweb_facing = 1\n'), "RULES-INVALID"),
    ]:
        with pytest.raises(pkg.rules.RulesError) as info:
            pkg.rules.load_rules(write_rules(tmp_path, broken))
        assert info.value.code == code, info.value
    skeleton = pkg.rules.skeleton_bytes().decode("utf-8")  # both shown as commented examples
    assert "# web_facing = true" in skeleton and "# [limits.security]" in skeleton


def test_the_skeleton_is_a_draft_until_edited(pkg, tmp_path):
    dest = tmp_path / "state" / "rules.toml"
    dest.parent.mkdir()
    pkg.rules.write_skeleton(dest)
    assert dest.read_bytes() == pkg.rules.skeleton_bytes()
    written = dest.read_bytes()
    with pytest.raises(pkg.rules.RulesError) as info:
        pkg.rules.write_skeleton(dest)
    assert info.value.code == "RULES-DRAFT" and dest.read_bytes() == written, "never over an edited file"
    with pytest.raises(pkg.rules.RulesError) as info:
        pkg.rules.load_rules(dest)
    assert info.value.code == "RULES-DRAFT"


def test_class_globs_match_the_whole_path_and_take_the_first_class(pkg):
    rules = pkg.rules.load_rules(write_rules(pkg.root, MINIMAL_RULES))
    (_, go), (_, docs) = pkg.rules.class_matchers(rules)
    assert go.match("main.go") and go.match("a/b/c.go") and not go.match("a/b/c.go.txt")
    assert go.test.match("a/b/x_test.go") and not go.test.match("a/test.go")
    assert docs.match("docs/a.md") and docs.match("docs/deep/b.md") and not docs.match("doc/a.md")
    assert not go.match("README.md")
    split = pkg.rules.load_rules(
        write_rules(
            pkg.root,
            MINIMAL_RULES.replace('test = "**/*_test.go"', 'test = "**/*_test.go"\nexclude = ["**/testdata/**"]').replace(
                'title = "documentation"', 'title = "documentation"\nexclude = ["docs/skip/**"]'
            ),
        )
    )
    (_, go), (_, docs) = pkg.rules.class_matchers(split)
    assert not go.match("a/testdata/x.go") and not docs.match("docs/skip/a.md")


# --- git plumbing ---


def fixture_lines(*relative: str) -> int:
    return sum(len((FIXTURE / "tree" / name).read_text(encoding="utf-8").split("\n")) - 1 for name in relative)


def test_ls_tree_and_line_count_read_the_pin_through_objects(pkg, tmp_path):
    repo = make_repo(tmp_path)
    pin = git(repo, "rev-parse", "HEAD").stdout.strip()
    entries = pkg.gitutil.ls_tree(repo, pin)
    names = [entry.path for entry in entries]
    assert names == sorted(names) and len(names) == 9 and "stray/unknown.dat" not in names
    assert {entry.type for entry in entries} == {"blob"} and all(len(entry.oid) == 40 for entry in entries)
    counts = pkg.gitutil.line_count(repo, pin, ())
    assert counts["app/a.go"] == fixture_lines("app/a.go") == 12
    assert counts["README.md"] == 5 and sum(counts.values()) == fixture_lines(*names)
    assert pkg.gitutil.line_count(repo, pin, ["lib/only.go", "missing"]) == {"lib/only.go": 6}
    # the working tree is not consulted: edit it, the pin still reads the commit
    (repo / "app" / "a.go").write_text("broken\n", encoding="utf-8")
    assert pkg.gitutil.line_count(repo, pin, ())["app/a.go"] == 12
    assert pkg.gitutil.read_blob(repo, pin, "lib/only.go").startswith(b"package lib")
    with pytest.raises(pkg.gitutil.GitError):
        pkg.gitutil.read_blob(repo, pin, "no/such/file")
    # a last line without a newline counts
    (repo / "app" / "a.go").write_text("package app\nfuncbroken", encoding="utf-8")
    (repo / "tail.txt").write_text("a\nb", encoding="utf-8")
    head = commit_all(repo, "tail")
    assert pkg.gitutil.line_count(repo, head, ())["tail.txt"] == 2
    assert pkg.gitutil.line_count(repo, head, ())["app/a.go"] == 2
    assert pkg.gitutil.line_count(repo, head, ("README.md",)) == {"README.md": 5}


def test_rev_parse_refuses_what_is_not_a_commit(pkg, tmp_path):
    repo = make_repo(tmp_path)
    head = git(repo, "rev-parse", "HEAD").stdout.strip()
    assert pkg.gitutil.rev_parse(repo, "HEAD") == pkg.gitutil.rev_parse(repo, head) == head
    git(repo, "tag", "-a", "v1", "-m", "v1")
    assert pkg.gitutil.rev_parse(repo, "v1") == head, "a tag peels to its commit"
    for ref in ("no-such-ref", "--output=x", "HEAD^{tree}"):
        with pytest.raises(pkg.gitutil.GitError) as info:
            pkg.gitutil.rev_parse(repo, ref)
        assert info.value.code == "BAD-REVISION"
    for commit in ("HEAD", "--force", "abc"):
        with pytest.raises(pkg.gitutil.GitError) as info:
            pkg.gitutil.ls_tree(repo, commit)
        assert info.value.code == "BAD-COMMIT"
    with pytest.raises(pkg.gitutil.GitError) as info:
        pkg.gitutil.toplevel(tmp_path / "nowhere")
    assert info.value.code == "NOT-A-REPO"


def test_name_status_never_reports_a_rename(pkg, tmp_path):
    repo = make_repo(tmp_path)
    base = git(repo, "rev-parse", "HEAD").stdout.strip()
    (repo / "app" / "a.go").rename(repo / "app" / "moved.go")
    (repo / "docs" / "spec.md").write_text("changed\n", encoding="utf-8")
    (repo / "lib" / "only.go").unlink()
    head = commit_all(repo, "moves")
    assert pkg.gitutil.name_status(repo, base, head) == [  # in path order: no rename is inferred
        ("D", "app/a.go"),
        ("A", "app/moved.go"),
        ("M", "docs/spec.md"),
        ("D", "lib/only.go"),
    ]
    assert pkg.gitutil.name_status(repo, base, base) == []


def test_zone_hash_is_taken_over_the_zone_s_records(pkg, tmp_path):
    repo = make_repo(tmp_path)
    base = git(repo, "rev-parse", "HEAD").stdout.strip()
    entries = pkg.gitutil.ls_tree(repo, base)
    app = [entry for entry in entries if entry.path in ("app/a.go", "app/z.go")]
    digest = pkg.gitutil.records_hash(app)
    assert pkg.gitutil.zone_hash(repo, base, ["app/z.go", "app/a.go"]) == digest == "sha256:" + hashlib.sha256(
        "".join(entry.record() for entry in app).encode("utf-8")
    ).hexdigest()
    assert pkg.gitutil.zone_hash(repo, base, []) == "sha256:" + hashlib.sha256(b"").hexdigest()
    (repo / "docs" / "spec.md").write_text("only the document changed\n", encoding="utf-8")
    head = commit_all(repo, "docs")
    assert pkg.gitutil.zone_hash(repo, head, ["app/z.go", "app/a.go"]) == digest, "an untouched zone keeps its hash"
    assert pkg.gitutil.zone_hash(repo, head, ["docs/spec.md"]) != pkg.gitutil.zone_hash(repo, base, ["docs/spec.md"])


def add_worktree(pkg, repo: Path, path: Path, commit: str) -> Path:
    """A run worktree of ``repo``, detached at ``commit``; removed by the test."""
    pkg.gitutil.worktree_add(repo, path, commit)
    return path


def test_tree_delta_of_a_clean_tree_is_empty(pkg, tmp_path):
    repo = make_repo(tmp_path)
    base = git(repo, "rev-parse", "HEAD").stdout.strip()
    worktree = add_worktree(pkg, repo, tmp_path / "wt" / "cas-run", base)
    assert pkg.gitutil.tree_delta(repo, worktree, base) == []
    assert not (worktree / ".git").is_dir() and (worktree / ".git").is_file()
    assert git(worktree, "status", "--porcelain").stdout == ""
    # the real index of the worktree is not touched by the comparison
    assert git(worktree, "ls-files").stdout.count("\n") == 9


def test_tree_delta_reports_every_kind_of_difference(pkg, tmp_path):
    repo = make_repo(tmp_path)
    base = git(repo, "rev-parse", "HEAD").stdout.strip()
    (repo / ".git" / "info" / "exclude").write_text("*.log\n", encoding="utf-8")
    worktree = add_worktree(pkg, repo, tmp_path / "wt" / "cas-run", base)
    (worktree / "app" / "a.go").write_text("package app\n", encoding="utf-8")  # modified
    (worktree / "app" / "z.go").unlink()  # deleted
    (worktree / "README.md").chmod(0o755)  # mode
    (worktree / "docs" / "spec.md").unlink()  # type change: a symlink in place of the file
    (worktree / "docs" / "spec.md").symlink_to("../README.md")
    (worktree / "app" / "cas-run_probe_test.go").write_text("package app\n", encoding="utf-8")  # new
    (worktree / "app" / "debug.log").write_text("x\n", encoding="utf-8")  # new and ignored
    (worktree / "app" / "build").mkdir()
    (worktree / "app" / "build" / "out.bin").write_bytes(b"\x00\x01")  # new, nested, binary
    Delta = pkg.gitutil.TreeDelta
    expected = [
        Delta("M", "app/a.go", False),
        Delta("A", "app/build/out.bin", False),
        Delta("A", "app/cas-run_probe_test.go", False),
        Delta("A", "app/debug.log", True),
        Delta("D", "app/z.go", False),
        Delta("T", "docs/spec.md", False),
    ]
    filemode = git(repo, "config", "--bool", "core.filemode").stdout.strip() == "true"
    if filemode:  # a mode change is a difference wherever git can see modes
        expected.insert(0, Delta("M", "README.md", False))
    assert pkg.gitutil.tree_delta(repo, worktree, base) == expected


def test_tree_delta_sees_an_edit_hidden_by_skip_worktree(pkg, tmp_path):
    """``git status`` misses an edit made after --skip-worktree; the temporary index does not."""
    repo = make_repo(tmp_path)
    base = git(repo, "rev-parse", "HEAD").stdout.strip()
    worktree = add_worktree(pkg, repo, tmp_path / "wt" / "cas-run", base)
    git(worktree, "update-index", "--skip-worktree", "app/a.go")
    (worktree / "app" / "a.go").write_text("package app\n\nvar Hidden = 1\n", encoding="utf-8")
    assert git(worktree, "status", "--porcelain").stdout == ""
    assert git(worktree, "diff-files", "--name-only").stdout == ""
    assert pkg.gitutil.tree_delta(repo, worktree, base) == [pkg.gitutil.TreeDelta("M", "app/a.go", False)]
    git(worktree, "update-index", "--no-skip-worktree", "app/a.go")


def test_resolve_reads_the_object_database_alone(pkg, tmp_path):
    repo = make_repo(tmp_path)
    head = git(repo, "rev-parse", "HEAD").stdout.strip()
    git(repo, "tag", "-a", "v1", "-m", "v1")
    resolve = pkg.gitutil.resolve
    assert resolve(repo, head) == resolve(repo, head[:7]) == resolve(repo, "HEAD")
    assert resolve(repo, "main") == resolve(repo, "v1") == head, "a tag peels to its commit"
    for ref in ("no-such-ref", "--output=x", "HEAD^{tree}", "", "a b", "-", "1" * 40):
        with pytest.raises(pkg.gitutil.GitError) as info:
            resolve(repo, ref)
        assert info.value.code == "BAD-REVISION", ref


def run_logged(tool: Path, log_dir: Path, *args: object) -> SimpleNamespace:
    """Run the entry with a ``git`` on PATH that records every invocation and runs the real one."""
    wrapper = log_dir / "bin"
    wrapper.mkdir(parents=True, exist_ok=True)
    real = shutil.which("git", path="/usr/bin:/bin")
    script = wrapper / "git"
    script.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{log_dir}/git.log"\nexec "{real}" "$@"\n', encoding="utf-8")
    script.chmod(0o755)
    done = run_tool(tool, *args, env={**ENV, "PATH": f"{wrapper}:/usr/bin:/bin"})
    log = log_dir / "git.log"
    done.argv = [line.split() for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    # after the fixed prefix --no-optional-locks -C <dir>; the config
    # neutralizers (-c key=value × 3) sit between them and the subcommand
    done.subcommands = [
        words[words.index("-C") + 2] for words in done.argv if "-C" in words
    ]
    return done


def test_shared_git_state_and_refs_state(pkg, tmp_path):
    repo = make_repo(tmp_path)
    for sample in (repo / ".git" / "hooks").glob("*.sample"):
        sample.unlink()
    before = pkg.gitutil.shared_git_state(repo)
    assert set(before) == {"config", "hooks", "info/exclude"}
    assert before["hooks"] == pkg.ledger.digest_tree({}), "no hook file, no hooks digest"
    (repo / ".git" / "hooks" / "pre-commit").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    (repo / ".git" / "info" / "exclude").write_text("*.log\n", encoding="utf-8")
    git(repo, "config", "core.autocrlf", "true")
    after = pkg.gitutil.shared_git_state(repo)
    assert after["hooks"] != before["hooks"] and after["config"] != before["config"]
    assert after["info/exclude"] != before["info/exclude"]
    assert after["hooks"] == pkg.ledger.digest_tree({"pre-commit": b"#!/bin/sh\nexit 1\n"})
    refs = pkg.gitutil.refs_state(repo)
    assert set(refs) == {"refs/heads/main"}
    git(repo, "checkout", "-q", "-b", "topic")
    (repo / "README.md").write_text("stash me\n", encoding="utf-8")
    git(repo, "stash")
    refs = pkg.gitutil.refs_state(repo)
    assert set(refs) == {"refs/heads/main", "refs/heads/topic", "refs/stash"}


def test_worktree_add_and_remove_from_outside(pkg, tmp_path):
    repo = make_repo(tmp_path)
    base = git(repo, "rev-parse", "HEAD").stdout.strip()
    worktree = add_worktree(pkg, repo, tmp_path / "wt" / "cas-run", base)
    assert git(worktree, "rev-parse", "HEAD").stdout.strip() == base, "detached at the pin"
    with pytest.raises(pkg.gitutil.GitError) as info:
        pkg.gitutil.worktree_remove(repo, repo)
    assert "not a linked worktree" in info.value.detail
    with pytest.raises(pkg.gitutil.GitError):
        pkg.gitutil.worktree_remove(repo, tmp_path / "wt" / "never-added")
    assert repo.exists() and worktree.exists()
    holder = subprocess.Popen(["/bin/sleep", "60"], cwd=str(worktree))
    try:
        assert pkg.gitutil.worktree_remove(repo, worktree) == "busy", \
            "a process has its cwd inside — the reason names busy, not a git failure"
        assert worktree.exists()
    finally:
        holder.kill()
        holder.wait()
    (worktree / "app" / "a.go").write_text("dirty\n", encoding="utf-8")  # a dirty worktree is still removed
    assert pkg.gitutil.worktree_remove(repo, worktree) is None
    assert not worktree.exists()
    assert "cas-run" not in git(repo, "worktree", "list").stdout
    assert repo.exists() and (repo / "app" / "a.go").read_text(encoding="utf-8").startswith("package app")


def test_git_never_inherits_a_redirect_of_the_repository(pkg, tmp_path, monkeypatch):
    """GIT_DIR of the environment cannot pull a ``git -C`` command elsewhere."""
    repo = make_repo(tmp_path)
    other = make_repo(tmp_path / "other")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    monkeypatch.setenv("GIT_INDEX_FILE", str(other / ".git" / "index"))
    pin = git(repo, "rev-parse", "HEAD").stdout.strip()
    assert [entry.path for entry in pkg.gitutil.ls_tree(repo, pin)].__len__() == 9
    with pytest.raises(pkg.gitutil.GitError) as info:
        pkg.gitutil.rev_parse(repo, "1" * 40)
    assert info.value.code == "BAD-REVISION", "the object belongs to no repository asked for"
    assert pkg.gitutil.toplevel(repo) == Path(os.path.realpath(repo))


def test_blob_heads_drops_a_path_the_batch_cannot_carry(pkg, tmp_path):
    """QW13-1: a path holding a newline or a carriage return cannot ride one
    ``cat-file --batch`` request line — the batch conversation reads lines,
    so ``a\\nb`` would be sent as two requests and every later header would
    pair with the wrong name (misframed headers surface as a GitError or a
    misread head). ``blob_heads`` drops such a path under the vanished
    contract — no head, the caller's filter decides — and the batch
    conversation completes normally. Mutation check: revert the newline
    filter of ``blob_heads`` and the pairing breaks, which turns this red."""
    repo = make_repo(tmp_path)
    (repo / "a\nb").write_text("newline\n", encoding="utf-8")
    (repo / "a\rb").write_text("carriage\n", encoding="utf-8")
    (repo / "ok").write_text("clean\n", encoding="utf-8")
    pin = commit_all(repo, "names the batch cannot carry")
    heads = pkg.gitutil.blob_heads(repo, pin, ["a\nb", "a\rb", "ok"], limit=8)
    assert set(heads) == {"ok"}, "only a name the batch can carry yields a head"
    assert heads["ok"] == b"clean\n"


def test_the_batch_context_manager_reaps_a_cut_short_conversation(pkg, tmp_path, monkeypatch):
    """QW13-3: the ``finally`` of ``_batch`` kills the git child first and
    then waits — a conversation an exception cut short may leave git
    blocked writing a body nobody reads (a bare ``wait()`` there would
    hang; the kill unblocks every pipe) — and by the time the ``with`` ends
    the child must be reaped. A fake ``git`` on PATH blocks the batch (the
    technique of ``run_logged``, blocking instead of recording), the
    conversation is raised mid-stream, and the child is polled right after
    the GitError. R15-3: the poll alone cannot distinguish kill+wait from
    wait-alone — a wait-only finally stalls inside the fake git's sleep
    and then passes — so the with-block is also bounded by an
    elapsed-wall-time assert well under the child's window. Mutation
    check: empty the finally's kill+wait and the child is still alive
    here, which turns this red — the pin never hangs: the blocked child
    stays alive without the kill, so the poll assert fails immediately;
    replace kill+wait with wait alone and the elapsed assert fires inside
    the fake git's window, which turns this red too (run that mutation
    with a shortened fake-git sleep to keep the red run fast)."""
    repo = make_repo(tmp_path)
    wrapper = tmp_path / "bin"
    wrapper.mkdir()
    real = shutil.which("git", path="/usr/bin:/bin")
    script = wrapper / "git"
    script.write_text(
        "#!/bin/sh\n"
        'case "$*" in *cat-file\\ --batch*) exec /bin/sleep 30 ;; esac\n'
        f'exec "{real}" "$@"\n',
        encoding="utf-8",
    )
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{wrapper}:{os.environ['PATH']}")
    started = time.monotonic()
    with pytest.raises(pkg.gitutil.GitError) as info:
        with pkg.gitutil._batch(repo) as proc:
            assert proc.stdin is not None
            proc.stdin.write(b"the conversation started\n")
            proc.stdin.flush()  # the request rides the OS pipe, as a real writer's flush would
            raise pkg.gitutil.GitError("GIT", "the injected mid-conversation failure")
    elapsed = time.monotonic() - started
    assert "injected" in info.value.detail, "the conversation's own failure is what the caller sees"
    assert proc.poll() is not None, "the finally killed and waited the blocked child away"
    assert elapsed < 10, (
        f"the with-block took {elapsed:.1f}s — a wait-only finally stalls for the "
        "blocked child's whole window; kill+wait returns at once"
    )


def test_a_batch_close_whose_writer_still_feeds_keeps_the_conversations_own_failure(
    pkg, tmp_path, monkeypatch
):
    """R15-2: the ``finally`` of ``_batch`` closes stdin/stdout/stderr, and
    the stdin close FLUSHES what the writer thread still had buffered —
    when the reader cut the conversation while the writer was still
    feeding a request body larger than the pipe buffer, that flush meets
    the killed child's dead pipe and raises BrokenPipeError INSIDE the
    finally, replacing the conversation's own GitError. Every close is
    guarded (OSError/ValueError swallowed: a close of a pipe whose reader
    died must not mask the conversation's own failure — the load-bearing
    leg is BrokenPipeError ⊂ OSError; ValueError stays as harmless
    belt-and-suspenders for io state edge cases, since a close of an
    already-closed file is a documented no-op that raises nothing). The
    pin drives ``blob_heads``
    with a fake git that never reads and never answers, a request body of
    several MiB (well past the 64 KiB pipe buffer), and a reader that
    stalls past the writer's fill and then raises mid-conversation; the
    ORIGINAL GitError must reach the caller and the child must be reaped.
    Mutation check: drop the close guards and the buffered flush turns the
    finally's close into BrokenPipeError, which replaces the GitError and
    turns this red."""
    repo = make_repo(tmp_path)
    pin = git(repo, "rev-parse", "HEAD").stdout.strip()
    wrapper = tmp_path / "bin"
    wrapper.mkdir()
    real = shutil.which("git", path="/usr/bin:/bin")
    script = wrapper / "git"
    script.write_text(
        "#!/bin/sh\n"
        'case "$*" in *cat-file\\ --batch*) exec /bin/sleep 30 ;; esac\n'
        f'exec "{real}" "$@"\n',
        encoding="utf-8",
    )
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{wrapper}:{os.environ['PATH']}")

    # The request body rides well past the pipe buffer: thousands of long
    # request lines, so the writer is still holding buffered bytes when
    # the reader cuts the conversation.
    prefix = "dir" + "x" * 180
    paths = [f"{prefix}{index}.md" for index in range(40000)]

    # The reader stalls a beat — the writer fills the OS pipe and blocks
    # mid-feed — then raises the conversation's own failure.
    def cut_readline(proc, deadline):
        time.sleep(0.2)
        raise pkg.gitutil.GitError("GIT", "the injected mid-conversation failure")

    monkeypatch.setattr(pkg.gitutil, "_readline_deadline", cut_readline)

    holder: dict = {}
    real_batch = pkg.gitutil._batch

    @contextmanager
    def recording_batch(*args, **kwargs):
        with real_batch(*args, **kwargs) as proc:
            holder["proc"] = proc
            yield proc

    monkeypatch.setattr(pkg.gitutil, "_batch", recording_batch)
    with pytest.raises(pkg.gitutil.GitError) as info:
        pkg.gitutil.blob_heads(repo, pin, paths, limit=8)
    assert "injected" in info.value.detail, "the conversation's own failure is what the caller sees"
    assert holder["proc"].poll() is not None, "the finally reaped the killed child"


# --- the secret-check boundary ---


CANARY = "GCWCASCADE-CANARY-7f3a9c2e1b8d"  # the stub's synthetic format: not a secret, no real scanner flags it


def secrets_module():
    return importlib.import_module("gcw_cascade.secrets")


def stub_rules(path: Path, argv: list[str], *, version_argv=("true",), config: str | None = None) -> object:
    """A Scanner record as [secrets] of a rules file declares one."""
    rules = importlib.import_module("gcw_cascade.rules")
    table = f"argv = {json.dumps(argv)}\nversion_argv = {json.dumps(list(version_argv))}\n"
    if config:
        table += f"config = {json.dumps(config)}\n"
    path.write_text(
        MINIMAL_RULES.split("[[analyzer]]")[0]
        + '[analyzers]\nnone_declared_reason = "none"\n[secrets]\n'
        + table
        + "\n[limits]\nmax_open = 1\nbrief_tokens = 13000\ncores = 1\nmemory_gb = 1\n",
        encoding="utf-8",
    )
    loaded = rules.load_rules(path)
    assert loaded.secrets is not None
    return loaded.secrets


def fake_scanner(path: Path, body: str) -> Path:
    """A stand-in for a broken scanner: a Python script with the argv contract of gitleaks."""
    path.write_text("import json, sys\n" + body, encoding="utf-8")
    return path


def seeded(directory: Path, *, line: int = 3) -> Path:
    """A raw run report with the canary on line ``line`` of it."""
    directory.mkdir(parents=True, exist_ok=True)
    report = directory / "report.md"
    report.write_text(
        "# Run report\n\n" + "filler line\n" * (line - 3) + f"the key in the config is {CANARY} and it works\n" + "closing line\n",
        encoding="utf-8",
    )
    assert report.read_text(encoding="utf-8").split("\n")[line - 1].count(CANARY) == 1
    return report


def test_scan_returns_coordinates_and_a_rule_and_never_a_value(pkg, tmp_path):
    S = secrets_module()
    rules_path = install_rules(tmp_path, tmp_path / "state")  # the stub scanner of the mini rules
    scanner = pkg.rules.load_rules(rules_path).secrets
    clean = tmp_path / "clean"
    clean.mkdir()
    (clean / "notes.md").write_text("nothing to find here\n", encoding="utf-8")
    assert S.scan(scanner, clean) == []
    report = seeded(tmp_path / "runs" / "w1")
    before = sorted(path.name for path in report.parent.iterdir())
    strays = set(Path(tempfile.gettempdir()).glob("gcw-cascade-scan-*"))
    hits = S.scan(scanner, report.parent)
    assert hits == [S.Hit("report.md", 3, "cascade-canary", 3)]
    assert [field for field in vars(hits[0])] == ["file", "line", "rule", "end_line"], (
        "coordinates and the rule only — the value itself is never a field"
    )
    assert CANARY not in repr(hits) and CANARY not in str(hits)
    assert sorted(path.name for path in report.parent.iterdir()) == before, "the scan leaves nothing in the scanned directory"
    leftovers = set(Path(tempfile.gettempdir()).glob("gcw-cascade-scan-*"))
    assert leftovers == strays, "and its own report directory is gone"
    masked = S.mask_bytes(report.read_bytes(), hits)
    assert CANARY not in masked.decode("utf-8")
    assert masked.decode("utf-8").split("\n") == [
        "# Run report",
        "",
        "[[gcw-cascade: line masked — rule cascade-canary, report.md:3]]",
        "closing line",
        "",
    ]
    assert S.mask_bytes(b"a\nb\n", []) == b"a\nb\n" and S.mask_bytes(b"a\nb", []) == b"a\nb", "a file without a hit is untouched"
    # Q4-3 residue: masking is deterministic — a re-mask reproduces byte
    # for byte what the first mask produced, so any digest recorded over
    # the masked copy is reproducible from the original alone.
    assert S.mask_bytes(report.read_bytes(), hits) == masked, "masking is deterministic (digest equality)"


def test_no_scanner_or_a_failing_scanner_fails_closed(pkg, tmp_path):
    S = secrets_module()
    directory = tmp_path / "runs" / "w1"
    seeded(directory)
    with pytest.raises(S.SecretsError) as info:
        S.scan(None, directory)
    assert info.value.code == "SECRET-SCANNER" and "declared" in info.value.detail

    def script(name: str, body: str) -> str:
        return str(fake_scanner(tmp_path / f"{name}.py", body))

    def scanning(argv: list[str]):
        number = next(counter)
        return S.scan(stub_rules(tmp_path / f"rules-{number}.toml", argv), directory)

    counter = iter(range(100))
    python = sys.executable
    report_of = "open(sys.argv[2], 'w')"
    cases = [
        ("a scanner error", [python, script("exit2", "sys.exit(2)\n"), "{dir}", "{report}"]),
        ("not on PATH", ["/nowhere/no-such-scanner", "{dir}", "{report}"]),
        ("a report that is not JSON", [python, script("text", report_of + ".write('leak at line 3')\nsys.exit(1)\n"), "{dir}", "{report}"]),
        ("a finding without a rule", [python, script("norule", report_of + ".write(json.dumps([{'File': 'report.md', 'StartLine': 3}]))\nsys.exit(1)\n"), "{dir}", "{report}"]),
        ("exit 1 and no report", [python, script("lie", "sys.exit(1)\n"), "{dir}", "{report}"]),
        ("exit 1 and an empty report", [python, script("empty", report_of + ".write('[]')\nsys.exit(1)\n"), "{dir}", "{report}"]),
    ]
    for name, argv in cases:
        with pytest.raises(S.SecretsError) as info:
            scanning(argv)
        assert info.value.code == "SECRET-SCANNER", name
    # the scanner's own output is never repeated: it may hold a value
    loud = [python, script("loud", f"sys.stderr.write('the value is {CANARY}\\n')\nsys.exit(2)\n"), "{dir}", "{report}"]
    with pytest.raises(S.SecretsError) as info:
        scanning(loud)
    assert info.value.code == "SECRET-SCANNER" and "exited 2" in info.value.detail
    assert CANARY not in str(info.value) and CANARY not in info.value.detail
    # a scanner that runs and says nothing was found is a clean answer
    assert scanning([python, script("quiet", "sys.exit(0)\n"), "{dir}", "{report}"]) == []
    # the placeholders reach the scanner as the paths they stand for
    config = tmp_path / "scanner.toml"
    config.write_text("[extend]\nuseDefault = true\n", encoding="utf-8")
    seen = tmp_path / "argv.json"
    argv = [python, script("seen", "import json, sys\nopen(sys.argv[-1], 'w').write(json.dumps(sys.argv[1:-1]))\nsys.exit(0)\n"), "--config", "{config}", "{dir}", "{report}", str(seen)]
    S.scan(stub_rules(tmp_path / "config.toml", argv, config=str(config)), directory)
    recorded = json.loads(seen.read_text(encoding="utf-8"))
    assert recorded[:3] == ["--config", str(config), str(directory)]
    assert recorded[3].endswith("/report.json") and recorded[3] != str(directory), "the report is never written inside the scanned directory"


def test_a_scanner_that_does_not_answer_its_version_argv_fails_closed(pkg, tmp_path):
    """TG-2 of the G6 contract-QA audit (CR-046 cause 4: nothing checks):
    ``version()`` refuses SECRET-SCANNER when the declared scanner does not
    answer its version_argv — a nonzero exit, a silent exit, or no binary
    at all. The analyzer half of the same doctrine is pinned in
    test_cascade_runs.py (the broken version_argv there); the scanner half
    shipped unpinned. Attribution: TG-2 / G6 contract-QA / CR-046 cause 4."""
    S = secrets_module()
    python = sys.executable
    assert S.version(
        stub_rules(tmp_path / "rules-ok.toml", ["true", "{dir}", "{report}"], version_argv=[python, "-I", "-B", "-c", "print('stub-scanner 9.9 (gitleaks contract)')"])
    ) == "stub-scanner 9.9 (gitleaks contract)", "a scanner that answers has a version"
    cases = [
        ("exits nonzero", [python, "-I", "-B", "-c", "import sys; sys.exit(3)"]),
        ("exits clean and silent", [python, "-I", "-B", "-c", "import sys; sys.exit(0)"]),
        ("is not on PATH", ["/nowhere/no-such-scanner", "--version"]),
    ]
    for name, version_argv in cases:
        scanner = stub_rules(tmp_path / f"rules-{name.replace(' ', '-')}.toml", ["true", "{dir}", "{report}"], version_argv=version_argv)
        with pytest.raises(S.SecretsError) as info:
            S.version(scanner)
        assert info.value.code == "SECRET-SCANNER", name
        assert "version_argv" in info.value.detail, name


def test_a_scan_that_outlives_its_deadline_fails_closed(pkg, monkeypatch, tmp_path):
    """TG-3 of the G6 contract-QA audit (CR-046 cause 4: nothing checks):
    ``SCANNER_TIMEOUT_S`` is documented fail-closed behavior — a scan that
    outlives the deadline raises SECRET-SCANNER instead of hanging. The
    git-side analog is pinned (test_cascade_runs.py, ``GIT_TIMEOUT_S`` = 1);
    the same deterministic monkeypatch pattern lands here: the deadline is
    shortened and the stub scanner sleeps far past it, so the refusal is
    prompt, not a 600s wait."""
    S = secrets_module()
    directory = tmp_path / "runs" / "w1"
    seeded(directory)
    slow = tmp_path / "slow-scanner.py"
    slow.write_text("import sys, time\ntime.sleep(5)\n", encoding="utf-8")  # answers nothing, holds the scan
    scanner = stub_rules(tmp_path / "rules-slow.toml", [sys.executable, "-I", "-B", str(slow), "{dir}", "{report}"])
    monkeypatch.setattr(S, "SCANNER_TIMEOUT_S", 0.2)
    started = time.monotonic()
    with pytest.raises(S.SecretsError) as info:
        S.scan(scanner, directory)
    elapsed = time.monotonic() - started
    assert info.value.code == "SECRET-SCANNER" and "did not finish" in info.value.detail
    assert elapsed < 2.0, f"the deadline fired only after {elapsed:.2f}s"


def test_a_hostile_scanner_version_line_is_neutralized(pkg, tmp_path):
    """OBS wave B (the "version() prints scanner stdout within the trusted
    perimeter" item; the OBS-SEC-W17-1 family): the scanner's version answer
    is cross-boundary data - a hostile scanner binary answers with escapes
    the perimeter record would carry raw. Mutation: identity instead of
    neutralize at the version() return reddens this."""
    S = secrets_module()
    hostile = [sys.executable, "-I", "-B", "-c", "import sys; sys.stdout.write(chr(27) + '[31mred' + chr(27) + '[0m' + chr(13) + chr(0) + 'evil')"]
    scanner = stub_rules(tmp_path / "rules-hostile.toml", ["true", "{dir}", "{report}"], version_argv=hostile)
    answer = S.version(scanner)
    assert answer == "red", f"the hostile answer rendered {answer!r}"


def test_the_secret_scanner_runs_with_a_path_only_environment(pkg, tmp_path):
    """TG-1 of the G6 contract-QA audit (CR-046 cause 4: nothing checks): the
    PATH-only environment of the scanner child is pinned, not just shipped.

    The wave-4 security defect was the scanner child inheriting the caller's
    environment and PATH — a shadowed gitleaks neuters the secret boundary —
    and the fix builds the environment from scratch: ``env={"PATH":
    "/usr/local/bin:/usr/bin:/bin"}`` at the ``subprocess.run`` of ``scan``
    AND at the one of ``version`` — both sites exec the scanner child with
    the same discipline. Unpinned, that could regress silently. The stub
    below answers the scan protocol (exit 0, scanned clean) and, through the
    side file its argv carries, records the environment the kernel handed it
    at ``exec``: the procfs snapshot, not ``os.environ`` — a Python child
    adds its own startup variables to that (the PEP 538 locale coercion sets
    ``LC_CTYPE``), and the snapshot alone says what the production code
    passed. The same probe runs through ``version`` (its stub prints a
    version line and dumps the procfs keys to a second side file). The pin
    reads the key names only, never a value (CR-056: an inherited dump may
    hold secrets). Mutation direction: drop the explicit ``env`` at either
    site and the child inherits the parent environment — this pin reddens.
    """
    S = secrets_module()
    dump = tmp_path / "child-env-keys.json"
    body = (
        "raw = open('/proc/self/environ', 'rb').read()\n"
        "keys = sorted(chunk.decode('utf-8', 'replace').split('=', 1)[0] for chunk in raw.split(b'\\0') if chunk)\n"
        "open(sys.argv[-1], 'w').write(json.dumps(keys))\n"
        "sys.exit(0)\n"
    )
    argv = [
        sys.executable,
        str(fake_scanner(tmp_path / "envkeys.py", body)),
        "{dir}",
        "{report}",
        str(dump),
    ]
    directory = tmp_path / "runs" / "w1"
    seeded(directory)
    scanner = stub_rules(tmp_path / "rules-env.toml", argv)
    assert S.scan(scanner, directory) == [], "the stub still answers the scan protocol: scanned, nothing found"
    keys = json.loads(dump.read_text(encoding="utf-8"))
    assert "PATH" in keys, "the scanner child is exec'd with a PATH"
    assert not {"HOME", "USER", "SHELL", "LOGNAME"} & set(keys), "no home-like key of the caller's environment reaches the scanner child"
    assert keys == ["PATH"], f"the child environment is env={{'PATH': ...}} exactly — the exec handed the keys {keys}"
    assert dump.read_text(encoding="utf-8").count("=") == 0, "the dump holds key names only, never a value (CR-056)"
    # the version() site (R19b-4): the same discipline where the perimeter's
    # scanner version is asked — its child execs with the same PATH-only env
    version_dump = tmp_path / "version-env-keys.json"
    version_body = (
        "print('stub-scanner 1.0.0 (env probe)')\n"
        "raw = open('/proc/self/environ', 'rb').read()\n"
        "keys = sorted(chunk.decode('utf-8', 'replace').split('=', 1)[0] for chunk in raw.split(b'\\0') if chunk)\n"
        "open(sys.argv[-1], 'w').write(json.dumps(keys))\n"
        "sys.exit(0)\n"
    )
    version_stub = str(fake_scanner(tmp_path / "version-envkeys.py", version_body))
    version_scanner = stub_rules(
        tmp_path / "rules-version-env.toml",
        # the scan argv satisfies the loader's {dir}/{report} shape — this
        # leg only asks version(), whose argv is passed literally
        [sys.executable, version_stub, "{dir}", "{report}", str(version_dump)],
        version_argv=[sys.executable, version_stub, str(version_dump)],
    )
    assert S.version(version_scanner) == "stub-scanner 1.0.0 (env probe)", "the stub answers the version protocol"
    version_keys = json.loads(version_dump.read_text(encoding="utf-8"))
    assert version_keys == ["PATH"], f"the version() child environment is env={{'PATH': ...}} exactly — the exec handed the keys {version_keys}"
    assert version_dump.read_text(encoding="utf-8").count("=") == 0, "the dump holds key names only, never a value (CR-056)"


def test_masked_copy_never_follows_a_symlink(pkg, tmp_path):
    S = secrets_module()
    directory = tmp_path / "runs" / "w1"
    seeded(directory)
    hits = [S.Hit("report.md", 3, "generic-api-key")]
    masked = tmp_path / "masked" / "report.md"
    masked.parent.mkdir()
    assert S.write_masked(directory / "report.md", masked, hits) is True
    assert CANARY not in masked.read_text(encoding="utf-8") and "generic-api-key, report.md:3" in masked.read_text(encoding="utf-8")
    secret_file = tmp_path / "outside.txt"
    secret_file.write_text(f"token = {CANARY}\n", encoding="utf-8")
    link = directory / "link.txt"
    link.symlink_to(secret_file)
    assert S.write_masked(link, masked.parent / "link.txt", hits) is False, "a symlink is never followed"
    assert S.write_masked(directory, masked.parent / "dir", hits) is False and not (masked.parent / "dir").exists()
    assert S.write_masked(tmp_path / "absent", masked.parent / "absent", hits) is False


def test_masked_copy_reads_the_file_it_checked_never_a_link_put_in_its_place(pkg, tmp_path):
    """The kind of the source is read from the open descriptor (design section 4.8).

    A check of the path followed by a read of the path leaves a leg with a
    shell the moment between the two: the scanner scanned the file that stood
    there, the copy would read the target of a link put in its place. A link
    to a REGULAR file is the case the old check let through in that moment;
    a FIFO must not wait for a writer, nor ever be read.
    """
    S = secrets_module()
    outside = tmp_path / "outside.txt"
    outside.write_text(f"token = {CANARY}\n", encoding="utf-8")
    link = tmp_path / "link-to-a-regular-file.txt"
    link.symlink_to(outside)
    masked = tmp_path / "masked" / "link-to-a-regular-file.txt"
    assert S.write_masked(link, masked, []) is False
    assert not masked.exists() and not masked.parent.exists(), "a refused copy creates no directory"
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo)
    assert S.write_masked(fifo, tmp_path / "masked" / "fifo", []) is False
    assert not (tmp_path / "masked" / "fifo").exists()


def test_the_boundary_carries_no_pattern_and_reads_no_value(pkg):
    import ast

    source = (pkg.tool / "gcw_cascade" / "secrets.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    imported |= {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    assert not imported & {"re", "regex"}, "no regular expression of its own"
    assert "re.compile" not in source and "re.match" not in source and "re.search" not in source
    for field in ("Match", "Secret", "Entropy", "Fingerprint"):
        assert f'"{field}"' not in source and f'[{field!r}]' not in source, "a value field is never read"
    S = secrets_module()
    # the ledger has no field for a value: a hit enters it as coordinates and a rule
    state = new_ledger(pkg)
    ev = Ev(pkg.ledger)
    hit = S.Hit("runs/w1/report.md", 3, "generic-api-key")
    with state.ledger.transaction("instrument") as tx:
        tx.append("secret_hit", {"source": ev.i("close"), "run": ev.i("w1"), "file": ev.i(hit.file), "line": ev.i(hit.line), "rule": ev.i(hit.rule)})
    raw = (state.state / "ledger.json").read_text(encoding="utf-8")
    assert "generic-api-key" in raw and "runs/w1/report.md" in raw
    with pytest.raises(pkg.ledger.LedgerError) as info:
        with state.ledger.transaction("instrument") as tx:
            tx.append("secret_hit", {"source": ev.i("close"), "run": ev.i("w1"), "file": ev.i(hit.file), "line": ev.i(hit.line), "rule": ev.i(hit.rule), "value": ev.i(CANARY)})
    assert info.value.code == "SCHEMA" and "no field 'value'" in info.value.detail


def test_canary_is_flagged_by_the_declared_scanner_and_leaves_no_value(pkg, tmp_path):
    """The mandatory canary test (design section 4.8): a seeded key, the positive
    control that the declared scanner flags it, then the coordinates and the
    masked copy — and no value anywhere. The refusals of `close` and `export`
    are the commands of lane A2; this is the boundary they stand on.
    """
    S = secrets_module()
    scanner = pkg.rules.load_rules(install_rules(tmp_path, tmp_path / "state")).secrets
    control = tmp_path / "control"
    seeded(control)
    assert [hit.rule for hit in S.scan(scanner, control)] == ["cascade-canary"], "positive control: the scanner flags the canary — no control, no test"
    state = tmp_path / "review-state"
    runs = state / "runs" / "w1"
    report = seeded(runs)
    (runs / "findings.md").write_text(f"## F-1\n\nThe client embeds {CANARY}.\n", encoding="utf-8")
    (runs / "coverage.tsv").write_text("zone\tread\napp\t2\n", encoding="utf-8")
    hits = S.scan(scanner, runs)
    assert hits == [S.Hit("findings.md", 3, "cascade-canary", 3), S.Hit("report.md", 3, "cascade-canary", 3)], "every file of the raw zone"
    masked = state / "masked" / "w1"
    for name in ("report.md", "findings.md", "coverage.tsv"):
        assert S.write_masked(runs / name, masked / name, [hit for hit in hits if hit.file == name]) is True
    ledger = new_ledger(pkg, where="canary").ledger
    ev = Ev(pkg.ledger)
    with ledger.transaction("instrument") as tx:
        for hit in hits:
            tx.append("secret_hit", {"source": ev.i("close"), "run": ev.i("w1"), "file": ev.i(f"runs/w1/{hit.file}"), "line": ev.i(hit.line), "rule": ev.i(hit.rule)})
    export = tmp_path / "exports" / "E-1"
    export.mkdir(parents=True)
    for name in ("report.md", "findings.md", "coverage.tsv"):
        shutil.copy2(masked / name, export / name)
    shutil.copy2(ledger.path, export / "ledger.json")
    clean_roots = (masked, ledger.state, export, pkg.root / "canary")
    leftovers = [
        str(path)
        for root in clean_roots
        for path in root.rglob("*")
        if path.is_file() and not path.is_symlink() and CANARY.encode("utf-8") in path.read_bytes()
    ]
    assert leftovers == [], "no value anywhere under the clean zones"
    assert CANARY in report.read_text(encoding="utf-8"), "the raw zone keeps its bytes: only the copy is masked"


def test_positive_control_with_the_real_gitleaks(pkg, tmp_path):
    """With the real binary on the machine: it flags a synthetic key shaped like
    one. Without it the control is skipped, and says so — never silent."""
    import shutil as _shutil

    S = secrets_module()
    binary = _shutil.which("gitleaks")
    if binary is None:
        pytest.skip("gitleaks is not installed on this machine: the positive control with the real binary is skipped (the stub scanner covers the contract) (W8-T5, G5 wave 8 test leg)")
    # not a credential: sixteen characters in the shape of an access key id, issued by nobody
    shaped = "AK" + "IA" + "Zq2Xw3Vc4R5b6N"
    directory = tmp_path / "control"
    directory.mkdir()
    (directory / "settings.ini").write_text("[aws]\naccess_key_id = " + shaped + "\nregion = eu-north-1\n", encoding="utf-8")
    config = ROOT / ".ci" / "gitleaks.toml"
    argv = [binary, "dir"]
    if config.is_file():
        argv += ["--config", "{config}"]
    argv += ["--redact", "--report-format", "json", "--report-path", "{report}", "--no-banner", "{dir}"]
    scanner = stub_rules(tmp_path / "gitleaks.toml", argv, version_argv=[binary, "version"], config=str(config) if config.is_file() else None)
    assert S.version(scanner), "the version of the real binary"
    hits = S.scan(scanner, directory)
    assert [(hit.file, hit.line) for hit in hits] == [("settings.ini", 2)]
    assert all(hit.rule and shaped not in repr(hit) for hit in hits)
    masked = S.mask_bytes((directory / "settings.ini").read_bytes(), hits)
    assert shaped.encode("utf-8") not in masked


# --- zones ---


def zones_module():
    return importlib.import_module("gcw_cascade.zones")


MINI_PROTOTYPE = """# A zone is FULLY READ only when every file listed under it was read in full.
# Production and test files of a package are separate zones.

## Go packages
ZONE  app — production  (2 files, 19 lines)
  app/a.go  12
  app/z.go  7
ZONE  app — tests  (1 files, 16 lines)
  app/x_test.go  16
ZONE  app/b — production  (1 files, 8 lines)
  app/b/y.go  8
ZONE  app/b — tests  (1 files, 9 lines)
  app/b/y_test.go  9
ZONE  lib — production  (1 files, 6 lines)
  lib/only.go  6
ZONE  lib — tests  (0 files, 0 lines)
ZONE  (root) — production  (1 files, 4 lines)
  main.go  4
ZONE  (root) — tests  (0 files, 0 lines)

## Documents and infrastructure (non-Go)
ZONE  documentation — docs/**  (1 files, 9 lines)
  docs/spec.md  9
ZONE  root documents — README.md  (1 files, 5 lines)
  README.md  5
"""
MINI_ZONES = ["app", "app (test)", "app/b", "app/b (test)", "lib", "lib (test)", "(root)", "(root) (test)", "docs", "root"]
#: The tree in path order: the files of app are split by those of the nested package app/b.
PATH_ORDER = [
    "README.md",
    "app/a.go",
    "app/b/y.go",
    "app/b/y_test.go",
    "app/x_test.go",
    "app/z.go",
    "docs/spec.md",
    "lib/only.go",
    "main.go",
]


def mini_with_rules(pkg, tmp_path: Path, text: str | None = None, *, unclassified: bool = False) -> SimpleNamespace:
    """The mini repository with the mini rules installed into a state directory."""
    repo = make_repo(tmp_path, unclassified=unclassified)
    path = install_rules(tmp_path, tmp_path / "state", text)
    return SimpleNamespace(
        repo=repo,
        pin=git(repo, "rev-parse", "HEAD").stdout.strip(),
        rules=pkg.rules.load_rules(path),
        rules_path=path,
    )


def test_zones_group_over_the_whole_list_and_count_lines_at_the_pin(pkg, tmp_path):
    zones = zones_module()
    mini = mini_with_rules(pkg, tmp_path)
    table = zones.read_table(mini.rules, mini.repo, mini.pin)
    assert list(table.zones) == MINI_ZONES
    # The files of app are separated in path order by those of the nested
    # package app/b: a zone grouped over adjacent lines would split app in two.
    assert [entry.path for entry in pkg.gitutil.ls_tree(mini.repo, mini.pin)] == PATH_ORDER
    app = table.zones["app"]
    assert app.files == ("app/a.go", "app/z.go") and app.lines == 19 and app.kind == "production"
    assert app.title == "app — production" and app.test_of is None and not app.web_facing
    tests = table.zones["app (test)"]
    assert tests.files == ("app/x_test.go",) and tests.lines == 16 and tests.test_of == "app"
    assert zones.test_zone("app") == "app (test)" and zones.package_of("app (test)") == "app"
    assert zones.is_test_zone("app (test)") and not zones.is_test_zone("app")
    empty = table.zones["lib (test)"]
    assert empty.empty and empty.files == () and empty.lines == 0 and empty.hash == pkg.ledger.EMPTY_ZONE_HASH
    assert table.zones["lib"].files == ("lib/only.go",), "a package without tests keeps its production zone"
    docs = table.zones["docs"]
    assert docs.kind == "one" and docs.title == "documentation — docs/**" and docs.files == ("docs/spec.md",)
    assert table.zones["root"].files == ("README.md",)
    assert table.files == 9 and table.lines == fixture_lines(*PATH_ORDER) == 76
    assert table.excluded == {} and table.hashes() == {name: zone.hash for name, zone in table.zones.items()}
    assert table.of_kind("one") == (docs, table.zones["root"]) and len(table.of_kind("production", "test")) == 8
    entries = [entry for entry in pkg.gitutil.ls_tree(mini.repo, mini.pin) if entry.path in app.files]
    assert app.hash == pkg.gitutil.records_hash(entries)
    assert zones.build_zones(mini.rules, mini.repo, mini.pin) == table.zones, "the signature lane A2 calls"


def test_a_gitlink_never_enters_the_zone_table_or_the_projection(pkg, tmp_path):
    """A vendored submodule (gitlink, mode 160000) is not file content:
    the table and the projection agree on its absence, and a run over a
    repo that carries one is not wedged by a phantom drift (Q-1)."""
    zones = zones_module()
    repo = make_repo(tmp_path)
    git(repo, "update-index", "--add", "--cacheinfo",
        "160000,0123456789012345678901234567890123456789,app/vendor")
    git(repo, "commit", "-q", "-m", "vendor a submodule")
    pin = git(repo, "rev-parse", "HEAD").stdout.strip()
    rules_path = install_rules(tmp_path, tmp_path / "state")
    rules = pkg.rules.load_rules(rules_path)
    brief = importlib.import_module("gcw_cascade.brief")
    table = zones.read_table(rules, repo, pin)
    projection = brief.zone_files(rules, repo, pin)
    assert "app/vendor" not in table.lines_of, "the gitlink is not a file of the table"
    for name, zone in table.zones.items():
        assert projection.get(name, ()) == zone.files, name
    place = brief.classify(rules)
    assert place("app/a.go") == "app"


def test_the_ledger_refuses_a_fresh_duplicate_run_opened_and_export_id(pkg, tmp_path):
    """The identified-kind guard covers runs and exports (design F-3): two
    commands that read the same state must not both record the same id.
    A resume is exempt — it legitimately re-opens its own run."""
    L = pkg.ledger
    used = tmp_path / "state"
    used.mkdir()
    ledger = L.open_ledger(used, tool=None, create=True, command="test")
    ev = Ev(L)
    tool = L.tool_identity(pkg.tool / "gcw_cascade.py")
    ledger.create(tool, ev.init(tool, zones={}))
    with ledger.transaction("tech-lead") as tx:
        tx.append("run_opened", ev.run_opened("w1-r-security-all", ("z",)))
    with pytest.raises(L.LedgerError) as fresh:
        with ledger.transaction("tech-lead") as tx:
            tx.append("run_opened", ev.run_opened("w1-r-security-all", ("z",)))
    assert "already in the ledger" in fresh.value.detail
    resumed = dict(ev.run_opened("w1-r-security-all", ("z",)))
    resumed["resumes"] = ev.i("w1-r-security-all")
    with ledger.transaction("tech-lead") as tx:
        tx.append("run_opened", resumed)
    with ledger.transaction("tech-lead") as tx:
        tx.append("exported", {"id": ev.i("E-1"), "dest": ev.i("/out/E-1"), "files": ev.i({}), "secrets": ev.i("clean")})
    with pytest.raises(L.LedgerError) as dup:
        with ledger.transaction("tech-lead") as tx:
            tx.append("exported", {"id": ev.i("E-1"), "dest": ev.i("/out/E-1"), "files": ev.i({}), "secrets": ev.i("clean")})
    assert "already in the ledger" in dup.value.detail
    kinds = [event["kind"] for event in json.loads((used / "ledger.json").read_text(encoding="utf-8"))["events"]]
    assert kinds.count("run_opened") == 2 and kinds.count("exported") == 1


def test_init_refuses_a_scanner_config_inside_the_reviewed_tree(pkg, tmp_path):
    """The scanner config is trusted input (SEC S-2): a config inside the
    reviewed tree is attacker-authorable — init refuses STATE-IN-TREE,
    the same containment rule the state directory carries."""
    repo = make_repo(tmp_path)
    inside = repo / "app" / "allowlist.json"
    inside.write_text('{"rules": []}', encoding="utf-8")
    text = rules_text().replace("@STUB_RULES@", str(inside))
    state = tmp_path / "state"
    installed = install_rules(tmp_path, state, text)
    done = init_cli(pkg, repo, state, "--rules", installed)
    assert done.rc == 1 and "STATE-IN-TREE" in done.lines[0], done.out
    assert not (state / "ledger.json").exists()


def test_atomic_write_dir_fsyncs_on_success_and_raises_the_real_error(pkg, tmp_path, monkeypatch):
    """DESIGN F-1 / S5-1: the fused `raise    _fsync_dir(...)` line made the
    success path never dir-fsync and the failure path raise a None
    TypeError over the real OSError. Split: success dir-fsyncs; a forced
    OSError propagates as itself."""
    L = pkg.ledger
    target = tmp_path / "atomic-target.json"
    calls = []
    monkeypatch.setattr(L, "_fsync_dir", lambda path: calls.append(str(path)))
    L.atomic_write(target, b"payload\n")
    assert target.read_bytes() == b"payload\n"
    assert calls == [str(target.parent)], "_fsync_dir runs ONCE on the success path, on the file's directory"

    planted = tmp_path / "dir-is-a-file"
    planted.write_bytes(b"not a directory\n")
    victim = planted / "child.json"
    with pytest.raises(OSError) as info:
        L.atomic_write(victim, b"payload\n")
    assert not isinstance(info.value, TypeError), "the REAL OSError propagates"
    assert "child.json" in str(info.value) or info.value.errno == 20

    # H-2: a failure INSIDE the write (the file fsync itself raises) leaves
    # the payload unreplaced and never reaches the directory fsync.
    calls.clear()
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"the standing bytes\n")
    import os as _os

    def refuse_fsync(fd):
        raise OSError("no fsync under the test")

    monkeypatch.setattr(_os, "fsync", refuse_fsync)
    with pytest.raises(OSError, match="no fsync under the test"):
        L.atomic_write(victim, b"the new bytes\n")
    assert calls == [], "the failure path never reaches the directory fsync"
    assert victim.read_bytes() == b"the standing bytes\n", "the victim keeps its bytes"
    assert not list(tmp_path.glob("*.tmp")), "the tmp of the failed write is cleaned"


def test_atomic_write_planted_symlink_at_tmp_retries(pkg, tmp_path, monkeypatch):
    """S5-2: a symlink planted at the pid-derived tmp path is never
    truncated through — the EEXIST/ELOOP branches retry with a fresh
    suffix and the victim keeps its bytes."""
    L = pkg.ledger
    import os as _os

    target = tmp_path / "ledger.json"
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"precious\n")
    tmp_name = f"{target.name}.{_os.getpid()}.tmp"
    target.with_name(tmp_name).symlink_to(victim)
    monkeypatch.setattr(L.time, "monotonic_ns", lambda: 12345)
    L.atomic_write(target, b"the new bytes\n")
    assert victim.read_bytes() == b"precious\n", "the symlink target was never touched"
    assert target.read_bytes() == b"the new bytes\n"


def test_a_fix_refuses_when_the_pin_moved_under_the_lock(pkg, tmp_path):
    """DESIGN F-1: the history check ran against a pin that has since
    moved — the closure refuses PIN-MOVED instead of recording `fixed`
    against a history the ledger no longer reviews."""
    review = with_findings(pkg, tmp_path)
    (review.repo / "app" / "a.go").write_text("package app\n\nfunc Add(a, b int) int { return a + b }\n", encoding="utf-8")
    fix = commit_all(review.repo, "the fix of F-1")
    assert moved(pkg, review).rc == 0  # the pin now reviews the fix
    stale_ctx = review.ledger.read()  # pin P1: the fix is in history, F-1 open
    # a REAL diff --to lands between the session's read and the handler:
    # the ledger's pin moves while the closure is being prepared (the
    # wave-3 design probe's exact reproduction)
    (review.repo / "docs" / "spec.md").write_text("spec: amended\n", encoding="utf-8")
    git(review.repo, "add", "-A")
    later = commit_all(review.repo, "an unrelated later commit")
    assert moved(pkg, review, "--to", later).rc == 0
    assert review.ledger.read().pin != stale_ctx.pin, "the diff moved the pin"
    session = pkg.cli.Session(
        repo=review.repo, state=review.state, ledger=review.ledger, ctx=stale_ctx,
        rules=review.rules, tool=review.tool, toplevel=review.repo,
        json=False, state_explicit=True,
    )
    ns = SimpleNamespace(fix="F-1", commit=fix, evidence="red at the pin, green after",
                         refute=None, accept=None, authority=None, dispute=None,
                         settle=None, outcome=None, reference=None, reason=None,
                         list_decisions=False)
    with pytest.raises(pkg.gcw.Refused) as info:
        importlib.import_module("gcw_cascade.decisions").decisions(session, ns)
    assert info.value.code == "PIN-MOVED"
    kinds = [event["kind"] for event in read_document(review.state)["events"]]
    assert "decision_recorded" not in kinds, "nothing is written on a moved pin"


def test_a_partial_board_wave_is_dirt(pkg, tmp_path):
    """DOCS F-4 (ratified semantics): a wave whose credited looks cover
    only part of the board is dirt — one (leg, pass) cell across every
    zone is progress, never a clean wave."""
    review = reviewed(pkg, tmp_path, cover=False)
    L = pkg.ledger
    ev = review.ev
    zones = [name for name, zone in review.zones.items() if zone.files]
    with review.ledger.transaction("tech-lead") as tx:
        run = "w1-r-security-all"
        tx.append("run_opened", {**ev.run_opened(run, tuple(zones)), "commit": pin_pair(review)})
        for name in zones:
            total = len(review.zones[name].files)
            tx.append("look_credited", {
                **ev.look(run, name, "security", "R", files_hash=review.zones[name].hash),
                "commit": pin_pair(review),
                "files_total": ev.i(total),
                "files_read": ev.r(total),
            })
        tx.append("run_closed", ev.run_closed(run, tuple(zones)))
    result = evaluated(pkg, review)
    assert len(result.waves) == 1 and result.waves[0]["runs"] == 1
    assert result.waves[0]["clean"] is False, "a partial-board wave is dirt"
    assert result.clean_wave_streak == 0


def test_a_reopened_zone_drops_the_wave_to_dirt(pkg, tmp_path):
    """QA F-1 RED TEST (fix-integrity: the wave-4 claim never landed):
    full coverage, then reopen one zone — its looks are voided, the
    wave's covered cells drop below the board, clean goes False and the
    streak goes to 0."""
    review = reviewed(pkg, tmp_path)
    result = evaluated(pkg, review)
    assert result.waves[0]["clean"] is True, "full coverage is clean before the reopen"
    zone_name = "app"
    with review.ledger.transaction("tech-lead") as tx:
        tx.append("zone_reopened", {
            "zone": review.ev.i(zone_name),
            "reason": review.ev.r("the fix did not hold"),
        })
    result = evaluated(pkg, review)
    assert result.waves[0]["clean"] is False, "the reopened zone's cells are uncovered"
    assert result.clean_wave_streak == 0


def test_a_credited_run_with_no_looks_is_not_a_clean_wave(pkg, tmp_path):
    """QUALITY F-2: a credited RUN with an empty looks list contributes
    nothing — the wave needs credited LOOKS covering the board, not
    merely a credited run in the wave."""
    review = reviewed(pkg, tmp_path, cover=False)
    with review.ledger.transaction("tech-lead") as tx:
        run = "w1-r-security-all"
        tx.append("run_opened", {**review.ev.run_opened(run, ("app",)), "commit": pin_pair(review)})
        tx.append("run_closed", {
            "run": review.ev.i(run),
            "result": review.ev.i("credited"),
            "attestations": review.ev.i(2),
            "rows": review.ev.i({"accepted": 0, "rejected": 8}),
            "looks": review.ev.i([]),
            "findings": review.ev.i([]),
            "tree": review.ev.i("clean"),
            "probes_harvested": review.ev.i({}),
            "secrets": review.ev.i("clean"),
            "shared_git": review.ev.i("clean"),
            "warnings": review.ev.i([]),
        })
    result = evaluated(pkg, review)
    assert result.waves[0]["runs"] == 1
    assert result.waves[0]["clean"] is False, "a zero-look credited run is not a clean wave"
    assert result.clean_wave_streak == 0


def test_a_wave_of_aborted_runs_is_dirt(pkg, tmp_path):
    """D-2: a wave whose runs are all aborted counts nothing — "nothing
    open and nothing found" is also exactly what a wave looks like when
    every run of it was abandoned before it read anything. The floor is
    met by credited looks, not by abandoned ones."""
    review = reviewed(pkg, tmp_path, cover=False)
    L = pkg.ledger
    ev = review.ev
    with review.ledger.transaction("tech-lead") as tx:
        tx.append("run_opened", {**ev.run_opened("w1-r-security-all", ("app",)), "commit": pin_pair(review)})
        tx.append(
            "run_closed",
            {
                "run": ev.i("w1-r-security-all"),
                "result": ev.i("aborted"),
                "attestations": ev.i(2),
                "rows": ev.i({}),
                "looks": ev.i([]),
                "findings": ev.i([]),
                "tree": ev.i("aborted"),
                "probes_harvested": ev.i({}),
                "secrets": ev.i("clean"),
                "shared_git": ev.i("not-checked"),
                "warnings": ev.i([]),
            },
        )
    result = evaluated(pkg, review)
    assert len(result.waves) == 1 and result.waves[0]["runs"] == 1
    assert result.waves[0]["clean"] is False, "an aborted-only wave is dirt"
    assert result.clean_wave_streak == 0


def test_the_brief_projection_names_zones_exactly_like_the_table(pkg, tmp_path):
    """P1 (wave-1 aggregate, three legs): the classifier that binds findings
    and projections to zones must return the SAME zone naming as the zone
    table for every file of the fixture — a root-level file is the
    ``(root)`` zone, a root-level test-glob match ``(root) (test)``. Any
    other name mislabels findings as outside-pack and breaks the run."""
    zones = zones_module()
    brief = importlib.import_module("gcw_cascade.brief")
    mini = mini_with_rules(pkg, tmp_path)
    table = zones.read_table(mini.rules, mini.repo, mini.pin)
    place = brief.classify(mini.rules)
    owner: dict[str, str | None] = {}
    for name, zone in table.zones.items():
        for path in zone.files:
            owner[path] = name
    for paths in table.excluded.values():
        for path in paths:
            owner[path] = None
    assert "main.go" in owner, "the fixture must carry a root-level classified file"
    assert place("main.go") == "(root)"
    for path, expected in sorted(owner.items()):
        assert place(path) == expected, f"{path}: classify says {place(path)!r}, the table says {expected!r}"


def test_zones_refuse_an_unclassified_file_by_name_and_count_exclusions(pkg, tmp_path):
    zones = zones_module()
    excluded = rules_text().replace(
        '[[class]]\nname = "root"',
        '[[class]]\nname = "skipped"\ninclude = ["stray/**"]\ngroup = "excluded"\n\n[[class]]\nname = "root"',
    )
    mini = mini_with_rules(pkg, tmp_path, excluded, unclassified=True)
    table = zones.read_table(mini.rules, mini.repo, mini.pin)
    assert table.excluded == {"skipped": ("stray/unknown.dat",)} and "stray/unknown.dat" not in table.lines_of
    assert list(table.zones) == MINI_ZONES and table.files == 9
    strict = mini_with_rules(pkg, tmp_path / "strict")
    with pytest.raises(zones.ZonesError) as info:
        zones.read_table(strict.rules, mini.repo, mini.pin)
    assert info.value.code == "UNCLASSIFIED" and "stray/unknown.dat" in info.value.detail


def test_zones_refuse_two_classes_that_give_one_zone_name(pkg, tmp_path):
    zones = zones_module()
    # a directory class over docs/ would give the zone "docs" — the name the class docs already has
    dup = rules_text().replace(
        '[[class]]\nname = "docs"',
        '[[class]]\nname = "docdirs"\ninclude = ["docs/**"]\ngroup = "directory"\n\n[[class]]\nname = "docs"',
    )
    mini = mini_with_rules(pkg, tmp_path, dup)
    with pytest.raises(zones.ZonesError) as info:
        zones.read_table(mini.rules, mini.repo, mini.pin)
    assert info.value.code == "ZONE-NAME-DUP" and "docdirs" in info.value.detail and "class docs" in info.value.detail


def test_zones_print_three_formats_of_one_table_and_need_no_ledger(pkg, tmp_path):
    mini = mini_with_rules(pkg, tmp_path)
    state = tmp_path / "no-ledger"
    common = ("--repo", mini.repo, "--state", state, "zones", "--pin", mini.pin, "--rules", mini.rules_path)
    prototype = run_tool(pkg.tool, *common, "--format", "prototype")
    assert prototype.rc == 0 and prototype.err == ""
    assert prototype.body + "\n" == MINI_PROTOTYPE
    assert prototype.state == f"state {state}" and not state.exists(), "zones creates no state directory"
    text = run_tool(pkg.tool, *common)
    assert text.rc == 0 and text.lines[:2] == [f"pin {mini.pin}", "zones 10 (8 code, 2 documents; 2 empty)   files 9   lines 76"]
    assert text.lines[2:4] == ["ZONE  app  (2 files, 19 lines)", "  app/a.go  12"]
    assert "ZONE  lib (test)  (empty)" in text.lines and "ZONE  docs — documentation — docs/**  (1 file, 9 lines)" in text.lines
    document = run_tool(pkg.tool, *common, "--format", "json").document()
    assert document["pin"] == mini.pin and document["files"] == 9 and document["lines"] == 76
    assert [zone["name"] for zone in document["zones"]] == MINI_ZONES and document["excluded"] == {}
    app = document["zones"][0]
    assert app["files"] == ["app/a.go", "app/z.go"] and app["hash"].startswith("sha256:") and app["test_of"] is None
    assert document["zones"][1]["test_of"] == "app" and document["zones"][5]["files"] == []
    # the flag --json is the document whatever the format; text is the default format
    assert run_tool(pkg.tool, "--json", *common).document() == document
    for bad in (run_tool(pkg.tool, *common, "--pin", "no-such-commit"),):
        assert bad.rc == 1 and "BAD-REVISION" in bad.out
    lost = run_tool(pkg.tool, "--repo", mini.repo, "--state", state, "zones", "--pin", mini.pin, "--rules", write_rules(tmp_path, MINIMAL_RULES.replace('zones = ["app"]', 'zones = ["app", "app (test)", "app/b", "app/b (test)", "lib", "lib (test)", "docs"]')))
    assert lost.rc == 1 and "UNCLASSIFIED" in lost.out and "README.md" in lost.out and lost.state == f"state {state}"


def test_zones_with_state_given_touches_the_object_database_only(pkg, tmp_path):
    """The property that makes `zones` safe on a checkout nobody may touch: with
    --state given it runs no git command but cat-file --batch and ls-tree."""
    mini = mini_with_rules(pkg, tmp_path)
    done = run_logged(
        pkg.tool,
        tmp_path / "log",
        "--repo",
        mini.repo,
        "--state",
        tmp_path / "nowhere",
        "zones",
        "--pin",
        mini.pin[:7],
        "--rules",
        mini.rules_path,
    )
    assert done.rc == 0, done.out + done.err
    assert done.subcommands == ["cat-file", "ls-tree", "cat-file"]
    # the fixed prefix now carries the three config neutralizers (SEC S-1):
    # --no-optional-locks, then -c/-c/-c pairs, then -C <dir>
    assert all(
        words[:2] == ["--no-optional-locks", "-c"]
        and words[7:9] == ["-C", str(mini.repo)]
        for words in done.argv
    ), done.argv
    ls_tree_argv = next(words for words in done.argv if "ls-tree" in words)
    assert ls_tree_argv[-1] == mini.pin, "the pin reaches ls-tree as a full commit id"
    assert not (tmp_path / "nowhere").exists()


def reference_tree(path: Path) -> tuple[Path, dict[str, int]]:
    """A repository whose files have the paths and the line counts of zones.expected."""
    counts = {}
    for line in (REFERENCE_FIXTURE / "zones.expected").read_text(encoding="utf-8").splitlines():
        if line.startswith("  "):
            name, _, number = line[2:].rpartition("  ")
            counts[name] = int(number)
    repo = path / "repo"
    for name, number in counts.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_bytes(b"x\n" * number)
    git(repo, "init", "-q", "-b", "main")
    commit_all(repo, "the reference tree: synthetic paths and line counts only")
    return repo, counts


def test_reference_prototype_is_reproduced_hermetically(pkg, tmp_path):
    """The synthetic reference table — files, zones, lines — reproduced from
    paths and line counts alone; names and numbers carry no identity."""
    zones = zones_module()
    repo, counts = reference_tree(tmp_path)
    assert len(counts) == 102 and sum(counts.values()) == 31536
    rules = pkg.rules.load_rules(REFERENCE_FIXTURE / "rules.toml")
    pin = git(repo, "rev-parse", "HEAD").stdout.strip()
    table = zones.read_table(rules, repo, pin)
    assert len(table.zones) == 64 and sum(not zone.empty for zone in table.zones.values()) == 56
    assert len(table.of_kind("production", "test")) == 56 and len(table.of_kind("one")) == 8
    # seven empty code zones: four test zones without a test file and three
    # production zones of packages that hold tests only
    assert sorted(name for name, zone in table.zones.items() if zone.empty and zone.kind == "test") == [
        "gen/src (test)",
        "internal/mod3 (test)",
        "internal/mod4 (test)",
        "internal/mod5 (test)",
    ]
    assert sorted(name for name, zone in table.zones.items() if zone.empty and zone.kind == "production") == [
        "internal/mod0",
        "internal/mod1",
        "internal/mod2",
    ]
    assert sum(zone.empty for zone in table.zones.values()) == 8, "and the one zone docs, empty"
    assert table.zones["internal/mod0"].files == () and table.zones["internal/mod0 (test)"].files != ()
    assert table.zones["gen/src"].kind == "production" and table.zones["internal/mod3 (test)"].test_of == "internal/mod3"
    assert table.files == 102 and table.lines == 31536 and table.excluded == {}
    assert "\n".join(zones.prototype_lines(table, rules)) + "\n" == (REFERENCE_FIXTURE / "zones.expected").read_text(encoding="utf-8")
    # every non-empty zone in exactly one pack, and no pack names a zone that is not there
    packs = [(pack.name, zone) for pack in rules.packs for zone in pack.zones]
    assert sorted(zone for pack in rules.packs for zone in pack.zones if not table.zones[zone].empty) == sorted(
        name for name, zone in table.zones.items() if not zone.empty
    )
    assert all(zone in table.zones for _, zone in packs)
    assert [name for name, zone in packs if zone == "svc00"] == ["core"]
    done = run_tool(pkg.tool, "--repo", repo, "--state", tmp_path / "state", "zones", "--pin", pin, "--rules", REFERENCE_FIXTURE / "rules.toml", "--format", "prototype")
    assert done.rc == 0, done.out + done.err
    assert done.body + "\n" == (REFERENCE_FIXTURE / "zones.expected").read_text(encoding="utf-8")


# --- the verdict: the seven conditions and the truth table of section 4.4 ---


STUB_ANALYZER = '[[analyzer]]\nname = "stub"\nargv = ["true"]\nversion_argv = ["true", "--version"]\nreport = "json"\n'
NO_ANALYZER = '[analyzers]\nnone_declared_reason = "synthetic fixture: no static analyzer is declared"\n'


def reviewed(pkg, tmp_path: Path, text: str | None = None, *, skip=(), analyzers=(), wave: int = 1, waves: int = 1, cover: bool = True, extra_zones=None, init_non_empty_extra=()) -> SimpleNamespace:
    """The mini repository with a ledger at its pin and every cell covered by three runs.

    ``skip`` names the looks to leave out: ``(zone, leg, pass kind, run)``.
    ``waves`` credits that many consecutive clean waves (the convergence floor
    reads two).
    ``extra_zones`` are added to the table recorded at init (a zone that is
    not at the pin); ``init_non_empty_extra`` names zones the init records as
    non-empty although they hold no file. The commands that open and close a run belong to lane
    A2; the events are written here through the ledger API, as `close`
    writes them.
    """
    mini = mini_with_rules(pkg, tmp_path, text)
    L = pkg.ledger
    zones = zones_module().build_zones(mini.rules, mini.repo, mini.pin)
    tool = L.tool_identity(pkg.tool / "gcw_cascade.py")
    ledger = L.open_ledger(tmp_path / "state", tool=tool, create=True, command="test")
    ev = Ev(L)
    hashes = {**{name: zone.hash for name, zone in zones.items()}, **(extra_zones or {})}
    init = {
        **ev.init(tool, pin=mini.pin, zones=hashes, analyzers=analyzers),
        "rules_sha256": ev.i(mini.rules.sha256),
        "zones_non_empty_at_init": ev.i(sorted([*(name for name, digest in hashes.items() if digest != L.EMPTY_ZONE_HASH), *init_non_empty_extra])),
    }
    ledger.create(tool, init)
    names = [name for name, zone in zones.items() if zone.files]
    if cover:
        for current in range(wave, wave + waves):  # waves consecutive clean waves
            for kind in L.PASSES:
                for leg in L.LEGS:
                    for number in (1, 2, 3):
                        run = f"w{current}-{kind.lower()}-{leg}-{number}"
                        looked = [name for name in names if (name, leg, kind, number) not in skip]
                        with ledger.transaction("instrument") as tx:
                            tx.append("run_opened", {**ev.run_opened(run, tuple(names), wave=current, pass_=kind, leg=leg), "commit": ev.i(mini.pin)})
                            for name in looked:
                                total = len(zones[name].files)
                                tx.append("look_credited", {**ev.look(run, name, leg, kind, files_hash=hashes[name]), "commit": ev.i(mini.pin), "files_total": ev.i(total), "files_read": ev.r(total)})
                            tx.append("run_closed", ev.run_closed(run, looked))
    return SimpleNamespace(repo=mini.repo, pin=mini.pin, rules=mini.rules, ledger=ledger, state=ledger.state, zones=zones, names=names, ev=ev, tool=tool)


def ask(pkg, review: SimpleNamespace, *args: object) -> SimpleNamespace:
    return run_tool(pkg.tool, "--repo", review.repo, "--state", review.state, *args)


def verdict_module():
    return importlib.import_module("gcw_cascade.verdict")


def evaluated(pkg, review: SimpleNamespace):
    return verdict_module().evaluate(review.ledger.read(), review.repo)


def assert_no_verdict(done: SimpleNamespace, *reason_starts: str) -> list[str]:
    assert done.rc == 1, done.out + done.err
    assert done.lines[0] == "TRIAL — not a releasing verdict", done.out
    # QA-2: the verdict text carries the clean-wave readout — the streak
    # value itself is pinned by the dedicated tests. The early-exit paths
    # (CHAIN-BROKEN, TOOL-DIGEST-MISMATCH, NO-LEDGER) print a bare
    # NO VERDICT: there is no evaluated streak to report.
    assert done.lines[1] == "NO VERDICT" or (
        done.lines[1].startswith("NO VERDICT") and "clean waves" in done.lines[1]
    ), done.out
    for start in reason_starts:
        assert any(line.startswith(start) for line in done.lines[2:-1]), (start, done.out)
    assert done.lines[-1].startswith("state ")
    return done.lines[2:-1]


def pin_pair(review: SimpleNamespace) -> dict:
    return review.ev.i(review.pin)


def test_verdict_is_clean_only_when_all_seven_hold(pkg, tmp_path):
    """Row one of the truth table: 1 1 1 1 1 1 1 — and the convergence floor.

    The seven conditions hold after one clean wave; CLEAN still waits for the
    second (owner directive 2026-12-04): a cascade never ends after one clean
    wave. The verdict turns CLEAN when the streak reaches the floor of two.
    """
    review = reviewed(pkg, tmp_path)
    floor = "convergence floor unmet: 1 consecutive clean wave(s), floor is 2"
    result = evaluated(pkg, review)
    assert result.conditions == {f"C{n}": True for n in range(1, 8)} and result.failed == ()
    assert result.reasons == (floor,) and not result.clean
    assert result.clean_wave_streak == 1 and len(result.waves) == 1 and result.waves[0]["clean"] is True
    done = ask(pkg, review, "verdict")
    assert done.rc == 1 and done.err == "", done.out + done.err
    assert done.lines[:3] == [
        "TRIAL — not a releasing verdict",
        "NO VERDICT   clean waves 1/2",
        floor,
    ], done.out
    document = ask(pkg, review, "--json", "verdict").document()
    assert document["verdict"] == "NO VERDICT" and document["reasons"] == [floor]
    assert document["clean_wave_streak"] == 1
    assert document["waves"] == [{"wave": 1, "runs": 45, "open_runs": 0, "findings": 0, "credited": 45, "clean": True}]
    twice = reviewed(pkg, tmp_path / "twice", waves=2)
    result = evaluated(pkg, twice)
    assert result.clean and result.reasons == () and result.clean_wave_streak == 2
    assert [entry["wave"] for entry in result.waves] == [2, 1] and all(entry["clean"] for entry in result.waves)
    done = ask(pkg, twice, "verdict")
    assert done.rc == 0 and done.err == "", done.out + done.err
    assert done.lines[0] == "TRIAL — not a releasing verdict" and done.lines[1] == "CLEAN   clean waves 2/2"
    assert done.lines[2:5] == [f"looks {kind}   instrument 0 / reported 240" for kind in "RPV"], done.out
    assert done.lines[5] == "closures: none" and done.lines[-1] == f"state {twice.state}"
    document = ask(pkg, twice, "--json", "verdict").document()
    assert document["verdict"] == "CLEAN" and document["trial"] is True and document["reasons"] == []
    assert document["figures"] == {"R": {"instrument": 0, "reported": 240}, "P": {"instrument": 0, "reported": 240}, "V": {"instrument": 0, "reported": 240}}
    assert document["clean_wave_streak"] == 2 and [entry["wave"] for entry in document["waves"]] == [2, 1]
    assert document["closures"] == [] and list(document["conditions"]) == [f"C{n}" for n in range(1, 8)]
    assert ask(pkg, twice, "status").lines[-3] == "verdict now: CLEAN   clean waves 2/2"


def test_verdict_row_c1_head_moved_and_zone_table_differs(pkg, tmp_path):
    """Row two: 0 1 1 1 1 1 1 — the pin and the zone table."""
    review = reviewed(pkg, tmp_path)
    (review.repo / "docs" / "spec.md").write_text("edited after the pin\n", encoding="utf-8")
    head = commit_all(review.repo, "after the pin")
    result = evaluated(pkg, review)
    assert result.failed == ("C1",) and result.reasons == (f"C1 pin: HEAD {head} ≠ pin {review.pin}",)
    assert_no_verdict(ask(pkg, review, "verdict"), f"C1 pin: HEAD {head} ≠ pin {review.pin}")
    git(review.repo, "reset", "-q", "--hard", review.pin)  # a test repository of this test alone
    again = evaluated(pkg, review)
    assert again.failed == (), "HEAD is the pin again"
    assert again.reasons == ("convergence floor unmet: 1 consecutive clean wave(s), floor is 2",)
    # a recorded table that is not the table at the pin: a forger who
    # recomputes the chain still cannot pass C1
    forged = reviewed(pkg, tmp_path / "forged", cover=False)
    document = read_document(forged.state)
    document["events"][0]["data"]["zones"]["value"]["docs"] = d("not-the-hash-at-the-pin")
    document["events"][0]["data"]["zones"]["value"]["ghost"] = d("a zone that is not at the pin")
    del document["events"][0]["data"]["zones"]["value"]["root"]
    _resign(document)
    write_document(forged.state, document)
    result = evaluated(pkg, forged)
    reasons = [line for line in result.reasons if line.startswith("C1 zone table differs")]
    assert reasons == [
        "C1 zone table differs: docs ledger " + d("not-the-hash-at-the-pin")[7:19] + "… pin " + review.zones["docs"].hash[7:19] + "…",
        "C1 zone table differs: ghost is in the ledger and not at the pin",
        "C1 zone table differs: root is at the pin and not in the ledger",
    ], result.reasons
    assert result.failed == ("C1", "C2", "C7"), "C2: the zones at the pin lack their looks; C7: root left the table with no reason"
    assert_no_verdict(ask(pkg, forged, "verdict"), *reasons)
    # the rules file of the state directory no longer hashes to what the ledger records
    edited = (review.state / "rules.toml").read_text(encoding="utf-8") + "\n# a comment changes the bytes\n"
    (review.state / "rules.toml").write_text(edited, encoding="utf-8")
    result = evaluated(pkg, review)
    assert result.failed == ("C1",) and result.reasons[0].startswith("C1 zone table cannot be recomputed: RULES-CHANGED: ")
    assert_no_verdict(ask(pkg, review, "verdict"), "C1 zone table cannot be recomputed")


def test_verdict_row_c2_one_line_per_uncovered_cell(pkg, tmp_path):
    """Row three: 1 0 1 1 1 1 1 — three credited clean looks from distinct runs, in every cell."""
    review = reviewed(pkg, tmp_path, skip={("docs", "quality", "V", 3), ("app", "docs", "P", 2), ("app", "docs", "P", 3)})
    result = evaluated(pkg, review)
    assert result.failed == ("C2",)
    assert result.reasons == ("C2 uncovered: app docs P 1/3", "C2 uncovered: docs quality V 2/3"), result.reasons
    assert result.figures == {"R": (0, 120), "P": (0, 118), "V": (0, 119)}
    assert_no_verdict(ask(pkg, review, "verdict"), "C2 uncovered: app docs P 1/3", "C2 uncovered: docs quality V 2/3")
    # three looks from ONE run are one look; a look on another hash of the zone is none
    same = reviewed(pkg, tmp_path / "same", cover=False)
    with same.ledger.transaction("instrument") as tx:
        tx.append("run_opened", {**same.ev.run_opened("w1-r-security-1", tuple(same.names)), "commit": pin_pair(same)})
        for _ in range(3):
            tx.append("look_credited", {**same.ev.look("w1-r-security-1", "docs", "security", "R", files_hash=same.zones["docs"].hash), "commit": pin_pair(same)})
        tx.append("run_closed", same.ev.run_closed("w1-r-security-1", ["docs"]))
        tx.append("run_opened", {**same.ev.run_opened("w1-r-security-2", ("docs",)), "commit": pin_pair(same)})
        tx.append("look_credited", {**same.ev.look("w1-r-security-2", "docs", "security", "R", files_hash=d("the zone before a change")), "commit": pin_pair(same)})
        tx.append("run_closed", same.ev.run_closed("w1-r-security-2", ["docs"]))
    assert same.ledger.read().coverage("docs")[("security", "R")] == 1
    result = evaluated(pkg, same)
    assert "C2 uncovered: docs security R 1/3" in result.reasons
    assert sum(line.startswith("C2 uncovered: docs ") for line in result.reasons) == 15, "every cell of the zone, one line each"
    assert sum(line.startswith("C2 uncovered: ") for line in result.reasons) == 8 * 15, "every cell of every non-empty zone"
    assert not any("lib (test)" in line for line in result.reasons), "an empty zone is never uncovered"


def test_verdict_row_c2_all_green_except_the_code_leg(pkg, tmp_path):
    """The fifth leg (CR-052 as amended 2026-12-04): every look of the code leg
    missing and every other cell green — NO VERDICT names the code leg only,
    and a zone cannot close while any of its code cells is short."""
    zones = ("app", "app (test)", "app/b", "app/b (test)", "lib", "lib (test)", "docs", "root")
    skip = {(name, "code", kind, number) for name in zones for kind in "RPV" for number in (1, 2, 3)}
    review = reviewed(pkg, tmp_path, skip=skip)
    result = evaluated(pkg, review)
    assert result.failed == ("C2",)
    assert len(result.reasons) == 21, "the code cells of the seven non-empty zones, one line each"
    assert {tuple(line.rsplit(" ", 3)[1:]) for line in result.reasons} == {
        ("code", "R", "0/3"), ("code", "P", "0/3"), ("code", "V", "0/3"),
    }, result.reasons
    assert result.figures == {"R": (0, 99), "P": (0, 99), "V": (0, 99)}, "the other four legs stand"
    assert_no_verdict(ask(pkg, review, "verdict"), "C2 uncovered: app code R 0/3")


def test_verdict_row_c3_run_open(pkg, tmp_path):
    """Row four: 1 1 0 1 1 1 1."""
    review = reviewed(pkg, tmp_path)
    with review.ledger.transaction("instrument") as tx:
        tx.append("run_opened", {**review.ev.run_opened("w2-p-quality-A", ("app",), wave=2, pass_="P", leg="quality"), "commit": pin_pair(review)})
    result = evaluated(pkg, review)
    assert result.failed == ("C3",) and result.reasons == ("C3 run open: w2-p-quality-A",)
    assert_no_verdict(ask(pkg, review, "verdict"), "C3 run open: w2-p-quality-A")


def test_verdict_row_c4_finding_open(pkg, tmp_path):
    """Row five: 1 1 1 0 1 1 1 — a finding without a live closure."""
    review = reviewed(pkg, tmp_path)
    with review.ledger.transaction("instrument") as tx:
        tx.append("finding_opened", review.ev.finding("F-1", "w1-r-security-1", zone="app"))
    result = evaluated(pkg, review)
    assert result.failed == ("C4",)
    assert result.reasons == ("C4 finding open: F-1 — F-1: a blocked writer is never drained",)
    assert_no_verdict(ask(pkg, review, "verdict"), "C4 finding open: F-1 — F-1: a blocked writer is never drained")


def test_verdict_row_c5_dispute_open(pkg, tmp_path):
    """Row six: 1 1 1 1 0 1 1 — a closure that carries an unsettled dispute."""
    review = reviewed(pkg, tmp_path)
    with review.ledger.transaction("instrument") as tx:
        tx.append("finding_opened", review.ev.finding("F-1", "w1-r-security-1", zone="app"))
    with review.ledger.transaction("tech-lead") as tx:
        tx.append("decision_recorded", review.ev.decision("D-1", "F-1"))
        tx.append("decision_disputed", {"decision": review.ev.i("D-1"), "by": review.ev.r("security leg"), "reason": review.ev.r("the quote is out of context")})
    result = evaluated(pkg, review)
    assert result.failed == ("C5",) and result.reasons == ("C5 dispute open: D-1",), result.reasons
    lines = assert_no_verdict(ask(pkg, review, "verdict"), "C5 dispute open: D-1")
    assert lines[-1] == "    dispute open — security leg: the quote is out of context"
    with review.ledger.transaction("tech-lead") as tx:
        tx.append("decision_settled", {"decision": review.ev.i("D-1"), "outcome": review.ev.r("upheld"), "by": review.ev.r("owner"), "reference": review.ev.r("owner's comment, 2026-12-03")})
    result = evaluated(pkg, review)
    assert result.failed == () and result.clean_wave_streak == 0, "a finding was opened in wave 1: the wave was not clean"
    assert result.reasons == ("convergence floor unmet: 0 consecutive clean wave(s), floor is 2",)
    done = ask(pkg, review, "verdict")
    assert done.rc == 1 and done.lines[-2] == "    disputes: 1; settled upheld by owner (owner's comment, 2026-12-03)", done.out


def test_verdict_row_c6_analyzer_red(pkg, tmp_path):
    """Row seven of the table: 1 1 1 1 1 0 1 — every declared analyzer green, at the pin, this wave."""
    review = reviewed(pkg, tmp_path, rules_text().replace(NO_ANALYZER, STUB_ANALYZER), analyzers=["stub"])
    red = "C6 analyzer red: stub — no probe of wave 1 at the pin"
    assert evaluated(pkg, review).reasons == (red,)
    assert_no_verdict(ask(pkg, review, "verdict"), red)

    def probe(**changes) -> None:
        with review.ledger.transaction("instrument") as tx:
            tx.append("probe_result", {**review.ev.probe("stub", commit=review.pin), **{key: review.ev.i(value) for key, value in changes.items()}})

    probe(green=False)
    assert evaluated(pkg, review).reasons == ("C6 analyzer red: stub — the probe of wave 1 is red",)
    with pytest.raises(pkg.ledger.LedgerError) as info:  # a versionless probe never enters the ledger
        probe(version="")
    assert info.value.code == "SCHEMA" and "version" in info.value.detail
    probe()
    assert evaluated(pkg, review).failed == (), "a green probe of the current wave at the pin"
    probe(commit="b" * 40)
    reason = f"C6 analyzer red: stub — its latest probe is of wave 1 at {'b' * 7}, the pin is {review.pin[:7]} of wave 1"
    assert evaluated(pkg, review).reasons == (reason,), "a probe of another commit is no probe of the pin"
    probe()
    with review.ledger.transaction("instrument") as tx:  # the wave moved on; the probe did not
        tx.append("run_opened", {**review.ev.run_opened("w2-r-security-A", ("app",), wave=2), "commit": pin_pair(review)})
        tx.append("run_closed", review.ev.run_closed("w2-r-security-A", []))
    reason = f"C6 analyzer red: stub — its latest probe is of wave 1 at {review.pin[:7]}, the pin is {review.pin[:7]} of wave 2"
    assert evaluated(pkg, review).reasons == (reason,)
    probe(wave=2, green=False)
    assert evaluated(pkg, review).reasons == ("C6 analyzer red: stub — the probe of wave 2 is red",), "a later red probe undoes an earlier green one"


def test_verdict_row_c6_names_a_baseline_entry_without_its_reason(pkg, tmp_path):
    """C6, its second half: every baseline entry has a reason.

    ``load_rules`` refuses such an entry at the boundary (BASELINE-REASON), so
    the rules of an opened ledger never hold one. The verdict evaluates the
    condition on the state it is given all the same, and names the entry.
    """
    from dataclasses import replace

    review = reviewed(pkg, tmp_path)
    ctx = review.ledger.read()
    assert ctx.rules.baseline == ()
    blank = pkg.rules.Baseline("go-vet", "SA9001", "app/a.go", 3, "  ")
    given = replace(ctx, rules=replace(ctx.rules, baseline=(blank,)))
    result = verdict_module().evaluate(given, review.repo)
    assert result.failed == ("C6",) and result.reasons == ("C6 baseline without reason: go-vet SA9001 app/a.go",)


def test_verdict_row_c7_defer_and_emptied(pkg, tmp_path):
    """Row eight: 1 1 1 1 1 1 0 — no live defer, no zone emptied without a reason."""
    review = reviewed(pkg, tmp_path)
    with review.ledger.transaction("tech-lead") as tx:
        tx.append("zone_deferred", {"zone": review.ev.i("app"), "reason": review.ev.r("waiting for #412"), "until": review.ev.r("2999-12-10"), "who": review.ev.r("GCW: Tech Lead")})
    result = evaluated(pkg, review)
    assert result.failed == ("C2", "C7"), "a deferred zone counts as uncovered"
    assert result.reasons == (
        "C2 uncovered: app — deferred until 2999-12-10; its looks are not counted (15 cells)",
        "C7 deferred: app (until 2999-12-10, live; GCW: Tech Lead: waiting for #412)",
    ), result.reasons
    assert result.figures == {"R": (0, 105), "P": (0, 105), "V": (0, 105)}, "the figures do not count a deferred zone either"
    assert_no_verdict(ask(pkg, review, "verdict"), "C2 uncovered: app — deferred", "C7 deferred: app (until 2999-12-10, live;")
    with review.ledger.transaction("tech-lead") as tx:
        tx.append("zone_undeferred", {"zone": review.ev.i("app"), "reason": review.ev.r("#412 merged")})
    assert evaluated(pkg, review).failed == ()
    with review.ledger.transaction("tech-lead") as tx:  # an expired defer is still a defer until it is undeferred
        tx.append("zone_deferred", {"zone": review.ev.i("app"), "reason": review.ev.r("waiting"), "until": review.ev.r("2000-01-01"), "who": review.ev.r("GCW: Tech Lead")})
    assert evaluated(pkg, review).reasons == ("C2 uncovered: app — deferred until 2000-01-01; its looks are not counted (15 cells)", "C7 deferred: app (until 2000-01-01, expired; GCW: Tech Lead: waiting)")
    # the init itself says a zone held a file that the table shows empty
    lying = reviewed(pkg, tmp_path / "lying", init_non_empty_extra=["lib (test)"])
    result = evaluated(pkg, lying)
    assert result.failed == ("C7",) and result.reasons == ("C7 emptied: lib (test)",), result.reasons
    assert_no_verdict(ask(pkg, lying, "verdict"), "C7 emptied: lib (test)")
    # a zone that empties at the next pin keeps the verdict only with its recorded reason
    for name, reason, expected in (
        ("gone", [], ("C7",)),
        ("kept", [{"zone": "docs", "reason": "the specification moved to the wiki"}], ()),
    ):
        review = reviewed(pkg, tmp_path / name)
        (review.repo / "docs" / "spec.md").unlink()
        moved_to = commit_all(review.repo, "the specification leaves")
        with review.ledger.transaction("tech-lead") as tx:
            tx.append("pin_moved", {
                "from": pin_pair(review),
                "to": review.ev.i(moved_to),
                "changed": review.ev.i({"docs": pkg.ledger.EMPTY_ZONE_HASH}),
                "opened_test_zones": review.ev.i([]),
                "emptied": review.ev.i([{"zone": item["zone"], "reason": review.ev.r(item["reason"])} for item in reason]),
                "rules_sha256": review.ev.i(review.rules.sha256),
            })
        result = evaluated(pkg, review)
        assert result.failed == expected, (name, result.reasons)
        # the move changed a zone: fixes landed, the convergence counter starts over
        assert result.reasons == (("convergence floor unmet: 0 consecutive clean wave(s), floor is 2",) if reason else ("C7 emptied: docs",)), (name, result.reasons)
        if not reason:
            assert_no_verdict(ask(pkg, review, "verdict"), "C7 emptied: docs")
        else:
            assert review.ledger.read().gone == {"docs": "the specification moved to the wiki"}
    # a zone the rules no longer produce left by declaration: not a zone emptied
    ghost = {"ghost": d("files of a package that left the rules")}
    left = reviewed(pkg, tmp_path / "left", cover=False, extra_zones=ghost)
    with left.ledger.transaction("tech-lead") as tx:
        tx.append("pin_moved", {"from": pin_pair(left), "to": pin_pair(left), "changed": left.ev.i({}), "opened_test_zones": left.ev.i([]), "emptied": left.ev.i([]), "rules_sha256": left.ev.i(left.rules.sha256), "removed": left.ev.i(["ghost"])})
    result = evaluated(pkg, left)
    assert result.failed == ("C2",) and not any(line.startswith("C7") for line in result.reasons), result.reasons
    assert left.ledger.read().gone == {} and left.ledger.read().left == {"ghost"}


def test_verdict_row_four_conditions_fail_and_all_four_are_printed(pkg, tmp_path):
    """Row nine: 0 0 1 0 1 0 1 — NO VERDICT names C1, C2, C4 and C6, each by its own line."""
    review = reviewed(pkg, tmp_path, rules_text().replace(NO_ANALYZER, STUB_ANALYZER), skip={("docs", "quality", "V", 3)}, analyzers=["stub"])
    (review.repo / "README.md").write_text("moved on\n", encoding="utf-8")
    head = commit_all(review.repo, "after the pin")
    with review.ledger.transaction("instrument") as tx:
        tx.append("finding_opened", review.ev.finding("F-1", "w1-r-security-1", zone="app"))
    result = evaluated(pkg, review)
    assert result.failed == ("C1", "C2", "C4", "C6") and not result.clean
    assert [line.split()[0] for line in result.reasons] == ["C1", "C2", "C4", "C6"]
    assert result.conditions == {"C1": False, "C2": False, "C3": True, "C4": False, "C5": True, "C6": False, "C7": True}
    lines = assert_no_verdict(ask(pkg, review, "verdict"), "C1 pin:", "C2 uncovered:", "C4 finding open:", "C6 analyzer red:")
    assert [line.split()[0] for line in lines[:4]] == ["C1", "C2", "C4", "C6"] and len(lines) == 8, lines
    assert lines[0] == f"C1 pin: HEAD {head} ≠ pin {review.pin}"
    document = ask(pkg, review, "--json", "verdict").document()
    assert document["verdict"] == "NO VERDICT" and [reason.split()[0] for reason in document["reasons"]] == ["C1", "C2", "C4", "C6"]
    assert document["conditions"] == result.conditions


# --- the convergence floor: two consecutive clean waves (owner directive 2026-12-04) ---


def test_the_convergence_floor_resets_when_fixes_land(pkg, tmp_path):
    """The streak is derived across a fix landing.

    Wave 1 is clean; a pin move that changes zones means fixes landed and
    the counter starts over; one clean wave after the move is not enough,
    two give CLEAN.
    """
    review = reviewed(pkg, tmp_path)
    (review.repo / "app" / "a.go").write_text("package app\n\nfunc Add(a, b int) int { return a + b }\n", encoding="utf-8")
    new = commit_all(review.repo, "a fix in app")
    done = moved(pkg, review)
    assert done.rc == 0, done.out
    event = read_document(review.state)["events"][-1]
    assert event["kind"] == "pin_moved"
    move = {key: pair["value"] for key, pair in event["data"].items()}
    assert move["to"] == new and move["changed"]
    ctx = review.ledger.read()
    voided = tuple(move["changed"]) + tuple(move["opened_test_zones"])
    result = verdict_module().evaluate(ctx, review.repo)
    assert result.failed == ("C2",) and result.clean_wave_streak == 0, "the move landed: the counter starts over, the changed zones read again"

    def read_again(wave: int) -> None:
        now = review.ledger.read()
        with review.ledger.transaction("instrument") as tx:
            for zone in voided:
                for kind in ("R", "P", "V"):
                    for leg in ("security", "quality", "design", "docs", "code"):
                        for number in (1, 2, 3):
                            # The fabricated id obeys the real run-id contract
                            # (_RUN_ID, SEC-11-1): no parentheses — a zone like
                            # "app (test)" flattens to "app-test" (CASC-13-3:
                            # the brief path segment carries the same charset).
                            run = f"w{wave}-{kind.lower()}-{leg}-{zone.replace(' ', '-').replace('(', '').replace(')', '')}-{number}"
                            tx.append("run_opened", {**review.ev.run_opened(run, (zone,), wave=wave, pass_=kind, leg=leg), "commit": review.ev.i(new)})
                            tx.append("look_credited", {**review.ev.look(run, zone, leg, kind, files_hash=now.zones[zone].hash), "commit": review.ev.i(new)})
                            tx.append("run_closed", review.ev.run_closed(run, [zone]))

    read_again(2)
    result = verdict_module().evaluate(review.ledger.read(), review.repo)
    assert result.failed == () and result.clean_wave_streak == 1, "only the wave after the move counts; wave 1 predates it"
    assert result.reasons == ("convergence floor unmet: 1 consecutive clean wave(s), floor is 2",)
    assert_no_verdict(ask(pkg, review, "verdict"), "convergence floor unmet: 1 consecutive clean wave(s)")
    read_again(3)
    result = verdict_module().evaluate(review.ledger.read(), review.repo)
    assert result.clean and result.clean_wave_streak == 2 and result.reasons == ()
    assert [entry["wave"] for entry in result.waves] == [3, 2, 1], result.waves
    assert [entry["clean"] for entry in result.waves] == [True, True, True]
    assert ask(pkg, review, "verdict").rc == 0 and ask(pkg, review, "verdict").lines[1] == "CLEAN   clean waves 2/2"
    document = ask(pkg, review, "--json", "verdict").document()
    assert document["clean_wave_streak"] == 2 and document["verdict"] == "CLEAN"


def test_an_interrupted_run_breaks_the_streak_and_is_named(pkg, tmp_path):
    """A run opened and never closed is the wave's interruption: C3 names it
    and the streak does not count the wave."""
    review = reviewed(pkg, tmp_path)
    with review.ledger.transaction("instrument") as tx:
        tx.append("run_opened", {**review.ev.run_opened("w2-r-security-1", ("app",), wave=2, pass_="R", leg="security"), "commit": pin_pair(review)})
    result = evaluated(pkg, review)
    assert result.failed == ("C3",) and result.clean_wave_streak == 0
    assert result.waves == ({"wave": 2, "runs": 1, "open_runs": 1, "findings": 0, "credited": 0, "clean": False},)
    lines = assert_no_verdict(ask(pkg, review, "verdict"), "C3 run open: w2-r-security-1")
    assert not any("convergence floor" in line for line in lines), "the floor is not printed while a condition fails"


def test_verdict_is_no_verdict_on_a_broken_chain_or_a_changed_instrument(pkg, tmp_path):
    """The last rows: regardless of C1..C7."""
    review = reviewed(pkg, tmp_path)
    document = read_document(review.state)
    document["events"][3]["data"]["zone"]["value"] = "somewhere else"
    write_document(review.state, document)
    assert_no_verdict(ask(pkg, review, "verdict"), "CHAIN-BROKEN:")
    document = read_document(review.state)
    document["events"][3]["data"]["zone"]["value"] = "app"
    _resign(document)
    write_document(review.state, document)
    (pkg.tool / "gcw_cascade" / "extra.py").write_text("x = 1\n", encoding="utf-8")
    assert_no_verdict(ask(pkg, review, "verdict"), "TOOL-DIGEST-MISMATCH:")
    assert read_document(review.state)["events"][-1]["kind"] == "tool_mismatch"
    # no ledger at all: there is nothing to conclude from
    empty = run_tool(pkg.tool, "--repo", review.repo, "--state", tmp_path / "nowhere", "verdict")
    assert empty.rc == 1 and empty.lines[:2] == ["TRIAL — not a releasing verdict", "NO VERDICT"] and empty.lines[2].startswith("NO-LEDGER")


def test_verdict_prints_both_figures_and_every_closure(pkg, tmp_path):
    """Severity, author, outcome, evidence reference, disputes — of every closure;
    the two figures per pass kind by evidence origin; `fixed` as its own outcome."""
    review = reviewed(pkg, tmp_path)
    with review.ledger.transaction("instrument") as tx:
        for number in (1, 2, 3):
            tx.append("finding_opened", review.ev.finding(f"F-{number}", "w1-r-security-1", zone="app", severity=["P0", "P2", "P3"][number - 1]))
        # no probe executor exists in step 1; a look may still be marked instrument
        tx.append("run_opened", {**review.ev.run_opened("w1-r-security-probe", ("docs",)), "commit": pin_pair(review)})
        look = {**review.ev.look("w1-r-security-probe", "docs", "security", "R", files_hash=review.zones["docs"].hash), "commit": pin_pair(review), "evidence_origin": review.ev.i("instrument")}
        tx.append("look_credited", look)
        tx.append("run_closed", review.ev.run_closed("w1-r-security-probe", ["docs"]))
    with review.ledger.transaction("tech-lead") as tx:
        tx.append("decision_recorded", {**review.ev.decision("D-1", "F-1", severity="P0"), "outcome": review.ev.r("refuted"), "authority": review.ev.r("tech-lead"), "by": review.ev.r("GCW: Tech Lead"), "evidence": review.ev.r("app/a.go:8 — the index is checked by the caller; probes/cas/overflow_test.go green")})
        tx.append("decision_recorded", {"id": review.ev.i("D-2"), "finding": review.ev.i("F-2"), "outcome": review.ev.r("fixed"), "commit": review.ev.i(review.pin), "severity": review.ev.i("P2"), "evidence": review.ev.r("red at the pin, green after; mutation 2/2"), "by": review.ev.r("GCW: Tech Lead")})
        tx.append("decision_recorded", review.ev.decision("D-3", "F-3", severity="P3", authority="tech-lead"))
        tx.append("decision_disputed", {"decision": review.ev.i("D-3"), "by": review.ev.r("security leg"), "reason": review.ev.r("new evidence\non two lines"), "evidence": review.ev.r("probes/x.go")})
    result = evaluated(pkg, review)
    assert result.failed == ("C5",), "refuted, fixed and risk_accepted are all live closures"
    assert result.figures == {"R": (1, 120), "P": (0, 120), "V": (0, 120)}, "a look marked instrument moves the instrument figure only"
    done = ask(pkg, review, "verdict")
    lines = assert_no_verdict(done, "C5 dispute open: D-3")
    assert "looks R   instrument 1 / reported 120" in lines and "looks P   instrument 0 / reported 120" in lines and "looks V   instrument 0 / reported 120" in lines
    start = lines.index("closures:")
    assert lines[start + 1 :] == [
        "  D-1  F-1  P0  refuted  authority tech-lead  by GCW: Tech Lead",
        "    evidence: app/a.go:8 — the index is checked by the caller; probes/cas/overflow_test.go green",
        f"  D-2  F-2  P2  fixed  commit {review.pin[:12]}  by GCW: Tech Lead",
        "    evidence: red at the pin, green after; mutation 2/2",
        "  D-3  F-3  P3  risk_accepted  authority tech-lead  by tech-lead",
        "    evidence: card cascade-fullproject, owner's comment",
        "    dispute open — security leg: new evidence on two lines",
    ], lines[start:]
    assert "  D-2  F-2  P2  fixed  " in done.out and "  D-1  F-1  P0  refuted  " in done.out
    document = ask(pkg, review, "--json", "verdict").document()
    assert [(item["id"], item["outcome"], item["severity"]) for item in document["closures"]] == [
        ("D-1", "refuted", "P0"),
        ("D-2", "fixed", "P2"),
        ("D-3", "risk_accepted", "P3"),
    ]
    assert document["closures"][1]["commit"] == review.pin and document["closures"][1]["authority"] == ""
    assert document["closures"][2]["dispute_by"] == "security leg" and document["figures"]["R"] == {"instrument": 1, "reported": 120}


# --- status: the coverage table and the board ---


def test_status_prints_the_table_the_figures_and_the_board(pkg, tmp_path):
    review = reviewed(pkg, tmp_path, skip={("docs", "quality", "V", 3)})
    with review.ledger.transaction("instrument") as tx:
        tx.append("finding_opened", review.ev.finding("F-1", "w1-r-security-1", zone="app"))
        tx.append("run_opened", {**review.ev.run_opened("w2-p-quality-A", ("app",), wave=2, pass_="P", leg="quality"), "commit": pin_pair(review)})
        tx.append("run_refused", {"run": review.ev.i("w2-p-quality-A"), "checks": review.ev.i([{"code": "NO-SHELL"}])})
    with review.ledger.transaction("tech-lead") as tx:
        tx.append("decision_recorded", {**review.ev.decision("D-9", "F-1"), "outcome": review.ev.r("refuted"), "authority": review.ev.r("tech-lead"), "by": review.ev.r("GCW: Tech Lead")})
        tx.append("zone_deferred", {"zone": review.ev.i("lib"), "reason": review.ev.r("waiting for #412"), "until": review.ev.r("2999-12-10"), "who": review.ev.r("GCW: Tech Lead")})
    done = ask(pkg, review, "status")
    assert done.rc == 0, done.out + done.err
    body = done.lines[:-1]
    assert body[0] == f"pin {review.pin}   HEAD is the pin   wave 2   rules tl {review.rules.sha256[:19]}…"
    assert body[1] == "zones 10 (8 non-empty)   a cell = R/P/V, 3 credited clean looks needed per pass kind"

    width = max(len(name) for name in MINI_ZONES) + 2  # the board sizes the name column to the longest zone

    def row(name, *cells, note=""):
        return (f"{name:<{width}}" + "".join(f"{value:<11}" for value in cells) + note).rstrip()

    full = ("3/3/3", "3/3/3", "3/3/3", "3/3/3", "3/3/3")
    assert body[2] == row("zone", "security", "quality", "design", "docs", "code", note="note")
    assert body[3:11] == [
        row("app", *full),
        row("app (test)", *full),
        row("app/b", *full),
        row("app/b (test)", *full),
        row("lib", "0/0/0", "0/0/0", "0/0/0", "0/0/0", "0/0/0", note="deferred until 2999-12-10 (GCW: Tech Lead)"),
        row("(root)", *full),
        row("docs", "3/3/3", "3/3/2", "3/3/3", "3/3/3", "3/3/3"),
        row("root", *full),
    ], body[3:11]
    assert body[11] == "2 empty zone(s): lib (test), (root) (test)"
    assert body[12:15] == ["looks R   instrument 0 / reported 105", "looks P   instrument 0 / reported 105", "looks V   instrument 0 / reported 104"]
    assert body[15] == "board: runs open 1; findings open 0; closures 1 (disputes open 0); defers 1"
    assert body[16] == "  run open   w2-p-quality-A  quality P wave 2, pack all, 0 attestations, refused NO-SHELL"
    assert body[17] == "  defer      lib  until 2999-12-10  GCW: Tech Lead: waiting for #412"
    assert body[18:20] == ["closures:", "  D-9  F-1  P1  refuted  authority tech-lead  by GCW: Tech Lead"]
    assert body[-2:] == [
        "verdict now: NO VERDICT — C2, C3, C7   clean waves 0/2",
        "TRIAL — not a releasing verdict",
    ], body[-2:]
    document = ask(pkg, review, "--json", "status").document()
    assert document["pin"] == review.pin and document["head_is_pin"] is True and document["wave"] == 2
    zones = {zone["name"]: zone for zone in document["zones"]}
    assert zones["docs"]["coverage"]["quality"] == {"R": 3, "P": 3, "V": 2}, "the quality leg, pass V: two looks"
    assert zones["docs"]["coverage"]["security"] == {"R": 3, "P": 3, "V": 3}
    assert zones["lib"]["coverage"]["security"] == {"R": 0, "P": 0, "V": 0} and zones["lib (test)"]["empty"] is True
    assert zones["lib"]["note"] == "deferred until 2999-12-10 (GCW: Tech Lead)"
    assert document["figures"] == {"R": {"instrument": 0, "reported": 105}, "P": {"instrument": 0, "reported": 105}, "V": {"instrument": 0, "reported": 104}}
    assert [run["id"] for run in document["board"]["runs_open"]] == ["w2-p-quality-A"]
    assert document["board"]["findings_open"] == [] and document["board"]["closures"] == ["D-9"]
    assert document["board"]["defers"] == [{"zone": "lib", "until": "2999-12-10", "who": "GCW: Tech Lead", "reason": "waiting for #412"}]
    assert document["verdict"]["verdict"] == "NO VERDICT" and [code for code, holds in document["verdict"]["conditions"].items() if not holds] == ["C2", "C3", "C7"]
    clean = ask(pkg, reviewed(pkg, tmp_path / "clean"), "status")
    assert clean.rc == 0 and clean.lines[-3] == "verdict now: NO VERDICT — convergence floor unmet   clean waves 1/2", clean.out


def test_status_prints_one_zone_in_detail(pkg, tmp_path):
    review = reviewed(pkg, tmp_path, skip={("app", "security", "R", 3)})
    with review.ledger.transaction("instrument") as tx:
        tx.append("finding_opened", review.ev.finding("F-1", "w1-r-security-1", zone="app"))
    done = ask(pkg, review, "status", "--zone", "app")
    assert done.rc == 0, done.out + done.err
    body = done.lines[:-1]
    assert body[0] == f"zone app   (production)   2 files, 19 lines   hash {review.zones['app'].hash}"
    assert body[1:3] == ["  file       app/a.go  12", "  file       app/z.go  7"]
    assert body[3] == "  test zone of the package: app (test)"
    assert body[4] == "  state: nothing recorded against it"
    assert body[5] == "  a cell needs 3 credited clean looks from distinct runs"
    assert body[6] == "  security R      2   w1-r-security-1 w1-r-security-2"
    assert body[7] == "  security P      3   w1-p-security-1 w1-p-security-2 w1-p-security-3"
    assert body[-1] == "  findings in it: F-1 (P1, open)"
    test_zone = ask(pkg, review, "status", "--zone", "app (test)")
    assert test_zone.lines[0].startswith("test zone app   (test of app)   1 file, 16 lines   hash ")
    assert test_zone.lines[1] == "  file       app/x_test.go  16"
    assert test_zone.lines[2] == "  production zone of the package: app"
    assert test_zone.lines[3] == "  state: nothing recorded against it"
    unknown = ask(pkg, review, "status", "--zone", "no-such-zone")
    assert unknown.rc == 1 and "UNKNOWN-ZONE: no-such-zone is not a zone of the ledger's table" in unknown.out
    assert unknown.lines[-1] == f"state {review.state}"
    # ARC9-5: the zone check stands before the json/text branching — the
    # mistyped --zone refuses in --json mode too, never silent green json
    unknown_json = ask(pkg, review, "--json", "status", "--zone", "no-such-zone")
    assert unknown_json.rc == 1
    assert unknown_json.document()["refused"] == "UNKNOWN-ZONE"
    assert unknown_json.lines[-1] == f"state {review.state}"


def test_sanitize_path_passes_a_clean_name_and_reprs_a_hostile_one(pkg):
    """OBS wave B: the data-value sanitizer contract. A clean name is a
    byte-identical passthrough (the clean-repo brief and board bytes are
    load-bearing); a name carrying an ANSI escape, a C0 control byte, DEL
    or C1, a format character or a Zl/Zp separator renders through repr -
    quoted, one line, every risky code point visible as an xNN escape."""
    P = importlib.import_module("gcw_cascade.primitives")
    assert P.sanitize_path("src/app/depth.go") == "src/app/depth.go"
    for hostile in ("\x1b[31mred.py", "a\x00b.py", "a\rb.py", "a\x7fb.py", "a\x9fb.py", "a\u2028b.py", "a\u200bb.py", "a\tb.py"):
        rendered = P.sanitize_path(hostile)
        assert rendered == repr(hostile), f"{hostile!r} rendered {rendered!r}"


def test_zone_paths_render_hostile_safe_in_the_brief(pkg):
    """OBS wave B ("stdout path names past the `_brief` chokepoint (ls-tree
    renders)"): the {{ZONES}} block renders ls-tree names - a hostile
    repository picks them (CWE-117/150). Mutation: drop the sanitize_path
    call in zones_block and the raw bytes below reach the brief body."""
    B = importlib.import_module("gcw_cascade.brief")
    zone = B.PackZone(name="src", files=("clean.py", "\x1b[31mh\x00.py"), lines={"clean.py": 3, "\x1b[31mh\x00.py": 7}, test=False)
    view = B.PackView(name="all", zones=(zone,))
    block = B.zones_block(view)
    assert "  clean.py \u2014 3" in block, block
    assert "\x1b" not in block and "\x00" not in block, block
    assert repr("\x1b[31mh\x00.py") in block, block


def test_the_board_renders_a_hostile_zone_file_line_safe(pkg, tmp_path, monkeypatch):
    """OBS wave B: the status board's per-zone file lines render ls-tree
    names too (status.zone_detail). Mutation: drop the sanitize_path call
    on the file line and the raw hostile bytes reach stdout."""
    review = reviewed(pkg, tmp_path)
    status_mod = importlib.import_module("gcw_cascade.status")
    hostile = "\x1b[31mreport\x1b[0m\r\x00.py"

    class FakeZone:
        files = (hostile,)
        title = "app - production"

    class FakeTable:
        zones = {"app": FakeZone()}
        lines_of = {hostile: 7}

    monkeypatch.setattr(status_mod, "read_table", lambda *a, **k: FakeTable())
    ctx = review.ledger.read()
    lines, _state = status_mod.zone_detail(ctx, "app", review.repo)
    line = next(item for item in lines if item.startswith("  file "))
    assert "\x1b" not in line and "\x00" not in line, line
    assert repr(hostile) in line, line


def test_status_one_zone_says_when_its_files_at_the_pin_were_not_read(pkg, tmp_path):
    """The ledger's view of a zone is printed even when the table at the pin cannot be
    rebuilt; the line after the heading then names why no file is listed."""
    review = reviewed(pkg, tmp_path)
    rules = review.state / "rules.toml"
    text = rules.read_text(encoding="utf-8")
    # the rules of the state directory no longer hash to what the ledger records
    rules.write_text(text + "\n# a comment changes the bytes\n", encoding="utf-8")
    done = ask(pkg, review, "status", "--zone", "app")
    assert done.rc == 0, done.out + done.err
    assert done.lines[0] == f"zone app   0 files, 0 lines   hash {review.zones['app'].hash}", done.out
    assert done.lines[1].startswith("  files at the pin were not read — RULES-CHANGED: "), done.out
    assert not any(line.startswith("  file ") for line in done.lines)
    assert "  a cell needs 3 credited clean looks from distinct runs" in done.lines
    assert done.lines[-1] == f"state {review.state}"
    # rules that leave a file no class takes: the refusal names the file.
    # (Not reachable through the command line — any other bytes in rules.toml
    # are RULES-CHANGED first — so the detail is asked for directly.)
    from dataclasses import replace

    rules.write_text(text, encoding="utf-8")  # the rules the ledger records, whole again
    ctx = review.ledger.read()
    assert ctx.rules is not None
    go, docs, root = ctx.rules.classes
    given = replace(ctx, rules=replace(ctx.rules, classes=(go, replace(docs, include=("docs/none/**",)), root)))
    lines, state = importlib.import_module("gcw_cascade.status").zone_detail(given, "app", review.repo)
    assert lines[1].startswith("  files at the pin were not read — UNCLASSIFIED: ") and "docs/spec.md" in lines[1], lines
    assert state["files"] == {} and state["files_problem"].startswith("UNCLASSIFIED: ")
    assert lines[2] == "  test zone of the package: app (test)", "the ledger's view of the zone stands"


# --- init: the first pin ---


def diff_module():
    return importlib.import_module("gcw_cascade.diff")


def init_cli(pkg, repo: Path, state: Path, *args: object) -> SimpleNamespace:
    return run_tool(pkg.tool, "--repo", repo, "--state", state, "init", *args)


def test_init_writes_a_skeleton_first_and_creates_the_ledger_on_real_rules(pkg, tmp_path):
    repo = make_repo(tmp_path)
    state = tmp_path / "state"
    draft = init_cli(pkg, repo, state)
    assert draft.rc == 1 and draft.lines[0].startswith("RULES-DRAFT: the skeleton is written to " + str(state / "rules.toml"))
    assert (state / "rules.toml").read_bytes() == pkg.rules.skeleton_bytes()
    assert stat.S_IMODE(state.stat().st_mode) == 0o700 and not (state / "ledger.json").exists()
    still = init_cli(pkg, repo, state)  # the skeleton sits where init looks: still a draft
    assert still.rc == 1 and "RULES-DRAFT" in still.out
    rules_path = install_rules(tmp_path, state, rules_text())  # the edited file, in place
    done = init_cli(pkg, repo, state)
    assert done.rc == 0 and done.err == "", done.out + done.err
    pin = git(repo, "rev-parse", "HEAD").stdout.strip()
    rules = pkg.rules.load_rules(state / "rules.toml")
    assert done.lines[:3] == [
        f"ledger {state / 'ledger.json'}",
        f"pin {pin}   rules tl {rules.sha256[:19]}…   {state / 'rules.toml'}",
        "zones 10 (8 non-empty)   files 9   lines 76",
    ], done.out
    assert done.lines[3:13] == [
        f"  {'app':<26}2 files  19 lines",
        f"  {'app (test)':<26}1 files  16 lines",
        f"  {'app/b':<26}1 files  8 lines",
        f"  {'app/b (test)':<26}1 files  9 lines",
        f"  {'lib':<26}1 files  6 lines",
        f"  {'lib (test)':<26}0 files  0 lines",
        f"  {'(root)':<26}1 files  4 lines",
        f"  {'(root) (test)':<26}0 files  0 lines",
        f"  {'docs':<26}1 files  9 lines",
        f"  {'root':<26}1 files  5 lines",
    ], done.out
    assert done.lines[13:] == [
        "excluded classes: none",
        "packs:",
        "  all  app, app (test), app/b, app/b (test), lib, lib (test), (root), (root) (test), docs, root",
        "web-facing classes: none",
        "analyzers: none declared",
        "scanner: stub-scanner 1.0.0 (gitleaks contract)   config " + rules.secrets.config_sha256,
        "max open runs 4",
        f"state {state}",
    ], done.out
    assert stat.S_IMODE(state.stat().st_mode) == 0o700
    document = read_document(state)
    assert events_of(document) == [("ledger_init", "tech-lead")]
    init = document["events"][0]["data"]
    table = zones_module().build_zones(rules, repo, pin)
    assert init["pin"]["value"] == pin and init["rules_origin"] == {"origin": "instrument", "value": "tl"}
    assert init["rules_sha256"]["value"] == rules.sha256 and init["zones"]["value"] == {name: zone.hash for name, zone in table.items()}
    assert init["zones_non_empty_at_init"]["value"] == sorted(name for name, zone in table.items() if zone.files)
    assert init["analyzers"]["value"] == [] and init["scanner_config_sha256"]["value"] == rules.secrets.config_sha256
    assert init["max_open"] == {"origin": "instrument", "value": 4} and "backup_dir" not in init
    assert init["tool"]["value"] == {"path": str((pkg.tool / "gcw_cascade.py").resolve()), "version": "0.1.0", "digest": pkg.ledger.tool_identity(pkg.tool / "gcw_cascade.py").digest}
    assert (state / "rules.toml").read_bytes() == rules_path.read_bytes() and sorted(item.name for item in state.iterdir()) == ["ledger.json", "lock", "rules.toml"]
    # every other command now finds the ledger
    assert ask(pkg, SimpleNamespace(repo=repo, state=state), "status").lines[-3] == "verdict now: NO VERDICT — C2   clean waves 0/2"


def test_init_refuses_the_ambiguous_home_the_tree_and_a_second_ledger(pkg, tmp_path, monkeypatch):
    repo = make_repo(tmp_path)
    state = tmp_path / "state"
    rules_path = install_rules(tmp_path, state, rules_text())
    ambiguous = pkg.cli.home_ambiguous()
    home = init_cli(pkg, repo, state, "--rules", rules_path)
    if ambiguous:  # this machine is a distrobox or a toolbox
        assert home.rc == 0
    # the function itself, both ways: a container is known by its two markers
    for marker in ("/run/.containerenv", "/run/.toolboxenv"):
        monkeypatch.setattr(pkg.cli.os.path, "exists", lambda path, marker=marker: path == marker)
        assert pkg.cli.home_ambiguous() is True
    monkeypatch.setattr(pkg.cli.os.path, "exists", lambda path: False)
    assert pkg.cli.home_ambiguous() is False
    if ambiguous:
        no_state = run_tool(pkg.tool, "--repo", repo, "init", "--rules", rules_path)
        assert no_state.rc == 1 and no_state.lines[0].startswith("HOME-AMBIGUOUS: inside a distrobox or toolbox the home is ambiguous")
        assert no_state.lines[-1].startswith("state /nonexistent-home-of-the-gcw-cascade-tests/"), "the default it would have used"
    inside = init_cli(pkg, repo, repo / "state", "--rules", rules_path)
    assert inside.rc == 1 and inside.lines[0].startswith("STATE-IN-TREE: the state directory ") and not (repo / "state").exists()
    before = (state / "ledger.json").read_bytes()
    again = init_cli(pkg, repo, state, "--rules", rules_path)
    assert again.rc == 1 and again.lines[0].startswith("LEDGER-EXISTS: a ledger already exists at ")
    assert (state / "ledger.json").read_bytes() == before
    low = init_cli(pkg, repo, tmp_path / "fresh" / "state", "--rules", rules_path, "--max-open", "0")
    assert low.rc == 2 and "usage: --max-open must be at least 1" in low.out
    assert not (tmp_path / "fresh").exists()
    bad = init_cli(pkg, repo, tmp_path / "bad", "--pin", "no-such-commit", "--rules", rules_path)
    assert bad.rc == 1 and bad.lines[0].startswith("BAD-REVISION:")


def test_init_checks_that_the_packs_cover_the_table(pkg, tmp_path):
    repo = make_repo(tmp_path)
    zones = MINI_ZONES
    def block(*names: str) -> str:
        return "zones = [\n" + "".join(f'  "{name}",\n' for name in names) + "]"

    all_zones = block(*MINI_ZONES)
    assert all_zones in rules_text()
    cases = [
        (block(*[name for name in MINI_ZONES if name != "root"]), "zone root (1 files) is in no pack"),
        (all_zones + '\n\n[[pack]]\nname = "other"\nzones = ["app"]', "zone app is in 2 packs: all, other"),
        (block("no-such-zone"), "zone app (2 files) is in no pack; zone app (test) (1 files) is in no pack"),
    ]
    for number, (zones, problem) in enumerate(cases):
        state = tmp_path / "state"
        shutil.rmtree(state, ignore_errors=True)  # a refused init leaves no ledger; the next case starts clean
        installed = install_rules(tmp_path, state, rules_text().replace(all_zones, zones))
        done = init_cli(pkg, repo, state, "--rules", installed)
        assert done.rc == 1 and done.lines[0].startswith("PACK-COVERAGE: ") and problem in done.lines[0], done.out
        if number == 2:
            assert done.lines[0].endswith("; packs name zones that are not in the table: no-such-zone (pack all)")
        assert not (state / "ledger.json").exists(), "a refused init leaves no ledger"


def test_init_prints_the_perimeter_the_tech_lead_confirms(pkg, tmp_path):
    repo = make_repo(tmp_path, unclassified=True)
    text = rules_text().replace('[[class]]\nname = "root"', '[[class]]\nname = "skipped"\ninclude = ["stray/**"]\ngroup = "excluded"\n\n[[class]]\nname = "root"')
    text = text.replace('name = "docs"\n', 'name = "docs"\nweb_facing = true\n').replace('name = "all"\n', 'name = "all"\nweb_facing = true\n')
    text = text.replace(NO_ANALYZER, STUB_ANALYZER)
    state = tmp_path / "state"
    rules_path = install_rules(tmp_path, state, text)
    done = init_cli(pkg, repo, state, "--rules", rules_path, "--max-open", "2", "--backup-dir", tmp_path / "backups")
    assert done.rc == 0, done.out + done.err
    assert [line for line in done.lines if line.startswith(("excluded", "  skipped", "  all", "web-facing", "analyzers", "scanner", "max open"))] == [
        "excluded classes:",
        "  skipped  1 files",
        "  all (web-facing)  " + ", ".join(MINI_ZONES),
        "web-facing classes: docs",
        "analyzers: stub",
        "scanner: stub-scanner 1.0.0 (gitleaks contract)   config " + pkg.rules.load_rules(rules_path).secrets.config_sha256,
        "max open runs 2",
    ], done.out
    ctx = pkg.ledger.open_ledger(state, tool=pkg.ledger.tool_identity(pkg.tool / "gcw_cascade.py")).read()
    assert ctx.max_open == 2 and ctx.backup_dir == str(tmp_path / "backups") and ctx.analyzers == ("stub",)
    assert ctx.rules.classes[1].web_facing and ctx.rules.packs[0].web_facing
    view = run_tool(pkg.tool, "--json", "--repo", repo, "--state", tmp_path / "json", "init", "--rules", rules_path).document()
    assert view["excluded"] == {"skipped": 1} and view["web_facing_classes"] == ["docs"] and view["analyzers"] == ["stub"]
    assert [(zone["name"], zone["files"], zone["web_facing"]) for zone in view["zones"]][:2] == [("app", 2, False), ("app (test)", 1, False)]
    assert view["packs"] == [{"name": "all", "zones": MINI_ZONES, "web_facing": True}] and view["max_open"] == 4
    assert view["scanner"] == {"declared": True, "config_sha256": ctx.scanner_config_sha256, "version": "stub-scanner 1.0.0 (gitleaks contract)"}
    # a rules file of the reviewed repository is imported only by --rules, and that is recorded
    in_repo = repo / "cascade-rules.toml"  # a file of the reviewed tree, not committed
    in_repo.write_bytes(rules_path.read_bytes())
    origin = init_cli(pkg, repo, tmp_path / "inside", "--rules", in_repo)
    assert origin.rc == 0, origin.out + origin.err
    imported = read_document(tmp_path / "inside")["events"][0]["data"]
    assert imported["rules_origin"] == {"origin": "instrument", "value": "repo"}, "the ledger records that the file came from the tree"
    assert (tmp_path / "inside" / "rules.toml").read_bytes() == in_repo.read_bytes(), "and keeps its own copy"
    assert read_document(state)["events"][0]["data"]["rules_origin"]["value"] == "tl"


def test_init_restore_installs_a_verified_export(pkg, tmp_path):
    review = reviewed(pkg, tmp_path)
    export = tmp_path / "exports" / "E-1"
    export.mkdir(parents=True)
    shutil.copy2(review.state / "ledger.json", export / "ledger.json")
    restored = tmp_path / "restored"
    done = init_cli(pkg, review.repo, restored, "--restore", export, "--rules", review.state / "rules.toml")
    assert done.rc == 0, done.out + done.err
    assert done.lines[:2] == [
        f"ledger restored from {export} to {restored / 'ledger.json'}",
        f"chain valid, instrument digest valid   pin {review.pin}   zones 10   last event {len(read_document(review.state)['events']) + 1}",
    ], done.out
    kinds = events_of(read_document(restored))
    assert kinds[-1] == ("ledger_restored", "tech-lead") and kinds[:-1] == events_of(read_document(review.state))
    record = read_document(restored)["events"][-1]["data"]
    assert record["from_export"]["value"] == str(export) and record["last_seq"]["value"] == len(kinds) - 1
    assert record["chain_valid"] == {"origin": "instrument", "value": True}
    assert (restored / "rules.toml").read_bytes() == (review.state / "rules.toml").read_bytes()
    # a damaged export is refused by the chain, and nothing is installed
    document = read_document(export)
    document["events"][2]["data"]["zone"]["value"] = "somewhere else"
    write_document(export, document)
    damaged = init_cli(pkg, review.repo, tmp_path / "damaged", "--restore", export, "--rules", review.state / "rules.toml")
    assert damaged.rc == 1 and damaged.lines[0].startswith("CHAIN-BROKEN:") and not (tmp_path / "damaged" / "ledger.json").exists()
    assert not (tmp_path / "damaged" / "rules.toml").exists(), "a refused restore installs nothing"
    # the rules must be the ones the ledger was written under
    other = write_rules(tmp_path, MINIMAL_RULES)
    mismatch = init_cli(pkg, review.repo, tmp_path / "mismatch", "--restore", export, "--rules", other)
    assert mismatch.rc == 1 and mismatch.lines[0].startswith("RULES-MISMATCH: ")
    empty = init_cli(pkg, review.repo, tmp_path / "empty", "--restore", tmp_path / "nowhere")
    assert empty.rc == 1 and empty.lines[0].startswith("EXPORT-INVALID: ") and empty.lines[1].startswith("state ")
    assert not (tmp_path / "mismatch" / "ledger.json").exists() and not (tmp_path / "mismatch" / "rules.toml").exists(), "a refused restore installs nothing"
    assert not (tmp_path / "empty" / "ledger.json").exists() and not (tmp_path / "empty" / "rules.toml").exists(), "a refused restore installs nothing"
    # TG-4 (G6 contract-QA; TL ruling 2026-12-09): restore accepts only its
    # own exports — a set whose rules file was rewritten after the export
    # refuses RULES-MISMATCH through the export's own rules.toml (the
    # default rules source, QA F-3), and the clean state zone stays clean:
    # every accepted export was scanned pre-final at export time
    # (SECRET-UNMASKED, export.py). The pin guards the ingress half: the
    # refusals (RULES-MISMATCH, EXPORT-INVALID, CHAIN-BROKEN,
    # TOOL-DIGEST-MISMATCH) fire before anything is installed, and the
    # clean state holds "a refused restore installs nothing". That
    # restore performs no scan of its own is a documented decision
    # (rules-file.md §5, TL ruling 2026-12-09), not asserted by a test.
    tampered = tmp_path / "exports" / "E-tampered"
    tampered.mkdir(parents=True)
    shutil.copy2(review.state / "ledger.json", tampered / "ledger.json")
    shutil.copy2(review.state / "rules.toml", tampered / "rules.toml")
    (tampered / "rules.toml").write_bytes((review.state / "rules.toml").read_bytes() + b"# rewritten after the export\n")
    forged = init_cli(pkg, review.repo, tmp_path / "forged", "--restore", tampered)
    assert forged.rc == 1 and forged.lines[0].startswith("RULES-MISMATCH: "), forged.out + forged.err
    assert not (tmp_path / "forged" / "ledger.json").exists()
    assert not (tmp_path / "forged" / "rules.toml").exists(), "a refused restore installs nothing"


def test_init_restore_refuses_the_export_of_another_instrument(pkg, tmp_path):
    """A whole chain, as an instrument of another digest wrote it: refused, and nothing is left behind."""
    review = reviewed(pkg, tmp_path)
    export = tmp_path / "exports" / "E-other"
    export.mkdir(parents=True)
    document = read_document(review.state)
    foreign = d("another build of the instrument")
    document["tool"]["digest"] = foreign
    document["events"][0]["data"]["tool"]["value"]["digest"] = foreign
    _resign(document)  # the chain is whole and its envelope agrees with its ledger_init
    write_document(export, document)
    shutil.copy2(review.state / "rules.toml", export / "rules.toml")
    restored = tmp_path / "restored"
    done = init_cli(pkg, review.repo, restored, "--restore", export)
    assert done.rc == 1 and done.lines[0].startswith("TOOL-DIGEST-MISMATCH: "), done.out + done.err
    assert foreign in done.lines[0] and done.lines[-1] == f"state {restored}", done.out
    assert not (restored / "ledger.json").exists()
    assert not (restored / "rules.toml").exists(), "a refused restore leaves no rules file behind either"


# --- diff: the pin move ---


def moved(pkg, review: SimpleNamespace, *args: object) -> SimpleNamespace:
    return ask(pkg, review, "diff", *args)


def pin_moved_of(review: SimpleNamespace) -> dict:
    return read_document(review.state)["events"][-1]["data"]


def test_diff_moves_the_pin_and_opens_the_test_zone_of_the_fixed_package(pkg, tmp_path):
    review = reviewed(pkg, tmp_path)
    old = review.pin
    (review.repo / "app" / "a.go").write_text("package app\n\nfunc Add(a, b int) int { return a + b }\n", encoding="utf-8")
    (review.repo / "docs" / "spec.md").write_text("rewritten\n", encoding="utf-8")
    new = commit_all(review.repo, "a fix in app and a new specification")
    done = moved(pkg, review)
    assert done.rc == 0 and done.err == "", done.out + done.err
    table = zones_module().read_table(review.rules, review.repo, new)
    assert done.lines[:6] == [
        f"pin {old[:12]} → {new[:12]}   rules {review.rules.sha256[:19]}…",
        "changed zones (2):",
        f"  app   {table.zones['app'].hash[:19]}…   (2 files, 10 lines)",
        f"  docs   {table.zones['docs'].hash[:19]}…   (1 file, 1 line)",
        "opened test zones — the fix may touch the tests of the package:",
        "  app (test)",
    ], done.out
    assert done.lines[6:] == ["emptied zones: none", "unchanged zones: 8 — their credited looks stand", f"state {review.state}"], done.out
    event = read_document(review.state)["events"][-1]
    assert event["kind"] == "pin_moved" and event["actor"] == "tech-lead"
    data = {key: pair["value"] for key, pair in event["data"].items()}
    assert data["from"] == old and data["to"] == new
    assert data["changed"] == {name: table.zones[name].hash for name in ("app", "docs")} and "removed" not in data
    assert data["opened_test_zones"] == ["app (test)"] and data["emptied"] == [] and data["rules_sha256"] == review.rules.sha256
    ctx = review.ledger.read()
    assert ctx.pin == new and {name: zone.hash for name, zone in ctx.zones.items()} == table.hashes(), "the ledger's table is the table at the pin"
    assert ctx.zones["app (test)"].opened_test and not ctx.zones["app (test)"].changed
    assert ctx.coverage("app (test)") == {key: 0 for key in ctx_cells()}, "the fix opened the test zone: its looks are void"
    assert ctx.coverage("app/b")[("security", "R")] == 3 and ctx.coverage("lib (test)")[("security", "R")] == 0
    result = verdict_module().evaluate(ctx, review.repo)
    assert result.failed == ("C2",) and result.conditions["C1"] is True, "HEAD is the pin again and the table agrees"
    uncovered = {" ".join(line.split()[2:-3]) for line in result.reasons}
    assert uncovered == {"app", "app (test)", "docs"} and len(result.reasons) == 45, "fifteen cells of each"
    # idempotent: the same move again writes nothing
    before = (review.state / "ledger.json").read_bytes()
    again = moved(pkg, review)
    assert again.rc == 0 and again.lines == [f"pin {new} is the pin already: nothing to do", f"state {review.state}"]
    assert (review.state / "ledger.json").read_bytes() == before and not (review.state / "ledger.json.tmp").exists()
    # --to the old pin moves back: the zones that differ are read again, by hash
    back = moved(pkg, review, "--to", old)
    assert back.rc == 0 and back.lines[1] == "changed zones (2):" and review.ledger.read().pin == old


def test_diff_refuses_until_every_emptied_zone_has_its_reason(pkg, tmp_path):
    review = reviewed(pkg, tmp_path)
    (review.repo / "lib" / "only.go").unlink()
    (review.repo / "README.md").unlink()
    new = commit_all(review.repo, "the package lib and the readme leave")
    before = (review.state / "ledger.json").read_bytes()
    bare = moved(pkg, review)
    assert bare.rc == 1 and bare.lines[0] == f'EMPTIED-REASON: these zones emptied at {new[:12]} — each needs --reason "ZONE: why": lib, root'
    stray = moved(pkg, review, "--reason", "lib: dropped in #7", "--reason", "app: not emptied")
    assert stray.rc == 1 and stray.lines[0] == "REASON-UNUSED: a reason is given for zones that did not empty: app"
    for bad in (["lib"], ["lib:"], ["lib: "], ["no-such-zone: why"]):
        usage = moved(pkg, review, "--reason", bad[0])
        assert usage.rc == 2 and "usage: --reason is" in usage.out, bad
    twice = moved(pkg, review, "--reason", "lib: one", "--reason", "lib: two")
    assert twice.rc == 2 and "usage: two reasons are given for lib" in twice.out
    assert (review.state / "ledger.json").read_bytes() == before, "a refused move writes nothing"
    done = moved(pkg, review, "--reason", "lib: dropped in #7", "--reason", "root: the readme moved to the wiki")
    assert done.rc == 0, done.out + done.err
    assert done.lines[1:9] == [
        "changed zones (1):",
        f"  root   {pkg.ledger.EMPTY_ZONE_HASH[:19]}…   (0 files, 0 lines)",
        "opened test zones: none",
        "emptied zones:",
        "  lib",
        "  root",
        "left the table (empty before, or the rules no longer produce them): lib (test)",
        "unchanged zones: 7 — their credited looks stand",
    ], done.out
    assert done.lines[9] == "packs name zones that are not at the pin: lib (pack all), lib (test) (pack all)", done.out
    data = {key: pair["value"] for key, pair in pin_moved_of(review).items()}
    assert data["emptied"] == [{"zone": "lib", "reason": {"origin": "reported", "value": "dropped in #7"}}, {"zone": "root", "reason": {"origin": "reported", "value": "the readme moved to the wiki"}}]
    assert data["removed"] == ["lib (test)"], "an empty zone whose package left goes with it"
    ctx = review.ledger.read()
    assert ctx.gone == {"lib": "dropped in #7", "root": "the readme moved to the wiki"}
    assert "lib" not in ctx.zones and ctx.zones["root"].empty and ctx.zones["root"].emptied_reason == "the readme moved to the wiki"
    result = verdict_module().evaluate(ctx, review.repo)
    assert result.failed == (), "the zones that left carry their reason; the five that stand kept their looks"
    assert result.clean_wave_streak == 0, "the move landed: the convergence counter starts over"


def test_diff_names_both_zones_of_a_rename_and_refuses_what_it_must(pkg, tmp_path):
    review = reviewed(pkg, tmp_path)
    # a file moved between two zones is a delete and an add: both zones are named
    (review.repo / "app" / "z.go").rename(review.repo / "lib" / "z.go")
    new = commit_all(review.repo, "z.go moves from app to lib")
    table = zones_module().read_table(review.rules, review.repo, new)
    done = moved(pkg, review)
    assert done.rc == 0 and done.lines[1] == "changed zones (2):", done.out
    data = {key: pair["value"] for key, pair in pin_moved_of(review).items()}
    assert data["changed"] == {"app": table.zones["app"].hash, "lib": table.zones["lib"].hash}
    assert sorted(data["opened_test_zones"]) == ["app (test)", "lib (test)"]
    # a file no class takes at the new pin
    (review.repo / "stray").mkdir()
    (review.repo / "stray" / "unknown.dat").write_text("no class takes me\n", encoding="utf-8")
    commit_all(review.repo, "a stray file")
    before = (review.state / "ledger.json").read_bytes()
    lost = moved(pkg, review)
    assert lost.rc == 1 and lost.lines[0] == "UNCLASSIFIED: no class of the rules file takes 1 file(s): stray/unknown.dat"
    assert (review.state / "ledger.json").read_bytes() == before
    (review.repo / "stray" / "unknown.dat").unlink()
    (review.repo / "stray").rmdir()
    commit_all(review.repo, "the stray file leaves")
    # the rules file of the state directory changed under the ledger
    installed = review.state / "rules.toml"
    saved = installed.read_bytes()
    installed.write_bytes(saved + b"\n# edited behind the ledger's back\n")
    changed = moved(pkg, review)
    assert changed.rc == 1 and changed.lines[0].startswith("RULES-CHANGED: RULES-CHANGED: ") or changed.lines[0].startswith("RULES-CHANGED: ")
    # a run is open
    installed.write_bytes(saved)
    with review.ledger.transaction("instrument") as tx:
        tx.append("run_opened", {**review.ev.run_opened("w9-r-security-A", ("app",)), "commit": pin_pair(review)})
    runs = moved(pkg, review)
    assert runs.rc == 1 and runs.lines[0] == "RUNS-OPEN: close or abort these runs first: w9-r-security-A"
    # a new zone needs a pack: the lever is the rules file
    with review.ledger.transaction("instrument") as tx:
        tx.append("run_closed", review.ev.run_closed("w9-r-security-A", []))
    (review.repo / "pkg").mkdir()
    (review.repo / "pkg" / "p.go").write_text("package pkg\n", encoding="utf-8")
    commit_all(review.repo, "a new package")
    unpacked = moved(pkg, review)
    assert unpacked.rc == 1 and unpacked.lines[0] == "PACK-COVERAGE: zone pkg (1 files) is in no pack — declare the pack of the new zones in the rules file and pass --rules"
    fixed = write_rules(tmp_path, rules_text().replace('  "root",\n', '  "root",\n  "pkg",\n  "pkg (test)",\n'))
    (tmp_path / "stubs").mkdir(exist_ok=True)
    shutil.copy2(FIXTURE / "stub_scanner.py", tmp_path / "stubs" / "stub_scanner.py")
    shutil.copy2(FIXTURE / "stub_scanner_rules.json", tmp_path / "stubs" / "stub_scanner_rules.json")
    declared = write_rules(tmp_path, rules_text().replace('  "root",\n', '  "root",\n  "pkg",\n  "pkg (test)",\n').replace("@PYTHON@", sys.executable).replace("@STUB_SCANNER@", str(tmp_path / "stubs" / "stub_scanner.py")).replace("@STUB_RULES@", str(tmp_path / "stubs" / "stub_scanner_rules.json")))
    done = moved(pkg, review, "--rules", declared)
    assert done.rc == 0, done.out + done.err
    assert (review.state / "rules.toml").read_bytes() == declared.read_bytes(), "the new rules are installed with the move"
    assert review.ledger.read().rules_sha256 == pkg.rules.load_rules(declared).sha256
    assert review.ledger.read().rules_problem == ""
    assert "pkg" in review.ledger.read().zones and "app (test)" in review.ledger.read().zones
    view = ask(pkg, review, "--json", "status").document()
    assert view["rules"]["sha256"] == pkg.rules.load_rules(declared).sha256


# --- decisions: the closures, the disputes, and the three commands on a zone ---


def with_findings(pkg, tmp_path: Path, severities=("P0", "P1", "P2", "P3")) -> SimpleNamespace:
    """A reviewed ledger with one open finding of each severity, in app."""
    review = reviewed(pkg, tmp_path)
    with review.ledger.transaction("instrument") as tx:
        for number, severity in enumerate(severities, start=1):
            tx.append("finding_opened", review.ev.finding(f"F-{number}", "w1-r-security-1", zone="app", severity=severity))
    return review


def decide(pkg, review: SimpleNamespace, *args: object) -> SimpleNamespace:
    return ask(pkg, review, "decisions", *args)


def last_event(review: SimpleNamespace) -> dict:
    return read_document(review.state)["events"][-1]


def refusal(done: SimpleNamespace, line: str) -> None:
    assert done.rc == 1 and done.lines[0] == line, done.out
    assert done.lines[-1].startswith("state ")


def test_decisions_lists_the_register_and_takes_one_action_per_call(pkg, tmp_path):
    review = with_findings(pkg, tmp_path)
    done = decide(pkg, review)
    assert done.rc == 0 and done.err == "", done.out + done.err
    assert done.lines[:5] == [
        "findings 4 (4 open, 0 closed)",
        "  F-1  P0  open   F-1: a blocked writer is never drained   — app   (security P, w1-r-security-1)",
        "  F-2  P1  open   F-2: a blocked writer is never drained   — app   (security P, w1-r-security-1)",
        "  F-3  P2  open   F-3: a blocked writer is never drained   — app   (security P, w1-r-security-1)",
        "  F-4  P3  open   F-4: a blocked writer is never drained   — app   (security P, w1-r-security-1)",
    ] and done.lines[5:] == ["closures: none", f"state {review.state}"], done.out
    document = ask(pkg, review, "--json", "decisions").document()
    assert [item["id"] for item in document["findings"]] == ["F-1", "F-2", "F-3", "F-4"]
    assert document["findings"][0]["state"] == "open" and document["findings"][0]["closure"] is None
    assert document["closures"] == [] and document["disputes_open"] == []
    before = (review.state / "ledger.json").read_bytes()
    for args, line in [
        (("--evidence", "stray"), "usage: an evidence, a commit, an authority, a reason, an outcome or a reference stands only with an action"),
        (("--refute", "F-1", "--accept", "F-2", "--evidence", "x"), "usage: one action per call — got --refute, --accept"),
        (("--refute", "F-1", "--commit", "a" * 40, "--evidence", "x"), "usage: --commit stands with --fix, not with --refute"),
        (("--fix", "F-1", "--commit", "a" * 40, "--evidence", "x", "--authority", "owner"), "usage: --authority stands with --accept, not with --fix"),
        (("--settle", "D-1", "--outcome", "upheld", "--evidence", "x"), "usage: --evidence stands with --refute or --accept or --fix, not with --settle"),
    ]:
        usage = decide(pkg, review, *args)
        assert usage.rc == 2 and f"usage: {line.split('usage: ', 1)[1]}" in usage.out, (args, usage.out)
    assert (review.state / "ledger.json").read_bytes() == before


def test_a_refutation_needs_its_evidence_and_closes_the_finding(pkg, tmp_path):
    review = with_findings(pkg, tmp_path)
    refusal(decide(pkg, review, "--refute", "F-9", "--evidence", "x"), "UNKNOWN-FINDING: F-9 is not a finding of the ledger")
    refusal(decide(pkg, review, "--refute", "F-1"), "EVIDENCE-MISSING: the evidence of the refutation is required and must not be blank")
    refusal(decide(pkg, review, "--refute", "F-1", "--evidence", "   "), "EVIDENCE-MISSING: the evidence of the refutation is required and must not be blank")
    assert events_of(read_document(review.state))[-1][0] == "finding_opened", "a refused decision writes nothing"
    done = decide(pkg, review, "--refute", "F-1", "--evidence", " app/a.go:8 — the index is checked by the caller ")
    assert done.rc == 0, done.out + done.err
    assert done.lines == [
        "D-1 recorded: F-1 refuted — the proof stands with the Tech Lead — by GCW: Tech Lead",
        "evidence: app/a.go:8 — the index is checked by the caller",
        f"state {review.state}",
    ], done.out
    event = last_event(review)
    assert event["kind"] == "decision_recorded" and event["actor"] == "tech-lead"
    assert event["seq"] == len(read_document(review.state)["events"]), "it is the last event of the chain"
    assert event["data"] == {
        "id": {"origin": "instrument", "value": "D-1"},
        "finding": {"origin": "instrument", "value": "F-1"},
        "outcome": {"origin": "reported", "value": "refuted"},
        "severity": {"origin": "instrument", "value": "P0"},
        "authority": {"origin": "reported", "value": "tech-lead"},
        "evidence": {"origin": "reported", "value": "app/a.go:8 — the index is checked by the caller"},
        "by": {"origin": "reported", "value": "GCW: Tech Lead"},
    }, event["data"]
    refusal(decide(pkg, review, "--refute", "F-1", "--evidence", "again"), "FINDING-NOT-OPEN: F-1 is closed by D-1 (refuted); dispute that closure to reopen it")
    verdict = ask(pkg, review, "verdict")
    assert verdict.rc == 1 and "C4 finding open: F-1 " not in verdict.out, "a refutation is a live closure"
    assert "C4 finding open: F-2 " in verdict.out, "the other findings are still open"
    assert verdict.lines[-3] == "  D-1  F-1  P0  refuted  authority tech-lead  by GCW: Tech Lead"


def test_risk_acceptance_follows_the_authority_of_the_severity(pkg, tmp_path):
    review = with_findings(pkg, tmp_path, severities=("P0", "P1", "P2", "P3", "P3", "P3"))
    before = (review.state / "ledger.json").read_bytes()
    table = [
        ("F-1", "P0", "tech-lead", False),
        ("F-1", "P0", "archcom", False),
        ("F-2", "P1", "archcom", False),
        ("F-3", "P2", "tech-lead", False),
        ("F-3", "P2", "archcom", True),
        ("F-4", "P3", "tech-lead", True),
        ("F-5", "P3", "archcom", True),
        ("F-6", "P3", "owner", True),
        ("F-2", "P1", "owner", True),
        ("F-1", "P0", "owner", True),
    ]
    for finding, severity, authority, allowed in table:
        done = decide(pkg, review, "--accept", finding, "--authority", authority, "--evidence", f"card cascade-fullproject, {authority}, 2026-12-0{len(authority)}")
        if allowed:
            assert done.rc == 0 and done.lines[0] == f"D-{done.lines[0].split()[0][2:]} recorded: {finding} {severity}: risk accepted by {dict(owner='the owner', archcom='the Architectural Committee', **{'tech-lead': 'the Tech Lead'})[authority]} — by GCW: Tech Lead", done.out
        else:
            who = {"owner": "the owner", "archcom": "the Architectural Committee", "tech-lead": "the Tech Lead"}
            expected = {"P0": "the owner", "P1": "the owner", "P2": "the owner or the Architectural Committee"}[severity]
            refusal(done, f"AUTHORITY: {finding} is {severity}: its risk is accepted by {expected}, not by {who[authority]}")
    assert (review.state / "ledger.json").read_bytes() != before
    assert [item["id"] for item in ask(pkg, review, "--json", "decisions").document()["closures"]] == ["D-1", "D-2", "D-3", "D-4", "D-5", "D-6"]
    ctx = review.ledger.read()
    assert sorted((item.finding, item.authority) for item in ctx.decisions) == [
        ("F-1", "owner"), ("F-2", "owner"), ("F-3", "archcom"), ("F-4", "tech-lead"), ("F-5", "archcom"), ("F-6", "owner"),
    ]
    assert all(item.outcome == "risk_accepted" for item in ctx.decisions) and ctx.open_findings() == ()
    empty = with_findings(pkg, tmp_path / "empty")
    refusal(decide(pkg, empty, "--accept", "F-1", "--evidence", "x"), "AUTHORITY: --accept names no authority for F-1 (P0)")
    refusal(decide(pkg, empty, "--accept", "F-1", "--authority", "owner"), "EVIDENCE-MISSING: the evidence of the acceptance — whose word, where is required and must not be blank")
    assert events_of(read_document(empty.state))[-1][0] == "finding_opened"


def test_a_fix_must_lie_in_the_reviewed_history_of_the_pin(pkg, tmp_path):
    review = with_findings(pkg, tmp_path)
    refusal(decide(pkg, review, "--fix", "F-1", "--evidence", "red at the pin, green after"), "COMMIT-MISSING: --fix names the commit of the fix with --commit")
    refusal(decide(pkg, review, "--fix", "F-1", "--commit", "1" * 40), "EVIDENCE-MISSING: the evidence of the fix is required and must not be blank")
    (review.repo / "app" / "a.go").write_text("package app\n\nfunc Add(a, b int) int { return a + b }\n", encoding="utf-8")
    fix = commit_all(review.repo, "the fix of F-1")
    before = (review.state / "ledger.json").read_bytes()
    refusal(
        decide(pkg, review, "--fix", "F-1", "--commit", fix[:7], "--evidence", "red at the pin, green after"),
        f"FIX-NOT-IN-PIN: {fix[:12]} is not in the reviewed history up to the pin {review.pin[:12]}: move the pin past the fix (diff), then repeat",
    )
    assert (review.state / "ledger.json").read_bytes() == before, "nothing is written"
    assert moved(pkg, review).rc == 0
    done = decide(pkg, review, "--fix", "F-1", "--commit", fix[:7], "--evidence", "red at the pin, green after; mutation 2/2")
    assert done.rc == 0 and done.lines[:2] == [
        f"D-1 recorded: F-1 P0: fixed in {fix[:12]} — by GCW: Tech Lead",
        "evidence: red at the pin, green after; mutation 2/2",
    ], done.out
    event = last_event(review)
    data = {key: pair["value"] for key, pair in event["data"].items()}
    assert data["outcome"] == "fixed" and data["commit"] == fix and "authority" not in data, "a fix carries its commit and no authority"
    assert event["data"]["commit"]["origin"] == "instrument" and event["data"]["outcome"]["origin"] == "reported"
    verdict = ask(pkg, review, "verdict")
    assert verdict.lines[-3] == f"  D-1  F-1  P0  fixed  commit {fix[:12]}  by GCW: Tech Lead", "its own outcome, never folded into refuted"
    assert "refuted" not in verdict.out and "risk_accepted" not in verdict.out
    # a commit that exists and is not in the history of the pin, and one that is no commit
    later = commit_all(review.repo, "after the fix")
    refusal(
        decide(pkg, review, "--fix", "F-2", "--commit", later, "--evidence", "x"),
        f"FIX-NOT-IN-PIN: {later[:12]} is not in the reviewed history up to the pin {fix[:12]}: move the pin past the fix (diff), then repeat",
    )
    refusal(decide(pkg, review, "--fix", "F-2", "--commit", "no-such-commit", "--evidence", "x"), f"FIX-NOT-A-COMMIT: 'no-such-commit' is not a commit of {review.repo}")
    # the fix is looked up in the repository that was named, never assumed to be this one
    other = make_repo(tmp_path / "other")
    stray = run_tool(pkg.tool, "--repo", other, "--state", review.state, "decisions", "--fix", "F-2", "--commit", fix[:7], "--evidence", "x")
    refusal(stray, f"FIX-NOT-A-COMMIT: '{fix[:7]}' is not a commit of {other}")
    nowhere = run_tool(pkg.tool, "--repo", tmp_path / "nowhere", "--state", review.state, "decisions", "--fix", "F-2", "--commit", fix[:7], "--evidence", "x")
    assert nowhere.rc == 2 and nowhere.lines[0] == f"usage: --fix reads the history of the repository: {tmp_path / 'nowhere'} is not inside a git repository"
    assert [item.id for item in review.ledger.read().decisions] == ["D-1"]


def test_a_closure_can_be_disputed_and_the_dispute_settled(pkg, tmp_path):
    review = with_findings(pkg, tmp_path)
    for finding in ("F-1", "F-2", "F-3"):
        assert decide(pkg, review, "--refute", finding, "--evidence", "the quote is exact").rc == 0
    assert decide(pkg, review, "--accept", "F-4", "--authority", "tech-lead", "--evidence", "the Tech Lead's word").rc == 0
    assert "convergence floor unmet" in ask(pkg, review, "verdict").out, "every finding closed: the floor is the one reason left"
    refusal(decide(pkg, review, "--dispute", "D-9", "--reason", "x"), "UNKNOWN-DECISION: D-9 is not a decision of the ledger")
    refusal(decide(pkg, review, "--dispute", "D-1"), "REASON-MISSING: the reason of the dispute is required and must not be blank")
    disputed = decide(pkg, review, "--dispute", "D-1", "--reason", "the quote is out of context")
    assert disputed.rc == 0 and disputed.lines[0] == "dispute recorded on D-1 (F-1, refuted) — GCW: Tech Lead: the quote is out of context"
    assert last_event(review)["kind"] == "decision_disputed" and last_event(review)["actor"] == "tech-lead"
    assert [code for code, holds in evaluated(pkg, review).conditions.items() if not holds] == ["C5"]
    verdict = ask(pkg, review, "verdict")
    assert verdict.rc == 1 and "C5 dispute open: D-1" in verdict.lines
    assert "    dispute open — GCW: Tech Lead: the quote is out of context" in verdict.lines
    refusal(decide(pkg, review, "--settle", "D-4", "--outcome", "upheld", "--reference", "x"), "NO-DISPUTE: D-4 carries no open dispute")
    refusal(decide(pkg, review, "--settle", "D-1"), "OUTCOME-MISSING: --settle names the outcome with --outcome upheld|reverted")
    refusal(decide(pkg, review, "--settle", "D-1", "--outcome", "upheld"), "REFERENCE-MISSING: the reference of the settlement — whose word, where is required and must not be blank")
    upheld = decide(pkg, review, "--settle", "D-1", "--outcome", "upheld", "--reference", "owner's comment, 2026-12-03")
    assert upheld.rc == 0 and upheld.lines[0] == "D-1 settled upheld — GCW: Tech Lead, owner's comment, 2026-12-03: the closure stands"
    assert "convergence floor unmet" in ask(pkg, review, "verdict").out, "no open dispute, no open finding: the floor is the one reason left"
    assert decide(pkg, review, "--dispute", "D-1", "--reason", "new evidence").rc == 0
    reverted = decide(pkg, review, "--settle", "D-1", "--outcome", "reverted", "--reference", "owner, 2026-12-04")
    assert reverted.rc == 0 and reverted.lines[0] == "D-1 settled reverted — GCW: Tech Lead, owner, 2026-12-04: F-1 is open again"
    assert [item.id for item in review.ledger.read().open_findings()] == ["F-1"]
    refusal(decide(pkg, review, "--dispute", "D-1", "--reason", "again"), "DECISION-REVERTED: D-1 was reverted: F-1 is open again")
    again = decide(pkg, review, "--refute", "F-1", "--evidence", "a second look, the same quote")
    assert again.rc == 0 and again.lines[0].startswith("D-5 recorded: F-1 refuted"), "an id is never reused"


def test_defer_undefer_and_reopen_act_on_a_zone(pkg, tmp_path):
    review = reviewed(pkg, tmp_path)
    zone = ("--zone", "app")
    refusal(ask(pkg, review, "defer", "--zone", "nope", "--reason", "x", "--until", "2999-01-01", "--who", "w"), "UNKNOWN-ZONE: nope is not a zone of the ledger's table")
    refusal(ask(pkg, review, "defer", *zone, "--until", "2999-01-01", "--who", "w"), "REASON-MISSING: the reason of the defer is required and must not be blank")
    refusal(ask(pkg, review, "defer", *zone, "--reason", "x", "--who", "w"), "BAD-DATE: --until is a date YYYY-MM-DD — got None")
    refusal(ask(pkg, review, "defer", *zone, "--reason", "x", "--until", "2999-02-30", "--who", "w"), "BAD-DATE: '2999-02-30' is not a calendar date")
    today = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).date().isoformat()
    # The prefix only: a UTC-midnight flip between this process's "today"
    # and the tool's must not flake the exact date strings (QA-2).
    past = ask(pkg, review, "defer", *zone, "--reason", "x", "--until", today, "--who", "w")
    assert past.rc == 1 and past.lines[0].startswith("DATE-PAST: the deadline "), past.out
    refusal(ask(pkg, review, "defer", *zone, "--reason", "x", "--until", "2999-12-10"), "WHO-MISSING: who deferred the zone (--who) is required and must not be blank")
    assert last_event(review)["kind"] == "run_closed", "a refused defer writes nothing"
    deferred = ask(pkg, review, "defer", *zone, "--reason", "waiting for #412", "--until", "2999-12-10", "--who", "GCW: Tech Lead")
    assert deferred.rc == 0 and deferred.lines[:2] == [
        "zone app deferred until 2999-12-10 by GCW: Tech Lead — waiting for #412",
        "it counts as uncovered until it is undeferred",
    ], deferred.out
    event = last_event(review)
    assert event["kind"] == "zone_deferred" and event["actor"] == "tech-lead"
    assert {key: (pair["origin"], pair["value"]) for key, pair in event["data"].items()} == {
        "zone": ("instrument", "app"),
        "reason": ("reported", "waiting for #412"),
        "until": ("reported", "2999-12-10"),
        "who": ("reported", "GCW: Tech Lead"),
    }
    assert evaluated(pkg, review).failed == ("C2", "C7")
    refusal(ask(pkg, review, "defer", *zone, "--reason", "x", "--until", "2999-12-11", "--who", "w"), "ALREADY-DEFERRED: app is deferred until 2999-12-10 already: undefer it first")
    refusal(ask(pkg, review, "undefer", "--zone", "lib", "--reason", "x"), "NO-DEFER: lib is not deferred")
    refusal(ask(pkg, review, "undefer", *zone), "REASON-MISSING: the reason the defer ends is required and must not be blank")
    undeferred = ask(pkg, review, "undefer", *zone, "--reason", "#412 merged")
    assert undeferred.rc == 0 and undeferred.lines[0] == "zone app undeferred (it was deferred until 2999-12-10) — #412 merged"
    assert evaluated(pkg, review).failed == (), "its looks count again"
    refusal(ask(pkg, review, "reopen", "--zone", "nope", "--reason", "x"), "UNKNOWN-ZONE: nope is not a zone of the ledger's table")
    refusal(ask(pkg, review, "reopen", *zone), "REASON-MISSING: the reason of the reopen is required and must not be blank")
    refusal(ask(pkg, review, "reopen", *zone, "--reason", "x", "--from-finding", "F-9"), "UNKNOWN-FINDING: F-9 is not a finding of the ledger")
    with review.ledger.transaction("instrument") as tx:
        tx.append("finding_opened", review.ev.finding("F-1", "w1-r-security-1", zone="app/b"))
    reopened = ask(pkg, review, "reopen", *zone, "--reason", "a finding touched it", "--from-finding", "F-1")
    assert reopened.rc == 0 and reopened.lines[:2] == [
        "zone app reopened — a finding touched it — from finding F-1",
        "its credited looks stop counting: the zone is read again",
    ], reopened.out
    data = {key: pair["value"] for key, pair in last_event(review)["data"].items()}
    assert last_event(review)["kind"] == "zone_reopened" and data == {"zone": "app", "reason": "a finding touched it", "from_finding": "F-1"}
    ctx = review.ledger.read()
    assert ctx.coverage("app")[("security", "R")] == 0 and ctx.coverage("app (test)")[("security", "R")] == 3
    result = evaluated(pkg, review)
    uncovered = {" ".join(line.split()[2:-3]) for line in result.reasons if line.startswith("C2 uncovered: app ")}
    assert uncovered == {"app"} and result.failed == ("C2", "C4"), "app is to read again; and the finding that reopened it is open"
    assert ctx.zones["app"].voided_seq == ctx.last_seq


def test_defer_refuses_non_ascii_digits_in_the_date_and_the_envelope_time(pkg, tmp_path):
    """CASC-13-2 (CWE-20 hardening): the date regexes match ASCII digits
    only — ``\\d`` also matches the Unicode Nd digits (a full-width ``２``),
    and both date surfaces must refuse it at the SHAPE branch, the first
    message, never let a non-ASCII date pass the shape check. Three lines
    carry the class: the defer command (decisions._DATE), the ledger's
    schema (ledger._DATE), and the envelope's time field (ledger._TIME).
    Mutation check: revert decisions._DATE to
    ``\\d`` and the command refusal becomes the calendar-branch BAD-DATE
    message; revert the ledger's _DATE and the crafted record falls to the
    strptime backstop ("is not a calendar date"); revert ledger._TIME to
    ``\\d`` and the crafted event below verifies clean. Any of the three
    turns this red."""
    review = reviewed(pkg, tmp_path)
    zone = ("--zone", "app")
    refusal(
        ask(pkg, review, "defer", *zone, "--reason", "x", "--until", "２９９９-０１-０１", "--who", "w"),
        "BAD-DATE: --until is a date YYYY-MM-DD — got '２９９９-０１-０１'",
    )
    # The ledger boundary (SEC-11-1: the ledger is cross-boundary data):
    # a crafted zone_deferred carrying full-width digits refuses at the
    # schema, on the same ASCII-only class.
    with pytest.raises(pkg.ledger.LedgerError) as info:
        with review.ledger.transaction("instrument") as tx:
            tx.append(
                "zone_deferred",
                {
                    "zone": review.ev.i("app"),
                    "reason": review.ev.r("x"),
                    "until": review.ev.r("２９９９-０１-０１"),
                    "who": review.ev.r("w"),
                },
            )
    assert info.value.code == "SCHEMA"
    assert "must be a date YYYY-MM-DD" in info.value.detail
    # The envelope's time field is on the same ASCII-only class: a crafted
    # event whose time carries full-width digits refuses at the schema,
    # naming the time field — the chain is re-signed, so the time SHAPE is
    # the only defect (the mirror of the _DATE/--until pair above).
    document = read_document(review.state)
    last = document["events"][-1]
    last["time"] = "２０２６-１１-２４T10:00:00Z"
    last["hash"] = pkg.ledger.event_hash(
        last["prev"], last["seq"], last["kind"], last["time"], last["actor"], last["data"]
    )
    write_document(review.state, document)
    with pytest.raises(pkg.ledger.LedgerError) as info:
        review.ledger.read()
    assert info.value.code == "SCHEMA"
    assert "time must be RFC 3339 UTC (YYYY-MM-DDTHH:MM:SSZ)" in info.value.detail


def test_only_decisions_writes_a_closure(pkg):
    """No code path but decisions.py appends decision_recorded, decision_disputed
    or decision_settled: a leg cannot close a finding, whatever it runs."""
    import re

    writers: dict[str, int] = {}
    for module in sorted((pkg.tool / "gcw_cascade").glob("*.py")):
        source = module.read_text(encoding="utf-8")
        found = re.findall(r'append\(\s*"(decision_recorded|decision_disputed|decision_settled)"', source)
        if found:
            writers[module.name] = len(found)
    assert writers == {"decisions.py": 5}, writers
    ledger_source = (pkg.tool / "gcw_cascade" / "ledger.py").read_text(encoding="utf-8")
    assert '_TECH_LEAD_ONLY = frozenset({"decision_recorded", "decision_disputed", "decision_settled"})' in ledger_source


# --- the command line ---


def test_the_dispatch_table_covers_every_subcommand_of_step_1(pkg):
    assert tuple(pkg.gcw.cli.COMMANDS) == STEP1_COMMANDS
    help_text = run_tool(pkg.tool, "--help").out
    for name in STEP1_COMMANDS:
        assert f" {name} " in help_text.replace("\n", " \n "), name
    for name in STEP1_COMMANDS:
        step = run_tool(pkg.tool, name, "--help")
        assert step.rc == 0 and f"usage: gcw-cascade {name}" in step.out
        version = run_tool(pkg.tool, name, "--version")
        assert version.rc == 0 and version.lines[0] == "gcw-cascade 0.1.0"
        assert version.lines[1].startswith(f"python {sys.version.split()[0]} ")
    entry = run_tool(pkg.tool, "--version")
    assert entry.rc == 0 and entry.lines == ["gcw-cascade 0.1.0", version.lines[1]]


def test_the_merged_tree_carries_every_lane_a2_module(pkg):
    """The lanes are merged: what lane A1's branch refused as NOT-BUILT, the
    union tree resolves to a live handler through the lazy dispatch."""
    for name in A2_COMMANDS:
        module_name, function_name = pkg.gcw.cli.COMMANDS[name]
        handler = pkg.gcw.cli._handler(name)
        assert handler is not None, f"{name}: gcw_cascade.{module_name} missing"
        assert handler.__name__ == function_name, (name, handler.__name__)
    for name in pkg.gcw.cli.COMMANDS:
        assert pkg.gcw.cli._handler(name) is not None, name


def test_global_options_stand_before_the_subcommand(pkg):
    assert run_tool(pkg.tool, "zones", "--json").rc == 2
    assert run_tool(pkg.tool, "--json", "--state", pkg.root / "s", "zones", "--format", "yaml").rc == 2
    assert run_tool(pkg.tool).rc == 2
    assert run_tool(pkg.tool, "zones", "--pin").rc == 2


def test_a_usage_error_exits_2_before_any_command_runs(pkg):
    """An argparse error names no command, so it prints no state line."""
    stray = run_tool(pkg.tool, "--state", pkg.root / "s", "nosuchcommand")
    assert stray.rc == 2 and stray.out == "" and "usage: gcw-cascade" in stray.err and stray.state == ""
    assert run_tool(pkg.tool, "--help").rc == 0


# --- the bytecode rule, last ---


def test_a_stray_pyc_in_one_of_two_copies_makes_the_hub_index_refuse(pkg, tmp_path):
    """The refusal the bytecode rule guards against (design section 4.9).

    The hub index takes every regular file of a carrier and compares the
    whole-directory digest of the first carrier of a (kind, id) with the
    next: one stray ``.pyc`` in one of two byte-identical copies of the
    skill and the index refuses with NAME_DUP. The rule is a TEMP
    work-around (CR-019) until the hub excludes bytecode itself.
    """
    with no_bytecode():
        from installer.errors import NAME_DUP, InstallerError
        from installer.index import build_index

    source = tmp_path / "src"
    shutil.copytree(ROOT / "tests" / "fixtures" / "hub_f1" / "sourcetree", source)
    first = source / "plugins" / "gcw-alpha" / "skills" / "cascade-review"
    first.mkdir(parents=True)
    (first / "SKILL.md").write_text(
        "---\nname: cascade-review\ndescription: Fixture skill body for cascade-review.\n"
        "user-invocable: false\nversion: 0.1.0\n---\n\n# cascade-review\n",
        encoding="utf-8",
    )
    shutil.copytree(CARRIER, first / "tool")  # a copy, never the carrier itself
    second = source / "plugins" / "gcw-beta" / "skills" / "cascade-review"
    shutil.copytree(first, second)
    legal = build_index(source)
    assert legal.skill("cascade-review").carriers == [
        "plugins/gcw-alpha/skills/cascade-review",
        "plugins/gcw-beta/skills/cascade-review",
    ], "byte-identical copies are legal"
    stray = second / "tool" / "gcw_cascade" / "__pycache__" / "ledger.cpython-312.pyc"
    stray.parent.mkdir()
    stray.write_bytes(b"\x00stray bytecode")
    try:
        with pytest.raises(InstallerError) as info:
            build_index(source)
        message = info.value.message
        assert info.value.code == NAME_DUP and "cascade-review" in message, message
        assert "gcw-alpha/skills/cascade-review" in message and "gcw-beta/skills/cascade-review" in message, message
        # the instrument sees the same stray: the digest of tool/** is what it records at init
        before = pkg.ledger.tool_identity(first / "tool" / "gcw_cascade.py")
        after = pkg.ledger.tool_identity(second / "tool" / "gcw_cascade.py")
        assert before.digest != after.digest
    finally:
        shutil.rmtree(stray.parent)  # the seeded stray never outlives the test
    assert len(build_index(source).skill("cascade-review").carriers) == 2
    assert not list(tmp_path.rglob("*.pyc")) and not list(tmp_path.rglob("__pycache__"))


def test_no_bytecode_under_the_carriers_and_the_test_directories(pkg):
    assert USED_TMP, "the temp sweep must run over the directories this suite used — an empty list passes vacuously (QA-3)"
    for directory in (ROOT / "skills", ROOT / "plugins"):
        strays = [str(path) for path in directory.rglob("__pycache__")]
        strays += [str(path) for path in directory.rglob("*.pyc") if "__pycache__" not in path.parts]
        assert not strays, strays
    for directory in USED_TMP:
        strays = [str(path) for path in directory.rglob("*.pyc")]
        assert not strays, strays

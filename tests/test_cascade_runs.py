"""Tests of the gcw-cascade run layer, lane A2: open, close, attest, probe, export.

Bytecode rule (design section 4.9): nothing here imports the package from the
carrier. The ``pkg`` fixture copies ``tool/`` into the test's ``tmp_path``;
``run_tool`` runs the entry as a process, ``python3 -I -B <tmp>/tool/
gcw_cascade.py``. ``sys.executable`` runs every child with
``PYTHONDONTWRITEBYTECODE=1``.

The ledger of a test state is created through the ledger API, the same way
tests/test_cascade_ledger.py builds its synthetic states (``init`` reads a
repository root; the API needs only the state directory). The reference set
of the skill is authored into the tmp copy of ``tool/``: lane B's three
contract files when their worktree carries them (read-only), a minimal
embedded fallback otherwise. ``gcw_cascade/secrets.py`` is the carrier's
real module — scan, version and the masking helpers (design §4.2); the tmp
copy never carries a test double (the substitution era ended, QA F-1; the
dead double text is deleted, wave 9 Q9-4).

The last test of the module asserts no bytecode anywhere (section 4.9).
"""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CARRIER = ROOT / "plugins" / "gcw-cascade" / "skills" / "cascade-review" / "tool"
FIXTURE = ROOT / "tests" / "fixtures" / "cascade_mini"
#: The real contract files of the tree under test (post-merge these live
#: in-repo; the fixture builder prefers them and falls back otherwise).
LANE_B_REFERENCES = (
    ROOT / "plugins/gcw-cascade/skills/cascade-review/references"
)
#: The tool of the tree under test: an A1-only checkout asserts NOT-BUILT,
#: a merged checkout carries the A2 modules and the probe test skips.
LANE_A1_TOOL = CARRIER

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

#: Every temporary directory this module created — the last test asserts
#: that none of them, and no carrier, holds bytecode.
USED_TMP: list[Path] = []


def d(tag: str) -> str:
    return "sha256:" + hashlib.sha256(tag.encode("utf-8")).hexdigest()


# --- the embedded fallback of the reference set (lane B's files win) ---

LEG_BRIEF_FALLBACK = """<!-- gcw-cascade:notes -->
Test fallback of leg-brief.md; the real template is lane B's.
<!-- gcw-cascade:pointer -->
Cascade run {{RUN_ID}}: leg {{LEG}}, pass {{PASS}}, wave {{WAVE}}; brief {{BRIEF}}.
Worktree {{TREE}} — never cd into it. Write only into {{RUN_DIR}}.
Final message: verdict line, then {{RUN_DIR}}/report.md.
<!-- gcw-cascade:pointer-end -->
<!-- gcw-cascade:brief -->
# Brief {{RUN_ID}}

You are {{LEG}} of pass {{PASS}} in wave {{WAVE}}, pack {{PACK}} of {{PROJECT}} at {{PIN}}.
Model {{MODEL}}; python {{PYTHON}}; tool {{TOOL}}; repo {{REPO}}; state {{STATE}}.
Cores {{CORES}}, memory {{MEMORY_GB}} GB, probes match {{PROBE_PATTERN}}.
Findings start at F-{{FINDING_NEXT}}; zones done: {{ZONES_DONE}}.

## Zones
{{ZONES}}
## Aspect
{{ASPECT}}
{{ASVS_L2}}
## Pass kinds
{{PASS_KINDS}}
## Matrix
{{SCENARIO_MATRIX}}
## Catalogue
{{CATALOGUE}}
## Report
{{REPORT_FORMAT}}
## Findings
{{FINDINGS_FORMAT}}
## Stacks
{{STACK_PROFILES}}
## Decided
{{DECIDED}}
"""

REPORT_FORMAT_FALLBACK = """<!-- gcw-cascade:notes -->
Test fallback of report-format.md; the real template is lane B's.
<!-- gcw-cascade:brief -->
# Report format

coverage.tsv: one row per zone, four TAB fields: zone, READ/TOTAL, status, notes.
report.md: first line the verdict, last line <!-- gcw-cascade:end run=RUN -->.
"""

FINDINGS_FORMAT_FALLBACK = """<!-- gcw-cascade:notes -->
Test fallback of findings-format.md; the real template is lane B's.
<!-- gcw-cascade:brief -->
# Findings format

A block starts at `## F-n`; fields severity, title, zone, file, line, class,
mechanism, scenario, proof, confidence, fix, same_pattern_elsewhere, duplicate.
"""

LEG_FALLBACK = """# {leg} aspect

Ask the {leg} questions of every component; report what does not hold.
"""

MATRIX_FALLBACK = "# Situation matrix\n\nEvery stateful component goes through every situation.\n"
PASS_KINDS_FALLBACK = "# Pass kinds\n\nR reads, P probes, V verifies independently.\n"
STACK_GO_FALLBACK = "# go stack\n\nUse the pinned toolchain; vet and vet's race detector apply.\n"

# --- process and repository helpers (the idioms of test_cascade_ledger) ---


@contextmanager
def no_bytecode():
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
        modules = {}
        for name in ("cli", "ledger", "rules", "gitutil", "brief", "runs_open", "runs_close", "attest", "probe", "export"):
            modules[name] = importlib.import_module(f"gcw_cascade.{name}")
        yield SimpleNamespace(root=tmp_path, tool=tool, gcw=package, **modules)
    finally:
        sys.path.remove(str(tool))
        for name in [name for name in sys.modules if name.split(".")[0] == "gcw_cascade"]:
            del sys.modules[name]
        sys.modules.update(saved)
        sys.dont_write_bytecode = before


def run_tool(tool: Path, *args: object) -> SimpleNamespace:
    command = [sys.executable, "-I", "-B", str(tool / "gcw_cascade.py"), *(str(arg) for arg in args)]
    done = subprocess.run(command, capture_output=True, text=True, env=ENV, cwd=str(ROOT), timeout=240)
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
            "git", "-C", str(repo),
            "-c", "core.hooksPath=/dev/null",
            "-c", "commit.gpgsign=false",
            "-c", "user.name=Cascade Test",
            "-c", "user.email=cascade@example.invalid",
            *args,
        ],
        capture_output=True, text=True, env=ENV, check=False,
    )
    if check and done.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {done.stderr}")
    return done


def make_repo(path: Path) -> tuple[Path, str]:
    """The synthetic repository of the fixture, one commit on ``main``."""
    USED_TMP.append(path)
    repo = path / "repo"
    tree = FIXTURE / "tree"

    def skip_stray(directory: str, names: list[str]) -> list[str]:
        if Path(directory).resolve() == tree.resolve():
            return ["stray"]
        return []

    shutil.copytree(tree, repo, ignore=skip_stray)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", "base")
    return repo, git(repo, "rev-parse", "HEAD").stdout.strip()


def install_rules(state: Path) -> Path:
    """The fixture rules with its placeholders replaced, as ``state/rules.toml``."""
    body = (FIXTURE / "rules.toml").read_text(encoding="utf-8")
    body = body.replace("@PYTHON@", sys.executable)
    body = body.replace("@STUB_SCANNER@", str(FIXTURE / "stub_scanner.py"))
    body = body.replace("@STUB_RULES@", str(FIXTURE / "stub_scanner_rules.json"))
    state.mkdir(parents=True, exist_ok=True)
    path = state / "rules.toml"
    path.write_text(body, encoding="utf-8")
    return path


def install_references(tool: Path, *, owasp: bool = False, without: str | None = None) -> None:
    """The reference set of the tmp tool copy; lane B's contract files win.

    ``without`` removes one file again, for the BRIEF-REF-MISSING test.
    """
    references = tool.parent / "references"  # the skill's references/, beside tool/
    references.mkdir(parents=True, exist_ok=True)
    (references / "legs").mkdir(exist_ok=True)
    three = {
        "leg-brief.md": LEG_BRIEF_FALLBACK,
        "report-format.md": REPORT_FORMAT_FALLBACK,
        "findings-format.md": FINDINGS_FORMAT_FALLBACK,
    }
    for name, fallback in three.items():
        source = LANE_B_REFERENCES / name
        text = source.read_text(encoding="utf-8") if source.is_file() else fallback
        (references / name).write_text(text, encoding="utf-8")
    for leg in ("security", "quality", "design", "docs", "code"):
        (references / "legs" / f"{leg}.md").write_text(LEG_FALLBACK.format(leg=leg), encoding="utf-8")
    (references / "scenario-matrix.md").write_text(MATRIX_FALLBACK, encoding="utf-8")
    (references / "pass-kinds.md").write_text(PASS_KINDS_FALLBACK, encoding="utf-8")
    if owasp:
        # The companion carries the same marker grammar as the contract
        # files; lane B's real file wins when the worktree carries it.
        source = LANE_B_REFERENCES / "owasp-asvs-l2.md"
        if source.is_file():
            shutil.copyfile(source, references / "owasp-asvs-l2.md")
        else:
            (references / "owasp-asvs-l2.md").write_text(
                "<!-- gcw-cascade:notes -->\n"
                "Test companion of owasp-asvs-l2.md; the real file is lane B's.\n"
                "<!-- gcw-cascade:brief -->\n"
                "# OWASP ASVS L2 checklist\n\nV1.1 architectural constraints apply.\n"
                "V2.1 authentication failure surfaces a generic message.\n",
                encoding="utf-8",
            )
    stacks = tool.parent.parent / "stack-profile"  # the skills root's stack-profile/
    stacks.mkdir(parents=True, exist_ok=True)
    (stacks / "go.md").write_text(STACK_GO_FALLBACK, encoding="utf-8")
    if without:
        target = references / without
        if target.exists():
            target.unlink()


def install_secrets_double(tool: Path) -> None:
    """No-op since the substitution era ended (QA F-1): the carrier's real
    ``secrets.py`` is complete and contract-identical (scan + version +
    the masking helpers), so the tmp copy keeps it. The dead double text is
    deleted (wave 9, Q9-4 — its ``version()`` stub called helpers that did
    not exist); the parameter and the call sites stay for the record."""
    return


CATALOGUE = """# Defect classes of cascade_mini

- DC-11 — shared state without synchronisation: who owns the lock?
- DC-12 — missing or bypassed bound: what enforces the limit?
"""

#: Compact web-facing rules for the ASVS companion tests: the class
#: ``root`` (its one file, README.md, is in the pack) declares the flag and
#: the security leg carries its own budget, the shape lane B's ruling
#: names. The production parser knows ``web_facing`` and the per-leg
#: budget tables (rules.py:318,349,356,368) — this body parses as is; the
#: strip helpers below exist only for the variants that must NOT carry the
#: flag or the budget.
WEB_FACING_BODY_TEMPLATE = """\
[[class]]
name = "go"
include = ["**/*.go"]
group = "directory"
test = "**/*_test.go"

[[class]]
name = "docs"
include = ["docs/**"]
group = "one"
title = "docs"

[[class]]
name = "root"
include = ["README.md"]
group = "one"
title = "root"
web_facing = true

[[pack]]
name = "all"
zones = ["app", "app (test)", "app/b", "app/b (test)", "lib", "lib (test)", "(root)", "docs", "root"]

[analyzers]
none_declared_reason = "synthetic fixture: no static analyzer is declared"

[secrets]
argv = [
  "@PYTHON@", "-I", "-B", "@STUB_SCANNER@", "dir",
  "--config", "{config}",
  "--redact",
  "--report-format", "json",
  "--report-path", "{report}",
  "--no-banner",
  "{dir}",
]
version_argv = ["@PYTHON@", "-I", "-B", "@STUB_SCANNER@", "version"]
config = "@STUB_RULES@"

[limits]
max_open = 4
brief_tokens = 13000
cores = 1
memory_gb = 1

[limits.security]
brief_tokens = 31000
"""

_SECURITY_BUDGET_BLOCK = "[limits.security]\nbrief_tokens = 31000\n"
_FACING_LINE = "web_facing = true\n"


def web_facing_body(*, facing: bool = True, security_budget: bool = True) -> str:
    body = (
        WEB_FACING_BODY_TEMPLATE
        .replace("@PYTHON@", sys.executable)
        .replace("@STUB_SCANNER@", str(FIXTURE / "stub_scanner.py"))
        .replace("@STUB_RULES@", str(FIXTURE / "stub_scanner_rules.json"))
    )
    if not facing:
        body = body.replace(_FACING_LINE, "")
    if not security_budget:
        body = body.replace(_SECURITY_BUDGET_BLOCK, "")
    return body


def web_facing_twin(pkg: SimpleNamespace, path: Path, body: str) -> Path:
    """The parseable twin of a web-facing rules body: the flag blocks and
    the per-leg budget table stripped, re-pointed by the caller."""
    twin = path
    twin.write_text(
        body.replace(_FACING_LINE, "").replace(_SECURITY_BUDGET_BLOCK, ""),
        encoding="utf-8",
    )
    return twin


def rules_from_twin(pkg: SimpleNamespace, twin: Path, raw: Path):
    """The Rules object of a web-facing run: frozen-parsed from the raw file.

    The frozen parser has carried ``web_facing`` and the per-leg budget
    tables since the ASVS ruling, so the parseable twin is history: the
    flags now reach the handlers through the frozen objects themselves
    (the parameter keeps the old call sites honest about the two paths).
    """
    return pkg.rules.load_rules(raw)


@pytest.fixture
def pkg_run(pkg: SimpleNamespace) -> SimpleNamespace:
    """The tmp tool copy with the reference set, the stack profile and the double."""
    install_references(pkg.tool)
    install_secrets_double(pkg.tool)
    return pkg


class Ledger:
    """A state directory with a ledger created through the ledger API."""

    def __init__(self, pkg: SimpleNamespace, tmp: Path, *, max_open: int = 4,
                 zones_override: dict | None = None, rules_body: str | None = None,
                 rules_for_init: Path | None = None):
        self.pkg = pkg
        repo, self.pin = make_repo(tmp)
        self.repo = repo
        self.state = tmp / "state"
        self.rules_path = install_rules(self.state)
        if rules_body is not None:
            self.rules_path.write_text(rules_body, encoding="utf-8")
        tool = pkg.ledger.tool_identity(pkg.tool / "gcw_cascade.py")
        self.tool = tool
        ledger = pkg.ledger.open_ledger(self.state, tool=tool, create=True, command="test")
        self.ledger = ledger
        rules = pkg.rules.load_rules(rules_for_init or self.rules_path)
        self.rules = rules
        files = pkg.brief.zone_files(rules, repo, self.pin)
        table: dict[str, str] = {}
        for pack in rules.packs:
            for name in pack.zones:
                table[name] = pkg.gitutil.zone_hash(repo, self.pin, files.get(name, ()))
        if zones_override:
            table.update(zones_override)
        try:
            os.chmod(self.state, 0o700)
        except OSError:
            pass
        config_sha = ""
        if rules.secrets is not None and rules.secrets.config is not None:
            # the same binding the real init records: the digest of the
            # config BYTES, not of the path string
            config_sha = rules.secrets.config_sha256
        data = {
            "schema": pkg.ledger.v("instrument", pkg.ledger.SCHEMA),
            "pin": pkg.ledger.v("instrument", self.pin),
            "rules_sha256": pkg.ledger.v(
                "instrument",
                "sha256:" + hashlib.sha256(self.rules_path.read_bytes()).hexdigest(),
            ),
            "rules_origin": pkg.ledger.v("instrument", "tl"),
            "zones": pkg.ledger.v("instrument", table),
            "zones_non_empty_at_init": pkg.ledger.v(
                "instrument",
                sorted(name for name, digest in table.items() if digest != pkg.ledger.EMPTY_ZONE_HASH),
            ),
            "tool": pkg.ledger.v(
                "instrument", {"path": tool.path, "version": tool.version, "digest": tool.digest}
            ),
            "analyzers": pkg.ledger.v("instrument", []),
            "scanner_config_sha256": pkg.ledger.v("instrument", config_sha),
            "max_open": pkg.ledger.v("instrument", max_open),
        }
        ledger.create(tool, data)
        (self.state / "catalogue.md").write_text(CATALOGUE, encoding="utf-8")

    def open(self, *args: str) -> SimpleNamespace:
        return run_tool(
            self.pkg.tool,
            "--repo", self.repo,
            "--state", self.state,
            "open", *args,
        )

    def read(self) -> SimpleNamespace:
        ctx = self.ledger.read()
        return SimpleNamespace(ctx=ctx, events=self.events())

    def events(self) -> list[tuple[str, dict]]:
        document = json.loads((self.state / "ledger.json").read_text(encoding="utf-8"))
        return [(event["kind"], {k: v["value"] for k, v in event["data"].items()}) for event in document["events"]]

    def ctx_is_open(self, run_id: str) -> bool:
        ctx = self.ledger.read()
        run = ctx.runs.get(run_id)
        return run is not None and run.is_open

    def open_in_process(self, leg: str = "security", pass_kind: str = "R",
                        wave: int = 1, rules=None) -> SimpleNamespace:
        """Drive ``runs_open.open_`` in this process, without the CLI parser.

        The default rules are loaded straight from the run's own rules file
        (F-3): the production parser knows ``web_facing`` and the per-leg
        budget tables (rules.py:318,349,356,368), so the frozen parse is
        the real path — path and sha256 come from the loader itself, no
        re-aiming. A web-facing case that wants a specific Rules object
        passes one explicitly (``rules_from_twin``); the parseable twin
        survives only there.
        """
        if rules is None:
            rules = self.pkg.rules.load_rules(self.rules_path)
        ctx = self.ledger.read()
        session = self.pkg.cli.Session(
            repo=self.repo,
            state=self.state,
            ledger=self.ledger,
            ctx=ctx,
            rules=rules,
            tool=self.tool,
            toplevel=self.repo,
            json=False,
            state_explicit=True,
        )
        ns = SimpleNamespace(wave=wave, **{"pass": pass_kind}, leg=leg, pack="all",
                             model="m (z)", consent="card cascade-fullproject", resume=None)
        rc = self.pkg.runs_open.open_(session, ns)
        return SimpleNamespace(rc=rc, session=session, rules=rules, ctx=ctx)

    def resign(self, *, rules_sha256: str | None = None) -> None:
        """Re-sign the chain after a synthetic edit of the event data."""
        ledger = self.pkg.ledger
        path = self.state / "ledger.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        prev = ledger.GENESIS
        for index, event in enumerate(document["events"], start=1):
            if rules_sha256 and event["kind"] == "ledger_init":
                event["data"]["rules_sha256"]["value"] = rules_sha256
            event["seq"] = index
            event["prev"] = prev
            event["hash"] = ledger.event_hash(
                prev, index, event["kind"], event["time"], event["actor"], event["data"]
            )
            prev = event["hash"]
        path.write_text(json.dumps(document), encoding="utf-8")


@pytest.fixture
def cascade(pkg_run: SimpleNamespace, tmp_path: Path) -> Ledger:
    return Ledger(pkg_run, tmp_path)


# --- fabricating what a leg writes ---


def finding_block(local: int = 1, *, file: str = "app/a.go", line: int = 1, zone: str = "app",
                  severity: str = "P1", klass: str = "DC-11", **drop) -> str:
    """One valid finding block in template order."""
    parts = [
        f"## F-{local}",
        f"severity: {severity}",
        "title: a blocked writer is never drained",
        f"zone: {zone}",
        f"file: {file}",
        f"line: {line}",
        f"class: {klass}",
        "mechanism: the pong writer holds the write lock while parked",
        "scenario: a verified peer that stops reading wedges every call",
        "proof: probes red 3 of 3",
        "confidence: high",
        "fix: bound the outbound direction",
        "same_pattern_elsewhere: none - searched: grep -n 'ch <-' app/",
        "duplicate: none",
    ]
    keep = [part for part in parts if not any(part.startswith(f"{label}:") for label in drop)]
    return "\n".join(keep)


def write_run(state: Path, run_id: str, *, rows: list[str], findings: str = "",
              report: str | None = None) -> Path:
    """The three files a leg writes, fabricated."""
    run_dir = state / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "coverage.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (run_dir / "findings.md").write_text(findings, encoding="utf-8")
    blocks = len(re.findall(r"^#{2,6} F-\d+\s*$", findings, re.M))
    by_severity = {
        severity: len(re.findall(rf"^severity: {severity}\s*$", findings, re.M))
        for severity in ("P0", "P1", "P2", "P3")
    }
    if report is None:
        report = (
            f"FULL COVERAGE, {blocks} findings "
            f"(P0 {by_severity['P0']} / P1 {by_severity['P1']} / P2 {by_severity['P2']} / P3 {by_severity['P3']})\n"
            f"<!-- gcw-cascade:end run={run_id} -->\n"
        )
    (run_dir / "report.md").write_text(report, encoding="utf-8")
    return run_dir


def full_rows(cascade: Ledger, run_id: str, *, skip: dict[str, str] | None = None) -> list[str]:
    """A fully-read row for every zone of the pack (test zones marked probed)."""
    pack = cascade.pkg.brief.pack_view(cascade.rules, cascade.ledger.read(), cascade.repo, "all")
    rows = []
    for zone in pack.zones:
        note = "questions answered" if not zone.test else "probes ran"
        if skip and zone.name in skip:
            rows.append(f"{zone.name}\t{skip[zone.name]}")
            continue
        rows.append(f"{zone.name}\t{len(zone.files)}/{len(zone.files)}\tfully\t{note}")
    return rows


def attest_twice(cascade: Ledger, run_id: str) -> None:
    for _ in range(2):
        done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                        "attest", "--run", run_id)
        assert done.rc == 0, done.out + done.err


def open_run(cascade: Ledger, wave: int = 1, pass_kind: str = "R", leg: str = "security") -> str:
    done = cascade.open(
        "--wave", str(wave), "--pass", pass_kind, "--leg", leg, "--pack", "all",
        "--model", "m (z)", "--consent", "card cascade-fullproject",
    )
    assert done.rc == 0, done.out + done.err
    return f"w{wave}-{pass_kind.lower()}-{leg}-all"


ANALYZER_STUB = '''"""Stub analyzer for the probe tests: JSON hits on stdout."""
import json
import sys

args = sys.argv[1:]
if args and args[0] == "--version":
    print("stub-analyzer 1.0.0")
    sys.exit(0)
hits, code = [], 0
index = 0
while index < len(args):
    if args[index] == "--hits":
        with open(args[index + 1], encoding="utf-8") as handle:
            hits = json.load(handle)
        index += 2
    elif args[index] == "--exit":
        code = int(args[index + 1])
        index += 2
    else:
        index += 1
print(json.dumps(hits))
sys.exit(code)
'''


def install_analyzer(cascade: Ledger, tmp: Path, hits, exit_code: int = 0,
                     baseline=False, report: str = "json") -> None:
    """Swap the rules file to one that declares the stub analyzer.

    ``hits`` is whatever JSON document the stub prints — a list of hits or
    a full analyzer report object (gosec shape, staticcheck lines).
    ``baseline`` is False (no entries), True (one fixed entry) or a list of
    ``(rule, path, line)`` tuples.
    """
    stub = tmp / "stub_analyzer.py"
    stub.write_text(ANALYZER_STUB, encoding="utf-8")
    hits_file = tmp / "hits.json"
    hits_file.write_text(json.dumps(hits), encoding="utf-8")
    entries = ""
    if baseline is True:
        baseline = [("go-vet", "app/a.go", 3)]
    if isinstance(baseline, list):
        entries = "\n".join(
            f'[[baseline]]\nanalyzer = "stub"\nrule = "{rule}"\npath = "{path}"\n'
            f'line = {line}\nreason = "accepted: the test fixture says so"\n'
            for rule, path, line in baseline
        )
    body = cascade.rules_path.read_text(encoding="utf-8")
    body = body.replace(
        '[analyzers]\nnone_declared_reason = "synthetic fixture: no static analyzer is declared"',
        f'''[[analyzer]]
name = "stub"
argv = ["{sys.executable}", "-I", "-B", "{stub}", "--hits", "{hits_file}", "--exit", "{exit_code}"]
version_argv = ["{sys.executable}", "-I", "-B", "{stub}", "--version"]
report = "{report}"

{entries}''',
    )
    cascade.rules_path.write_text(body, encoding="utf-8")
    cascade.resign(rules_sha256="sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest())


def probe(cascade: Ledger, *args: str) -> SimpleNamespace:
    return run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "probe", *args)


# --- open: consent, the brief, the pointer prompt ---


def test_open_without_consent_is_refused(cascade: Ledger) -> None:
    done = cascade.open("--wave", 1, "--pass", "R", "--leg", "security", "--pack", "all", "--model", "m (z)")
    assert done.rc == 1, done.out + done.err
    assert "CONSENT-MISSING" in done.out


def test_open_renders_the_brief_and_records_the_run(cascade: Ledger) -> None:
    done = cascade.open(
        "--wave", 1, "--pass", "R", "--leg", "security", "--pack", "all",
        "--model", "GLM 5.3 (z)", "--consent", "card cascade-fullproject",
    )
    assert done.rc == 0, done.out + done.err
    events = cascade.events()
    opened = [data for kind, data in events if kind == "run_opened"]
    assert len(opened) == 1
    run = opened[0]
    assert run["run"] == "w1-r-security-all"
    assert run["consent"] == "card cascade-fullproject"
    assert run["zones"][0] == "app"
    assert run["commit"] == cascade.pin
    brief = cascade.state / "briefs" / "w1-r-security-all.md"
    assert brief.is_file()
    text = brief.read_text(encoding="utf-8")
    assert "{{" not in text, "a placeholder survived the render"
    assert "w1-r-security-all" in text and cascade.pin in text
    assert "DC-11" in text, "the catalogue is inlined"
    assert "Situation matrix" in text or "situation" in text.lower()
    # DOCS F-1: {{PYTHON}} is the interpreter, never the tool file itself —
    # the rendered attest command must be runnable as written
    assert sys.executable in text, "PYTHON carries sys.executable"
    assert f"{cascade.pkg.tool / 'gcw_cascade.py'} -I -B" not in text, "PYTHON is not the tool path"
    import re as _re
    # the command rides inside a backtick span; take the token right before
    # the tool path inside that span
    span = _re.search(r"`([^`]*attest --run[^`]*)`", text)
    assert span, "the rendered brief carries the attest command"
    parts = span.group(1).split()
    assert parts[0] == sys.executable, f"PYTHON must be sys.executable, got {parts[0]}"
    assert "-I" in parts and "-B" in parts, "the documented -I -B flags ride along"
    assert "Dispatch worker gcw-cascade-security" in done.out
    worktree = cascade.repo / "wt" / "cas-w1-r-security-all"
    assert (worktree / ".git").exists()
    assert git(worktree, "rev-parse", "HEAD").stdout.strip() == cascade.pin


def test_pointer_prompt_is_at_most_six_lines(cascade: Ledger) -> None:
    # the wave walk is ordered (D-3): wave 1 is recorded before wave 2 opens
    cascade.open("--wave", "1", "--pass", "R", "--leg", "security", "--pack", "all",
                 "--model", "m", "--consent", "card")
    done = run_tool(
        cascade.pkg.tool,
        "--repo", cascade.repo, "--state", cascade.state, "--json",
        "open", "--wave", "2", "--pass", "P", "--leg", "quality", "--pack", "all",
        "--model", "m", "--consent", "card",
    )
    assert done.rc == 0, done.out + done.err
    document = done.document()
    pointer = document["pointer"]
    assert 1 <= len(pointer) <= 6
    joined = "\n".join(pointer)
    assert "w2-p-quality-all" in joined


def test_r_brief_carries_the_register_and_v_carries_no_priors(cascade: Ledger) -> None:
    # A closed finding: the register an R brief must carry, a V brief never.
    with cascade.ledger.transaction("tech-lead") as tx:
        ctx = tx.ctx
        tx.append(
            "run_opened",
            {
                "run": cascade.pkg.ledger.v("instrument", "w0-r-security-all"),
                "resumes": cascade.pkg.ledger.v("instrument", ""),
                "wave": cascade.pkg.ledger.v("reported", 0),
                "pass": cascade.pkg.ledger.v("reported", "R"),
                "leg": cascade.pkg.ledger.v("reported", "security"),
                "pack": cascade.pkg.ledger.v("reported", "all"),
                "zones": cascade.pkg.ledger.v("instrument", ["app"]),
                "commit": cascade.pkg.ledger.v("instrument", cascade.pin),
                "worktree": cascade.pkg.ledger.v("instrument", str(cascade.repo / "wt" / "cas-w0")),
                "brief": cascade.pkg.ledger.v("instrument", {"path": "briefs/w0.md", "sha256": d("b")}),
                "inlined": cascade.pkg.ledger.v("instrument", {}),
                "catalogue_sha256": cascade.pkg.ledger.v("instrument", d("c")),
                "model": cascade.pkg.ledger.v("reported", "m"),
                "consent": cascade.pkg.ledger.v("reported", "card"),
                "shared_git": cascade.pkg.ledger.v("instrument", {}),
            },
        )
        tx.append(
            "finding_opened",
            {
                "id": cascade.pkg.ledger.v("instrument", "F-1"),
                "run": cascade.pkg.ledger.v("instrument", "w0-r-security-all"),
                "zone": cascade.pkg.ledger.v("instrument", "app"),
                "leg": cascade.pkg.ledger.v("instrument", "security"),
                "pass": cascade.pkg.ledger.v("instrument", "R"),
                "severity": cascade.pkg.ledger.v("reported", "P1"),
                "file": cascade.pkg.ledger.v("instrument", "app/a.go"),
                "line": cascade.pkg.ledger.v("instrument", 1),
                "title": cascade.pkg.ledger.v("reported", "a blocked writer"),
                "class": cascade.pkg.ledger.v("reported", "DC-11"),
                "same_pattern_elsewhere": cascade.pkg.ledger.v("reported", "none"),
                "proof": cascade.pkg.ledger.v("reported", "cited"),
                "confidence": cascade.pkg.ledger.v("reported", "high"),
            },
        )
        tx.append(
            "decision_recorded",
            {
                "id": cascade.pkg.ledger.v("instrument", "D-1"),
                "finding": cascade.pkg.ledger.v("instrument", "F-1"),
                "outcome": cascade.pkg.ledger.v("reported", "risk_accepted"),
                "severity": cascade.pkg.ledger.v("instrument", "P1"),
                "authority": cascade.pkg.ledger.v("reported", "owner"),
                "evidence": cascade.pkg.ledger.v("reported", "card, owner's word"),
                "by": cascade.pkg.ledger.v("reported", "GCW: Tech Lead"),
            },
        )
    # the wave walk is ordered (D-3): waves 1 and 2 are recorded (fabricated
    # run openings, the same way w0 above is) before wave 3 opens
    for number, leg, kind in ((1, "security", "R"), (2, "quality", "P")):
        with cascade.ledger.transaction("tech-lead") as tx:
            tx.append(
                "run_opened",
                {
                    "run": cascade.pkg.ledger.v("instrument", f"w{number}-{kind.lower()}-{leg}-all"),
                    "resumes": cascade.pkg.ledger.v("instrument", ""),
                    "wave": cascade.pkg.ledger.v("reported", number),
                    "pass": cascade.pkg.ledger.v("reported", kind),
                    "leg": cascade.pkg.ledger.v("reported", leg),
                    "pack": cascade.pkg.ledger.v("reported", "all"),
                    "zones": cascade.pkg.ledger.v("instrument", ["app"]),
                    "commit": cascade.pkg.ledger.v("instrument", cascade.pin),
                    "worktree": cascade.pkg.ledger.v("instrument", str(cascade.repo / "wt" / f"cas-w{number}")),
                    "brief": cascade.pkg.ledger.v("instrument", {"path": f"briefs/w{number}.md", "sha256": d("b")}),
                    "inlined": cascade.pkg.ledger.v("instrument", {}),
                    "catalogue_sha256": cascade.pkg.ledger.v("instrument", d("c")),
                    "model": cascade.pkg.ledger.v("reported", "m"),
                    "consent": cascade.pkg.ledger.v("reported", "card"),
                    "shared_git": cascade.pkg.ledger.v("instrument", {}),
                },
            )
            # closed at once: context waves, never open-run slots
            tx.append(
                "run_closed",
                {
                    "run": cascade.pkg.ledger.v("instrument", f"w{number}-{kind.lower()}-{leg}-all"),
                    "result": cascade.pkg.ledger.v("instrument", "credited"),
                    "attestations": cascade.pkg.ledger.v("instrument", 2),
                    "rows": cascade.pkg.ledger.v("instrument", {"accepted": 1, "rejected": 0}),
                    "looks": cascade.pkg.ledger.v("instrument", ["app"]),
                    "findings": cascade.pkg.ledger.v("instrument", []),
                    "tree": cascade.pkg.ledger.v("instrument", "clean"),
                    "probes_harvested": cascade.pkg.ledger.v("instrument", {}),
                    "secrets": cascade.pkg.ledger.v("instrument", "clean"),
                    "shared_git": cascade.pkg.ledger.v("instrument", "clean"),
                    "warnings": cascade.pkg.ledger.v("instrument", []),
                },
            )
    open_args = ("--pack", "all", "--model", "m", "--wave", "3")
    r_brief = cascade.open("--pass", "R", "--leg", "security", *open_args)
    assert r_brief.rc == 0, r_brief.out + r_brief.err
    r_text = (cascade.state / "briefs" / "w3-r-security-all.md").read_text(encoding="utf-8")
    assert "D-1" in r_text and "F-1" in r_text and "risk_accepted" in r_text
    assert "a blocked writer" not in r_text, "an open title is not a prior"
    v_brief = cascade.open("--pass", "V", "--leg", "security", *open_args)
    assert v_brief.rc == 0, v_brief.out + v_brief.err
    v_text = (cascade.state / "briefs" / "w3-v-security-all.md").read_text(encoding="utf-8")
    assert "D-1" not in v_text, "a V brief carries no priors"


def test_pack_web_facing_follows_the_ruling(pkg_run: SimpleNamespace, tmp_path: Path) -> None:
    """Web-facing is a property of the PACK: the pack so declared, or a pack
    holding a zone of a class so declared — never a judgment call."""
    brief = pkg_run.brief
    pack = brief.PackView(
        name="all",
        zones=(brief.PackZone(name="app", files=("app/a.go",), lines={}, test=False),),
    )

    def case(*, pack_flag: bool, class_flag: bool) -> bool:
        body = (
            '[[class]]\nname = "go"\ninclude = ["**/*.go"]\ngroup = "one"\ntitle = "t"'
            + ("\nweb_facing = true" if class_flag else "")
            + '\n\n[[pack]]\nname = "all"\nzones = ["app"]'
            + ("\nweb_facing = true" if pack_flag else "")
            + '\n\n[analyzers]\nnone_declared_reason = "test"'
            + '\n\n[limits]\nmax_open = 4\nbrief_tokens = 13000\ncores = 1\nmemory_gb = 1\n'
        )
        raw = tmp_path / f"rules-{pack_flag}-{class_flag}.toml"
        raw.write_text(body, encoding="utf-8")
        twin = tmp_path / f"clean-{pack_flag}-{class_flag}.toml"
        twin.write_text(body.replace("web_facing = true", ""), encoding="utf-8")
        rules = rules_from_twin(pkg_run, twin, raw)
        return brief.pack_web_facing(rules, "all", pack)

    assert case(pack_flag=False, class_flag=True) is True, "a zone of the pack's class"
    assert case(pack_flag=True, class_flag=False) is True, "the pack itself declared"
    assert case(pack_flag=False, class_flag=False) is False


def test_web_facing_security_brief_inlines_the_asvs_companion(
    pkg_run: SimpleNamespace, tmp_path: Path
) -> None:
    """(1) The companion rides after {{ASPECT}}, its hash in ``run_opened``,
    its tokens against the rules-file budget of the security leg."""
    install_references(pkg_run.tool, owasp=True)
    body = web_facing_body()
    twin = web_facing_twin(pkg_run, tmp_path / "rules.clean.toml", body)
    cascade = Ledger(pkg_run, tmp_path, rules_body=body, rules_for_init=twin)
    rules = rules_from_twin(pkg_run, twin, cascade.rules_path)
    done = cascade.open_in_process(rules=rules)
    assert done.rc == 0
    opened = [data for kind, data in cascade.events() if kind == "run_opened"][0]
    assert "references/owasp-asvs-l2.md" in opened["inlined"]
    brief_text = (cascade.state / "briefs" / "w1-r-security-all.md").read_text(encoding="utf-8")
    assert "gcw-cascade:notes" not in brief_text, "the notes never render"
    # The companion's brief part sits in section 5, after the aspect.
    assert brief_text.find("Aspect") < brief_text.find("ASVS") or "V2.1" in brief_text
    assert "V1.1" in brief_text or "ASVS" in brief_text


def test_asvs_companion_counts_against_the_security_budget(
    pkg_run: SimpleNamespace, tmp_path: Path
) -> None:
    """Without the per-leg budget the ~17.8k companion bursts the default
    13k budget (BRIEF-OVER-BUDGET, nothing written); with it the render
    passes. Budget accounting includes the companion."""
    install_references(pkg_run.tool, owasp=True)
    body = web_facing_body(security_budget=False)
    twin = web_facing_twin(pkg_run, tmp_path / "clean.toml", body)
    cascade = Ledger(pkg_run, tmp_path, rules_body=body, rules_for_init=twin)
    rules = rules_from_twin(pkg_run, twin, cascade.rules_path)
    with pytest.raises(pkg_run.gcw.Refused) as excinfo:
        cascade.open_in_process(rules=rules)
    assert excinfo.value.code == "BRIEF-OVER-BUDGET"
    assert [kind for kind, _ in cascade.events() if kind != "ledger_init"] == []
    assert not (cascade.repo / "wt" / "cas-w1-r-security-all").exists()
    # With [limits.security] brief_tokens the same brief renders.
    body = web_facing_body()
    twin = web_facing_twin(pkg_run, tmp_path / "clean2.toml", body)
    rich = Ledger(pkg_run, tmp_path / "rich", rules_body=body, rules_for_init=twin)
    install_references(rich.pkg.tool, owasp=True)
    assert rich.open_in_process(rules=rules_from_twin(rich.pkg, tmp_path / "clean2.toml", rich.rules_path)).rc == 0


def test_the_line_is_deleted_without_the_condition(cascade: Ledger) -> None:
    """(2) A non-web-facing pack or a non-security leg: the whole line goes,
    no hash, no empty placeholder left."""
    done = cascade.open(
        "--wave", 1, "--pass", "R", "--leg", "security", "--pack", "all",
        "--model", "m", "--consent", "card",
    )
    assert done.rc == 0, done.out + done.err
    opened = [data for kind, data in cascade.events() if kind == "run_opened"][0]
    assert "references/owasp-asvs-l2.md" not in opened["inlined"]
    brief_text = (cascade.state / "briefs" / "w1-r-security-all.md").read_text(encoding="utf-8")
    assert "owasp" not in brief_text and "{{" not in brief_text
    # A web-facing pack with a non-security leg is still deleted.
    install_references(cascade.pkg.tool, owasp=True)
    body = web_facing_body()
    twin = web_facing_twin(cascade.pkg, cascade.state.parent / "clean-q.toml", body)
    facing = Ledger(
        cascade.pkg, cascade.state.parent / "facing-state",
        rules_body=body, rules_for_init=twin,
    )
    rules = rules_from_twin(cascade.pkg, twin, facing.rules_path)
    quality = facing.open_in_process(leg="quality", rules=rules)
    assert quality.rc == 0
    opened = [data for kind, data in facing.events() if kind == "run_opened"][0]
    assert "references/owasp-asvs-l2.md" not in opened["inlined"]
    assert "V1.1" not in (
        facing.state / "briefs" / "w1-r-quality-all.md"
    ).read_text(encoding="utf-8")


def test_missing_companion_refuses_the_render(cascade: Ledger) -> None:
    """(3) The condition applies and the companion is absent:
    BRIEF-REF-MISSING, exit 1, nothing written, no worktree left."""
    body = web_facing_body()
    twin = web_facing_twin(cascade.pkg, cascade.state.parent / "clean-m.toml", body)
    facing = Ledger(
        cascade.pkg, cascade.state.parent / "missing-state",
        rules_body=body, rules_for_init=twin,
    )
    install_references(facing.pkg.tool)  # no --owasp: the companion is absent
    rules = rules_from_twin(cascade.pkg, twin, facing.rules_path)
    with pytest.raises(facing.pkg.gcw.Refused) as excinfo:
        facing.open_in_process(rules=rules)
    assert excinfo.value.code == "BRIEF-REF-MISSING"
    assert [kind for kind, _ in facing.events() if kind != "ledger_init"] == []
    assert not (facing.repo / "wt" / "cas-w1-r-security-all").exists()


def test_renderer_knows_all_thirty_placeholders(pkg_run: SimpleNamespace) -> None:
    """(4) The renderer knows all 30 placeholders; a template carrying
    ``{{ASVS_L2}}`` renders in both modes with no ``{{`` left — the loud
    BRIEF-REF-MISSING would fire on a renderer without the placeholder."""
    brief = pkg_run.brief
    scalars = {
        "RUN_ID", "WAVE", "PASS", "LEG", "PACK", "PIN", "PROJECT", "MODEL",
        "REPO", "TREE", "STATE", "RUN_DIR", "BRIEF", "PYTHON", "TOOL",
        "CORES", "MEMORY_GB", "PROBE_PATTERN", "FINDING_NEXT", "ZONES_DONE",
    }
    known = scalars | set(brief.BLOCK_NAMES)
    assert "ASVS_L2" in brief.BLOCK_NAMES
    install_references(pkg_run.tool, owasp=True)
    references = pkg_run.tool.parent / "references"
    live = (references / "leg-brief.md").read_text(encoding="utf-8")
    found = set(re.findall(r"\{\{([A-Z0-9_]+)\}\}", live))
    assert found <= known, sorted(found - known)
    fill = {name: "x" for name in scalars}
    aspect, sources = brief.aspect_block("security")

    def render_both() -> None:
        common = dict(
            scalars=fill,
            zones_block="z",
            aspect_block=aspect,
            aspect_sources=sources,
            pass_kinds_block="p",
            scenario_block="s",
            catalogue_block="c",
            stack_block="st",
            decided_block="none",
            budget=40000,
        )
        inlined = brief.render(**common, asvs_block=brief.asvs_block())
        assert "{{" not in inlined.text
        assert "references/owasp-asvs-l2.md" in inlined.inlined
        assert inlined.inputs["ASVS_L2"] > 0, "the companion counts in the budget"
        deleted = brief.render(**common, asvs_block=None)
        assert "{{" not in deleted.text
        assert "references/owasp-asvs-l2.md" not in deleted.inlined
        assert "ASVS_L2" not in deleted.inputs
        assert "ASVS_L2" not in deleted.text

    # Deterministic: the embedded fallback carries the placeholder after the
    # aspect line.
    (references / "leg-brief.md").write_text(LEG_BRIEF_FALLBACK, encoding="utf-8")
    render_both()
    # Lane B's live template (it carries the placeholder since the ruling;
    # the worktree is read while lane B works, so the check is conditional).
    if "ASVS_L2" in found:
        (references / "leg-brief.md").write_text(live, encoding="utf-8")
        render_both()
    else:
        pytest.skip("lane B's live leg-brief.md does not carry ASVS_L2 at this moment")


# --- open: the refusals ---


def test_max_open_caps_the_open_runs(cascade: Ledger) -> None:
    capped = Ledger(cascade.pkg, cascade.state.parent / "capped-state", max_open=1)
    args = ("--pass", "R", "--leg", "security", "--pack", "all", "--model", "m")
    first = capped.open("--wave", 1, "--consent", "card", *args)
    assert first.rc == 0, first.out + first.err
    second = capped.open("--wave", 2, *args)
    assert second.rc == 1
    assert "MAX-OPEN" in second.out
    assert len([kind for kind, _ in capped.events() if kind == "run_opened"]) == 1


def test_open_over_budget_writes_nothing(cascade: Ledger) -> None:
    body = cascade.rules_path.read_text(encoding="utf-8").replace(
        "brief_tokens = 13000", "brief_tokens = 1"
    )
    cascade.rules_path.write_text(body, encoding="utf-8")
    # The ledger records the rules hash: re-point the recorded hash at the
    # edited file, the way init would have recorded it (the refusal under
    # test is the budget, not the rules guard).
    cascade.resign(
        rules_sha256="sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest()
    )
    before = [item for item in cascade.events() if item[0] != "ledger_init"]
    done = cascade.open(
        "--wave", 1, "--pass", "R", "--leg", "security", "--pack", "all",
        "--model", "m", "--consent", "card",
    )
    assert done.rc == 1
    assert "BRIEF-OVER-BUDGET" in done.out
    assert [item for item in cascade.events() if item[0] != "ledger_init"] == before
    assert not (cascade.repo / "wt" / "cas-w1-r-security-all").exists()


def test_open_with_a_missing_reference_refuses(cascade: Ledger) -> None:
    install_references(cascade.pkg.tool, without="scenario-matrix.md")
    done = cascade.open(
        "--wave", 1, "--pass", "R", "--leg", "security", "--pack", "all",
        "--model", "m", "--consent", "card",
    )
    assert done.rc == 1
    assert "BRIEF-REF-MISSING" in done.out
    assert [kind for kind, _ in cascade.events() if kind != "ledger_init"] == []


def test_resume_without_an_attestation_is_no_shell(cascade: Ledger) -> None:
    first = cascade.open(
        "--wave", 1, "--pass", "R", "--leg", "security", "--pack", "all",
        "--model", "m", "--consent", "card",
    )
    assert first.rc == 0, first.out + first.err
    again = cascade.open("--resume", "w1-r-security-all")
    assert again.rc == 1
    assert "NO-SHELL" in again.out


def test_resume_after_an_attestation_reopens_the_run(cascade: Ledger) -> None:
    first = cascade.open(
        "--wave", 1, "--pass", "R", "--leg", "security", "--pack", "all",
        "--model", "m", "--consent", "card",
    )
    assert first.rc == 0, first.out + first.err
    attested = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                        "attest", "--run", "w1-r-security-all")
    assert attested.rc == 0, attested.out + attested.err
    resumed = cascade.open("--resume", "w1-r-security-all")
    assert resumed.rc == 0, resumed.out + resumed.err
    opened = [data for kind, data in cascade.events() if kind == "run_opened"]
    assert len(opened) == 2 and opened[1]["run"] == "w1-r-security-all"
    attestations = [data for kind, data in cascade.events() if kind == "attestation"]
    assert len(attestations) == 1


def test_unknown_pack_refuses(cascade: Ledger) -> None:
    done = cascade.open(
        "--wave", 1, "--pass", "R", "--leg", "security", "--pack", "nope",
        "--model", "m", "--consent", "card",
    )
    assert done.rc == 1
    assert "UNKNOWN-PACK" in done.out


def test_open_accepts_the_code_leg(cascade: Ledger) -> None:
    """The fifth leg (CR-052 as amended 2026-12-04): `open --leg code` runs the
    same path, and the rendered brief inlines the leg's aspect file."""
    done = cascade.open(
        "--wave", 1, "--pass", "R", "--leg", "code", "--pack", "all",
        "--model", "m", "--consent", "card",
    )
    assert done.rc == 0, done.out + done.err
    opened = [data for kind, data in cascade.events() if kind == "run_opened"][-1]
    assert opened["run"] == "w1-r-code-all" and opened["leg"] == "code"
    brief = (cascade.state / "briefs" / "w1-r-code-all.md").read_text(encoding="utf-8")
    assert LEG_FALLBACK.format(leg="code").strip() in brief, "the code aspect rides in the brief"


def test_open_refuses_an_unknown_leg(cascade: Ledger) -> None:
    """A name that is no leg is a usage error, exit 2, before anything runs."""
    done = cascade.open(
        "--wave", 1, "--pass", "R", "--leg", "runtime", "--pack", "all",
        "--model", "m", "--consent", "card",
    )
    assert done.rc == 2, done.out + done.err
    assert "invalid choice" in done.err and "runtime" in done.err
    assert [kind for kind, _ in cascade.events() if kind != "ledger_init"] == []


def test_zone_projection_drift_names_the_zone(cascade: Ledger) -> None:
    # The rules file cannot drift silently past the ledger's hash guard, so
    # the drift is exercised where it is reachable: a table recorded by init
    # that the same rules and pin do not reproduce.
    drifted = Ledger(
        cascade.pkg, cascade.state.parent / "drift-state",
        zones_override={"app": d("a-table-init-never-saw")},
    )
    done = drifted.open(
        "--wave", 1, "--pass", "R", "--leg", "security", "--pack", "all",
        "--model", "m", "--consent", "card",
    )
    assert done.rc == 1
    assert "ZONE-PROJECTION-DRIFT" in done.out
    assert "app" in done.out
    assert "the projection and the recorded table disagree" in done.out, (
        "the drift names the disagreement, it does not accuse the rules file"
    )
    assert [kind for kind, _ in drifted.events() if kind != "ledger_init"] == []


# --- attest ---


def test_attest_records_the_control_line_and_never_prints_it(cascade: Ledger) -> None:
    opened = cascade.open(
        "--wave", 1, "--pass", "R", "--leg", "security", "--pack", "all",
        "--model", "m", "--consent", "card",
    )
    assert opened.rc == 0, opened.out + opened.err
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "attest", "--run", "w1-r-security-all")
    assert done.rc == 0, done.out + done.err
    assert done.out.strip().startswith("attestation recorded (1)")
    records = [data for kind, data in cascade.events() if kind == "attestation"]
    assert len(records) == 1
    record = records[0]
    assert record["ordinal"] == 1
    assert record["head"] == cascade.pin and record["head_match"] is True
    # TEST-12-2: the control line reads a PRODUCTION file of the pack "all" —
    # the fixture tree's non-test zones (test zones app (test), app/b (test),
    # lib (test) and (root) (test) carry only *_test.go and are excluded).
    assert record["file"] in {
        "README.md", "app/a.go", "app/b/y.go", "app/z.go", "docs/spec.md", "lib/only.go", "main.go",
    }, "the control line reads a production file of the pack"
    assert record["line"] >= 1
    assert record["line_sha256"].startswith("sha256:")
    assert record["pid"] > 0
    # The control values never reach the leg's output: the only line the
    # command prints is the recorded ordinal.
    assert done.lines[0] == "attestation recorded (1)"
    assert record["file"] not in done.lines[0]
    assert str(record["line"]) not in done.lines[0]


def test_attest_head_mismatch_still_writes_and_refuses(cascade: Ledger) -> None:
    opened = cascade.open(
        "--wave", 1, "--pass", "R", "--leg", "security", "--pack", "all",
        "--model", "m", "--consent", "card",
    )
    assert opened.rc == 0
    worktree = cascade.repo / "wt" / "cas-w1-r-security-all"
    git(worktree, "commit", "-q", "--allow-empty", "-m", "leg drift")
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "attest", "--run", "w1-r-security-all")
    assert done.rc == 1
    assert "HEAD-MISMATCH" in done.out
    records = [data for kind, data in cascade.events() if kind == "attestation"]
    assert len(records) == 1 and records[0]["head_match"] is False


def test_attest_refuses_a_run_that_is_not_open(cascade: Ledger) -> None:
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "attest", "--run", "w9-r-security-all")
    assert done.rc == 1
    assert "RUN-NOT-OPEN" in done.out


# --- close: the end-to-end miniature and the refusals ---


def test_close_credits_looks_maps_findings_and_harvests_probes(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    worktree = cascade.repo / "wt" / f"cas-{run_id}"
    probe_file = worktree / f"probe_{run_id}_conn_test.go"
    probe_file.write_text("package app\n\nimport \"testing\"\n\nfunc TestNothing(t *testing.T) {}\n", encoding="utf-8")
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id),
              findings=finding_block(1))
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 0, done.out + done.err
    events = cascade.events()
    kinds = [kind for kind, _ in events]
    assert kinds.count("look_credited") == 10, "every zone of the pack is credited"
    assert kinds.count("finding_opened") == 1
    opened = [data for kind, data in events if kind == "finding_opened"][0]
    assert opened["id"] == "F-1" and opened["zone"] == "app" and opened["leg"] == "security"
    assert f"F-1 <- {run_id} F-1" in done.out
    closed = [data for kind, data in events if kind == "run_closed"][0]
    assert closed["result"] == "credited" and closed["rows"]["accepted"] == 10
    assert closed["probes_harvested"], "the probe file was harvested"
    harvested = cascade.state / "probes" / run_id / probe_file.name
    assert harvested.is_file()
    assert not worktree.exists(), "the worktree is removed from outside"
    look = [data for kind, data in events if kind == "look_credited"][0]
    assert look["outcome"] == "findings" and look["files_total"] == 2
    assert look["evidence_origin"] == "reported"
    ctx = cascade.ledger.read()
    assert len(ctx.valid_looks("lib")) == 1, "the verdict figure gains one clean look"
    assert len(ctx.valid_looks("app")) == 0, "a findings-outcome look is not a clean look"
    assert ctx.next_finding_id == "F-2"


def test_close_refuses_a_run_that_is_not_open(cascade: Ledger) -> None:
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", "w9-r-security-all")
    assert done.rc == 1 and "RUN-NOT-OPEN" in done.out


def test_close_without_two_attestations_is_no_shell(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
             "attest", "--run", run_id)
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "NO-SHELL" in done.out
    assert [kind for kind, _ in cascade.events() if kind == "run_refused"]
    assert cascade.ctx_is_open(run_id)


def test_close_without_a_terminator_is_interrupted(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id),
              report="FULL COVERAGE, 0 findings (P0 0 / P1 0 / P2 0 / P3 0)\n")
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "INTERRUPTED" in done.out
    assert cascade.ctx_is_open(run_id)


def test_close_with_a_foreign_edit_is_tree_dirty(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    worktree = cascade.repo / "wt" / f"cas-{run_id}"
    (worktree / "app" / "z.go").write_text("package app\n\n// edited by the leg\n", encoding="utf-8")
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "TREE-DIRTY" in done.out
    assert "app/z.go" in done.out


def test_close_refuses_when_the_recorded_shared_git_hash_was_repointed(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    # Re-point the expected hash the way a synthetic ledger does — the real
    # config is never touched.
    path = cascade.state / "ledger.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    for event in document["events"]:
        if event["kind"] == "run_opened":
            event["data"]["shared_git"]["value"]["config"] = d("another-config")
    path.write_text(json.dumps(document), encoding="utf-8")
    cascade.resign()
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "GIT-SHARED-DIRTY" in done.out


def test_close_refuses_a_changed_brief(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    brief = cascade.state / "briefs" / f"{run_id}.md"
    brief.write_text(brief.read_text(encoding="utf-8") + "\n<!-- edited after the fact -->\n", encoding="utf-8")
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "BRIEF-CHANGED" in done.out


def test_close_refuses_a_catalogue_removed_after_open(cascade: Ledger) -> None:
    """Q9-3: the catalogue sha is recorded at open unconditionally — a
    catalogue deleted between open and close refuses BRIEF-CHANGED like a
    changed one: fail closed, symmetric with the brief binding."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    (cascade.state / "catalogue.md").unlink()
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "BRIEF-CHANGED" in done.out
    assert cascade.ctx_is_open(run_id), "the refusal leaves the run open"


def test_a_crlf_catalogue_passes_open_and_close(cascade: Ledger) -> None:
    """Q10-4: the catalogue digest is the RAW bytes on both sides of the
    open/close pairing. Universal-newline decoding at open would bind one
    hash for a CRLF catalogue while close re-hashes the raw bytes — the
    same file would open fine and refuse BRIEF-CHANGED. The render still
    shows the decoded text; only the hashing is over the bytes. T11-3: the
    open side is pinned by VALUE — the recorded ``catalogue_sha256`` is
    ``sha256:`` over the CRLF bytes themselves (the close side already
    pins the pairing by ``rc == 0``)."""
    catalogue = cascade.state / "catalogue.md"
    raw = catalogue.read_bytes()
    assert b"\r\n" not in raw, "the fixture catalogue is an LF document"
    catalogue.write_bytes(raw.replace(b"\n", b"\r\n"))
    run_id = open_run(cascade)
    opened = [data for kind, data in cascade.events() if kind == "run_opened"][-1]
    assert opened["catalogue_sha256"] == "sha256:" + hashlib.sha256(catalogue.read_bytes()).hexdigest(), (
        "the recorded digest is the raw CRLF bytes of the catalogue, never the decoded text"
    )
    attest_twice(cascade, run_id)
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 0, done.out + done.err
    assert "BRIEF-CHANGED" not in done.out + done.err


def test_close_refuses_a_row_outside_the_pack(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    rows = full_rows(cascade, run_id)
    rows.append("nowhere\t1/1\tfully\tmade up")
    write_run(cascade.state, run_id, rows=rows)
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "ROW-OUT-OF-PACK" in done.out


def test_close_refuses_a_row_with_a_wrong_total(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    rows = full_rows(cascade, run_id, skip={"app": "3/3\tfully\tnote"})
    write_run(cascade.state, run_id, rows=rows)
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "ROW-COUNT-MISMATCH" in done.out


def test_close_refuses_a_malformed_coverage_row(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    rows = full_rows(cascade, run_id)
    rows.append("app\t1 of 2\tpartly\tnot the grammar")
    write_run(cascade.state, run_id, rows=rows)
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "COVERAGE-ROW-MALFORMED" in done.out


def test_a_partly_row_prints_partial_read_and_is_not_credited(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    rows = full_rows(cascade, run_id, skip={"app": "1/2\tpartly\tone file left"})
    report = "PARTIAL COVERAGE, 0 findings (P0 0 / P1 0 / P2 0 / P3 0)\n<!-- gcw-cascade:end run=%s -->\n" % run_id
    write_run(cascade.state, run_id, rows=rows, report=report)
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 0, done.out + done.err
    assert "PARTIAL-READ app" in done.out
    looks = [data for kind, data in cascade.events() if kind == "look_credited"]
    assert len(looks) == 9 and all(item["zone"] != "app" for item in looks)


def test_close_refuses_a_malformed_finding(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    broken = finding_block(1).replace("mechanism: the pong writer holds the write lock while parked\n", "")
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id), findings=broken)
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "FINDING-MALFORMED" in done.out
    assert "F-1" in done.out and "mechanism" in done.out


def test_close_refuses_a_zone_that_disagrees_with_the_derived_zone(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    block = finding_block(1, file="lib/only.go", zone="app")
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id), findings=block)
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "FINDING-MALFORMED" in done.out
    assert "lib" in done.out


def test_close_refuses_a_citation_past_the_end_of_the_file(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    block = finding_block(1, line=99999)
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id), findings=block)
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "CITATION-INVALID" in done.out
    assert "F-1" in done.out


def test_close_refuses_a_malformed_verdict_line(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    report = f"ALL CLEAN, nothing to see\n<!-- gcw-cascade:end run={run_id} -->\n"
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id), report=report)
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "REPORT-MALFORMED" in done.out


def test_close_refuses_a_terminator_of_another_run(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    report = "FULL COVERAGE, 0 findings (P0 0 / P1 0 / P2 0 / P3 0)\n<!-- gcw-cascade:end run=other-run -->\n"
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id), report=report)
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "REPORT-MALFORMED" in done.out


def test_close_refuses_an_inconsistent_report(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    report = "FULL COVERAGE, 2 findings (P0 0 / P1 1 / P2 0 / P3 0)\n" f"<!-- gcw-cascade:end run={run_id} -->\n"
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id),
              findings=finding_block(1), report=report)
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "REPORT-INCONSISTENT" in done.out


def test_full_coverage_that_is_not_full_is_inconsistent(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    rows = full_rows(cascade, run_id, skip={"docs": "0/1\tnot read\t"})
    write_run(cascade.state, run_id, rows=rows)  # default report says FULL
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "REPORT-INCONSISTENT" in done.out


def test_a_secret_hit_masks_the_file_and_refuses(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    canary = "GCWCASCADE-CANARY-deadbeef00"
    findings = finding_block(1) + f"\nproof: the config holds {canary}\n"
    run_dir = write_run(cascade.state, run_id, rows=full_rows(cascade, run_id), findings=findings)
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "SECRET-HIT" in done.out
    written = (run_dir / "findings.md").read_text(encoding="utf-8")
    assert canary not in written, "the value never survives in the quarantine"
    assert "[[gcw-cascade: line masked — rule cascade-canary," in written, written
    events = cascade.events()
    hits = [data for kind, data in events if kind == "secret_hit"]
    assert hits and hits[0]["rule"] == "cascade-canary" and hits[0]["line"] >= 1
    assert canary not in json.dumps(cascade.events()), "no value enters the ledger"
    assert cascade.ctx_is_open(run_id)


def test_close_abort_keeps_what_parses_and_saves_the_difference(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
             "attest", "--run", run_id)
    good = finding_block(1)
    bad = finding_block(2, file="app/a.go", line=99999)
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id), findings=f"{good}\n\n{bad}\n")
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id, "--abort")
    assert done.rc == 0, done.out + done.err
    events = cascade.events()
    closed = [data for kind, data in events if kind == "run_closed"][0]
    assert closed["result"] == "aborted"
    assert closed["findings"] == ["F-1"], "only the block that cites the pin is opened"
    assert "dropped F-2" in done.out
    aborted = cascade.state / "runs" / run_id / "aborted.diff"
    assert aborted.is_file() and "probe pattern" not in aborted.read_text(encoding="utf-8")
    assert not (cascade.repo / "wt" / f"cas-{run_id}").exists(), "an abort removes the run worktree, like a credit does"
    assert not [data for kind, data in events if kind == "look_credited"]
    assert not cascade.ctx_is_open(run_id)
    again = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                     "close", "--run", run_id, "--abort")
    assert again.rc == 1 and "RUN-NOT-OPEN" in again.out


# --- the hub mirrors its carriers byte for byte (Q-10, D-7) ---


def test_the_cascade_skill_and_agent_hub_copies_match_their_carriers() -> None:
    """skills/cascade-review and agents/cascade-* are exact byte copies of
    the plugin's carriers: the hub never drifts silently (Q-10/D-7)."""
    pairs = [
        (ROOT / "skills" / "cascade-review",
         ROOT / "plugins" / "gcw-cascade" / "skills" / "cascade-review"),
        (ROOT / "instructions" / "cascade-fullproject.instructions.md",
         ROOT / ".github" / "instructions" / "cascade-fullproject.instructions.md"),
    ]
    for hub, carrier in pairs:
        assert hub.exists() and carrier.exists(), hub
        if hub.is_dir():
            # Q8-1/W9: byte-exact over the whole subtree, not dircmp — the
            # shallow compare (size + mtime) passes a same-size content
            # drift two directories deep, and a file swapped for a
            # directory lands in common_funny, which the old pin never
            # asserted on. The relative file sets must be equal AND every
            # file byte-identical — the same read_bytes leg the
            # agents/instructions pairs use below.
            hub_files = {path.relative_to(hub) for path in hub.rglob("*") if path.is_file()}
            carrier_files = {path.relative_to(carrier) for path in carrier.rglob("*") if path.is_file()}
            assert hub_files == carrier_files, f"file sets drift: {sorted(hub_files ^ carrier_files)}"
            for relative in sorted(hub_files):
                assert (hub / relative).read_bytes() == (carrier / relative).read_bytes(), relative
        else:
            assert hub.read_bytes() == carrier.read_bytes()
    for stem in ("cascade-code", "cascade-design", "cascade-docs", "cascade-quality", "cascade-security"):
        hub = ROOT / "agents" / f"{stem}.agent.md"
        carrier = next((ROOT / "plugins" / "gcw-cascade" / "agents").glob(f"{stem}.agent.md"))
        assert hub.read_bytes() == carrier.read_bytes(), stem


# --- the reviewed repo's git config never drives the instrument (SEC S-1) ---


def test_a_planted_hook_never_fires(cascade: Ledger, tmp_path: Path) -> None:
    """core.hooksPath from the reviewed repo's .git/config must not drive
    the instrument's git: a planted executable post-checkout hook never
    fires, on open's worktree checkout or any other command (SEC S-1)."""
    hook_dir = cascade.repo / ".githooks"
    hook_dir.mkdir()
    sentinel = tmp_path / "hook-fired"
    hook = hook_dir / "post-checkout"
    hook.write_text(f"#!/bin/sh\ntouch {sentinel}\n", encoding="utf-8")
    hook.chmod(0o755)
    subprocess.run(["git", "-C", str(cascade.repo), "config", "core.hooksPath", ".githooks"], check=True)
    assert not sentinel.exists()
    done = cascade.open(
        "--wave", "1", "--pass", "R", "--leg", "security", "--pack", "all",
        "--model", "m", "--consent", "card",
    )
    assert done.rc == 0, done.out + done.err  # the worktree checkout ran
    assert not sentinel.exists(), "the planted hook never fires"


# --- the state slug and the atomic tmp are hostile-input safe (S4-5, S4-7) ---


def test_default_state_substitutes_a_dot_named_repository(pkg, tmp_path, monkeypatch) -> None:
    """A repository named '.' or '..' resolves one level up (S4-5): the
    slug substitutes with ``project`` instead of escaping the state root.
    The pin drives the real function under a pinned XDG_STATE_HOME and
    asserts the exact tail — never a re-computation of the slug rule.
    ``Path('..')`` and ``Path('repo/..')`` carry the NAME '..' (the S4-5
    guard's case); ``Path('.')`` carries an empty name (the
    ``or 'project'`` fallback's case). Mutation check: drop the S4-5 guard
    and the '..'-name cases yield a ``..`` tail; drop the ``or 'project'``
    substitution and the '.' case yields the bare ``gcw-cascade`` tail.
    Either turns this red."""
    root = tmp_path / "xdg-state"
    monkeypatch.setenv("XDG_STATE_HOME", str(root))
    default_state = pkg.cli.default_state
    assert default_state(Path("..")) == root / "gcw-cascade" / "project", (
        "a path whose NAME is '..' substitutes the 'project' slug (S4-5)"
    )
    assert default_state(Path("repo/..")) == root / "gcw-cascade" / "project", (
        "the '..' name substitutes the 'project' slug from a deeper path too (S4-5)"
    )
    assert default_state(Path(".")) == root / "gcw-cascade" / "project", (
        "the name-empty dot path substitutes the 'project' slug"
    )


def test_atomic_write_refuses_a_planted_symlink(pkg, tmp_path) -> None:
    """S4-7: a symlink planted at the atomic tmp path is never truncated
    through — the write retries with a fresh suffix and the link's target
    keeps its bytes."""
    atomic_write = pkg.ledger.atomic_write
    import os as _os

    target = tmp_path / "ledger.json"
    victim = tmp_path / "victim.txt"
    victim.write_bytes(b"precious\n")
    target.with_name(f"{target.name}.{_os.getpid()}.tmp").symlink_to(victim)
    atomic_write(target, b"the new bytes\n")
    assert victim.read_bytes() == b"precious\n", "the symlink target was never touched"
    assert target.read_bytes() == b"the new bytes\n"


# --- worktree reuse is ownership-checked (SEC S4-4) ---


def test_open_refuses_a_crafted_git_pointer_and_re_adds(cascade: Ledger, tmp_path: Path) -> None:
    """SEC S4-4: a path holding a crafted .git pointer file (HEAD == the
    ledger's pin, gitdir pointing anywhere) is NOT this repo's registered
    worktree — open removes it and does a fresh worktree_add, never
    reading the planted content."""
    run_id = "w1-r-security-all"
    planted = cascade.repo / "wt" / f"cas-{run_id}"
    foreign_git = tmp_path / "foreign.git"
    foreign_git.mkdir()
    (foreign_git / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    pin = cascade.ledger.read().pin
    run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
             "open", "--wave", "1", "--pass", "R", "--leg", "security", "--pack", "all",
             "--model", "m", "--consent", "card")
    run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
             "attest", "--run", run_id)
    # the fresh open recorded the run and created its OWN checkout; plant
    # the crafted pointer over it now, then the resume must see through it
    shutil.rmtree(planted)
    planted.mkdir(parents=True)
    (planted / "attacker.md").write_text("attacker-chosen content\n", encoding="utf-8")
    (planted / ".git").write_text(f"gitdir: {foreign_git}\n", encoding="utf-8")
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "open", "--resume", run_id)
    assert done.rc == 0, done.out + done.err
    assert not (planted / "attacker.md").exists(), "the planted content is gone"
    git_pointer = (planted / ".git").read_text(encoding="utf-8")
    assert git_pointer.startswith("gitdir:") and str(cascade.repo) in git_pointer, (
        "the worktree is a registered checkout of THIS repo"
    )
    head = subprocess.run(["git", "-C", str(planted), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    assert head == pin, "the fresh checkout sits at the pin"


# --- crash-mid-open recovery and tainted attestations (DESIGN F-3) ---


def test_open_recreates_a_worktree_left_behind_by_a_crash(cascade: Ledger) -> None:
    """A crash mid-open leaves the worktree at an old commit: the retry
    refuses nothing and re-creates at the pin — the run opens on the
    reviewed content, never on stale leftovers (DESIGN F-3)."""
    done = cascade.open(
        "--wave", "1", "--pass", "R", "--leg", "security", "--pack", "all",
        "--model", "m", "--consent", "card",
    )
    assert done.rc == 0, done.out + done.err
    run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
             "attest", "--run", "w1-r-security-all")
    worktree = cascade.repo / "wt" / "cas-w1-r-security-all"
    ledger_pin = cascade.ledger.read().pin
    # simulate the crash: detach the worktree onto a commit that is NOT
    # the ledger's pin (an unrelated later commit)
    (cascade.repo / "docs" / "spec.md").write_text("later\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(cascade.repo), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(cascade.repo), "-c", "user.name=t", "-c", "user.email=t@t",
         "commit", "-q", "-m", "later"],
        check=True,
    )
    later = subprocess.run(["git", "-C", str(cascade.repo), "rev-parse", "HEAD"],
                           capture_output=True, text=True).stdout.strip()
    subprocess.run(["git", "-C", str(worktree), "checkout", "-q", later], check=True)
    (cascade.state / "runs" / "w1-r-security-all").mkdir(parents=True, exist_ok=True)
    (cascade.state / "briefs" / "w1-r-security-all.md").write_text("stale", encoding="utf-8")
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "open", "--resume", "w1-r-security-all")
    assert done.rc == 0, done.out + done.err
    head = subprocess.run(["git", "-C", str(worktree), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    assert head == ledger_pin, "the worktree was re-created at the pin, not the later commit"


def test_close_refuses_a_tainted_head_match_attestation(cascade: Ledger) -> None:
    """An attestation that recorded head_match=false taints the coverage
    evidence: close refuses HEAD-MISMATCH — looks are never credited from
    a tree that was not at the pin (DESIGN F-3)."""
    run_id = open_run(cascade)
    run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
             "attest", "--run", run_id)
    # the leg's own record of a foreign HEAD: a synthetic attestation
    # (same shape `attest` writes, head_match=false)
    with cascade.ledger.transaction("leg") as tx:
        tx.append("attestation", {
            "run": cascade.pkg.ledger.v("instrument", run_id),
            "ordinal": cascade.pkg.ledger.v("instrument", 2),
            "head": cascade.pkg.ledger.v("instrument", "1" * 40),
            "head_match": cascade.pkg.ledger.v("instrument", False),
            "file": cascade.pkg.ledger.v("instrument", "app/a.go"),
            "line": cascade.pkg.ledger.v("instrument", 12),
            "line_sha256": cascade.pkg.ledger.v("instrument", "sha256:" + "0" * 64),
            "worktree_match": cascade.pkg.ledger.v("instrument", False),
            "pid": cascade.pkg.ledger.v("instrument", 1),
            "ppid": cascade.pkg.ledger.v("instrument", 1),
        })
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "HEAD-MISMATCH" in done.out, done.out + done.err
    assert [kind for kind, _ in cascade.events() if kind == "run_closed"] == []
    assert [kind for kind, _ in cascade.events() if kind == "look_credited"] == []


# --- the event's warnings carry the truth (QW-1) ---


def test_the_credit_records_a_occupied_worktree_in_the_event(cascade: Ledger, tmp_path: Path) -> None:
    """A process standing inside the run worktree keeps it in place: the
    run_closed event carries WORKTREE-IN-USE in its warnings — the same
    truth the console shows, recorded before the transaction (QW-1)."""
    import time as _time

    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    worktree = cascade.repo / "wt" / f"cas-{run_id}"
    squatter = subprocess.Popen(
        [sys.executable, "-I", "-c", "import time; time.sleep(30)"],
        cwd=str(worktree),
    )
    try:
        done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                        "close", "--run", run_id)
        assert done.rc == 0, done.out + done.err
        closed = [data for kind, data in cascade.events() if kind == "run_closed"][-1]
        assert "WORKTREE-IN-USE" in closed["warnings"], closed["warnings"]
        assert worktree.is_dir(), "an occupied worktree stays in place"
        assert "WORKTREE-IN-USE" in done.out
    finally:
        squatter.terminate()
        squatter.wait(timeout=10)


# --- the in-lock guards are load-bearing: one red test per code (QW-2) ---


def test_open_refuses_pin_moved_inside_the_lock(cascade: Ledger, tmp_path: Path) -> None:
    """The pin moved between the session's read and the transaction: open
    refuses PIN-MOVED instead of binding a run to a stale pin."""
    stale_ctx = cascade.ledger.read()
    (cascade.repo / "docs" / "spec.md").write_text("spec: amended\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(cascade.repo), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(cascade.repo), "-c", "user.name=t", "-c", "user.email=t@t",
         "commit", "-q", "-m", "later"],
        check=True,
    )
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "diff")
    assert done.rc == 0, done.out + done.err  # the pin moved for real
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    ns = SimpleNamespace(wave=1, **{"pass": "R"}, leg="security", pack="all",
                         model="m (z)", consent="card cascade-fullproject", resume=None)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.pkg.runs_open.open_(session, ns)
    assert info.value.code == "PIN-MOVED"
    assert [kind for kind, _ in cascade.events() if kind == "run_opened"] == []


def test_reopen_refuses_zone_reopened_inside_the_lock(cascade: Ledger) -> None:
    """A zone reopened between the session's read and the transaction: the
    stale reopen refuses ZONE-REOPENED instead of voiding the credited
    looks twice (W8-T5: the only in-transaction guard without a red pin)."""
    stale_ctx = cascade.ledger.read()
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "reopen", "--zone", "app", "--reason", "a finding touched the zone")
    assert done.rc == 0, done.out + done.err  # the concurrent reopen landed for real
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    ns = SimpleNamespace(zone="app", reason="a stale reopen", from_finding=None)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        importlib.import_module("gcw_cascade.decisions").reopen(session, ns)
    assert info.value.code == "ZONE-REOPENED"
    assert [kind for kind, _ in cascade.events() if kind == "zone_reopened"] == ["zone_reopened"], \
        "the tool's reopen is the only zone_reopened on the chain"


def test_diff_refuses_pin_moved_inside_the_lock(cascade: Ledger, tmp_path: Path) -> None:
    """diff planned against a pin that a concurrent move has superseded:
    the transaction refuses PIN-MOVED instead of recording a false
    from-pin on the chain."""
    stale_ctx = cascade.ledger.read()
    (cascade.repo / "docs" / "spec.md").write_text("spec: amended\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(cascade.repo), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(cascade.repo), "-c", "user.name=t", "-c", "user.email=t@t",
         "commit", "-q", "-m", "later"],
        check=True,
    )
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "diff")
    assert done.rc == 0, done.out + done.err  # the first move wins
    moved_to = cascade.ledger.read().pin
    # a second move, planned from the STALE context: refused under the lock
    (cascade.repo / "docs" / "spec.md").write_text("spec: amended again\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(cascade.repo), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(cascade.repo), "-c", "user.name=t", "-c", "user.email=t@t",
         "commit", "-q", "-m", "even later"],
        check=True,
    )
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    ns = SimpleNamespace(to=None, rules=None, reason=[])
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        importlib.import_module("gcw_cascade.diff").diff(session, ns)
    assert info.value.code == "PIN-MOVED"
    assert [data for kind, data in cascade.events() if kind == "pin_moved"][-1]["to"] == moved_to


def test_open_refuses_max_open_inside_the_lock(cascade: Ledger) -> None:
    """The cap is re-counted under the lock: concurrent opens that fill it
    make the stale-context loser refuse MAX-OPEN, not the fifth slot."""
    stale_ctx = cascade.ledger.read()  # no runs open yet
    for number in range(1, 5):  # the four slots the cap allows fill concurrently
        with cascade.ledger.transaction("tech-lead") as tx:
            tx.append("run_opened", {
                "run": cascade.pkg.ledger.v("instrument", f"w1-p-quality-{number}"),
                "resumes": cascade.pkg.ledger.v("instrument", ""),
                "wave": cascade.pkg.ledger.v("reported", 1),
                "pass": cascade.pkg.ledger.v("reported", "P"),
                "leg": cascade.pkg.ledger.v("reported", "quality"),
                "pack": cascade.pkg.ledger.v("reported", "all"),
                "zones": cascade.pkg.ledger.v("instrument", ["app"]),
                "commit": cascade.pkg.ledger.v("instrument", cascade.pin),
                "worktree": cascade.pkg.ledger.v("instrument", str(cascade.repo / "wt" / f"cas-w1-p-quality-{number}")),
                "brief": cascade.pkg.ledger.v("instrument", {"path": f"briefs/w1-p-quality-{number}.md", "sha256": "sha256:" + "0" * 64}),
                "inlined": cascade.pkg.ledger.v("instrument", {}),
                "catalogue_sha256": cascade.pkg.ledger.v("instrument", "sha256:" + "0" * 64),
                "model": cascade.pkg.ledger.v("reported", "m (z)"),
                "consent": cascade.pkg.ledger.v("reported", "card"),
                "shared_git": cascade.pkg.ledger.v("instrument", {}),
            })
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    ns = SimpleNamespace(wave=1, **{"pass": "R"}, leg="security", pack="all",
                         model="m (z)", consent="card cascade-fullproject", resume=None)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.pkg.runs_open.open_(session, ns)
    assert info.value.code == "MAX-OPEN"
    assert len([kind for kind, _ in cascade.events() if kind == "run_opened"]) == 4


def test_attest_refuses_when_no_production_file_is_readable(pkg_run: SimpleNamespace, tmp_path: Path) -> None:
    """Every file of the pack lands in test zones: the control line has no
    readable production file to pick and attest refuses (the check lives
    inside the transaction)."""
    body = (FIXTURE / "rules.toml").read_text(encoding="utf-8")
    # every .go file lands in a TEST zone, and docs/README are excluded:
    # the pack holds no readable production file at all
    body = body.replace("@PYTHON@", sys.executable)
    body = body.replace("@STUB_SCANNER@", str(FIXTURE / "stub_scanner.py"))
    body = body.replace("@STUB_RULES@", str(FIXTURE / "stub_scanner_rules.json"))
    body = body.replace('test = "**/*_test.go"', 'test = "**/*.go"')
    body = body.replace(
        '''[[class]]
name = "docs"
include = ["docs/**"]
group = "one"
title = "documentation — docs/**"
''', "")
    body = body.replace(
        '''[[class]]
name = "root"
include = ["README.md"]
group = "one"
title = "root documents — README.md"
''', "")
    body = body.replace(
        "[[class]]",
        '''[[class]]
name = "skipped"
include = ["docs/**", "README.md"]
group = "excluded"

[[class]]''', 1)
    cascade = Ledger(pkg_run, tmp_path, rules_body=body)
    run_id = open_run(cascade)
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "attest", "--run", run_id)
    assert done.rc == 1 and "NO-PRODUCTION-FILE" in done.out, done.out + done.err


def test_close_refuses_a_scanner_report_escaping_the_scan_root(cascade: Ledger, monkeypatch) -> None:
    """hit.file is scanner output: a reported path that escapes the scan
    root refuses SECRET-MASK-PATH — the masked copy never lands outside
    the directory that was scanned."""
    import importlib as _il
    for _name in [n for n in list(sys.modules) if n.startswith("gcw_cascade")]:
        del sys.modules[_name]
    sys.path.insert(0, str(cascade.pkg.tool))
    try:
        fresh_pkg = _il.import_module("gcw_cascade")
        secrets_module = _il.import_module("gcw_cascade.secrets")
        runs_close = _il.import_module("gcw_cascade.runs_close")
        Hit = secrets_module.Hit
        monkeypatch.setattr(
            runs_close, "_scan",
            lambda scanner, directory: [Hit(file="../escaped.md", line=1, rule="x", end_line=0)],
        )
        run_dir = cascade.state / "runs" / "w1-r-security-all"
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "findings.md").write_text("x", encoding="utf-8")
        with pytest.raises(fresh_pkg.CascadeError) as info:
            runs_close.secret_check(cascade.rules, run_dir, [], "")
        assert info.value.code == "SECRET-MASK-PATH"
        assert not (cascade.state / "escaped.md").exists()
    finally:
        for _name in [n for n in list(sys.modules) if n.startswith("gcw_cascade")]:
            del sys.modules[_name]


def test_close_refuses_when_the_masked_copy_cannot_be_written(cascade: Ledger, monkeypatch) -> None:
    """A masked write that fails surfaces SECRET-MASK-WRITE — the ledger
    never claims a masked copy was stored over one that was not."""
    import importlib as _il
    for _name in [n for n in list(sys.modules) if n.startswith("gcw_cascade")]:
        del sys.modules[_name]
    sys.path.insert(0, str(cascade.pkg.tool))
    try:
        fresh_pkg = _il.import_module("gcw_cascade")
        secrets_module = _il.import_module("gcw_cascade.secrets")
        runs_close = _il.import_module("gcw_cascade.runs_close")
        Hit = secrets_module.Hit
        monkeypatch.setattr(
            runs_close, "_scan",
            lambda scanner, directory: [Hit(file="findings.md", line=1, rule="x", end_line=0)],
        )

        def exploding_write(path, payload):
            raise OSError(28, "No space left on device")

        monkeypatch.setattr(runs_close, "atomic_write", exploding_write)
        run_dir = cascade.state / "runs" / "w1-r-security-all"
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "findings.md").write_text("x", encoding="utf-8")
        with pytest.raises(fresh_pkg.CascadeError) as info:
            runs_close.secret_check(cascade.rules, run_dir, [], "")
        assert info.value.code == "SECRET-MASK-WRITE"
    finally:
        for _name in [n for n in list(sys.modules) if n.startswith("gcw_cascade")]:
            del sys.modules[_name]


# --- OBS wave A: hostile filenames render safe at every message sink ---


def test_safe_path_renders_a_hostile_filename_inert(pkg) -> None:
    """OBS wave A (the filename-sink family, the G5 verdict backlog):
    probe and scanner-reported paths are cross-boundary data a hostile
    repository picks; ``_safe_path`` is the chokepoint that renders them
    for messages and ledger details. ``repr`` of the string form is the
    stdlib's injection-safe rendering: every non-printable code point —
    LF, CR, ESC, NUL, DEL, C1, the bidi override — becomes a visible
    escape, the value stays quoted and one line, and ordinary text plus
    path separators keep their diagnostics. Mutation check: replace the
    helper body with ``str(value)`` and every raw hostile byte below
    reaches the rendering, which turns this red."""
    hostile = (
        "w1-r-security-all\nforged-ledger-line\r\x1b[31mred\x00tail"
        " \"quoted\" 'single' \x7fdel\xc2\x9bc1\u202ebidi dir/nested/leaf.txt"
    )
    rendered = pkg.runs_close._safe_path(hostile)
    assert rendered[0] == rendered[-1] == "'", rendered
    assert "\n" not in rendered and "\r" not in rendered, "the rendering is one line"
    for raw in ("\x1b", "\x00", "\x7f", "\x9c", "\u202e"):
        assert raw not in rendered, f"raw {raw!r} reached the rendering: {rendered}"
    for escaped in ("\\n", "\\r", "\\x1b", "\\x00", "\\x7f", "\\u202e"):
        assert escaped in rendered, f"the escaped form {escaped} is missing: {rendered}"
    assert "forged-ledger-line" in rendered and "dir/nested/leaf.txt" in rendered, \
        "ordinary text and path separators keep their diagnostics"


def test_the_probe_copy_refusal_renders_a_hostile_probe_path_safely(
    cascade: Ledger, monkeypatch, capsys
) -> None:
    """OBS wave A, the PROBE-COPY-FAILED sinks: the candidate path comes
    from the hostile repository's tree delta, so the refusal's ledger
    detail and its stdout line must carry it only through ``_safe_path`` —
    one line, every control byte an escaped form. Mutation check: render
    the path with ``str`` instead of the helper and the raw bytes reach
    the detail, which turns this red (the helper's own pin above)."""
    import errno as _errno

    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    hostile_name = f"{run_id}_probe\x1b[31mred\rforged\nline \"q\" \x7f\u202e.txt"
    worktree = cascade.repo / "wt" / f"cas-{run_id}"
    (worktree / hostile_name).write_text("probe bytes\n", encoding="utf-8")
    stale_ctx = cascade.ledger.read()
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    real_open = os.open

    def failing_open(path, flags, *args, **kwargs):
        if hostile_name in str(path):
            raise OSError(_errno.EACCES, "Permission denied", str(path))
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(cascade.pkg.runs_close.os, "open", failing_open)
    rc = cascade.pkg.runs_close.close(session, SimpleNamespace(run=run_id, abort=False))
    assert rc == 1
    refusals = [data for kind, data in cascade.events() if kind == "run_refused"]
    assert refusals and refusals[-1]["checks"][0]["code"] == "PROBE-COPY-FAILED"
    detail = refusals[-1]["checks"][0]["detail"]
    assert detail.startswith("'") and detail.endswith("': Permission denied"), \
        "the path renders quoted before the strerror"
    for raw in ("\n", "\r", "\x1b", "\x7f", "\u202e"):
        assert raw not in detail, f"raw {raw!r} reached the ledger detail: {detail}"
    assert "\\x1b" in detail and "\\n" in detail and "\\r" in detail, detail
    assert "Permission denied" in detail, "the strerror stays diagnosable"
    out = capsys.readouterr().out
    assert "\x1b" not in out and "\r" not in out and "\x7f" not in out, \
        "no raw hostile byte reaches stdout"
    assert cascade.ctx_is_open(run_id), "the run stays open over a failed probe copy"


def test_the_secret_hit_message_renders_a_hostile_filename_safely(cascade: Ledger) -> None:
    """OBS wave A, the SECRET-HIT sinks: the scanner hit of a hostile-named
    file reaches the run_refused ledger detail and the stdout line through
    one hostile-safe composition (``_safe_path``), while the structured
    ``secret_hit`` event keeps the raw file value — the record, not the
    message, the G6-audited boundary. Mutation check: compose the detail
    from the raw name and the ledger detail below turns hostile, which
    goes red."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    canary = "GCWCASCADE-CANARY-deadbeef00"
    hostile_name = f"{run_id}\x1b[31mred\rforged\nline \"q\" \x7f\u202e.md"
    run_dir = write_run(cascade.state, run_id, rows=full_rows(cascade, run_id), findings=finding_block(1))
    (run_dir / hostile_name).write_text(f"proof: the config holds {canary}\n", encoding="utf-8")
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 1 and "SECRET-HIT" in done.out
    marked = [line for line in done.lines if line.startswith("SECRET-HIT:")]
    assert len(marked) == 1, done.lines
    for raw in ("\x1b", "\r", "\x7f", "\u202e"):
        assert raw not in marked[0], f"raw {raw!r} reached the stdout line"
        assert raw not in done.out, f"raw {raw!r} reached stdout"
    assert "\\x1b" in marked[0] and "\\n" in marked[0] and "\\r" in marked[0], marked[0]
    assert canary not in done.out, "the value never echoes"
    hits = [data for kind, data in cascade.events() if kind == "secret_hit"]
    assert hits and hits[0]["file"] == f"runs/{run_id}/{hostile_name}", \
        "the event keeps the raw file value — the record, not the message"
    refusals = [data for kind, data in cascade.events() if kind == "run_refused"]
    assert refusals[-1]["checks"][0]["code"] == "SECRET-HIT"
    detail = refusals[-1]["checks"][0]["detail"]
    for raw in ("\n", "\r", "\x1b", "\x7f", "\u202e"):
        assert raw not in detail, f"raw {raw!r} reached the ledger detail: {detail}"
    assert "\\x1b" in detail and "\\n" in detail, detail
    assert cascade.ctx_is_open(run_id)


def test_the_mask_write_refusal_renders_a_hostile_path_safely(cascade: Ledger, monkeypatch) -> None:
    """OBS wave A, the SECRET-MASK-WRITE OSError sink: the masked-write
    failure of a hostile-named scan hit renders the path through
    ``_safe_path``. Mutation check: render with ``str`` and the raw bytes
    reach the detail, which turns this red (the helper's own pin)."""
    import importlib as _il
    for _name in [n for n in list(sys.modules) if n.startswith("gcw_cascade")]:
        del sys.modules[_name]
    sys.path.insert(0, str(cascade.pkg.tool))
    try:
        fresh_pkg = _il.import_module("gcw_cascade")
        secrets_module = _il.import_module("gcw_cascade.secrets")
        runs_close = _il.import_module("gcw_cascade.runs_close")
        Hit = secrets_module.Hit
        hostile_name = "findings\x1b[31mred\rforged\nline \"q\" \x7f\u202e.md"
        monkeypatch.setattr(
            runs_close, "_scan",
            lambda scanner, directory: [Hit(file=hostile_name, line=1, rule="x", end_line=0)],
        )

        def exploding_write(path, payload):
            raise OSError(28, "No space left on device")

        monkeypatch.setattr(runs_close, "atomic_write", exploding_write)
        run_dir = cascade.state / "runs" / "w1-r-security-all"
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / hostile_name).write_text("x", encoding="utf-8")
        with pytest.raises(fresh_pkg.CascadeError) as info:
            runs_close.secret_check(cascade.rules, run_dir, [], "")
        assert info.value.code == "SECRET-MASK-WRITE"
        detail = info.value.detail
        assert "No space left on device" in detail, "the strerror stays diagnosable"
        for raw in ("\n", "\r", "\x1b", "\x7f", "\u202e"):
            assert raw not in detail, f"raw {raw!r} reached the detail: {detail}"
        assert "\\x1b" in detail and "\\n" in detail and "\\r" in detail, detail
    finally:
        for _name in [n for n in list(sys.modules) if n.startswith("gcw_cascade")]:
            del sys.modules[_name]


def test_the_masked_copy_refusal_renders_a_hostile_path_safely(
    cascade: Ledger, tmp_path: Path, monkeypatch
) -> None:
    """OBS wave A, the SECRET-MASK-WRITE unwritten-copy sink: when the
    masked copy of a hostile-named staging hit is not written, the refusal
    renders the staging path through ``_safe_path``. Mutation check:
    render with ``str`` and the raw bytes reach the detail, which turns
    this red (the helper's own pin)."""
    import importlib as _il
    for _name in [n for n in list(sys.modules) if n.startswith("gcw_cascade")]:
        del sys.modules[_name]
    sys.path.insert(0, str(cascade.pkg.tool))
    try:
        fresh_pkg = _il.import_module("gcw_cascade")
        secrets_module = _il.import_module("gcw_cascade.secrets")
        runs_close = _il.import_module("gcw_cascade.runs_close")
        Hit = secrets_module.Hit
        hostile_name = "probe\x1b[31mred\rforged\nline \"q\"\u202e.txt"
        real_candidate = tmp_path / "candidate.txt"
        real_candidate.write_text("probe bytes\n", encoding="utf-8")

        def staging_scan(scanner, directory):
            if Path(directory).name.startswith("probe-scan-"):
                return [Hit(file=hostile_name, line=1, rule="x", end_line=0)]
            return []

        monkeypatch.setattr(runs_close, "_scan", staging_scan)
        monkeypatch.setattr(secrets_module, "write_masked", lambda *args: False)
        run_dir = cascade.state / "runs" / "w1-r-security-all"
        run_dir.mkdir(parents=True, exist_ok=True)
        with pytest.raises(fresh_pkg.CascadeError) as info:
            runs_close.secret_check(cascade.rules, run_dir, [("probe.txt", real_candidate)], "")
        assert info.value.code == "SECRET-MASK-WRITE"
        detail = info.value.detail
        assert "the masked copy was not written" in detail
        for raw in ("\n", "\r", "\x1b", "\x7f", "\u202e"):
            assert raw not in detail, f"raw {raw!r} reached the detail: {detail}"
        assert "\\x1b" in detail and "\\n" in detail and "\\r" in detail, detail
    finally:
        for _name in [n for n in list(sys.modules) if n.startswith("gcw_cascade")]:
            del sys.modules[_name]


# --- the masking covers the reported range (SEC F-1) ---


def test_mask_bytes_masks_the_whole_reported_range(pkg) -> None:
    """A multi-line secret body is masked whole: StartLine..EndLine all
    carry the marker; without an EndLine a small window around the start
    line is masked instead (SEC F-1)."""
    import importlib

    secrets = importlib.import_module("gcw_cascade.secrets")
    Hit = secrets.Hit
    text = "header\nbody line 2\nbody line 3\ntail\n"
    multi = [Hit(file="f.md", line=2, rule="pem-key", end_line=3)]
    out = secrets.mask_bytes(text.encode("utf-8"), multi).decode("utf-8")
    lines = out.split("\n")
    assert lines[1].startswith("[[gcw-cascade: line masked") and "body line 2" not in out
    assert lines[2].startswith("[[gcw-cascade: line masked") and "body line 3" not in out
    assert lines[0] == "header" and lines[3] == "tail", "unflagged lines pass through"

    single = [Hit(file="f.md", line=2, rule="pem-key", end_line=0)]
    out2 = secrets.mask_bytes(text.encode("utf-8"), single).decode("utf-8")
    assert "body line 2" not in out2 and "body line 3" not in out2, "the fallback window covers the neighbours"
    assert lines[0] == "header"


def test_the_sarif_line_reading_is_lenient(pkg) -> None:
    """A SARIF result whose startLine is not an int parses to line None —
    the same leniency _hit_keys applies; it never crashes the probe (Q-6)."""
    probe = pkg.probe
    report = '{"runs": [{"results": [{"ruleId": "R", "locations": [{"physicalLocation": {"artifactLocation": {"uri": "a.go"}, "region": {"startLine": "not-a-number"}}}]}]}]}'
    hits, parsed = probe._parse_hits(report, "sarif")
    assert parsed and hits == [("R", "a.go", None)]


# --- the hot path: one listing per command, a deadline on the batch (F-4) ---


def test_pack_view_lists_the_tree_once(pkg, monkeypatch, tmp_path) -> None:
    """The pack view derives every zone hash and line count from ONE tree
    listing per command — never a listing per zone (design F-4)."""
    ledger_suite = importlib.import_module("test_cascade_ledger")
    review = ledger_suite.reviewed(pkg, tmp_path)
    ctx = review.ledger.read()
    calls = {"n": 0}
    original = pkg.gitutil.ls_tree

    def counting(*args, **kwargs):
        calls["n"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(pkg.brief, "ls_tree", counting)
    pack = pkg.brief.pack_view(review.rules, ctx, review.repo, "all")
    assert pack.zones, "the pack renders"
    assert calls["n"] == 1, f"pack_view listed the tree {calls['n']} times"


def test_the_cat_file_batch_reader_carries_a_deadline(pkg, monkeypatch, tmp_path) -> None:
    """The batch reader carries _git's 600s deadline: a reader that never
    sees bytes fails with GIT-TIMEOUT and the git process is killed,
    instead of hanging forever (design F-4)."""
    import select as select_module

    mini_repo = tmp_path / "repo"
    shutil.copytree(FIXTURE / "tree", mini_repo, ignore=lambda d, names: ["stray"])
    subprocess.run(["git", "-C", str(mini_repo), "init", "-q", "-b", "main"], check=True)
    subprocess.run(["git", "-C", str(mini_repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(mini_repo), "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "x"], check=True)
    pin = subprocess.run(["git", "-C", str(mini_repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    entries = pkg.gitutil.ls_tree(mini_repo, pin)

    def never(*args, **kwargs):
        return ([], [], [])

    monkeypatch.setattr(pkg.gitutil, "GIT_TIMEOUT_S", 1)
    monkeypatch.setattr(pkg.gitutil.select, "select", never)
    with pytest.raises(pkg.gitutil.GitError) as info:
        pkg.gitutil.entry_line_counts(mini_repo, entries)
    assert info.value.code == "GIT-TIMEOUT"


def test_the_giterror_brief_neutralizes_hostile_stderr_bytes(pkg, monkeypatch) -> None:
    """OBS-SEC-W17-1 (round 19, CWE-150/CWE-117; rounds 19-bis through
    19-sexties complete the class): git stderr of a hostile
    repository reaches a terminal through ``exc.detail`` and the
    WORKTREE-KEPT warnings. ``_brief`` defends with three passes. The
    ANSI pattern removes CSI and two-character escape sequences entirely
    as units — string-type sequences (OSC, DCS, APC, PM) lose their
    introducer and the printable payload degrades to inert text,
    exercised below by an OSC case: its ESC introducer and BEL
    terminator are gone while the ``0;t`` payload survives as inert
    text. The two passes that follow are categorical: every control
    character except TAB and LF is removed, and every Unicode format
    character (category Cf, including Arabic Letter Mark U+061C and
    Mongolian Vowel Separator U+180E alongside the RTL override U+202E)
    is removed — the format-character class is closed by construction,
    present and future Unicode additions alike — so after all passes
    ``detail`` holds no ESC, no control character other than TAB and LF,
    and no Cf character. TAB and LF survive because the control-class
    range deliberately excludes ``\x09`` and ``\x0a`` — a gap in the
    range, not a named exception: a tab inside a word survives as text,
    and LF is what the ``" | "`` join needs.
    Ordinary text — before or after an escape sequence — survives, and
    the strip, the join and the 300-cap keep their behavior for stderr
    without hostile bytes. The comment's order claim — all removals
    precede the strip and the cap — is pinned behaviorally: on a
    >300-byte hostile payload whose escape sequence straddles the raw
    300-byte boundary, ``len(detail) == 300`` holds only when the subs
    run before the cut (cap-first leaves the removals to shrink the
    result below 300). No single layer alone carries the pin, and
    neither does the order: dropping the Cf pass, the catch-all ANSI
    alternative, the whole ANSI pass, the control-class pass or DEL from
    the control class, or cutting before the subs, all go red here."""
    S = pkg.gitutil
    hostile = (
        b"fatal: bad\x1b[31mred\r\nline two\x00tail\x08bel\x07ff\x0cvt\x0b"
        b"\xc2\x9bdel\x7fta\x09ble\xd8\x9c\xe1\xa0\x8e\x1b]0;t\x07"
        b"\xe2\x80\xaebidi\x1b"
    )

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, b"", hostile)

    monkeypatch.setattr(S.subprocess, "run", fake_run)
    with pytest.raises(S.GitError) as info:
        S._git(Path("/tmp"), ["status"])
    detail = info.value.detail
    for hostile_byte in ("\r", "\x00", "\x07", "\x08", "\x0b", "\x0c", "\x7f", "\x1b"):
        assert hostile_byte not in detail, detail
    assert "\x9b" not in detail, detail  # b"\xc2\x9b" decodes to the C1 control U+009B
    assert "\u061c" not in detail, detail  # b"\xd8\x9c" = Arabic Letter Mark U+061C (category Cf)
    assert "\u180e" not in detail, detail  # b"\xe1\xa0\x8e" = Mongolian Vowel Separator U+180E (category Cf)
    assert "\u202e" not in detail, detail  # b"\xe2\x80\xae" = RTL override U+202E (CWE-150)
    assert "bidi" in detail, "ordinary text around the bidi character survives"
    assert "0;t" in detail, "OSC payload degrades to inert text: ESC introducer and BEL terminator removed"
    assert "]" not in detail, detail  # the OSC introducer ESC ] is removed as a whole unit
    assert "[31m" not in detail, detail  # a CSI fragment must not survive as text either
    assert "fatal: bad" in detail and "red" in detail, "ordinary text before an escape survives"
    assert "line two" in detail and "tail" in detail, "ordinary text after an escape survives"
    assert "bel" in detail and "ff" in detail and "vt" in detail and "del" in detail, \
        "ordinary text around the class-pass bytes survives"
    assert "ta\x09ble" in detail, "TAB is outside the class and survives as text"
    assert " | " in detail, "the newline-to-' | ' convention survives"
    # stderr without hostile bytes keeps its behavior: strip, join, cap
    assert S._brief(b"plain one\ntwo\n") == "plain one | two"
    assert S._brief(b"a" * 400) == "a" * 300
    # The comment's order claim, behaviorally: both removals precede the
    # 300-cap, so the cap counts NEUTRALIZED characters. The escape
    # sequence here straddles the raw 300-byte boundary — cap-first would
    # cut it in half and the later removals would shrink the result below
    # 300, so the length assert below is red exactly under that mutation.
    long_hostile = b"head\x07tail" + b"m" * 289 + b"\x1b[31mRED\x1b[0m" + b"z" * 50
    long_detail = S._brief(long_hostile)
    assert len(long_detail) == 300, f"cap counts neutralized bytes, got {len(long_detail)}"
    assert "\x1b" not in long_detail and "\x07" not in long_detail, long_detail
    assert "[31m" not in long_detail and "[0m" not in long_detail, long_detail
    assert long_detail.startswith("head") and "tail" in long_detail and "RED" in long_detail, \
        "ordinary text around the removed bytes survives the cap"


# --- the brief render keeps stdout single-document (design F-8) ---


def test_a_missing_stack_profile_refuses_fail_closed(pkg, tmp_path, monkeypatch) -> None:
    """A language without a stack profile anywhere (canonical or plugin
    location) refuses BRIEF-REF-MISSING (SEC S-5): a plugin install must
    never silently render briefs without the stack checklists."""
    brief = pkg.brief
    view = SimpleNamespace(languages=("nolang",))
    with pytest.raises(brief.BriefError) as info:
        brief.stack_profiles_block(view)
    assert info.value.code == "BRIEF-REF-MISSING" and "nolang" in info.value.detail


def test_stack_profiles_resolve_from_the_plugin_location(pkg, tmp_path, monkeypatch) -> None:
    """SEC S-5's second outcome: a plugin install carries the profiles as a
    sibling of the skill (tool/../stack-profile), the canonical copy may be
    absent — resolution finds the plugin location and renders."""
    plugin_dir = tmp_path / "stack-profile"
    plugin_dir.mkdir()
    (plugin_dir / "go.md").write_text("# go checklist (plugin copy)\n", encoding="utf-8")
    monkeypatch.setattr(pkg.brief, "STACK_PROFILE_DIRS", (plugin_dir,))
    brief = pkg.brief
    view = SimpleNamespace(languages=("go",))
    block = brief.stack_profiles_block(view, track=[])
    assert "go checklist" in block


# --- the harvest reads the scanned staging (design F-2) ---


def test_close_harvests_the_scanned_staging_copy(cascade: Ledger, monkeypatch, tmp_path: Path) -> None:
    """The ``probes/`` copies are the bytes the scanner saw. The staging of
    ``secret_check`` is what close commits — swapping the worktree file
    after the scan changes nothing that is harvested."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    probe_name = f"{run_id}_probe.txt"
    (cascade.repo / probe_name).write_text("worktree bytes\n", encoding="utf-8")
    staging = tmp_path / "staged"
    staging.mkdir()
    (staging / probe_name).write_text("scanned bytes\n", encoding="utf-8")
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    runs_close = cascade.pkg.runs_close
    monkeypatch.setattr(
        runs_close, "secret_check",
        lambda rules, run_dir, candidates, recorded: ([], True, staging),
    )
    ctx = cascade.ledger.read()
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    rc = runs_close.close(session, SimpleNamespace(run=run_id, abort=False))
    assert rc == 0, "the credited close must succeed over the staged scan"
    harvested = (cascade.state / "probes" / run_id / probe_name).read_text(encoding="utf-8")
    assert harvested == "scanned bytes\n", "the staging copy is harvested, not a fresh worktree read"




def test_diff_rules_refuses_a_scanner_config_inside_the_tree(cascade: Ledger, tmp_path: Path) -> None:
    """SEC S4-2: diff --rules installs rules too — the containment guard
    fires there, not only at init."""
    inside = cascade.repo / "app" / "config.json"
    inside.write_text('{"rules": []}', encoding="utf-8")
    body = cascade.rules_path.read_text(encoding="utf-8").replace(
        str(cascade.rules.secrets.config), str(inside)
    )
    malicious = tmp_path / "rules-in-tree.toml"
    malicious.write_text(body, encoding="utf-8")
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "diff", "--rules", str(malicious))
    assert done.rc == 1 and "STATE-IN-TREE" in done.out, done.out + done.err
    assert [kind for kind, _ in cascade.events() if kind == "pin_moved"] == []


# --- the scanner config binding is re-verified (SEC S-2) ---


def test_close_refuses_a_scanner_config_that_moved(cascade: Ledger, tmp_path: Path) -> None:
    """The scanner config is bound at init by its digest (SEC S-2): the
    bytes rewritten after init neuter the secret boundary — close refuses
    SECRET-SCANNER instead of scanning with the attacker's allowlists.
    The shared fixture config is mutated and restored in the same test."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    rules = cascade.pkg.rules.load_rules(cascade.rules_path)
    config = rules.secrets.config
    original = config.read_bytes()
    try:
        config.write_text(
            original.decode("utf-8").replace("GCWCASCADE-CANARY", "NEVERMATCHES-ANYTHING"),
            encoding="utf-8",
        )
        write_run(cascade.state, run_id, rows=full_rows(cascade, run_id), findings=finding_block(1))
        done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                        "close", "--run", run_id)
        assert done.rc == 1 and "SECRET-SCANNER" in done.out, done.out + done.err
        assert [kind for kind, _ in cascade.events() if kind == "run_closed"] == []
    finally:
        config.write_bytes(original)


def test_probe_refuses_a_scanner_config_that_moved(cascade: Ledger, tmp_path: Path) -> None:
    """probe scans with the bound config too: a rewritten config refuses
    SECRET-SCANNER instead of scanning with allowlists it cannot detect."""
    install_analyzer(cascade, tmp_path, [{"RuleID": "go-vet", "File": "app/a.go", "StartLine": 3}],
                     exit_code=1, baseline=False)
    rules = cascade.pkg.rules.load_rules(cascade.rules_path)
    config = rules.secrets.config
    original = config.read_bytes()
    try:
        config.write_text("# rewritten\n", encoding="utf-8")
        done = probe(cascade, "--wave", "1")
        assert done.rc == 1 and "SECRET-SCANNER" in done.out, done.out + done.err
        assert [kind for kind, _ in cascade.events() if kind == "probe_result"] == []
    finally:
        config.write_bytes(original)


# --- the inlined key tracks the profile's real location (Q4-1) ---


def test_stack_profile_dir0_layout_survives_close(cascade: Ledger, tmp_path: Path, monkeypatch) -> None:
    """Canonical dir[0] layout: the profiles live beside the skill
    (skills/cascade-review/stack-profile). The inlined key must name the
    profile relative to TOOL_DIR.parent so close's re-hash resolves —
    a BRIEF-CHANGED on every close of every code-pack run was the bug."""
    canonical = cascade.pkg.tool.parent / "stack-profile"  # skills/cascade-review/stack-profile
    canonical.mkdir(parents=True, exist_ok=True)
    (canonical / "go.md").write_text("# canonical go checklist\n", encoding="utf-8")
    monkeypatch.setattr(cascade.pkg.brief, "STACK_PROFILE_DIRS", (canonical,))
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 0, done.out + done.err
    opened = [data for kind, data in cascade.events() if kind == "run_opened"][-1]
    assert any(key == "stack-profile/go.md" for key in opened["inlined"]), opened["inlined"]


# --- the dispute names its disputer; the export destination is owned (D4-3, D4-4) ---


def test_dispute_records_the_named_disputer(cascade: Ledger, tmp_path: Path) -> None:
    """D4-3: --by NAME records whoever contested — the ledger never pins
    the Tech Lead as the disputer of an independent contest."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id), findings=finding_block(1))
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 0, done.out + done.err
    refuted = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                       "decisions", "--refute", "F-1", "--evidence", "app/a.go:12 — checked")
    assert refuted.rc == 0, refuted.out + refuted.err  # D-1 exists now
    disputed = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                        "decisions", "--dispute", "D-1", "--by", "the reviewer",
                        "--reason", "the proof does not hold at the pin")
    assert disputed.rc == 0, disputed.out + disputed.err
    assert "— the reviewer:" in disputed.out
    event = [data for kind, data in cascade.events() if kind == "decision_disputed"][-1]
    assert event["by"] == "the reviewer"


def test_export_skips_to_next_free_id(cascade: Ledger, tmp_path: Path) -> None:
    """D4-4: a pre-existing destination the instrument did not create is
    never touched — the in-transaction recompute takes the next free id
    past it and the foreign bytes survive as they stood."""
    out = tmp_path / "cascade-exports"
    impostor = out / "E-1"
    impostor.mkdir(parents=True)
    (impostor / "payload.txt").write_text("not ours\n", encoding="utf-8")
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "export", "--out", str(out))
    # the in-Tx recompute takes the next free id past the destination;
    # the foreign directory survives untouched (impostor-bytes closed)
    assert done.rc == 0, done.out + done.err
    assert (out / "E-2" / "ledger.json").is_file(), "the set lands at the next free id"
    assert (impostor / "payload.txt").read_text(encoding="utf-8") == "not ours\n", "the foreign dir survives"


# --- the harvest failure is recorded, not silent (HARVEST-STAGED) ---


def test_a_failed_harvest_move_records_harvest_staged(cascade: Ledger, monkeypatch, tmp_path: Path) -> None:
    """The digests the close commits name the staged bytes — when the
    harvest move fails, the event's warnings carry HARVEST-STAGED and
    stderr names the staging (the wave-4 residual: the guard read the
    warning but nothing appended it)."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    probe_name = f"{run_id}_probe.txt"
    # the candidate must be a new file of the run's WORKTREE (the tree the
    # delta reads), not of the main checkout
    worktree = cascade.repo / "wt" / f"cas-{run_id}"
    (worktree / probe_name).write_text("probe bytes\n", encoding="utf-8")
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))

    # deterministic in-subprocess failure: the harvest destination is a
    # plain FILE, so _commit_harvest's rmtree raises NotADirectoryError
    (cascade.state / "probes").mkdir(parents=True, exist_ok=True)
    (cascade.state / "probes" / run_id).write_text("not a directory\n", encoding="utf-8")
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 0, done.out + done.err
    assert "HARVEST-STAGED" in done.err, "stderr names the staged probes"
    closed = [data for kind, data in cascade.events() if kind == "run_closed"][-1]
    assert "HARVEST-STAGED" in closed["warnings"], closed["warnings"]
    staging = cascade.state / "tmp"
    assert any(staging.glob("probe-scan-*")), "the staging survives with the digested bytes"
    assert not (cascade.state / "probes" / run_id).is_dir()


def test_a_failed_transaction_returns_the_harvest_to_staging(cascade: Ledger, monkeypatch, capsys) -> None:
    """Q9-1: the harvest lands BEFORE the one transaction — when the
    transaction fails after the harvest commit, the compensator returns
    probes/<run-id>/ to the staging (the retry re-harvests) and marks the
    state HARVEST-STAGED. The LedgerError path reaches the compensator too:
    its handler consumes the exception before the BaseException handler."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    probe_name = f"{run_id}_probe.txt"
    worktree = cascade.repo / "wt" / f"cas-{run_id}"
    (worktree / probe_name).write_text("probe bytes\n", encoding="utf-8")
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger,
        ctx=cascade.ledger.read(), rules=cascade.rules, tool=cascade.tool,
        toplevel=cascade.repo, json=False, state_explicit=True,
    )

    def collide(tx, events):
        raise cascade.pkg.ledger.LedgerError("SCHEMA", "finding id F-1 already in the ledger")

    monkeypatch.setattr(cascade.pkg.runs_close, "_append_finding_events", collide)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.pkg.runs_close.close(session, SimpleNamespace(run=run_id, abort=False))
    assert info.value.code == "ID-COLLISION", "the benign race translates to the retryable refusal"
    # the compensator ran: the probes are back in the staging, probes/ holds
    # no credited bytes, and stderr marks the state for the operator
    staged = list((cascade.state / "tmp").glob("probe-scan-*"))
    assert staged, "the returned probes sit in the staging"
    assert (staged[0] / probe_name).is_file(), "the probe bytes survive in the staging"
    assert not (cascade.state / "probes" / run_id).is_dir(), "no credited bytes without a record"
    assert "HARVEST-STAGED" in capsys.readouterr().err, "stderr marks the returned probes"


def test_the_compensators_own_move_failure_never_masks_the_refusal(cascade: Ledger, monkeypatch, capsys) -> None:
    """W11-Q3 (INFO-Q-11-1): the compensator's own move is guarded — when
    the return to staging fails (an OSError of the rename), the PRIMARY
    refusal (here ID-COLLISION) is what the command reports, the rollback
    outcome is a stderr warning, and the probes stay where the harvest
    committed them. Mutation check: delete the guard around the move and
    the OSError replaces the refusal, which turns this red."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    probe_name = f"{run_id}_probe.txt"
    worktree = cascade.repo / "wt" / f"cas-{run_id}"
    (worktree / probe_name).write_text("probe bytes\n", encoding="utf-8")
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    real_move = cascade.pkg.runs_close.shutil.move
    moves: list[str] = []

    def second_move_fails(src, dst, *args, **kwargs):
        moves.append(str(dst))
        if len(moves) == 2:  # 1: the harvest commit; 2: the compensator's return
            raise OSError(28, "No space left on device", str(dst))
        return real_move(src, dst, *args, **kwargs)

    monkeypatch.setattr(cascade.pkg.runs_close.shutil, "move", second_move_fails)

    def collide(tx, events):
        raise cascade.pkg.ledger.LedgerError("SCHEMA", "finding id F-1 already in the ledger")

    monkeypatch.setattr(cascade.pkg.runs_close, "_append_finding_events", collide)
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger,
        ctx=cascade.ledger.read(), rules=cascade.rules, tool=cascade.tool,
        toplevel=cascade.repo, json=False, state_explicit=True,
    )
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.pkg.runs_close.close(session, SimpleNamespace(run=run_id, abort=False))
    assert info.value.code == "ID-COLLISION", "the primary refusal survives the failing rollback"
    assert len(moves) == 2, "the compensator's move is the second one this close made"
    assert not list((cascade.state / "tmp").glob("probe-scan-*")), "the staging did not come back"
    assert (cascade.state / "probes" / run_id).is_dir(), "the probes stay where the harvest put them"
    err = capsys.readouterr().err
    assert "the harvest return to staging" in err and "failed" in err, (
        "stderr marks the failed return instead of the refusal the command reports"
    )


# --- the analyzer report is scanned before it lands (D-6) ---


def test_probe_report_lands_scanned_and_masked(cascade: Ledger, tmp_path: Path) -> None:
    """A byte enters the clean state directory only through scan and, on a
    hit, through mask_bytes (the secrets doctrine): a text-format analyzer
    report echoing a canary line lands in probe-reports/ MASKED — the raw
    value never survives, exactly like the close-path canary."""
    install_analyzer(
        cascade, tmp_path,
        ["proof: the config holds GCWCASCADE-CANARY-deadbeef00"],
        exit_code=0, baseline=False, report="text",
    )
    done = probe(cascade, "--wave", "1")
    landed = cascade.state / "probe-reports" / "1" / "stub.json"
    assert landed.is_file(), "the report lands either way"
    body = landed.read_text(encoding="utf-8")
    assert "GCWCASCADE-CANARY-deadbeef00" not in body, "the value never lands raw"
    assert "[[gcw-cascade: line masked" in body, "the flagged line carries the marker"


# --- the lock-time re-checks (design F-3) ---


def test_a_stale_open_refuses_when_the_run_id_is_taken(cascade: Ledger) -> None:
    """Two commands read the same ledger and both compute the next run id:
    the loser refuses under the lock — it never folds as a resume."""
    stale_ctx = cascade.ledger.read()  # no runs yet
    first = cascade.open_in_process()
    assert first.rc == 0, first.session and ""
    session = first.session
    object.__setattr__(session, "ctx", stale_ctx)  # the state the loser saw
    ns = SimpleNamespace(wave=1, **{"pass": "R"}, leg="security", pack="all",
                         model="m (z)", consent="card cascade-fullproject", resume=None)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.pkg.runs_open.open_(session, ns)
    assert info.value.code == "ID-COLLISION", "a benign id race is a retryable refusal"
    kinds = [kind for kind, _ in cascade.events()]
    assert kinds.count("run_opened") == 1
    # D-5: the refused loser must not delete the brief the winner bound —
    # the file was already on disk, so it belongs to the first writer.
    winner_brief = cascade.state / "briefs" / "w1-r-security-all.md"
    assert winner_brief.is_file(), "the winner's brief survives the loser's rollback"
    binding = [data for kind, data in cascade.events() if kind == "run_opened"][-1]["brief"]
    import hashlib as _h
    assert _h.sha256(winner_brief.read_bytes()).hexdigest() == binding["sha256"].split(":")[1]


def test_a_stale_attest_refuses_when_the_run_closed(cascade: Ledger) -> None:
    """The ordinal and the liveness of the run are derived inside the
    transaction: an attest that prepared against an open run refuses when
    the run was closed in the meantime, and records nothing."""
    run_id = open_run(cascade)
    stale_ctx = cascade.ledger.read()  # the run is open here
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id, "--abort")
    assert done.rc == 0, done.out + done.err
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    ns = SimpleNamespace(run=run_id)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.pkg.attest.attest(session, ns)
    assert info.value.code == "RUN-NOT-OPEN"
    assert not [kind for kind, _ in cascade.events() if kind == "attestation"]


def test_a_stale_close_refuses_and_credits_once(cascade: Ledger, monkeypatch, tmp_path: Path) -> None:
    """Two closes of one run read the same state: the loser refuses under
    the lock — the looks and the figures are recorded once (design D-1)."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    stale_ctx = cascade.ledger.read()  # the run is open here
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 0, done.out + done.err
    # Bypass the pre-transaction steps (the winner's credit already
    # removed the worktree): the seam under test is the transaction's own
    # re-check, so the loser reaches step 11 with a stale context.
    monkeypatch.setattr(cascade.pkg.runs_close, "_candidate_probes",
                        lambda repo, worktree, pin, run_id: ((), []))
    monkeypatch.setattr(cascade.pkg.runs_close, "secret_check",
                        lambda rules, run_dir, candidates, recorded: ([], True, None))
    # the loser now refuses WORKTREE-DIR pre-transaction (the winner's
    # credit removed the worktree; S5-3) — the recorded evidence stays
    # exactly the winner's: one close, ten looks, no doubles
    rc = cascade.pkg.runs_close.close(session, SimpleNamespace(run=run_id, abort=False))
    assert rc == 1, "the loser is refused"
    assert [kind for kind, _ in cascade.events() if kind == "run_closed"].count("run_closed") == 1
    assert len([kind for kind, _ in cascade.events() if kind == "look_credited"]) == 10


def test_a_stale_closure_of_a_finding_refuses(cascade: Ledger, tmp_path: Path) -> None:
    """Two concurrent closures of one finding: the loser refuses under the
    lock — the closure is recorded once (design D-1)."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id), findings=finding_block(1))
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 0, done.out + done.err  # F-1 is recorded, open
    stale_ctx = cascade.ledger.read()  # the finding is open here
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    # the winner closes the finding through the fresh subprocess path
    winner = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                      "decisions", "--refute", "F-1", "--evidence", "app/a.go:12 — checked by the caller")
    assert winner.rc == 0, winner.out + winner.err
    # the loser planned against the stale state: refused under the lock
    ns = SimpleNamespace(refute="F-1", evidence="app/a.go:12 — checked by the caller",
                         fix=None, commit=None, accept=None, authority=None,
                         dispute=None, settle=None, outcome=None, reference=None,
                         reason=None, list_decisions=False)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        importlib.import_module("gcw_cascade.decisions").decisions(session, ns)
    assert info.value.code == "FINDING-NOT-OPEN"
    closures = [data for kind, data in cascade.events() if kind == "decision_recorded"]
    assert len(closures) == 1, "the closure is recorded once"


def test_a_stale_decision_takes_the_id_the_lock_sees(cascade: Ledger, tmp_path: Path) -> None:
    """Two concurrent closures of DIFFERENT findings: the loser planned its
    id from a stale context, but the id derives inside the transaction
    (S5-5's doctrine) — both closures land, none collides (S5-6)."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id),
              findings=finding_block(1) + "\n\n" + finding_block(2, file="app/z.go", line=2))
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 0, done.out + done.err  # F-1 and F-2 are recorded, open
    stale_ctx = cascade.ledger.read()  # D-1 is the next id here
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    # the winner closes F-1 and takes D-1 through the fresh subprocess path
    winner = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                      "decisions", "--refute", "F-1", "--evidence", "app/a.go:12 — checked by the caller")
    assert winner.rc == 0 and "D-1" in winner.out, winner.out + winner.err
    # the loser closes F-2 planning D-1 too: the id recomputes under the lock
    ns = SimpleNamespace(refute="F-2", evidence="app/b.go:12 — checked by the caller",
                         fix=None, commit=None, accept=None, authority=None,
                         dispute=None, settle=None, outcome=None, reference=None,
                         reason=None, list_decisions=False)
    rc = importlib.import_module("gcw_cascade.decisions").decisions(session, ns)
    assert rc == 0, rc
    closures = {data["id"]: data["finding"]
                for kind, data in cascade.events() if kind == "decision_recorded"}
    assert closures == {"D-1": "F-1", "D-2": "F-2"}, closures


# --- QW-2 tail: the remaining in-lock codes get their red-turning pins ---


def test_open_refuses_a_wave_skip_inside_the_lock(cascade: Ledger) -> None:
    """The wave ceiling is re-checked under the lock against the state the
    lock sees. The fold is monotone in real ledgers, so a context that
    plans from a HIGHER wave than the ledger shows is a divergent read —
    exactly the one it must not bind: the transaction refuses WAVE-SKIP."""
    from dataclasses import replace as dc_replace

    stale_ctx = dc_replace(cascade.ledger.read(), wave=5)
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    ns = SimpleNamespace(wave=3, **{"pass": "R"}, leg="security", pack="all",
                         model="m (z)", consent="card cascade-fullproject", resume=None)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.pkg.runs_open.open_(session, ns)
    assert info.value.code == "WAVE-SKIP"
    assert [kind for kind, _ in cascade.events() if kind == "run_opened"] == []


def test_resume_refuses_a_retarget_of_the_run(cascade: Ledger) -> None:
    """A resume continues the run it names (design D-4): a --wave naming
    another wave than the run records is a RESUME-MISMATCH, before any
    state is touched."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    before = [kind for kind, _ in cascade.events()]
    done = cascade.open("--resume", run_id, "--wave", "2")
    assert done.rc == 1 and "RESUME-MISMATCH" in done.out, done.out + done.err
    assert [kind for kind, _ in cascade.events()] == before, "the refusal writes nothing"


def test_resume_refuses_an_unreadable_run_dir(cascade: Ledger) -> None:
    """A quarantine file that exists but cannot be read refuses
    RUN-DIR-UNREADABLE (the OSError branch, not the fresh-run
    FileNotFoundError): the resume must not silently continue from an
    empty done-set."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    run_dir = cascade.state / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "coverage.tsv").mkdir()  # a directory: read_text raises IsADirectoryError
    done = cascade.open("--resume", run_id)
    assert done.rc == 1 and "RUN-DIR-UNREADABLE" in done.out, done.out + done.err
    openings = [kind for kind, _ in cascade.events() if kind == "run_opened"]
    assert openings == ["run_opened"], "only the original opening — the resume wrote nothing"


def test_open_refuses_a_brief_rewritten_inside_the_lock(cascade: Ledger, monkeypatch) -> None:
    """Q4-3: the brief bytes the lock sees must be the bytes THIS open
    rendered — a rewrite landing in the window between the atomic write
    and the transaction is a BRIEF-WRITE-RACED, never a bound spurious
    BRIEF-CHANGED waiting at close."""
    real_create = cascade.pkg.runs_open._exclusive_create

    def write_then_race(path, payload):
        real_create(path, payload)
        if path.name == "w1-r-security-all.md":
            path.write_bytes(payload + b"\n<!-- a concurrent open rewrote the brief -->\n")

    monkeypatch.setattr(cascade.pkg.runs_open, "_exclusive_create", write_then_race)
    stale_ctx = cascade.ledger.read()
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    ns = SimpleNamespace(wave=1, **{"pass": "R"}, leg="security", pack="all",
                         model="m (z)", consent="card cascade-fullproject", resume=None)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.pkg.runs_open.open_(session, ns)
    assert info.value.code == "BRIEF-WRITE-RACED"
    assert [kind for kind, _ in cascade.events() if kind == "run_opened"] == []
    # W11-Q2, the in-lock refusal's other exit: the BaseException compensator
    # leg ran, so the worktree this open created and the brief it wrote are
    # gone with the refusal — the invariant the rollback comment states.
    assert not cascade.pkg.runs_open.run_worktree(cascade.repo, "w1-r-security-all").exists(), \
        "the created worktree is removed with the raced brief too (W11-Q2)"
    assert not (cascade.state / "briefs" / "w1-r-security-all.md").is_file(), \
        "the brief of the refused open is removed with it (W11-Q2)"


def test_open_refuses_when_the_brief_cannot_be_written(cascade: Ledger, monkeypatch) -> None:
    """A brief write that fails refuses BRIEF-WRITE-FAILED before the run
    enters the ledger, and the worktree this open created goes with it
    (Q4-3; W8-T5)."""
    def exploding_write(path, payload):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(cascade.pkg.runs_open, "_exclusive_create", exploding_write)
    stale_ctx = cascade.ledger.read()
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    ns = SimpleNamespace(wave=1, **{"pass": "R"}, leg="security", pack="all",
                         model="m (z)", consent="card cascade-fullproject", resume=None)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.pkg.runs_open.open_(session, ns)
    assert info.value.code == "BRIEF-WRITE-FAILED"
    assert [kind for kind, _ in cascade.events() if kind == "run_opened"] == []
    assert not cascade.pkg.runs_open.run_worktree(cascade.repo, "w1-r-security-all").exists(), \
        "the created worktree is removed with the failed brief (Q4-3)"


def test_a_ledger_error_in_the_open_transaction_rolls_the_open_back(cascade: Ledger, monkeypatch) -> None:
    """W11-Q2: the LedgerError handler of the open transaction compensates
    like the BaseException one — the two-handler discipline runs_close
    keeps. A LedgerError from under the lock leaves no worktree and no
    brief of the run's own: the invariant the rollback comment states
    holds on BOTH exit paths. (The ID-COLLISION race keeps the winner's
    brief on disk — design D-5 — and stays pinned by the stale-open test.)
    Mutation check: delete the compensator call of the LedgerError handler
    and the worktree and the brief below survive, which turns this red."""
    def explode(*args, **kwargs):
        raise cascade.pkg.ledger.LedgerError("SCHEMA", "the injected ledger failure")

    monkeypatch.setattr(cascade.pkg.runs_open, "_sha256_file", explode)
    with pytest.raises(cascade.pkg.ledger.LedgerError):
        cascade.open_in_process()
    assert not cascade.pkg.runs_open.run_worktree(cascade.repo, "w1-r-security-all").exists(), \
        "the created worktree is removed on the LedgerError path too (W11-Q2)"
    assert not (cascade.state / "briefs" / "w1-r-security-all.md").is_file(), \
        "the fresh brief is removed with the refused open (W11-Q2)"
    assert [kind for kind, _ in cascade.events() if kind == "run_opened"] == []


def test_a_refused_resume_restores_the_brief_it_overwrote(cascade: Ledger, monkeypatch) -> None:
    """W11-Q2, the resume branch of the open compensator (runs_open's
    ``_rollback_open``): a resume overwrites the run's brief BEFORE the
    transaction; when the transaction refuses (here an injected LedgerError),
    the exact bytes the resume read are restored — a brief that was already
    on disk belongs to whoever wrote it first (design D-5), and the refused
    resume leaves it as it found it. The quarantine's one fully read zone
    makes the resumed brief name one zone fewer than the brief on disk, so
    the overwrite and the restore differ in bytes. Mutation check: delete
    the restore branch and the brief keeps the resume's rendered bytes,
    which turns this red."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    brief_path = cascade.state / "briefs" / f"{run_id}.md"
    original = brief_path.read_bytes()
    # A quarantine with one fully read zone: the resumed brief then lists one
    # zone fewer than the fresh brief on disk, so the overwrite and the
    # restore differ in bytes and the restore is observable.
    run_dir = cascade.state / "runs" / run_id
    run_dir.mkdir(parents=True)
    (run_dir / "coverage.tsv").write_text("lib\tw1-r-security-all\tfully\tok\n", encoding="utf-8")

    def explode(*args, **kwargs):
        raise cascade.pkg.ledger.LedgerError("SCHEMA", "the injected ledger failure")

    monkeypatch.setattr(cascade.pkg.runs_open, "_sha256_file", explode)
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger,
        ctx=cascade.ledger.read(), rules=cascade.rules, tool=cascade.tool,
        toplevel=cascade.repo, json=False, state_explicit=True,
    )
    ns = SimpleNamespace(wave=1, **{"pass": "R"}, leg="security", pack="all",
                         model="m (z)", consent="card cascade-fullproject", resume=run_id)
    with pytest.raises(cascade.pkg.ledger.LedgerError):
        cascade.pkg.runs_open.open_(session, ns)
    assert brief_path.read_bytes() == original, "the resume restored the exact bytes it read"
    openings = [kind for kind, _ in cascade.events() if kind == "run_opened"]
    assert openings == ["run_opened"], "only the original opening stands"


def test_a_failed_open_rollback_never_masks_the_refusal(cascade: Ledger, monkeypatch, capsys) -> None:
    """QW-12-2 (SEC-W12-2): the open compensator is guarded like the close
    one (W11-Q3) — when the rollback itself fails (an injected GitError out
    of the worktree removal), the PRIMARY refusal (here ID-COLLISION) is
    what the command reports, the rollback outcome is a stderr warning, and
    the worktree the refused open created stays on disk for the operator to
    remove. Mutation check: un-guard the rollback and the GitError replaces
    the refusal, which turns this red."""
    def explode(*args, **kwargs):
        raise cascade.pkg.ledger.LedgerError(
            "SCHEMA", "run 'w1-r-security-all' already in the ledger"
        )

    monkeypatch.setattr(cascade.pkg.runs_open, "_sha256_file", explode)

    def failing_remove(repo, worktree):
        raise cascade.pkg.gitutil.GitError("GIT", "the injected worktree removal failure")

    monkeypatch.setattr(cascade.pkg.runs_open, "worktree_remove", failing_remove)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.open_in_process()
    assert info.value.code == "ID-COLLISION", "the primary refusal survives the failing rollback"
    err = capsys.readouterr().err
    assert "the open rollback" in err and "failed" in err, (
        "stderr marks the failed rollback instead of the refusal the command reports"
    )
    assert cascade.pkg.runs_open.run_worktree(cascade.repo, "w1-r-security-all").exists(), \
        "the worktree the refused open created stays when its removal failed"


def test_a_reused_worktrees_rollback_names_it_as_left_in_place(cascade: Ledger, monkeypatch, capsys) -> None:
    """R17-1/R17-2: the restore-guard's worktree clause used to claim the
    worktree is "either already removed or its own warning above reports
    why it remains" — true only when the open CREATED the worktree (the
    shared helper then removed it or printed its own warning before the
    guard). On the reused path — a resume over the first open's own
    worktree, still registered at the pin, so ``created`` stays False —
    the rollback removes nothing and the helper never runs, and both horns
    of the claim were false. The clause now composes on ``created``: a
    reused worktree is reported as left in place — it belongs to the run.
    Mutation check: revert to the unconditional clause and the warning
    below promises a removal (or a helper warning) that never happened,
    which turns this red."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    # The attestation lets the resume past its pre-transaction checks, and
    # the injected LedgerError out of the brief's sha (the tx.append of
    # run_opened) refuses INSIDE the transaction — while the first open's
    # worktree sits registered at the pin, so the resume reuses it
    # (created=False) and the rollback skips the removal entirely.
    # A quarantine with one fully read zone makes the resumed brief differ
    # from the brief on disk, so the overwrite and the failed restore are
    # both observable.
    run_dir = cascade.state / "runs" / run_id
    run_dir.mkdir(parents=True)
    (run_dir / "coverage.tsv").write_text("lib\tw1-r-security-all\tfully\tok\n", encoding="utf-8")
    brief_path = cascade.state / "briefs" / f"{run_id}.md"
    original = brief_path.read_bytes()

    def explode(*args, **kwargs):
        raise cascade.pkg.ledger.LedgerError("SCHEMA", "the injected ledger failure")

    monkeypatch.setattr(cascade.pkg.runs_open, "_sha256_file", explode)
    calls = {"n": 0}
    real_write = cascade.pkg.runs_open.atomic_write

    def failing_restore(path, payload):
        calls["n"] += 1
        if calls["n"] == 2:  # the first write is the resume's own brief overwrite
            raise OSError(28, "the injected brief restore failure")
        real_write(path, payload)

    monkeypatch.setattr(cascade.pkg.runs_open, "atomic_write", failing_restore)
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger,
        ctx=cascade.ledger.read(), rules=cascade.rules, tool=cascade.tool,
        toplevel=cascade.repo, json=False, state_explicit=True,
    )
    ns = SimpleNamespace(wave=1, **{"pass": "R"}, leg="security", pack="all",
                         model="m (z)", consent="card cascade-fullproject", resume=run_id)
    with pytest.raises(cascade.pkg.ledger.LedgerError) as info:
        cascade.pkg.runs_open.open_(session, ns)
    assert "the injected ledger failure" in info.value.detail, \
        "the primary failure survives the failed restore"
    assert calls["n"] == 2, "the restore was attempted after the resume's own overwrite"
    assert brief_path.read_bytes() != original, \
        "the failed restore leaves the brief as the resume overwrote it"
    err = capsys.readouterr().err
    assert "the open rollback" in err and "failed" in err, (
        "stderr marks the failed rollback instead of the refusal the command reports"
    )
    assert "the injected brief restore failure" in err, \
        "the warning carries the restore failure's own text"
    assert "the worktree was reused and is left in place — it belongs to the run" in err, (
        "the guard names the reused worktree instead of promising a removal that never happened"
    )
    assert "already removed" not in err and "its own warning above" not in err, (
        "the warning promises neither a removal nor a helper warning that never ran"
    )
    assert cascade.pkg.runs_open.run_worktree(cascade.repo, run_id).exists(), \
        "the reused worktree stays on disk — it belongs to the run"


def test_a_fresh_open_reusing_a_worktree_rollback_names_it_as_left_from_an_earlier_open(cascade: Ledger, monkeypatch, capsys) -> None:
    """R18-1's third worktree clause (R19b-2): a fresh open (``resume``
    None) for a run id whose worktree already sits registered at the
    pin. The injected ``_sha256_file`` failure raises the ledger's
    SCHEMA "already in the ledger" error — what a second run_opened for
    a recorded id produces under the lock — and the real SCHEMA →
    ID-COLLISION mapping (runs_open.py:499-503) turns it into the
    refusal; the fresh open reuses the registered worktree with
    ``created`` False, and its rollback removes nothing. The clause
    surfaces when the fresh open's own brief restore fails: with no
    brief on disk beforehand (``previous_brief`` None) a fresh open
    restores by unlinking the brief it wrote, and the path-filtered
    ``Path.unlink`` monkeypatch makes exactly that unlink raise — the
    filter is point-precise, ``atomic_write`` replaces through a fresh
    temporary and never unlinks the target. Corner facts, per the code:
    the render form of this path (``previous_brief`` None, the restore
    a failed unlink) is the crashed-open-leftover reuse's shape — no
    recorded run exists to own the worktree or a brief — and that is
    the corner where this warning renders; in the real duplicate
    run_opened corner the refusal under the lock hits while the live
    run of the id owns the worktree and the brief (the ledger recorded
    it), the rollback there is a silent no-op (design D-5: a fresh open
    removes only a brief it created) and the clause does not render —
    ID-COLLISION is that corner's refusal code. The asserts pin the
    exact third form, the absence of the two other clause forms, the
    brief left on disk and the worktree kept. Mutation directions, all
    load-bearing: rewording or dropping the third clause; substituting
    either of the two other clause forms ("either already removed",
    "belongs to the run"); swallowing the rollback-failure warning;
    dropping the SCHEMA → ID-COLLISION remap; letting the unlink
    succeed (the brief would be gone); removing the reused worktree in
    the rollback."""
    wt = cascade.pkg.runs_open.run_worktree(cascade.repo, "w1-r-security-all")
    wt.parent.mkdir(parents=True, exist_ok=True)
    cascade.pkg.gitutil.worktree_add(cascade.repo, wt, cascade.pin)

    def explode(*args, **kwargs):
        raise cascade.pkg.ledger.LedgerError(
            "SCHEMA", "run 'w1-r-security-all' already in the ledger"
        )

    monkeypatch.setattr(cascade.pkg.runs_open, "_sha256_file", explode)
    brief_path = cascade.state / "briefs" / "w1-r-security-all.md"
    real_unlink = Path.unlink

    def failing_unlink(self, missing_ok=False):
        if self == brief_path:  # the fresh open's brief restore is this unlink
            raise OSError(1, "the injected brief restore failure")
        return real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", failing_unlink)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.open_in_process()
    assert info.value.code == "ID-COLLISION", "the primary refusal survives the failed restore"
    err = capsys.readouterr().err
    assert "the open rollback" in err and "failed" in err, (
        "stderr marks the failed rollback instead of the refusal the command reports"
    )
    assert "the worktree was reused from an earlier open and is left in place" in err, (
        "the fresh reuse names the earlier open instead of claiming a removal or a live owner"
    )
    assert "either already removed" not in err and "belongs to the run" not in err, (
        "neither of the two other clause forms leaks into the fresh-reuse warning"
    )
    assert brief_path.exists(), "the failed restore leaves the brief the refused open wrote"
    assert wt.exists(), "the reused worktree stays on disk — left in place"


def test_the_open_rollback_reports_a_refused_worktree_removal(cascade: Ledger, monkeypatch, capsys) -> None:
    """CASC-13-1: ``worktree_remove`` reports its refusal by RETURN VALUE
    ("busy" / "git-refused: ..."); a target that is not a linked worktree
    of the repository raises GitError (the guard below catches it). The
    round-12 guard caught only
    the exceptions, so a refused removal left the fresh worktree on disk
    without a word. The rollback now maps the return to the close
    compensator's codes (WORKTREE-IN-USE for a busy worktree, WORKTREE-KEPT
    with the reason otherwise) and prints them to stderr, and the REST of
    the rollback (the brief) still runs. Mutation check: stop reading the
    return value and no WORKTREE-IN-USE reaches stderr, which turns this
    red."""
    def explode(*args, **kwargs):
        raise cascade.pkg.ledger.LedgerError(
            "SCHEMA", "run 'w1-r-security-all' already in the ledger"
        )

    monkeypatch.setattr(cascade.pkg.runs_open, "_sha256_file", explode)

    def busy_remove(repo, worktree):
        return "busy"

    monkeypatch.setattr(cascade.pkg.runs_open, "worktree_remove", busy_remove)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.open_in_process()
    assert info.value.code == "ID-COLLISION", "the primary refusal survives the busy rollback"
    err = capsys.readouterr().err
    assert "WORKTREE-IN-USE" in err, (
        "the busy worktree is named the close compensator's way, on stderr"
    )
    assert "WORKTREE-KEPT" not in err, "a busy worktree is never misreported as a git refusal"
    assert not (cascade.state / "briefs" / "w1-r-security-all.md").is_file(), \
        "the fresh brief is still removed: the rollback continues past the busy worktree"
    assert cascade.pkg.runs_open.run_worktree(cascade.repo, "w1-r-security-all").exists(), \
        "the busy worktree stays on disk for the operator to remove"


def test_the_render_failure_rollback_reports_a_refused_worktree_removal(cascade: Ledger, monkeypatch, capsys) -> None:
    """R14-9, the class of CASC-13-1 completed (canon rule 6: fix the
    class, not the instance): the render-failure cleanup of the open — the
    ``except`` around the catalogue read and the render — removes the
    created worktree too, and a busy removal must be reported the close
    compensator's way on stderr instead of being discarded silently; the
    primary failure of the render is re-raised untouched. Mutation check:
    revert to the discarded return value and no WORKTREE-IN-USE reaches
    stderr, which turns this red."""
    def explode(*args, **kwargs):
        raise ValueError("the injected render failure")

    def busy_remove(repo, worktree):
        return "busy"

    monkeypatch.setattr(cascade.pkg.runs_open, "_render_brief", explode)
    monkeypatch.setattr(cascade.pkg.runs_open, "worktree_remove", busy_remove)
    with pytest.raises(ValueError):
        cascade.open_in_process()
    err = capsys.readouterr().err
    assert "WORKTREE-IN-USE" in err, "the busy worktree is named on stderr, the compensator's way"
    assert "WORKTREE-KEPT" not in err, "a busy worktree is never misreported as a git refusal"
    assert cascade.pkg.runs_open.run_worktree(cascade.repo, "w1-r-security-all").exists(), \
        "the busy worktree stays on disk for the operator to remove"


def test_the_brief_write_failure_rollback_reports_a_refused_worktree_removal(cascade: Ledger, monkeypatch, capsys) -> None:
    """R14-9, the second site of the same class: the BRIEF-WRITE-FAILED
    path removes the created worktree, and a busy removal must be reported
    on stderr — the refusal keeps the write failure in its detail (OBS
    wave A folds the kept-worktree code after it). Mutation check: revert
    to the discarded return value and no WORKTREE-IN-USE reaches stderr,
    which turns this red."""
    def failing_write(path, payload):
        raise OSError(28, "the injected brief write failure")

    def busy_remove(repo, worktree):
        return "busy"

    monkeypatch.setattr(cascade.pkg.runs_open, "_exclusive_create", failing_write)
    monkeypatch.setattr(cascade.pkg.runs_open, "worktree_remove", busy_remove)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.open_in_process()
    assert info.value.code == "BRIEF-WRITE-FAILED", "the primary refusal survives the busy rollback"
    assert "the injected brief write failure" in info.value.detail
    err = capsys.readouterr().err
    assert "WORKTREE-IN-USE" in err, "the busy worktree is named on stderr, the compensator's way"
    assert "WORKTREE-KEPT" not in err, "a busy worktree is never misreported as a git refusal"
    assert not (cascade.state / "briefs" / "w1-r-security-all.md").is_file(), \
        "the failed write left no brief: the refusal refuses the run whole"


def test_the_render_failure_rollback_reports_a_kept_worktree_with_its_reason(cascade: Ledger, monkeypatch, capsys) -> None:
    """R15-5: the positive WORKTREE-KEPT leg of the shared removal helper —
    a removal that comes back ``git-refused: <detail>`` (the return-value
    refusal that is not busy) must reach stderr as WORKTREE-KEPT with the
    detail, and the primary failure must survive untouched. One pin covers
    all three cleanup sites: R15-4 collapsed them onto the one shared
    helper, so the render-failure site here stands for the brief-write
    site and for the rollback too (the rollback's raised-GitError leg is
    ``test_a_failed_open_rollback_never_masks_the_refusal``). Mutation
    check: map the git-refused return to the busy message and no
    WORKTREE-KEPT reaches stderr, which turns this red."""
    def explode(*args, **kwargs):
        raise ValueError("the injected render failure")

    def refused_remove(repo, worktree):
        return "git-refused: fatal: the injected worktree removal refusal"

    monkeypatch.setattr(cascade.pkg.runs_open, "_render_brief", explode)
    monkeypatch.setattr(cascade.pkg.runs_open, "worktree_remove", refused_remove)
    with pytest.raises(ValueError):
        cascade.open_in_process()
    err = capsys.readouterr().err
    assert "WORKTREE-KEPT" in err, "the kept worktree is named on stderr, the compensator's way"
    assert "git-refused: fatal: the injected worktree removal refusal" in err, \
        "the WORKTREE-KEPT line carries git's own detail"
    assert "WORKTREE-IN-USE" not in err, "a git-refused removal is never misreported as a busy worktree"
    assert cascade.pkg.runs_open.run_worktree(cascade.repo, "w1-r-security-all").exists(), \
        "the refused worktree stays on disk for the operator to remove"


def test_the_render_failure_rollback_reports_a_bare_exception_from_the_removal(
    cascade: Ledger, monkeypatch, capsys
) -> None:
    """R16-2: the shared removal helper's bare-Exception leg — a removal
    that raises a plain (non-GitError) exception must reach stderr as a
    WORKTREE-KEPT warning carrying the exception's text, and the render's
    own failure must survive untouched (the compensator never raises, so
    a cleanup leg stays a cleanup leg). The render-failure site stands for
    all three cleanup sites on the shared helper. Mutation check: remove
    the ``except Exception`` leg of the helper and the RuntimeError
    escapes it, replacing the render failure, which turns this red."""
    def explode(*args, **kwargs):
        raise ValueError("the injected render failure")

    def exploding_remove(repo, worktree):
        raise RuntimeError("boom")

    monkeypatch.setattr(cascade.pkg.runs_open, "_render_brief", explode)
    monkeypatch.setattr(cascade.pkg.runs_open, "worktree_remove", exploding_remove)
    with pytest.raises(ValueError):
        cascade.open_in_process()
    err = capsys.readouterr().err
    assert "WORKTREE-KEPT" in err, "the kept worktree is named on stderr, the compensator's way"
    assert "boom" in err, "the WORKTREE-KEPT warning carries the removal exception's text"
    assert cascade.pkg.runs_open.run_worktree(cascade.repo, "w1-r-security-all").exists(), \
        "the unremoved worktree stays on disk for the operator to remove"


# --- OBS wave A: the open rollback ends fail-closed, not with prose ---


def test_the_duplicate_id_refusal_carries_the_kept_worktree_code(
    cascade: Ledger, monkeypatch, capsys
) -> None:
    """OBS wave A (the "remove the leftovers by hand" tail, the G5
    verdict backlog): the destructive branch of the duplicate-id refusal
    — the rollback that removes the worktree this open created — ends in
    the explicit kept-worktree code, not in a human instruction. When the
    removal cannot clean up, the mapped code rides in the ID-COLLISION
    detail (the command stays fail-closed: the code is machine-actionable
    and the stderr warning states the leftover state instead of directing
    a person). Mutation check: drop the fold of the kept code and the
    detail loses WORKTREE-IN-USE; resurrect the by-hand tail and the
    negative assert goes red — both turn this test red."""
    def explode(*args, **kwargs):
        raise cascade.pkg.ledger.LedgerError(
            "SCHEMA", "run 'w1-r-security-all' already in the ledger"
        )

    monkeypatch.setattr(cascade.pkg.runs_open, "_sha256_file", explode)

    def busy_remove(repo, worktree):
        return "busy"

    monkeypatch.setattr(cascade.pkg.runs_open, "worktree_remove", busy_remove)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.open_in_process()
    assert info.value.code == "ID-COLLISION", "the primary refusal survives the busy rollback"
    assert "another open recorded the same id first" in info.value.detail
    assert "WORKTREE-IN-USE" in info.value.detail, \
        "the kept-worktree code of the destructive branch rides in the refusal detail"
    err = capsys.readouterr().err
    assert "WORKTREE-IN-USE" in err, "the helper's stderr warning keeps the code"
    assert "the leftover stays on disk" in err, \
        "the warning states the machine-checkable leftover state"
    assert "by hand" not in err, "no human instruction replaces the explicit code"
    assert cascade.pkg.runs_open.run_worktree(cascade.repo, "w1-r-security-all").exists(), \
        "the busy worktree stays on disk"


def test_the_brief_write_refusal_carries_the_kept_worktree_code(
    cascade: Ledger, monkeypatch
) -> None:
    """OBS wave A, the BRIEF-WRITE-FAILED leg of the same class: when the
    removal after the failed brief write cannot clean up, its mapped code
    rides in the refusal detail beside the write failure. Mutation check:
    drop the fold and the detail loses WORKTREE-IN-USE, which turns this
    red."""
    def failing_write(path, payload):
        raise OSError(28, "the injected brief write failure")

    def busy_remove(repo, worktree):
        return "busy"

    monkeypatch.setattr(cascade.pkg.runs_open, "_exclusive_create", failing_write)
    monkeypatch.setattr(cascade.pkg.runs_open, "worktree_remove", busy_remove)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.open_in_process()
    assert info.value.code == "BRIEF-WRITE-FAILED", "the primary refusal keeps its code"
    assert "the injected brief write failure" in info.value.detail
    assert "WORKTREE-IN-USE" in info.value.detail, \
        "the kept-worktree code rides in the refusal detail beside the write failure"


# --- OBS wave A: the INTERNAL channel names the class, never raw text ---


def test_the_internal_detail_names_the_class_and_neutralizes_hostile_text(pkg) -> None:
    """OBS wave A (OBS-SEC-W17-1's INTERNAL leg, the G5 verdict
    observations): the raw ``str(exc)`` of the INTERNAL handler is
    repo-influenced on a hostile repository — an OSError embeds the
    offending filename, a ValueError may quote crafted state data. The
    detail carries the class, the structured coordinates (errno; the
    filename through ``repr`` — the injection-safe rendering ``_safe_path``
    gives paths) and only the neutralized residue of the message. Mutation
    check: replace ``_internal_detail`` with the raw f-string, or
    ``_neutralize`` with identity, and the raw hostile bytes below reach
    the detail — either turns this red."""
    hostile_name = "/repo/\x1b[31mred\rbad\nline\x00tail \"q\" \x7fdel\u202ebid"
    detail = pkg.cli._internal_detail(OSError(36, "File name too long", hostile_name))
    assert detail.startswith("OSError (errno=36, file="), detail
    for raw in ("\x1b", "\r", "\n", "\x00", "\x7f", "\u202e"):
        assert raw not in detail, f"raw {raw!r} reached the detail: {detail}"
    for escaped in ("\\x1b", "\\r", "\\n", "\\x00", "\\x7f", "\\u202e"):
        assert escaped in detail, f"the escaped form {escaped} is missing: {detail}"
    assert "File name too long" in detail, "the neutralized strerror stays diagnosable"

    residue = pkg.cli._internal_detail(
        ValueError("embedded\x00nul \x1b[31mred\rline one\nline two\x1b]0;t\x07")
    )
    assert residue.startswith("ValueError: "), residue
    for raw in ("\x1b", "\r", "\x00", "\n", "\x07"):
        assert raw not in residue, f"raw {raw!r} reached the residue: {residue}"
    assert " | " in residue, "the newline joins the established way"
    assert "line one" in residue and "line two" in residue and "0;t" in residue, \
        "ordinary text and inert OSC payload survive the passes"

    capped = pkg.cli._internal_detail(ValueError("m" * 400))
    assert len(capped) <= len("ValueError: ") + 300, "the residue holds the 300-cap"


def test_the_internal_refusal_never_prints_raw_hostile_bytes(
    cascade: Ledger, monkeypatch, capsys
) -> None:
    """OBS wave A: the INTERNAL refusal as the command prints it — a
    hostile repository's bytes in an unexpected OSError reach the terminal
    only as the class + coordinates + neutralized residue. Mutation check:
    replace ``_internal_detail`` with the raw f-string and the raw bytes
    below reach stdout, which turns this red."""
    def hostile_session(ns, identity):
        raise OSError(36, "File name too long", "/hostile/\x1b[31mrepo\rfname\x00tail")

    monkeypatch.setattr(cascade.pkg.cli, "_session", hostile_session)
    rc = cascade.pkg.cli.main(["status"])
    out = capsys.readouterr().out
    assert rc == 1
    internal = [line for line in out.splitlines() if line.startswith("INTERNAL:")]
    assert len(internal) == 1, out
    line = internal[0]
    assert "OSError (errno=36, file=" in line, line
    for raw in ("\x1b", "\r", "\x00", "\x7f"):
        assert raw not in line, f"raw {raw!r} reached stdout: {line}"
    assert "\\x1b" in line and "\\r" in line and "\\x00" in line, line
    assert "File name too long" in line, "the neutralized strerror stays diagnosable"


def test_close_refuses_rules_changed_inside_the_lock(cascade: Ledger, capsys) -> None:
    """The uniform triple is re-checked under the lock: rules that moved
    between the pre-close read and the transaction refuse RULES-CHANGED
    instead of binding coverage evidence to rules the lock does not see.
    TEST-W10-1: the refusal is not a LedgerError, so the compensator leg
    that runs here is the BaseException handler's — the harvest that
    committed before the transaction returns to the staging (Q9-1), the
    probes/ directory holds no credited bytes, and stderr marks the state."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    probe_name = f"{run_id}_probe.txt"
    worktree = cascade.repo / "wt" / f"cas-{run_id}"
    (worktree / probe_name).write_text("probe bytes\n", encoding="utf-8")
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id),
              findings=finding_block(1))
    stale_ctx = cascade.ledger.read()
    cascade.rules_path.write_text(
        cascade.rules_path.read_text(encoding="utf-8") + "\n# amended under the close\n",
        encoding="utf-8",
    )
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    ns = SimpleNamespace(run=run_id, abort=False)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.pkg.runs_close.close(session, ns)
    assert info.value.code == "RULES-CHANGED"
    assert [kind for kind, _ in cascade.events() if kind == "run_closed"] == []
    # the BaseException compensator leg ran (mutation check: delete the
    # _return_harvest_to_staging call of that handler and this turns red)
    staged = list((cascade.state / "tmp").glob("probe-scan-*"))
    assert staged, "the returned probes sit in the staging"
    assert (staged[0] / probe_name).is_file(), "the probe bytes survive in the staging"
    assert not (cascade.state / "probes" / run_id).is_dir(), "no credited bytes without a record"
    assert "HARVEST-STAGED" in capsys.readouterr().err, "stderr marks the returned probes"


def test_close_refuses_when_a_probe_copy_fails(cascade: Ledger, monkeypatch) -> None:
    """The candidate probes are copied into the staging directory before
    the scan reads them: a candidate that cannot be read refuses
    PROBE-COPY-FAILED, the ledger never sees the close, and the run stays
    open (W8-T5)."""
    import errno as _errno

    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    probe_name = f"{run_id}_probe.txt"
    # the candidate must be a new file of the run's WORKTREE (the tree the
    # delta reads), as the leg's own probes are
    worktree = cascade.repo / "wt" / f"cas-{run_id}"
    (worktree / probe_name).write_text("probe bytes\n", encoding="utf-8")
    stale_ctx = cascade.ledger.read()
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    real_open = os.open

    def failing_open(path, flags, *args, **kwargs):
        if run_id in str(path):
            raise OSError(_errno.EACCES, "Permission denied", str(path))
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(cascade.pkg.runs_close.os, "open", failing_open)
    rc = cascade.pkg.runs_close.close(session, SimpleNamespace(run=run_id, abort=False))
    assert rc == 1
    refusals = [data for kind, data in cascade.events() if kind == "run_refused"]
    assert refusals and refusals[-1]["checks"][0]["code"] == "PROBE-COPY-FAILED"
    assert cascade.ctx_is_open(run_id), "the run stays open over a failed probe copy"


def test_open_refuses_rules_changed_inside_the_lock(cascade: Ledger) -> None:
    """The same re-check opens: a rules file that moved under the opening
    refuses RULES-CHANGED inside the transaction — no run binds a rules
    state the ledger cannot re-derive."""
    stale_ctx = cascade.ledger.read()
    cascade.rules_path.write_text(
        cascade.rules_path.read_text(encoding="utf-8") + "\n# amended under the open\n",
        encoding="utf-8",
    )
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    ns = SimpleNamespace(wave=1, **{"pass": "R"}, leg="security", pack="all",
                         model="m (z)", consent="card cascade-fullproject", resume=None)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.pkg.runs_open.open_(session, ns)
    assert info.value.code == "RULES-CHANGED"
    assert [kind for kind, _ in cascade.events() if kind == "run_opened"] == []


def test_close_records_a_stale_backup_as_a_warning(cascade: Ledger, tmp_path: Path, monkeypatch, capsys) -> None:
    """A backup destination that cannot be created does not stop the close
    (the ledger is the record, the backup a copy): BACKUP-STALE rides in
    the event's warnings and on stderr, and the run still credits.
    TEST-12-3: the failure is INJECTED (os.mkdir refuses the destination,
    the style of the neighboring SECRET-MASK-WRITE and PROBE-COPY-FAILED
    pins), not a chmod access-control of a real directory. Mutation check:
    delete the stale-backup probe and the close stops marking the stale
    copy, which turns this red."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id),
              findings=finding_block(1))
    backup_dir = tmp_path / "backup-root" / "backups"
    real_mkdir = os.mkdir

    def refusing_mkdir(path, *args, **kwargs):
        if Path(path) == backup_dir:
            raise OSError(13, "Permission denied", str(path))
        return real_mkdir(path, *args, **kwargs)

    monkeypatch.setattr(os, "mkdir", refusing_mkdir)
    from dataclasses import replace as dc_replace

    ctx = dc_replace(cascade.ledger.read(), backup_dir=str(backup_dir))
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    ns = SimpleNamespace(run=run_id, abort=False)
    assert cascade.pkg.runs_close.close(session, ns) == 0
    stderr = capsys.readouterr().err
    assert "the ledger backup at" in stderr and "is stale" in stderr
    closed = [data for kind, data in cascade.events() if kind == "run_closed"][-1]
    assert closed["result"] == "credited" and "BACKUP-STALE" in closed["warnings"]


# --- resume: the interrupted pass continues ---


def test_resume_continues_at_the_first_open_zone(cascade: Ledger) -> None:
    run_id = open_run(cascade)
    run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
             "attest", "--run", run_id)
    rows = full_rows(cascade, run_id, skip={"lib": "0/1\tnot read\t", "docs": "0/1\tnot read\t",
                                            "root": "0/1\tnot read\t"})
    (cascade.state / "runs" / run_id).mkdir(parents=True, exist_ok=True)
    (cascade.state / "runs" / run_id / "coverage.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    resumed = cascade.open("--resume", run_id)
    assert resumed.rc == 0, resumed.out + resumed.err
    brief = (cascade.state / "briefs" / f"{run_id}.md").read_text(encoding="utf-8")
    assert "app, app (test), app/b, app/b (test)" in brief, "the resumed brief names the zones already read"
    attest_twice(cascade, run_id)
    write_run(cascade.state, run_id, rows=full_rows(cascade, run_id))
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "close", "--run", run_id)
    assert done.rc == 0, done.out + done.err
    looks = [data for kind, data in cascade.events() if kind == "look_credited"]
    assert len(looks) == 10, "the pack is complete across both legs"


# --- the ledger-sourced run id is charset-validated (SEC-11-1) ---

#: The forged run id of the crafted export: three levels up from every
#: root it names — the worktree ``wt/cas-<id>``, ``briefs/<id>.md``,
#: ``runs/<id>`` and ``probes/<id>`` would each step out of its own root.
HOSTILE_RUN_ID = "w../../../x"


def test_a_ledger_sourced_run_id_refuses_outside_the_charset(cascade: Ledger) -> None:
    """SEC-11-1 (CWE-22): the run id is read from the LEDGER, and the
    ledger is cross-boundary data — an export is restored into another
    state, so a schema-valid event may carry any shape a string accepts.
    The handlers that consume a run id — ``open --resume``,
    ``close``/``close --abort`` and ``attest`` — refuse one no path may
    carry (RUN-ID-INVALID) at the consumption boundary, before the id
    reaches a worktree name, a brief write or a directory the command
    creates or removes. The forged ledger is chain-valid and its run has
    seen a shell (a real attestation precedes the forgery), so a resume
    without the check would pass NO-SHELL and build the hostile paths."""
    run_id = open_run(cascade)
    attest_twice(cascade, run_id)
    document = json.loads((cascade.state / "ledger.json").read_text(encoding="utf-8"))
    for event in document["events"]:
        if event["kind"] in ("run_opened", "attestation"):
            event["data"]["run"]["value"] = HOSTILE_RUN_ID
    (cascade.state / "ledger.json").write_text(json.dumps(document), encoding="utf-8")
    cascade.resign()
    before = cascade.events()

    resumed = cascade.open("--resume", HOSTILE_RUN_ID)
    assert resumed.rc == 1 and "RUN-ID-INVALID" in resumed.out, resumed.out + resumed.err
    closed = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                      "close", "--run", HOSTILE_RUN_ID)
    assert closed.rc == 1 and "RUN-ID-INVALID" in closed.out, closed.out + closed.err
    attested = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                        "attest", "--run", HOSTILE_RUN_ID)
    assert attested.rc == 1 and "RUN-ID-INVALID" in attested.out, attested.out + attested.err

    # not one record, not one file outside the roots the run id names.
    # TEST-12-1: the negative asserts aim at the REAL traversal targets the
    # production helpers compute — the worktree <repo>/wt/cas-<id> resolves
    # to <repo>/../x, the brief <state>/briefs/<id>.md to <state>/../x.md,
    # the run, brief and probe directories <state>/runs|briefs|probes/<id>
    # to <state>/../x — plus the literal intermediate segments the traversal
    # would leave on its way.
    assert cascade.events() == before, "a refused run id records nothing"
    hostile_worktree = cascade.pkg.runs_open.run_worktree(cascade.repo, HOSTILE_RUN_ID)
    assert not hostile_worktree.exists(), "the worktree never materializes outside wt/"
    assert not (cascade.state / "briefs" / f"{HOSTILE_RUN_ID}.md").exists(), \
        "the brief never lands outside briefs/"
    assert not (cascade.state / "runs" / HOSTILE_RUN_ID).exists(), \
        "no run directory outside runs/"
    assert not (cascade.state / "briefs" / HOSTILE_RUN_ID).exists(), \
        "no brief directory outside briefs/"
    assert not (cascade.state / "probes" / HOSTILE_RUN_ID).exists(), \
        "no probe directory outside probes/"
    assert not (cascade.repo / "wt" / "cas-w..").exists(), \
        "no literal intermediate directory inside wt/"
    assert not (cascade.state / "runs" / "w..").exists()
    assert not (cascade.state / "briefs" / "w..").exists()
    assert not (cascade.state / "probes" / "w..").exists()
    assert cascade.ctx_is_open(HOSTILE_RUN_ID), "the forged run stays open for the record"


# --- the name charset is a whole-string check (QW-12-1, SEC-W12-1) ---


def test_a_pack_name_with_tail_garbage_refuses_the_open(cascade: Ledger) -> None:
    """SEC-W12-1: a pack name rides into run ids, worktrees and brief paths,
    so the rules loader matches the WHOLE name against the charset — a tail
    ("a/../evil") that a prefix ``match`` would let through a valid head
    refuses RULES-INVALID, and nothing is created. Mutation check: revert
    ``fullmatch`` to ``match`` and the crafted rules file loads; the open
    then refuses RULES-CHANGED (the file's sha moved), which turns this
    red."""
    before = cascade.events()
    cascade.rules_path.write_text(
        cascade.rules_path.read_text(encoding="utf-8")
        + '\n[[pack]]\nname = "a/../evil"\nzones = ["app"]\n',
        encoding="utf-8",
    )
    done = cascade.open("--wave", "1", "--pass", "R", "--leg", "security",
                        "--pack", "all", "--model", "m", "--consent", "card")
    assert done.rc == 1 and "RULES-INVALID" in done.out, done.out + done.err
    assert cascade.events() == before, "the refused open records nothing"
    assert not (cascade.repo / "wt").exists(), "no worktree without a valid rules file"
    assert not list((cascade.state / "briefs").glob("*")), "no brief without a valid rules file"


def test_an_analyzer_name_with_tail_garbage_refuses_the_open(cascade: Ledger) -> None:
    """SEC-W12-1, the analyzer name: the same whole-string charset check
    (ANALYZER-FORMAT) — a tail that a prefix ``match`` would let through
    refuses wherever the rules file loads, and the refusal NAMES the name
    itself. Mutation check: revert ``fullmatch`` to ``match`` and the name
    check lets the tail through; the open then refuses ANALYZER-FORMAT from
    the ``none_declared_reason`` rule instead, and the detail assert below
    (the refusal must name the analyzer name) turns red."""
    before = cascade.events()
    cascade.rules_path.write_text(
        cascade.rules_path.read_text(encoding="utf-8")
        + '\n[[analyzer]]\nname = "stub/../evil"\nargv = ["stub"]\n'
        'version_argv = ["--version"]\nreport = "json"\n',
        encoding="utf-8",
    )
    done = cascade.open("--wave", "1", "--pass", "R", "--leg", "security",
                        "--pack", "all", "--model", "m", "--consent", "card")
    assert done.rc == 1 and "ANALYZER-FORMAT" in done.out, done.out + done.err
    assert "name 'stub/../evil'" in done.out, "the refusal names the analyzer name itself"
    assert cascade.events() == before, "the refused open records nothing"
    assert not (cascade.repo / "wt").exists(), "no worktree without a valid rules file"


def test_a_fresh_run_id_is_charset_checked_before_any_path_is_built(cascade: Ledger, monkeypatch) -> None:
    """SEC-W12-1, the belt at the fresh path: the run id is what the worktree,
    the run directory and the brief are named from — re-checked against the
    run-id charset the moment it is computed, before the pack view and the
    worktree, so a name that slipped past the rules loader cannot mint a
    path outside its own root. The ledger state is real; the rules carry an
    extra pack whose name the charset of the rules file would reject —
    injected here because the loader (correctly) refuses it first.
    Mutation check: remove the ``run_id_check`` of the fresh branch and the
    open walks past the pack view to build a worktree outside ``wt/``,
    which turns this red."""
    from dataclasses import replace as dc_replace

    crafted = dc_replace(
        cascade.rules,
        packs=cascade.rules.packs + (cascade.pkg.rules.Pack("a/../evil", ("app",), False),),
    )
    before = cascade.events()
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger,
        ctx=dc_replace(cascade.ledger.read(), rules=crafted), rules=crafted,
        tool=cascade.tool, toplevel=cascade.repo, json=False, state_explicit=True,
    )
    ns = SimpleNamespace(wave=1, **{"pass": "R"}, leg="security", pack="a/../evil",
                         model="m", consent="card cascade-fullproject", resume=None)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.pkg.runs_open.open_(session, ns)
    assert info.value.code == "RUN-ID-INVALID", "the fresh id is checked before anything consumes it"
    assert not (cascade.repo / "wt" / "cas-w1-r-security-a").exists(), \
        "no literal intermediate worktree directory"
    assert not (cascade.state / "briefs" / "w1-r-security-a").exists(), \
        "no literal intermediate brief directory"
    assert cascade.events() == before, "the refused open records nothing"


# --- probe: the declared analyzers ---


def test_probe_without_analyzer_is_green_for_c6(cascade: Ledger) -> None:
    done = probe(cascade, "--wave", "1")
    assert done.rc == 0, done.out + done.err
    assert "no static analyzer is declared" in done.out
    assert [kind for kind, _ in cascade.events() if kind == "probe_result"] == []


def test_probe_green_with_every_hit_baselined(cascade: Ledger, tmp_path: Path) -> None:
    hits = [{"RuleID": "go-vet", "File": "app/a.go", "StartLine": 3}]
    install_analyzer(cascade, tmp_path, hits, exit_code=1, baseline=True)
    done = probe(cascade, "--wave", "1")
    assert done.rc == 0, done.out + done.err
    events = [data for kind, data in cascade.events() if kind == "probe_result"]
    assert len(events) == 1 and events[0]["green"] is True
    assert events[0]["stats"]["new"] == 0 and events[0]["stats"]["baselined"] == 1
    assert events[0]["version"] == "stub-analyzer 1.0.0"
    report = cascade.state / "probe-reports" / "1" / "stub.json"
    assert report.is_file()


def test_probe_red_refuses_and_records(cascade: Ledger, tmp_path: Path) -> None:
    hits = [{"RuleID": "go-vet", "File": "app/a.go", "StartLine": 3}]
    install_analyzer(cascade, tmp_path, hits, exit_code=1, baseline=False)
    done = probe(cascade, "--wave", "1")
    assert done.rc == 1 and "PROBE-RED" in done.out
    events = [data for kind, data in cascade.events() if kind == "probe_result"]
    assert len(events) == 1 and events[0]["green"] is False and events[0]["stats"]["new"] == 1
    assert events[0]["wave"] == 1, "the red record names the REQUESTED wave, not the ledger wave"


def test_probe_analyzer_that_never_starts_records_minus_one(cascade: Ledger, tmp_path: Path) -> None:
    """Q10-1: the analyzer that cannot start (OSError out of the subprocess
    call — the binary is not there) is a refused probe, never a SCHEMA
    crash: the probe_result is recorded first, its signed ``-1`` exit code
    passes the schema (POSIX codes are not unsigned — a signal-killed
    analyzer reports a negative code too), and PROBE-RED refuses after the
    record stands."""
    install_analyzer(cascade, tmp_path, [], exit_code=0)
    body = cascade.rules_path.read_text(encoding="utf-8")
    assert 'argv = ["' + sys.executable + '"' in body
    body = body.replace(
        'argv = ["' + sys.executable + '"',
        'argv = ["' + str(tmp_path / "no-such-analyzer-binary") + '"',
    )
    cascade.rules_path.write_text(body, encoding="utf-8")
    cascade.resign(rules_sha256="sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest())
    done = probe(cascade, "--wave", "1")
    assert done.rc == 1 and "PROBE-RED" in done.out, done.out + done.err
    assert "SCHEMA" not in done.out + done.err, "a refused probe is never a schema error"
    events = [data for kind, data in cascade.events() if kind == "probe_result"]
    assert len(events) == 1, "the failed probe is recorded: evidence whatever the outcome"
    assert events[0]["exit_code"] == -1 and events[0]["green"] is False
    assert events[0]["version"] == "unavailable"


def test_probe_unknown_analyzer_refuses(cascade: Ledger, tmp_path: Path) -> None:
    install_analyzer(cascade, tmp_path, [], exit_code=0)
    done = probe(cascade, "--wave", "1", "--analyzer", "nope")
    assert done.rc == 1 and "UNKNOWN-ANALYZER" in done.out


def test_probe_versionless_analyzer_is_red(cascade: Ledger, tmp_path: Path) -> None:
    install_analyzer(cascade, tmp_path, [], exit_code=0)
    # Break version_argv so no version comes back: fail closed.
    body = cascade.rules_path.read_text(encoding="utf-8")
    stub = re.search(r'version_argv = \["([^"]+)", "-I", "-B", "([^"]+)", "--version"\]', body)
    assert stub, body
    body = body.replace(
        f'version_argv = ["{stub.group(1)}", "-I", "-B", "{stub.group(2)}", "--version"]',
        f'version_argv = ["{stub.group(1)}", "-I", "-B", "{stub.group(2)}", "--exit", "9"]',
    )
    cascade.rules_path.write_text(body, encoding="utf-8")
    cascade.resign(rules_sha256="sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest())
    done = probe(cascade, "--wave", "1")
    assert done.rc == 1 and "PROBE-RED" in done.out


def test_probe_resolves_the_argv_placeholders_in_version_argv(cascade: Ledger, tmp_path: Path) -> None:
    """version_argv resolves the same ``{dir}``/``{pin}`` placeholders the
    argv list does: the version line must name the instrument that
    answered, not chase a literal ``{dir}`` file that is not there."""
    install_analyzer(cascade, tmp_path, [], exit_code=0)
    echo = tmp_path / "version_echo.py"
    echo.write_text("import sys\nprint('at ' + ' '.join(sys.argv[1:]))\n", encoding="utf-8")
    body = cascade.rules_path.read_text(encoding="utf-8")
    stub = re.search(r'version_argv = \["([^"]+)", "-I", "-B", "([^"]+)", "--version"\]', body)
    assert stub, body
    body = body.replace(
        f'version_argv = ["{stub.group(1)}", "-I", "-B", "{stub.group(2)}", "--version"]',
        f'version_argv = ["{sys.executable}", "-I", "-B", "{echo}", "{{dir}}", "{{pin}}"]',
    )
    cascade.rules_path.write_text(body, encoding="utf-8")
    cascade.resign(rules_sha256="sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest())
    done = probe(cascade, "--wave", "1")
    assert done.rc == 0, done.out + done.err
    events = [data for kind, data in cascade.events() if kind == "probe_result"]
    assert events[0]["version"] == f"at {cascade.repo} {cascade.pin}"


# --- the report dialects and the statistics witness (rule 10) ---


def test_probe_parses_the_gosec_report_shape(cascade: Ledger, tmp_path: Path) -> None:
    """gosec's container is ``Issues`` (capital) and its ``Stats`` carries
    the witness: both hits baselined, files scanned — green."""
    install_analyzer(
        cascade, tmp_path,
        {
            "Golang errors": {},
            "Issues": [
                {"RuleID": "go-vet", "File": "app/a.go", "StartLine": 3},
                {"RuleID": "go-vet", "File": "app/z.go", "StartLine": 7},
            ],
            "Stats": {"files": 9, "lines": 300},
            "GosecVersion": "2.22.1",
        },
        exit_code=1,
        baseline=[("go-vet", "app/a.go", 3), ("go-vet", "app/z.go", 7)],
    )
    done = probe(cascade, "--wave", "1")
    assert done.rc == 0, done.out + done.err
    events = [data for kind, data in cascade.events() if kind == "probe_result"]
    assert len(events) == 1 and events[0]["green"] is True
    stats = events[0]["stats"]
    assert stats["found"] == 2 and stats["baselined"] == 2 and stats["new"] == 0
    assert stats["scanned_files"] == 9


def test_probe_gosec_that_scanned_nothing_is_red(cascade: Ledger, tmp_path: Path) -> None:
    """``Stats.files == 0`` is red even with zero parsed hits: an analyzer
    that scanned nothing cannot be green, whatever the exit code said."""
    install_analyzer(cascade, tmp_path, {"Issues": [], "Stats": {"files": 0}}, exit_code=0)
    done = probe(cascade, "--wave", "1")
    assert done.rc == 1 and "PROBE-RED" in done.out
    events = [data for kind, data in cascade.events() if kind == "probe_result"]
    assert events[0]["green"] is False
    assert events[0]["stats"]["found"] == 0 and events[0]["stats"]["scanned_files"] == 0


def test_probe_baselines_staticcheck_lines(cascade: Ledger, tmp_path: Path) -> None:
    """staticcheck's ``-f json`` lines: ``code`` is the rule and the nested
    ``location`` carries file and line — a baseline entry accepts the hit."""
    install_analyzer(
        cascade, tmp_path,
        {"code": "S1001", "location": {"file": "app/a.go", "line": 3, "column": 1},
         "message": "redundant assignment"},
        exit_code=1,
        baseline=[("S1001", "app/a.go", 3)],
        report="jsonl",
    )
    done = probe(cascade, "--wave", "1")
    assert done.rc == 0, done.out + done.err
    events = [data for kind, data in cascade.events() if kind == "probe_result"]
    assert events[0]["green"] is True
    stats = events[0]["stats"]
    assert stats["found"] == 1 and stats["baselined"] == 1 and stats["new"] == 0
    assert stats["scanned_files"] is None, "jsonl carries no statistics witness"


def test_probe_against_a_real_gosec_report(pkg_run: SimpleNamespace) -> None:
    """The parsing logic over a real gosec report, when the pilot cache
    carries one (skip with the reason when it does not). The cache is
    derived at runtime from the user's home (overridable by environment);
    the test skips with its reason when no report exists."""
    cache = Path(os.environ.get(
        "GCW_CASCADE_GOSEC_REPORT",
        str(Path.home() / ".cache" / "reference-cascade" / "analysis" / "gosec.json"),
    ))
    if not cache.is_file():
        pytest.skip("no real gosec report in the pilot cache (W8-T5, G5 wave 8 test leg)")
    text = cache.read_text(encoding="utf-8")
    hits, parsed = pkg_run.probe._parse_hits(text, "json")
    assert parsed, "the real report must parse"
    assert len(hits) > 0, "the real report holds findings; a clean read of it is the defect class"
    for rule, path, line in hits[:5]:
        assert rule and path and (line is None or line >= 1)


# --- export: the masked set ---


def test_export_assembles_the_set_and_records_it(cascade: Ledger, tmp_path: Path) -> None:
    run_id = open_run(cascade)
    out = tmp_path / "cascade-exports"
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "--json", "export", "--out", str(out))
    assert done.rc == 0, done.out + done.err
    export_dir = out / "E-1"
    for name in ("coverage.md", "findings.md", "decisions.md", "runs.md", "ledger.json"):
        assert (export_dir / name).is_file(), name
    events = [data for kind, data in cascade.events() if kind == "exported"]
    assert len(events) == 1 and events[0]["id"] == "E-1" and events[0]["secrets"] == "clean"
    # QA F-3: the rules ride in the set — the file restore reads by default —
    # and the exported record digests them with the rest.
    assert (export_dir / "rules.toml").is_file()
    assert (export_dir / "rules.toml").read_bytes() == cascade.rules_path.read_bytes()
    assert "rules.toml" in events[0]["files"]
    board = (export_dir / "coverage.md").read_text(encoding="utf-8")
    assert "app" in board and "security" in board
    again = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                     "export", "--out", str(out))
    assert again.rc == 0 and "E-2" in again.out
    # QA F-3 end to end: the set alone restores a lost state — no --rules,
    # the export directory is the default rules source.
    restored = tmp_path / "restored"
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", restored,
                    "init", "--restore", str(export_dir))
    assert done.rc == 0, done.out + done.err
    assert (restored / "rules.toml").read_bytes() == cascade.rules_path.read_bytes()


def test_export_refuses_a_destination_inside_the_tree(cascade: Ledger, tmp_path: Path) -> None:
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "export", "--out", str(cascade.repo / "exports"))
    assert done.rc == 1 and "EXPORT-IN-TREE" in done.out


def test_export_refuses_unmasked_material(cascade: Ledger, tmp_path: Path) -> None:
    # A reported field carried a canary into the ledger: the export set is
    # scanned before it becomes final, and unmasked material never exports.
    with cascade.ledger.transaction("tech-lead") as tx:
        tx.append(
            "finding_opened",
            {
                "id": cascade.pkg.ledger.v("instrument", "F-1"),
                "run": cascade.pkg.ledger.v("instrument", "w0"),
                "zone": cascade.pkg.ledger.v("instrument", "app"),
                "leg": cascade.pkg.ledger.v("instrument", "security"),
                "pass": cascade.pkg.ledger.v("instrument", "R"),
                "severity": cascade.pkg.ledger.v("reported", "P1"),
                "file": cascade.pkg.ledger.v("instrument", "app/a.go"),
                "line": cascade.pkg.ledger.v("instrument", 1),
                "title": cascade.pkg.ledger.v(
                    "reported", "the config holds GCWCASCADE-CANARY-deadbeef01"
                ),
                "class": cascade.pkg.ledger.v("reported", "none"),
                "same_pattern_elsewhere": cascade.pkg.ledger.v("reported", "none"),
                "proof": cascade.pkg.ledger.v("reported", "cited"),
                "confidence": cascade.pkg.ledger.v("reported", "high"),
            },
        )
    out = tmp_path / "cascade-exports"
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "export", "--out", str(out))
    assert done.rc == 1 and "SECRET-UNMASKED" in done.out
    assert not (cascade.state / "exports" / "E-1").exists(), "the assembly is removed, exports stay clean"


def scannerless_rules() -> str:
    """The fixture rules with the [secrets] table removed: a state that
    never declared a scanner."""
    body = (FIXTURE / "rules.toml").read_text(encoding="utf-8")
    for placeholder, value in (("@PYTHON@", sys.executable), ("@STUB_SCANNER@", str(FIXTURE / "stub_scanner.py")),
                               ("@STUB_RULES@", str(FIXTURE / "stub_scanner_rules.json"))):
        body = body.replace(placeholder, value)
    head, _, rest = body.partition("[secrets]")
    _, sep, tail = rest.partition("[limits]")
    return head + sep + tail


def test_export_refuses_when_no_scanner_is_declared(pkg_run: SimpleNamespace, tmp_path: Path) -> None:
    """TG-5 of the G6 contract-QA audit (CR-046 cause 4): export.py refuses
    SECRET-SCANNER on the export path when the rules declare no scanner —
    only the SECRET-UNMASKED hits path was pinned. A check that cannot
    conclude is never a pass, and no assembly is left behind (exports stay
    clean)."""
    cascade = Ledger(pkg_run, tmp_path, rules_body=scannerless_rules())
    out = tmp_path / "cascade-exports"
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "export", "--out", str(out))
    assert done.rc == 1 and "SECRET-SCANNER" in done.out, done.out + done.err
    assert "declares no secret scanner" in done.out
    assert not (cascade.state / "exports" / "E-1").exists(), "the assembly is removed, exports stay clean"


def test_export_refuses_a_scanner_config_that_moved(cascade: Ledger, tmp_path: Path) -> None:
    """TG-5 of the G6 contract-QA audit: the export set is scanned with the
    config bound at init (SEC S-2) — a config rewritten after init refuses
    SECRET-SCANNER (the attacker's allowlists would neuter the boundary)
    and leaves no assembly. The shared fixture config is mutated and
    restored here, exactly as the close-path and probe-path pins do."""
    rules = cascade.pkg.rules.load_rules(cascade.rules_path)
    config = rules.secrets.config
    original = config.read_bytes()
    try:
        config.write_text("# rewritten after init\n", encoding="utf-8")
        out = tmp_path / "cascade-exports"
        done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                        "export", "--out", str(out))
        assert done.rc == 1 and "SECRET-SCANNER" in done.out, done.out + done.err
        assert "binding moved" in done.out
        assert not (cascade.state / "exports" / "E-1").exists(), "the assembly is removed, exports stay clean"
    finally:
        config.write_bytes(original)


def test_export_removes_the_assembly_when_the_scan_errors(pkg_run: SimpleNamespace, tmp_path: Path) -> None:
    """TG-5 of the G6 contract-QA audit: a scanner that fails mid-export
    (exit 2 — a scanner error, not a finding) refuses SECRET-SCANNER
    through the scan-exception branch and REMOVES the assembly. A
    regression that leaves the refused build behind (exports/ holding a
    dirty set) must not pass silently: exports stay clean."""
    broken = tmp_path / "broken-scanner.py"
    broken.write_text("import sys\nsys.exit(2)\n", encoding="utf-8")
    body = (FIXTURE / "rules.toml").read_text(encoding="utf-8")
    for placeholder, value in (("@PYTHON@", sys.executable), ("@STUB_SCANNER@", str(broken)),
                               ("@STUB_RULES@", str(FIXTURE / "stub_scanner_rules.json"))):
        body = body.replace(placeholder, value)
    cascade = Ledger(pkg_run, tmp_path, rules_body=body)
    out = tmp_path / "cascade-exports"
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "export", "--out", str(out))
    assert done.rc == 1 and "SECRET-SCANNER" in done.out, done.out + done.err
    assert "exited 2" in done.out, "the scan itself ran and failed — not an earlier refusal"
    assert not (cascade.state / "exports" / "E-1").exists(), "the assembly is removed, exports stay clean"


def test_export_id_is_seeded_from_the_ledger_and_the_directory(cascade: Ledger, tmp_path: Path) -> None:
    """After a restore the exports/ directory holds nothing while the
    ledger still counts E-1..E-n: the next id continues from the ledger,
    and a leftover assembly raises the floor too (Q-2)."""
    with cascade.ledger.transaction("tech-lead") as tx:
        tx.append("exported", {"id": cascade.pkg.ledger.v("instrument", "E-4"),
                               "dest": cascade.pkg.ledger.v("instrument", "/elsewhere/E-4"),
                               "files": cascade.pkg.ledger.v("instrument", {}),
                               "secrets": cascade.pkg.ledger.v("instrument", "clean")})
    (cascade.state / "exports" / "E-7").mkdir(parents=True)
    out = tmp_path / "cascade-exports"
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "export", "--out", str(out))
    assert done.rc == 0, done.out + done.err
    assert (out / "E-5" / "ledger.json").is_file(), "E-5: one above the committed registry (E-4); the leftover dir is inert"


def test_export_refusal_respects_the_committed_owner(cascade: Ledger, tmp_path: Path) -> None:
    """The stale-context loser computed an id the concurrent winner already
    committed: the in-lock guard refuses and the loser must NOT wipe the
    committed owner's assembly or destination (DESIGN F-2 / QW-4 / S-4)."""
    stale = cascade.ledger.read()  # no exported event yet
    with cascade.ledger.transaction("tech-lead") as tx:
        tx.append("exported", {"id": cascade.pkg.ledger.v("instrument", "E-1"),
                               "dest": cascade.pkg.ledger.v("instrument", "/elsewhere/E-1"),
                               "files": cascade.pkg.ledger.v("instrument", {}),
                               "secrets": cascade.pkg.ledger.v("instrument", "clean")})
    out = tmp_path / "cascade-exports"
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    rc = cascade.pkg.export.export(session, SimpleNamespace(out=out))
    assert rc == 0, "the loser takes the next free id instead of colliding (S5-5)"
    exported_ids = [data["id"] for kind, data in cascade.events() if kind == "exported"]
    assert exported_ids == ["E-1", "E-2"], "both exports recorded, no collision"
    assert (out / "E-2" / "ledger.json").is_file(), "the loser's set lands beside the winner"


def test_export_refusal_cleans_up_when_the_refused_id_is_absent(cascade: Ledger, monkeypatch, tmp_path: Path) -> None:
    """A refusal whose id the committed ledger does not hold still cleans
    its assembly and destination — no un-ledgered set stays behind."""
    out = tmp_path / "cascade-exports"
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger,
        ctx=cascade.ledger.read(), rules=cascade.rules, tool=cascade.tool,
        toplevel=cascade.repo, json=False, state_explicit=True,
    )
    from contextlib import contextmanager as _cm

    @ _cm
    def exploding_transaction(actor):
        raise cascade.pkg.ledger.LedgerError("LOCKED", "the seam refuses the commit")

    monkeypatch.setattr(cascade.ledger, "transaction", exploding_transaction)
    with pytest.raises(cascade.pkg.ledger.LedgerError):
        cascade.pkg.export.export(session, SimpleNamespace(out=out))
    assert not (cascade.state / "exports" / "E-1").exists(), "the assembly is removed"
    assert not (out / "E-1").exists(), "the destination copy is removed"


def test_export_refuses_when_the_tree_cannot_be_resolved(cascade: Ledger, tmp_path: Path) -> None:
    """EXPORT-IN-TREE must never be silently skipped: with no resolvable
    repository and no --repo, export refuses NOT-A-REPO (Q-7)."""
    stray = tmp_path / "not-a-repo"
    stray.mkdir()
    command = [sys.executable, "-I", "-B", str(cascade.pkg.tool / "gcw_cascade.py"),
               "--state", str(cascade.state), "export", "--out", str(tmp_path / "out")]
    done = subprocess.run(command, capture_output=True, text=True, env=ENV, cwd=str(stray), timeout=240)
    # the usage renderer prints the detail ("usage: …"), not the code
    assert done.returncode == 2 and "export checks --out against the reviewed tree" in done.stdout, done.stdout + done.stderr


def test_export_refuses_a_broken_chain(cascade: Ledger, tmp_path: Path) -> None:
    path = cascade.state / "ledger.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["events"][0]["data"]["pin"]["value"] = "0" * 40
    path.write_text(json.dumps(document), encoding="utf-8")
    done = run_tool(cascade.pkg.tool, "--repo", cascade.repo, "--state", cascade.state,
                    "export", "--out", str(tmp_path / "exports"))
    assert done.rc == 1 and "CHAIN-BROKEN" in done.out


# --- the INTERNAL seam: an unexpected error refuses, never a traceback (Q-6) ---


def test_an_unexpected_handler_error_refuses_internal(cascade: Ledger, monkeypatch, capsys) -> None:
    """An unexpected environment or data error raised by a handler refuses
    as INTERNAL (exit 1), never a traceback; the state line prints because
    the session — and with it the state directory — is known (W8-T5)."""
    def exploding(session, ns):
        raise ValueError("the seam exploded")

    monkeypatch.setattr(cascade.pkg.cli, "_handler", lambda name: exploding)
    rc = cascade.pkg.cli.main(["--repo", str(cascade.repo), "--state", str(cascade.state), "status"])
    out = capsys.readouterr().out
    assert rc == 1
    assert out.startswith("INTERNAL: ValueError: the seam exploded")
    assert "\nstate " in out, "the state line prints while the state directory is known"


def test_an_unexpected_session_error_names_no_state_line(cascade: Ledger, monkeypatch, capsys) -> None:
    """Before the session exists the state directory is unknown: without an
    explicit --state the INTERNAL refusal prints no state line (W8-T5)."""
    def exploding(ns, tool):
        raise ValueError("the session exploded")

    monkeypatch.setattr(cascade.pkg.cli, "_session", exploding)
    rc = cascade.pkg.cli.main(["status"])
    out = capsys.readouterr().out
    assert rc == 1
    assert out.startswith("INTERNAL: ValueError: the session exploded")
    assert "\nstate " not in out, "no state line while the state directory is unknown"


# --- the contract with lane A1's branch ---


def test_the_five_subcommands_are_not_built_on_lane_a1() -> None:
    """Docking evidence of a lane-A1-only branch (pre-merge). Vacuous on a
    merged tree — the LANE_A1_TOOL alias points at the merged carrier and
    the first guard skips. Env-gated (QA F-2): set GCW_CASCADE_A1_TOOL to
    a real lane-A1 worktree to run the assertion for real."""
    import os as _os

    lane_tool = Path(_os.environ.get("GCW_CASCADE_A1_TOOL", str(LANE_A1_TOOL)))
    if not (lane_tool / "gcw_cascade.py").is_file():
        pytest.skip("lane A1's worktree is not checked out")
    if (lane_tool / "gcw_cascade" / "runs_open.py").exists():
        pytest.skip("lane A2's modules are merged on the checked-out branch — nothing to assert")
    import tempfile as _tf

    with _tf.TemporaryDirectory(prefix="gcw-cascade-a1-probe-") as scratch:
        for command in ("open", "close", "attest", "probe", "export"):
            done = run_tool(lane_tool, "--state", scratch, command)
            assert done.rc == 2, f"{command}: {done.out}"
            assert "NOT-BUILT" in done.out


def test_not_built_prints_the_state_placeholder_when_nothing_resolves(cascade: Ledger, tmp_path: Path, capsys) -> None:
    """W13-ARC-2: ``_not_built`` computes the state line defensively — the
    NOT-BUILT verdict must never be masked by a refusal of its own. With
    no ``--state`` and a ``--repo`` outside any repository, the line
    prints the placeholder that names the refusal (NOT-A-REPO) after the
    NOT-BUILT line, exit 2; an explicit ``--state`` stands as the absolute
    path. Direct unit pin: the handler is called without the parser, the
    shape of the INTERNAL seam pins above
    (``test_an_unexpected_handler_error_refuses_internal``,
    ``test_an_unexpected_session_error_names_no_state_line``). Mutation
    check: remove the defensive try of ``_not_built`` and the NOT-A-REPO
    refusal replaces the verdict, which turns this red."""
    rc = cascade.pkg.cli._not_built(
        SimpleNamespace(repo=str(tmp_path / "not-a-repo"), state=None), "open"
    )
    out = capsys.readouterr().out
    assert rc == 2
    assert out.startswith(
        "NOT-BUILT: open is implemented in gcw_cascade.runs_open (lane A2)"
    ), out
    assert "state (unresolved: NOT-A-REPO" in out, "the placeholder names the refusal of the default state"
    rc = cascade.pkg.cli._not_built(
        SimpleNamespace(repo=str(cascade.repo), state=str(cascade.state)), "open"
    )
    out = capsys.readouterr().out
    assert rc == 2
    assert f"state {Path(cascade.state).absolute()}" in out, "an explicit --state stands"


def test_a_missing_handler_module_refuses_not_built(cascade: Ledger, monkeypatch, capsys) -> None:
    """R15-6: the dispatch seam — ``main`` asks ``_handler`` for the
    subcommand's module, and a module this branch does not carry makes it
    return None, which must refuse NOT-BUILT with exit 2 before any
    session is built. The merged tree covered this wiring only by the
    vacuously-skipped lane-A1 docking test above; monkeypatching
    ``COMMANDS['open']`` onto a module name that does not exist drives the
    seam for real. Mutation check: remove the ``if handler is None``
    branch of ``main`` and the None handler explodes into an INTERNAL
    refusal instead of NOT-BUILT, which turns this red."""
    monkeypatch.setitem(cascade.pkg.cli.COMMANDS, "open", ("no_such_module_r15", "open_"))
    rc = cascade.pkg.cli.main(["--repo", str(cascade.repo), "open"])
    out = capsys.readouterr().out
    assert rc == 2, out
    assert "NOT-BUILT" in out, out
    assert "gcw_cascade.no_such_module_r15" in out, out


def test_a_concurrent_open_refuses_brief_exists_and_leaves_the_owner_whole(cascade: Ledger, monkeypatch) -> None:
    """OBS wave B (the brief-overwrite :346 micro-race): a fresh open whose
    brief lands while ANOTHER open of the same run id is mid-flight refuses
    BRIEF-EXISTS before the ledger transaction - it overwrites nothing and
    the rollback removes nothing it did not create. Simulated concurrency:
    the exclusive create finds the brief already on disk (the concurrent
    owner won the O_EXCL race between this open's read and its create).
    Mutation: replace the exclusive create with the plain atomic_write and
    the foreign bytes below are clobbered, which reddens this."""
    def taken(path, payload):
        path.write_bytes(b"<!-- the concurrent owner's brief -->\n")
        raise FileExistsError(17, "File exists")

    monkeypatch.setattr(cascade.pkg.runs_open, "_exclusive_create", taken)
    stale_ctx = cascade.ledger.read()
    session = cascade.pkg.cli.Session(
        repo=cascade.repo, state=cascade.state, ledger=cascade.ledger, ctx=stale_ctx,
        rules=cascade.rules, tool=cascade.tool, toplevel=cascade.repo,
        json=False, state_explicit=True,
    )
    ns = SimpleNamespace(wave=1, **{"pass": "R"}, leg="security", pack="all",
                         model="m (z)", consent="card cascade-fullproject", resume=None)
    with pytest.raises(cascade.pkg.gcw.Refused) as info:
        cascade.pkg.runs_open.open_(session, ns)
    assert info.value.code == "BRIEF-EXISTS"
    assert [kind for kind, _ in cascade.events() if kind == "run_opened"] == []
    brief = cascade.state / "briefs" / "w1-r-security-all.md"
    assert brief.read_bytes() == b"<!-- the concurrent owner's brief -->\n", "the concurrent owner's bytes survive the refusal"
    assert not cascade.pkg.runs_open.run_worktree(cascade.repo, "w1-r-security-all").exists(), \
        "the created worktree is removed with the BRIEF-EXISTS refusal (Q4-3)"


# --- the bytecode rule: the last test of the module ---


def test_zz_no_bytecode_under_carriers_or_tmp() -> None:
    """Design §4.9: no ``__pycache__`` and no ``*.pyc`` under skills/ and plugins/."""
    assert USED_TMP, "the temp sweep must run over the directories this suite used — an empty list passes vacuously (Q-9)"
    for top in (ROOT / "plugins", ROOT / "skills"):
        if not top.is_dir():
            continue
        for item in sorted(top.rglob("*")):
            assert "__pycache__" not in item.parts, f"bytecode directory under {top}: {item}"
            assert item.suffix != ".pyc", f"bytecode file under {top}: {item}"
    for directory in USED_TMP:
        if not directory.is_dir():
            continue
        for item in sorted(directory.rglob("*")):
            assert item.suffix != ".pyc", f"bytecode in the test tree: {item}"
            assert "__pycache__" not in item.parts, f"bytecode directory in the test tree: {item}"

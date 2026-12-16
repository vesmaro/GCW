"""In-memory synthetic selftest (the ``selftest`` CLI command).

No machine state is read or written: every check runs on embedded
fixture strings and in-memory objects, mirroring the
``secrets_boundary selftest`` discipline. Returns the list of FAILED
check names (empty = all passed).
"""
from __future__ import annotations

from .baseline import Baseline, compare
from .model import ConfigShieldError, Finding, assert_no_discount_fields, sha16
from .scoring import Scoring
from .secretlayer import SecretLayer, candidates_from_line
from .yamlmini import ParseError, parse, parse_frontmatter


def _check_parser(checks: list[tuple[str, bool]]) -> None:
    doc = parse("version: 3\nprofiles:\n  p:\n    tools:\n    - read\n"
                "    - vesma/*\nrole_defaults: {}\n")
    checks.append(("parser: nested maps + same-indent lists",
                   doc == {"version": 3,
                           "profiles": {"p": {"tools": ["read", "vesma/*"]}},
                           "role_defaults": {}}))
    doc = parse('name: "GCW: Agent"  # comment\ndisabled: false\nn: 42\n')
    checks.append(("parser: quoted colons, comments, bools, ints",
                   doc == {"name": "GCW: Agent", "disabled": False, "n": 42}))
    for bad in ("a:\n\tb: 1", "a: b: c", "a: 1\n a: 2", "a: |+\n  x",
                "a: &x 1", "[1, 2", "a: 'x"):
        try:
            parse(bad)
            ok = False
        except ParseError:
            ok = True
        checks.append((f"parser: fail-closed {bad!r}", ok))
    checks.append(("parser: folded block scalar",
                   parse("d: >\n  a\n  b\n") == {"d": "a b\n"}))
    checks.append(("parser: literal block scalar",
                   parse("d: |\n  a\n  b\n") == {"d": "a\nb\n"}))
    checks.append(("parser: plain scalar with board:queue colon",
                   parse("d: tag board:queue x\n") == {"d": "tag board:queue x"}))
    checks.append(("parser: single-quote '' escape",
                   parse("d: 'user''s'\n") == {"d": "user's"}))
    try:
        parse_frontmatter("no markers here")
        ok = False
    except ParseError:
        ok = True
    checks.append(("frontmatter: missing markers refused", ok))


def _check_scoring(checks: list[tuple[str, bool]]) -> None:
    assert_no_discount_fields()
    checks.append(("model: no discount fields on Finding", True))
    scoring = Scoring()
    guard = Finding(rule_id="X", category="permissions", severity="critical",
                    title="guard", path="p", line=1, structural_key="k",
                    recognized_defense=True)
    checks.append(("scoring: guard finding deducts 0 even at critical",
                   scoring.deduction_for(guard) == 0))
    plain = Finding(rule_id="Y", category="secrets", severity="critical",
                    title="s", path="p", line=1, structural_key="k")
    checks.append(("scoring: critical secret deducts full weight",
                   scoring.deduction_for(plain) == 25))
    checks.append(("scoring: info deducts 0",
                   scoring.deduction_for(Finding(
                       rule_id="Z", category="hygiene", severity="info",
                       title="i", path="p", line=1)) == 0))
    score = scoring.compute([plain, guard])
    checks.append(("scoring: score = 100 - deductions",
                   score["numeric"] == 75 and score["grade"] == "B"))


def _check_secretlayer(checks: list[tuple[str, bool]]) -> None:
    token = "fake-canary-token-0001"
    sha = sha16(token)
    line = "api_key: fake-canary-token-0001"
    candidates = candidates_from_line(line)
    checks.append(("secrets: keyed candidate extracted",
                   len(candidates) == 1 and candidates[0].sha == sha
                   and candidates[0].key_name == "api_key"))
    checks.append(("secrets: candidate carries no raw value",
                   token not in repr(candidates)))
    layer = SecretLayer.__new__(SecretLayer)  # bypass machine store paths
    layer.path = None
    layer._fps = {sha: "env:FAKE_TEST_KEY"}
    layer.record_count = 1
    layer._degraded_reason = ""
    hit = layer.classify(candidates[0])
    checks.append(("secrets: store hit classified critical with label",
                   hit is not None and hit.severity == "critical"
                   and hit.label == "env:FAKE_TEST_KEY"
                   and token not in repr(hit)))
    unregistered = candidates_from_line(
        f"token: ghp_{'a' * 36}")[0]
    hit = layer.classify(unregistered)
    checks.append(("secrets: unregistered vendor shape falls back high",
                   hit is not None and hit.severity == "high"
                   and hit.label == "pattern:github-classic-token"))


def _check_baseline(checks: list[tuple[str, bool]]) -> None:
    f1 = Finding(rule_id="R", category="mcp", severity="medium", title="t",
                 path="a", line=1, structural_key="k1")
    f2 = Finding(rule_id="R", category="mcp", severity="medium", title="t",
                 path="a", line=9, structural_key="k1")
    checks.append(("baseline: fingerprint stable across line moves",
                   f1.fingerprint == f2.fingerprint))
    f2_new = Finding(rule_id="R", category="mcp", severity="medium", title="t",
                     path="a", line=9, structural_key="k2")
    empty = Baseline(commit="c", ack="a", created_at="",
                     fingerprints=frozenset({f1.fingerprint}), by_fp={})
    delta = compare(empty, [f1, f2_new])
    checks.append(("baseline: delta counts new/unchanged",
                   len(delta["new"]) == 1 and delta["unchanged"] == 1))
    try:
        Baseline(commit="c", ack="a", created_at="", fingerprints=frozenset(),
                 by_fp={})
        compare(Baseline(commit="c", ack="a", created_at="",
                         fingerprints=frozenset({"zz"}), by_fp={}), [])
        ok = True
    except ConfigShieldError:
        ok = False
    checks.append(("baseline: compare runs on plain objects", ok))


def run_selftest() -> list[str]:
    checks: list[tuple[str, bool]] = []
    _check_parser(checks)
    _check_scoring(checks)
    _check_secretlayer(checks)
    _check_baseline(checks)
    return [name for name, ok in checks if not ok]

"""CR-089 pre-review self-check gate tests (line B leg 2, QA).

Machine bearer of the CR-089 class line: the `self-check: v1` pack grammar
(closed field vocabulary, fixed order, checklist-key invariance, marker
count invariant) — grammar below; plus the slice's structural wiring:
canonical/hub/leg byte-identity, and pointer-resolution of the doctrine
references from skill `dev-self-check`. The `leader-sign:` transport value
domain — {carrier:l2-*, subagent-of:*, relay:tl} with the rel-link
conditional — is pinned here per CR-092 (ArchCom 2026-12-30).

Sequencing (ArchCom 2026-12-28, S5): the pointer to skill `test-integrity`
(line A) resolves only after line A lands — on a base without it the test
test_pointer_test_integrity_resolves is RED by design; it goes green in the
named merge-lock rebase commit. It is never skipped or xfail-marked.
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts.gen_org_mapping import load_yaml  # noqa: E402

# org-structure.yaml: the join source for leader-sign (group leader role -> agent)
_ORG = load_yaml(REPO / "org-structure.yaml")
_GROUP_LEADERS = {g["leader"] for g in _ORG.get("groups") or [] if g.get("leader")}
LEADER_AGENTS: dict[str, str] = {
    r["id"]: r["agent"] for r in _ORG.get("roles") or [] if r["id"] in _GROUP_LEADERS
}

SHA_RE = re.compile(r"[0-9a-f]{7,40}")
SKILL_TEXT = (REPO / "skills-canonical" / "dev-self-check.SKILL.md").read_text(
    encoding="utf-8"
)

# The closed `leader-sign:` transport domain (CR-092, ArchCom 2026-12-30):
# single-source consistency with the skill text is pinned below; the value
# domain extension `relay:tl` (+ conditional `rel=`) is a committee-decided
# amendment — see test_grammar_fields_frozen.
TRANSPORT_DOMAIN = ("carrier:l2-", "subagent-of:", "relay:tl")
LEADER_SIGN_RE = re.compile(
    r"(\S+) (\S+) transport=(carrier:l2-[0-9A-Za-z_.-]+|subagent-of:[0-9A-Za-z_.-]+"
    r"|relay:tl)( rel=\S+)? rerun=(match|mismatch) tree=([0-9a-f]{7,40})"
)

# The closed checklist vocabulary — the single source is the skill's
# §The checklist; this constant is the machine mirror (the test below
# pins the skill text against it, so the two cannot drift).
CHECK_KEYS = [
    "claim-vs-diff",
    "anchors-regrepped",
    "constants-bytes-cmp",
    "counters-from-source",
    "dead-code",
    "error-paths",
    "idiom-check",
    "no-stubs-critical",
    "no-debug-left",
    "neighbor-regressions",
    "doc-links",
]

SCOPE_DOMAIN = {"code", "code+tests", "docs-only"}
TEST_CHANGE_KINDS = {"weakened", "deleted", "skipped", "expect-changed", "stubbed"}
ORDER = {
    "self-check": 0,
    "scope": 1,
    "tree": 2,
    "check": 3,
    "cmd": 4,
    "freshness": 5,
    "tests-touched": 6,
    "test-change": 7,
    "mutation": 8,
    "leader-sign": 9,
    "co-verify": 10,
}


def validate_pack(text: str) -> list[str]:
    """Return a list of grammar errors for a `self-check: v1` block ([] = valid)."""
    errs: list[str] = []
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return ["empty pack"]
    fields: dict[str, list[str]] = {}
    last = -1
    for ln in lines:
        m = re.match(r"^([a-z-]+): (.*)$", ln)
        if not m:
            errs.append(f"unparseable line: {ln[:60]!r}")
            continue
        field, value = m.group(1), m.group(2)
        if field not in ORDER:
            errs.append(f"unknown field: {field}")
            continue
        if ORDER[field] < last:
            errs.append(f"field out of order: {field}")
        last = max(last, ORDER[field])
        fields.setdefault(field, []).append(value)

    if fields.get("self-check") != ["v1"]:
        errs.append("self-check line must be exactly `self-check: v1`")
    for one in ("scope", "tree", "check", "tests-touched"):
        if len(fields.get(one, [])) != 1:
            errs.append(f"{one}: exactly one line required")
    if not errs and fields["scope"][0] not in SCOPE_DOMAIN:
        errs.append(f"scope outside domain: {fields['scope'][0]!r}")
    if not fields.get("cmd"):
        errs.append("at least one cmd line required")
    if len(fields.get("tree", [])) == 1 and not SHA_RE.fullmatch(fields["tree"][0]):
        errs.append("tree: not a git short-sha ([0-9a-f]{7,40})")
    for unique in ("mutation", "leader-sign", "co-verify"):
        if len(fields.get(unique, [])) > 1:
            errs.append(f"{unique}: at most one line per pack")

    # check: — the closed checklist vocabulary
    check_vals: dict[str, str] = {}
    if len(fields.get("check", [])) == 1:
        for pair in fields["check"][0].split(" | "):
            k, sep, v = pair.partition("=")
            if not sep:
                errs.append(f"check: malformed pair {pair!r}")
                continue
            check_vals[k] = v
        if set(check_vals) != set(CHECK_KEYS):
            missing = set(CHECK_KEYS) - set(check_vals)
            extra = set(check_vals) - set(CHECK_KEYS)
            errs.append(f"check keys drift (missing={sorted(missing)}, extra={sorted(extra)})")
        docs_only = fields.get("scope") == ["docs-only"]
        for k, v in check_vals.items():
            if v not in {"ok", "na"} or (v == "na" and not docs_only):
                errs.append(f"check {k}: value {v!r} illegal (na only with scope=docs-only)")

    # tests-touched / marker count invariant (CR-087 dictionary, byte-verbatim)
    tt = fields.get("tests-touched", [""])[0]
    markers = fields.get("test-change", [])
    m = re.fullmatch(r"none|new-only|flagged\((\d+)\)", tt)
    if not m:
        errs.append(f"tests-touched outside domain: {tt!r}")
    else:
        if tt in ("none", "new-only") and markers:
            # markers exist only for EXISTING-test deltas (flagged(N)) —
            # new-only means purely new tests, no CR-087 marker (its
            # §Non-triggers: "Purely new tests on new code")
            errs.append("test-change lines require tests-touched=flagged(N)")
        if m.group(1) is not None and len(markers) != int(m.group(1)):
            errs.append(f"flagged(N) != count of test-change lines (N={m.group(1)}, lines={len(markers)})")
    for marker in markers:
        mm = re.fullmatch(
            r"(weakened|deleted|skipped|expect-changed|stubbed) "
            r"\| cause: (A|B):.+ \| verdict:.*", marker
        )
        if not mm or mm.group(1) not in TEST_CHANGE_KINDS:
            errs.append(f"test-change marker outside CR-087 form: {marker[:60]!r}")

    # mutation required when new tests or flagged deltas exist
    if tt in {"new-only"} or (m and m.group(1) and int(m.group(1)) > 0):
        if not fields.get("mutation"):
            errs.append("mutation: line required for new-only / flagged(N>0)")

    # leader-sign: five subfields (plus the conditional rel= on relay:tl),
    # closed transport domain {carrier:l2-*, subagent-of:*, relay:tl} with
    # the CR-092 channel rules, org join — or absent (executor-stage pack).
    # Author↔signer binding is NOT checked here: documented residual (skill
    # §Evidence pack; GCW/P8 R-11 scoring).
    for sig in fields.get("leader-sign", []):
        m = LEADER_SIGN_RE.fullmatch(sig)
        if not m:
            errs.append(f"leader-sign incomplete: {sig[:60]!r}")
            continue
        transport, rel = m.group(3), m.group(4)
        if transport == "relay:tl" and not rel:
            errs.append("leader-sign relay:tl without rel=<link> (CR-092)")
        if transport != "relay:tl" and rel:
            errs.append("leader-sign rel= only with transport=relay:tl (CR-092 one-channel)")
        role, slug = m.group(1), m.group(2)
        if role not in LEADER_AGENTS:
            errs.append(f"leader-sign role '{role}' is not a group-leader in org-structure.yaml")
        elif LEADER_AGENTS[role] != slug:
            errs.append(
                f"leader-sign slug '{slug}' != agent of role '{role}' ('{LEADER_AGENTS[role]}')"
            )
    # co-verify: second signature on two-hand packs (FIX Sec-P3-4, C5)
    for cv in fields.get("co-verify", []):
        m = re.fullmatch(r"(\S+) (\S+)", cv)
        if not m:
            errs.append(f"co-verify incomplete: {cv[:60]!r}")
            continue
        role, slug = m.group(1), m.group(2)
        if role not in LEADER_AGENTS:
            errs.append(
                f"co-verify role '{role}' is not a group-leader in org-structure.yaml"
            )
        elif LEADER_AGENTS[role] != slug:
            errs.append(
                f"co-verify slug '{slug}' != agent of role '{role}' ('{LEADER_AGENTS[role]}')"
            )
    if fields.get("co-verify") and not fields.get("leader-sign"):
        errs.append("co-verify without leader-sign (second signature accompanies the first)")
    # signer separation — same person in both fields is invalid (skill
    # co-verify bullet: NEVER the same role+slug as the leader-sign signer)
    if fields.get("co-verify") and fields.get("leader-sign"):
        m_ls = re.fullmatch(
            r"(\S+) (\S+) transport=\S+( rel=\S+)? rerun=\S+ tree=\S+",
            fields["leader-sign"][0],
        )
        m_cv = re.fullmatch(r"(\S+) (\S+)", fields["co-verify"][0])
        if m_ls and m_cv and (
            m_cv.group(1) == m_ls.group(1) or m_cv.group(2) == m_ls.group(2)
        ):
            errs.append(
                "co-verify names the same signer as leader-sign (separated signers)"
            )
    return errs


GOLDEN_CODE = """self-check: v1
scope: code+tests
tree: 9f3c1ab2
check: claim-vs-diff=ok | anchors-regrepped=ok | constants-bytes-cmp=ok | counters-from-source=ok | dead-code=ok | error-paths=ok | idiom-check=ok | no-stubs-critical=ok | no-debug-left=ok | neighbor-regressions=ok | doc-links=ok
cmd: ruff check . → rc=0 "All checks passed!"
cmd: pytest tests/ -q → rc=0 "187 passed, 4 xfailed in 96.11s"
freshness: requests==2.32.3 — CVE-2024-35195 fix — checked 2026-12-28
tests-touched: flagged(1)
test-change: expect-changed | cause: B:GH-134 (ADR-0045) | verdict:
mutation: shows-red-on-mutation: pre-fix run rc=1 "1 failed"
leader-sign: group-lead-backend senior-system-engineer transport=carrier:l2-4f2a rerun=match tree=9f3c1ab2"""

GOLDEN_DOCS = """self-check: v1
scope: docs-only
tree: 12ab34c
check: claim-vs-diff=ok | anchors-regrepped=ok | constants-bytes-cmp=ok | counters-from-source=ok | dead-code=na | error-paths=na | idiom-check=na | no-stubs-critical=na | no-debug-left=ok | neighbor-regressions=na | doc-links=ok
cmd: markdownlint docs/ → rc=0 "Summary: 0 issues"
tests-touched: none"""

GOLDEN_TWO_HAND = GOLDEN_CODE + "\nco-verify: group-lead-frontend senior-frontend-developer"

# CR-092 transport forms (ArchCom 2026-12-30): the verification-only
# subagent signature, and the labeled relay below the carrier threshold.
GOLDEN_SUBAGENT = GOLDEN_CODE.replace(
    "transport=carrier:l2-4f2a", "transport=subagent-of:sess-77aa"
)
GOLDEN_RELAY = GOLDEN_CODE.replace(
    "transport=carrier:l2-4f2a", "transport=relay:tl rel=board:claim-R16"
)


def test_golden_code_pack_valid():
    assert validate_pack(GOLDEN_CODE) == []


def test_golden_docs_only_pack_valid():
    assert validate_pack(GOLDEN_DOCS) == []


def test_mutation_multitest_join_valid():
    """P7-micro: N new regression tests -> N run lines JOINED into the
    single mutation: line with the check-vocabulary idiom (positive case)."""
    pack = GOLDEN_CODE.replace(
        "tests-touched: flagged(1)", "tests-touched: new-only"
    ).replace(
        "test-change: expect-changed | cause: B:GH-134 (ADR-0045) | verdict:\n", ""
    ).replace(
        'mutation: shows-red-on-mutation: pre-fix run rc=1 "1 failed"',
        'mutation: shows-red-on-mutation: test_a rc=1 "1 failed"'
        ' | shows-red-on-mutation: test_b rc=1 "1 failed"'
        ' | shows-red-on-mutation: test_c rc=1 "1 failed"',
    )
    assert validate_pack(pack) == []


def test_skill_golden_field_sequence():
    """The skill's golden block is the field template: same fields, same
    order as the machine grammar, and the check: line carries all keys."""
    # MD040 remediation (commit 2b96a751) tagged the example fence ```text in
    # all skill copies; the golden-block locator follows the docs-format truth
    # and accepts an optional language tag (content assertions unchanged).
    # test-change: expect-changed | cause: B:commit:2b96a751 | verdict: board:2333f248
    m = re.search(r"## Evidence pack.*?\n```(?:\w+)?\n(.*?)\n```", SKILL_TEXT, re.S)
    assert m, "golden pack block not found in dev-self-check skill"
    fields = list(dict.fromkeys(ln.split(":", 1)[0] for ln in m.group(1).splitlines() if ln.strip()))
    assert fields == list(ORDER)
    check_line = next(ln for ln in m.group(1).splitlines() if ln.startswith("check:"))
    keys = [p.partition("=")[0].strip() for p in check_line.split(":", 1)[1].split(" | ")]
    assert keys == CHECK_KEYS


def test_check_keys_match_skill_text():
    section = SKILL_TEXT.split("## The checklist", 1)[1].split("## Evidence pack", 1)[0]
    for key in CHECK_KEYS:
        assert f"`{key}`" in section, key
    # no silent extra checklist items in the skill
    assert len(re.findall(r"^\d+\. `", section, flags=re.M)) == len(CHECK_KEYS)


@pytest.mark.parametrize(
    "broken,needle",
    [
        (GOLDEN_CODE.replace("leader-sign: ", "leader-sign:   "), "leader-sign incomplete"),
        (GOLDEN_CODE.replace("doc-links=ok", ""), "check keys drift"),
        (GOLDEN_CODE.replace("dead-code=ok | ", ""), "check keys drift"),
        (GOLDEN_CODE.replace("| idiom-check=ok", "| idiom-check=ok | made-up=ok"), "check keys drift"),
        (GOLDEN_DOCS.replace("scope: docs-only", "scope: code"), "illegal"),  # na keys under code scope
        (GOLDEN_CODE.replace("scope: code+tests", "scope: code-tests"), "scope outside domain"),
        (GOLDEN_CODE.replace("tests-touched: flagged(1)", "tests-touched: flagged(2)"), "flagged(N) != count"),
        (GOLDEN_CODE.replace("tests-touched: flagged(1)", "tests-touched: none"), "require tests-touched=flagged"),
        (GOLDEN_CODE.replace("tests-touched: flagged(1)", "tests-touched: new-only"), "require tests-touched=flagged"),
        (GOLDEN_CODE.replace("tree: 9f3c1ab2\n", ""), "tree: exactly one"),
        (GOLDEN_CODE.replace('cmd: ruff check . → rc=0 "All checks passed!"\n', "bogus-field: x\n"), "unknown field"),
        (GOLDEN_CODE.replace("tests-touched: flagged(1)\n", "tests-touched: flagged(1)\ncmd: order-break → rc=0\n"), "out of order"),
        (GOLDEN_CODE.replace("mutation: shows-red-on-mutation: pre-fix run rc=1 \"1 failed\"\n", ""), "mutation: line required"),
        (GOLDEN_CODE.replace("test-change: expect-changed", "test-change: silently-removed"), "CR-087 form"),
        (GOLDEN_CODE.replace("tree: 9f3c1ab2", "tree: main-branch"), "not a git short-sha"),
        (GOLDEN_CODE + '\nmutation: shows-red-on-mutation: second rc=1 "1 failed"', "mutation: at most one"),
        (
            GOLDEN_CODE
            + "\nleader-sign: group-lead-frontend senior-frontend-developer transport=carrier:l2-9e91 rerun=match tree=9f3c1ab2",
            "leader-sign: at most one",
        ),
        (GOLDEN_CODE.replace("transport=carrier:l2-4f2a", "transport=leader-me"), "leader-sign incomplete"),
        # CR-092 channel rules: relay needs its link; rel= belongs to relay
        # only; two channels joined into one value fail the closed form;
        # a dispatch trace cannot attach to a verification-only signature.
        (GOLDEN_RELAY.replace(" rel=board:claim-R16", ""), "relay:tl without rel"),
        (GOLDEN_CODE.replace("transport=carrier:l2-4f2a", "transport=carrier:l2-4f2a rel=board:x"), "rel= only with transport=relay:tl"),
        (GOLDEN_CODE.replace("transport=carrier:l2-4f2a", "transport=carrier:l2-4f2a,relay:tl"), "leader-sign incomplete"),
        (GOLDEN_SUBAGENT.replace(" rerun=match", " dispatches=2 rerun=match"), "leader-sign incomplete"),
        (GOLDEN_CODE.replace("group-lead-backend", "division-lead-ml"), "not a group-leader"),
        (
            GOLDEN_CODE.replace("group-lead-backend senior-system-engineer", "group-lead-backend senior-frontend-developer"),
            "!= agent of role",
        ),
    ],
    ids=lambda v: v if isinstance(v, str) and len(v) < 30 else "",
)
def test_negatives(broken: str, needle: str):
    errs = validate_pack(broken)
    assert errs and any(needle in e for e in errs), (needle, errs)



def test_two_hand_golden_valid():
    """FIX Sec-P3-4 positive: two-hand slice — co-verify legal, positioned
    after leader-sign; the formerly-unknown field now parses."""
    assert validate_pack(GOLDEN_TWO_HAND) == []


def test_subagent_and_relay_goldens_valid():
    """CR-092 positives: the verification-only subagent signature and the
    labeled relay below the carrier threshold (relay with its rel link)
    parse clean; relay also composes with co-verify (two-hand relay leg)."""
    assert validate_pack(GOLDEN_SUBAGENT) == []
    assert validate_pack(GOLDEN_RELAY) == []
    assert validate_pack(
        GOLDEN_RELAY + "\nco-verify: group-lead-frontend senior-frontend-developer"
    ) == []


def test_grammar_fields_frozen():
    """Field dictionary freeze pin. Base grammar (ArchCom 2026-12-28, the
    wave-2 verified diff=0 against 4d8c9581) had ten fields; the approved
    amendments since are both committee decisions, not drift: `co-verify`
    after `leader-sign` (FIX Sec-P3-4, P8 C5 two-hand ruling, 2026-12-29,
    commit c672679b) and the `transport` value-domain extension with the
    conditional `rel=` subfield (ArchCom 2026-12-30, protocol
    2026-12-30-group-delegation-executability.md, canon CR-092) — the field
    count stays eleven: the second amendment changed the value domain of an
    existing field, it added no field. The freeze base moves to the
    group-delegation wave merge sha (recorded at the merge). Any further
    change must amend this pin together with a committee decision, never
    silently."""
    assert list(ORDER) == [
        "self-check", "scope", "tree", "check", "cmd", "freshness",
        "tests-touched", "test-change", "mutation", "leader-sign", "co-verify",
    ]


def test_transport_domain_single_source():
    """CR-092 static consistency (the CR-091 doctrine: one dictionary, one
    home, mirrors pinned): every value of the closed transport domain is
    named in the skill text, compiled into the validator regex, and stated
    in the registry record — a drift on any leg fails the wave."""
    norm = lambda s: re.sub(r"\s+", " ", s)  # noqa: E731 — line-wrap tolerant
    skill = norm(SKILL_TEXT)
    registry = (REPO / "canon" / "registry.md").read_text(encoding="utf-8")
    assert "### CR-092" in registry, "CR-092 record missing from the registry"
    cr92 = registry.split("### CR-092", 1)[1].split("\n### ", 1)[0]
    for token in TRANSPORT_DOMAIN:
        assert token in skill, f"skill omits transport value {token!r}"
        assert token in LEADER_SIGN_RE.pattern, f"validator omits {token!r}"
        assert token in cr92, f"CR-092 record omits transport value {token!r}"


@pytest.mark.parametrize(
    "broken,needle",
    [
        (
            GOLDEN_TWO_HAND.replace(
                "leader-sign: group-lead-backend senior-system-engineer "
                "transport=carrier:l2-4f2a rerun=match tree=9f3c1ab2\n", ""
            ),
            "co-verify without leader-sign",
        ),
        (
            GOLDEN_TWO_HAND.replace(
                "co-verify: group-lead-frontend senior-frontend-developer",
                "co-verify: group-lead-ml nobody",
            ),
            "co-verify role 'group-lead-ml' is not a group-leader",
        ),
        (
            GOLDEN_TWO_HAND.replace(
                "co-verify: group-lead-frontend senior-frontend-developer",
                "co-verify: group-lead-frontend senior-system-engineer",
            ),
            "co-verify slug 'senior-system-engineer' != agent of role",
        ),
        (
            GOLDEN_TWO_HAND + "\nco-verify: group-lead-backend senior-system-engineer",
            "co-verify: at most one",
        ),
        (
            GOLDEN_TWO_HAND.replace(
                "co-verify: group-lead-frontend senior-frontend-developer",
                "co-verify: group-lead-backend senior-system-engineer",
            ),
            "same signer as leader-sign",
        ),
    ],
)
def test_co_verify_negatives(broken: str, needle: str):
    errs = validate_pack(broken)
    assert errs and any(needle in e for e in errs), (needle, errs)

# ---------------------------------------------------------------- wiring

def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


@pytest.mark.parametrize(
    "copies",
    [
        [
            "skills-canonical/dev-self-check.SKILL.md",
            "skills/dev-self-check/SKILL.md",
            "plugins/gcw-engineering/skills/dev-self-check/SKILL.md",
            "plugins/gcw-frontend/skills/dev-self-check/SKILL.md",
            # NB: integrations/pi/ copies are generated and NOT committed (Ф3)
            # — pi byte-parity is pinned by the render oracle
            # (scripts/pi_render_check.py / release_preflight), never by a
            # file pin here (doctrine: tests/test_gcw_plugins.py:132-140).
        ],
        [
            "skills/code-review-core/SKILL.md",
            "plugins/gcw-code-review/skills/code-review-core/SKILL.md",
        ],
        [
            "skills/cascade-review/SKILL.md",
            "plugins/gcw-cascade/skills/cascade-review/SKILL.md",
        ],
    ],
)
def test_mirrors_byte_identical(copies: list[str]):
    hashes = {_md5(REPO / c) for c in copies}
    assert len(hashes) == 1, f"mirror drift: {copies}"


def test_gate_hooks_present():
    """§3.7 landed text in both carriers (hub == leg enforced above)."""
    cr = (REPO / "skills/code-review-core/SKILL.md").read_text(encoding="utf-8")
    cas = (REPO / "skills/cascade-review/SKILL.md").read_text(encoding="utf-8")
    assert "self-check: v1" in cr and "gate-evasion" in cr
    assert "Step zero" in cas and "leader-sign" in cas and "gate-evasion" in cas


# ------------------------------------------------------------ pointers

def _resolve_skill(name: str) -> bool:
    if (REPO / "skills" / name / "SKILL.md").exists():
        return True
    if any((REPO / "plugins").glob(f"*/skills/{name}/SKILL.md")):
        return True
    return (REPO / "skills-canonical" / f"{name}.SKILL.md").exists()


def test_pointer_lint_and_validate_resolves():
    assert SKILL_TEXT.count("lint-and-validate") >= 2
    assert (REPO / "instructions" / "lint-and-validate.instructions.md").exists()


def test_pointer_test_integrity_resolves():
    """RED until line A (test-integrity canon) lands — by design (S5):
    the block is the merge-lock's evidence, not a flake; no skip marker."""
    assert "`test-integrity`" in SKILL_TEXT, "skill must reference test-integrity"
    assert _resolve_skill("test-integrity"), (
        "pointer to skill `test-integrity` does not resolve in this tree — "
        "expected RED before the line-A rebase (CR-089/CR-087 sequencing)"
    )


def test_p7_leader_gate_integration():
    """P7 (test-integrity <-> self-check seam): the leader gate carries the
    test-delta pass — marker-grammar check, flagged set rendered upward,
    QA-concur triggers marked as escalations, leader never judges."""
    section = re.sub(
        r"\s+", " ", SKILL_TEXT.split("## Leader gate", 1)[1].split("## Wave metrics", 1)[0]
    )
    assert "Test-delta pass" in section
    assert "flagged set" in section and "source of truth" in section
    assert "QA-concur" in section and "ESCALATIONS" in section
    assert "The leader flags, the TL judges" in section
    # no restatement of the CR-087 vocabulary here (pointer-only)
    assert "weakened|deleted|skipped|expect-changed|stubbed" not in section


def test_lifecycle_terms_match_canonical_home():
    """The acceptance hook is spelled in the canonical home's exact terms —
    pinned against the landed skill `test-integrity` body, not re-derived."""
    phrase = (
        "an EMPTY `verdict:` field is legal in the flagged state "
        "(awaiting the TL); slice acceptance requires a non-empty verdict"
    )
    norm = lambda s: re.sub(r"\s+", " ", s)  # noqa: E731 — line-wrap tolerant
    ti = (REPO / "skills" / "test-integrity" / "SKILL.md").read_text(encoding="utf-8")
    assert phrase in norm(SKILL_TEXT)
    assert phrase in norm(ti)


def test_no_flagged_set_field_in_grammar():
    """Decision P7/3+4: no `flagged-set:` field, no `test-deltas-flagged`
    check key — the tests-touched field + marker lines are the single
    source; a parallel rendering is a second truth to drift."""
    assert "test-deltas-flagged" not in CHECK_KEYS
    assert "flagged-set" not in ORDER  # banned token, not a field (freeze: test_grammar_fields_frozen)
    # each banned token appears exactly once in the pack section — inside
    # the decision note only, never as a field line or template entry
    pack = SKILL_TEXT.split("## Evidence pack", 1)[1].split("## Leader gate", 1)[0]
    assert pack.count("flagged-set:") == 1
    assert pack.count("test-deltas-flagged") == 1
    assert "deliberately absent" in re.sub(r"\s+", " ", pack)


def test_golden_leader_sign_role_resolves():
    """The signer in the golden pack must be a real org post (CR-088 join)."""
    yaml_text = (REPO / "org-structure.yaml").read_text(encoding="utf-8")
    assert "- id: group-lead-backend" in yaml_text
    assert (REPO / "agents" / "senior-system-engineer.agent.md").exists()

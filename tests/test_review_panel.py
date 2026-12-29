"""Review panel composition tests (CR-091, ArchCom 2026-12-29 line D, contract §2).

Machine source: org-structure.yaml ``review:`` section. These tests exercise
the SAME join grammar the generator validates (scripts/gen_org_mapping.py —
resolve_signer / panel_composition / validate_review), so the tests and the
drift leg of make verify can never drift apart. The generated managed block
in the agent-org-structure instruction (both mirrors) is pinned byte-exact
against the YAML — the block, not the prose, is the machine reading; prose
contradicting it is fixed in org-structure.yaml (ADR-0040 doctrine).

Markdown is never parsed: the block region is compared between markers.
The only prose assertion here is the soft CR-091 pointer check (test 13),
which belongs to the AA leg's carriers and is called out as such.
"""
from __future__ import annotations

import re
import sys
from copy import deepcopy
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts.gen_org_mapping import (  # noqa: E402
    INSTRUCTION_TARGETS,
    PEER_LADDER_RUNGS,
    REVIEW_INSTRUMENTS,
    REVIEW_KINDS,
    REVIEW_MARKER_BEGIN,
    REVIEW_MARKER_END,
    load_profiles,
    load_yaml,
    panel_composition,
    render_review_block,
    resolve_signer,
    validate,
    validate_review,
)

ORG = load_yaml(REPO / "org-structure.yaml")
PROFILES = load_profiles()
REVIEW = ORG["review"]

# Triggered panels are the panels that declare a seat cast (contract §1:
# canon-asset is an instrument pointer — the CR-056 consilium, not a panel cast).
TRIGGERED = ("routine", "significant", "seam", "multi_hand")

# Named senior posts that may sign a panel verdict line (D2/D7: security is
# the named SSE seat, never the fast aspect; qa/docs/design are consilium
# legs). The group-join side is covered by the leaders set separately.
# code-reviewer is NOT eligible: its seat is the D4-demoted Process/Critic,
# which consolidates but never signs (validator REVIEW_SIGNER_FORBIDDEN_SEATS).
NAMED_SENIOR_SIGNERS = {
    "tech-lead",
    "senior-security-engineer",
    "cascade-design",
    "senior-qa-engineer",
    "tech-writer",
}


def panel_seats(panel: str, kind: str | None = None) -> dict:
    """Contract §2 helper: resolved seat -> row map for one panel form
    (same_as/extends resolved to the full composition; kind filters)."""
    rows = panel_composition(ORG, panel)[1]
    out = {r["seat"]: r for r in rows if isinstance(r, dict)}
    if kind is not None:
        return {s: r for s, r in out.items() if r.get("kind") == kind}
    return out


# 1 ── master green: the committed tree is a valid composition ──────────────

def test_validate_review_green_on_tree():
    assert validate_review(ORG) == [], "\n".join(validate_review(ORG))


# 2 ── shape: closed kind enum, valid rows, forms resolve ───────────────────

def test_shape_enum_and_form_resolution():
    assert {str(k) for k in REVIEW["kinds"]} == set(REVIEW_KINDS)
    for name in REVIEW["panels"]:
        form, rows = panel_composition(ORG, name)
        assert form in ("cast", "same_as", "extends", "instrument"), name
        if form == "instrument":
            assert rows[0] in REVIEW_INSTRUMENTS, name
            continue
        assert rows, name
        for row in rows:
            assert isinstance(row, dict) and {"seat", "kind"} <= set(row), f"{name}: {row}"
            assert row["kind"] in REVIEW_KINDS, f"{name}: {row['kind']}"
            assert row.get("disposition") in (None, "required"), f"{name}: {row}"
            assert row["seat"] in REVIEW["seats"], f"{name}: unknown seat '{row['seat']}'"
    assert panel_composition(ORG, "significant") == ("same_as", panel_composition(ORG, "routine")[1])
    seam_base = {r["seat"] for r in panel_composition(ORG, "routine")[1]}
    seam_all = {r["seat"] for r in panel_composition(ORG, "seam")[1]}
    assert seam_base < seam_all, "seam must extend routine additively"


@pytest.mark.parametrize("mutation", [
    "bad-kind", "dangling-extends", "override-not-additive", "dangling-same-as",
])
def test_shape_negative_mutations_fail(mutation):
    bad = deepcopy(ORG)
    if mutation == "bad-kind":
        bad["review"]["panels"]["routine"][0]["kind"] = "veto-holder"
    elif mutation == "dangling-extends":
        bad["review"]["panels"]["seam"]["extends"] = "nonexistent-panel"
    elif mutation == "override-not-additive":
        # extends may only ADD; re-declaring a base seat is an override (contract: additivity)
        bad["review"]["panels"]["seam"]["add"].append({"seat": "tl", "kind": "advisory-optional"})
    elif mutation == "dangling-same-as":
        bad["review"]["panels"]["significant"]["same_as"] = "nonexistent-panel"
    errors = validate_review(bad)
    assert errors, f"mutation {mutation} passed validation"


# 3 ── signer-join: leaders/TL/named senior posts, never signer:false ───────

def test_signer_join_legal_ids_never_signer_false():
    non_signers = {r["id"] for r in ORG["roles"] if r.get("signer") is False}
    assert "fullstack-integrator" in non_signers
    leaders = {g["leader"] for g in ORG["groups"] if g.get("leader")}
    for panel in TRIGGERED:
        for seat, row in panel_seats(panel, kind="signer").items():
            mechanism, ids = resolve_signer(ORG, seat)
            assert ids, f"{panel}.{seat}: a signer must resolve to concrete ids"
            assert not (ids & non_signers), f"{panel}.{seat}: signer resolves to a signer:false id {sorted(ids & non_signers)}"
            if mechanism == "group-join":
                assert ids <= leaders, f"{panel}.{seat}: signer join must land on groups[].leader (pin signer_resolves_to_post)"
            else:
                assert ids <= NAMED_SENIOR_SIGNERS, f"{panel}.{seat}: signer '{sorted(ids)}' is neither a group leader, the TL, nor a named senior post"
        al = panel_seats(panel, kind="signer").get("author-leader")
        assert al is not None and al.get("never-sole-accept") is True, \
            f"{panel}: author-leader signs only as a veto layer, never sole-accept (D2)"


def test_signer_join_refuses_advisory_id_in_signer_context():
    # the integrator is signer:false (CR-089) — putting its seat in a signer
    # row must be a mechanical refusal, never a silent pass
    bad = deepcopy(ORG)
    bad["review"]["panels"]["seam"]["add"][0]["kind"] = "signer"
    errors = validate_review(bad)
    assert any("signer_never_false" in e for e in errors), errors


# 4 ── security presence in every triggered panel ───────────────────────────

def test_security_seat_in_every_triggered_panel():
    for panel in TRIGGERED:
        sec = panel_seats(panel).get("security")
        assert sec is not None, f"{panel}: security seat missing (security_seat_required — D7, no size threshold)"
        assert sec["kind"] == "signer", f"{panel}: security must sign its verdict"
    bad = deepcopy(ORG)
    bad["review"]["panels"]["multi_hand"] = {"extends": "routine", "add": [{"seat": "co-verifier", "kind": "advisory-required", "disposition": "required"}]}
    # rebuild multi_hand from a routine copy WITHOUT security — pin must fire:
    cast = [r for r in bad["review"]["panels"]["routine"] if r["seat"] != "security"]
    bad["review"]["panels"]["routine"] = cast
    errors = validate_review(bad)
    assert any("security seat missing" in e for e in errors), errors


# 5 ── advisory-required presence + disposition ─────────────────────────────

def test_advisory_required_presence_and_disposition():
    for panel in TRIGGERED:
        dp = panel_seats(panel).get("domain-peer")
        assert dp is not None and dp["kind"] == "advisory-required", f"{panel}: domain-peer advisory-required missing"
        assert dp.get("disposition") == "required", f"{panel}: domain-peer needs disposition: required (D3 — all slices)"
    seam = panel_seats("seam")
    assert seam["integrator-advisory"]["kind"] == "advisory-required"
    assert seam["integrator-advisory"]["disposition"] == "required"
    mh = panel_seats("multi_hand")
    assert mh["co-verifier"]["kind"] == "advisory-required"
    assert mh["co-verifier"]["disposition"] == "required", \
        "tree pins disposition on the multi_hand co-verifier too (contract §1 draft omitted it — tree wins, reported)"
    assert panel_seats("routine")["quality-arch"]["kind"] == "advisory-required"
    assert "process-only" in str(panel_seats("routine")["quality-arch"].get("note", ""))


# 6 ── domain-peer presence as its own regression line (contract §2.5) ──────

def test_domain_peer_in_every_triggered_panel():
    for panel in TRIGGERED:
        assert "domain-peer" in panel_seats(panel), f"{panel}: no domain-peer seat (D3/D5)"


# 7 ── peer ladder: finite, closed, terminating; borrow needs registered tags ─

def test_peer_ladder_rungs_and_borrow_targets():
    rungs = [str(r) for r in REVIEW["peer_ladder"]]
    assert rungs, "peer_ladder must be non-empty"
    assert len(rungs) == len(set(rungs)), "peer_ladder must be finite without duplicates"
    assert set(rungs) <= set(PEER_LADDER_RUNGS), f"unknown rungs: {set(rungs) - set(PEER_LADDER_RUNGS)}"
    assert rungs[-1] == "tl-assigned-co-verifier", "the ladder must terminate with the TL-assigned fallback"
    role_tags = {r["id"]: {str(t) for t in (r.get("tags") or [])} for r in ORG["roles"]}
    for g in ORG["groups"]:
        for b in g.get("borrowed") or []:
            assert b["surface_tag"] in role_tags.get(b["role"], set()), \
                f"group '{g['name']}' borrows '{b['role']}' under unregistered tag '{b['surface_tag']}'"


def test_borrow_rung_csharp_hole_regression():
    # SFE hole: without a registered ui-cross-platform tag the reverse
    # csharp↔UI borrow rung is unexpressible by machine — pin the yaml fact
    # AND that stripping it fails composition.
    csharp = next(r for r in ORG["roles"] if r["id"] == "developer-csharp")
    assert "ui-cross-platform" in (csharp.get("tags") or []), \
        "developer-csharp lost the ui-cross-platform tag (D5 rung 3)"
    bad = deepcopy(ORG)
    bad_role = next(r for r in bad["roles"] if r["id"] == "developer-csharp")
    del bad_role["tags"]
    errors = validate_review(bad)
    assert any("ui-cross-platform" in e for e in errors), \
        "removing the csharp tag must fail the borrow rung, not fall back silently"


# 8 ── yaml ↔ managed block consistency (the generated reading of §4 seats) ──

def test_managed_review_block_matches_yaml_in_both_mirrors():
    block = render_review_block(ORG)
    assert len(INSTRUCTION_TARGETS) == 2, "generator must cover source + hub mirror"
    for target in INSTRUCTION_TARGETS:
        text = target.read_text(encoding="utf-8")
        assert REVIEW_MARKER_BEGIN in text and REVIEW_MARKER_END in text, \
            f"{target}: review markers missing — run scripts/gen_org_mapping.py (build inserts the region)"
        m = re.search(
            re.escape(REVIEW_MARKER_BEGIN) + r"\n\n(.*?)\n\n" + re.escape(REVIEW_MARKER_END),
            text, re.DOTALL,
        )
        assert m, f"{target.name}: markers must be separated from content by a blank line"
        assert m.group(1) == block, f"{target.name}: managed review block stale against org-structure.yaml"
    # every declared seat is mentioned in the resolved composition or the seat map
    for seat in REVIEW["seats"]:
        assert f"| {seat} |" in block, f"seat '{seat}' absent from the generated block"
    for panel in REVIEW["panels"]:
        assert f"| {panel} |" in block, f"panel '{panel}' absent from the generated block"


def test_managed_block_deterministic():
    # In-process probe only; the cross-process pin (fresh hash seed) is the
    # `gen_org_mapping.py --check` drift leg of `make verify` — see the
    # generator docstring (determinism note).
    assert render_review_block(ORG) == render_review_block(deepcopy(ORG)), \
        "two renders of the same tree must be byte-identical (no timestamps, sorted)"


def test_signer_forbidden_seats_never_sign():
    # CR-091 D2/D4 (AA finding D-RP-05): flipping the critic seat or an
    # advisory mechanism to kind: signer must fail the validator — today by
    # tree shape, tomorrow against a tempting new panel form.
    cases = {  # seat -> panel where its row physically lives
        "quality-arch": "routine",
        "domain-peer": "routine",
        "integrator-advisory": "seam",
        "co-verifier": "multi_hand",
    }
    for seat, panel_name in cases.items():
        bad = deepcopy(ORG)
        panel = bad["review"]["panels"][panel_name]
        rows = panel if isinstance(panel, list) else panel.get("add") or []
        mutated = [r for r in rows if r.get("seat") == seat]
        assert mutated, f"fixture drift: '{seat}' row no longer lives in {panel_name}"
        for row in mutated:
            row["kind"] = "signer"
        errors = validate_review(bad)
        assert any("may never sign" in e for e in errors), f"{seat}: {errors}"


# 9 ── guard: the whole-project --leg enum is NOT touched by line D ─────────

def test_cascade_leg_enum_unchanged():
    enum = "--leg {security,quality,design,docs,code}"
    # the enum's real home is the instrument tuple, not the doc string
    # (SEC-D1-001): widen rules.py and the guard goes red even if SKILL.md
    # is left untouched.
    tuple_lit = 'LEGS = ("security", "quality", "design", "docs", "code")'
    for tool in (
        REPO / "skills" / "cascade-review" / "tool" / "gcw_cascade" / "rules.py",
        REPO / "plugins" / "gcw-cascade" / "skills" / "cascade-review" / "tool" / "gcw_cascade" / "rules.py",
    ):
        assert tool.exists(), tool
        assert tuple_lit in tool.read_text(encoding="utf-8"), \
            f"{tool}: the gcw-cascade LEGS tuple moved — line D must not widen the whole-project instrument (CR-091 D9)"
    for rel in (
        REPO / "skills" / "cascade-review" / "SKILL.md",
        REPO / "plugins" / "gcw-cascade" / "skills" / "cascade-review" / "SKILL.md",
    ):
        assert rel.exists(), rel
        assert enum in rel.read_text(encoding="utf-8"), \
            f"{rel}: the gcw-cascade leg enum moved — line D must not widen the whole-project instrument (contract §6/D9)"


# 10 ── duties ⊆ grants: the review section added no duty row ───────────────

def test_review_section_adds_no_new_duty():
    assert set(ORG["duties"]) == {"dispatch", "verify", "freshness", "memory"}, \
        "duties-map is closed (P7 doctrine, D2): the panel reuses existing duties, no new row"
    assert validate(ORG, PROFILES) == [], "duties⊆grants must stay green with review: present"


def test_advisory_seats_instantiate_via_verify_duty():
    # D2 executability: a panel peer/advisory leg = re-use of the verify duty
    # (execute+read); the integrator and the language leaves must carry it.
    roles = {r["id"]: r for r in ORG["roles"]}
    for rid in ("fullstack-integrator", *[i for i in roles if i.startswith("developer-")]):
        assert "verify" in roles[rid]["duties"], f"{rid}: advisory/peer legs instantiate through the verify duty"
    assert "dispatch" not in roles["fullstack-integrator"]["duties"], "the integrator stays a leaf"


# 11 ── seats referenced by panels all exist and resolve (closed universe) ───

def test_seat_universe_closed():
    used = set()
    for panel in REVIEW["panels"]:
        rows = panel_composition(ORG, panel)[1]
        if panel_composition(ORG, panel)[0] != "instrument":
            used |= {r["seat"] for r in rows if isinstance(r, dict)}
    assert used <= set(REVIEW["seats"]), f"panels use undeclared seats: {sorted(used - set(REVIEW['seats']))}"
    for seat in sorted(set(REVIEW["seats"]) - used):
        pytest.fail(f"review.seats.{seat} is declared but no panel uses it — dead seat, trim or wire it")


# 12 ── SOFT, order-sensitive (AA leg carriers): CR-091 pointer in the prose ─
# If this is red while the AA leg has not landed, it is a leg-ORDERING report
# to the chair — NOT a weakening item; the QA leg must not relax it.

def test_cascade_prose_carries_cr091_pointer():
    mirrors = (
        REPO / "instructions" / "cascade-fullproject.instructions.md",
        REPO / ".github" / "instructions" / "cascade-fullproject.instructions.md",
    )
    present = any(p.exists() and "CR-091" in p.read_text(encoding="utf-8") for p in mirrors)
    assert present, (
        "CR-091 pointer not yet in cascade-fullproject (either mirror) — "
        "AA-leg dependency, report ordering to the chair, do not weaken"
    )

"""Executability tests for the agent org structure (CR-088, ArchCom 2026-12-28).

Machine source: org-structure.yaml. The test asserts that every org duty is
backed by real grants in the role's tool_profile (tool-profiles.yaml), that
group leaves never carry the dispatch duty and leaders always do, that the
declared agent bodies exist with matching frontmatter — and that the managed
mapping block inside the `agent-org-structure` instruction (canonical source
and root mirror) is byte-fresh against the generator.

Markdown is never parsed: the table lives as a marker-bounded generated block
and the check compares rendered bytes, not prose.
"""
from __future__ import annotations

import sys
from copy import deepcopy
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts.gen_org_mapping import (  # noqa: E402
    INSTRUCTION_TARGETS,
    MARKER_BEGIN,
    MARKER_END,
    agent_body,
    load_profiles,
    load_yaml,
    parse_frontmatter,
    render_block,
    strict_load_text,
    validate,
)

ORG = load_yaml(REPO / "org-structure.yaml")
PROFILES = load_profiles()


def test_org_machine_source_shape():
    duties = ORG.get("duties") or {}
    assert {"dispatch", "verify", "freshness", "memory"} <= set(duties)
    assert duties["memory"] == [
        "vesma/vesma_recall_context",
        "vesma/vesma_search",
        "vesma/vesma_save_context",
        "vesma/vesma_add",
        "vesma/vesma_assemble_context",
    ]
    assert "agent" in duties["dispatch"]
    roles = {r["id"]: r for r in ORG.get("roles") or []}
    # P8b pin doctrine: the roster derives from the source, never a literal
    # count — group rosters + explicit non-group posts (group_label).
    referenced: set[str] = set()
    for g in ORG.get("groups") or []:
        referenced.add(g["leader"])
        referenced.update(g.get("members") or [])
        referenced.update(b.get("role") for b in (g.get("borrowed") or []))
    non_member = {rid for rid, r in roles.items() if r.get("group_label")}
    assert set(roles) == referenced | non_member, (
        f"roles must equal group rosters + non-group posts; "
        f"only-in-roles={sorted(set(roles) - referenced - non_member)} "
        f"only-in-groups={sorted(referenced - set(roles))}"
    )
    for rid, r in roles.items():
        if rid.startswith("developer-"):
            assert r["tool_profile"] == "implementer-backend", rid
            assert "dispatch" not in r["duties"], rid
            assert r["session_levels"] == ["L3"], rid
            assert r["user_invocable"] is False, rid
    intg = roles.get("fullstack-integrator")
    assert intg is not None and intg.get("signer") is False
    assert "dispatch" not in intg["duties"]
    for lid in ("group-lead-backend", "group-lead-frontend"):
        assert "dispatch" in roles[lid]["duties"]
        assert PROFILES[roles[lid]["tool_profile"]], lid


def test_executability_duties_subset_grants():
    errors = validate(ORG, PROFILES)
    assert errors == [], "\n".join(errors)


def test_leaf_profiles_have_no_agent_grant():
    # mechanical anti-relay: a language-developer body must not be able to
    # spawn subagents until a ratified exception says otherwise
    for role in ORG.get("roles") or []:
        if "dispatch" in (role.get("duties") or []):
            continue
        tools = PROFILES[role["tool_profile"]]
        assert "agent" not in tools, role["id"]


def test_leader_bodies_carry_agent_grant():
    for role in ORG.get("roles") or []:
        if "dispatch" not in (role.get("duties") or []):
            continue
        body = agent_body(role)
        assert body is not None and body.exists(), role["id"]
        fm = parse_frontmatter(body) or {}
        assert fm.get("tool_profile") == role["tool_profile"], role["id"]
        assert "agent" in PROFILES[fm["tool_profile"]], role["id"]


def _carrier_errors(org: dict) -> list[str]:
    """CR-092 executability half: a role carrying the `dispatch` duty must
    declare the transport on which that duty is legal — the leader's L2
    carrier instantiation. While a harness withholds `agent` from in-process
    L3 runs (observed: zcode-adapter), dispatch on a subagent-only role is
    a duty without a legal runtime instantiation (CR-046 cause 3)."""
    errs: list[str] = []
    for role in org.get("roles") or []:
        if "dispatch" not in (role.get("duties") or []):
            continue
        rid = role["id"]
        if "carrier-session" not in (role.get("runtime_kind") or []):
            errs.append(f"{rid}: dispatch duty without carrier-session runtime_kind")
        if "L2" not in (role.get("session_levels") or []):
            errs.append(f"{rid}: dispatch duty without L2 session level")
    return errs


def test_dispatch_roles_declare_carrier():
    # CR-092 (ArchCom 2026-12-30): group-as-carrier — dispatch roles declare
    # their carrier transport in the CR-084 columns of the machine source.
    assert _carrier_errors(ORG) == []


def test_carrier_pin_fails_on_mutation():
    # CR-087 discipline: the pin must go red when the carrier declaration
    # disappears (mutation evidence for the wave, never a vacuous green).
    bad = deepcopy(ORG)
    for r in bad["roles"]:
        if r["id"] == "group-lead-backend":
            r["runtime_kind"] = ["in-process-subagent"]
    errs = _carrier_errors(bad)
    assert any("group-lead-backend" in e for e in errs), errs


def test_managed_block_fresh_in_instruction_and_mirror():
    block = render_block(ORG)
    assert len(INSTRUCTION_TARGETS) == 2, "generator must cover source + hub mirror"
    for target in INSTRUCTION_TARGETS:
        assert target.exists(), target
        text = target.read_text(encoding="utf-8")
        assert MARKER_BEGIN in text and MARKER_END in text, target.name
        import re

        m = re.search(
            re.escape(MARKER_BEGIN) + r"\n\n(.*?)\n\n" + re.escape(MARKER_END),
            text,
            re.DOTALL,
        )
        assert m, f"markers must be separated from their content by a blank line: {target.name}"
        assert m.group(1) == block, f"managed org mapping block stale in {target.name}"


def test_developer_bodies_reference_single_sources_not_inline_blocks():
    # aux norms + self-check grammar stay single-sourced (CR-070 wiring):
    # each developer body cites dev-self-check by name and never restates
    # the evidence-pack field vocabulary
    for role in ORG.get("roles") or []:
        if role["id"].startswith("developer-"):
            body = agent_body(role)
            text = body.read_text(encoding="utf-8")
            assert "dev-self-check" in text, role["id"]
            assert "self-check: v1" in text, role["id"]
            assert "closed" in text and "vocabulary" in text, role["id"]


def test_strict_loader_rejects_duplicate_keys():
    # QA-P2-2: safe_load collapses duplicates — the machine source of CR-088
    # must never silently lose a duties/roles entry to a later key
    dup = "duties:\n  dispatch: [agent]\n  dispatch: [web]\n"
    with pytest.raises(yaml.YAMLError, match="duplicate key"):
        strict_load_text(dup)
    ok = "duties:\n  dispatch: [agent]\n  verify: [execute]\n"
    assert strict_load_text(ok)["duties"]["dispatch"] == ["agent"]


def test_empty_duty_grants_fail_not_vacuous():
    bad = deepcopy(ORG)
    bad["duties"]["dispatch"] = []  # duties⊆grants would be vacuously true
    errors = validate(bad, PROFILES)
    assert any("empty required grants" in e for e in errors), errors


# Toolchain marker per language (the assertion command each body must cite);
# the language list itself derives from the org source.
LANG_MARKERS = {
    "python": "ruff",
    "typescript": "eslint",
    "go": "golangci-lint",
    "rust": "clippy",
    "java": "gradle",
    "csharp": "dotnet",
    "kotlin": "gradle",
    "swift": "swift test",
    "c": "ctest",
    "cpp": "ctest",
}


@pytest.mark.parametrize(
    "lang",
    sorted(r["language"] for r in ORG.get("roles") or [] if r.get("language")),
)
def test_language_block_present(lang):
    role = next(
        r for r in ORG.get("roles") or [] if r.get("language") == lang
    )
    text = agent_body(role).read_text(encoding="utf-8")
    marker = LANG_MARKERS[lang]
    assert marker in text, f"{role['id']}: toolchain assertion '{marker}' missing"
    assert "stack-profile" in text, role["id"]
    assert "shows-red-on-mutation" in text, role["id"]

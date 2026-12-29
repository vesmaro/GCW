"""P8 roster expansion — preventive source-derived pins (leg QA, contract P8a §2.4/§2.5;
FIX-P8w1 adds the wave-unification pins (a/b/c) and the source-derived signer guard).

Every expectation here is derived at collection time from the machine sources
(`frameworks.yaml`, `org-structure.yaml`, plugin manifests) — never a literal
roster. The pins land BEFORE the bodies (P8b): they turn green when P8b lands
and fail loudly if a role is added to the yaml without its bodies. No skip, no
xfail: a pending batch is a red assertion with a named cause (CR-019).

Framework-map layout fact (recorded here so nobody re-derives it wrong):
stack-profile ships as unmanaged directory-form (check_catalog 2d, hub + 3
plugin legs: gcw-engineering, gcw-frontend, gcw-code-review; gcw-core lists
stack-profile under `skills_pending_canonization` — NOT a carrier). The map is
ONE generated file `framework-map.md` per carrier; the six existing per-language
cards are untouched, so VG-12 dup-name counting (skill NAMES carried by >1
plugin) does not move.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts.gen_framework_map import render, targets  # noqa: E402
from scripts.gen_org_mapping import load_profiles, load_yaml  # noqa: E402

FW = load_yaml(REPO / "frameworks.yaml")
ORG = load_yaml(REPO / "org-structure.yaml")
LANGS: dict = FW.get("langs") or {}
ROLES: dict[str, dict] = {r["id"]: r for r in ORG.get("roles") or []}
PROFILES = load_profiles()
STATUSES = {"core", "common", "watch"}


# ------------------------------------------------------------- frameworks.yaml

def test_frameworks_source_shape():
    assert FW.get("provenance") == "d287bca0", "evidence header must name the data leg"
    assert FW.get("checked") == "2026-12-29"
    assert len(LANGS) == 10, sorted(LANGS)
    for lang, rows in LANGS.items():
        cores = 0
        for r in rows or []:
            assert r.get("status") in STATUSES, f"{lang}/{r.get('name')}"
            assert r.get("name"), lang
            assert r.get("last_checked") == "2026-12-29", f"{lang}/{r['name']}"
            cores += r["status"] == "core"
        assert cores <= 8, f"{lang}: core budget breached ({cores})"


def test_org_languages_covered_by_map():
    """Every language claimed by an org role has a map — derived, not literal."""
    org_langs = {r["language"] for r in ROLES.values() if r.get("language")}
    assert org_langs <= set(LANGS), org_langs - set(LANGS)


# ------------------------------------------------------------------- rendering

def test_framework_map_fresh():
    """The managed files match the generator (same contract as gen_org_mapping)."""
    expected = render(LANGS, str(FW.get("provenance", "?")), str(FW.get("checked", "?")))
    tgts = targets()
    assert len(tgts) == 4, [str(t) for t in tgts]  # hub + 3 declared carriers
    for path in tgts:
        assert path.exists(), f"missing rendered map: {path}"
        assert path.read_text(encoding="utf-8") == expected, f"drift: {path}"


def test_map_markers_closed_per_lang():
    expected = render(LANGS, "x", "y")
    for lang in LANGS:
        assert f"<!-- framework-map:begin lang={lang} -->" in expected
        assert f"<!-- framework-map:end lang={lang} -->" in expected


# ------------------------------------------------------------------ roster pins

def test_roles_subset_bodies():
    """P8b gate, active BEFORE the batch: every org role names a real agent
    body (hub + plugin carrier). Red with a named list while P8b is pending —
    green is the proof the batch landed; this assertion must never be skipped."""
    missing = []
    for rid, r in ROLES.items():
        agent = r.get("agent") or ""
        hub = REPO / "agents" / f"{agent}.agent.md"
        leg = REPO / "plugins" / (r.get("plugin") or "?") / "agents" / f"{agent}.agent.md"
        if not hub.exists() or not leg.exists():
            missing.append(rid)
    assert not missing, f"roles without bodies (pending P8b batch): {sorted(missing)}"


def _roles_with_body() -> list[str]:
    return sorted(
        rid
        for rid, r in ROLES.items()
        if (REPO / "agents" / f"{r.get('agent')}.agent.md").exists()
    )


@pytest.mark.parametrize("rid", _roles_with_body())
def test_existing_body_shape(rid: str):
    """Per-role structural checks, parametrized over bodies that EXIST at
    collection time; roles still without bodies are not silently skipped —
    they are the named red of test_roles_subset_bodies until P8b lands."""
    r = ROLES[rid]
    hub = REPO / "agents" / f"{r.get('agent')}.agent.md"
    text = hub.read_text(encoding="utf-8")
    fm = dict(
        line.split(":", 1)
        for line in text.split("---", 2)[1].splitlines()
        if ":" in line and not line.startswith(" ")
    )
    prof = fm.get("tool_profile", "").strip()
    assert prof == r.get("tool_profile"), f"{rid}: profile drift body '{prof}'"
    assert prof in PROFILES, f"{rid}: unknown profile {prof}"
    # leaves never carry dispatch (CR-088 anti-relay, derived rule)
    if r.get("language"):
        assert "dispatch" not in (r.get("duties") or []), rid
        assert "runSubagent" in text or "You do NOT delegate" in text, (
            f"{rid}: leaf body must state the delegation boundary"
        )
    # pointer-only doctrine present once the dev-self-check era bodies land
    if "developer" in rid:
        assert "dev-self-check" in text, f"{rid}: pointer to dev-self-check missing"


# ----------------------------------------------------------------- join guards

def _norm(s: str) -> str:
    return " ".join(s.split())


LEADERS = {g["leader"] for g in ORG.get("groups") or [] if g.get("leader")}
SIGNER_FALSE = {rid for rid, r in ROLES.items() if r.get("signer") is False}
BODY_ROLES = sorted(
    rid for rid, r in ROLES.items()
    if (REPO / "agents" / f"{r.get('agent')}.agent.md").exists()
)
LEAF_INTEGRATOR = [
    rid for rid in BODY_ROLES
    if rid.startswith("developer-") or rid == "fullstack-integrator"
]


def test_leader_join_source_derived():
    """Signer semantics from the machine source, no name literals: legal
    leader-sign roles = groups[].leader; roles flagged signer:false (and any
    future liaison candidate) must be disjoint from it."""
    assert LEADERS <= set(ROLES), LEADERS - set(ROLES)
    assert (LEADERS & SIGNER_FALSE) == set(), (
        f"signer:false roles must not be group leaders: {LEADERS & SIGNER_FALSE}"
    )
    non_leaders = set(ROLES) - LEADERS
    assert SIGNER_FALSE <= non_leaders


def test_pack_negative_integrator_sign_refused():
    """The grammar validator (test_dev_selfcheck join) must refuse a pack
    signed by a signer:false role — end-to-end, not just the yaml guard."""
    spec = importlib.util.spec_from_file_location(
        "tds_join_probe", REPO / "tests" / "test_dev_selfcheck.py"
    )
    tds = importlib.util.module_from_spec(spec)
    sys.modules["tds_join_probe"] = tds
    spec.loader.exec_module(tds)
    for rid in sorted(SIGNER_FALSE):
        agent = ROLES[rid]["agent"]
        bad = tds.GOLDEN_CODE.replace(
            "group-lead-backend senior-system-engineer", f"{rid} {agent}"
        )
        errs = tds.validate_pack(bad)
        assert any("not a group-leader" in e for e in errs), (rid, errs)


# ------------------------------------------- P8 wave-unification pins (FIX-P8w1)

MAP_FRAGMENTS = (
    "single-sourced in `frameworks.yaml`",
    "framework-map sections",
    "this body never lists frameworks",
)


@pytest.mark.parametrize("rid", LEAF_INTEGRATOR)
def test_framework_map_pointer_in_body(rid: str):
    """(a) Unification: every leaf/integrator body carries the canonical
    framework-map pointer (decision, recorded: the full canon SENTENCE is not
    in any machine source yet — until AA fixes it, the pin holds the two
    canon FRAGMENTS verbatim after whitespace normalization, so phrasing may
    wrap but the delegation cannot be paraphrased away)."""
    text = _norm(
        (REPO / "agents" / f"{ROLES[rid]['agent']}.agent.md").read_text(encoding="utf-8")
    )
    for frag in MAP_FRAGMENTS:
        assert _norm(frag) in text, f"{rid}: missing canon fragment {frag!r}"


@pytest.mark.parametrize("rid", LEAF_INTEGRATOR)
def test_framework_names_absent_from_body(rid: str):
    """(b) Drift kill: framework-kind names from frameworks.yaml never appear
    in a body — the map is the only carrier (runtime/pole kinds are exempt:
    toolchain asserts and ecosystem poles legitimately name themselves)."""
    text = (REPO / "agents" / f"{ROLES[rid]['agent']}.agent.md").read_text(encoding="utf-8")
    for rows in LANGS.values():
        for r in rows or []:
            if r.get("kind", "framework") != "framework":
                continue
            name = r["name"]
            core = name.split(" (")[0].strip()  # drop parentheticals
            if re.search(rf"\b{re.escape(core)}\b", text):
                pytest.fail(f"{rid}: framework name {core!r} leaked into the body")


NAMED_STASH = 'git stash push -m "shows-red'
STASH_LIST = 'git stash list --grep "shows-red'
REVERT_FORM = "revert the fix"
STASH_ALLOWANCE = "transient verification stash"


@pytest.mark.parametrize("rid", LEAF_INTEGRATOR)
def test_mutation_proof_form_shape(rid: str):
    """(c) Decision — roster-shape assertion, not a literal-form pin: every
    leaf/integrator body states the shows-red-on-mutation duty; the proof
    recipe is EITHER the named-stash form (which must pair push -m with
    list --grep retrieval and the stash-allowance clause in Hard denials —
    precedent git-workflow) OR the revert form; half-named forms fail."""
    text = _norm(
        (REPO / "agents" / f"{ROLES[rid]['agent']}.agent.md").read_text(encoding="utf-8")
    )
    assert "shows-red-on-mutation" in text, rid
    named = NAMED_STASH in text
    revert = REVERT_FORM in text
    # closed roster shapes: a recipe of its own language OR explicit
    # delegation to the owning leaf (integrator only form of rest — pinning
    # it as a phrase keeps "you do not invent a sixth" machine-held)
    delegation = "proof form is the owning leaf" in text
    assert named or revert or delegation, (
        f"{rid}: neither proof recipe nor delegation clause"
    )
    if delegation:
        assert "test-integrity" in text, f"{rid}: delegation without the skill pointer"
    if named:
        assert STASH_LIST in text, f"{rid}: named-stash push without list --grep retrieval"
        assert STASH_ALLOWANCE in text, f"{rid}: named-stash without the allowance clause"



def test_unowned_seam_term_single():
    """P8w3 term freeze (former P3-1): the two-hand second case reads ONE
    term across carriers — 'unowned seam surface' — and no paraphrase
    variants survive anywhere in the trio (F2 lesson, term-level)."""
    term = "unowned seam surface"
    carriers = {
        "skill": REPO / "skills-canonical/dev-self-check.SKILL.md",
        "registry": REPO / "canon/registry.md",
        "instruction": REPO / "instructions/agent-org-structure.instructions.md",
        "instruction-hub-mirror": REPO / ".github/instructions/agent-org-structure.instructions.md",
    }
    for name, path in carriers.items():
        text = _norm(path.read_text(encoding="utf-8"))
        assert term in text, f"{name}: frozen term missing"
        for alt in ("nobody owns", "unattributed surface"):
            assert alt not in text, f"{name}: paraphrase drift '{alt}'"

# ----------------------------------------------------------------- VG-12 guard

def test_vg12_skill_names_not_moved():
    """framework-map is a FILE inside existing stack-profile carriers, not a
    skill name; the dup-name baseline (installer/verify.py VG-12 = 26) stays.
    Counting formula mirrors VG-12: skill names carried by >1 plugin."""
    carriers: dict[str, set[str]] = {}
    for plugin_dir in sorted((REPO / "plugins").iterdir()):
        pj = plugin_dir / "plugin.json"
        if not pj.exists():
            continue
        for name in json.loads(pj.read_text(encoding="utf-8")).get("skills", []):
            if (plugin_dir / "skills" / name).exists():
                carriers.setdefault(name, set()).add(plugin_dir.name)
    dup = {n for n, c in carriers.items() if len(c) > 1}
    assert len(dup) == 26, sorted(dup)
    # the map files added no new skill directory anywhere
    for path in targets():
        skill_dir = path.parent.name
        assert skill_dir == "stack-profile", skill_dir

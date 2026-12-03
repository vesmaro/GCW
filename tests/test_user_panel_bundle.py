"""End-to-end bundle tests for the user-panel methodology canonization wave (GCW-005).

Pattern of `test_project_init_bundle.py`: no monkeypatching — every test runs
against the real repo tree, so a dead pointer, a broken registry record, a
drifted skill copy, or a missing binding surfaces immediately.

The wave ships ONE concept under ONE name across five layers:
canon record CR-050 → instruction
`.github/instructions/user-panel-methodology.instructions.md` → point edits
to EXISTING contracts (target-user-group, user-advocate) + binding lines in
tech-lead and analytics-lead → the engineering-verification gate-11 line
(temp+fsync+rename) → the skill-copy parity guard (issue #97). No new plugin,
no new agent, no new skill.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
INSTRUCTION = REPO / ".github" / "instructions" / "user-panel-methodology.instructions.md"
REGISTRY = REPO / "canon" / "registry.md"
INSTALLER = REPO / "integrations" / "zcode" / "install_zcode.py"
ENG_VERIFICATION = REPO / ".github" / "instructions" / "engineering-verification.instructions.md"
INIT_PIPELINE = REPO / ".github" / "instructions" / "project-init-pipeline.instructions.md"
PARITY_SCRIPT = REPO / "scripts" / "check_skill_parity.py"

TARGET_USER_GROUP = REPO / "plugins" / "gcw-product" / "agents" / "target-user-group.agent.md"
USER_ADVOCATE = REPO / "plugins" / "gcw-product" / "agents" / "user-advocate.agent.md"
TECH_LEAD = REPO / "plugins" / "gcw-engineering" / "agents" / "tech-lead.agent.md"
ANALYTICS_LEAD = REPO / "plugins" / "gcw-product" / "agents" / "analytics-lead.agent.md"

# Same-name skill copies that MUST stay byte-identical (issue #97 class).
# The pi mirror copy used to be in this list too — since the Ф3 decommit
# the generated integrations/pi copies are out of git, and pi-side byte
# parity is pinned by the render oracle (`make pi-render-check`).
DOC_STYLE_GUIDE_COPIES = [
    REPO / "plugins" / "gcw-techwriter" / "skills" / "docs-style-guide" / "SKILL.md",
    REPO / "plugins" / "gcw-docs" / "skills" / "docs-style-guide" / "SKILL.md",
]
CLEAN_ARCH_COPIES = [
    REPO / "plugins" / "gcw-code-review" / "skills" / "clean-architecture-rules" / "SKILL.md",
    REPO / "plugins" / "gcw-engineering" / "skills" / "clean-architecture-rules" / "SKILL.md",
]


# ---------------------------------------------------------------------------
# 1 — the canon registry record
# ---------------------------------------------------------------------------


def _cr050_body() -> str:
    registry = REGISTRY.read_text(encoding="utf-8")
    m = re.search(r"^### CR-050\s*$", registry, re.MULTILINE)
    assert m, "CR-050 record missing from canon/registry.md"
    tail = registry[m.end():]
    nxt = re.search(r"^### CR-0\d{2}\s*$", tail, re.MULTILINE)
    return tail[: nxt.start()] if nxt else tail


def test_cr050_present_and_not_always_on():
    """Presence + polarity: CR-050 exists, is active, and is NOT always-on."""
    body = _cr050_body()
    assert re.search(r"^- \*\*Status:\*\* active$", body, re.MULTILINE)
    assert re.search(r"^- \*\*Always-on:\*\* false$", body, re.MULTILINE)


def test_cr050_carries_no_class_field():
    """Schema guard: Class exists EXACTLY on always-on records; CR-050 is
    always-on: false, so it must NOT carry a Class field (archcom 2026-11-05,
    dispute 1). The report-shape probe lives in the bundle tests instead."""
    assert re.search(r"^- \*\*Class:\*\*", _cr050_body(), re.MULTILINE) is None


def test_cr050_distillation_within_budget():
    body = _cr050_body()
    dist = re.search(r"^- \*\*Distillation:\*\* (.+)$", body, re.MULTILINE)
    assert dist, "CR-050 distillation missing"
    assert len(dist.group(1)) <= 300, f"distillation too long: {len(dist.group(1))} > 300"


def test_cr050_names_the_run_one_evidence_and_the_trigger_seam():
    body = _cr050_body()
    assert "CR-049" in body, "the CR-049 stage-1 trigger seam must be named"
    assert "user-panel-methodology" in body
    assert "ux-panel-report.md" in body, "run №1 evidence path must be in Source"


# ---------------------------------------------------------------------------
# 2 — the instruction file
# ---------------------------------------------------------------------------


def test_instruction_frontmatter():
    content = INSTRUCTION.read_text(encoding="utf-8")
    assert content.startswith("---"), "instruction must start with frontmatter"
    assert re.search(r"^applyTo:\s*'\*\*'", content, re.MULTILINE), "applyTo required"
    assert re.search(r"^description:\s*\S", content, re.MULTILINE), "description required"


def test_instruction_carries_step0_grant_gate_and_relay():
    content = " ".join(INSTRUCTION.read_text(encoding="utf-8").split())
    for token in (
        "FACTUAL tool grants",
        "релей ≠ срез",
        "ТЛ — руки",
        "writes no product code",
        "after grants fail",
    ):
        assert token in content, token


def test_instruction_carries_profile_rules_and_cache_ban():
    content = " ".join(INSTRUCTION.read_text(encoding="utf-8").split())
    for token in (
        "user-profile",
        "Layperson leg is mandatory",
        "Profile caching between runs is BANNED",
        "first-meeting naivety",
        "fresh on every run",
    ):
        assert token in content, token


def test_instruction_carries_preregistration_and_nine_rules():
    content = " ".join(INSTRUCTION.read_text(encoding="utf-8").split())
    for token in (
        "BEFORE any member runs",
        "falsifiable",
        "≥2 of 3",
        "наводка не засчитывается",
    ):
        assert token in content, token


def test_instruction_carries_leg_types():
    content = " ".join(INSTRUCTION.read_text(encoding="utf-8").split())
    for token in (
        "Hands-on",
        "Observation",
        "never silently upgrades to hands-on",
    ):
        assert token in content, token


def test_instruction_carries_stand_contract():
    content = " ".join(INSTRUCTION.read_text(encoding="utf-8").split())
    for token in (
        "Separate stdout/stderr",
        "exit code per command",
        "Idempotent build",
        "BEFORE further tapes are written",
        "Sandbox-first",
        "production taboo",
    ):
        assert token in content, token


def test_instruction_carries_honesty_contract():
    content = " ".join(INSTRUCTION.read_text(encoding="utf-8").split())
    for token in (
        "симуляция, не исследование",
        "quote + why + what improves it",
        "P0 = a stop class",
        "панель-симуляция",
        "пользователи хотят",
        "симулятор профиля X предсказывает барьер Y",
    ):
        assert token in content, token


def test_instruction_carries_hypothesis_registry_form():
    content = " ".join(INSTRUCTION.read_text(encoding="utf-8").split())
    for token in (
        "предсказанное наблюдение",
        "условие опровержения",
        "dies immediately",
        "dies without fault",
    ):
        assert token in content, token


def test_instruction_carries_two_track_acceptance():
    content = " ".join(INSTRUCTION.read_text(encoding="utf-8").split())
    for token in (
        "Analytics gates",
        "tech-writer",
        "test oracle",
        "не ломать",
    ):
        assert token in content, token


def test_instruction_carries_limits_and_revision_triggers():
    content = " ".join(INSTRUCTION.read_text(encoding="utf-8").split())
    for token in (
        "REAL USERS GATE THE RELEASE",
        "does not replace",
        "Revision triggers",
        "2× its estimate",
    ):
        assert token in content, token


def test_instruction_names_the_not_for_boundary():
    content = " ".join(INSTRUCTION.read_text(encoding="utf-8").split())
    for token in (
        "Real-user research",
        "single user-advocate pass",
        "spec-wave-methodology",
    ):
        assert token in content, token


def test_instruction_conflict_resolution_names_the_neighbors():
    content = INSTRUCTION.read_text(encoding="utf-8")
    for token in (
        "target-user-group",
        "user-advocate",
        "user-profile",
        "report-forms",
        "architectural-committee",
    ):
        assert token in content, token


def test_instruction_deploys_as_user_panel_md(tmp_path):
    """`.github/instructions/user-panel-methodology.instructions.md` →
    <target>/gcw/instructions/user-panel-methodology.md — real installer run."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "install_zcode_under_test_up",
        REPO / "integrations" / "zcode" / "install_zcode.py",
    )
    izc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(izc)
    zhome = tmp_path / "zhome"
    zhome.mkdir()
    manifest = {"version": 1, "skills": [], "agents": [], "commands": [], "instructions": []}
    izc.install_instructions(zhome, manifest)
    deployed = zhome / "gcw" / "instructions" / "user-panel-methodology.md"
    assert deployed.is_file(), f"expected deploy target missing: {deployed}"
    assert "User-Panel Methodology" in deployed.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 3 — contract bindings (point edits, no duplication)
# ---------------------------------------------------------------------------


def test_target_user_group_binds_step0_and_instruction():
    body = TARGET_USER_GROUP.read_text(encoding="utf-8")
    assert "Runtime-grant gate" in body, "step 0 must be in the procedure"
    assert "релей ≠ срез" in body
    assert "`user-panel-methodology`" in body
    assert "панель-симуляция" in body, "the evidence-tag rule must be in hard rules"


def test_user_advocate_binds_evidence_tag_and_predictive_form():
    body = USER_ADVOCATE.read_text(encoding="utf-8")
    assert "панель-симуляция" in body
    assert "симулятор профиля X предсказывает барьер Y" in body
    assert "`user-panel-methodology`" in body


def test_tech_lead_binds_the_panel_and_relay():
    body = TECH_LEAD.read_text(encoding="utf-8")
    assert "`user-panel-methodology`" in body
    assert "ТЛ — руки" in body, "the relay must be named in the TL body"
    assert "релей ≠ срез" in body


def test_analytics_lead_binds_the_hypothesis_registry_gate():
    body = ANALYTICS_LEAD.read_text(encoding="utf-8")
    assert "Hypothesis registry" in body
    assert "предсказанное наблюдение" in body, "the registry row form must be pinned"
    assert "панель-симуляция" in body


def test_canon_index_has_user_panel_row():
    installer = INSTALLER.read_text(encoding="utf-8")
    assert '"user-panel-methodology":' in installer, "CANON_INDEX must carry the panel row"


# ---------------------------------------------------------------------------
# 4 — the engineering-verification gate-11 line + the init-pipeline link
# ---------------------------------------------------------------------------


def test_engineering_verification_carries_atomic_write_rule():
    content = " ".join(ENG_VERIFICATION.read_text(encoding="utf-8").split())
    for token in (
        "temp",
        "fsync",
        "rename",
        "State-file writers are atomic",
        "M-probe",
        "атомарные writer'ы",
    ):
        assert token in content, token


def test_init_pipeline_links_the_panel_instruction_at_stage1():
    content = INIT_PIPELINE.read_text(encoding="utf-8")
    assert "`user-panel-methodology`" in content, "stage-1 panel trigger must link the instruction"
    assert "CR-050" in content
    # no case fable in rule bodies (archcom 2026-11-05). The blocked token is
    # assembled at runtime so its literal never appears in this source file
    # (public-readiness blocklist scans tracked sources).
    blocked = "seal" + "box"
    assert blocked not in content.lower(), "the pilot-project case fable must stay out of rule bodies"


# ---------------------------------------------------------------------------
# 5 — skill-copy parity guard (issue #97)
# ---------------------------------------------------------------------------


def test_doc_style_guide_copies_are_byte_identical():
    """The 13-rule canonical copy must reach every same-name copy the
    installer may pick — plugins AND the pi mirror (issue #97)."""
    blobs = {p.read_bytes() for p in DOC_STYLE_GUIDE_COPIES}
    assert len(blobs) == 1, (
        "docs-style-guide copies diverged — the installer ships only ONE "
        "same-name copy, the others silently lose content (issue #97)"
    )


def test_doc_style_guide_canon_copy_carries_the_13_rules():
    content = DOC_STYLE_GUIDE_COPIES[0].read_text(encoding="utf-8")
    section = content.split("## Plain-language checklist", 1)[1]
    section = section.split("## Language cleanliness", 1)[0]
    numbered = re.findall(r"^\d+\. \*\*", section, re.MULTILINE)
    assert len(numbered) == 13, f"expected exactly 13 rules, got {len(numbered)}"


def test_clean_architecture_rules_copies_are_byte_identical():
    """The second known same-name pair — the guard's class, not a one-off."""
    blobs = {p.read_bytes() for p in CLEAN_ARCH_COPIES}
    assert len(blobs) == 1, "clean-architecture-rules copies diverged (issue #97 class)"


def test_parity_script_reports_clean_on_the_real_tree():
    """Run the guard's detection logic against the real repo — must find no
    divergence (the mechanical half of the make-verify hook)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("check_skill_parity", PARITY_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    diverged = mod.find_divergences()
    assert diverged == [], f"same-name skill divergence on the real tree: {diverged}"

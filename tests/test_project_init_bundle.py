"""End-to-end bundle tests for the project-init pipeline canonization wave (client project GCW-004).

Pattern of `test_report_forms_bundle.py` / `test_design_bundle.py`: no
monkeypatching — every test runs against the real repo tree, so a dead
pointer, a broken registry record, or a drifted asset surfaces immediately.

The wave ships ONE concept under ONE name across four layers:
canon record CR-049 → instruction
`.github/instructions/project-init-pipeline.instructions.md` → assets in
EXISTING skills (docs-style-guide plain-language checklist; tpl-spec EARS
form + GOST 34.602-2020 mapping appendix; one acceptance line in the
report-forms instruction) → binding lines in 6 agent bodies + the installer
CANON_INDEX row. No new plugin, no new skill, no seventh template.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
INSTRUCTION = REPO / ".github" / "instructions" / "project-init-pipeline.instructions.md"
REGISTRY = REPO / "canon" / "registry.md"
INSTALLER = REPO / "integrations" / "zcode" / "install_zcode.py"
STYLE_GUIDE = REPO / "plugins" / "gcw-techwriter" / "skills" / "docs-style-guide" / "SKILL.md"
REPORT_FORMS_INSTR = REPO / ".github" / "instructions" / "report-forms.instructions.md"
TPL_SPEC = (
    REPO / "plugins" / "gcw-techwriter" / "skills" / "report-forms" / "templates" / "tpl-spec.md"
)

BINDING_AGENTS = [
    "gcw-concierge/agents/concierge.agent.md",
    "gcw-product/agents/product-manager.agent.md",
    "gcw-product/agents/product-architect.agent.md",
    "gcw-engineering/agents/tech-lead.agent.md",
    "gcw-techwriter/agents/tech-writer.agent.md",
    "gcw-product/agents/analytics-lead.agent.md",
]

# Forbidden in the DELIVERED-ARTIFACT template blocks of the instruction
# (document neutrality of report-forms; process prose outside the fences
# names roles legitimately).
TEMPLATE_NEUTRALITY_TOKENS = [
    "Tech Lead",
    "Tech Writer",
    "Product Manager",
    "Product Architect",
    "Analytics Lead",
    "архком",
    "Архитектурный комитет",
    "GCW:",
]

# The 10 mandatory sections of GOST 34.602-2020 (numbering must stay 1..10
# with no gaps and no reordering; titles per the corroborated research
# /tmp/gcw-m2-research/report.md §1.12, domain-neutralized where the GOST
# says «АС» — the discipline is adopted, not the ceremony).
GOST_APPENDIX_SECTIONS = [
    "Общие сведения",
    "Цели и назначение",
    "Характеристика объектов автоматизации",
    "Требования к системе",
    "Состав и содержание работ",
    "Порядок разработки системы",
    "Порядок контроля и приёмки",
    "Требования к подготовке объекта",
    "Требования к документированию",
    "Источники разработки",
]


# ---------------------------------------------------------------------------
# 1 — the canon registry record
# ---------------------------------------------------------------------------


def _cr049_body() -> str:
    registry = REGISTRY.read_text(encoding="utf-8")
    m = re.search(r"^### CR-049\s*$", registry, re.MULTILINE)
    assert m, "CR-049 record missing from canon/registry.md"
    tail = registry[m.end():]
    nxt = re.search(r"^### CR-0\d{2}\s*$", tail, re.MULTILINE)
    return tail[: nxt.start()] if nxt else tail


def test_cr049_present_and_not_always_on():
    """Presence + polarity: CR-049 exists, is active, and is NOT always-on
    (the generic shape/continuity invariants are guarded in
    test_report_forms_bundle.py; this pins the wave's own record)."""
    body = _cr049_body()
    assert re.search(r"^- \*\*Status:\*\* active$", body, re.MULTILINE)
    assert re.search(r"^- \*\*Always-on:\*\* false$", body, re.MULTILINE)
    assert re.search(r"^- \*\*Class:\*\*", body, re.MULTILINE) is None, (
        "CR-049 must NOT carry a Class field (Class exists exactly on always-on records)"
    )


def test_cr049_distillation_within_budget():
    body = _cr049_body()
    dist = re.search(r"^- \*\*Distillation:\*\* (.+)$", body, re.MULTILINE)
    assert dist, "CR-049 distillation missing"
    assert len(dist.group(1)) <= 300, f"distillation too long: {len(dist.group(1))} > 300"


def test_cr049_names_the_spec_wave_seam():
    """The bilateral seam: CR-049 must reference CR-048 (the ratified core
    handover) — the pair was decided as a pair."""
    assert "CR-048" in _cr049_body()


# ---------------------------------------------------------------------------
# 2 — the instruction file
# ---------------------------------------------------------------------------


def test_instruction_frontmatter():
    content = INSTRUCTION.read_text(encoding="utf-8")
    assert content.startswith("---"), "instruction must start with frontmatter"
    assert re.search(r"^applyTo:\s*'\*\*'", content, re.MULTILINE), "applyTo required"
    assert re.search(r"^description:\s*\S", content, re.MULTILINE), "description required"


def test_instruction_carries_the_five_stage_skeleton():
    content = INSTRUCTION.read_text(encoding="utf-8")
    for token in (
        "Stage 0 — Idea",
        "Stage 1 — Concept",
        "Stage 2 — Clarification/ratification",
        "Stage 3 — Spec",
        "Stage 4 — Decomposition",
        "Gate G0",
        "Gate G1",
        "Gate G2",
        "ratified core",
    ):
        assert token in content, token


def test_instruction_carries_question_filter_and_cap():
    content = INSTRUCTION.read_text(encoding="utf-8")
    for token in (
        "zero",  # stage-0 budget
        "≤2",  # stage-1 budget
        "blocking minimum",
        "price of error",
        "5 open questions",  # the cap
        "concept defect",
    ):
        assert token in content, token


def test_instruction_carries_fast_path():
    content = INSTRUCTION.read_text(encoding="utf-8")
    for token in (
        "Fast path (0→3)",
        "ALL five conditions",
        "≤1 user-visible surface",
        "≤2 open questions",
        "no new external contract",
        "reversible",
        "appetite ≤1 wave",
        "one page",
        "MANDATORY",
    ):
        assert token in content, token


def test_instruction_carries_intake_card_mechanics():
    # whitespace-normalized: prose tokens must survive markdown reflow
    content = " ".join(INSTRUCTION.read_text(encoding="utf-8").split())
    for token in (
        "from the owner's words",
        "the owner fills no forms",
        "classification line",
        "needs-clarification",
        "Lean Canvas",
    ):
        assert token in content, token


def test_instruction_carries_gost_and_ears_discipline():
    content = " ".join(INSTRUCTION.read_text(encoding="utf-8").split())
    for token in (
        "GOST 34.602-2020",
        "10",
        "требования не предъявляются",
        "WHEN/WHILE/IF/WHERE",
        "ДОЛЖНА",
        "19.201-78",
        "lazy canonization",
    ):
        assert token in content, token


def test_instruction_carries_kill_path_re_entry_and_anti_pattern():
    content = INSTRUCTION.read_text(encoding="utf-8")
    for token in (
        "Kill-path",
        "Re-entry",
        "delta mode",
        "ТЗ ради ТЗ",
        "почему малое",
        "one page",
        "MANDATORY",
    ):
        assert token in content, token


def test_instruction_templates_are_neutral():
    """The Russian template fences (deliverable-facing artifacts) carry no
    executor roles or committees — authorship «команда проекта», addressee
    «руководитель»."""
    content = INSTRUCTION.read_text(encoding="utf-8")
    fences = re.findall(r"```text\n(.*?)```", content, re.DOTALL)
    assert len(fences) >= 4, "expected ≥4 template fences (intake, PR-FAQ, GOST checklist, EARS)"
    joined = "\n".join(fences)
    for token in TEMPLATE_NEUTRALITY_TOKENS:
        assert token not in joined, f"template blocks must not mention {token!r}"
    assert "командой проекта" in joined or "команда проекта" in joined
    assert "руководителя" in joined


def test_instruction_conflict_resolution_names_the_neighbors():
    content = INSTRUCTION.read_text(encoding="utf-8")
    for token in (
        "spec-wave-methodology.instructions.md",
        "owner-idea-pipeline.instructions.md",
        "architectural-committee.instructions.md",
        "report-forms.instructions.md",
    ):
        assert token in content, token


def test_instruction_deploys_as_project_init_md(tmp_path):
    """`.github/instructions/project-init-pipeline.instructions.md` →
    <target>/gcw/instructions/project-init-pipeline.md — real installer run."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "install_zcode_under_test_pi",
        REPO / "integrations" / "zcode" / "install_zcode.py",
    )
    izc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(izc)
    zhome = tmp_path / "zhome"
    zhome.mkdir()
    manifest = {"version": 1, "skills": [], "agents": [], "commands": [], "instructions": []}
    izc.install_instructions(zhome, manifest)
    deployed = zhome / "gcw" / "instructions" / "project-init-pipeline.md"
    assert deployed.is_file(), f"expected deploy target missing: {deployed}"
    assert "Project-Init Pipeline" in deployed.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 3 — tpl-spec assets (EARS form + GOST mapping appendix)
# ---------------------------------------------------------------------------


def test_tpl_spec_ears_form_present():
    content = TPL_SPEC.read_text(encoding="utf-8")
    for token in ("WHEN", "WHILE", "IF", "WHERE", "ДОЛЖНА"):
        assert token in content, token
    assert "Нефункциональные" in content, "non-functional fallback must be named"


def test_tpl_spec_gost_appendix_ten_sections():
    """The mapping appendix carries exactly the 10 mandatory GOST sections,
    numbered 1..10 with no gaps — the discipline keeps the section count
    closed; «требования не предъявляются» is the explicit escape."""
    content = TPL_SPEC.read_text(encoding="utf-8")
    anchor = content.find("маппинг разделов ГОСТ 34.602-2020")
    assert anchor >= 0, "GOST mapping appendix missing from tpl-spec"
    appendix = content[anchor:]
    rows = re.findall(r"^\| (\d+) \| ([^|]+) \|", appendix, re.MULTILINE)
    assert [int(n) for n, _ in rows] == list(range(1, 11)), f"expected sections 1..10, got {rows}"
    titles = " | ".join(t.strip() for _, t in rows)
    for name in GOST_APPENDIX_SECTIONS:
        assert name in titles, f"GOST section title missing from the appendix: {name}"
    assert "требования не предъявляются" in content


def test_tpl_spec_gost_appendix_neutral_and_lazy():
    content = TPL_SPEC.read_text(encoding="utf-8")
    assert "команда проекта" in content, "«Разработчик» must default to «команда проекта»"
    assert "руководитель" in content, "«Утвердил» must default to «руководитель»"
    assert "19.201-78" in content, "software-product mini-form must be named"
    assert "лениво" in content, "lazy canonization of the full GOST template must be stated"
    assert "не переносится" in content, "the appendix is template-service text"
    for token in ("Ответственный", "{{роль}}"):
        assert token not in content, token


# ---------------------------------------------------------------------------
# 4 — docs-style-guide plain-language checklist
# ---------------------------------------------------------------------------


def test_style_guide_plain_language_checklist_thirteen_rules():
    content = STYLE_GUIDE.read_text(encoding="utf-8")
    assert "## Plain-language checklist" in content
    section = content.split("## Plain-language checklist", 1)[1]
    section = section.split("## Language cleanliness", 1)[0]
    numbered = re.findall(r"^\d+\. \*\*", section, re.MULTILINE)
    assert len(numbered) == 13, f"expected exactly 13 rules, got {len(numbered)}"
    # universal core spot-checks
    for token in ("Active voice", "One instruction per sentence", "Diátaxis"):
        assert token in section, token
    # RU applications
    for token in ("канцелярит", "«полностью исключить»", "«Будет выполнен»"):
        assert token in section, token
    # EN application
    assert "articles are mandatory" in section


def test_style_guide_ste_provenance_license_and_enforcement():
    content = STYLE_GUIDE.read_text(encoding="utf-8")
    assert "ASD-STE100" in content
    assert "CC BY-NC-ND" in content
    assert "NOT reproduced" in content, "the STE dictionary must be declared non-copied"
    assert "report-forms" in content, "enforcement routes through the report-forms acceptance gate"
    assert "removal candidate" in content, "the zero-application kill rule must be stated"


# ---------------------------------------------------------------------------
# 5 — report-forms acceptance line
# ---------------------------------------------------------------------------


def test_report_forms_instruction_carries_plain_language_gate():
    content = REPORT_FORMS_INSTR.read_text(encoding="utf-8")
    assert "docs-style-guide" in content
    assert "plain-language" in content
    assert "13 правил" in content


# ---------------------------------------------------------------------------
# 6 — agent bindings + installer index
# ---------------------------------------------------------------------------


def test_agents_bind_the_pipeline():
    for rel in BINDING_AGENTS:
        body = (REPO / "plugins" / rel).read_text(encoding="utf-8")
        assert "`project-init-pipeline`" in body, f"{rel} must reference the pipeline instruction"


def test_canon_index_has_project_init_row():
    installer = INSTALLER.read_text(encoding="utf-8")
    assert '"project-init-pipeline":' in installer, "CANON_INDEX must carry the project-init row"

"""End-to-end bundle tests for the report-forms canonization wave (client project GCW-001).

Pattern of `test_design_bundle.py` / `test_ml_bundle.py`: no monkeypatching of
REPO_ROOT / PLUGINS_DIR — the plugin and the instruction install from the
actual repo tree into a temp target, so a missing skill asset, a dead agent
pointer, or a broken registry record surfaces against the real catalog.

The wave ships ONE concept under ONE name across three layers:
instruction `.github/instructions/report-forms.instructions.md` →
canon record CR-047 → skill `plugins/gcw-techwriter/skills/report-forms/`
(SKILL.md, skeleton.html, 6 templates, style-base.css, zoom-enhance.js,
render.sh, example). Plus the CANON_INDEX row in the installer and one
binding line in each of the 7 consolidator agent bodies.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest


REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "plugins" / "gcw-techwriter" / "skills" / "report-forms"
INSTRUCTION = REPO / ".github" / "instructions" / "report-forms.instructions.md"

TEMPLATES_EXPECTED = {
    "tpl-report-basic.md",
    "tpl-report-extended.md",
    "tpl-report-full.md",
    "tpl-spec.md",
    "tpl-techdoc.md",
    "tpl-postmortem.md",
    "tpl-charter.md",
}

BINDING_AGENTS = [
    "gcw-engineering/agents/tech-lead.agent.md",
    "gcw-agent-architect/agents/agent-architect.agent.md",
    "gcw-product/agents/product-architect.agent.md",
    "gcw-design/agents/design-lead.agent.md",
    "gcw-product/agents/analytics-lead.agent.md",
    "gcw-docs/agents/docs-writer.agent.md",
    "gcw-techwriter/agents/tech-writer.agent.md",
]

FORBIDDEN_DOC_TOKENS = [
    "GCW:",
    "gcw-",
    "Tech Lead",
    "tech-writer",
    "docs-writer",
    "архком",
    "Архитектурный комитет",
]


# ---------------------------------------------------------------------------
# 1 — the instruction file
# ---------------------------------------------------------------------------


def test_instruction_exists_with_frontmatter():
    content = INSTRUCTION.read_text(encoding="utf-8")
    assert content.startswith("---"), "instruction must start with frontmatter"
    assert re.search(r"^applyTo:\s*'\*\*'", content, re.MULTILINE), "applyTo required"
    assert re.search(r"^description:\s*\S", content, re.MULTILINE), "description required"


def test_instruction_neutrality():
    """The instruction text itself is neutral — no executor roles, committees,
    or GCW-internal names (the neutrality RULE section talks about the concept,
    which is fine; the forbidden tokens are concrete names)."""
    content = INSTRUCTION.read_text(encoding="utf-8")
    for token in FORBIDDEN_DOC_TOKENS:
        assert token not in content, f"instruction must not mention {token!r}"


def test_instruction_carries_station_and_honest_marking_rules():
    content = INSTRUCTION.read_text(encoding="utf-8")
    for token in (
        "Liberation",
        "ПРОЙДЕНО",
        "ПО КОДУ И ТЕСТАМ",
        "ОТЛОЖЕНО",
        "get_text_bounded",
        "render.sh",
        "WeasyPrint",
        "progress-reporting.instructions.md",
        "skeleton.html",
        ".docline",
    ):
        assert token in content, token


# ---------------------------------------------------------------------------
# 2 — the canon registry record
# ---------------------------------------------------------------------------


def _registry_records():
    """Parse canon/registry.md into {cr_id: record_body} (record body runs
    from its heading to the next heading or end of file)."""
    registry = (REPO / "canon" / "registry.md").read_text(encoding="utf-8")
    matches = list(re.finditer(r"^### (CR-\d{3})\s*$", registry, re.MULTILINE))
    records = {}
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(registry)
        records[m.group(1)] = registry[m.end():end]
    return records, registry


def _registry_headings() -> list[str]:
    """CR-NNN of every record heading, in document order (with duplicates)."""
    registry = (REPO / "canon" / "registry.md").read_text(encoding="utf-8")
    return re.findall(r"^### (CR-\d{3})\s*$", registry, re.M)


def test_registry_ids_not_reused():
    """Registry schema: «ID (CR-NNN, monotonic, never reused)». Part 1 — a
    number identifies exactly one record: no heading may repeat in the
    registry, no matter what body it carries. Gaps are NOT checked here by
    design: IDs are reserved against fresh origin/main, so a number missing
    on this ref may live on an unmerged lane (a legal reserve, canon/registry
    schema «Amendment» section) — a single-ref contiguity assert would be
    red in every fresh clone (gate c of the public mirror runs the suite in
    exactly such a clone)."""
    headings = _registry_headings()
    assert headings, "registry must define at least one record"
    duplicates = sorted({h for h in headings if headings.count(h) > 1})
    assert not duplicates, (
        f"registry reuses record IDs {duplicates}: a CR number identifies "
        "exactly one record — a change is a NEW record superseding the old, "
        "never a second record under a spent number"
    )


def test_registry_ids_monotonic():
    """Registry schema: «ID (CR-NNN, monotonic, never reused)». Part 2 — the
    highest spent ID never goes backwards along the first-parent line of
    this ref: a number, once merged, is never un-spent or re-scoped down.
    The document itself is append-ordered by merge time (CR-056 precedes
    CR-055 there), so document order is NOT the invariant. Works on a bare
    clone: the history of canon/registry.md travels with the ref."""
    import subprocess

    revs = subprocess.run(
        ["git", "-C", str(REPO), "rev-list", "--reverse", "--first-parent",
         "HEAD", "--", "canon/registry.md"],
        capture_output=True, text=True, check=True).stdout.split()
    assert revs, "canon/registry.md has no history under HEAD"
    top = 0
    for rev in revs:
        proc = subprocess.run(
            ["git", "-C", str(REPO), "show", f"{rev}:canon/registry.md"],
            capture_output=True, text=True, timeout=30)
        if proc.returncode != 0:
            continue  # the path is absent in this tree (a deletion commit)
        numbers = [int(i[3:]) for i in re.findall(r"^### (CR-\d{3})\s*$",
                                                  proc.stdout, re.M)]
        if not numbers:
            continue
        spent = max(numbers)
        assert spent >= top, (
            f"registry at {rev[:12]} carries CR-{spent:03d} as its highest ID, "
            f"but CR-{top:03d} was already spent earlier on this first-parent "
            "line — an ID was un-spent or re-scoped, which the schema forbids"
        )
        top = spent


def _registry_ids_across_refs():
    """Union of canon record IDs over HEAD and every local branch registry.

    A canonization lane spends its IDs on an UNMERGED branch while main
    moves past them (2026-12-04: the masking wave spent CR-055 while the
    cascade lane holds CR-052..054 unmerged). The contiguity invariant is
    therefore about the UNION across sibling refs: IDs may be scattered
    across branches, but nowhere may a number be skipped that no sibling
    registry spends either. On a fresh single-branch checkout the union
    degenerates to that branch's registry."""
    import subprocess

    ids = set(_registry_records()[0])
    refs = subprocess.run(
        ["git", "-C", str(REPO), "for-each-ref",
         "--format=%(refname:short)", "refs/heads/"],
        capture_output=True, text=True, check=True).stdout.split()
    for ref in refs:
        proc = subprocess.run(
            ["git", "-C", str(REPO), "show", f"{ref}:canon/registry.md"],
            capture_output=True, text=True, timeout=30)
        if proc.returncode != 0:
            continue
        ids.update(re.findall(r"^### (CR-\d{3})\s*$", proc.stdout, re.M))
    return ids


# Documented numbering gaps — released or reservation holes, legal per
# ADR-0040 §A.6 (docs/en/adr/0040-pln-org-v2.md): 61 is a released hole;
# 86 is a reservation hole for the in-flight release-packages line; 85 is
# a reservation hole for the orchestrating-specialist line — CR-085 is
# defined only in the unmerged sibling ref
# feat/orchestrating-specialist-canon (@f98bb4f5), so a single-branch
# tree (a mirror clone, the release-gate condition) sees the hole and
# only a documented gap covers it. Each wave removes its entry when its
# record lands — the anti-rot guard below forces that; 87 landed with
# v0.57.0 (CR-087) and is defined on HEAD, so it is NOT listed. This list
# moves into the mechanical reservation registry when it lands (backlog).
DOCUMENTED_GAPS = frozenset({61, 85, 86})


def test_registry_ids_contiguous():
    """Generic registry invariant (i): across HEAD and every local branch
    registry, IDs cover CR-001..max with no gaps — except numbers in
    DOCUMENTED_GAPS (released or reservation holes — released unclaimed
    by a merged wave or reserved for an unlanded lane, ratified in
    ADR-0040 §A.6); undocumented gaps still fail. Replaces
    the per-wave snapshot asserts (pos46<pos47<pos48, «next ID not
    spent») — every canonization wave spends its ID legitimately, and a
    positional pin would keep churning wave after wave. IDs spent on an
    unmerged sibling lane (the cascade wave holds CR-052..054 while main
    carries CR-055) satisfy the invariant through the union; a number
    skipped NOWHERE is a real gap and fails unless it is a documented
    gap. A documented gap that IS spent on an unmerged sibling (CR-085)
    is legal in both tree shapes — the union sees it spent, a
    single-branch mirror clone sees the documented hole — so the check
    is on the missing side (missing ⊆ DOCUMENTED_GAPS), not on exact
    list equality, which could not serve both trees at once."""
    ids = _registry_ids_across_refs()
    assert ids, "registry must define at least one record"
    numbers = sorted(int(i[3:]) for i in ids)
    missing = set(range(1, numbers[-1] + 1)) - set(numbers)
    assert missing <= DOCUMENTED_GAPS, (
        f"registry IDs must cover CR-001..CR-{numbers[-1]:03d} across "
        f"local refs with no gaps outside DOCUMENTED_GAPS "
        f"{sorted(DOCUMENTED_GAPS)}, undocumented gaps {sorted(missing)}, "
        f"got {sorted(ids)}"
    )


def test_documented_gaps_are_not_defined():
    """Anti-rot guard for DOCUMENTED_GAPS: a documented gap must stay a
    released or reservation hole — no record definition (### CR-NNN) on
    HEAD. The list
    may never hide live content; when a wave reclaims the number, remove
    the entry here first (re-ratifying ADR-0040 §A.6)."""
    records, _ = _registry_records()
    defined = {int(i[3:]) for i in records}
    occupied = DOCUMENTED_GAPS & defined
    assert not occupied, (
        f"documented gaps {sorted(occupied)} have record definitions on "
        "HEAD — remove them from DOCUMENTED_GAPS (and update ADR-0040 "
        "§A.6) before the contiguity invariant can pass"
    )


def test_registry_record_shape():
    """Generic registry invariant (ii): every record carries the mandatory
    fields; Class exists exactly on always-on records (registry schema: Class
    is mandatory on every always-on record, forbidden elsewhere)."""
    records, _ = _registry_records()
    mandatory = ("Rule", "Scope", "Trigger", "Source", "Status", "Always-on", "Distillation")
    for cr_id, body in records.items():
        for field in mandatory:
            assert re.search(rf"^- \*\*{field}:\*\*", body, re.MULTILINE), (
                f"{cr_id}: mandatory field {field} missing"
            )
        has_class = re.search(r"^- \*\*Class:\*\*", body, re.MULTILINE) is not None
        always_on = re.search(r"^- \*\*Always-on:\*\*\s*true$", body, re.MULTILINE) is not None
        assert has_class == always_on, (
            f"{cr_id}: Class must exist exactly on always-on records "
            "(mandatory there, forbidden elsewhere)"
        )


def test_registry_no_dangling_cr_refs():
    """Generic registry invariant (iii): every CR-0NN mentioned in canon
    sources is defined in the registry. Canon sources = the non-generated
    surfaces (instructions, agent bodies, skill bodies) plus the registry
    itself; generated views (docs/, AGENTS.md) inherit from these and are
    guarded by the docs-drift checks."""
    records, registry = _registry_records()
    paths = sorted((REPO / ".github" / "instructions").glob("*.instructions.md"))
    paths += sorted((REPO / "plugins").glob("*/agents/*.agent.md"))
    paths += sorted((REPO / "plugins").glob("*/skills/*/SKILL.md"))
    corpus = registry + "".join(p.read_text(encoding="utf-8") for p in paths)
    referenced = set(re.findall(r"CR-\d{3}", corpus))
    dangling = referenced - set(records)
    assert not dangling, f"CR references not defined in the registry: {sorted(dangling)}"


def test_canon_manifest_sha_matches_registry():
    import hashlib
    import json

    man = json.loads((REPO / "canon" / "manifest.json").read_text(encoding="utf-8"))
    actual = hashlib.sha256((REPO / "canon" / "registry.md").read_bytes()).hexdigest()
    assert man["sha256"] == actual, "canon/manifest.json is stale after the registry edit"


# ---------------------------------------------------------------------------
# 3 — installer wiring
# ---------------------------------------------------------------------------


def test_canon_index_has_report_forms_row():
    installer = (REPO / "integrations" / "zcode" / "install_zcode.py").read_text(
        encoding="utf-8"
    )
    assert '"report-forms":' in installer, "CANON_INDEX must carry a report-forms row"


def test_instruction_deploys_as_report_forms_md(tmp_path):
    """`.github/instructions/report-forms.instructions.md` → <target>/gcw/instructions/report-forms.md.

    Runs the REAL zcode installer function (imported from the worktree, so its
    REPO_ROOT/INSTRUCTIONS_SRC point at this tree)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "install_zcode_under_test",
        REPO / "integrations" / "zcode" / "install_zcode.py",
    )
    izc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(izc)
    zhome = tmp_path / "zhome"
    zhome.mkdir()
    manifest = {"version": 1, "skills": [], "agents": [], "commands": [], "instructions": []}
    izc.install_instructions(zhome, manifest)
    deployed = zhome / "gcw" / "instructions" / "report-forms.md"
    assert deployed.is_file(), f"expected deploy target missing: {deployed}"
    assert "report-forms" in deployed.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 4 — the skill: manifest, frontmatter, assets
# ---------------------------------------------------------------------------


def test_techwriter_manifest_references_resolve():
    pdir = REPO / "plugins" / "gcw-techwriter"
    data = __import__("json").loads((pdir / "plugin.json").read_text(encoding="utf-8"))
    assert "report-forms" in data["skills"]
    for skill in data["skills"]:
        assert (pdir / "skills" / skill / "SKILL.md").is_file(), skill
    for agent in data["agents"]:
        assert (pdir / "agents" / f"{agent}.agent.md").is_file(), agent


def test_skill_frontmatter_contract():
    content = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert content.startswith("---")
    assert re.search(r"^name:\s*report-forms\s*$", content, re.MULTILINE)
    desc = re.search(r"^description:\s*(.+)$", content, re.MULTILINE)
    assert desc, "description required"
    assert desc.group(1).startswith("(GCW)")
    assert len(desc.group(1)) <= 1024
    assert "user-invocable: false" in content
    # the skill body is neutral under its own rules
    for token in FORBIDDEN_DOC_TOKENS:
        assert token not in content, f"SKILL.md must not mention {token!r}"


def test_skill_assets_complete():
    templates = {p.name for p in (SKILL / "templates").glob("tpl-*.md")}
    assert templates == TEMPLATES_EXPECTED, templates
    for name in (
        "SKILL.md",
        "skeleton.html",
        "templates/style-base.css",
        "templates/zoom-enhance.js",
        "templates/render.sh",
        "example/report-example.html",
        "example/report-example.pdf",
    ):
        assert (SKILL / name).is_file(), name
    render = SKILL / "templates" / "render.sh"
    assert render.stat().st_mode & 0o111, "render.sh must stay executable"


def test_skill_installs_with_assets(module, tmp_path):
    """copytree semantics: the whole skill dir (templates + example) lands in the target."""
    target = tmp_path / "skills"
    target.mkdir()
    module.copy_skill("report-forms", target, overwrite=True)
    installed = target / "report-forms"
    assert (installed / "SKILL.md").is_file()
    assert (installed / "templates" / "render.sh").is_file()
    assert (installed / "example" / "report-example.html").is_file()
    assert len(list(installed.glob("templates/tpl-*.md"))) == 7


# ---------------------------------------------------------------------------
# 5 — template content rules
# ---------------------------------------------------------------------------


def test_templates_frontmatter_and_usage_note():
    for name in TEMPLATES_EXPECTED:
        content = (SKILL / "templates" / name).read_text(encoding="utf-8")
        assert content.startswith("---"), name
        for field in ("name:", "use_when:", "formats:", "length:", "audience:", "source_template:"):
            assert re.search(rf"^{field}", content, re.MULTILINE), f"{name}: {field}"
        # P1-5: usage note right after the service header
        assert "Как пользоваться шаблоном" in content, name
        assert "не переносится" in content, name
        # skill-internal paths only (the client package path must not leak)
        assert "gcw-report-forms" not in content, name


def test_templates_neutrality():
    """P0-2/P0-3/P2: no responsible-person column, no role placeholder, no lane slang."""
    for name in TEMPLATES_EXPECTED:
        content = (SKILL / "templates" / name).read_text(encoding="utf-8")
        for token in ("Ответственный", "{{роль}}", "лини", "док-ПР", "{{ПР", "/ПР}", "автора}"):
            assert token not in content, f"{name}: {token!r}"
    full = (SKILL / "templates" / "tpl-report-full.md").read_text(encoding="utf-8")
    # P1-1: the эталон order — problems → consolidated verdict → owner decisions
    i_problems = full.find("Учёт проблем и рекомендации")
    i_verdict = full.find("Консолидированный вывод о готовности")
    i_decisions = full.find("Решения, ожидающие руководителя")
    assert 0 < i_problems < i_verdict < i_decisions, "full-report section order must match the эталон"


# ---------------------------------------------------------------------------
# 6 — station rules baked into the assets
# ---------------------------------------------------------------------------


def test_style_base_liberation_only_and_docline_carrier():
    css = (SKILL / "templates" / "style-base.css").read_text(encoding="utf-8")
    for line in css.splitlines():
        if "font-family" in line:
            assert "DejaVu" not in line, f"font-family line must not name DejaVu: {line}"
    assert "Liberation" in css
    # P1-1: the cover no longer feeds the docline string; a dedicated carrier exists
    assert ".docline" in css
    assert "string-set: docline content()" in css
    cover_rule = re.search(r"^\.cover \{[^}]*\}", css, re.MULTILINE).group(0)
    assert "string-set" not in cover_rule, ".cover must not carry string-set (P1-1)"


def test_render_sh_contract():
    script = (SKILL / "templates" / "render.sh").read_text(encoding="utf-8")
    for token in (
        "RENDER_WEASY_PY",
        "RENDER_CHECK_PY",
        "mkdir -p",
        "ПРОВАЛ",
        "pypdfium2",
        "get_text_bounded",
        "exit 2",
        "*.md",
    ):
        assert token in script, token


# ---------------------------------------------------------------------------
# 7 — agent binding lines
# ---------------------------------------------------------------------------


def test_consolidator_agents_bind_the_skill():
    for rel in BINDING_AGENTS:
        body = (REPO / "plugins" / rel).read_text(encoding="utf-8")
        assert "`report-forms`" in body, f"{rel} must reference the report-forms skill"


# ---------------------------------------------------------------------------
# 8 — the example is the frozen эталон with the slang fixes only
# ---------------------------------------------------------------------------


def test_example_slang_fixed_and_sources_clean():
    example = (SKILL / "example" / "report-example.html").read_text(encoding="utf-8")
    for token in ("док-ПР", "живьём", "компоненты подняты"):
        assert token not in example, token
    assert "запрос на слияние №33" in example


# ---------------------------------------------------------------------------
# 9 — polish after first-executor feedback (2026-11-04): docline inside the
#     cover (no empty first page), .scheme width budget, page-budget notes
# ---------------------------------------------------------------------------


def test_skeleton_docline_carrier_inside_cover():
    """The .docline carrier element is the first line INSIDE .cover.

    A carrier in the flow before the named cover page occupies an unnamed
    first page, and the WeasyPrint named-page boundary then pushes the
    cover to the next sheet — leaving an empty page 1."""
    html = (SKILL / "skeleton.html").read_text(encoding="utf-8")
    i_cover = html.find('<div class="cover">')
    i_docline = html.find('class="docline"')
    i_brand = html.find('<div class="brand">')
    assert 0 < i_cover < i_docline < i_brand, (
        '.docline must sit between <div class="cover"> and .brand '
        "(first line of the title block)"
    )
    assert html.count('class="docline"') == 1, "exactly one carrier element"


def test_skill_docline_placement_and_scheme_width_notes():
    """SKILL.md «Сборка документа» explains the named-page boundary (why the
    carrier lives inside .cover) and the .scheme row width budget (node and
    arrow widths sum to ≤100%; verified working pattern — nodes ≤20% for
    three nodes)."""
    content = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    for token in (
        "первой строкой внутри `.cover`",
        "именованная страница (`page: cover`)",
        "остаётся пустая страница",
        "умещаться в 100%",
        "style=\"width:20%\"",
        "example/report-example.html",
    ):
        assert token in content, token


def test_templates_page_budget_note():
    """Both report templates carry the page-budget line next to «Формат
    вывода»: every h1.sec section starts a new page, so sections are grouped
    into H1+H2 to hold the target length (extended added per feedback;
    basic added deliberately — its 1–2 page target is the size class most
    violated by section-per-page)."""
    for name in ("tpl-report-extended.md", "tpl-report-basic.md"):
        content = (SKILL / "templates" / name).read_text(encoding="utf-8")
        assert "начинает новую страницу" in content, name
        assert "группируйте разделы в H1+H2" in content, name

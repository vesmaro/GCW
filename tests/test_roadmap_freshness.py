"""Tests for scripts/roadmap_freshness.py (PLN wave gate, [ORG-v2]/S1).

Coverage per the default standards: happy path (green registry, planned
and live roadmaps), one failure mode per check (schema fields, enum,
killed_on, presence, updated bound, sections, duplicate plan IDs,
invalid IDs, slug-prefix basis, registry pointer, board tag), and the
boundary legs (usage error exit 2, planned+present WARN, board SKIP).
Fixtures build throwaway repo trees in tmp_path — no repo files are
touched (CR-016: tests are sequential and hermetic).
"""
from __future__ import annotations

import textwrap
from datetime import date

import pytest

import roadmap_freshness as rf

TODAY = date.today().strftime("%Y-%m-%d")
OLD = "2026-01-01"

REGISTRY = """\
schema: gcw.projects/1
projects:
  demo-project:
    title: Demo project
    repo: GCW
    roadmap: docs/roadmap-demo-project.md
    roadmap_status: planned
    plan_prefix: DEMO
    plan_owner: tl+tm
    status: active
"""

LIVE_REGISTRY = REGISTRY.replace(
    "roadmap_status: planned", "roadmap_status: live")

ROADMAP = """\
# Роадмап [DEMO] — Demo project
owner: tl+tm; ратифицирован: 2026-12-10
обновлён: {updated}
борда: yaml fallback; реестр: docs/projects.yaml#demo-project

## 1. Цель и метрика успеха
Цель: проверить гейт. Метрика: прогон зелёный.

## 2. Вехи (с датами)
- M1 первая веха — {updated}

## 3. План
| ID | Название | Статус |
|---|---|---|
| [DEMO]/S1 | срез один | ⬚ |
| [DEMO]/S2 | срез два | ⬚ |

## 4. Ветки риска
- условие → фолбэк → ТЛ

## 5. Не делаем (этот горизонт)
- не делаем Y

## 6. Журнал дельт (append-only)
- {updated} создан (ТМ)
"""


def _make_repo(tmp_path, registry: str | None = None,
               roadmap: str | None = None):
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "projects.yaml").write_text(
        registry if registry is not None else REGISTRY,
        encoding="utf-8")
    if roadmap is not None:
        (root / "docs" / "roadmap-demo-project.md").write_text(
            roadmap, encoding="utf-8")
    return root


def _run(root, *extra: str):
    return rf.main(["--root", str(root), *extra])


def _run_capture(tmp_path, *extra: str, registry=None, roadmap=None,
                 board_dir=None):
    root = _make_repo(tmp_path, registry, roadmap)
    argv = ["--root", str(root)]
    if board_dir is not None:
        argv += ["--board-dir", str(board_dir)]
    argv += list(extra)
    report = rf.Report()
    originals = rf.Report.dump

    def silent_dump(self):
        report.rows.extend(self.rows)

    rf.Report.dump = silent_dump
    try:
        code = rf.main(argv)
    finally:
        rf.Report.dump = originals
    checks = {(v, c) for v, c, _ in report.rows}
    return code, checks, report


# ---------- happy path ----------

def test_planned_missing_roadmap_is_green(tmp_path):
    code, checks, report = _run_capture(tmp_path)
    assert code == rf.EXIT_OK
    assert (rf.SKIP, "roadmap:demo-project:presence") in checks
    assert report.fail_count == 0


def test_full_live_roadmap_is_green(tmp_path):
    code, checks, report = _run_capture(
        tmp_path, registry=LIVE_REGISTRY,
        roadmap=ROADMAP.format(updated=TODAY))
    assert code == rf.EXIT_OK
    assert report.fail_count == 0
    assert (rf.PASS, "roadmap:demo-project:plan-id-valid") in checks
    assert (rf.PASS, "roadmap:demo-project:registry-pointer") in checks


def test_since_bound_respected(tmp_path):
    code, _, report = _run_capture(
        tmp_path, "--since", TODAY,
        registry=LIVE_REGISTRY,
        roadmap=ROADMAP.format(updated=TODAY))
    assert code == rf.EXIT_OK
    assert report.fail_count == 0


# ---------- failure modes ----------

def test_missing_required_field_fails(tmp_path):
    registry = REGISTRY.replace("    plan_owner: tl+tm\n", "")
    code, checks, report = _run_capture(tmp_path, registry=registry)
    assert code == rf.EXIT_FAIL
    assert (rf.FAIL, "registry:demo-project:plan_owner") in checks


def test_unknown_status_enum_fails(tmp_path):
    registry = REGISTRY.replace("status: active", "status: draft")
    code, checks, _ = _run_capture(tmp_path, registry=registry)
    assert code == rf.EXIT_FAIL
    assert (rf.FAIL, "registry:demo-project:status") in checks


def test_killed_without_date_fails(tmp_path):
    registry = REGISTRY.replace("status: active", "status: killed")
    code, checks, _ = _run_capture(tmp_path, registry=registry)
    assert code == rf.EXIT_FAIL
    assert (rf.FAIL, "registry:demo-project:killed_on") in checks


def test_duplicate_slug_is_refused_by_parser(tmp_path):
    registry = REGISTRY + REGISTRY  # same slug key twice
    code, checks, _ = _run_capture(tmp_path, registry=registry)
    assert code == rf.EXIT_FAIL
    assert any(v == rf.FAIL and c == "registry:parse" for v, c in checks)


def test_bad_schema_tag_fails(tmp_path):
    registry = REGISTRY.replace("schema: gcw.projects/1", "schema: nope/9")
    code, checks, _ = _run_capture(tmp_path, registry=registry)
    assert code == rf.EXIT_FAIL
    assert (rf.FAIL, "registry:schema") in checks


def test_missing_registry_file_fails(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    code = _run(root)
    assert code == rf.EXIT_FAIL


def test_live_roadmap_missing_fails(tmp_path):
    code, checks, _ = _run_capture(
        tmp_path, registry=LIVE_REGISTRY)
    assert code == rf.EXIT_FAIL
    assert (rf.FAIL, "roadmap:demo-project:presence") in checks


def test_stale_updated_date_fails_with_since(tmp_path):
    code, checks, _ = _run_capture(
        tmp_path, "--since", TODAY,
        registry=LIVE_REGISTRY,
        roadmap=ROADMAP.format(updated=OLD))
    assert code == rf.EXIT_FAIL
    assert any(v == rf.FAIL and c == "roadmap:demo-project:updated"
               for v, c in checks)


def test_missing_updated_header_fails(tmp_path):
    roadmap = textwrap.dedent(ROADMAP.format(updated=TODAY))
    roadmap = "\n".join(line for line in roadmap.splitlines()
                        if not line.startswith("обновлён:"))
    code, checks, _ = _run_capture(
        tmp_path, registry=LIVE_REGISTRY,
        roadmap=roadmap)
    assert code == rf.EXIT_FAIL
    assert any(v == rf.FAIL and c == "roadmap:demo-project:updated"
               for v, c in checks)


def test_missing_section_fails(tmp_path):
    roadmap = "\n".join(
        line for line in ROADMAP.format(updated=TODAY).splitlines()
        if "Не делаем" not in line)
    code, checks, report = _run_capture(tmp_path, registry=LIVE_REGISTRY,
                                        roadmap=roadmap)
    assert code == rf.EXIT_FAIL
    assert any(v == rf.FAIL and c == "roadmap:demo-project:section"
               and "Не делаем" in d for v, c, d in report.rows)


def test_duplicate_plan_id_fails(tmp_path):
    roadmap = ROADMAP.format(updated=TODAY).replace(
        "| [DEMO]/S2 | срез два | ⬚ |", "| [DEMO]/S1 | дубль | ⬚ |")
    code, checks, _ = _run_capture(
        tmp_path, registry=LIVE_REGISTRY,
        roadmap=roadmap)
    assert code == rf.EXIT_FAIL
    assert any(v == rf.FAIL and c == "roadmap:demo-project:plan-id-unique"
               for v, c in checks)


def test_invalid_plan_numbering_fails(tmp_path):
    roadmap = ROADMAP.format(updated=TODAY).replace(
        "| [DEMO]/S2 | срез два | ⬚ |", "| [DEMO]/S0 | ноль | ⬚ |")
    code, checks, _ = _run_capture(
        tmp_path, registry=LIVE_REGISTRY,
        roadmap=roadmap)
    assert code == rf.EXIT_FAIL
    assert any(v == rf.FAIL and c == "roadmap:demo-project:plan-id-valid"
               for v, c in checks)


def test_foreign_plan_prefix_fails(tmp_path):
    roadmap = ROADMAP.format(updated=TODAY).replace(
        "| [DEMO]/S2 | срез два | ⬚ |", "| [ZZZ]/S2 | чужой | ⬚ |")
    code, checks, _ = _run_capture(
        tmp_path, registry=LIVE_REGISTRY,
        roadmap=roadmap)
    assert code == rf.EXIT_FAIL
    assert any(v == rf.FAIL and c == "roadmap:demo-project:plan-id-valid"
               for v, c in checks)


def test_wrong_registry_pointer_fails(tmp_path):
    roadmap = ROADMAP.format(updated=TODAY).replace(
        "docs/projects.yaml#demo-project", "docs/projects.yaml#other")
    code, checks, _ = _run_capture(
        tmp_path, registry=LIVE_REGISTRY,
        roadmap=roadmap)
    assert code == rf.EXIT_FAIL
    assert (rf.FAIL, "roadmap:demo-project:registry-pointer") in checks


# ---------- boundary legs ----------

def test_planned_but_present_roadmap_warns_not_fails(tmp_path):
    code, checks, report = _run_capture(tmp_path, roadmap=ROADMAP.format(updated=TODAY))
    assert code == rf.EXIT_OK
    assert (rf.WARN, "roadmap:demo-project:presence") in checks
    assert report.fail_count == 0


def test_killed_project_skips_roadmap_checks(tmp_path):
    registry = LIVE_REGISTRY.replace(
        "status: active", "status: killed\n    killed_on: 2026-12-01")
    code, checks, _ = _run_capture(tmp_path, registry=registry)
    assert code == rf.EXIT_OK
    assert (rf.SKIP, "roadmap:demo-project:presence") in checks


def test_board_tag_pass_and_fail(tmp_path):
    board = tmp_path / "board"
    (board / "demo-project").mkdir(parents=True)
    (board / "demo-project" / "tasks.yaml").write_text(
        "tasks: []\nproject: demo-project\n", encoding="utf-8")
    code, checks, _ = _run_capture(
        tmp_path, "--board-dir", str(board),
        registry=LIVE_REGISTRY,
        roadmap=ROADMAP.format(updated=TODAY))
    assert (rf.PASS, "board:demo-project:tag") in checks
    assert code == rf.EXIT_OK

    (board / "demo-project" / "tasks.yaml").write_text(
        "tasks: []\nproject: other-project\n", encoding="utf-8")
    code, checks, _ = _run_capture(
        tmp_path, "--board-dir", str(board),
        registry=LIVE_REGISTRY,
        roadmap=ROADMAP.format(updated=TODAY))
    assert code == rf.EXIT_FAIL
    assert (rf.FAIL, "board:demo-project:tag") in checks


def test_board_dir_absent_is_skip(tmp_path):
    code, checks, _ = _run_capture(
        tmp_path, "--board-dir", str(tmp_path / "nope"),
        registry=LIVE_REGISTRY,
        roadmap=ROADMAP.format(updated=TODAY))
    assert code == rf.EXIT_OK
    assert (rf.SKIP, "board:demo-project:tag") in checks


def test_usage_error_exits_two(tmp_path):
    with pytest.raises(SystemExit):
        rf.main(["--root", str(tmp_path), "--since", "not-a-date"])


# ---------- real repo smoke ----------

def test_real_registry_of_this_repo_is_green():
    """The repo's own docs/projects.yaml (planned roadmaps) must be green."""
    code = rf.main([])
    assert code == rf.EXIT_OK


def test_with_phase_format_accepted(tmp_path):
    """ECC-style IDs (explicit F segment) parse as valid plan rows."""
    roadmap = ROADMAP.format(updated=TODAY).replace(
        "| [DEMO]/S2 | срез два | ⬚ |", "| [DEMO]/F2/S3 | фазовый | ⬚ |")
    code, checks, report = _run_capture(tmp_path, registry=LIVE_REGISTRY,
                                        roadmap=roadmap)
    assert code == rf.EXIT_OK
    assert report.fail_count == 0


def test_slug_tokens_overlap_rule():
    assert slug_ok("ECC", "ecc-assimilation")
    assert slug_ok("ORG-v2", "org-structure-v2")
    assert not slug_ok("ZZZ", "org-structure-v2")


def test_lowercase_suffix_prefix_accepted(tmp_path):
    """[ORG-v2]-style prefixes (uppercase-led with a lowercase suffix
    segment) parse as valid plan rows — matches the ratified registry
    (plan_prefix: ORG-v2, slug org-structure-v2). Found live 2026-12-11:
    the pre-materialization regex read zero ORG plan IDs."""
    registry = REGISTRY.replace("demo-project", "org-structure-v2").replace(
        "plan_prefix: DEMO", "plan_prefix: ORG-v2")
    roadmap = ROADMAP.replace("demo-project", "org-structure-v2").replace(
        "DEMO", "ORG-v2").format(updated=TODAY)
    root = _make_repo(tmp_path, registry=registry)
    (root / "docs" / "roadmap-org-structure-v2.md").write_text(
        roadmap, encoding="utf-8")
    report = rf.Report()
    originals = rf.Report.dump

    def silent_dump(self):
        report.rows.extend(self.rows)

    rf.Report.dump = silent_dump
    try:
        code = rf.main(["--root", str(root)])
    finally:
        rf.Report.dump = originals
    checks = {(v, c) for v, c, _ in report.rows}
    assert code == rf.EXIT_OK
    assert report.fail_count == 0
    assert (rf.PASS, "roadmap:org-structure-v2:plan-id-valid") in checks


def slug_ok(prefix: str, slug: str) -> bool:
    return rf.slug_tokens(prefix) <= rf.slug_tokens(slug)

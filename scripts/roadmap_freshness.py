#!/usr/bin/env python3
"""Roadmap/projects freshness gate — PLN procedure enforcement (ADR 0040).

Wave-gate instrument carved out by the architectural committee 2026-12-10
(contract `2026-12-10-pln-org-v2` §3.1(в)): ~250 lines of stdlib plus the
repo's yamlmini subset parser (precedent: scripts/config_shield). Wired
into `make verify` as a SEPARATE step in shadow (non-blocking) mode at
[ORG-v2]/S1 — one shadow run validates the tool before it goes hard
(precendent: the ORG-S2 catalog-gate); `make roadmap-freshness` runs it
strictly at any time.

Checks (fail-closed on parse errors — a parser hole must never become a
silent green):

  1. docs/projects.yaml parses under the yamlmini subset; schema tag is
     gcw.projects/1; every project carries the required fields
     (roadmap, plan_owner, status); status is in the enum; killed
     projects carry a killed_on date; slugs match the slug grammar
     (dup slugs are structurally impossible: the registry is keyed by
     slug and yamlmini refuses duplicate mapping keys);
  2. every active project has its roadmap at the canonical path
     docs/roadmap-<slug>.md; roadmap_status: planned + missing file is
     a SKIP (the draft stays in drafts/ until the publication wave);
     planned + present file is a WARN (flip the status to live);
     live/absent-status + missing file is a FAIL;
  3. the roadmap header carries "обновлён: <ISO date>"; with --since
     given by the TL at the wave gate, that date must be >= the bound;
  4. the roadmap carries the required sections (цель/метрика, вехи,
     план, ветки риска, не-делаем, журнал дельт);
  5. plan IDs in table rows are syntactically valid
     ([PREFIX]/[E<n>/][/F<n>/]S<n>[.T<n>] — the phase segment is
     optional: the ORG program numbers slices directly under a single
     stage, ECC numbers them under phases) and unique — a duplicate
     primary ID across rows is a FAIL (dangling-reference class,
     precedent issue #50);
  6. slug similarity registry <-> roadmap <-> board: the plan-ID prefix
     tokens must be covered by the registry slug tokens; the roadmap
     header must point back at docs/projects.yaml#<slug>; the fallback
     board (~/.gcw/tasks/<slug>/, yaml) must carry the project tag when
     a board dir exists. The vesma board:queue store is probed OUTSIDE
     this script (P-probe) — absence of the fallback board is a SKIP,
     never a FAIL.

Verdict lines: PASS / WARN / SKIP / FAIL with a short detail. Exit codes
(gcw_ci_gates glue style): 0 = no FAIL; 1 = at least one FAIL; 2 = usage
error. Reads no secrets, prints no secrets; writes only stdout.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO / "scripts"))

from config_shield.yamlmini import ParseError, parse  # noqa: E402

PASS, FAIL, WARN, SKIP = "PASS", "FAIL", "WARN", "SKIP"
EXIT_OK, EXIT_FAIL, EXIT_USAGE = 0, 1, 2

SCHEMA_TAG = "gcw.projects/1"
REQUIRED_FIELDS = ("roadmap", "plan_owner", "status")
STATUS_ENUM = ("active", "paused", "killed")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
PLAN_ID_RE = re.compile(
    r"\[?([A-Z][A-Z0-9]*(?:-[A-Za-z0-9]+)*)\]?"   # project prefix (suffix
                                                   # segments allow lowercase:
                                                   # the ratified ORG-v2)
    r"(?:/E(\d+))?"                                # optional epic segment
    r"(?:/F(\d+))?"                                # optional phase segment
    r"/S(\d+)"                                     # slice (mandatory)
    r"(\.T(\d+))?"                                 # optional plan task
)
HEADER_SPAN = 40  # header lines scanned for the "обновлён:" / "реестр:" keys
UPDATED_RE = re.compile(r"обновл[ёе]н\*{0,2}:\*{0,2}\s*(\d{4}-\d{2}-\d{2})")
REGISTRY_POINTER_RE = re.compile(r"реестр\*{0,2}:\*{0,2}\s*(\S+)")
# Required sections per the roadmap template (PLN spec §2.2). The TM-authored
# roadmaps ratify two heading equivalents ("Роадмап программы: ... и срезы"
# for the plan, "Границы и риски" for the risk branches) — accepted as the
# same semantic section; everything else is strict.
SECTION_VARIANTS = {
    "Цель и метрика": ("Цель и метрика",),
    "Вехи": ("Вехи",),
    "План": ("План", "Роадмап программы"),
    "Ветки риска": ("Ветки риска", "Границы и риски"),
    "Не делаем": ("Не делаем",),
    "Журнал дельт": ("Журнал дельт",),
}
PLAN_SECTION_RE = re.compile(r"^#+\s.*(План|Роадмап программы)")


class Report:
    """Verdict collector — gcw_ci_gates row style."""

    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str]] = []

    def add(self, verdict: str, check: str, detail: str = "") -> None:
        self.rows.append((verdict, check, detail))

    @property
    def fail_count(self) -> int:
        return sum(1 for v, _, _ in self.rows if v == FAIL)

    def dump(self) -> None:
        for verdict, check, detail in self.rows:
            line = f"{verdict:<5} {check}"
            if detail:
                line += f" — {detail}"
            print(line)
        counts = {v: sum(1 for r, _, _ in self.rows if r == v)
                  for v in (PASS, WARN, SKIP, FAIL)}
        verdict = "OK" if self.fail_count == 0 else "FAIL"
        print(f"FRESHNESS {verdict} "
              f"(pass={counts[PASS]} warn={counts[WARN]} "
              f"skip={counts[SKIP]} fail={counts[FAIL]})")


def slug_tokens(text: str) -> frozenset[str]:
    """Lowercase alphanumeric tokens of a slug/prefix (cyrillic-safe)."""
    return frozenset(t for t in re.split(r"[^a-zа-я0-9]+", text.lower()) if t)


def load_registry(path: Path, report: Report) -> dict[str, dict]:
    """Check 1: parse + schema + required fields + enum + slug grammar."""
    if not path.is_file():
        report.add(FAIL, "registry:parse", f"{path} missing — the project "
                                          "registry is the PLN anchor")
        return {}
    try:
        doc = parse(path.read_text(encoding="utf-8"), source=str(path))
    except ParseError as exc:
        report.add(FAIL, "registry:parse",
                   f"yamlmini subset violation ({exc}) — fail-closed")
        return {}
    if not isinstance(doc, dict) or not isinstance(doc.get("projects"), dict):
        report.add(FAIL, "registry:parse",
                   "expected a top-level mapping with a 'projects' mapping "
                   "(keyed by slug)")
        return {}
    if doc.get("schema") != SCHEMA_TAG:
        report.add(FAIL, "registry:schema",
                   f"schema tag must be {SCHEMA_TAG!r}, got {doc.get('schema')!r}")
    projects = doc["projects"]
    report.add(PASS, "registry:parse",
               f"{path} parsed, {len(projects)} project(s), "
               "dup slugs structurally refused by the keyed mapping")
    for slug, entry in sorted(projects.items()):
        if not SLUG_RE.match(slug):
            report.add(FAIL, f"registry:{slug}:slug",
                       "slug must match ^[a-z0-9][a-z0-9-]*$")
        if not isinstance(entry, dict):
            report.add(FAIL, f"registry:{slug}:schema", "entry is not a mapping")
            continue
        for field in REQUIRED_FIELDS:
            if not entry.get(field):
                report.add(FAIL, f"registry:{slug}:{field}", "required field missing")
        if entry.get("status") not in STATUS_ENUM:
            report.add(FAIL, f"registry:{slug}:status",
                       f"must be one of {STATUS_ENUM}, got {entry.get('status')!r}")
        if entry.get("status") == "killed" and not entry.get("killed_on"):
            report.add(FAIL, f"registry:{slug}:killed_on",
                       "killed projects require a killed_on date")
        if not entry.get("title"):
            report.add(WARN, f"registry:{slug}:title", "no title (recommended)")
    return projects


def check_roadmap_presence(slug: str, entry: dict, repo: Path,
                           report: Report) -> Path | None:
    """Check 2: roadmap existence per roadmap_status."""
    roadmap_rel = str(entry.get("roadmap") or "")
    path = repo / roadmap_rel
    status = entry.get("roadmap_status", "live")
    if path.is_file():
        if status == "planned":
            report.add(WARN, f"roadmap:{slug}:presence",
                       f"{roadmap_rel} exists while roadmap_status=planned "
                       "— flip the registry entry to live")
            return path
        report.add(PASS, f"roadmap:{slug}:presence", roadmap_rel)
        return path
    if status == "planned":
        report.add(SKIP, f"roadmap:{slug}:presence",
                   f"{roadmap_rel} not materialized (roadmap_status=planned; "
                   "draft lives in drafts/ until the publication wave)")
        return None
    report.add(FAIL, f"roadmap:{slug}:presence",
               f"{roadmap_rel} missing for an active project with no "
               "roadmap_status=planned marker")
    return None


def check_header(slug: str, path: Path, since: datetime | None,
                 report: Report) -> None:
    """Check 3: header 'обновлён:' date, >= --since when the TL set a bound."""
    head = "\n".join(path.read_text(encoding="utf-8",
                                    errors="replace").splitlines()[:HEADER_SPAN])
    match = UPDATED_RE.search(head)
    if not match:
        report.add(FAIL, f"roadmap:{slug}:updated",
                   "header carries no 'обновлён: <ISO date>' line")
        return
    try:
        updated = datetime.strptime(match.group(1), "%Y-%m-%d")
    except ValueError:
        report.add(FAIL, f"roadmap:{slug}:updated",
                   f"unparseable date {match.group(1)!r}")
        return
    if since is not None and updated < since:
        report.add(FAIL, f"roadmap:{slug}:updated",
                   f"updated {match.group(1)} is older than the wave bound "
                   f"--since {since:%Y-%m-%d}")
        return
    report.add(PASS, f"roadmap:{slug}:updated",
               match.group(1) + (f" >= {since:%Y-%m-%d}" if since else ""))


def check_sections_and_ids(slug: str, path: Path, prefix: str,
                           report: Report) -> None:
    """Checks 4+5+6(roadmap leg): sections, plan-ID validity/uniqueness."""
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    for canonical, variants in SECTION_VARIANTS.items():
        hit = next((v for v in variants if any(
            re.match(r"^#+\s.*" + re.escape(v), line) for line in lines)), None)
        if hit is not None:
            report.add(PASS, f"roadmap:{slug}:section",
                       canonical + (f" (via «{hit}»)" if hit != canonical else ""))
        else:
            report.add(FAIL, f"roadmap:{slug}:section",
                       f"required section missing: «{canonical}»")
    pointer = REGISTRY_POINTER_RE.search(
        "\n".join(lines[:HEADER_SPAN]))
    if pointer and pointer.group(1).rstrip(".,").endswith(f"#{slug}"):
        report.add(PASS, f"roadmap:{slug}:registry-pointer", pointer.group(1))
    elif pointer:
        report.add(FAIL, f"roadmap:{slug}:registry-pointer",
                   f"header points at {pointer.group(1)!r}, expected the "
                   f"registry anchor ending in #{slug}")
    else:
        report.add(FAIL, f"roadmap:{slug}:registry-pointer",
                   "header carries no 'реестр: docs/projects.yaml#<slug>' line")

    # Plan-ID validity + uniqueness run over the PLAN SECTION only: repeating
    # a slice ID in the owners/cards tables is legitimate reference, not a
    # duplicate plan row (the ratified roadmaps do this by design).
    plan_start = plan_end = None
    for lineno, line in enumerate(lines, start=1):
        if PLAN_SECTION_RE.match(line):
            plan_start = lineno
            level = len(line) - len(line.lstrip("#"))
            continue
        if plan_start is not None and plan_end is None \
                and line.lstrip().startswith("#"):
            level_here = len(line) - len(line.lstrip("#"))
            if level_here <= level:
                plan_end = lineno
    if plan_start is None:
        report.add(FAIL, f"roadmap:{slug}:plan-id",
                   "no plan section found — plan IDs uncheckable")
        return
    span = lines[plan_start - 1:(plan_end - 1) if plan_end else len(lines)]
    seen: dict[str, int] = {}
    invalid: list[str] = []
    for offset, line in enumerate(span, start=plan_start):
        if not line.lstrip().startswith("|"):
            continue
        for cell in line.split("|"):
            match = PLAN_ID_RE.search(cell.strip())
            if match is None:
                continue
            prefix_found = match.group(1)
            epic, phase, slice_no, task = (
                match.group(2), match.group(3), match.group(4), match.group(5))
            plan_id = (f"{prefix_found}/"
                       + (f"E{epic}/" if epic else "")
                       + (f"F{phase}/" if phase else "")
                       + f"S{slice_no}"
                       + (task or ""))
            if (phase is not None and int(phase) < 0) or int(slice_no) < 1:
                invalid.append(f"line {offset}: {plan_id} (bad numbering)")
            if not slug_tokens(prefix_found) <= slug_tokens(slug) | slug_tokens(prefix):
                invalid.append(
                    f"line {offset}: prefix {prefix_found!r} shares no token "
                    f"basis with registry slug {slug!r}")
            if plan_id in seen:
                report.add(FAIL, f"roadmap:{slug}:plan-id-unique",
                           f"{plan_id} duplicated: lines {seen[plan_id]} "
                           f"and {offset} (dangling-reference class)")
            else:
                seen[plan_id] = offset
            break  # first ID cell of the row is the primary plan ID
    if invalid:
        report.add(FAIL, f"roadmap:{slug}:plan-id-valid",
                   f"{len(invalid)} invalid ID(s): " + "; ".join(invalid[:5]))
    else:
        report.add(PASS, f"roadmap:{slug}:plan-id-valid",
                   f"{len(seen)} plan ID(s) in the plan section, all valid")


def check_board(slug: str, board_dir: Path, report: Report) -> None:
    """Check 6 (board leg): fallback board tag; vesma store probed outside."""
    project_dir = board_dir / slug
    if not project_dir.is_dir():
        report.add(SKIP, f"board:{slug}:tag",
                   f"no fallback board dir {project_dir} (vesma board:queue "
                   "store is probed outside this script)")
        return
    tasks_file = project_dir / "tasks.yaml"
    if not tasks_file.is_file():
        report.add(SKIP, f"board:{slug}:tag", f"{project_dir} has no tasks.yaml")
        return
    text = tasks_file.read_text(encoding="utf-8", errors="replace")
    if re.search(rf"project:\s*['\"]?{re.escape(slug)}['\"]?", text):
        report.add(PASS, f"board:{slug}:tag", f"project:{slug} present")
    else:
        report.add(FAIL, f"board:{slug}:tag",
                   f"{tasks_file} carries no project:{slug} tag — slug "
                   "similarity registry<->roadmap<->board is broken")


def parse_since(raw: str | None) -> datetime | None:
    if raw is None:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d")
    except ValueError as exc:
        raise SystemExit(f"usage error: --since expects YYYY-MM-DD, got {raw!r} "
                         f"({exc})") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Roadmap/projects freshness gate (PLN, ADR 0040). "
                    "Exit 0 = green, 1 = FAIL present, 2 = usage error.")
    parser.add_argument("--projects", default="docs/projects.yaml",
                        help="registry path relative to --root")
    parser.add_argument("--board-dir", default=str(Path.home() / ".gcw" / "tasks"),
                        help="fallback board root (default ~/.gcw/tasks)")
    parser.add_argument("--root", default=str(REPO),
                        help="repo root (default: the GCW checkout beside this script)")
    parser.add_argument("--since", default=None,
                        help="wave bound YYYY-MM-DD: roadmap 'обновлён:' must not be older")
    args = parser.parse_args(argv)
    since = parse_since(args.since)
    repo = Path(args.root).resolve()
    board_dir = Path(args.board_dir).expanduser()

    report = Report()
    projects = load_registry(repo / args.projects, report)
    for slug, entry in sorted(projects.items()):
        if entry.get("status") == "killed":
            report.add(SKIP, f"roadmap:{slug}:presence", "project is killed")
            continue
        if entry.get("status") == "paused":
            report.add(SKIP, f"roadmap:{slug}:presence", "project is paused")
            continue
        path = check_roadmap_presence(slug, entry, repo, report)
        if path is None:
            continue
        check_header(slug, path, since, report)
        check_sections_and_ids(slug, path, str(entry.get("plan_prefix") or slug),
                               report)
        check_board(slug, board_dir, report)
    report.dump()
    return EXIT_OK if report.fail_count == 0 else EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())

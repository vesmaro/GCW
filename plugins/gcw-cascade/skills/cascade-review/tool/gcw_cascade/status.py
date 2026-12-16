"""The board: the coverage table, the two figures, what is open, and the verdict they add up to.

``status`` derives everything from the events and prints it (design section
4.4): per zone one row of four cells — a cell is the three pass kinds
``R/P/V`` of one leg, each the credited clean looks of distinct runs — the
two figures per pass kind (credited clean looks by evidence origin), and the
board of what is open. ``--zone Z`` prints one zone in detail: its files, its
twelve cells with the runs behind them, its findings — and when the table at
the pin cannot be built, the line after the heading says why no file is listed.

The board ends with the verdict the ledger has now, so that a refusal is
never a surprise after it happens. Nothing here writes.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from gcw_cascade import CascadeError, Refused, count, emit
from gcw_cascade.gitutil import GitError, rev_parse
from gcw_cascade.ledger import LEGS, LOOKS_NEEDED, PASSES, Context
from gcw_cascade.primitives import neutralize, sanitize_path
from gcw_cascade.verdict import (
    CLEAN,
    CONVERGENCE_FLOOR,
    NO_VERDICT,
    TRIAL,
    closure_lines,
    document as verdict_document,
    evaluate,
    figure_lines,
)
from gcw_cascade.zones import TEST_SUFFIX, is_test_zone, read_table

if TYPE_CHECKING:  # the command line imports this module lazily
    import argparse

    from gcw_cascade.cli import Session


def cell(coverage: dict[tuple[str, str], int], leg: str) -> str:
    """The three pass kinds of one leg: ``R/P/V``."""
    return "/".join(str(coverage[(leg, kind)]) for kind in PASSES)


def zone_note(zone) -> str:
    """What the ledger says happened to a zone, beyond its coverage."""
    marks = []
    if zone.defer is not None:
        marks.append(f"deferred until {zone.defer.until} ({zone.defer.who})")
    if zone.changed:
        marks.append("changed by the last pin move")
    if zone.opened_test:
        marks.append("test zone opened by the last pin move")
    if zone.emptied_reason:
        marks.append(f"emptied: {zone.emptied_reason}")
    if zone.voided_seq and not zone.changed and not zone.opened_test:
        marks.append(f"reopened (event {zone.voided_seq})")
    return ", ".join(marks)


def head_of(repo: Path) -> str:
    try:
        return rev_parse(repo, "HEAD")
    except GitError:
        return ""


def board(ctx: Context) -> dict[str, Any]:
    """What is open, what stands, what was probed."""
    return {
        "runs_open": [
            {
                "id": run.id,
                "leg": run.leg,
                "pass": run.pass_kind,
                "wave": run.wave,
                "pack": run.pack,
                "attestations": run.attestations,
                "refused": list(run.refusals),
            }
            for run in ctx.open_runs()
        ],
        "findings_open": [
            {"id": item.id, "severity": item.severity, "title": item.title, "zone": item.zone}
            for item in ctx.open_findings()
        ],
        "closures": [item.id for item in ctx.closures()],
        "disputes_open": [item.id for item in ctx.live_disputes()],
        "defers": [
            {"zone": name, "until": zone.defer.until, "who": zone.defer.who, "reason": zone.defer.reason}
            for name, zone in ctx.zones.items()
            if zone.defer is not None
        ],
        "probes": [
            {"wave": probe.wave, "analyzer": probe.analyzer, "version": probe.version, "green": probe.green, "at_pin": probe.commit == ctx.pin}
            for probe in ctx.probes
        ],
    }


def board_lines(state: dict[str, Any]) -> list[str]:
    counts = (
        f"runs open {len(state['runs_open'])}; findings open {len(state['findings_open'])}; "
        f"closures {len(state['closures'])} (disputes open {len(state['disputes_open'])}); "
        f"defers {len(state['defers'])}"
    )
    out = [f"board: {counts}"]
    for run in state["runs_open"]:
        refused = f", refused {', '.join(run['refused'])}" if run["refused"] else ""
        out.append(
            f"  run open   {run['id']}  {run['leg']} {run['pass']} wave {run['wave']}, pack {run['pack']}, "
            f"{run['attestations']} attestations{refused}"
        )
    for item in state["findings_open"]:
        out.append(f"  finding    {item['id']}  {item['severity']}  {item['title']}  — {item['zone']}")
    for item in state["disputes_open"]:
        out.append(f"  dispute    {item}")
    for item in state["defers"]:
        out.append(f"  defer      {item['zone']}  until {item['until']}  {item['who']}: {item['reason']}")
    for probe in state["probes"]:
        colour = "green" if probe["green"] else "red"
        where = "at the pin" if probe["at_pin"] else "not at the pin"
        out.append(f"  probe      wave {probe['wave']}  {probe['analyzer']} {probe['version']}  {colour}, {where}")
    return out


def table_lines(ctx: Context) -> list[str]:
    width = max((len(name) for name in ctx.zones), default=5) + 2

    def row(name: str, note: str) -> str:
        coverage = ctx.coverage(name)
        return (f"{name:<{width}}" + "".join(f"{cell(coverage, leg):<11}" for leg in LEGS) + note).rstrip()

    out = [
        f"{'zone':<{width}}" + "".join(f"{leg:<11}" for leg in LEGS) + "note",
        *(row(name, zone_note(zone)) for name, zone in ctx.zones.items() if not zone.empty),
    ]
    empty = [name for name, zone in ctx.zones.items() if zone.empty]
    out.append(f"{len(empty)} empty zone(s): {', '.join(empty) or 'none'}")
    return out


def zone_detail(ctx: Context, name: str, repo: Path) -> tuple[list[str], dict[str, Any]]:
    """One zone in full: its files at the pin, its twelve cells with their runs, its findings.

    The files are read from the table at the pin. When that table cannot be
    built — the rules of the state directory no longer hash to what the
    ledger records, a file no class takes — the ledger's view is printed all
    the same and the line after the heading says why no file is listed: the
    verdict names the condition (C1), the board must not pass over it.
    """
    zone = ctx.zones[name]
    files: dict[str, int] = {}
    title = name
    unreadable = ""
    if ctx.rules is None:
        unreadable = ctx.rules_problem
    else:
        try:
            table = read_table(ctx.rules, repo, ctx.pin)
            if name in table.zones:
                files = {path: table.lines_of[path] for path in table.zones[name].files}
                title = table.zones[name].title
            else:
                unreadable = f"{name} is not a zone of the pin {ctx.pin[:12]}"
        except CascadeError as exc:
            # OBS wave B: the refusal detail may name a hostile path or
            # carry crafted state text (CWE-117/150) — the free-text
            # channel keeps the removal-based neutralize.
            unreadable = f"{exc.code}: {neutralize(exc.detail)}"
    looks = {}
    coverage = ctx.coverage(name)
    for leg, kind in coverage:
        runs = sorted({look.run for look in ctx.valid_looks(name) if look.leg == leg and look.pass_kind == kind})
        looks[f"{leg} {kind}"] = {"count": coverage[(leg, kind)], "runs": runs}
    findings = [item for item in ctx.findings.values() if item.zone == name]
    package = name[: -len(TEST_SUFFIX)] if is_test_zone(name) else None
    state = {
        "name": name,
        "title": title,
        "files": files,
        "lines": sum(files.values()),
        "files_problem": unreadable,
        "hash": zone.hash,
        "empty": zone.empty,
        "non_empty_at_init": zone.non_empty_at_init,
        "test_of": package,
        "changed": zone.changed,
        "opened_test": zone.opened_test,
        "emptied_reason": zone.emptied_reason,
        "defer": None if zone.defer is None else {"until": zone.defer.until, "who": zone.defer.who, "reason": zone.defer.reason},
        "looks": looks,
        "findings": [
            {"id": item.id, "severity": item.severity, "title": item.title, "closure": None if item.closure is None else item.closure.id}
            for item in findings
        ],
    }
    if package is not None:
        heading = f"test zone {package}   (test of {package})"
    elif title == name + " — production":
        heading = f"zone {name}   (production)"
    elif title != name:
        heading = f"zone {name} — {title}"
    else:  # the table at the pin was not read: the kind of the zone is not known here
        heading = f"zone {name}"
    out = [f"{heading}   {count(len(files), 'file')}, {count(state['lines'], 'line')}   hash {zone.hash}"]
    if unreadable:
        out.append(f"  files at the pin were not read — {unreadable}")
    out.extend(f"  file       {sanitize_path(path)}  {lines}" for path, lines in files.items())
    if package is not None:
        out.append(f"  production zone of the package: {package}")
    else:
        test = name + TEST_SUFFIX
        out.append(f"  test zone of the package: {test}" if test in ctx.zones else "  no test zone")
    out.append(f"  state: {zone_note(zone) or 'nothing recorded against it'}")
    out.append(f"  a cell needs {LOOKS_NEEDED} credited clean looks from distinct runs")
    out.extend(f"  {key:<16}{value['count']}   {' '.join(value['runs'])}" for key, value in looks.items())
    shown = [f"{item.id} ({item.severity}, {'open' if item.closure is None else 'closed by ' + item.closure.id})" for item in findings]
    out.append(f"  findings in it: {', '.join(shown) or 'none'}")
    return out, state


def document(ctx: Context, repo: Path, head: str) -> dict[str, Any]:
    result = evaluate(ctx, repo)
    zones = []
    for name, zone in ctx.zones.items():
        coverage = ctx.coverage(name)
        zones.append(
            {
                "name": name,
                "empty": zone.empty,
                "hash": zone.hash,
                "coverage": {leg: {kind: coverage[(leg, kind)] for kind in PASSES} for leg in LEGS},
                "note": zone_note(zone),
            }
        )
    return {
        "pin": ctx.pin,
        "head": head,
        "head_is_pin": head == ctx.pin,
        "wave": ctx.wave,
        "rules": {"sha256": ctx.rules_sha256, "origin": ctx.rules_origin, "problem": ctx.rules_problem},
        "zones": zones,
        "figures": {kind: {"instrument": counted[0], "reported": counted[1]} for kind, counted in result.figures.items()},
        "board": board(ctx),
        "verdict": verdict_document(ctx, result),
    }


def status(session: Session, ns: argparse.Namespace) -> int:
    """``status``: the coverage table and the board; one zone in detail with ``--zone``."""
    ctx, repo = session.ctx, session.repo
    head = head_of(repo)
    # ARC9-5: the zone check stands BEFORE the json/text branching — a
    # mistyped --zone refuses UNKNOWN-ZONE in both modes, not silence in --json.
    if ns.zone and ns.zone not in ctx.zones:
        raise Refused(
            "UNKNOWN-ZONE",
            f"{ns.zone} is not a zone of the ledger's table; the table holds {len(ctx.zones)} zones",
        )
    if session.json:
        emit(True, document(ctx, repo, head))
    elif ns.zone:
        lines, _ = zone_detail(ctx, ns.zone, repo)
        emit(False, {}, *lines)
    else:
        result = evaluate(ctx, repo)
        same = "HEAD is the pin" if head == ctx.pin else f"HEAD {head or '(no commit)'} is not the pin {ctx.pin}"
        rules = f"rules {ctx.rules_origin} {ctx.rules_sha256[:19]}…"
        if ctx.rules_problem:
            rules += f" — {ctx.rules_problem}"
        counted = sum(not zone.empty for zone in ctx.zones.values())
        emit(
            False,
            {},
            f"pin {ctx.pin}   {same}   wave {ctx.wave}   {rules}",
            f"zones {len(ctx.zones)} ({counted} non-empty)   a cell = R/P/V, "
            f"{LOOKS_NEEDED} credited clean looks needed per pass kind",
            *table_lines(ctx),
            *figure_lines(result),
            *board_lines(board(ctx)),
            *closure_lines(ctx),
            # QA F-3: the streak is visible in text mode too — the clean
            # wave count against the floor rides on the verdict line.
            f"verdict now: {CLEAN if result.clean else NO_VERDICT}"
            + (
                f" — {', '.join(result.failed)}"
                if result.failed
                else (" — convergence floor unmet" if not result.clean else "")
            )
            + f"   clean waves {result.clean_wave_streak}/{CONVERGENCE_FLOOR}",
            TRIAL,
        )
    return 0

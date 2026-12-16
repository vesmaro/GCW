"""The verdict: CLEAN only when the seven conditions hold (design section 4.4).

Every condition is mandatory and every violation is printed — a verdict never
hides one reason behind another. The figures are printed with the verdict,
and every closure: severity, author, outcome, evidence reference, disputes.

CLEAN asks one thing beyond the seven conditions: the convergence floor
(owner directive 2026-12-04) — two consecutive clean waves; the counter
resets when fixes land. A cascade never ends after one clean wave. The
streak is derived at verdict time from the ledger's events, never stored.

Step 1 prints every verdict as TRIAL, not a releasing verdict (contract 3.2):
until the Architectural Committee has reviewed the pilot pack and a probe
executor exists.

What is not a verdict at all: a broken chain or an instrument digest
mismatch makes the ledger refuse to open, and the command line answers NO
VERDICT with that reason before this module runs (cli.py). The conditions
below are evaluated only on a ledger that opened.

A deferred zone counts as uncovered: its looks are not counted (ledger.py,
one rule for the coverage, the figures and the verdict), and C7 names the
defer with its deadline. "A look credited" in rule 16 means a look written
by a CREDITED run (a partial close satisfies the run rule, not the look).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from gcw_cascade import CascadeError, emit
from gcw_cascade.gitutil import GitError, rev_parse
from gcw_cascade.ledger import LEGS, LOOKS_NEEDED, PASSES, Context, RunView
from gcw_cascade.zones import build_zones

if TYPE_CHECKING:  # the command line imports this module lazily
    import argparse

    from gcw_cascade.cli import Session

TRIAL = "TRIAL — not a releasing verdict"
CLEAN, NO_VERDICT = "CLEAN", "NO VERDICT"

#: The termination floor: CLEAN needs this many consecutive clean waves
#: immediately preceding the current state (owner directive 2026-12-04).
CONVERGENCE_FLOOR = 2


@dataclass(frozen=True)
class Verdict:
    """What the ledger means now: clean, or every reason that it is not."""

    clean: bool
    reasons: tuple[str, ...]
    figures: dict[str, tuple[int, int]]  # pass kind -> (instrument, reported)
    conditions: dict[str, bool] = field(default_factory=dict)  # "C1".."C7" -> holds
    clean_wave_streak: int = 0  # consecutive clean waves, bounded below by the last fix landing
    waves: tuple[dict[str, Any], ...] = ()  # the per-wave report the streak was read from

    @property
    def failed(self) -> tuple[str, ...]:
        """The conditions that do not hold, in order."""
        return tuple(code for code, holds in self.conditions.items() if not holds)


# --- the seven conditions: each returns the lines it is violated by ---


def _short(digest: str) -> str:
    return digest.removeprefix("sha256:")[:12] + "…"


def _c1(ctx: Context, repo: Path) -> list[str]:
    """HEAD of the project is the pin; the recorded zone table is the one at the pin."""
    out: list[str] = []
    try:
        head = rev_parse(repo, "HEAD")
    except GitError:
        head = ""
    if head != ctx.pin:
        out.append(f"C1 pin: HEAD {head or '(no commit)'} ≠ pin {ctx.pin}")
    if ctx.rules is None:
        out.append(f"C1 zone table cannot be recomputed: {ctx.rules_problem}")
        return out
    try:
        now = {name: zone.hash for name, zone in build_zones(ctx.rules, repo, ctx.pin).items()}
    except CascadeError as exc:
        out.append(f"C1 zone table cannot be recomputed: {exc.code}: {exc.detail}")
        return out
    recorded = {name: zone.hash for name, zone in ctx.zones.items()}
    for name in sorted(set(recorded) | set(now)):
        if name not in now:
            out.append(f"C1 zone table differs: {name} is in the ledger and not at the pin")
        elif name not in recorded:
            out.append(f"C1 zone table differs: {name} is at the pin and not in the ledger")
        elif recorded[name] != now[name]:
            out.append(f"C1 zone table differs: {name} ledger {_short(recorded[name])} pin {_short(now[name])}")
    return out


def _c2(ctx: Context, repo: Path) -> list[str]:
    """Every non-empty zone has LOOKS_NEEDED credited clean looks in every cell."""
    out: list[str] = []
    for name, zone in ctx.zones.items():
        if zone.empty:
            continue
        coverage = ctx.coverage(name)
        if all(count >= LOOKS_NEEDED for count in coverage.values()):
            continue
        if zone.defer is not None:
            out.append(
                f"C2 uncovered: {name} — deferred until {zone.defer.until}; "
                f"its looks are not counted ({len(coverage)} cells)"
            )
            continue
        out.extend(
            f"C2 uncovered: {name} {leg} {kind} {count}/{LOOKS_NEEDED}"
            for (leg, kind), count in coverage.items()
            if count < LOOKS_NEEDED
        )
    return out


def _c3(ctx: Context, repo: Path) -> list[str]:
    """No run is open."""
    return [f"C3 run open: {run.id}" for run in ctx.open_runs()]


def _c4(ctx: Context, repo: Path) -> list[str]:
    """No finding is open."""
    return [f"C4 finding open: {item.id} — {item.title}" for item in ctx.open_findings()]


def _c5(ctx: Context, repo: Path) -> list[str]:
    """No closure carries an unsettled dispute."""
    return [f"C5 dispute open: {item.id}" for item in ctx.live_disputes()]


def _c6(ctx: Context, repo: Path) -> list[str]:
    """Every declared analyzer has a green probe of the current wave at the pin;
    every baseline entry has a reason."""
    out: list[str] = []
    for name in ctx.analyzers:
        results = [probe for probe in ctx.probes if probe.analyzer == name]
        latest = results[-1] if results else None
        if latest is None:
            out.append(f"C6 analyzer red: {name} — no probe of wave {ctx.wave} at the pin")
        elif not latest.green or not latest.version:
            out.append(f"C6 analyzer red: {name} — the probe of wave {latest.wave} is red")
        elif latest.wave != ctx.wave or latest.commit != ctx.pin:
            out.append(
                f"C6 analyzer red: {name} — its latest probe is of wave {latest.wave} at "
                f"{latest.commit[:7]}, the pin is {ctx.pin[:7]} of wave {ctx.wave}"
            )
    if ctx.rules is not None:
        out.extend(
            f"C6 baseline without reason: {entry.analyzer} {entry.rule} {entry.path}"
            for entry in ctx.rules.baseline
            if not entry.reason.strip()
        )
    return out


def _c7(ctx: Context, repo: Path) -> list[str]:
    """No live defer; no zone non-empty at init is empty without a recorded reason."""
    out: list[str] = []
    today = datetime.now(timezone.utc).date().isoformat()
    for name, zone in ctx.zones.items():
        if zone.defer is not None:
            state = "expired" if zone.defer.until < today else "live"
            out.append(
                f"C7 deferred: {name} (until {zone.defer.until}, {state}; "
                f"{zone.defer.who}: {zone.defer.reason})"
            )
    for name in sorted(ctx.init_non_empty - ctx.left):  # a zone the rules no longer produce left by declaration
        zone = ctx.zones.get(name)
        if zone is not None and not zone.empty:
            continue
        reason = zone.emptied_reason if zone is not None else ctx.gone.get(name, "")
        if not reason:
            out.append(f"C7 emptied: {name}")
    return out


#: The conditions in the order of design section 4.4.
CONDITIONS: tuple[tuple[str, Any], ...] = (
    ("C1", _c1),
    ("C2", _c2),
    ("C3", _c3),
    ("C4", _c4),
    ("C5", _c5),
    ("C6", _c6),
    ("C7", _c7),
)


def wave_ledger(ctx: Context) -> tuple[list[dict[str, Any]], int]:
    """The per-wave cleanliness and the clean streak; derived, never stored.

    A wave is clean when every run opened under it is closed and no finding
    was opened in it — a finding references its opening run, and the run
    carries the wave. The streak counts the consecutive clean waves
    immediately preceding the current state, and stops below the last fix
    landing: a pin move that changed zones means fixes landed, and the
    counter resets there (owner directive 2026-12-04). A wave without runs
    stops the walk too: the ledger holds no evidence that wave ever ran.
    """
    by_wave: dict[int, list[RunView]] = {}
    for run in ctx.runs.values():
        by_wave.setdefault(run.wave, []).append(run)
    opened_in: dict[int, int] = {}
    for finding in ctx.findings.values():
        run = ctx.runs.get(finding.run)
        if run is not None:
            opened_in[run.wave] = opened_in.get(run.wave, 0) + 1
    reset_seq = max(ctx.fix_landings) if ctx.fix_landings else 0
    # The cells C2 demands at the current pin (the ratified clean-wave
    # semantics, wave-3 DOCS F-4): every non-empty, non-deferred zone in
    # every leg and pass kind. The standing valid looks of every wave
    # count toward the streak — after a fix move only the changed zones
    # are re-read, so what makes a wave dirt is the board not covered at
    # all (D-2), not a partial re-read of it.
    demanded: set[tuple[str, str, str]] = {
        (name, leg, kind)
        for name, zone in ctx.zones.items()
        if not zone.empty and zone.defer is None
        for leg in LEGS
        for kind in PASSES
    }
    # DESIGN F-3: depth mirrors C2 — every demanded cell needs
    # LOOKS_NEEDED DISTINCT credited runs, not one look (set membership
    # let two 1-look waves reach the floor). Q4-2/F-1: only non-voided
    # looks of credited runs at the zone's current hash count; F-2: a
    # credited RUN with no looks contributes nothing. Q10-8: the counting
    # predicate is ``ctx.valid_looks`` — one rule, here and in the
    # coverage and the figures; the empty-zone skip stays local (a valid
    # look of an empty zone is still not a demanded cell's evidence).
    runs_per_cell: dict[tuple[str, str, str], set[str]] = {}
    for name, zone in ctx.zones.items():
        if zone.empty:
            continue
        for look in ctx.valid_looks(name):
            runs_per_cell.setdefault((name, look.leg, look.pass_kind), set()).add(look.run)
    covered_total = {
        cell for cell, runs_ in runs_per_cell.items() if len(runs_) >= LOOKS_NEEDED
    }
    waves: list[dict[str, Any]] = []
    streak = 0
    wave = ctx.wave
    while wave > 0:
        runs = by_wave.get(wave, ())
        if not runs:
            break  # no evidence the wave ran
        findings_n = opened_in.get(wave, 0)
        open_n = sum(1 for run in runs if run.is_open)
        credited_n = sum(1 for run in runs if run.result == "credited")
        entry = {
            "wave": wave,
            "runs": len(runs),
            "open_runs": open_n,
            "findings": findings_n,
            "credited": credited_n,
            # An aborted-only wave is dirt (design D-2): "nothing open and
            # nothing found" is also what a wave looks like when every run
            # of it was abandoned before it read anything.
            # The standing valid looks of every wave count: after a fix
            # move only the changed zones are re-read, and the wave that
            # closes the remaining gap is the clean wave the reset
            # doctrine names (CR-054). What makes a wave dirt is the
            # board NOT being covered at all (D-2, DOCS F-4).
            "clean": (
                open_n == 0
                and findings_n == 0
                and credited_n >= 1
                and demanded <= covered_total
            ),
        }
        waves.append(entry)
        if not entry["clean"]:
            break  # an interrupted or a finding-bearing wave ends the streak
        if any(run.opened_seq <= reset_seq for run in runs):
            break  # this wave's work predates (or straddles) the last fix landing
        streak += 1
        wave -= 1
    return waves, streak


def evaluate(ctx: Context, repo: Path) -> Verdict:
    """The verdict of the ledger's state ``ctx`` for the repository ``repo``."""
    reasons: list[str] = []
    conditions: dict[str, bool] = {}
    for code, check in CONDITIONS:
        found = check(ctx, repo)
        conditions[code] = not found
        reasons.extend(found)
    waves, streak = wave_ledger(ctx)
    covered = all(conditions.values())
    if covered and streak < CONVERGENCE_FLOOR:
        reasons.append(
            f"convergence floor unmet: {streak} consecutive clean wave(s), floor is {CONVERGENCE_FLOOR}"
        )
    return Verdict(
        clean=covered and streak >= CONVERGENCE_FLOOR,
        reasons=tuple(reasons),
        figures={kind: ctx.figure(kind) for kind in PASSES},
        conditions=conditions,
        clean_wave_streak=streak,
        waves=tuple(waves),
    )


# --- what the verdict and the board print together ---


def _one(text: str) -> str:
    return " ".join(text.split())


def figure_lines(result: Verdict) -> list[str]:
    """The two figures, per pass kind: credited clean looks by evidence origin."""
    return [
        f"looks {kind}   instrument {counted[0]} / reported {counted[1]}"
        for kind, counted in result.figures.items()
    ]


def closure_records(ctx: Context) -> list[dict[str, Any]]:
    """Every closure that stands, with its dispute and the latest settlement."""
    return [
        {
            "id": item.id,
            "finding": item.finding,
            "outcome": item.outcome,
            "severity": item.severity,
            "authority": item.authority,
            "commit": item.commit,
            "by": item.by,
            "evidence": item.evidence,
            "disputes": item.disputes,
            "dispute_by": item.dispute_by,
            "dispute_reason": item.dispute_reason,
            "state": item.state,
            "settled": item.settled,
            "settled_by": item.settled_by,
            "settled_reference": item.settled_reference,
        }
        for item in ctx.closures()
    ]


def closure_lines(ctx: Context) -> list[str]:
    """Severity, author, outcome, evidence reference, disputes — of every closure."""
    closures = ctx.closures()
    if not closures:
        return ["closures: none"]
    out = ["closures:"]
    for item in closures:
        standing = f"authority {item.authority}" if item.authority else f"commit {item.commit[:12]}"
        out.append(f"  {item.id}  {item.finding}  {item.severity}  {item.outcome}  {standing}  by {item.by}")
        out.append(f"    evidence: {_one(item.evidence)}")
        if item.state == "disputed":
            out.append(f"    dispute open — {item.dispute_by}: {_one(item.dispute_reason)}")
        elif item.disputes and item.settled:
            out.append(
                f"    disputes: {item.disputes}; settled {item.settled} by {item.settled_by} "
                f"({_one(item.settled_reference)})"
            )
    return out


def document(ctx: Context, result: Verdict) -> dict[str, Any]:
    return {
        "verdict": CLEAN if result.clean else NO_VERDICT,
        "trial": True,
        "conditions": result.conditions,
        "reasons": list(result.reasons),
        "figures": {
            kind: {"instrument": counted[0], "reported": counted[1]} for kind, counted in result.figures.items()
        },
        "clean_wave_streak": result.clean_wave_streak,
        "waves": list(result.waves),
        "closures": closure_records(ctx),
    }


def verdict(session: Session, ns: argparse.Namespace) -> int:
    """``verdict``: CLEAN (exit 0) or NO VERDICT with every reason (exit 1)."""
    result = evaluate(session.ctx, session.repo)
    if session.json:
        emit(True, document(session.ctx, result))
    else:
        # QA-2/DOCS F-2: the text emit carries the same clean-wave readout
        # the status board line does — SKILL wording aligns to this.
        emit(
            False,
            {},
            TRIAL,
            (CLEAN if result.clean else NO_VERDICT)
            + f"   clean waves {result.clean_wave_streak}/{CONVERGENCE_FLOOR}",
            *result.reasons,
            *figure_lines(result),
            *closure_lines(session.ctx),
        )
    return 0 if result.clean else 1

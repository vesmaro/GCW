"""Decisions on findings, and the three commands that act on a zone.

Design section 4.3, contract section 3.2 (conditions 4 and 7). Every handler
here writes on the Tech Lead's word: the actor of each event is
``tech-lead``, and the ledger itself refuses a closure, a dispute or a
settlement from any other transaction. This module is the only writer of
``decision_recorded`` — a leg cannot close a finding, and no run handler
holds that path (asserted by test).

Three closures of a finding:

    refuted         the finding was not true: proven by a run or by an exact
                    quote of the source, a dependency's included. The Tech
                    Lead records it and stands behind it.
    risk_accepted   the finding is true and its risk is accepted. Who may
                    accept depends on the severity: P0 and P1 the owner
                    only; P2 the owner or the Architectural Committee; P3
                    the Tech Lead or a higher authority.
    fixed           the finding was true and is fixed. The commit of the fix
                    must lie in the reviewed history up to the pin
                    (``FIX-NOT-IN-PIN``); nothing is written otherwise.

Every closure needs its evidence (``EVIDENCE-MISSING``), never expires, can
be disputed, and is printed by the verdict as its own outcome.

A zone: ``defer`` makes it count as uncovered until a deadline, ``undefer``
ends that, ``reopen`` voids its credited looks — for a finding, optionally.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import TYPE_CHECKING, Any

from gcw_cascade import Refused, emit
from gcw_cascade.gitutil import GitError, is_ancestor, rev_parse, toplevel
from gcw_cascade.ledger import Context, v
from gcw_cascade.verdict import closure_lines, closure_records

if TYPE_CHECKING:  # the command line imports this module lazily
    import argparse

    from gcw_cascade.cli import Session

_I, _R = "instrument", "reported"
#: Who records a decision: the Tech Lead, the only actor that may.
BY = "GCW: Tech Lead"
#: Who may accept the risk of a finding, by severity.
ACCEPTS: dict[str, tuple[str, ...]] = {
    "P0": ("owner",),
    "P1": ("owner",),
    "P2": ("owner", "archcom"),
    "P3": ("owner", "archcom", "tech-lead"),
}
LABEL = {"owner": "the owner", "archcom": "the Architectural Committee", "tech-lead": "the Tech Lead"}
# ASCII-only digits (CASC-13-2, the ledger's _DATE discipline): ``\d`` also
# matches the Unicode Nd digits, and the BAD-DATE branch must catch a
# full-width ``--until`` as a shape refusal, not let it fall through to the
# calendar check.
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

ACTIONS = ("refute", "accept", "fix", "dispute", "settle")
#: A flag and the one action it stands with.
COMPANIONS = {
    "evidence": ("refute", "accept", "fix"),
    "commit": ("fix",),
    "authority": ("accept",),
    "reason": ("dispute",),
    "outcome": ("settle",),
    "reference": ("settle",),
}


def _text(value: str | None, code: str, what: str) -> str:
    """A non-empty text; ``code`` names its absence."""
    if value is None or not value.strip():
        raise Refused(code, f"{what} is required and must not be blank")
    return value.strip()


def _finding(ctx: Context, name: str) -> Any:
    finding = ctx.findings.get(name)
    if finding is None:
        raise Refused("UNKNOWN-FINDING", f"{name} is not a finding of the ledger")
    if not finding.is_open:
        raise Refused(
            "FINDING-NOT-OPEN",
            f"{name} is closed by {finding.closure.id} ({finding.closure.outcome}); dispute that closure to reopen it",
        )
    return finding


def _decision(ctx: Context, name: str, *, disputed: bool = False) -> Any:
    decision = next((item for item in ctx.decisions if item.id == name), None)
    if decision is None:
        raise Refused("UNKNOWN-DECISION", f"{name} is not a decision of the ledger")
    if decision.state == "reverted":
        raise Refused("DECISION-REVERTED", f"{name} was reverted: {decision.finding} is open again")
    if disputed and decision.state != "disputed":
        raise Refused("NO-DISPUTE", f"{name} carries no open dispute")
    return decision


def _zone(ctx: Context, name: str) -> str:
    if name not in ctx.zones:
        raise Refused("UNKNOWN-ZONE", f"{name} is not a zone of the ledger's table")
    return name


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


# --- the register ---


def finding_records(ctx: Context) -> list[dict[str, Any]]:
    return [
        {
            "id": item.id,
            "severity": item.severity,
            "title": item.title,
            "zone": item.zone,
            "leg": item.leg,
            "pass": item.pass_kind,
            "run": item.run,
            "file": item.file,
            "line": item.line,
            "state": "open" if item.is_open else item.closure.state,
            "closure": None if item.closure is None else item.closure.id,
        }
        for item in ctx.findings.values()
    ]


def finding_lines(ctx: Context) -> list[str]:
    findings = list(ctx.findings.values())
    open_count = sum(item.is_open for item in findings)
    out = [f"findings {len(findings)} ({open_count} open, {len(findings) - open_count} closed)"]
    for item in findings:
        state = "open" if item.is_open else f"closed by {item.closure.id} ({item.closure.outcome})"
        if not item.is_open and item.closure.state == "disputed":
            state += " — dispute open"
        out.append(
            f"  {item.id}  {item.severity}  {state}   {item.title}   — {item.zone}   "
            f"({item.leg} {item.pass_kind}, {item.run})"
        )
    return out


def register(ctx: Context) -> dict[str, Any]:
    return {
        "findings": finding_records(ctx),
        "closures": closure_records(ctx),
        "disputes_open": [item.id for item in ctx.live_disputes()],
    }


# --- the actions: each returns the lines and the document of what it wrote ---


def _still_open(tx, finding_id: str) -> None:  # noqa: ANN001 — the frozen Tx shape
    """Under the lock: the finding is still open (design D-1).

    Two concurrent closures read the same state and both commit — the
    figures would count one finding twice. Re-checked against the state
    the lock sees; a refusal here writes nothing."""
    live = tx.ctx.findings.get(finding_id)
    if live is None or not live.is_open:
        raise Refused("FINDING-NOT-OPEN", f"{finding_id} is already closed; dispute its closure to reopen it")


def _refute(session: Session, ns: argparse.Namespace) -> tuple[list[str], dict[str, Any]]:
    ctx = session.ctx
    finding = _finding(ctx, ns.refute)
    evidence = _text(ns.evidence, "EVIDENCE-MISSING", "the evidence of the refutation")
    with session.ledger.transaction("tech-lead") as tx:
        _still_open(tx, finding.id)
        # The id derives inside the transaction (S5-5's doctrine): tx.ctx
        # is the state the lock sees, so a decision a concurrent writer
        # committed between our read and the lock cannot make this append
        # collide under an id the ledger already holds.
        event = tx.append(
            "decision_recorded",
            {
                "id": v(_I, tx.ctx.next_decision_id),
                "finding": v(_I, finding.id),
                "outcome": v(_R, "refuted"),
                "severity": v(_I, finding.severity),
                "authority": v(_R, "tech-lead"),
                "evidence": v(_R, evidence),
                "by": v(_R, BY),
            },
        )
    return _recorded(event, f"{finding.id} refuted — the proof stands with {LABEL['tech-lead']}", evidence)


def _accept(session: Session, ns: argparse.Namespace) -> tuple[list[str], dict[str, Any]]:
    ctx = session.ctx
    finding = _finding(ctx, ns.accept)
    if ns.authority is None:
        raise Refused("AUTHORITY", f"--accept names no authority for {finding.id} ({finding.severity})")
    allowed = ACCEPTS.get(finding.severity, ())
    if ns.authority not in allowed:
        raise Refused(
            "AUTHORITY",
            f"{finding.id} is {finding.severity}: its risk is accepted by "
            + " or ".join(LABEL[name] for name in allowed)
            + f", not by {LABEL[ns.authority]}",
        )
    evidence = _text(ns.evidence, "EVIDENCE-MISSING", "the evidence of the acceptance — whose word, where")
    with session.ledger.transaction("tech-lead") as tx:
        _still_open(tx, finding.id)
        event = tx.append(
            "decision_recorded",
            {
                "id": v(_I, tx.ctx.next_decision_id),
                "finding": v(_I, finding.id),
                "outcome": v(_R, "risk_accepted"),
                "severity": v(_I, finding.severity),
                "authority": v(_R, ns.authority),
                "evidence": v(_R, evidence),
                "by": v(_R, BY),
            },
        )
    return _recorded(event, f"{finding.id} {finding.severity}: risk accepted by {LABEL[ns.authority]}", evidence)


def _fix(session: Session, ns: argparse.Namespace) -> tuple[list[str], dict[str, Any]]:
    """``fixed``: the commit lies in the history of the pin, or nothing is written."""
    ctx = session.ctx
    finding = _finding(ctx, ns.fix)
    if ns.commit is None:
        raise Refused("COMMIT-MISSING", "--fix names the commit of the fix with --commit")
    evidence = _text(ns.evidence, "EVIDENCE-MISSING", "the evidence of the fix")
    if session.toplevel is None:  # a ledger-only command names no repository until now
        try:
            session.toplevel = toplevel(session.repo)
        except GitError as exc:
            raise Refused(exc.code, f"--fix reads the history of the repository: {exc.detail}") from None
    try:
        commit = rev_parse(session.repo, ns.commit)
    except GitError as exc:
        if exc.code == "BAD-REVISION":
            raise Refused("FIX-NOT-A-COMMIT", f"{ns.commit!r} is not a commit of {session.repo}") from None
        raise
    if not is_ancestor(session.repo, commit, ctx.pin):
        raise Refused(
            "FIX-NOT-IN-PIN",
            f"{commit[:12]} is not in the reviewed history up to the pin {ctx.pin[:12]}: "
            "move the pin past the fix (diff), then repeat",
        )
    with session.ledger.transaction("tech-lead") as tx:
        _still_open(tx, finding.id)
        # Under the lock (design F-1): the pin the history check ran
        # against may have moved while the evidence was prepared — the
        # closure must cite a commit inside the history the ledger
        # reviews NOW, re-verified against the pin the lock sees.
        if tx.ctx.pin != ctx.pin:
            raise Refused(
                "PIN-MOVED",
                f"the pin moved while the fix was prepared ({ctx.pin[:12]} → {tx.ctx.pin[:12]}): "
                "re-run the fix against the current pin",
            )
        if not is_ancestor(session.repo, commit, tx.ctx.pin):
            raise Refused(
                "FIX-NOT-IN-PIN",
                f"{commit[:12]} is not in the reviewed history up to the pin {tx.ctx.pin[:12]}: "
                "move the pin past the fix (diff), then repeat",
            )
        event = tx.append(
            "decision_recorded",
            {
                "id": v(_I, tx.ctx.next_decision_id),
                "finding": v(_I, finding.id),
                "outcome": v(_R, "fixed"),
                "severity": v(_I, finding.severity),
                "commit": v(_I, commit),
                "evidence": v(_R, evidence),
                "by": v(_R, BY),
            },
        )
    return _recorded(event, f"{finding.id} {finding.severity}: fixed in {commit[:12]}", evidence)


def _recorded(event: dict[str, Any], summary: str, evidence: str) -> tuple[list[str], dict[str, Any]]:
    """What a recorded closure prints: its id, what it decided, its evidence."""
    data = {key: pair["value"] for key, pair in event["data"].items()}
    lines = [f"{data['id']} recorded: {summary} — by {BY}", f"evidence: {' '.join(evidence.split())}"]
    return lines, {"decision": data, "event": event["kind"]}


def _still_disputed(tx, decision_id: str) -> None:  # noqa: ANN001 — the frozen Tx shape
    """Under the lock: the closure still stands undisputed (QW-11, the
    residue of D-1): two concurrent disputes would both append, the last
    writer silently overwriting."""
    live = next((item for item in tx.ctx.decisions if item.id == decision_id), None)
    if live is None:
        raise Refused("UNKNOWN-DECISION", f"{decision_id} is not in the ledger")
    if live.state != "closed":
        raise Refused("DECISION-REVERTED", f"{decision_id} is already {live.state} — not disputable again")


def _dispute(session: Session, ns: argparse.Namespace) -> tuple[list[str], dict[str, Any]]:
    ctx = session.ctx
    decision = _decision(ctx, ns.dispute)
    reason = _text(ns.reason, "REASON-MISSING", "the reason of the dispute")
    # D4-3: the disputer is whoever contested — independent contestation is
    # the one closure value that must not be pinned to the Tech Lead.
    by = (ns.by or BY).strip() or BY  # QW F-4: whitespace-only falls back to BY
    with session.ledger.transaction("tech-lead") as tx:
        _still_disputed(tx, decision.id)
        tx.append(
            "decision_disputed",
            {"decision": v(_I, decision.id), "by": v(_R, by), "reason": v(_R, reason)},
        )
    lines = [f"dispute recorded on {decision.id} ({decision.finding}, {decision.outcome}) — {by}: {reason}"]
    return lines, {"decision": decision.id, "dispute": {"by": by, "reason": reason}}


def _still_settleable(tx, decision_id: str) -> None:  # noqa: ANN001
    """Under the lock: the dispute this settlement names still exists and
    is unsettled (QW-11): two concurrent settlements of one dispute would
    both append, the last writer silently overwriting."""
    live = next((item for item in tx.ctx.decisions if item.id == decision_id), None)
    if live is None:
        raise Refused("UNKNOWN-DECISION", f"{decision_id} is not in the ledger")
    if live.state != "disputed":
        raise Refused(
            "DECISION-REVERTED",
            f"{decision_id} is not in the disputed state anymore ({live.state}) — "
            "another command settled it first",
        )


def _settle(session: Session, ns: argparse.Namespace) -> tuple[list[str], dict[str, Any]]:
    ctx = session.ctx
    decision = _decision(ctx, ns.settle, disputed=True)
    if ns.outcome is None:
        raise Refused("OUTCOME-MISSING", "--settle names the outcome with --outcome upheld|reverted")
    # W10-5: the --outcome domain is argparse's choices — the dead
    # handler-side re-check is gone (F-5 stays true by construction).
    reference = _text(ns.reference, "REFERENCE-MISSING", "the reference of the settlement — whose word, where")
    with session.ledger.transaction("tech-lead") as tx:
        _still_settleable(tx, decision.id)
        tx.append(
            "decision_settled",
            {
                "decision": v(_I, decision.id),
                "outcome": v(_R, ns.outcome),
                "by": v(_R, BY),
                "reference": v(_R, reference),
            },
        )
    if ns.outcome == "upheld":
        lines = [f"{decision.id} settled upheld — {BY}, {reference}: the closure stands"]
    else:
        lines = [f"{decision.id} settled reverted — {BY}, {reference}: {decision.finding} is open again"]
    return lines, {"decision": decision.id, "outcome": ns.outcome, "reference": reference}


def decisions(session: Session, ns: argparse.Namespace) -> int:
    """``decisions``: the register; with an action flag, that one action."""
    ctx = session.ctx
    chosen = [name for name in ACTIONS if getattr(ns, name) is not None]
    if len(chosen) > 1:
        raise Refused("USAGE", f"one action per call — got {', '.join('--' + name for name in chosen)}")
    if not chosen:
        if any(getattr(ns, flag) is not None for flag in COMPANIONS):
            raise Refused("USAGE", "an evidence, a commit, an authority, a reason, an outcome or a reference stands only with an action")
        emit(session.json, register(ctx), *finding_lines(ctx), *closure_lines(ctx))
        return 0
    action = chosen[0]
    for flag, owners in COMPANIONS.items():
        if getattr(ns, flag) is not None and action not in owners:
            raise Refused("USAGE", f"--{flag} stands with --{' or --'.join(owners)}, not with --{action}")
    lines, document = {"refute": _refute, "accept": _accept, "fix": _fix, "dispute": _dispute, "settle": _settle}[action](session, ns)
    emit(session.json, document, *lines)
    return 0


# --- defer, undefer, reopen ---


def defer(session: Session, ns: argparse.Namespace) -> int:
    """``defer``: the zone counts as uncovered until it is undeferred; the deadline is a label."""
    ctx = session.ctx
    zone = _zone(ctx, ns.zone)
    reason = _text(ns.reason, "REASON-MISSING", "the reason of the defer")
    who = _text(ns.who, "WHO-MISSING", "who deferred the zone (--who)")
    if not _DATE.fullmatch(ns.until or ""):
        raise Refused("BAD-DATE", f"--until is a date YYYY-MM-DD — got {ns.until!r}")
    try:
        until = date.fromisoformat(ns.until)
    except ValueError:
        raise Refused("BAD-DATE", f"{ns.until!r} is not a calendar date") from None
    if until.isoformat() <= _today():
        raise Refused("DATE-PAST", f"the deadline {ns.until} is not after today ({_today()})")
    if ctx.zones[zone].defer is not None:
        raise Refused("ALREADY-DEFERRED", f"{zone} is deferred until {ctx.zones[zone].defer.until} already: undefer it first")
    with session.ledger.transaction("tech-lead") as tx:
        # in-lock re-check (D4-1): two concurrent defers would both append
        if tx.ctx.zones[zone].defer is not None:
            raise Refused("ALREADY-DEFERRED", f"{zone} was deferred while this defer was prepared")
        tx.append(
            "zone_deferred",
            {"zone": v(_I, zone), "reason": v(_R, reason), "until": v(_R, until.isoformat()), "who": v(_R, who)},
        )
    emit(
        session.json,
        {"zone": zone, "reason": reason, "until": until.isoformat(), "who": who},
        f"zone {zone} deferred until {until.isoformat()} by {who} — {reason}",
        "it counts as uncovered until it is undeferred",
    )
    return 0


def undefer(session: Session, ns: argparse.Namespace) -> int:
    """``undefer``: the defer of the zone ends."""
    ctx = session.ctx
    zone = _zone(ctx, ns.zone)
    live = ctx.zones[zone].defer
    if live is None:
        raise Refused("NO-DEFER", f"{zone} is not deferred")
    reason = _text(ns.reason, "REASON-MISSING", "the reason the defer ends")
    with session.ledger.transaction("tech-lead") as tx:
        # in-lock re-check (D4-1): a concurrent undefer may have landed
        if tx.ctx.zones[zone].defer is None:
            raise Refused("NO-DEFER", f"{zone} was undeferred while this command was prepared")
        tx.append("zone_undeferred", {"zone": v(_I, zone), "reason": v(_R, reason)})
    emit(
        session.json,
        {"zone": zone, "reason": reason, "was_deferred_until": live.until},
        f"zone {zone} undeferred (it was deferred until {live.until}) — {reason}",
    )
    return 0


def reopen(session: Session, ns: argparse.Namespace) -> int:
    """``reopen``: the credited looks of the zone stop counting."""
    ctx = session.ctx
    zone = _zone(ctx, ns.zone)
    reason = _text(ns.reason, "REASON-MISSING", "the reason of the reopen")
    from_finding = None
    if ns.from_finding is not None:
        if ns.from_finding not in ctx.findings:
            raise Refused("UNKNOWN-FINDING", f"{ns.from_finding} is not a finding of the ledger")
        from_finding = ns.from_finding
    data = {"zone": v(_I, zone), "reason": v(_R, reason)}
    if from_finding is not None:
        data["from_finding"] = v(_I, from_finding)
    with session.ledger.transaction("tech-lead") as tx:
        # in-lock re-check (D4-1): a concurrent reopen may have landed —
        # the looks must not be voided twice
        if tx.ctx.zones[zone].voided_seq != ctx.zones[zone].voided_seq:
            raise Refused("ZONE-REOPENED", f"{zone} was reopened while this command was prepared")
        tx.append("zone_reopened", data)
    note = f" — from finding {from_finding}" if from_finding else ""
    emit(
        session.json,
        {"zone": zone, "reason": reason, "from_finding": from_finding},
        f"zone {zone} reopened — {reason}{note}",
        "its credited looks stop counting: the zone is read again",
    )
    return 0

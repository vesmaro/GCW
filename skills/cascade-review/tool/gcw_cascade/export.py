"""``export`` — the masked export set, outside the reviewed tree.

Design §4.6 and §4.8: the minimum set a lost state directory is restored
from — coverage.md (the board), findings.md, decisions.md, runs.md and a
copy of ledger.json — assembled under ``<state>/exports/<export-id>/``,
scanned by the declared scanner BEFORE it becomes final (the set is built
from ledger data, which carries no secret value — a hit means unmasked
material arrived through a reported field, and ``SECRET-UNMASKED`` refuses;
the assembly is removed again, because ``exports/`` is clean or empty).
The final set is moved to ``<out>/<export-id>``; the destination must lie
outside the reviewed tree (``EXPORT-IN-TREE``).

Every rendered line is ledger data in one of four fixed shapes; the
instrument adds no prose. The exported event carries the destination and
the digest of every file.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from pathlib import Path

from gcw_cascade import Refused, emit
from gcw_cascade.ledger import Context, LedgerError, LOOKS_NEEDED, atomic_write, v
from gcw_cascade.rules import config_binding_drift

_EXPORT_ID = re.compile(r"^E-(\d+)$")


def _destination_is_ours(destination: Path, live_id: str) -> bool:
    """D4-4 fingerprint: the destination carries this ledger's exported
    ledger copy naming this exact id and destination."""
    fingerprint = destination / "ledger.json"
    if not fingerprint.is_file():
        return False
    try:
        document = json.loads(fingerprint.read_bytes().decode("utf-8"))
        committed = next(
            (event for event in document.get("events", [])
             if isinstance(event, dict) and event.get("kind") == "exported"
             and isinstance(event.get("data"), dict)
             and event["data"].get("id", {}).get("value") == live_id
             and event["data"].get("dest", {}).get("value") == str(destination)),
            None,
        )
        return committed is not None
    except (OSError, UnicodeDecodeError, ValueError):
        return False


def _next_export_id_from(exported: tuple) -> str:
    """The next free id over the COMMITTED registry (the Tx's ctx) — the
    command's own assembly on disk must not raise its own floor."""
    highest = 0
    for existing in exported:
        match = _EXPORT_ID.match(existing)
        if match:
            highest = max(highest, int(match.group(1)))
    return f"E-{highest + 1}"


def _next_export_id(ctx: Context, state: Path) -> str:
    """``E-n``, one above the highest id the LEDGER recorded (Q-2).

    Seeded from the ``exported`` events — after ``init --restore`` the
    ``exports/`` directory holds nothing, yet E-1..E-n are taken. The
    directories on disk raise the floor too: a refused export leaves its
    assembly behind, and the next export must not walk over it."""
    highest = 0
    for existing in ctx.exported:
        match = _EXPORT_ID.match(existing)
        if match:
            highest = max(highest, int(match.group(1)))
    exports = state / "exports"
    if exports.is_dir():
        for item in exports.iterdir():
            match = _EXPORT_ID.match(item.name)
            if match:
                highest = max(highest, int(match.group(1)))
    return f"E-{highest + 1}"


def _coverage(ctx: Context) -> str:
    """The board: per zone the credited clean looks per (leg, pass kind)."""
    lines = ["zone\tleg\tpass\tlooks\tneeded"]
    for name in sorted(ctx.zones):
        for (leg, kind), count in sorted(ctx.coverage(name).items()):
            lines.append(f"{name}\t{leg}\t{kind}\t{count}\t{LOOKS_NEEDED}")
    return "\n".join(lines) + "\n"


def _findings(ctx: Context) -> str:
    lines = ["id\trun\tzone\tleg\tpass\tseverity\tfile\tline\tclass\tstate\toutcome"]
    for finding in ctx.findings.values():
        state = "open" if finding.is_open else (finding.closure.state if finding.closure else "open")
        outcome = finding.closure.outcome if finding.closure else ""
        lines.append(
            f"{finding.id}\t{finding.run}\t{finding.zone}\t{finding.leg}\t{finding.pass_kind}\t"
            f"{finding.severity}\t{finding.file}\t{finding.line}\t{finding.finding_class}\t"
            f"{state}\t{outcome}"
        )
    return "\n".join(lines) + "\n"


def _decisions(ctx: Context) -> str:
    lines = ["id\tfinding\toutcome\tseverity\tauthority\tstate\tdisputes\tsettled\tevidence"]
    for closure in ctx.decisions:
        lines.append(
            f"{closure.id}\t{closure.finding}\t{closure.outcome}\t{closure.severity}\t"
            f"{closure.authority}\t{closure.state}\t{closure.disputes}\t{closure.settled}\t"
            f"{closure.evidence}"
        )
    return "\n".join(lines) + "\n"


def _runs(ctx: Context) -> str:
    lines = ["run\twave\tpass\tleg\tpack\tmodel\tstate\tresult"]
    for run in ctx.runs.values():
        lines.append(
            f"{run.id}\t{run.wave}\t{run.pass_kind}\t{run.leg}\t{run.pack}\t{run.model}\t"
            f"{'open' if run.is_open else 'closed'}\t{run.result}"
        )
    return "\n".join(lines) + "\n"


def export(session, ns) -> int:  # noqa: ANN001 — the frozen Handler shape
    """The handler of ``export``; returns the exit code."""
    ctx = session.ctx
    out = getattr(ns, "out", None)
    if out is None:
        raise Refused("USAGE", "export needs --out DIR")
    out = Path(out)
    state = session.state
    # cli keeps toplevel unset for the ledger-only commands; export still
    # needs the reviewed tree it must stay outside of, so it resolves the
    # repository itself — --repo when given, the working directory otherwise.
    toplevel = session.toplevel
    if toplevel is None:
        from gcw_cascade.gitutil import toplevel as resolve_toplevel

        try:
            toplevel = resolve_toplevel(session.repo)
        except Exception:
            toplevel = None
    if toplevel is None:
        # Never silently (Q4-7 extends Q-7): whether --repo was given or
        # not, an unresolvable tree means the EXPORT-IN-TREE guard cannot
        # run — the set would land unchecked.
        raise Refused(
            "NOT-A-REPO",
            "export checks --out against the reviewed tree: run inside the "
            "repository or pass a --repo that resolves",
        )
    resolved_out = Path(os.path.realpath(out))
    resolved_repo = Path(os.path.realpath(toplevel))
    if resolved_out == resolved_repo or resolved_repo in resolved_out.parents:
        raise Refused(
            "EXPORT-IN-TREE",
            f"{out} lies inside the reviewed tree {toplevel} — export outside it",
        )

    export_id = _next_export_id(session.ctx, state)
    assembly = state / "exports" / export_id
    assembly.mkdir(parents=True, exist_ok=True)
    # The set lives here permanently — it is what `init --restore` reads;
    atomic_write(assembly / "coverage.md", _coverage(ctx).encode("utf-8"))
    atomic_write(assembly / "findings.md", _findings(ctx).encode("utf-8"))
    atomic_write(assembly / "decisions.md", _decisions(ctx).encode("utf-8"))
    atomic_write(assembly / "runs.md", _runs(ctx).encode("utf-8"))
    atomic_write(assembly / "ledger.json", (state / "ledger.json").read_bytes())
    # QA F-3: the rules ride in the set — restore reads them (the export
    # directory is `init --restore`'s default rules source). Only a
    # rules-less context skips this, and that export refuses below anyway.
    if ctx.rules is not None:
        atomic_write(assembly / "rules.toml", (state / "rules.toml").read_bytes())

    # The secret check over the assembled set, BEFORE it is final: a hit
    # means unmasked material arrived through a reported field.
    from gcw_cascade import secrets as secrets_module  # lane A1, frozen signature

    files = {
        name: _digest((assembly / name).read_bytes())
        for name in ("coverage.md", "findings.md", "decisions.md", "runs.md", "ledger.json")
    }
    if ctx.rules is not None:
        files["rules.toml"] = _digest((assembly / "rules.toml").read_bytes())

    scanner = ctx.rules.secrets if ctx.rules is not None else None
    if scanner is None:
        shutil.rmtree(assembly, ignore_errors=True)
        raise Refused(
            "SECRET-SCANNER",
            "the rules file declares no secret scanner — export refuses, fail closed",
        )
    drift = config_binding_drift(scanner, ctx.scanner_config_sha256)
    if drift:
        shutil.rmtree(assembly, ignore_errors=True)
        raise Refused("SECRET-SCANNER", f"{drift} — the config binding moved; re-run init")
    try:
        hits = list(secrets_module.scan(scanner, assembly))
    except Exception:
        shutil.rmtree(assembly, ignore_errors=True)
        raise
    if hits:
        shutil.rmtree(assembly, ignore_errors=True)
        first = hits[0]
        raise Refused(
            "SECRET-UNMASKED",
            f"{first.file}:{first.line} rule {first.rule} — unmasked material does not export",
        )

    live_id = export_id
    destination = out / live_id
    try:
        with session.ledger.transaction("tech-lead") as tx:
            # S5-5: the id is RECOMPUTED inside the transaction from the
            # state the lock sees — a concurrent winner raising the floor
            # makes this loser pick the next free id instead of colliding.
            # D4-4/S5-5 in-lock: walk the ids past any destination this
            # instrument did not create (fingerprint = our exported ledger
            # copy naming this exact destination); owned destinations may
            # be replaced, foreign ones are never touched.
            live_id = _next_export_id_from(tx.ctx.exported)
            destination = out / live_id
            while destination.exists() and not _destination_is_ours(destination, live_id):
                live_id = f"E-{int(live_id[2:]) + 1}"
                destination = out / live_id
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                shutil.rmtree(destination)
            shutil.copytree(assembly, destination)
            tx.append(
                "exported",
                {
                    "id": v("instrument", live_id),
                    "dest": v("instrument", str(destination)),
                    "files": v("instrument", files),
                    "secrets": v("instrument", "clean"),
                },
            )
    except LedgerError as exc:
        # Ownership guard: clean OUR paths only when the id never landed.
        # One ledger read serves both predicates (Q8-2).
        committed_ids = set()
        try:
            committed_ids = set(session.ledger.read().exported)
        except Exception:
            committed_ids = set()
        if export_id not in committed_ids and live_id not in committed_ids:
            shutil.rmtree(assembly, ignore_errors=True)
            shutil.rmtree(destination, ignore_errors=True)
        if exc.code == "SCHEMA" and "already in the ledger" in exc.detail:
            raise Refused(
                "ID-COLLISION",
                "another export recorded the same id first: re-run, the next id is free",
            ) from None
        raise
    lines = [f"export {live_id} at {destination}"]
    lines += [f"  {name} {digest[:19]}" for name, digest in files.items()]
    emit(session.json, {"export": live_id, "dest": str(destination)}, *lines)
    return 0


def _digest(payload: bytes) -> str:
    return "sha256:" + hashlib.sha256(payload).hexdigest()

"""Pin moves: ``init`` sets the first pin, ``diff`` moves it.

Design section 4.3, contract section 3.2 ("Финальность по зонам").

``init`` creates the ledger: the pin, the rules file (the only way a file of
the reviewed repository is imported is an explicit ``--rules``; without it
the skeleton is written and ``RULES-DRAFT`` is the answer), the zone table
and the perimeter the Tech Lead confirms — zones, lines, each exclusion class
with its file count, packs, analyzers, the web-facing classes, the scanner.

``diff`` is idempotent, reads the two pins through ``--no-renames`` (a moved
file is a delete and an add, so both zones it touches are named), refuses
while runs are open, refuses a rules file that no longer matches the ledger
unless ``--rules`` is given, and refuses an emptied zone that has no reason.
A change in a production zone opens the test zone of the same package: the
fix may touch its tests. Both zones of a rename open.

Nothing here looks at a working tree: the old pin is the ledger's table, the
new one is read from the object database.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from gcw_cascade import Refused, count, emit
from gcw_cascade.primitives import home_ambiguous
from gcw_cascade.gitutil import rev_parse
from gcw_cascade.ledger import EMPTY_ZONE_HASH, SCHEMA, ZoneView, atomic_write, open_ledger, v
from gcw_cascade.rules import Rules, load_rules, write_skeleton
from gcw_cascade.secrets import SecretsError
from gcw_cascade.secrets import version as scanner_version
from gcw_cascade.zones import ONE, PRODUCTION, Zone, is_test_zone, read_table, test_zone

if TYPE_CHECKING:  # the command line imports this module lazily
    import argparse

    from gcw_cascade.cli import Session

_I = "instrument"


def _real(path: Path) -> Path:
    return Path(os.path.realpath(path))


def pack_problems(zones: dict[str, Zone], rules: Rules, *, at_init: bool) -> tuple[list[str], list[str]]:
    """Why the packs do not cover the table, and the zones the packs name that are not there.

    Problems ([] when every non-empty zone is in exactly one pack): a
    non-empty zone in no pack, a zone in two packs, and — at init, where a
    name that is not a zone is a typo — a pack naming a zone of no table.
    At a pin move such a name is only stale: a package may leave and come
    back, and its pack is declared before it does.
    """
    where: dict[str, list[str]] = {}
    problems: list[str] = []
    stale: list[str] = []
    for pack in rules.packs:
        for name in pack.zones:
            if name not in zones:
                stale.append(f"{name} (pack {pack.name})")
            where.setdefault(name, []).append(pack.name)
    for name, zone in zones.items():
        packs = where.get(name, [])
        if len(packs) > 1:
            problems.append(f"zone {name} is in {len(packs)} packs: {', '.join(packs)}")
        elif not packs and not zone.empty:
            problems.append(f"zone {name} ({len(zone.files)} files) is in no pack")
    if at_init and stale:
        problems.append("packs name zones that are not in the table: " + ", ".join(stale))
    return problems, stale


# --- init ---


def _config_outside_tree(rules: Rules, session: Session) -> None:
    """SEC S4-2, shared by every rules install site (init, diff --rules,
    init --restore): a scanner config inside the reviewed tree is
    attacker-authorable and silently neuters the secret boundary."""
    if rules.secrets is None or rules.secrets.config is None:
        return
    config_real = Path(os.path.realpath(rules.secrets.config))
    repo_real = Path(os.path.realpath(session.repo))
    if config_real == repo_real or repo_real in config_real.parents:
        raise Refused(
            "STATE-IN-TREE",
            f"the scanner config {rules.secrets.config} is inside the reviewed tree "
            f"{session.repo}: the config must live outside it",
        )


def _guard(session: Session) -> None:
    """The refusals every init makes before it reads anything: where the ledger would live."""
    if not session.state_explicit and home_ambiguous():
        raise Refused(
            "HOME-AMBIGUOUS",
            "inside a distrobox or toolbox the home is ambiguous: pass --state with the state directory of the host home",
        )
    root = _real(session.toplevel)
    if _real(session.state).is_relative_to(root):
        raise Refused(
            "STATE-IN-TREE",
            f"the state directory {session.state} is inside the reviewed tree {root}: the ledger must live outside it",
        )
    if (session.state / "ledger.json").exists():
        raise Refused("LEDGER-EXISTS", f"a ledger already exists at {session.state / 'ledger.json'}")


def _rules_for_init(session: Session, ns: argparse.Namespace) -> tuple[Rules, bytes, str]:
    """The rules to install, their bytes, and where they come from (``repo`` | ``tl``)."""
    installed = session.state / "rules.toml"
    if ns.rules is not None:
        source = Path(ns.rules)
        rules = load_rules(source)  # RULES-MISSING, RULES-DRAFT, RULES-INVALID, ...
        origin = "repo" if _real(source).is_relative_to(_real(session.toplevel)) else "tl"
        return rules, source.read_bytes(), origin
    if installed.exists():
        return load_rules(installed), installed.read_bytes(), "tl"
    session.state.mkdir(mode=0o700, parents=True, exist_ok=True)
    write_skeleton(installed)
    raise Refused(
        "RULES-DRAFT",
        f"the skeleton is written to {installed}: edit it, then repeat init --rules {installed}",
    )


def _scanner(rules: Rules) -> dict[str, Any]:
    if rules.secrets is None:
        return {"declared": False}
    record: dict[str, Any] = {"declared": True, "config_sha256": rules.secrets.config_sha256, "version": ""}
    try:
        record["version"] = scanner_version(rules.secrets)
    except SecretsError as exc:  # init does not refuse: close does (SECRET-SCANNER)
        record["problem"] = exc.detail
    return record


def perimeter_document(table, rules: Rules, pin: str, origin: str, max_open: int, state: Path) -> dict[str, Any]:
    return {
        "ledger": str(state / "ledger.json"),
        "pin": pin,
        "rules": {"path": str(state / "rules.toml"), "origin": origin, "sha256": rules.sha256},
        "files": table.files,
        "lines": table.lines,
        "zones": [
            {
                "name": zone.name,
                "title": zone.title,
                "kind": zone.kind,
                "files": len(zone.files),
                "lines": zone.lines,
                "web_facing": zone.web_facing,
            }
            for zone in table.zones.values()
        ],
        "excluded": {name: len(files) for name, files in table.excluded.items()},
        "packs": [{"name": pack.name, "zones": list(pack.zones), "web_facing": pack.web_facing} for pack in rules.packs],
        "web_facing_classes": [klass.name for klass in rules.classes if klass.web_facing],
        "analyzers": [analyzer.name for analyzer in rules.analyzers],
        "scanner": _scanner(rules),
        "max_open": max_open,
    }


def perimeter_lines(view: dict[str, Any]) -> list[str]:
    zones = view["zones"]
    counted = sum(1 for zone in zones if zone["files"])
    out = [
        f"ledger {view['ledger']}",
        f"pin {view['pin']}   rules {view['rules']['origin']} {view['rules']['sha256'][:19]}…   {view['rules']['path']}",
        f"zones {len(zones)} ({counted} non-empty)   files {view['files']}   lines {view['lines']}",
    ]
    out += [f"  {zone['name']:<26}{zone['files']} files  {zone['lines']} lines" for zone in zones]
    out.append("excluded classes: none" if not view["excluded"] else "excluded classes:")
    out += [f"  {name}  {number} files" for name, number in view["excluded"].items()]
    out.append("packs:")
    out += [f"  {pack['name']}{'' if not pack['web_facing'] else ' (web-facing)'}  {', '.join(pack['zones'])}" for pack in view["packs"]]
    out.append("web-facing classes: " + (", ".join(view["web_facing_classes"]) or "none"))
    out.append("analyzers: " + (", ".join(view["analyzers"]) or "none declared"))
    scanner = view["scanner"]
    if not scanner["declared"]:
        out.append("scanner: none declared — close will refuse SECRET-SCANNER")
    elif scanner.get("problem"):
        out.append(f"scanner: declared but does not answer ({scanner['problem']}) — close will refuse SECRET-SCANNER")
    else:
        out.append(f"scanner: {scanner['version']}   config {scanner['config_sha256'] or 'none'}")
    out.append(f"max open runs {view['max_open']}")
    return out


def init_(session: Session, ns: argparse.Namespace) -> int:
    """``init``: create the ledger — the pin, the rules, the zone table, the perimeter."""
    if ns.restore is not None:
        return _restore(session, ns)
    _guard(session)
    rules, payload, origin = _rules_for_init(session, ns)
    _config_outside_tree(rules, session)  # SEC S4-2
    if ns.max_open is not None and ns.max_open < 1:
        raise Refused("USAGE", "--max-open must be at least 1")
    pin = rev_parse(session.repo, ns.pin or "HEAD")
    table = read_table(rules, session.repo, pin)
    problems, _ = pack_problems(table.zones, rules, at_init=True)
    if problems:
        raise Refused("PACK-COVERAGE", "; ".join(problems))
    max_open = ns.max_open if ns.max_open is not None else rules.limits.max_open
    ledger = open_ledger(session.state, tool=session.tool, create=True, command="init")
    # F-11 (QW-12 mirror): the rules bytes land BEFORE the create — a
    # failure between create and write bricks the new state dir
    # (init refuses LEDGER-EXISTS). The compensator unlinks them if the
    # create fails, so a losing init leaves nothing.
    atomic_write(session.state / "rules.toml", payload)
    data = {
        "schema": v(_I, SCHEMA),
        "pin": v(_I, pin),
        "rules_sha256": v(_I, rules.sha256),
        "rules_origin": v(_I, origin),
        "zones": v(_I, table.hashes()),
        "zones_non_empty_at_init": v(_I, sorted(name for name, zone in table.zones.items() if not zone.empty)),
        "analyzers": v(_I, [analyzer.name for analyzer in rules.analyzers]),
        "scanner_config_sha256": v(_I, rules.secrets.config_sha256 if rules.secrets is not None else ""),
        "max_open": v(_I, max_open),
    }
    if ns.backup_dir is not None:
        data["backup_dir"] = v(_I, str(Path(ns.backup_dir).absolute()))
    try:
        ledger.create(session.tool, data)  # the in-lock LEDGER-EXISTS check runs here
    except BaseException:
        session.state.joinpath("rules.toml").unlink(missing_ok=True)
        raise
    view = perimeter_document(table, rules, pin, origin, max_open, session.state)
    emit(session.json, view, *perimeter_lines(view))
    return 0


def _restore(session: Session, ns: argparse.Namespace) -> int:
    """``init --restore DIR``: a ledger from an export, its chain and the instrument digest verified."""
    source = Path(ns.restore)
    exported = source / "ledger.json"
    try:
        document = json.loads(exported.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        raise Refused("EXPORT-INVALID", f"{exported} is not one JSON document") from None
    events = document.get("events", []) if isinstance(document, dict) else []
    first = next((event for event in events if isinstance(event, dict) and event.get("kind") == "ledger_init"), None)
    try:
        recorded = first["data"]["rules_sha256"]["value"]
    except (TypeError, KeyError):  # no ledger_init: the chain check below refuses it anyway
        recorded = ""
    path = Path(ns.rules) if ns.rules is not None else source / "rules.toml"
    rules = load_rules(path)
    _config_outside_tree(rules, session)  # SEC S4-2: every install site
    if rules.sha256 != recorded:
        raise Refused(
            "RULES-MISMATCH",
            f"{path} hashes to {rules.sha256}; the ledger of the export was written under {recorded}",
        )
    _guard(session)
    ledger = open_ledger(session.state, tool=session.tool, create=True, command="init")
    installed = session.state / "rules.toml"
    # Written before the install: the state the install derives reads the rules
    # from the state directory. A refused install takes the file back with it.
    atomic_write(installed, path.read_bytes())
    try:
        ctx = ledger.install(
            document,
            restored={
                "from_export": v(_I, str(source.absolute())),
                "chain_valid": v(_I, True),
                "tool_digest_valid": v(_I, True),
                "last_seq": v(_I, len(document["events"])),
            },
        )
    except BaseException:
        installed.unlink(missing_ok=True)
        raise
    document = {
        "ledger": str(ledger.path),
        "from_export": str(source.absolute()),
        "chain_valid": True,
        "tool_digest_valid": True,
        "pin": ctx.pin,
        "zones": len(ctx.zones),
        "last_seq": ctx.last_seq,
    }
    emit(
        session.json,
        document,
        f"ledger restored from {source.absolute()} to {ledger.path}",
        f"chain valid, instrument digest valid   pin {ctx.pin}   zones {len(ctx.zones)}   last event {ctx.last_seq}",
    )
    return 0


# --- diff ---


@dataclass(frozen=True)
class Move:
    """What changes between the pin of the ledger and the pin asked for."""

    changed: dict[str, str]  # zone -> its file-list hash at the new pin (a new zone included)
    emptied: tuple[str, ...]  # non-empty before, absent or empty now: each needs a reason
    removed: tuple[str, ...]  # absent now and empty before, or no longer produced by the rules
    opened_tests: tuple[str, ...]  # the test zones of the packages whose production zone changed


def _producible(name: str, rules: Rules) -> bool:
    """Whether the rules can still give a zone of this name."""
    if is_test_zone(name):
        return any(klass.group == "directory" and klass.test for klass in rules.classes)
    if any(klass.group == ONE and klass.name == name for klass in rules.classes):
        return True
    return any(klass.group == "directory" for klass in rules.classes)


def plan(old: dict[str, ZoneView], new: dict[str, Zone], rules: Rules, rules_changed: bool) -> Move:
    """The move from the ledger's table ``old`` to the table ``new`` at the pin asked for."""
    changed = {name: zone.hash for name, zone in new.items() if name not in old or old[name].hash != zone.hash}
    emptied: list[str] = []
    removed: list[str] = []
    for name in sorted(old):
        if name in new:
            if not old[name].empty and new[name].empty:
                emptied.append(name)
        elif old[name].empty or (rules_changed and not _producible(name, rules)):
            removed.append(name)
        else:
            emptied.append(name)
    opened: list[str] = []
    for name in changed:
        if new[name].kind == PRODUCTION and test_zone(name) in new:
            opened.append(test_zone(name))
    return Move(changed, tuple(emptied), tuple(removed), tuple(opened))


def _reasons(items: list[str], zones: dict[str, Any]) -> dict[str, str]:
    """``--reason "ZONE: why"`` -> zone -> why. A zone name is matched whole, whatever it holds."""
    out: dict[str, str] = {}
    for item in items:
        zone = next((name for name in sorted(zones, key=len, reverse=True) if item.startswith(name + ":")), "")
        why = item[len(zone) + 1 :].strip() if zone else ""
        if not zone or not why:
            raise Refused("USAGE", f'--reason is "ZONE: why", the zone being one that emptied — got {item!r}')
        if zone in out:
            raise Refused("USAGE", f"two reasons are given for {zone}")
        out[zone] = why
    return out


def diff(session: Session, ns: argparse.Namespace) -> int:
    """``diff``: move the pin to ``--to`` (default HEAD); the zones that changed are read again."""
    ctx = session.ctx
    installed = session.state / "rules.toml"
    if ns.rules is not None:
        source = Path(ns.rules)
        rules, payload = load_rules(source), source.read_bytes()
        _config_outside_tree(rules, session)  # SEC S4-2: every install site
    else:
        if ctx.rules_problem:
            code, _, detail = ctx.rules_problem.partition(": ")
            raise Refused(code if detail else "RULES-CHANGED", detail or code)
        rules, payload = ctx.rules, installed.read_bytes()
    open_runs = ctx.open_runs()
    if open_runs:
        raise Refused("RUNS-OPEN", "close or abort these runs first: " + ", ".join(run.id for run in open_runs))
    to = rev_parse(session.repo, ns.to or "HEAD")
    if to == ctx.pin and rules.sha256 == ctx.rules_sha256:
        emit(session.json, {"pin": to, "moved": False}, f"pin {to} is the pin already: nothing to do")
        return 0
    table = read_table(rules, session.repo, to)
    problems, stale = pack_problems(table.zones, rules, at_init=False)
    if problems:
        raise Refused("PACK-COVERAGE", "; ".join(problems) + " — declare the pack of the new zones in the rules file and pass --rules")
    move = plan(ctx.zones, table.zones, rules, rules.sha256 != ctx.rules_sha256)
    reasons = _reasons(ns.reason, {**ctx.zones, **table.zones})
    stray = sorted(set(reasons) - set(move.emptied))
    if stray:
        raise Refused("REASON-UNUSED", f"a reason is given for zones that did not empty: {', '.join(stray)}")
    missing = [name for name in move.emptied if name not in reasons]
    if missing:
        raise Refused(
            "EMPTIED-REASON",
            f"these zones emptied at {to[:12]} — each needs --reason \"ZONE: why\": {', '.join(missing)}",
        )
    rules_changed = rules.sha256 != ctx.rules_sha256
    with session.ledger.transaction("tech-lead") as tx:
        # Three predicates re-checked inside the lock (design F-3/Q-3/D-8):
        # the runs still open, the pin where it was planned, the rules as
        # they were planned against. A concurrent writer changes any of
        # the three and this move refuses instead of recording a false
        # from-pin on the chain.
        still_open = tx.ctx.open_runs()
        if still_open:
            raise Refused("RUNS-OPEN", "close or abort these runs first: " + ", ".join(run.id for run in still_open))
        if tx.ctx.pin != ctx.pin:
            raise Refused(
                "PIN-MOVED",
                f"the pin moved while the move was planned ({ctx.pin[:12]} → {tx.ctx.pin[:12]}): "
                "re-run diff against the current pin",
            )
        if tx.ctx.rules is None or ctx.rules is None or tx.ctx.rules.sha256 != ctx.rules.sha256:
            raise Refused(
                "RULES-CHANGED",
                tx.ctx.rules_problem
                or "the rules file changed while the move was planned: re-run diff",
            )
        # QW-12: the event is appended in-memory FIRST — a disk-full on the
        # rules write must not brick the ledger (RULES-CHANGED until a
        # manual diff --rules). The bytes land right after the transaction.
        tx.append(
            "pin_moved",
            {
                "from": v(_I, ctx.pin),
                "to": v(_I, to),
                "changed": v(_I, move.changed),
                "opened_test_zones": v(_I, list(move.opened_tests)),
                "emptied": v(_I, [{"zone": name, "reason": v("reported", reasons[name])} for name in move.emptied]),
                "rules_sha256": v(_I, rules.sha256),
                **({"removed": v(_I, list(move.removed))} if move.removed else {}),
            },
        )
    if rules_changed:  # after the transaction: the chain carries the new hash first
        atomic_write(installed, payload)
    kept = [name for name, zone in ctx.zones.items() if name in table.zones and table.zones[name].hash == zone.hash]
    view = {
        "from": ctx.pin,
        "to": to,
        "rules_sha256": rules.sha256,
        "rules_changed": rules_changed,
        "changed": move.changed,
        "opened_test_zones": list(move.opened_tests),
        "emptied": list(move.emptied),
        "removed": list(move.removed),
        "unchanged": sorted(kept),
        "stale_pack_zones": stale,
    }
    emit(session.json, view, *move_lines(view, table))
    return 0


def move_lines(view: dict[str, Any], table) -> list[str]:
    rules = f"rules {view['rules_sha256'][:19]}…" + (" (changed)" if view["rules_changed"] else "")
    out = [f"pin {view['from'][:12]} → {view['to'][:12]}   {rules}"]
    out.append(f"changed zones ({len(view['changed'])}):" if view["changed"] else "changed zones: none")
    for name, digest in view["changed"].items():
        zone = table.zones[name]
        out.append(f"  {name}   {digest[:19]}…   ({count(len(zone.files), 'file')}, {count(zone.lines, 'line')})")
    out.append("opened test zones: none" if not view["opened_test_zones"] else "opened test zones — the fix may touch the tests of the package:")
    out += [f"  {name}" for name in view["opened_test_zones"]]
    out.append("emptied zones: none" if not view["emptied"] else "emptied zones:")
    out += [f"  {name}" for name in view["emptied"]]
    if view["removed"]:
        out.append("left the table (empty before, or the rules no longer produce them): " + ", ".join(view["removed"]))
    out.append(f"unchanged zones: {len(view['unchanged'])} — their credited looks stand")
    if view["stale_pack_zones"]:
        out.append("packs name zones that are not at the pin: " + ", ".join(view["stale_pack_zones"]))
    return out

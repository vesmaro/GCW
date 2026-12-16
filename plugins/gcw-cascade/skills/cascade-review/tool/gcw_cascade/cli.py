"""The command line of gcw-cascade — the dispatch table (design section 4.3).

    python3 -I -B <skill>/tool/gcw_cascade.py [--repo DIR] [--state DIR] [--json] SUBCOMMAND …

Global options stand before the subcommand. ``--help`` and ``--version`` work
on the entry and on every subcommand. Exit codes: 0 — success or ``CLEAN``;
1 — refusal or ``NO VERDICT``; 2 — usage error (and ``NOT-BUILT`` for a
subcommand whose module is not on this branch). A flag says HOW, a subcommand
says WHAT; there are no aliases (CR-039). Every accepted run ends with one line
``state <path>``.

Handlers are imported lazily, by ``(module, function)`` of COMMANDS: the
branch of one lane stands alone without the modules of the other. Lane A2's
modules are runs_open, runs_close, attest, probe, export.
"""

from __future__ import annotations

import argparse
import importlib
import os
import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from gcw_cascade import CascadeError, Refused, __version__, emit
from gcw_cascade.gitutil import toplevel
from gcw_cascade.ledger import (
    LEGS,
    PASSES,
    Context,
    Ledger,
    ToolIdentity,
    open_ledger,
    tool_identity,
)
from gcw_cascade.rules import Rules, load_rules

#: subcommand -> (module under gcw_cascade, handler function)
COMMANDS: dict[str, tuple[str, str]] = {
    "zones": ("zones", "zones"),
    "init": ("diff", "init_"),
    "open": ("runs_open", "open_"),
    "close": ("runs_close", "close"),
    "attest": ("attest", "attest"),
    "status": ("status", "status"),
    "diff": ("diff", "diff"),
    "verdict": ("verdict", "verdict"),
    "decisions": ("decisions", "decisions"),
    "probe": ("probe", "probe"),
    "defer": ("decisions", "defer"),
    "undefer": ("decisions", "undefer"),
    "reopen": ("decisions", "reopen"),
    "export": ("export", "export"),
}

#: The modules of lane A2: absent on the branch of lane A1, NOT-BUILT there.
LANE_A2 = frozenset({"runs_open", "runs_close", "attest", "probe", "export"})

#: Subcommands that read the ledger only. They still resolve the repository
#: when no explicit --state is given — the default state path is derived
#: from the repository's name — so "ledger only" means "no working-tree
#: reads", never "no repository at all" (Q-8).
LEDGER_ONLY = frozenset({"decisions", "defer", "undefer", "reopen", "export"})

Handler = Callable[["Session", argparse.Namespace], int]  # returns the exit code


@dataclass
class Session:
    """What every handler receives."""

    repo: Path
    state: Path
    ledger: Ledger | None  # None before init, and for `zones` given both --pin and --rules
    ctx: Context | None
    rules: Rules | None
    tool: ToolIdentity | None = None
    toplevel: Path | None = None
    json: bool = False
    state_explicit: bool = False


def _version_text() -> str:
    return f"gcw-cascade {__version__}\npython {sys.version.split()[0]} {sys.executable}"


class _Version(argparse.Action):
    """``--version``: the instrument and the interpreter that runs it, on two lines."""

    def __init__(self, option_strings: Sequence[str], dest: str, **kwargs: Any) -> None:
        super().__init__(option_strings, dest, nargs=0, default=argparse.SUPPRESS, **kwargs)

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        ns: argparse.Namespace,
        values: Any,
        option_string: str | None = None,
    ) -> None:
        print(_version_text())
        parser.exit()


def _version(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--version",
        action=_Version,
        help="show the version of the instrument and of its interpreter",
    )


def build_parser() -> argparse.ArgumentParser:
    """The whole command line: global options, then one subcommand."""
    parser = argparse.ArgumentParser(
        prog="gcw-cascade",
        description=(
            "Instrument of the whole-project cascade review: a coverage ledger, "
            "the zone table, the fail-closed verdict. Step 1: zcode only; every "
            "verdict is TRIAL, not a releasing verdict."
        ),
        epilog=(
            "Exit codes: 0 success or CLEAN; 1 refusal or NO VERDICT; 2 usage error. "
            "Every accepted run ends with the line 'state <path>'."
        ),
    )
    parser.add_argument(
        "--repo", type=Path, metavar="DIR", help="the reviewed repository (default: the working directory)"
    )
    parser.add_argument(
        "--state",
        type=Path,
        metavar="DIR",
        help="the state directory of this project (default: the state root and the project slug; "
        "required by init inside a container)",
    )
    parser.add_argument("--json", action="store_true", help="print one JSON document instead of text")
    _version(parser)
    sub = parser.add_subparsers(dest="command", metavar="SUBCOMMAND", required=True)

    def command(name: str, text: str) -> argparse.ArgumentParser:
        step = sub.add_parser(
            name,
            help=text,
            description=text,
            epilog="Every accepted run ends with the line 'state <path>'; in --json mode the "
            "document is everything the command prints before that line.",
        )
        _version(step)
        return step

    step = command("zones", "the zone table of a commit: zones, files, lines")
    step.add_argument("--pin", metavar="SHA", help="the commit to read (default: the ledger's pin)")
    step.add_argument("--rules", type=Path, metavar="FILE", help="the rules file (default: the ledger's)")
    step.add_argument(
        "--format", choices=("text", "json", "prototype"), default="text", help="output form (default: text)"
    )

    step = command("init", "create the ledger: the pin, the rules, the zone table, the perimeter")
    step.add_argument("--pin", metavar="SHA", help="the first pin (default: HEAD)")
    step.add_argument("--rules", type=Path, metavar="FILE", help="the rules file (the only way a repository file is imported)")
    step.add_argument("--restore", type=Path, metavar="DIR", help="install a ledger from an export directory")
    step.add_argument("--backup-dir", type=Path, metavar="DIR", help="a copy of the ledger is refreshed after every close")
    step.add_argument("--max-open", type=int, metavar="N", help="cap on open runs (default: the rules file's)")

    step = command("open", "open a run: one leg, one pass kind, one zone pack, its own worktree")
    step.add_argument("--wave", type=int, metavar="N", help="the wave of the run")
    step.add_argument("--pass", choices=list(PASSES), help="the pass kind")
    step.add_argument("--leg", choices=list(LEGS), help="the specialist")
    step.add_argument("--pack", metavar="ID", help="the zone pack of the rules file")
    step.add_argument("--model", metavar="NAME", help="the model of the look (recorded as reported)")
    step.add_argument("--resume", metavar="RUN", help="continue an interrupted run")
    step.add_argument("--consent", metavar="REF", help="reference of the owner's word (the first run)")

    step = command("close", "close a run: check it, credit what it read, record its findings")
    step.add_argument("--run", metavar="RUN", help="the run to close")
    step.add_argument("--abort", action="store_true", help="end the run without credit; its findings stay open")

    step = command("attest", "the control probe of a run, written by the instrument")
    step.add_argument("--run", metavar="RUN", help="the run that calls it")

    step = command("status", "the coverage table and the board")
    step.add_argument("--zone", metavar="Z", help="one zone in detail")

    step = command("diff", "move the pin: the zones that changed are read again")
    step.add_argument("--to", metavar="SHA", help="the new pin (default: HEAD)")
    step.add_argument("--rules", type=Path, metavar="FILE", help="a new rules file")
    step.add_argument(
        "--reason",
        action="append",
        default=[],
        metavar="ZONE: why",
        help="one per zone that emptied (repeatable)",
    )

    command("verdict", "CLEAN only when the seven conditions hold; else NO VERDICT with every reason")

    step = command("decisions", "the register of closures; close, dispute or settle one")
    step.add_argument("--refute", metavar="F-n", help="refute a finding")
    step.add_argument("--accept", metavar="F-n", help="accept the risk of a finding")
    step.add_argument("--fix", metavar="F-n", help="record that a finding was true and is fixed")
    step.add_argument("--commit", metavar="SHA", help="the commit of a fix; it must lie in the history of the pin")
    step.add_argument("--authority", choices=("owner", "archcom", "tech-lead"), help="who accepts the risk")
    step.add_argument("--evidence", metavar="TEXT", help="the evidence of a refutation or an acceptance")
    step.add_argument("--dispute", metavar="D-n", help="contest a closure")
    step.add_argument("--by", metavar="NAME", help="who disputes the closure (default: the Tech Lead)")
    step.add_argument("--reason", metavar="TEXT", help="why a closure is contested")
    step.add_argument("--settle", metavar="D-n", help="settle a dispute")
    step.add_argument("--outcome", choices=("upheld", "reverted"), help="the settlement of a dispute")
    step.add_argument("--reference", metavar="TEXT", help="the reference of a settlement")

    step = command("probe", "run the declared analyzers over the pinned tree")
    step.add_argument("--wave", type=int, metavar="N", help="the wave of the probe")
    step.add_argument("--analyzer", metavar="NAME", help="one declared analyzer (default: all)")

    step = command("defer", "defer a zone: it counts as uncovered until it is undeferred; the deadline is a label")
    step.add_argument("--zone", metavar="Z", help="the zone")
    step.add_argument("--reason", metavar="TEXT", help="why the zone is deferred")
    step.add_argument("--until", metavar="DATE", help="the deadline, YYYY-MM-DD")
    step.add_argument("--who", metavar="NAME", help="who deferred the zone")

    step = command("undefer", "end the defer of a zone")
    step.add_argument("--zone", metavar="Z", help="the zone")
    step.add_argument("--reason", metavar="TEXT", help="why the defer ends")

    step = command("reopen", "the credited looks of a zone stop counting")
    step.add_argument("--zone", metavar="Z", help="the zone")
    step.add_argument("--reason", metavar="TEXT", help="why the zone is reopened")
    step.add_argument("--from-finding", metavar="F-n", help="the finding that reopened it")

    step = command("export", "the masked export set, outside the reviewed tree")
    step.add_argument("--out", type=Path, metavar="DIR", help="the destination directory")
    return parser


# home_ambiguous and the hostile-safe rendering pair live in the leaf
# module (design F-6); the CLI re-exports the names its readers import
# from here — ``_neutralize`` keeps its historical name for the wave-A
# pins and its own callers.
from gcw_cascade.primitives import home_ambiguous  # noqa: E402, F401
from gcw_cascade.primitives import neutralize as _neutralize  # noqa: E402, F401


def default_state(repo: Path) -> Path:
    """``<state root>/gcw-cascade/<project slug>``; the root is XDG_STATE_HOME."""
    root = Path(os.environ.get("XDG_STATE_HOME") or (Path.home() / ".local/state"))
    if not root.is_absolute():
        root = Path.home() / ".local/state"
    slug = re.sub(r"[^A-Za-z0-9._-]", "-", repo.name) or "project"
    if slug in (".", ".."):  # S4-5: a repo named "." or ".." resolves one level up
        slug = "project"
    return root / "gcw-cascade" / slug


def _session(ns: argparse.Namespace, tool: ToolIdentity) -> Session:
    """Resolve the repository and the state, open the ledger the command needs."""
    repo = Path(ns.repo) if ns.repo else Path.cwd()
    explicit = ns.state is not None
    # The repository is resolved only where it is needed: for the default
    # state path, and for every subcommand that reads the tree.
    # `zones` with both --pin and --rules reads the object database of the
    # repository alone: with --state given it consults no working tree, so it
    # never asks for the root of one. It is then safe on a checkout that must
    # not be touched beyond its objects.
    standalone = ns.command == "zones" and bool(ns.pin) and bool(ns.rules)
    root = None if (explicit and (ns.command in LEDGER_ONLY or standalone)) else toplevel(repo)
    state = Path(ns.state).absolute() if explicit else default_state(root)
    session = Session(
        repo=repo,
        state=state,
        ledger=None,
        ctx=None,
        rules=None,
        tool=tool,
        toplevel=root,
        json=ns.json,
        state_explicit=explicit,
    )
    name = ns.command
    if name == "init":
        return session
    if name == "zones" and ns.pin and ns.rules:
        session.rules = load_rules(Path(ns.rules))
        return session
    ledger = open_ledger(state, tool=tool, command=name)
    ctx = ledger.read()
    session.ledger, session.ctx, session.rules = ledger, ctx, ctx.rules
    # diff is the repair path: it takes the problem and an explicit --rules;
    # zones with an explicit --rules does not read the state's rules file;
    # verdict and status report the problem as a condition that cannot hold.
    unbothered = ("diff", "verdict", "status")
    if name not in unbothered and not (name == "zones" and ns.rules) and ctx.rules_problem:
        code, _, detail = ctx.rules_problem.partition(": ")
        raise Refused(code if detail else "RULES-CHANGED", detail or code)
    return session


def _handler(name: str) -> Handler | None:
    """The handler of ``name``; None when its module is not on this branch."""
    module_name, function_name = COMMANDS[name]
    target = f"gcw_cascade.{module_name}"
    try:
        module = importlib.import_module(target)
    except ModuleNotFoundError as exc:
        if exc.name != target:
            raise  # a broken import inside the module is a defect, not a missing lane
        return None
    handler: Handler = getattr(module, function_name)
    return handler


def _not_built(ns: argparse.Namespace, name: str) -> int:
    """NOT-BUILT, exit 2: the subcommand's module belongs to a lane not merged here.

    W13-ARC-2: the state line is computed defensively — a toplevel that
    cannot resolve (NOT-A-REPO, GIT-MISSING) must not mask the NOT-BUILT
    verdict with a refusal of its own. An explicit ``--state`` stands; a
    default that fails to resolve prints a placeholder naming the cause."""
    module_name = COMMANDS[name][0]
    lane = "A2" if module_name in LANE_A2 else "A1"
    print(
        f"NOT-BUILT: {name} is implemented in gcw_cascade.{module_name} (lane {lane}); "
        "this branch does not carry that module"
    )
    if ns.state is not None:
        print(f"state {Path(ns.state).absolute()}")
    else:
        repo = Path(ns.repo) if ns.repo else Path.cwd()
        try:
            state = default_state(toplevel(repo))
        except (CascadeError, OSError) as exc:
            print(f"state (unresolved: {exc})")
        else:
            print(f"state {state}")
    return 2


def _refused(ns: argparse.Namespace, session: Session | None, exc: CascadeError) -> int:
    """Print a refusal; verdict answers NO VERDICT when it cannot conclude."""
    as_json = bool(ns.json)
    text = f"{exc.code}: {exc.detail}" if exc.detail else exc.code
    if exc.code in ("USAGE", "NOT-A-REPO"):
        emit(as_json, {"usage_error": exc.code, "detail": exc.detail}, f"usage: {exc.detail}")
        return 2
    if ns.command == "verdict" and exc.code in ("CHAIN-BROKEN", "TOOL-DIGEST-MISMATCH", "NO-LEDGER"):
        emit(
            as_json,
            {"verdict": "NO VERDICT", "trial": True, "reasons": [text]},
            "TRIAL — not a releasing verdict",
            "NO VERDICT",
            text,
        )
        return 1
    emit(as_json, {"refused": exc.code, "detail": exc.detail}, text)
    return 1


# ``_neutralize`` moved to the leaf (primitives.neutralize, OBS wave B) —
# the alias above keeps the wave-A pins and the INTERNAL channel working;
# the deletion here removes the duplicated sanitizer (one owner per rule).


def _internal_detail(exc: Exception) -> str:
    """The INTERNAL refusal detail: class + coordinates, never raw text.

    ``str(exc)`` of the unexpected OSError/ValueError/TypeError this
    handler catches is repo-influenced on a hostile repository — an
    OSError embeds the offending filename, a ValueError may quote crafted
    state data (the CWE-117/CWE-150 family, verdict OBS-SEC-W17-1). The
    detail names the exception class, adds the structured coordinates
    (the errno and the filename of an OSError — the filename through
    ``repr``, the same injection-safe rendering ``runs_close._safe_path``
    gives paths), and carries the message only as the neutralized residue
    of ``_neutralize``: no CR, ANSI escape, NUL or format character
    reaches the terminal or the emitted artifact.
    """
    kind = type(exc).__name__
    if isinstance(exc, OSError):
        coords = [f"errno={exc.errno}"] if exc.errno is not None else []
        if exc.filename:
            coords.append(f"file={exc.filename!r}")
        head = f"{kind} ({', '.join(coords)})" if coords else kind
        residue = _neutralize(exc.strerror or "")
    else:
        head = kind
        residue = _neutralize(str(exc))
    return f"{head}: {residue}" if residue else head


def main(argv: Sequence[str] | None = None, *, entry: Path | None = None) -> int:
    """Run one command; return its exit code."""
    parser = build_parser()
    ns = parser.parse_args(argv)
    if entry is None:
        entry = Path(__file__).resolve().parent.parent / "gcw_cascade.py"
    session: Session | None = None
    try:
        # The handler first: a subcommand this branch does not carry is
        # NOT-BUILT whatever the state directory holds.
        handler = _handler(ns.command)
        if handler is None:
            return _not_built(ns, ns.command)
        session = _session(ns, tool_identity(entry))
        rc = handler(session, ns)
    except (OSError, ValueError, TypeError) as exc:
        # An unexpected environment or data error is a refusal, not a
        # traceback (Q-6): the state line still prints, the exit code is 1.
        # OBS wave A (OBS-SEC-W17-1): the detail is the class + structured
        # coordinates + neutralized residue — str(exc) of a hostile
        # repository's failures never flows raw into an artifact.
        code, detail = "INTERNAL", _internal_detail(exc)
        if session is None:
            print(f"INTERNAL: {detail}")
            if ns.state is not None:
                print(f"state {Path(ns.state).absolute()}")
            return 1
        emit(ns.json, {"refused": code, "detail": detail}, f"{code}: {detail}")
        rc = 1
    except CascadeError as exc:
        rc = _refused(ns, session, exc)
        if session is None:
            # No repository, no session: the state line names only an explicit --state.
            if ns.state is not None:
                print(f"state {Path(ns.state).absolute()}")
            return rc
    print(f"state {session.state}")
    return rc

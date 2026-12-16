"""CLI for tool_budget_audit: ``PYTHONPATH=scripts python3 -m tool_budget_audit``.

Commands and the exit-code contract (cron/CI-friendly):

    inventory [--root DIR] [--json] [--out FILE] [--md FILE]
              [--usage FILE]
                             build the tool-declaration inventory
                             (machine-readable snapshot); exit 0, 3 on
                             operational error
    diff --old FILE [--new FILE] [--root DIR] [--json] [--out FILE]
                             compare two snapshots / a snapshot against a
                             fresh scan; lists ONLY the changes; exit 0
                             (informational), 3 on operational error
    check [--root DIR] [--budget FILE] [--json] [--out FILE]
                             gate the current inventory against the caps of
                             the `budget:` block; exit 0 within caps,
                             1 warning-class exceedance, 2 critical
                             (bloated) — the CI gate, 3 operational error
    budget-suggest [--root DIR] [--factor F] [--out FILE]
                             propose caps = ceil(F × current weight) from a
                             first-run baseline; JSON on stdout
    selftest                 in-memory synthetic checks, no machine state

Units are always ``words×1.3`` — a relative scale, never converted into
absolute tokens. Severity detail lives in the reports, never in the
exit codes.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .budget import SUGGEST_FACTOR, budget_from_doc, evaluate, exit_code_for, suggest_caps
from .delta import compare
from .inventory import build_inventory, load_snapshot, write_snapshot
from .model import ToolBudgetAuditError
from .usage import load_usage

PROG = "python3 -m tool_budget_audit"

PROFILES_REL = Path("tool-profiles.yaml")


def _emit_json(payload: str, out_path: str | None) -> None:
    if out_path:
        Path(out_path).write_text(payload, encoding="utf-8")
        return
    print(payload)


def _load_budget(path: Path) -> tuple:
    """(spec, parsed doc) — the budget block must live inside a parsed
    tool-profiles.yaml document (or a file with just the block)."""
    from config_shield.yamlmini import ParseError, parse
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ToolBudgetAuditError(f"budget file unreadable: {path} "
                                   f"({exc.__class__.__name__})") from exc
    try:
        doc = parse(text, str(path))
    except ParseError as exc:
        raise ToolBudgetAuditError(
            f"{path}:{exc.line}: {exc.reason}") from exc
    return budget_from_doc(doc, str(path))


def cmd_inventory(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    inventory = build_inventory(root)
    usage = load_usage(Path(args.usage)) if args.usage else None
    if args.out:
        summary = write_snapshot(inventory, Path(args.out))
        summary["usage_mapping"] = usage.as_dict() if usage else None
        print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    if args.md:
        from .reporter import inventory_markdown
        Path(args.md).write_text(inventory_markdown(inventory, usage),
                                 encoding="utf-8")
    if args.json and not args.out:
        from .reporter import inventory_json
        print(inventory_json(inventory, usage))
    elif not args.out and not args.json:
        from .reporter import inventory_text
        print(inventory_text(inventory, usage))
    return 0


def cmd_diff(args: argparse.Namespace) -> int:
    old = load_snapshot(Path(args.old))
    if args.new:
        new = load_snapshot(Path(args.new))
    else:
        new = build_inventory(Path(args.root).resolve())
    delta = compare(old, new)
    if args.out:
        from .reporter import delta_json
        Path(args.out).write_text(delta_json(delta), encoding="utf-8")
    if args.md:
        from .reporter import delta_markdown
        Path(args.md).write_text(delta_markdown(delta), encoding="utf-8")
    if args.json and not args.out:
        from .reporter import delta_json
        print(delta_json(delta))
    elif not args.out:
        from .reporter import delta_text
        print(delta_text(delta))
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    inventory = build_inventory(root)
    budget_path = Path(args.budget) if args.budget else root / PROFILES_REL
    budget = _load_budget(budget_path)
    verdicts = evaluate(inventory, budget)
    exit_code = exit_code_for(verdicts)
    if args.out:
        from .reporter import check_json
        Path(args.out).write_text(check_json(verdicts, budget, inventory),
                                  encoding="utf-8")
    if args.md:
        from .reporter import check_markdown
        Path(args.md).write_text(check_markdown(verdicts, budget, inventory),
                                 encoding="utf-8")
    if args.json and not args.out:
        from .reporter import check_json
        print(check_json(verdicts, budget, inventory))
    elif not args.out:
        from .reporter import check_text
        print(check_text(verdicts, budget, inventory))
    return exit_code


def cmd_budget_suggest(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    inventory = build_inventory(root)
    caps = suggest_caps(inventory, factor=args.factor)
    payload = {
        "tool": "tool_budget_audit",
        "mode": "budget-suggest",
        "units": "words×1.3",
        "factor": args.factor,
        "derived_from": {
            "created_at": inventory.created_at,
            "commit": inventory.commit,
            "root": inventory.root,
        },
        "caps": caps,
        "note": "cap = ceil(factor × current weight of the profile) — "
                "write these into the `budget:` block of tool-profiles.yaml",
    }
    rendered = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    if args.out:
        Path(args.out).write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 0


def cmd_selftest(_args: argparse.Namespace) -> int:
    from .selfcheck import run_selftest
    failed = run_selftest()
    if failed:
        print(f"tool_budget_audit: selftest FAILED: {', '.join(failed)}",
              file=sys.stderr)
        return 3
    print("selftest OK: synthetic checks passed (weights, budget ladder, "
          "delta, reproducibility, exit mapping)")
    return 0


class _Parser(argparse.ArgumentParser):
    """argparse whose misuse exits 3 (operational error), not argparse's
    default 2 — code 2 is reserved for CRITICAL over-budget by the exit
    contract."""

    def error(self, message: str) -> None:  # pragma: no cover - trivial
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        raise SystemExit(3)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog=PROG,
        description="GCW tool-budget audit (exit 0 within caps / 1 warning / "
                    "2 critical / 3 error; units words×1.3, never tokens)")
    subparsers = parser.add_subparsers(dest="command", required=True)

    inv = subparsers.add_parser("inventory", help="build the tool-declaration inventory")
    inv.add_argument("--root", default=".", help="GCW repo root (default: cwd)")
    inv.add_argument("--json", action="store_true", help="snapshot JSON on stdout")
    inv.add_argument("--out", metavar="FILE", help="write the snapshot JSON to FILE")
    inv.add_argument("--md", metavar="FILE", help="write the Markdown report to FILE")
    inv.add_argument("--usage", metavar="FILE",
                     help="optional vesma usage_report session counters "
                          "(coarse juxtaposition, see usage.py)")

    diff = subparsers.add_parser("diff", help="delta between two snapshots (changes only)")
    diff.add_argument("--old", required=True, metavar="FILE",
                      help="the earlier snapshot (baseline)")
    diff.add_argument("--new", metavar="FILE",
                      help="the later snapshot (default: fresh scan of --root)")
    diff.add_argument("--root", default=".", help="GCW repo root (default: cwd)")
    diff.add_argument("--json", action="store_true", help="delta JSON on stdout")
    diff.add_argument("--out", metavar="FILE", help="write the delta JSON to FILE")
    diff.add_argument("--md", metavar="FILE", help="write the Markdown delta to FILE")

    check = subparsers.add_parser("check", help="gate the inventory against the budget caps")
    check.add_argument("--root", default=".", help="GCW repo root (default: cwd)")
    check.add_argument("--budget", metavar="FILE",
                       help="file holding the budget block (default: "
                            "<root>/tool-profiles.yaml)")
    check.add_argument("--json", action="store_true", help="check JSON on stdout")
    check.add_argument("--out", metavar="FILE", help="write the check JSON to FILE")
    check.add_argument("--md", metavar="FILE", help="write the Markdown report to FILE")

    sug = subparsers.add_parser("budget-suggest",
                                help="propose caps from a first-run baseline")
    sug.add_argument("--root", default=".", help="GCW repo root (default: cwd)")
    sug.add_argument("--factor", type=float, default=SUGGEST_FACTOR,
                     help=f"cap multiplier over the current weight "
                          f"(default: {SUGGEST_FACTOR})")
    sug.add_argument("--out", metavar="FILE", help="write the caps JSON to FILE")

    subparsers.add_parser("selftest",
                          help="in-memory synthetic checks (no machine state)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    try:
        if args.command == "inventory":
            return cmd_inventory(args)
        if args.command == "diff":
            return cmd_diff(args)
        if args.command == "check":
            return cmd_check(args)
        if args.command == "budget-suggest":
            return cmd_budget_suggest(args)
        return cmd_selftest(args)
    except ToolBudgetAuditError as exc:
        print(f"tool_budget_audit: error: {exc}", file=sys.stderr)
        return 3
    except Exception as exc:  # cron-safe boundary: exit code, not a traceback
        print(f"tool_budget_audit: unexpected error: "
              f"{exc.__class__.__name__}: {exc}", file=sys.stderr)
        return 3

"""CLI for config_shield: ``PYTHONPATH=scripts python3 -m config_shield``.

Commands and the exit-code contract (cron/CI-friendly):

    scan [--root DIR] [--json] [--out FILE] [--md FILE]
         [--baseline FILE] [--scoring FILE] [--store FILE]
                             scan the GCW config surface; exit 0 clean,
                             1 finding(s) below critical, 2 critical
                             found (CI gate), 3 operational error
    baseline --ack TEXT [--root DIR] [--path FILE] [--force] [--store FILE]
                             write the baseline (explicit TL act: --ack;
                             overwrite needs --force; a degraded secrets
                             layer refuses; refuses without a commit)
    selftest                 in-memory synthetic checks, no machine state

Severity detail lives in the JSON report, never in the exit codes.
Values are structurally absent from stdout/stderr/files: findings carry
locations (file:line), labels and sha256-16 fingerprints only.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .baseline import compare, load as load_baseline, write as write_baseline
from .engine import max_severity, run_scan
from .model import ConfigShieldError
from .scoring import Scoring
from .secretlayer import ENV_STORE_OVERRIDE, SecretLayer

PROG = "python3 -m config_shield"

DEFAULT_BASELINE_PATH = Path("scripts/config_shield/baseline.json")


def _load_scoring(path: str | None) -> Scoring:
    if not path:
        return Scoring()
    try:
        raw = Path(path).read_text(encoding="utf-8")
        doc = json.loads(raw)
    except (OSError, ValueError) as exc:
        raise ConfigShieldError(f"scoring config unreadable: {path} "
                                f"({exc.__class__.__name__})") from exc
    if not isinstance(doc, dict):
        raise ConfigShieldError(f"scoring config must be an object: {path}")
    extras = doc.get("known_tools")
    namespaces = doc.get("known_namespaces")
    from .engine import set_known_tools
    set_known_tools(extras if isinstance(extras, list) else [],
                    namespaces if isinstance(namespaces, list) else [])
    try:
        return Scoring(doc.get("deductions"), doc.get("grades"))
    except ConfigShieldError:
        from .engine import reset_known_tools
        reset_known_tools()  # reset partial state on failure
        raise


def _store_layer(store: str | None) -> SecretLayer:
    return SecretLayer(store) if store else SecretLayer()


def _exit_for(findings) -> int:
    severity = max_severity(findings)
    if severity is None:
        return 0
    if severity == "critical":
        return 2
    return 1


def _emit(result, fmt_json: bool, out_path: str | None, md_path: str | None,
          baseline_block: dict | None) -> None:
    from .reporter import report_json, report_markdown, report_text
    if out_path:
        Path(out_path).write_text(
            report_json(result, baseline_block), encoding="utf-8")
    if md_path:
        Path(md_path).write_text(
            report_markdown(result, baseline_block), encoding="utf-8")
    if fmt_json:
        print(report_json(result, baseline_block))
    else:
        print(report_text(result, baseline_block))


def cmd_scan(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    if not root.is_dir():
        raise ConfigShieldError(f"scan root is not a directory: {root}")
    scoring = _load_scoring(args.scoring)
    result = run_scan(root, _store_layer(args.store), scoring)

    baseline_block = None
    findings_for_exit = result.findings
    if args.baseline:
        baseline = load_baseline(Path(args.baseline))
        delta = compare(baseline, result.findings)
        findings_for_exit = delta["new"]
        baseline_block = {
            "path": str(args.baseline),
            "baseline_commit": baseline.commit,
            "ack": baseline.ack,
            "new_count": len(delta["new"]),
            "new_findings": delta["new"],
            "unchanged": delta["unchanged"],
            "resolved": delta["resolved"],
            "commit_match": baseline.commit == result.commit,
        }
    _emit(result, args.json, args.out, args.md, baseline_block)
    return _exit_for(findings_for_exit)


def cmd_baseline(args: argparse.Namespace) -> int:
    if not args.ack or len(args.ack.strip()) < 8:
        raise ConfigShieldError(
            "baseline write refused: --ack must carry the explicit TL act "
            "(at least 8 characters describing the approval)")
    root = Path(args.root).resolve()
    if not root.is_dir():
        raise ConfigShieldError(f"scan root is not a directory: {root}")
    scoring = _load_scoring(args.scoring)
    result = run_scan(root, _store_layer(args.store), scoring)
    path = Path(args.path) if args.path else (root / DEFAULT_BASELINE_PATH)
    summary = write_baseline(
        root=root, path=path, findings=result.findings, ack=args.ack,
        secrets_available=result.counts.secrets_layer == "primary",
        commit=result.commit, force=args.force)
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


def cmd_selftest(_args: argparse.Namespace) -> int:
    from .selfcheck import run_selftest
    failed = run_selftest()
    if failed:
        print(f"config_shield: selftest FAILED: {', '.join(failed)}",
              file=sys.stderr)
        return 3
    print("selftest OK: synthetic checks passed "
          "(parser, fail-closed, scoring invariants, exit mapping)")
    return 0


class _Parser(argparse.ArgumentParser):
    """argparse whose misuse exits 3 (operational error), not argparse's
    default 2 — code 2 is reserved for CRITICAL findings by the exit
    contract (§3.9)."""

    def error(self, message: str) -> None:  # pragma: no cover - trivial
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        raise SystemExit(3)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog=PROG,
        description="GCW config shield: native config-surface scanner "
                    "(exit 0 clean / 1 findings / 2 critical / 3 error)")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan_parser = subparsers.add_parser(
        "scan", help="scan the GCW config surface")
    scan_parser.add_argument("--root", default=".",
                             help="GCW repo root (default: cwd)")
    scan_parser.add_argument("--json", action="store_true",
                             help="JSON report on stdout")
    scan_parser.add_argument("--out", metavar="FILE",
                             help="write the JSON report to FILE")
    scan_parser.add_argument("--md", metavar="FILE",
                             help="write the Markdown report to FILE")
    scan_parser.add_argument("--baseline", metavar="FILE",
                             help="baseline-mode scan: report the delta only")
    scan_parser.add_argument("--scoring", metavar="FILE",
                             help="JSON overrides for deductions/grades/"
                                  "known_tools/known_namespaces")
    scan_parser.add_argument("--store", metavar="FILE",
                             help=f"fingerprint store path (default: "
                                  f"{ENV_STORE_OVERRIDE} or the "
                                  f"secrets_boundary state dir)")

    base_parser = subparsers.add_parser(
        "baseline", help="write the scan baseline (explicit TL act)")
    base_parser.add_argument("--ack", default="",
                             help="the TL act this baseline records "
                                  "(required, at least 8 chars)")
    base_parser.add_argument("--root", default=".",
                             help="GCW repo root (default: cwd)")
    base_parser.add_argument("--path", metavar="FILE",
                             help="baseline file path (default: "
                                  "scripts/config_shield/baseline.json)")
    base_parser.add_argument("--force", action="store_true",
                             help="overwrite an existing baseline "
                                  "(re-baseline)")
    base_parser.add_argument("--scoring", metavar="FILE",
                             help="JSON overrides (same as scan)")
    base_parser.add_argument("--store", metavar="FILE",
                             help="fingerprint store path (same as scan)")

    subparsers.add_parser(
        "selftest", help="in-memory synthetic checks (no machine state)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    try:
        if args.command == "scan":
            return cmd_scan(args)
        if args.command == "baseline":
            return cmd_baseline(args)
        return cmd_selftest(args)
    except ConfigShieldError as exc:
        print(f"config_shield: error: {exc}", file=sys.stderr)
        return 3
    except Exception as exc:  # cron-safe boundary: exit code, not a traceback
        print(f"config_shield: unexpected error: {exc.__class__.__name__}: {exc}",
              file=sys.stderr)
        return 3
    finally:
        from .engine import reset_known_tools
        reset_known_tools()  # never leak config across invocations

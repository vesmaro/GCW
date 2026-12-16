"""CLI: ``python3 -m secrets_boundary build|selftest|purge`` (requires the
repo's ``scripts/`` directory on ``sys.path``, e.g. ``PYTHONPATH=scripts``).

``build``    — build the registry from process env + credential files and
               write the fingerprint sidecar; prints a JSON summary with
               counts only (values never leave memory).
``selftest`` — in-memory synthetic checks (mask, threshold, detect_forms);
               no machine state is read or written.
``purge``    — drop sidecar records older than N days (default 30):
               explicit rotation hygiene; the merge-only build never deletes.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

logger = logging.getLogger("secrets_boundary")


def cmd_purge(args: argparse.Namespace) -> int:
    from .registry import FINGERPRINTS_NAME, STATE_DIR, purge_fingerprints

    path = (Path(STATE_DIR).expanduser() / FINGERPRINTS_NAME)
    try:
        report = purge_fingerprints(args.older_than, path=path)
    except FileNotFoundError:
        logger.error("secrets_boundary: purge: fingerprint store missing: %s "
                     "— nothing to purge (run build first)", path)
        return 1
    except ValueError as exc:
        logger.error("secrets_boundary: purge failed: %s", exc)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


def cmd_build(_args: argparse.Namespace) -> int:
    from .registry import build_registry

    try:
        registry = build_registry()
    except OSError as exc:
        logger.error("secrets_boundary: fingerprint store write failed: %s", exc)
        return 1
    stats = registry.stats
    summary = {
        "unique_values": len(registry),
        "env_values": stats["env_values"],
        "file_values": stats["file_values"],
        "injected_values": stats["injected_values"],
        "skipped_short": stats["skipped_short"],
        "files_scanned": stats["files_scanned"],
        "parse_failures": stats["parse_failures"],
        "vendor_prefixes_loaded": len(registry.vendor_prefixes),
        "values_persisted": False,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def _b64_of(value: str) -> str:
    import base64 as _b64

    return _b64.b64encode(value.encode()).decode("ascii")


def _hex_of(value: str) -> str:
    return value.encode().hex()


def cmd_selftest(_args: argparse.Namespace) -> int:
    """Synthetic, machine-independent checks. Never prints the test value."""
    from .detect_forms import (
        FORM_BASE64,
        FORM_HEX,
        FORM_LITERAL,
        FORM_WHITESPACE_SPLIT,
        detect_forms,
    )
    from .registry import MASK_TOKEN, MIN_VALUE_LENGTH, Registry

    canary = "gcw-selftest-canary-0000000001"  # synthetic, reserved format
    checks: list[tuple[str, bool]] = []

    registry = Registry()
    checks.append(("short value rejected", not registry.add_value("a" * (MIN_VALUE_LENGTH - 1), "selftest")))
    checks.append(("canary admitted", registry.add_value(canary, "selftest:canary")))

    result = registry.mask(f"prefix {canary} suffix")
    checks.append(("exact value masked", result.replacements == 1))
    checks.append(("mask token present", MASK_TOKEN in result.text and canary not in result.text))
    checks.append(("hit attributed", list(result.hits) == [("selftest:canary", 1)]))
    partial = registry.mask(canary[: MIN_VALUE_LENGTH - 1])
    checks.append(("sub-threshold fragment untouched", partial.replacements == 0))

    forms = {kind for kind, _s, _e in detect_forms(
        f"a\n{canary}\nb {_b64_of(canary)} h:{_hex_of(canary)}", registry)}
    checks.append(("forms: literal", FORM_LITERAL in forms))
    checks.append(("forms: whitespace-split", FORM_WHITESPACE_SPLIT in forms))
    checks.append(("forms: base64", FORM_BASE64 in forms))
    checks.append(("forms: hex", FORM_HEX in forms))

    failed = [name for name, ok in checks if not ok]
    if failed:
        logger.error("secrets_boundary selftest FAILED: %s", ", ".join(failed))
        return 1
    print(f"selftest OK: {len(checks)} checks passed "
          f"(mask, threshold, attribution, detect_forms)")
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                        format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(
        prog="python3 -m secrets_boundary",
        description="GCW secrets boundary: literal masking core",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser(
        "build",
        help="build registry from env + credential files, write fingerprints",
    )
    subparsers.add_parser(
        "selftest",
        help="in-memory synthetic self-test (no machine state)",
    )
    purge_parser = subparsers.add_parser(
        "purge",
        help="drop fingerprint records first seen more than N days ago "
             "(rotation hygiene; the build never deletes)",
    )
    purge_parser.add_argument(
        "--older-than", type=int, default=30, metavar="DAYS",
        help="age cutoff in days (default 30)",
    )
    args = parser.parse_args(argv)
    if args.command == "build":
        return cmd_build(args)
    if args.command == "purge":
        return cmd_purge(args)
    return cmd_selftest(args)


if __name__ == "__main__":
    sys.exit(main())

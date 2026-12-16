#!/usr/bin/env python3
"""Stub secret scanner for the gcw-cascade tests — the contract of ``gitleaks dir``.

The instrument carries no secret pattern and gitleaks is not installed on
every machine that runs the tests. This stub is declared in ``[secrets]`` of
the mini rules file and answers exactly as the release gate reads the real
binary (scripts/release/secret_scan.sh):

    exit 0            scanned, no finding
    exit 1            findings; the report is one JSON list
    any other code    scanner error — the caller fails closed

Report: one object per finding with the capitalised keys of gitleaks
(``File``, ``StartLine``, ``EndLine``, ``RuleID``, ...). Under ``--redact`` the
``Match`` and ``Secret`` values are replaced, as with the real binary.

Patterns are the stub's own, read from its ``--config`` file (a JSON object
with a ``rules`` list of ``{"id", "pattern"}``); without a config it ships one
rule for the reserved synthetic format ``GCWCASCADE-CANARY-…``, which is not a
secret and which no real scanner flags.

    stub_scanner.py version | --version
    stub_scanner.py dir [--config FILE] [--report-format json]
                    [--report-path FILE] [--redact] [--no-banner] <dir>
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

VERSION = "stub-scanner 1.0.0 (gitleaks contract)"
REDACTED = "REDACTED"
DEFAULT_RULES = [{"id": "cascade-canary", "pattern": r"GCWCASCADE-CANARY-[A-Za-z0-9]{8,}"}]
EXIT_CLEAN, EXIT_FINDINGS, EXIT_ERROR = 0, 1, 2


def _load_rules(path: str | None) -> list[tuple[str, re.Pattern[str]]]:
    raw = DEFAULT_RULES
    if path:
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
        raw = document["rules"] if isinstance(document, dict) else document
    return [(rule["id"], re.compile(rule["pattern"])) for rule in raw]


def _is_binary(chunk: bytes) -> bool:
    return b"\0" in chunk[:8000]


def _scan(directory: str, rules: list[tuple[str, re.Pattern[str]]]) -> list[dict]:
    findings: list[dict] = []
    for base, dirs, names in os.walk(directory):
        dirs.sort()
        for name in sorted(names):
            path = os.path.join(base, name)
            if os.path.islink(path) or not os.path.isfile(path):
                continue
            with open(path, "rb") as handle:
                data = handle.read()
            if _is_binary(data):
                continue
            relative = os.path.relpath(path, directory)
            for number, line in enumerate(data.decode("utf-8", "replace").split("\n"), start=1):
                for rule_id, pattern in rules:
                    match = pattern.search(line)
                    if match:
                        findings.append(
                            {
                                "Description": rule_id,
                                "StartLine": number,
                                "EndLine": number,
                                "StartColumn": match.start() + 1,
                                "EndColumn": match.end() + 1,
                                "Match": line,
                                "Secret": match.group(0),
                                "File": relative,
                                "SymlinkFile": "",
                                "Commit": "",
                                "Entropy": 0.0,
                                "Author": "",
                                "Email": "",
                                "Date": "",
                                "Message": "",
                                "Tags": [],
                                "RuleID": rule_id,
                                "Fingerprint": f"{relative}::{rule_id}::{number}",
                            }
                        )
    return findings


def _redact(findings: list[dict]) -> None:
    for finding in findings:
        secret = finding["Secret"]
        finding["Match"] = finding["Match"].replace(secret, REDACTED)
        finding["Secret"] = REDACTED


def main(argv: list[str]) -> int:
    if argv[:1] in (["version"], ["--version"]):
        print(VERSION)
        return EXIT_CLEAN
    parser = argparse.ArgumentParser(prog="stub_scanner", add_help=True)
    commands = parser.add_subparsers(dest="command", required=True)
    scan = commands.add_parser("dir", help="scan a directory or file for secrets")
    scan.add_argument("--config")
    scan.add_argument("--report-format", choices=("json", "csv", "sarif"), default="json")
    scan.add_argument("--report-path")
    scan.add_argument("--redact", action="store_true")
    scan.add_argument("--no-banner", action="store_true")
    scan.add_argument("--verbose", "-v", action="store_true")
    scan.add_argument("path")
    try:
        ns = parser.parse_args(argv)
    except SystemExit:
        return EXIT_ERROR
    if not os.path.isdir(ns.path):
        print(f"error: not a directory: {ns.path}", file=sys.stderr)
        return EXIT_ERROR
    try:
        rules = _load_rules(ns.config)
        findings = _scan(ns.path, rules)
        if ns.redact:
            _redact(findings)
        if ns.report_path and (findings or not os.environ.get("STUB_SCANNER_NO_EMPTY_REPORT")):
            with open(ns.report_path, "w", encoding="utf-8") as handle:
                json.dump(findings, handle, indent=1)
    except (OSError, ValueError, KeyError, re.error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    if not ns.no_banner:
        print("stub-scanner: scanning", file=sys.stderr)
    print(f"leaks found: {len(findings)}" if findings else "no leaks found", file=sys.stderr)
    return EXIT_FINDINGS if findings else EXIT_CLEAN


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""gcw-cascade — the instrument of the whole-project cascade review.

Step 1: zcode only; every verdict the instrument prints is TRIAL, not a
releasing verdict. Standard library only (Python >= 3.11). The package is
imported from ``tool/`` by the entry ``gcw_cascade.py`` and never from a
carrier by a test (bytecode rule, design section 4.9).

Module map (design section 4.2):

    ledger.py     the coverage ledger: events, origin pair, hash chain, lock
    gitutil.py    the only module that runs git (always ``git -C``, never cd)
    rules.py      the rules file: classes, packs, analyzers, baseline, scanner
    zones.py      the zone table of a commit (``build_zones``)
    diff.py       pin moves: ``init`` (the first pin) and ``diff`` (the rest)
    status.py     the coverage table and the board
    verdict.py    ``evaluate`` — the seven conditions C1..C7
    decisions.py  ``decisions``, ``defer``, ``undefer``, ``reopen``
    secrets.py    the secret-check boundary (no pattern of its own)
    cli.py        the dispatch table

Lane A2: runs_open, runs_close, attest, brief, probe, export.
"""

from __future__ import annotations

import json
from typing import Any

__version__ = "0.1.0"


class CascadeError(Exception):
    """A refusal of the instrument: ``code`` is printed, the exit code is 1.

    Every specialised error of the package (LedgerError, RulesError,
    ZonesError, SecretsError, GitError, Refused) derives from here, so the
    command line has one place that turns a refusal into an exit code.
    """

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class Refused(CascadeError):
    """A command refuses its own run (RUNS-OPEN, AUTHORITY, UNKNOWN-ZONE, ...).

    ``USAGE`` as a code marks a malformed argument: the exit code is 2.
    """


def emit(as_json: bool, document: dict[str, Any], *lines: str) -> None:
    """Print ``lines`` in text mode, or ``document`` under ``--json``.

    Every handler prints through this one function: the two output modes
    never diverge in content, they only differ in form.
    """
    if as_json:
        print(json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False))
    else:
        for line in lines:
            print(line)


def count(number: int, noun: str) -> str:
    """``"1 file"``, ``"2 files"`` — the text form of a count."""
    return f"{number} {noun}" + ("" if number == 1 else "s")

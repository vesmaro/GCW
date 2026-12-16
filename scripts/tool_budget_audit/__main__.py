"""Launcher for the tool_budget_audit CLI — supports both invocation modes:

    PYTHONPATH=scripts python3 -m tool_budget_audit inventory   # package mode
    python3 .../scripts/tool_budget_audit/__main__.py selftest  # plain file
                                          # mode (bootstrap, mirrors
                                          # scripts/config_shield/__main__.py)
"""
from __future__ import annotations

import sys
from pathlib import Path

_PKG_PARENT = Path(__file__).resolve().parents[1]  # .../GCW/scripts

if __package__ in (None, ""):
    # Executed as a plain file: make the package importable, then delegate.
    if str(_PKG_PARENT) not in sys.path:
        sys.path.insert(0, str(_PKG_PARENT))
    from tool_budget_audit.cli import main as _main
else:
    from .cli import main as _main

if __name__ == "__main__":
    sys.exit(_main())

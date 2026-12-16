"""Launcher for the argv shield CLI — supports both invocation modes:

    PYTHONPATH=scripts python3 -m argv_shield sweep           # package mode
    python3 -I .../scripts/argv_shield/__main__.py check -- …  # plain-file
                                              # mode (shell hook + cron path;
                                              # ``-I`` drops sys.path[0] and
                                              # PYTHONPATH, hence bootstrap)

Live-run bootstrap mirrors scripts/compliance_ring/run.py:63-70.
"""
from __future__ import annotations

import sys
from pathlib import Path

_PKG_PARENT = Path(__file__).resolve().parents[1]  # .../GCW/scripts

if __package__ in (None, ""):
    # Executed as a plain file: make the package importable, then delegate.
    if str(_PKG_PARENT) not in sys.path:
        sys.path.insert(0, str(_PKG_PARENT))
    from argv_shield.cli import main as _main
else:
    from .cli import main as _main

if __name__ == "__main__":
    sys.exit(_main())

#!/usr/bin/env python3
"""gcw_cascade.py — the entry of the instrument gcw-cascade.

Always invoked through the interpreter, because file modes depend on the
installer:  ``python3 -I -B <skill>/tool/gcw_cascade.py <subcommand> …``.
Isolated mode (``-I``) leaves this directory out of ``sys.path`` and Python
still imports the package from it only after the entry puts it there.

Order is the contract (design section 4.9): ``sys.dont_write_bytecode`` is
set BEFORE the package is first imported, so a run of the instrument never
leaves a ``__pycache__`` under the skill carrier — one stray ``.pyc`` in one
copy of the skill makes the hub index refuse with NAME_DUP.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from gcw_cascade.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], entry=Path(__file__).resolve()))

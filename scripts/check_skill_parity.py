#!/usr/bin/env python3
"""Skill-copy parity guard (issue #97, wave GCW-005).

The installer deduplicates same-name skills by canonical registry order, so
when two plugins carry a skill with the same name, a silent divergence between
the copies ships WHICHEVER copy the installer picks — the other plugin's
consumers silently lose the content (v0.39.0 shipped the stale gcw-docs copy
of docs-style-guide while the release promised the 13-rule checklist).

Rule: same-name SKILL.md files across different plugins MUST be
byte-identical. Divergence = exit 1 with the offending pairs and the
suggested sync direction (copy the newer/canonical one over the stale one).

Usage: python3 scripts/check_skill_parity.py [--quiet]
Exit codes: 0 = parity holds, 1 = divergence found, 2 = usage error.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PLUGINS = REPO / "plugins"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_divergences() -> list[tuple[str, list[Path]]]:
    """Return [(skill_name, [diverging paths...])] sorted by skill name."""
    by_name: dict[str, list[Path]] = defaultdict(list)
    if not PLUGINS.is_dir():
        return []
    root = PLUGINS.parent  # derive, never assume REPO (keeps the check relocatable)
    for skill_md in sorted(PLUGINS.glob("*/skills/*/SKILL.md")):
        by_name[skill_md.parent.name].append(skill_md)
    divergences = []
    for name, paths in sorted(by_name.items()):
        owners = {p.relative_to(root).parts[1] for p in paths}
        if len(owners) < 2:
            continue  # one plugin owning the name (or nested dupes) is out of scope
        hashes = {_sha256(p) for p in paths}
        if len(hashes) > 1:
            divergences.append((name, paths))
    return divergences


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quiet", action="store_true", help="print only failures")
    args = parser.parse_args()

    divergences = find_divergences()
    if not divergences:
        if not args.quiet:
            print("✓ Skill-copy parity: every same-name skill across plugins is byte-identical")
        return 0

    print("✗ Skill-copy parity FAILED — same-name skills diverged across plugins:")
    root = PLUGINS.parent
    for name, paths in divergences:
        print(f"\n  {name}:")
        for p in paths:
            digest = _sha256(p)[:12]
            print(f"    {digest}  {p.relative_to(root)}")
        print("    → sync the copies byte-identically (canon = the newest/test-pinned copy)")
    print("\nThe zcode installer deduplicates by name and ships only ONE copy;")
    print("a diverged copy means a plugin's consumers silently lose content (issue #97).")
    return 1


if __name__ == "__main__":
    sys.exit(main())

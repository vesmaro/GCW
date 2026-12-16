#!/usr/bin/env python3
"""generate_bundle_matrix.py — the [ORG-v2]/S4 bundle link matrix generator.

One stdlib pass over plugins/*/plugin.json + agents/*.agent.md
(installer/bundle_matrix.py — the shared inventory module) renders the
link matrix into docs/en/registry/bundle-matrix.json + bundle-matrix.md:

  - structural edges: manifest dependencies/includes (fail-closed,
    rules R1/R4);
  - operational edges: manifest recommends + @GCW: cross-calls in the
    agent bodies (ADVISORY forever, rule R2 — never hard dependencies).

The matrix is generated, never hand-maintained (ADR 0040). `--check` is
the hard make-verify drift leg: it regenerates in memory and compares
byte-equal against the committed artifacts (deterministic output — no
timestamps), fail-closed on any drift.

Exit codes: 0 = generated / fresh; 1 = drift (--check) or write error;
2 = usage or configuration error (a tree without plugins/).

Usage: python3 scripts/generate_bundle_matrix.py [--root DIR] [--check]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from installer.bundle_matrix import (  # noqa: E402
    MATRIX_JSON_REL,
    MATRIX_MD_REL,
    BundleMatrix,
)

EXIT_OK, EXIT_FAIL, EXIT_USAGE = 0, 1, 2


def _render(root: Path) -> tuple[str, str]:
    matrix = BundleMatrix.inventory(root)
    return matrix.render_json(), matrix.render_md()


def _check(root: Path) -> int:
    json_text, md_text = _render(root)
    drift: list[str] = []
    for rel, text in ((MATRIX_JSON_REL, json_text), (MATRIX_MD_REL, md_text)):
        path = root / rel
        if not path.is_file():
            drift.append(f"missing: {rel} (run `make bundle-matrix`)")
        elif path.read_text(encoding="utf-8") != text:
            drift.append(f"stale: {rel} (regenerate with `make bundle-matrix`)")
    if drift:
        for line in drift:
            print(f"BUNDLE MATRIX: {line}", file=sys.stderr)
        print("VERDICT: STALE — committed matrix does not match the tree")
        return EXIT_FAIL
    matrix = BundleMatrix.from_json_file(root / MATRIX_JSON_REL)
    counts = matrix.counts()
    print(
        "BUNDLE MATRIX: fresh — "
        f"{counts['plugins']} manifest(s), {counts['agents']} agent body/ies, "
        f"{counts['structural_edges']} structural edge(s), "
        f"{counts['operational_edges']} operational edge(s) (advisory), "
        f"{counts['unresolved_mentions']} unresolved mention(s)"
    )
    print("VERDICT: FRESH")
    return EXIT_OK


def _generate(root: Path) -> int:
    json_text, md_text = _render(root)
    try:
        for rel, text in ((MATRIX_JSON_REL, json_text), (MATRIX_MD_REL, md_text)):
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    except OSError as exc:
        print(f"BUNDLE MATRIX: write failed - {exc}", file=sys.stderr)
        return EXIT_FAIL
    print(f"BUNDLE MATRIX: generated {MATRIX_JSON_REL} + {MATRIX_MD_REL}")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Bundle link matrix generator ([ORG-v2]/S4)."
    )
    parser.add_argument("--root", type=Path, default=REPO, help="repository root (default: this repo)")
    parser.add_argument("--check", action="store_true", help="drift check only: exit 1 when the committed matrix is stale")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if not (root / "plugins").is_dir():
        print(f"BUNDLE MATRIX: cannot run - not a GCW checkout (no plugins/): {root}", file=sys.stderr)
        return EXIT_USAGE
    return _check(root) if args.check else _generate(root)


if __name__ == "__main__":
    sys.exit(main())

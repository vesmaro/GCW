#!/usr/bin/env python3
"""Public-readiness blocklist gate (GCW wave 78401f8c).

Scans a tree for de-identification regressions across the anonymization
classes fixed in feat/public-readiness:

  (a) machine/user paths: home-path forms, workstation paths, distrobox
      box names
  (b) internal client/project names
  (c) internal infra: hosts, service ports, cluster names, LAN addresses
  (d) personal identifiers: account names, messenger handles
  (e) credential literal shapes: Bearer <literal>, token=/api_key= with
      long literal values
  (f) private repo/org refs: private sibling repositories, intrasystem
      record ids (UUID v4), org-scoped raw URLs

Where the patterns live (ADR 0037 — this gate is published itself):

  * GENERIC shapes are compiled below and carry no internal name: home-path
    forms, LAN addresses, credential literals, record ids.
  * INTERNAL patterns — the ones that spell out internal names — live in
    .ci/public-readiness-blocklist.txt, which stays private (it sits under
    the excluded .ci/ and is never published). The gate reads that file from
    ITS OWN repository, the one this script lives in — never from the
    scanned tree: a scan of a published tree must still know the names.

The spine below is the ordered blocklist: generic entries and INTERNAL
slots. The slots take their (class, regex, description) from the private
file, line by line. The order decides which match is reported when several
patterns hit one line. A file that does not supply exactly one line per slot
fails the gate (exit 3). Without the file — a published tree — the gate
prints one informational line and scans with the generic patterns only.

Intentional mentions of the scanned tree live in .ci/public-readiness-allowlist.txt;
each entry carries a reason. The gate FAILS (exit 2) on any blocklist hit
outside the allowlist. Both modes consume the same reviewed file — the one
allowlist, one source:

  * default mode trusts the SCANNED tree's own allowlist (a directory scan
    is governed by the tree it scans; the tracked-tree scan reads this
    repository's file);
  * --strict — the mirror — ignores whatever allowlist the scanned tree
    carries and reads the file from THIS gate's own repository, exactly
    like the internal blocklist. A published tree therefore cannot weaken
    the gate by shipping a permissive allowlist of its own: only mentions
    reviewed in the private repository pass, everything else fails. Where
    this script itself is published (the mirror clone has no .ci/), the
    strict scan runs with no allowlist at all and admits nothing;
  * --scan-allowlist-copy — the mirror's P0 addition (CR-090 wave): after the
    normal scan, the copy of the allowlist itself inside the scanned tree is
    matched against the class-(a) machine-path patterns with NO allowlist
    exemptions and no SKIP_PATHS for this file. An allowlist entry that quotes
    an identity needle leaks that needle by publishing the file (it is on the
    public surface); the fix is always in the quoted content, never in the
    entry. Entries for other classes (public product names, memory ids by
    design) are not matched here.

Usage:
  python3 scripts/public_readiness_gate.py                 # tracked tree of this repository
  python3 scripts/public_readiness_gate.py --list          # show allowed hits
  python3 scripts/public_readiness_gate.py --root <dir>    # any directory tree, by its own allowlist
  python3 scripts/public_readiness_gate.py --root <dir> --strict   # the private reviewed allowlist only (public mirror)
  python3 scripts/public_readiness_gate.py --root <dir> --strict --scan-allowlist-copy   # + scan the published allowlist copy (public mirror)
Exit codes: 0 clean (allowlisted hits may exist), 2 regressions found,
3 configuration error.
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ALLOWLIST_REL = Path(".ci") / "public-readiness-allowlist.txt"
# Live in the gate's OWN repository, whatever tree is being scanned.
INTERNAL_BLOCKLIST = REPO / ".ci" / "public-readiness-blocklist.txt"
PRIVATE_ALLOWLIST = REPO / ALLOWLIST_REL
GATE_SOURCE = "scripts/public_readiness_gate.py"

# Files that ARE the blocklist or its exceptions — configuration for every
# mode, never scanned as content of the tree that carries them: their lines
# quote the very needles the gate matches.
SKIP_PATHS = {
    GATE_SOURCE,
    ".ci/public-readiness-allowlist.txt",
    ".ci/public-readiness-blocklist.txt",
}

# path-shape patterns must stay case-sensitive (PATH/HOME/TERM-style prose)
CASE_SENSITIVE_CLASSES = {"a"}

# ── The ordered blocklist ─────────────────────────────────────────────────────
# (class, regex, description). INTERNAL marks a slot filled from the private
# blocklist file. Generic shapes carry no internal name.

INTERNAL = None

SPINE = [
    # (a) machine/user paths
    ("a", r"/var/home/[A-Za-z0-9_][A-Za-z0-9_.-]*", "machine path (/var/home/<user>)"),
    ("a", r"/home/[A-Za-z0-9_][A-Za-z0-9_.-]*", "machine path (/home/<user>)"),
    ("a", INTERNAL, INTERNAL),
    ("a", INTERNAL, INTERNAL),
    # (b) internal client/project names — all internal
    ("b", INTERNAL, INTERNAL),
    ("b", INTERNAL, INTERNAL),
    ("b", INTERNAL, INTERNAL),
    ("b", INTERNAL, INTERNAL),
    ("b", INTERNAL, INTERNAL),
    ("b", INTERNAL, INTERNAL),
    ("b", INTERNAL, INTERNAL),
    ("b", INTERNAL, INTERNAL),
    ("b", INTERNAL, INTERNAL),
    # (c) internal infra
    ("c", INTERNAL, INTERNAL),
    ("c", INTERNAL, INTERNAL),
    ("c", INTERNAL, INTERNAL),
    ("c", r"\b(192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+|10\.\d+\.\d+\.\d+)\b",
     "LAN/private IP address"),
    # (d) personal identifiers — all internal
    ("d", INTERNAL, INTERNAL),
    ("d", INTERNAL, INTERNAL),
    # (e) credential literal shapes
    ("e", r"Bearer [A-Za-z0-9_\-.]{20,}", "bearer credential literal"),
    ("e", r"(?i)\b(token|api_key|apikey|password|secret)\s*[=:]\s*[\"'][^\"']{16,}[\"']",
     "credential literal in assignment"),
    # (f) private repo/org refs
    ("f", INTERNAL, INTERNAL),
    ("f", INTERNAL, INTERNAL),
    ("f", r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b",
     "intrasystem record id (UUID v4)"),
]


def _config_error(message: str) -> None:
    print(message, file=sys.stderr)
    sys.exit(3)


def load_internal() -> list[tuple[str, str, str]]:
    """(class, regex, description) per line of the private blocklist file;
    an empty list when the file does not exist (a published tree)."""
    if not INTERNAL_BLOCKLIST.is_file():
        return []
    entries: list[tuple[str, str, str]] = []
    for raw in INTERNAL_BLOCKLIST.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        cls, sep, rest = line.partition(" | ")
        pattern, tail, description = rest.rpartition(" | ")
        if cls not in set("abcdef") or not (
                sep and tail and pattern.strip() and description.strip()):
            _config_error(f"gate: bad internal blocklist line: {raw!r} "
                          "(want: class | regex | description)")
        try:
            re.compile(pattern)
        except re.error as exc:
            _config_error(f"gate: internal blocklist line does not compile: {raw!r} ({exc})")
        entries.append((cls, pattern, description.strip()))
    return entries


def compile_blocklist() -> tuple[list[tuple[str, re.Pattern, str]], bool]:
    """The compiled (class, regex, description) list in spine order, and
    whether the private blocklist file was present."""
    internal = load_internal()
    slots = sum(1 for _, pattern, _ in SPINE if pattern is INTERNAL)
    if internal and len(internal) != slots:
        _config_error(f"gate: {INTERNAL_BLOCKLIST.name} has {len(internal)} entries but this "
                      f"gate has {slots} INTERNAL slots — one line per slot, in spine order")
    filled = iter(internal)
    compiled: list[tuple[str, re.Pattern, str]] = []
    for cls, pattern, description in SPINE:
        if pattern is INTERNAL:
            if not internal:
                continue
            file_cls, pattern, description = next(filled)
            if file_cls != cls:
                _config_error(f"gate: internal blocklist entry '{pattern}' is declared class "
                              f"{file_cls} but sits in a class-{cls} slot of the spine")
        flags = re.IGNORECASE if cls not in CASE_SENSITIVE_CLASSES else 0
        compiled.append((cls, re.compile(pattern, flags), description))
    return compiled, bool(internal)


def load_allowlist(path: Path) -> list[tuple[str, str, str]]:
    entries: list[tuple[str, str, str]] = []
    if not path.is_file():
        return entries
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) != 3:
            print(f"gate: bad allowlist line: {raw!r} (want path-glob | regex | reason)",
                  file=sys.stderr)
            sys.exit(3)
        entries.append((parts[0], parts[1], parts[2]))
    return entries


def tracked_files(root: Path) -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-c", "-m", "--exclude-standard"],
        capture_output=True, text=True, check=True,
    )
    return [l for l in out.stdout.splitlines() if l]


def directory_files(root: Path) -> list[str]:
    """Every file under root, repository-relative and sorted; .git is skipped."""
    files: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(name for name in dirnames if name != ".git")
        for name in sorted(filenames):
            files.append(os.path.relpath(os.path.join(dirpath, name), root).replace(os.sep, "/"))
    return files


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Public-readiness blocklist gate.")
    parser.add_argument("--list", action="store_true", help="show allowed hits")
    parser.add_argument("--root", type=Path,
                        help="scan this directory tree instead of the tracked tree of this "
                             "repository (its own allowlist applies)")
    parser.add_argument("--strict", action="store_true",
                        help="honor only the reviewed allowlist of this gate's own repository — "
                             "never the scanned tree's one (used by the public mirror on the "
                             "exported tree)")
    parser.add_argument("--scan-allowlist-copy", action="store_true",
                        help="also scan the allowlist file carried by the scanned tree against "
                             "the class-(a) machine-path patterns, with no exemptions "
                             "(used by the public mirror: a published allowlist must not "
                             "quote identity needles, CR-090 wave)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root = args.root.resolve() if args.root else REPO
    if not root.is_dir():
        _config_error(f"gate: --root is not a directory: {args.root}")
    compiled, has_internal = compile_blocklist()
    # --strict never trusts the scanned tree's allowlist: only the reviewed
    # file of this gate's own repository decides (a published tree — where
    # this script ships without .ci/ — runs with no allowlist at all).
    allow = load_allowlist(PRIVATE_ALLOWLIST if args.strict else root / ALLOWLIST_REL)
    skip = SKIP_PATHS
    violations: list[tuple[str, int, str, str, str]] = []  # file, line, cls, desc, text
    allowed_hits: list[tuple[str, int, str, str]] = []

    for rel in (directory_files(root) if args.root else tracked_files(root)):
        if rel in skip:
            continue
        fp = root / rel
        try:
            # a symlink is its target path, never the content it points to
            text = os.readlink(fp) if (args.root and fp.is_symlink()) else \
                fp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            for cls, rx, desc in compiled:
                m = rx.search(line)
                if not m:
                    continue
                hit = m.group(0)
                matched = any(
                    fnmatch.fnmatch(rel, glob) and re.search(pat, hit, re.IGNORECASE)
                    for glob, pat, _reason in allow
                )
                if matched:
                    allowed_hits.append((rel, lineno, cls, hit))
                else:
                    violations.append((rel, lineno, cls, desc, line.strip()[:160]))
                break  # one class per line is enough to flag it

    # --scan-allowlist-copy: the allowlist file is itself on the public
    # surface, so an entry quoting a class-(a) machine path publishes that
    # path in the very line written to hide it. This pass scans the copy in
    # the exported tree with NO exemptions and no SKIP_PATHS for it (CR-090
    # wave; the manual path tolerated it because a human read the diff).
    if args.scan_allowlist_copy:
        cfg_rel = ALLOWLIST_REL.as_posix()
        fp = root / ALLOWLIST_REL
        try:
            text = fp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""  # absent copy is not an error — the manifest may change
        for lineno, line in enumerate(text.splitlines(), start=1):
            for cls, rx, desc in compiled:
                if cls != "a":
                    continue
                if rx.search(line):
                    violations.append((cfg_rel, lineno, cls,
                                       f"{cfg_rel} quotes a class-(a) needle "
                                       f"({desc}) — fix the quoted content in the "
                                       f"private repository, then remove the entry",
                                       line.strip()[:160]))
                    break

    if not has_internal:
        print(f"ℹ public-readiness gate: {ALLOWLIST_REL.parent / INTERNAL_BLOCKLIST.name} is "
              "not present in this tree — scanning with the generic patterns only")
    if args.list or allowed_hits:
        for rel, lineno, cls, hit in allowed_hits:
            print(f"  allowed [{cls}] {rel}:{lineno}: {hit[:60]}")
        print(f"allowlisted hits: {len(allowed_hits)} "
              f"(see {ALLOWLIST_REL.as_posix()} for reasons)")
    if args.strict:
        if violations:
            print(f"PUBLIC-READINESS GATE (strict): FAIL — {len(violations)} blocklist hit(s) "
                  "outside the reviewed allowlist:\n")
            for rel, lineno, cls, desc, text in violations:
                print(f"  [{cls}] {desc}\n      {rel}:{lineno}: {text}")
            print("\nThe mirror honors only the private reviewed allowlist: fix the content "
                  "in the private repository, keep it under an excluded path "
                  "(public-surface.txt), or — for a deliberate mention only — add an exact "
                  "entry with a reason to .ci/public-readiness-allowlist.txt.")
            return 2
        print("✓ public-readiness gate (strict): no blocklist hits outside the reviewed "
              "allowlist")
        return 0
    if violations:
        print(f"PUBLIC-READINESS GATE: FAIL — {len(violations)} blocklist hit(s) "
              f"outside the allowlist:\n")
        for rel, lineno, cls, desc, text in violations:
            print(f"  [{cls}] {desc}\n      {rel}:{lineno}: {text}")
        print("\nFix the content, or (only for intentional mentions) add an "
              "exact entry to .ci/public-readiness-allowlist.txt with a reason.")
        return 2
    print("✓ public-readiness gate: no blocklist hits outside the allowlist")
    return 0


if __name__ == "__main__":
    sys.exit(main())

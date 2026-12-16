"""The zone table of a commit: the classes of the rules file over the whole file list.

Design section 4.3 and contract section 3.2. A commit is read through its
object database alone — ``git ls-tree -r --long`` once, ``git cat-file
--batch`` once for the lines of every file — so ``zones`` consults no working
tree and no index. It is the one command that may run against a checkout
nobody may touch beyond its objects: with ``--state`` given it runs no git
command but those two, and it resolves its pin with ``gitutil.resolve``.

Grouping is over the whole list, never over adjacent lines: a directory whose
files are separated in path order by those of a nested package is one zone.
Lines are counted at the pin.

Zone names are the keys of the ledger's table:

    ``<directory>`` and ``<directory> (test)``
        a ``group = "directory"`` class; ``<directory>`` is the directory of
        the path, ``(root)`` for a file at the tree root. A class with a
        ``test`` glob yields both zones even when the test zone holds no file
        — the prototype prints it with ``0 files, 0 lines``. A class without a
        ``test`` glob yields the production zone only.
    ``<class name>``
        a ``group = "one"`` class: always in the table, with or without files.

A file no class takes is ``UNCLASSIFIED`` and the refusal names it. A file of
an ``excluded`` class leaves the perimeter and is counted per class.

Prototype format.  ``zones --format prototype`` reproduces ``gen-zones.sh``
of the reference project's cascade below its two header lines (tree, commit, stamp):
the preamble and the two section headings are declared in ``[prototype]`` of
the rules file; every directory zone is printed, an empty one included; a
``one`` zone is printed only when it holds a file. What the rules file
transcribes of the prototype is carried by tests/fixtures/cascade_reference.
"""

from __future__ import annotations

import argparse
import posixpath
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from gcw_cascade import CascadeError, emit
from gcw_cascade.gitutil import TreeEntry, entry_line_counts, ls_tree, records_hash, resolve
from gcw_cascade.rules import Class, Rules, class_matchers, load_rules

if TYPE_CHECKING:  # the command line imports this module lazily
    from gcw_cascade.cli import Session

#: Suffix of the test zone of a package: ``<directory> (test)``.
TEST_SUFFIX = " (test)"
#: The directory of a file at the tree root, as the prototype names it.
ROOT = "(root)"
PRODUCTION, TEST, ONE = "production", "test", "one"
FORMATS = ("text", "json", "prototype")
#: Unclassified files a refusal names before it says how many there are.
NAMED = 5


class ZonesError(CascadeError):
    """The table cannot be built: ``code`` is UNCLASSIFIED or ZONE-NAME-DUP."""


@dataclass(frozen=True)
class Zone:
    """One zone of the table at a commit."""

    name: str  # the key of the ledger's table
    title: str  # the heading the prototype prints after ``ZONE  ``
    kind: str  # "production" | "test" | "one"
    files: tuple[str, ...]  # in path order
    lines: int
    hash: str  # sha256 over the zone's ls-tree records
    test_of: str | None = None  # a test zone: its production zone
    web_facing: bool = False  # the class declared itself on the network's perimeter

    @property
    def empty(self) -> bool:
        return not self.files


@dataclass(frozen=True)
class Table:
    """The zones of one commit, in table order: directory zones, then ``one`` zones."""

    pin: str
    zones: dict[str, Zone]
    excluded: dict[str, tuple[str, ...]]  # exclusion class -> its files, in path order
    lines_of: dict[str, int]  # every classified file -> its lines at the pin

    @property
    def files(self) -> int:
        return sum(len(zone.files) for zone in self.zones.values())

    @property
    def lines(self) -> int:
        return sum(zone.lines for zone in self.zones.values())

    def of_kind(self, *kinds: str) -> tuple[Zone, ...]:
        return tuple(zone for zone in self.zones.values() if zone.kind in kinds)

    def hashes(self) -> dict[str, str]:
        """The table as the ledger records it: zone -> file-list hash."""
        return {name: zone.hash for name, zone in self.zones.items()}


def test_zone(zone: str) -> str:
    """The name of the test zone of the production zone ``zone``."""
    return zone + TEST_SUFFIX


def is_test_zone(zone: str) -> bool:
    return zone.endswith(TEST_SUFFIX)


def package_of(zone: str) -> str:
    """The production zone of a test zone; ``zone`` itself when it is none."""
    return zone[: -len(TEST_SUFFIX)] if is_test_zone(zone) else zone


def read_table(rules: Rules, repo: Path, commit: str) -> Table:
    """List ``commit`` once and classify every file by the first class that takes it."""
    entries = ls_tree(repo, commit)
    counts = entry_line_counts(repo, entries) if entries else {}
    matchers = class_matchers(rules)

    files_of: dict[str, list[str]] = {}  # directory zones, in order of first appearance
    owners: dict[str, Class] = {}
    single: dict[str, list[str]] = {}  # "one" zones, in class order
    excluded: dict[str, list[str]] = {}
    lost: list[str] = []

    def claim(name: str, klass: Class, bucket: dict[str, list[str]]) -> None:
        taken = owners.setdefault(name, klass)
        if taken is not klass:
            raise ZonesError(
                "ZONE-NAME-DUP",
                f"zone {name} comes from class {taken.name} and from class {klass.name}: "
                "give one of them another name, or exclude the files from one",
            )
        bucket.setdefault(name, [])

    # A "one" zone is in the table whether or not it holds a file: an empty
    # one is where a later file lands, and its pack is declared before that.
    for klass, _ in matchers:
        if klass.group == "one":
            claim(klass.name, klass, single)

    for entry in entries:
        if entry.type != "blob":
            # A gitlink (a vendored submodule, mode 160000) is not file
            # content: the projection (zone_files, brief.classify) counts
            # blobs only, and so does the table (wave-2 Q-1).
            continue
        path = entry.path
        for klass, matcher in matchers:
            if not matcher.match(path):
                continue
            if klass.group == "excluded":
                excluded.setdefault(klass.name, []).append(path)
            elif klass.group == "one":
                claim(klass.name, klass, single)
                single[klass.name].append(path)
            elif klass.test is not None:
                package = posixpath.dirname(path) or ROOT
                # Both zones of the package are opened by its first file, the
                # production zone first — the order the prototype prints them.
                claim(package, klass, files_of)
                claim(test_zone(package), klass, files_of)
                name = test_zone(package) if matcher.test.match(path) else package
                files_of[name].append(path)
            else:
                package = posixpath.dirname(path) or ROOT
                claim(package, klass, files_of)
                files_of[package].append(path)
            break
        else:
            lost.append(path)
    if lost:
        named = ", ".join(lost[:NAMED]) + (f" and {len(lost) - NAMED} more" if len(lost) > NAMED else "")
        raise ZonesError(
            "UNCLASSIFIED",
            f"no class of the rules file takes {len(lost)} file(s): {named}",
        )

    by_path = {entry.path: entry for entry in entries}

    def zone(name: str, bucket: dict[str, list[str]], kind: str, title: str, test_of: str | None) -> Zone:
        files = tuple(bucket[name])
        return Zone(
            name=name,
            title=title,
            kind=kind,
            files=files,
            lines=sum(counts.get(item, 0) for item in files),
            hash=records_hash([by_path[item] for item in files]),
            test_of=test_of,
            web_facing=owners[name].web_facing,
        )

    table: dict[str, Zone] = {}
    for name, files in files_of.items():
        if is_test_zone(name):
            package = package_of(name)
            table[name] = zone(name, files_of, TEST, f"{package} — tests", package)
        else:
            table[name] = zone(name, files_of, PRODUCTION, f"{name} — production", None)
    for klass in rules.classes:
        if klass.group == ONE:
            name = klass.name
            table[name] = zone(name, single, ONE, str(klass.title), None)
    classified = [item for bucket in (files_of, single) for files in bucket.values() for item in files]
    return Table(
        pin=commit,
        zones=table,
        excluded={name: tuple(files) for name, files in excluded.items()},
        lines_of={item: counts.get(item, 0) for item in classified},
    )


def build_zones(rules: Rules, repo: Path, commit: str) -> dict[str, Zone]:
    """The zone table of ``commit`` (the signature lane A2 calls): name -> Zone."""
    return read_table(rules, repo, commit).zones


# --- output: three formats of one table ---


def _block(table: Table, zone: Zone, plural: bool) -> list[str]:
    files = f"{len(zone.files)} files" if plural else _count(len(zone.files), "file")
    lines = f"{zone.lines} lines" if plural else _count(zone.lines, "line")
    return [
        f"ZONE  {zone.title}  ({files}, {lines})",
        *(f"  {path}  {table.lines_of[path]}" for path in zone.files),
    ]


def _count(number: int, noun: str) -> str:
    from gcw_cascade import count  # the package-level pluralizer (F-12: one copy)

    return count(number, noun)


def prototype_lines(table: Table, rules: Rules) -> list[str]:
    """The form of ``gen-zones.sh`` below its two header lines."""
    shape = rules.prototype
    out = [*shape.preamble, "", shape.section_packages]
    for zone in table.of_kind(PRODUCTION, TEST):
        out.extend(_block(table, zone, plural=True))
    out.extend(("", shape.section_other))
    for zone in table.of_kind(ONE):
        if not zone.empty:
            out.extend(_block(table, zone, plural=True))
    return out


def text_lines(table: Table) -> list[str]:
    code = table.of_kind(PRODUCTION, TEST)
    documents = [zone for zone in table.of_kind(ONE) if not zone.empty]
    empty = [zone for zone in table.zones.values() if zone.empty]
    out = [
        f"pin {table.pin}",
        f"zones {len(table.zones)} ({len(code)} code, {len(documents)} documents; {len(empty)} empty)"
        f"   files {table.files}   lines {table.lines}",
    ]
    for zone in table.zones.values():
        if zone.empty:
            out.append(f"ZONE  {zone.name}  (empty)")
            continue
        label = f"{zone.name} — {zone.title}" if zone.kind == ONE else zone.name
        out.append(f"ZONE  {label}  ({_count(len(zone.files), 'file')}, {_count(zone.lines, 'line')})")
        out.extend(f"  {path}  {table.lines_of[path]}" for path in zone.files)
    for name, files in table.excluded.items():
        out.append(f"excluded  {name}  ({_count(len(files), 'file')})")
    return out


def document(table: Table) -> dict[str, Any]:
    """The table as one JSON document (``--json``)."""
    return {
        "pin": table.pin,
        "files": table.files,
        "lines": table.lines,
        "excluded": {name: list(files) for name, files in table.excluded.items()},
        "zones": [
            {
                "name": zone.name,
                "title": zone.title,
                "kind": zone.kind,
                "files": list(zone.files),
                "lines": zone.lines,
                "hash": zone.hash,
                "test_of": zone.test_of,
                "web_facing": zone.web_facing,
            }
            for zone in table.zones.values()
        ],
    }


def pinned(session: Session, ns: argparse.Namespace) -> str:
    """The commit ``zones`` reads: ``--pin``, else the pin of the ledger."""
    return resolve(session.repo, ns.pin) if ns.pin else session.ctx.pin


def zones(session: Session, ns: argparse.Namespace) -> int:
    """``zones``: the zone table of the pin, in the format asked for."""
    rules = load_rules(Path(ns.rules)) if ns.rules else session.rules
    table = read_table(rules, session.repo, pinned(session, ns))
    if ns.format == "json" or session.json:
        emit(True, document(table))
    elif ns.format == "prototype":
        emit(False, {}, *prototype_lines(table, rules))
    else:
        emit(False, {}, *text_lines(table))
    return 0

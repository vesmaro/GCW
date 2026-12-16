"""The brief renderer of gcw-cascade — one self-contained brief per run.

Design section 4.7: the leg is a subagent without the Skill tool, so ``open``
renders ONE brief by inlining every reference it needs. The renderer reads
the contract files from the tool's own location (``<tool>/../references/``),
never through the home directory, and the stack profiles from the installed
skills root (``<tool>/../../stack-profile/``). The instrument adds no prose
of its own: every sentence of a brief is template or inlined reference; the
renderer supplies scalar values and data blocks only.

Substitution is literal and simultaneous (leg-brief.md note 2): one pass of
``re.sub`` over the whole template fills every placeholder at once, so a
substituted value is never scanned for placeholders again. After rendering
no ``{{`` remains — a leftover one is ``BRIEF-REF-MISSING``.

The budget: one input, one cap, tokens = UTF-8 bytes / 3.68 (design 4.7,
measured on the reference project). The total is refused above
``limits.brief_tokens`` — overridden per leg by the rules file's per-leg
table ``[limits.<leg>] brief_tokens`` (the strict parser's only override
shape; the same table is re-parsed by probe's none-declared reason reader,
the surviving second read of the file). ``{{ASVS_L2}}`` inlines the ASVS
companion's brief
part for a web-facing security pack — a pack so declared, or a pack with a
zone of a class so declared — and deletes the line otherwise; a missing
companion under that condition is ``BRIEF-REF-MISSING``, fail-closed
(lane B's ruling: the companion ships inside the skill).

Zone projection: the zone table lives in the ledger, but the brief, the
``close`` coverage arithmetic and ``attest`` also need each zone's file list
and line count at the pin. They are derived here from the rules file and
``gitutil`` only — the same first-match class rule the zones module uses
(``zones.py`` belongs to lane A1 and is called nowhere here: its ``Zone``
shape is not part of the frozen interface).
"""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from gcw_cascade import Refused
from gcw_cascade.gitutil import TreeEntry, entry_line_counts, ls_tree, records_hash
from gcw_cascade.ledger import Context
from gcw_cascade.primitives import digest_file, sanitize_path
from gcw_cascade.rules import Matcher, Rules, brief_budget

#: Reference files, resolved from the tool's own location.
TOOL_DIR = Path(__file__).resolve().parents[1]
REFERENCES_DIR = TOOL_DIR.parent / "references"
# SEC S-5: canonical installs keep the profiles beside the skill
# (skills/cascade-review/stack-profile); plugin installs resolve them as a
# sibling of the tool inside the plugin's own skills tree. Both locations
# are consulted, in that order.
STACK_PROFILE_DIRS = (
    TOOL_DIR.parent / "stack-profile",
    TOOL_DIR.parent.parent / "stack-profile",
)
#: The whole-line marker where a contract file's brief part starts.
BRIEF_MARKER = "<!-- gcw-cascade:brief -->"
POINTER_START = "<!-- gcw-cascade:pointer -->"
POINTER_END = "<!-- gcw-cascade:pointer-end -->"

#: The block placeholder names the renderer knows. The per-block numbers
#: (design 4.7) are guidance recorded in rules-file.md §6 — the enforced
#: budget is the rules-file total only (``limits.brief_tokens`` / the
#: per-leg table); ``ASVS_L2`` carries no enforced cap of its own: it
#: rides the leg's budget (about 17.6k tokens measured; lane B documents
#: the ruling). The contracts suite keeps its own test-local copy of the
#: numbers — pinned by that suite, not by this module.
BLOCK_NAMES: frozenset[str] = frozenset({
    "ZONES", "ASPECT", "ASVS_L2", "PASS_KINDS", "SCENARIO_MATRIX",
    "CATALOGUE", "REPORT_FORMAT", "FINDINGS_FORMAT", "STACK_PROFILES",
    "DECIDED",
})
#: The template of the leg brief itself, after its scalars are filled.
BYTES_PER_TOKEN = 3.68
#: ``{{NAME}}`` — capitals, digits and underscores: ``ASVS_L2`` carries a
#: digit, and a placeholder the scan cannot see is one it cannot render.
PLACEHOLDER = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
_TEST_ZONE = re.compile(r" \((test)\)$")

#: Extension → stack-profile skill file stem; languages without a profile
#: here (markdown, configuration) take none.
LANGUAGE_BY_SUFFIX = {
    ".go": "go",
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".rs": "rust",
    ".java": "java",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".kt": "kotlin",
    ".swift": "swift",
    ".rb": "ruby",
    ".php": "php",
    ".sh": "shell",
}


class BriefError(Refused):
    """A brief refuses to render: BRIEF-REF-MISSING or BRIEF-OVER-BUDGET."""


# --- reading the contract files ---


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise BriefError("BRIEF-REF-MISSING", f"{path}: {exc.strerror}") from None


def brief_part(name: str) -> str:
    """The brief part of a contract file: everything after the marker line.

    The notes before the marker are never rendered (lane B's implementer
    notes). A file without the marker is a missing reference.
    """
    text = _read(REFERENCES_DIR / name)
    marker = f"{BRIEF_MARKER}\n"
    index = text.find(marker)
    if index < 0:
        raise BriefError("BRIEF-REF-MISSING", f"{name}: no {BRIEF_MARKER} marker")
    return text[index + len(marker) :]


def pointer_template() -> str:
    """The pointer prompt standing between the two marker lines of leg-brief.md."""
    text = _read(REFERENCES_DIR / "leg-brief.md")
    start = text.find(POINTER_START)
    end = text.find(POINTER_END)
    if start < 0 or end < 0 or end < start:
        raise BriefError("BRIEF-REF-MISSING", "leg-brief.md: no pointer prompt markers")
    return text[start + len(POINTER_START) : end].strip("\n")


# --- zone projection: rules + pin, the same first-match rule as `zones` ---

# The sentinel zone of a file at the tree root, and its test-glob form.
# zones.py owns this naming (its ROOT and TEST_SUFFIX); the lane split
# delivers this module also as the single-file gcw_cascade.py, so the
# sentinels are duplicated here and never imported across the split —
# the projections pin test refuses a drift.
ROOT_ZONE = "(root)"
ROOT_TEST_ZONE = "(root) (test)"


def classify(rules: Rules) -> Callable[[str], str | None]:
    """``classify(path)``: the zone id of a path at the pin, or None.

    The FIRST class whose include globs match and whose exclude globs do not
    takes the file. A ``directory`` class names zones by directory, the
    optional ``test`` glob splitting off ``<dir> (test)``; a file at the
    tree root lands in the ``(root)`` zone — the same sentinel
    ``zones.read_table`` names, root test matches ``(root) (test)``; a
    ``one`` class names its zone after itself; an ``excluded`` class leaves
    the perimeter.
    """
    matchers = [(klass, Matcher(klass)) for klass in rules.classes]

    def classify_path(path: str) -> str | None:
        for klass, matcher in matchers:
            if not matcher.match(path):
                continue
            if klass.group == "excluded":
                return None
            if klass.group == "one":
                return klass.name
            directory = path.rsplit("/", 1)[0] if "/" in path else ""
            if not directory:
                is_test = klass.test is not None and matcher.test is not None and matcher.test.match(path)
                return ROOT_TEST_ZONE if is_test else ROOT_ZONE
            if klass.test and matcher.test is not None and matcher.test.match(path):
                return f"{directory} (test)"
            return directory
        return None

    return classify_path


def zone_files(
    rules: Rules, repo: Path, commit: str, entries: Sequence[TreeEntry] | None = None
) -> dict[str, tuple[str, ...]]:
    """Every zone of the commit with its file paths, in path order.

    ``entries`` accepts a listing the caller already holds — the pack view
    derives everything from ONE listing of the tree (design F-4).
    """
    place = classify(rules)
    zones: dict[str, list[str]] = {}
    for entry in entries if entries is not None else ls_tree(repo, commit):
        if entry.type != "blob":
            continue
        zone = place(entry.path)
        if zone is not None:
            zones.setdefault(zone, []).append(entry.path)
    return {name: tuple(paths) for name, paths in zones.items()}


@dataclass(frozen=True)
class PackZone:
    """One zone of a pack as the brief and the checks see it."""

    name: str
    files: tuple[str, ...]
    lines: dict[str, int]  # path -> line count
    test: bool  # a test zone (production looks never rest on it)

    @property
    def total_lines(self) -> int:
        return sum(self.lines.values())


@dataclass(frozen=True)
class PackView:
    """A zone pack resolved against the pin."""

    name: str
    zones: tuple[PackZone, ...]

    def file_count(self, zone: str) -> int:
        for item in self.zones:
            if item.name == zone:
                return len(item.files)
        return 0

    @property
    def production_files(self) -> tuple[str, ...]:
        """Files of the pack's production zones (test zones excluded), sorted."""
        return tuple(
            sorted(path for item in self.zones if not item.test for path in item.files)
        )

    @property
    def languages(self) -> tuple[str, ...]:
        seen = {
            LANGUAGE_BY_SUFFIX[Path(path).suffix]
            for item in self.zones
            for path in item.files
            if Path(path).suffix in LANGUAGE_BY_SUFFIX
        }
        return tuple(sorted(seen))


def pack_view(
    rules: Rules,
    ctx: Context,
    repo: Path,
    pack_name: str,
    *,
    only: Sequence[str] | None = None,
) -> PackView:
    """Resolve the pack ``pack_name`` against the pin of the ledger.

    The zone names and their hashes come from the ledger's table — the one
    ``init`` recorded and the 67-zone parity test pins. The per-zone file
    list is derived from the rules globs at the pin and bound to that table
    by the file-list hash: the hash of the derived list must equal the
    recorded hash, else ``ZONE-PROJECTION-DRIFT`` names the zone and
    nothing is written.

    ``only`` restricts the zones listed (a resumed run lists its open zones).
    """
    pack = next((item for item in rules.packs if item.name == pack_name), None)
    if pack is None:
        raise Refused("UNKNOWN-PACK", f"no pack {pack_name!r} in the rules file")
    # One listing of the tree feeds the zone files, their hashes and their
    # line counts (design F-4) — never a listing per zone.
    entries = ls_tree(repo, ctx.pin)
    by_path = {entry.path: entry for entry in entries}
    files = zone_files(rules, repo, ctx.pin, entries=entries)
    wanted = set(only) if only is not None else set(pack.zones)
    wanted_paths = [path for name in pack.zones if name in wanted for path in files.get(name, ())]
    lines = entry_line_counts(repo, [by_path[path] for path in wanted_paths])
    zones: list[PackZone] = []
    for name in pack.zones:
        if name not in wanted:
            continue
        view = ctx.zones.get(name)
        if view is None:
            raise Refused(
                "UNKNOWN-PACK",
                f"pack {pack_name!r} names zone {name!r}, which the ledger's table does not hold",
            )
        paths = files.get(name, ())
        derived = records_hash([by_path[path] for path in paths])
        if derived != view.hash:
            raise Refused(
                "ZONE-PROJECTION-DRIFT",
                f"zone {name}: the projection and the recorded table disagree — "
                f"the rules globs project {len(paths)} files with list hash "
                f"{derived[:19]}, the ledger's table recorded {view.hash[:19]}",
            )
        zones.append(
            PackZone(
                name=name,
                files=paths,
                lines={path: lines[path] for path in paths},
                test=bool(_TEST_ZONE.search(name)),
            )
        )
    return PackView(name=pack.name, zones=tuple(zones))


# --- the lenient extras of the rules file (contract §8 item 8) ---


def pack_web_facing(rules: Rules, pack_name: str, pack: PackView) -> bool:
    """Whether this PACK is web-facing, by the ruling's two tests.

    True when the ``[[pack]]`` table itself is declared ``web_facing = true``,
    or when a zone OF THE PACK belongs to a class so declared — decided by
    the first-match class rule over the pack's own files, never by judgment.
    Both flags come from the frozen ``Rules`` objects (the parser has carried
    them since the ASVS ruling); there is no second parser of the file.
    """
    declared = next((item for item in rules.packs if item.name == pack_name), None)
    if declared is not None and declared.web_facing:
        return True
    facing = {klass.name for klass in rules.classes if klass.web_facing}
    if not facing:
        return False
    matchers = [(klass, Matcher(klass)) for klass in rules.classes]
    for zone in pack.zones:
        for file_path in zone.files:
            for klass, matcher in matchers:
                if matcher.match(file_path):
                    if klass.name in facing:
                        return True
                    break
    return False


def budget_tokens(rules: Rules, leg: str) -> int:
    """The brief budget of one leg: the per-leg table ``[limits.<leg>]``
    ``brief_tokens`` (the shape the ASVS ruling names for web-facing
    security packs) when declared, else ``limits.brief_tokens`` — read
    from the frozen ``Rules``, one parser of the file.
    """
    return brief_budget(rules.limits, leg)


# --- rendering ---


@dataclass(frozen=True)
class Rendered:
    """One rendered brief: its text, its pointer prompt, what went into it."""

    text: str
    pointer: str
    inlined: dict[str, str]  # reference path -> sha256, the ledger's `inlined`
    inputs: dict[str, int]  # input name -> tokens, for the budget report


def tokens(text: str) -> float:
    """The token estimate of one input: UTF-8 bytes / 3.68 (design 4.7)."""
    return len(text.encode("utf-8")) / BYTES_PER_TOKEN


def _substitute(template: str, values: Mapping[str, str]) -> str:
    """Replace every ``{{NAME}}`` in one pass; no value is ever re-scanned."""

    def one(match: re.Match[str]) -> str:
        return values.get(match.group(1), match.group(0))

    return PLACEHOLDER.sub(one, template)


def _blocks_from_lines(template: str, values: Mapping[str, str]) -> tuple[str, set[str]]:
    """Replace the standalone block-placeholder lines; return the rest and the hits."""
    out: list[str] = []
    filled: set[str] = set()
    for line in template.split("\n"):
        match = PLACEHOLDER.fullmatch(line.strip())
        if match and match.group(1) in values:
            out.append(values[match.group(1)])
            filled.add(match.group(1))
        else:
            out.append(line)
    return "\n".join(out), filled


def render(
    *,
    scalars: dict[str, str],
    zones_block: str,
    aspect_block: str,
    aspect_sources: Sequence[Path],
    pass_kinds_block: str,
    scenario_block: str,
    catalogue_block: str,
    stack_block: str,
    decided_block: str,
    budget: int,
    asvs_block: str | None = None,
    tracked_profiles: Sequence[Path] | None = None,
) -> Rendered:
    """Render the leg brief of one run from the contract templates.

    Every block content is prepared by the caller (``runs_open``); this
    function measures, substitutes and refuses. ``asvs_block`` is the
    rendered `{{ASVS_L2}}` line: the brief part of the ASVS companion for a
    web-facing security pack, or ``None`` — then the whole line is deleted,
    no empty line left. The companion's whole-file digest enters the
    inlined set only when it was actually inlined.

    The inlined set names every reference that entered the brief, with the
    digest of its whole file.
    """
    leg_template = brief_part("leg-brief.md")
    report = brief_part("report-format.md")
    findings = brief_part("findings-format.md")
    blocks: dict[str, str] = {
        "ZONES": zones_block,
        "ASPECT": aspect_block,
        "PASS_KINDS": pass_kinds_block,
        "SCENARIO_MATRIX": scenario_block,
        "CATALOGUE": catalogue_block,
        "REPORT_FORMAT": report,
        "FINDINGS_FORMAT": findings,
        "STACK_PROFILES": stack_block,
        "DECIDED": decided_block,
    }
    if asvs_block is None:
        leg_template = "\n".join(
            line for line in leg_template.split("\n") if line.strip() != "{{ASVS_L2}}"
        )
    else:
        blocks["ASVS_L2"] = asvs_block
    template_only, _ = _blocks_from_lines(leg_template, {name: "" for name in blocks})
    filled_scalars = {
        name: value for name, value in scalars.items() if name not in BLOCK_NAMES
    }
    template_only = _substitute(template_only, filled_scalars)
    inputs = {"leg-brief": tokens(template_only)}
    for name, content in blocks.items():
        inputs[name] = tokens(content)
    total = sum(inputs.values())
    if total > budget:
        detail = "; ".join(f"{name} {value:.0f}t" for name, value in inputs.items())
        raise BriefError(
            "BRIEF-OVER-BUDGET",
            f"the brief of pack {scalars['PACK']} takes {total:.0f} tokens "
            f"over the budget of {budget} ({detail}) — narrow the pack",
        )
    body, filled = _blocks_from_lines(leg_template, blocks)
    body = _substitute(body, filled_scalars)
    leftover = PLACEHOLDER.search(body)
    if leftover:
        raise BriefError(
            "BRIEF-REF-MISSING",
            f"{leftover.group(0)} has no row in the placeholder tables",
        )
    pointer = _substitute(pointer_template(), filled_scalars)
    inlined = {
        f"references/{path.relative_to(REFERENCES_DIR).as_posix()}": digest_file(path.read_bytes())
        for path in aspect_sources
    }
    if asvs_block is not None:
        inlined["references/owasp-asvs-l2.md"] = digest_file(
            (REFERENCES_DIR / "owasp-asvs-l2.md").read_bytes()
        )
    for name in ("pass-kinds.md", "scenario-matrix.md", "report-format.md", "findings-format.md"):
        inlined[f"references/{name}"] = digest_file((REFERENCES_DIR / name).read_bytes())
    for path in tracked_profiles or ():
        # Q4-1: the key is the path's position relative to the same base
        # close resolves every inlined name against (TOOL_DIR.parent) —
        # whichever STACK_PROFILE_DIRS entry supplied the file
        inlined[os.path.relpath(path, TOOL_DIR.parent).replace(os.sep, "/")] = digest_file(path.read_bytes())
    return Rendered(text=body, pointer=pointer, inlined=inlined, inputs=inputs)


def zones_block(view: PackView) -> str:
    """The ``{{ZONES}}`` data block: per zone its id, file count, line count, files."""
    lines: list[str] = []
    for zone in view.zones:
        lines.append(f"{zone.name}: {len(zone.files)} files, {zone.total_lines} lines")
        for path in zone.files:
            # OBS wave B: the ls-tree names are cross-boundary data — a
            # hostile repository picks them (CWE-117/150); the render goes
            # through the leaf's sanitize_path (repr only when hostile,
            # byte-identical passthrough on a clean name).
            lines.append(f"  {sanitize_path(path)} — {zone.lines.get(path, 0)}")
    return "\n".join(lines)


def aspect_block(leg: str) -> tuple[str, list[Path]]:
    """The ``{{ASPECT}}`` block: the leg's aspect file, in full."""
    source = REFERENCES_DIR / "legs" / f"{leg}.md"
    return _read(source), [source]


def asvs_block() -> str:
    """The ``{{ASVS_L2}}`` block: the brief part of the ASVS companion.

    The brief part only — everything after the file's ``<!-- gcw-cascade:brief
    -->`` marker, the notes never render. A missing file or marker is
    ``BRIEF-REF-MISSING``: the companion ships inside the skill, so its
    absence is a broken install and the render refuses, fail-closed.
    """
    return brief_part("owasp-asvs-l2.md")


def stack_profiles_block(view: PackView, *, track: list[Path] | None = None) -> str:
    """The ``{{STACK_PROFILES}}`` block: the pack languages' profiles, in full.

    ``track`` collects the profile files actually inlined — the caller adds
    their digests to the run's ``inlined`` set (Q-5: the set names every
    reference that entered the brief, and close re-hashes each one)."""
    parts: list[str] = []
    for language in view.languages:
        candidates = [directory / f"{language}.md" for directory in STACK_PROFILE_DIRS]
        path = next((candidate for candidate in candidates if candidate.is_file()), None)
        if path is None:
            # Fail-closed (SEC S-5, the ASVS companion precedent): a plugin
            # install must never silently render briefs without the stack
            # checklists — the leg would review without its language map.
            raise BriefError(
                "BRIEF-REF-MISSING",
                f"no stack profile for {language!r}: expected one of "
                + ", ".join(str(candidate) for candidate in candidates),
            )
        parts.append(_read(path))
        if track is not None:
            track.append(path)
    return "\n\n".join(parts)


def pass_kinds_block() -> str:
    return _read(REFERENCES_DIR / "pass-kinds.md")


def scenario_block() -> str:
    return _read(REFERENCES_DIR / "scenario-matrix.md")


def catalogue_block(state: Path) -> tuple[str, str]:
    """The ``{{CATALOGUE}}`` block and the sha256 of the catalogue file.

    Q10-4: the digest is taken over the RAW bytes — the same bytes
    ``close`` re-hashes (``digest_file`` over ``read_bytes``). Hashing the
    decoded text would make a CRLF catalogue bind one hash at open and
    another at close."""
    path = state / "catalogue.md"
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise BriefError("BRIEF-REF-MISSING", f"{path}: {exc.strerror}") from None
    return raw.decode("utf-8"), "sha256:" + hashlib.sha256(raw).hexdigest()


def catalogue_ids(state: Path) -> set[str]:
    """The defect-class ids the catalogue declares, leniently.

    A class line names its id first — ``DC-11 — shared state without
    synchronisation`` — so the id is the leading token of a list line.
    """
    ids: set[str] = set()
    try:
        text = (state / "catalogue.md").read_text(encoding="utf-8")
    except OSError:
        return ids
    for line in text.splitlines():
        match = re.match(r"\s*(?:[-*]\s*)?`?([A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+)`?\s*[—–:\-]", line)
        if match:
            ids.add(match.group(1))
    return ids

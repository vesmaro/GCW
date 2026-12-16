"""Contract tests of skill `cascade-review` — plugin `gcw-cascade`, lane B of the epic `cascade-fullproject`.

What is pinned here (design "Whole-project cascade review", revision 2: sections 2, 3.1-3.3,
4.3, 4.7; the Tech Lead's rulings on the gate G0 of 2026-11-24):

* the layout of the skill: every reference of the design's table exists and is linked from the
  entry; the entry is at most 200 lines and carries its passport;
* the seventeen method rules (1–15 the owner-ratified method as amended 2026-12-04, 16–17 the
  wave cycle of the same directive): byte-for-byte equal to the block of instruction
  `cascade-fullproject`;
* the wave cycle: the termination floor of two consecutive clean waves in the entry and in rule
  16, the closure states without a deferral lane in rule 17 and in the findings and fix formats,
  the five-leg set in the entry's command table and in the rules-file schema, the wave-ledger
  block in every report template;
* the security aspect: the bodies of five skills of the senior security engineer, byte-equal to
  their sources, between markers; the scope first, the threat questions last;
* the companion of the security leg: the pinned version, hash and count of OWASP ASVS;
* the seven edits of the reference example, each in the reference the design names;
* the twelve owner-named classes, in the owner's order; the two classes from the data, marked;
* no dangling canon id, no bare name of the skill, no repository path of an instruction;
* the diff-only default (CR-059): the registry preamble, the entry's scope line, the
  instruction's §1 contract outside the frozen rules block, the dispatch template's
  scope line and placeholders;
* every brief input within its cap and the total within the rules-file budget;
* every subcommand and flag of the entry's command table present in the instrument's help.

Two references are GENERATED, and this file is their generator, so that "mechanical" is a
checkable claim rather than a note:

    python3 -I -B tests/test_cascade_contracts.py asvs <export.csv> references/owasp-asvs-l2.md
    python3 -I -B tests/test_cascade_contracts.py assets references/legs/security.md <skills root>

No test imports code from the skill carrier: every check reads text, and the instrument is
driven only as a subprocess, from a copy, never from another lane's tree.
"""
from __future__ import annotations

import ast
import csv
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

try:
    import pytest
except ModuleNotFoundError:  # the generator runs under `python3 -I`, where pytest is not importable
    pytest = None


def parametrize(names: str, values: tuple) -> object:
    """`pytest.mark.parametrize`; a no-op when this file runs as the generator."""
    if pytest is None:
        return lambda function: function
    return pytest.mark.parametrize(names, values)

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "plugins" / "gcw-cascade" / "skills" / "cascade-review"
REF = SKILL / "references"
ENTRY = SKILL / "SKILL.md"

#: Every reference file of the skill: the twenty of the design's table and the companion.
REFERENCES = (
    "method.md",
    "scenario-matrix.md",
    "catalogue-template.md",
    "leg-brief.md",
    "legs/security.md",
    "legs/quality.md",
    "legs/design.md",
    "legs/docs.md",
    "legs/code.md",
    "pass-kinds.md",
    "report-format.md",
    "findings-format.md",
    "fix-brief.md",
    "integrator-brief.md",
    "diff-cascade-brief.md",
    "catalogue-compiler-brief.md",
    "report-templates.md",
    "resume.md",
    "analyzers.md",
    "pitfalls.md",
    "rules-file.md",
    "owasp-asvs-l2.md",
)
LEGS = ("security", "quality", "design", "docs", "code")

#: The rule block, delimited by the same two markers in the instruction and in the method.
RULES_BEGIN = "<!-- cascade-fullproject:rules-begin -->"
RULES_END = "<!-- cascade-fullproject:rules-end -->"
INSTRUCTION_SOURCES = (
    REPO / ".github" / "instructions" / "cascade-fullproject.instructions.md",
    REPO / "instructions" / "cascade-fullproject.instructions.md",
)

#: The notes convention of the files a brief inlines (see `leg-brief.md`): everything above this
#: line is an implementer note, the part below is the brief input.
BRIEF_MARK = "<!-- gcw-cascade:brief -->"

#: The assets of the security aspect, in the order the Tech Lead ruled.
SECURITY_ASSETS = (
    "owasp-asvs-checklist",
    "threat-modeling",
    "secrets-hygiene",
    "supply-chain-security",
    "iam-review",
)
ASSET_BEGIN = "<!-- gcw-cascade:asset-begin {} -->"
ASSET_END = "<!-- gcw-cascade:asset-end -->"
#: The fence that holds an asset body verbatim between its markers (see `asset_block`).
ASSET_FENCE = "````markdown"

#: The pin of the companion: OWASP ASVS 5.0.0, levels 1 and 2, cumulative.
ASVS_VERSION = "5.0.0"
ASVS_URL = (
    "https://github.com/OWASP/ASVS/raw/v5.0.0/5.0/docs_en/"
    "OWASP_Application_Security_Verification_Standard_5.0.0_en.csv"
)
ASVS_SHA256 = "98c8fe911b9edb403af8ee05d3ce8201ecac2659e313b053890a62847cdcf680"
ASVS_LEVELS = ("1", "2")
ASVS_PER_LEVEL = {"1": 70, "2": 183, "3": 92}
ASVS_COUNT = sum(ASVS_PER_LEVEL[level] for level in ASVS_LEVELS)
ASVS_REQUIREMENT = re.compile(r"^- (V\d+\.\d+\.\d+) \(L([123])\) (.+)$")

#: Brief budget: one input, one cap, tokens = bytes / 3.68. The split is the default of design 4.7;
#: the two measured rows (the security aspect, the companion) come from rulings G0-7 and 5.
BYTES_PER_TOKEN = 3.68
CAPS = {
    "brief": 1_500,  # the template of `leg-brief.md`, scalars filled
    "zones": 1_100,
    "aspect": 3_000,
    "aspect_security": 3_500,  # measured 3,459: five verbatim skill bodies, their markers and fences are 2,480
    "pass_kinds": 500,
    "scenario_matrix": 1_800,
    "catalogue": 1_800,
    "report_format": 600,
    "findings_format": 600,
    "stack_profiles": 700,
    "decided": 300,
    "asvs_l2": 18_000,  # the companion, measured 17,647: security leg of a web-facing pack only
}
DEFAULT_BRIEF_TOKENS = 13_000

#: Scalar placeholders of the leg brief, filled with the examples of its own table.
SCALARS = {
    "RUN_ID": "w2-r-security-A",
    "WAVE": "2",
    "PASS": "R",
    "LEG": "security",
    "PACK": "A",
    "PIN": "bf3cde79ee40dc82d1393ebd7ffc86fda6f02b1a",
    "PROJECT": "example-project",
    "MODEL": "GLM 5.3 (z)",
    "REPO": "~/src/example-project",
    "TREE": "~/src/example-project/wt/cas-w2-r-security-A",
    "STATE": "~/.local/state/gcw-cascade/example-project",
    "RUN_DIR": "~/.local/state/gcw-cascade/example-project/runs/w2-r-security-A",
    "BRIEF": "~/.local/state/gcw-cascade/example-project/briefs/w2-r-security-A.md",
    "PYTHON": "/usr/bin/python3",
    "TOOL": "~/.zcode/skills/cascade-review/tool/gcw_cascade.py",
    "CORES": "0-3",
    "MEMORY_GB": "8",
    "PROBE_PATTERN": "*w2-r-security-A*",
    "FINDING_NEXT": "1",
    "ZONES_DONE": "none",
}


# --- helpers: text ---------------------------------------------------------------------


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def between(text: str, begin: str, end: str) -> str:
    """The text after `begin` up to `end`; a missing marker is an error, never an empty string."""
    start = text.index(begin) + len(begin)
    return text[start : text.index(end, start)]


def brief_input(path: Path) -> str:
    """The part of a file a brief inlines: everything after the line that is the notes marker.

    The notes mention the marker inside backticks, so the file is split on the LINE that equals
    the marker, never on the first occurrence of the string.
    """
    lines = read(path).split("\n")
    assert BRIEF_MARK in lines, f"{path.name}: no line {BRIEF_MARK}"
    return "\n".join(lines[lines.index(BRIEF_MARK) + 1 :])


def fill_scalars(text: str) -> str:
    """A template with its scalar placeholders filled, as the renderer does it."""
    for name, value in SCALARS.items():
        text = text.replace("{{" + name + "}}", value)
    return text


def tokens(text: str) -> float:
    return len(text.encode("utf-8")) / BYTES_PER_TOKEN


def strip_frontmatter(text: str) -> str:
    """The body of a skill: after the closing delimiter of the frontmatter, one final newline."""
    lines = text.split("\n")
    if lines and lines[0] == "---":
        close = lines.index("---", 1)
        lines = lines[close + 1 :]
    return "\n".join(lines).strip("\n").rstrip() + "\n"


def asset_body(leg: str, name: str) -> str:
    """The body of asset `name` in the security leg: the text inside its fence, between its markers."""
    found = re.search(
        re.escape(ASSET_BEGIN.format(name) + "\n\n" + ASSET_FENCE + "\n")
        + r"(.*?)"
        + re.escape(ASSET_FENCE + "\n\n" + ASSET_END + "\n"),
        leg,
        re.S,
    )
    assert found, f"asset {name}: no fenced block between its markers in the security leg"
    return found.group(1)


def asset_block(name: str, body: str) -> str:
    """An asset of the security leg: its markers, and the body verbatim inside a fence.

    The repository's markdown lint refuses a file with more than one top-level heading, and each
    body opens with its own; the fixer would otherwise put blank lines into it. A fence keeps the
    body byte for byte — the bodies carry three-backtick fences of their own, so this one has four.
    """
    return (
        ASSET_BEGIN.format(name) + "\n\n" + ASSET_FENCE + "\n" + body + ASSET_FENCE + "\n\n" + ASSET_END + "\n"
    )


# --- the generator of the companion ----------------------------------------------------


def render_asvs(csv_text: str) -> str:
    """The companion of the security leg, from the pinned export: one line per requirement."""
    rows = [row for row in csv.DictReader(io.StringIO(csv_text)) if row["L"] in ASVS_LEVELS]
    head = [
        f"# OWASP ASVS {ASVS_VERSION}: level 1 and level 2, cumulative",
        "",
        f"OWASP Application Security Verification Standard {ASVS_VERSION}, English. "
        f"{ASVS_COUNT} requirements: the {ASVS_PER_LEVEL['1']} of level 1 and the "
        f"{ASVS_PER_LEVEL['2']} of level 2. Level 3 is not included.",
        f"Source: the machine-readable export of the standard, <{ASVS_URL}>",
        f"sha256 of the export: `{ASVS_SHA256}`",
        "",
        "One line per requirement, the text of the standard unchanged. Walk the chapters relevant "
        "to each component; a gap is a finding in the findings format and cites the requirement id.",
        "",
    ]
    out = [
        "<!-- gcw-cascade:notes -->",
        "Implementer note. GENERATED FILE: never edited by hand. Everything from the top of the file "
        "to the line `<!-- gcw-cascade:brief -->` is a note; the part after it is the brief input of "
        "the `{{ASVS_L2}}` block (`leg-brief.md`), measured against its own cap.",
        "",
        "Regenerate from the pinned export; any other export is refused:",
        "",
        "```sh",
        "python3 -I -B tests/test_cascade_contracts.py asvs <export.csv> \\",
        "    plugins/gcw-cascade/skills/cascade-review/references/owasp-asvs-l2.md",
        "```",
        "",
        "A new release of the standard is a new pin: version, URL, hash and counts are constants of "
        "that test file and change there first.",
        "",
        BRIEF_MARK,
        "",
        *head,
    ]
    chapter = None
    for row in rows:
        if row["chapter_id"] != chapter:
            chapter = row["chapter_id"]
            if out[-1] != "":
                out.append("")  # a blank line before every heading: the repository's markdown lint
            out += [f"## {chapter} · {row['chapter_name']}", ""]
        out.append(f"- {row['req_id']} (L{row['L']}) {row['req_description']}")
    return "\n".join(out) + "\n"


def refresh_assets(leg: str, skills_root: Path) -> str:
    """The security leg with the five asset blocks replaced by the current bodies of the skills."""
    for name in SECURITY_ASSETS:
        block = asset_block(name, strip_frontmatter(read(skill_source(name, skills_root))))
        pattern = re.compile(
            re.escape(ASSET_BEGIN.format(name)) + r"\n.*?" + re.escape(ASSET_END) + r"\n", re.S
        )
        leg, count = pattern.subn(lambda _match: block, leg, count=1)  # a function: no escapes
        if count != 1:
            raise SystemExit(f"asset {name}: no marker pair in the security leg")
    return leg


def skill_source(name: str, skills_root: Path | None = None) -> Path:
    """Where a skill is read from: its plugin carrier, else the hub copy, else `skills_root`."""
    carriers = sorted((REPO / "plugins").glob(f"*/skills/{name}/SKILL.md"))
    if carriers:
        return carriers[0]
    hub = REPO / "skills" / name / "SKILL.md"
    if hub.is_file():
        return hub
    assert skills_root is not None, f"skill {name}: no source in this tree and no root given"
    return skills_root / name / "SKILL.md"


# --- the fifteen rules -----------------------------------------------------------------


def instruction_rules() -> list[str]:
    """The fifteen rule lines of instruction `cascade-fullproject`; [] while it is not in the tree."""
    for path in INSTRUCTION_SOURCES:
        if path.is_file():
            block = between(read(path), RULES_BEGIN, RULES_END)
            return [line for line in block.split("\n") if line.strip()]
    return []


def method_rules() -> list[str]:
    block = between(read(REF / "method.md"), RULES_BEGIN, RULES_END)
    return [line for line in block.split("\n") if line.strip()]


def test_method_block_is_byte_equal_to_the_instruction():
    rules = instruction_rules()
    if not rules:
        pytest.skip(
            "instruction `cascade-fullproject` is not in this tree yet (its lane has not landed); "
            "the equality is checked where the instruction exists, at the latest at integration"
        )
    method = read(REF / "method.md")
    instruction = next(path for path in INSTRUCTION_SOURCES if path.is_file())
    assert between(method, RULES_BEGIN, RULES_END) == between(
        read(instruction), RULES_BEGIN, RULES_END
    ), "the rule block of references/method.md differs from the instruction: the wording is "
    "changed in the instruction first, never in the copy"


def test_method_block_has_seventeen_numbered_rules():
    """Independent of the instruction: a skip of the equality test never hides a broken block."""
    rules = method_rules()
    assert [int(re.match(r"^(\d+)\. ", rule).group(1)) for rule in rules] == list(range(1, 18))
    assert all(rule.endswith(";") for rule in rules[:-1]), "rules 1-16 end with a semicolon"
    assert rules[-1].endswith("."), "rule 17 ends with a full stop"


def test_method_states_cause_and_instrument_for_every_rule():
    """Below the block each rule has its row: the number, its cause, its instrument of step 1."""
    method = read(REF / "method.md")
    table = method.split(RULES_END, 1)[1]
    rows = [line for line in table.split("\n") if re.match(r"^\| \d+ \|", line)]
    assert [int(re.match(r"^\| (\d+) \|", row).group(1)) for row in rows] == list(range(1, 18))
    for row in rows:
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        assert cells[1] and cells[2] and cells[3], f"rule row without a cause or an instrument: {row}"
        assert re.fullmatch(r"[1-4](, [1-4])*", cells[2]), f"cause is a number of CR-046: {row}"


# --- the security aspect ---------------------------------------------------------------


@parametrize("name", SECURITY_ASSETS)
def test_security_asset_is_byte_equal_to_its_skill(name):
    leg = read(REF / "legs" / "security.md")
    source = strip_frontmatter(read(skill_source(name)))
    assert asset_body(leg, name) == source, (
        f"the block of {name} in legs/security.md differs from the body of the skill; refresh it: "
        "python3 -I -B tests/test_cascade_contracts.py assets "
        "plugins/gcw-cascade/skills/cascade-review/references/legs/security.md skills"
    )


def test_security_aspect_has_the_ruled_order():
    """The scope, then the five assets in the ruled order, then the threat questions."""
    leg = read(REF / "legs" / "security.md")
    begin = [leg.find(ASSET_BEGIN.format(name) + "\n") for name in SECURITY_ASSETS]
    assert min(begin) >= 0 and begin == sorted(begin), "an asset is missing or out of order"
    ends = [m.start() for m in re.finditer(re.escape(ASSET_END) + r"\n", leg)]
    assert len(ends) == len(SECURITY_ASSETS) == leg.count("gcw-cascade:asset-begin")
    assert begin[0] > leg.lower().index("trust boundaries"), "the scope comes after an asset"
    questions = leg[ends[-1] :]
    assert questions.count("\n") >= 14 and "many source addresses" in questions.lower()
    assert leg.count(BRIEF_MARK) == 0, "the aspect is inlined whole: it carries no notes part"


# --- the companion of the security leg -------------------------------------------------


def companion_requirements():
    return [
        ASVS_REQUIREMENT.match(line)
        for line in read(REF / "owasp-asvs-l2.md").split("\n")
        if ASVS_REQUIREMENT.match(line)
    ]


def test_companion_states_the_pin():
    head = read(REF / "owasp-asvs-l2.md").split(BRIEF_MARK, 1)[1].split("\n## ", 1)[0]
    assert f"OWASP ASVS {ASVS_VERSION}" in head
    assert ASVS_URL in head
    assert ASVS_SHA256 in head
    assert f"{ASVS_COUNT} requirements" in head


def test_companion_has_253_requirements_and_no_empty_line():
    found = companion_requirements()
    assert len(found) == ASVS_COUNT
    ids = [match.group(1) for match in found]
    assert len(set(ids)) == ASVS_COUNT, "a requirement id appears twice"
    key = lambda req_id: [int(part) for part in req_id[1:].split(".")]  # noqa: E731
    assert ids == sorted(ids, key=key), "requirements are not in the order of the standard"
    levels = [match.group(2) for match in found]
    assert {level: levels.count(level) for level in set(levels)} == {
        level: ASVS_PER_LEVEL[level] for level in ASVS_LEVELS
    }
    assert all(match.group(3).strip() == match.group(3) and len(match.group(3)) > 20 for match in found)


def test_companion_is_what_the_pinned_export_renders():
    export = os.environ.get("GCW_CASCADE_ASVS_EXPORT")
    if not export:
        pytest.skip(
            "no local copy of the pinned export: set GCW_CASCADE_ASVS_EXPORT=<path>; "
            "a test never downloads (W8-T5, G5 wave 8 test leg)"
        )
    raw = Path(export).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == ASVS_SHA256, "the export is not the pinned one"
    assert render_asvs(raw.decode("utf-8")) == read(REF / "owasp-asvs-l2.md")


# --- the layout of the skill and its entry ---------------------------------------------


def inlined_part(path: Path) -> str:
    """What a brief sees of a file: its brief input when it has a notes part, else the whole file."""
    return brief_input(path) if BRIEF_MARK in read(path).split("\n") else read(path)


def frontmatter(path: Path) -> str:
    text = read(path)
    assert text.startswith("---\n"), f"{path.name}: no frontmatter"
    return between(text, "---\n", "\n---\n")


@parametrize("name", REFERENCES)
def test_reference_file_exists_and_is_linked_from_the_entry(name):
    assert (REF / name).is_file(), f"references/{name} is missing"
    assert f"(references/{name})" in read(ENTRY), f"the entry does not link references/{name}"


def test_nothing_else_lives_under_references():
    found = {path.relative_to(REF).as_posix() for path in REF.rglob("*") if path.is_file()}
    assert found == set(REFERENCES), (
        f"files under references/ outside the table of the design: {sorted(found - set(REFERENCES))}"
    )


def test_entry_is_at_most_200_lines():
    assert len(read(ENTRY).splitlines()) <= 200


def test_entry_frontmatter_has_the_passport():
    front = frontmatter(ENTRY)
    assert re.search(r"^name: cascade-review$", front, re.M), "name equals the directory"
    assert re.search(r"^version: 0\.1\.0$", front, re.M), "the passport line"
    assert re.search(r"^user-invocable: false$", front, re.M)
    description = re.search(r"^description: (.+)$", front, re.M).group(1)
    assert description.startswith("(GCW) ") and len(description) <= 1024


def test_entry_links_resolve():
    targets = set(re.findall(r"\]\((references/[^)#]+)\)", read(ENTRY)))
    missing = sorted(target for target in targets if not (SKILL / target).is_file())
    assert targets and not missing, f"dead links in the entry: {missing}"


def test_no_bytecode_under_the_skill_carriers():
    """One stray .pyc in one copy of the skill makes the hub index refuse it."""
    roots = [REPO / "plugins" / "gcw-cascade", REPO / "skills" / "cascade-review"]
    stray = [
        str(path)
        for root in roots
        if root.is_dir()
        for path in root.rglob("*")
        if path.suffix == ".pyc" or path.name == "__pycache__"
    ]
    assert not stray


# --- the seven edits of the reference example (design 3.2) ------------------------------


EDITS = (
    ("scenario-matrix.md", "from MANY source addresses"),
    (
        "scenario-matrix.md",
        "keep the DEFAULT ratio of every pair of timers; a test at a more comfortable ratio is not evidence",
    ),
    (
        "pass-kinds.md",
        "keep the DEFAULT ratio of every pair of timers; a test at a more comfortable ratio is not evidence",
    ),
    ("findings-format.md", "the source that builds the value counts — standard library or dependency"),
    ("leg-brief.md", "the source that builds the value counts — standard library or dependency"),
    (
        "pass-kinds.md",
        "a mutation run for every test guarding a liveness or availability property; a race-detector run "
        "for every concurrent-use shape of an exported type",
    ),
    (
        "leg-brief.md",
        "a mutation run for every test guarding a liveness or availability property; a race-detector run "
        "for every concurrent-use shape of an exported type",
    ),
    ("catalogue-template.md", "missing or bypassed bound"),
    ("catalogue-template.md", "shared state without synchronisation"),
    ("findings-format.md", '"Dead", "unreachable" and "live" are reachability claims: they take a run'),
    ("pitfalls.md", '"Dead", "unreachable" and "live" are reachability claims: they take a run'),
    ("leg-brief.md", "The document questions stay in the brief of every leg"),
    ("legs/docs.md", "The document questions stay in the brief of every leg"),
)


@parametrize("name, marker", EDITS)
def test_each_of_the_seven_edits_is_in_the_reference_the_design_names(name, marker):
    assert marker in inlined_part(REF / name)


# --- the defect-class catalogue --------------------------------------------------------


OWNER_CLASSES = (
    "typed nil",
    "dead branches and predicates that never fire",
    "ignored context",
    "narrowing conversions without a bound",
    "a resource freed only by Close",
    "races on timestamps",
    "error classification by negation",
    "no failure at assembly",
    "empty tests",
    "sleep as a correctness condition",
    "a blocked writer",
    "session ownership",
)
DATA_CLASSES = ("missing or bypassed bound", "shared state without synchronisation")
FROM_DATA = "from data, not owner-named"
CLASS_LINE = re.compile(r"^- (DC-\d{2}) — (.+) · (owner-named|from data, not owner-named)$")


def seed_entries() -> list[tuple[str, str, list[str]]]:
    """(id, name, the lines of its entry) of every class of the seed, in the order of the file."""
    seed = between(
        read(REF / "catalogue-template.md"), "## 3. The seed", "## 4. The project catalogue"
    )
    entries = []
    for chunk in re.split(r"^#{3,4} (?=DC-\d+ · )", seed, flags=re.M)[1:]:
        heading, *lines = chunk.split("\n")
        class_id, name = heading.split(" · ", 1)
        entries.append((class_id, name.strip(), lines))
    return entries


def catalogue_instance() -> str:
    """The instance a compiler projects from the seed: a class line and its `Ask` line per class."""
    out = ["# Catalogue: seed — 14 classes — from the tracker snapshot of none (0 issues)", ""]
    for class_id, name, lines in seed_entries():
        origin = next(
            line[len("Origin: ") :].split(" — ")[0] for line in lines if line.startswith("Origin: ")
        )
        ask = next(line for line in lines if line.startswith("Ask: "))
        out += [f"- {class_id} — {name} · {origin}", f"  {ask}"]
    return "\n".join(out) + "\n"


def test_the_twelve_owner_named_classes_stand_in_the_owners_order():
    entries = seed_entries()
    assert [name for _, name, _ in entries[:12]] == list(OWNER_CLASSES)
    assert all("Origin: owner-named" in lines for _, _, lines in entries[:12])


def test_the_two_classes_from_data_are_marked_as_such():
    entries = seed_entries()
    assert [name for _, name, _ in entries[12:]] == list(DATA_CLASSES)
    for _, _, lines in entries[12:]:
        assert any(line.startswith(f"Origin: {FROM_DATA} — ") for line in lines)
    assert [class_id for class_id, _, _ in entries] == [f"DC-{n:02d}" for n in range(1, 15)]


def test_catalogue_instance_of_the_seed_fits_its_cap_and_grammar():
    instance = catalogue_instance()
    class_lines = [line for line in instance.split("\n") if line.startswith("- ")]
    assert all(CLASS_LINE.match(line) for line in class_lines)
    assert tokens(instance) <= CAPS["catalogue"]


# --- what two references must carry in full ---------------------------------------------


@parametrize(
    "phrase",
    (
        "development patterns and best practices",
        "system design",
        "component responsibility and boundaries",
        "completeness of state machines",
        "concurrency and shutdown model",
        "protocol design and compatibility",
        "failure modes",
        "complexity and allocations on hot paths",
        "observability",
        "api evolution for the embedder",
        "testability",
        "evolvability",
    ),
)
def test_design_leg_carries_the_owners_list_in_full(phrase):
    assert phrase in read(REF / "legs" / "design.md").lower()


@parametrize(
    "phrase",
    (
        "line-level implementation quality",
        "correctness",
        "concurrency and races",
        "resource leaks",
        "idempotency and retry safety",
        "dead code, duplication, complexity, naming",
        "api misuse",
        "test smells",
    ),
)
def test_code_leg_carries_the_owners_list_in_full(phrase):
    assert phrase in read(REF / "legs" / "code.md").lower()


@parametrize(
    "phrase",
    (
        "ten narrowed passes",  # (a) three severe defects while narrowed passes were clean
        "37 findings",
        "about 12 of 67 zones",  # (b) interrupted, the rest never read
        "17 %",  # (c) the instance was fixed, not the class
        "catches about half",  # (d)
        "reading without running",  # (e)
        "had no shell",  # (f)
        "static analyzers",  # (g)
        "without a coverage table is no verdict",  # (h)
        "usage limit",  # an agent that does not commit loses an hour
        "time.After",
        "negative globs",
        "gosec json keys are capitalised",
        "stale the moment",
        "which copy of its profile",
        "confirm the shell with `attest`",
        "default ratio of every pair of timers",
    ),
)
def test_pitfalls_carry_every_item_of_the_diagnosis(phrase):
    assert phrase.lower() in read(REF / "pitfalls.md").lower()


CLOSURES = ("refuted", "fixed", "risk_accepted")


@parametrize(
    "name",
    (
        "method.md",
        "leg-brief.md",
        "report-format.md",
        "findings-format.md",
        "fix-brief.md",
        "report-templates.md",
    ),
)
def test_the_three_closures_of_a_finding_are_written_the_same_everywhere(name):
    text = read(REF / name)
    for closure in CLOSURES:
        assert f"`{closure}`" in text, f"{name}: the closure {closure} is not written"


@parametrize("leg", LEGS)
def test_aspect_files_are_inlined_whole_and_carry_no_notes(leg):
    assert BRIEF_MARK not in read(REF / "legs" / f"{leg}.md").split("\n")


# --- the wave cycle (owner directive 2026-12-04) ---------------------------------------


TERMINATION_FLOOR = "ends no earlier than after two consecutive clean waves"
NO_DEFER = "«deferred to a task» is not a closure state"
FIVE_LEGS = ("security", "quality", "design", "docs", "code")


def test_termination_floor_is_stated_in_the_entry_and_in_rule_16():
    assert TERMINATION_FLOOR in read(ENTRY)
    rule16 = next(rule for rule in method_rules() if rule.startswith("16. "))
    assert TERMINATION_FLOOR in rule16
    assert "additive to the three clean looks of each pass kind from each specialist" in rule16
    assert "the Tech Lead may raise it" in rule16


def test_clean_wave_is_verdict_zero_with_an_empty_checklist():
    """The clean-wave definition carries the shipped derivation (DOCS F-4, the
    G5 wave-3 Tech Lead ruling, deepened wave 5): closed runs, no finding
    opened in the wave, at least one credited run, the cumulative standing
    valid looks covering every cell at the per-cell depth (LOOKS_NEEDED =
    three distinct credited runs per cell)."""
    rule16 = next(rule for rule in method_rules() if rule.startswith("16. "))
    assert "`gcw-cascade verdict` exiting 0 with an empty aggregated checklist" in rule16
    assert "a wave counts clean when every run of it closed" in rule16
    assert "none of them opened a finding" in rule16
    assert "at least one of its runs was credited" in rule16
    assert "the cumulative standing valid looks cover every cell of the board at the per-cell depth" in rule16
    assert "`LOOKS_NEEDED`, three distinct credited runs per cell" in rule16
    assert "empty aggregated checklist" in read(ENTRY)


def test_the_convergence_guard_stops_the_loop():
    rule16 = next(rule for rule in method_rules() if rule.startswith("16. "))
    assert "the same root cause re-appears after its fix landed in two consecutive waves" in rule16
    assert "cause analysis per CR-046" in rule16
    assert "escalation to the owner or the Architectural Committee" in read(ENTRY)


def test_closure_states_exclude_deferral():
    for name in ("findings-format.md", "fix-brief.md"):
        assert NO_DEFER in read(REF / name), f"{name}: the no-defer closure rule is not stated"
    rule17 = next(rule for rule in method_rules() if rule.startswith("17. "))
    assert NO_DEFER in rule17
    assert "«needs verification» is open" in rule17
    for outcome in CLOSURES:
        assert f"`{outcome}`" in rule17, f"rule 17 names no outcome {outcome}"


def test_the_leg_set_is_five_wherever_the_entry_names_it():
    open_row = next(line for line in read(ENTRY).split("\n") if line.startswith("| `open` |"))
    assert "--leg {security,quality,design,docs,code}" in open_row
    assert "--leg {security,quality,design,docs}" not in open_row
    workers = next(line for line in read(ENTRY).split("\n") if "gcw-cascade-security" in line)
    for leg in FIVE_LEGS:
        assert f"gcw-cascade-{leg}" in workers, f"the entry names no worker of the {leg} leg"
    rules_file = read(REF / "rules-file.md")
    assert "The legs are five" in rules_file
    for leg in FIVE_LEGS:
        assert f"`{leg}`" in rules_file.split("The legs are five", 1)[1][:120], leg


@parametrize("leg", FIVE_LEGS)
def test_the_leg_is_in_the_budget_split_of_the_rules_file(leg):
    notes = read(REF / "leg-brief.md").split("\n" + BRIEF_MARK + "\n", 1)[0]
    assert f"`{leg}`" in notes, f"leg-brief notes: the leg {leg} is not in the split"


def test_the_wave_ledger_is_in_the_report_templates():
    text = read(REF / "report-templates.md")
    assert "Every cascade report carries the wave ledger" in text
    for cell in ("Wave ledger", "Clean waves in a row", "Convergence"):
        assert cell in text, f"the wave-ledger table lacks: {cell}"
    assert "never hand-typed" in text
    assert "how many consecutive clean waves stand against the floor of two" in text


def test_pitfalls_carry_the_two_wave_cycle_anti_patterns():
    text = read(REF / "pitfalls.md").lower()
    assert "one clean wave was read as" in text
    assert "«deferred to a task»" in text
    assert "severity orders the work, it never creates a deferral lane" in text


# --- the diff-only default (CR-059) ------------------------------------------------------


DIFF_ONLY_PREAMBLE = (
    "The owner directive of 2026-12-08 makes diff-only the default review mode "
    "(CR-059): the delta over the new commits; full scope on the owner's explicit "
    "word or a major structural change."
)
DIFF_ONLY_DISPATCH_LINE = (
    "The range is <base>..<HEAD>; the review mode is diff-only over that range (CR-059)."
)
HUB_REFERENCES = REPO / "skills" / "cascade-review" / "references"


def flat(text: str) -> str:
    """Whitespace-normalized text: the pins below survive line wrapping."""
    return " ".join(text.split())


def test_registry_preamble_carries_the_diff_only_default():
    registry = read(REPO / "canon" / "registry.md")
    assert flat(DIFF_ONLY_PREAMBLE) in flat(registry)
    assert "## Reviews default to diff-only (owner directive, 2026-12-08)" in registry
    assert "CR-059" in registry_ids()


def test_the_entry_names_the_diff_only_scope():
    text = read(ENTRY)
    assert "the delta over the new commits since the reviewed base" in flat(text)
    assert "waves default to diff-only over the new commits (CR-059)" in text
    assert "CR-059" in text


def test_the_instruction_carries_the_diff_only_contract_outside_the_rules_block():
    """The CR-059 contract text lives in §1, strictly outside the frozen rules
    block: the SHA pins of test_cascade_roles must not move."""
    for path in INSTRUCTION_SOURCES:
        text = read(path)
        before, rest = text.split(RULES_BEGIN, 1)
        _, after = rest.split(RULES_END, 1)
        outside = before + after
        assert "CR-059" in outside, f"{path.name}: no CR-059 outside the rules block"
        assert re.search(r"DIFF-ONLY", outside, re.I), (
            f"{path.name}: the diff-only mode is not named outside the rules block"
        )


def test_the_diff_cascade_dispatch_pins_the_scope_line():
    """CR-059's day-1 artifact: the dispatch message names the range and the
    mode, and the <base>/<HEAD> placeholders stay in the template. (The
    {{MODE}}/{{BASE}} brief placeholders and the verdict readout are follow-up
    F-B — the instrument does not render this file.)"""
    for path in (REF / "diff-cascade-brief.md", HUB_REFERENCES / "diff-cascade-brief.md"):
        text = read(path)
        assert DIFF_ONLY_DISPATCH_LINE in text, f"{path}: the scope line left the dispatch"
        for placeholder in ("<base>", "<HEAD>"):
            assert placeholder in text, f"{path}: the placeholder {placeholder} left the dispatch"


def test_analyzers_carry_the_secret_baseline_rule():
    for path in (REF / "analyzers.md", HUB_REFERENCES / "analyzers.md"):
        assert (
            'A secret-class rule is never baselined as "by design": '
            "the entry's reason names the owner's acceptance decision."
        ) in read(path), f"{path}: the secret-baseline rule is missing"


def test_the_companion_and_the_budget_rules_are_stated_where_the_tech_lead_reads_them():
    for path in (ENTRY, REF / "rules-file.md"):
        text = read(path)
        assert "brief_tokens" in text and "[limits.<leg>]" in text and "web_facing" in text
    assert "13,000" in read(ENTRY)
    assert "[limits.security]" in read(REF / "rules-file.md")


def test_leg_brief_carries_the_companion_placeholder_after_the_aspect():
    notes, template = read(REF / "leg-brief.md").split("\n" + BRIEF_MARK + "\n", 1)
    aspect, companion = template.index("\n{{ASPECT}}\n"), template.index("\n{{ASVS_L2}}\n")
    assert aspect < companion
    assert template[aspect : companion + 1] == "\n{{ASPECT}}\n\n", (
        "{{ASVS_L2}} stands on its own line, a blank line after {{ASPECT}}"
    )
    assert "absent companion + applicable condition = `BRIEF-REF-MISSING`" in notes
    assert "`web_facing = true`" in notes


def test_every_placeholder_of_the_leg_brief_has_its_row():
    notes, template = read(REF / "leg-brief.md").split("\n" + BRIEF_MARK + "\n", 1)
    blocks = set(re.findall(r"^\{\{([A-Z0-9_]+)\}\}$", template, re.M))
    names = set(re.findall(r"\{\{([A-Z0-9_]+)\}\}", template)) | {"BRIEF"}  # BRIEF: the pointer prompt only
    rows = set(re.findall(r"^\| `\{\{([A-Z0-9_]+)\}\}`", notes, re.M))
    assert names <= rows and blocks <= rows, f"placeholders without a row: {sorted((names | blocks) - rows)}"
    assert len(blocks) == 10 and len(rows) == 30


def test_pointer_prompt_is_at_most_six_lines():
    prompt = fill_scalars(
        between(read(REF / "leg-brief.md"), "<!-- gcw-cascade:pointer -->", "<!-- gcw-cascade:pointer-end -->")
    )
    assert 1 <= len([line for line in prompt.split("\n") if line.strip()]) <= 6
    assert "{{" not in prompt


# --- canon hygiene: ids, the name of the skill, paths of instructions ------------------


def registry_ids() -> set[str]:
    return set(re.findall(r"^#{2,4} (CR-\d{3})\b", read(REPO / "canon" / "registry.md"), re.M))


RESERVED_IDS = {"CR-052", "CR-053", "CR-054"}  # the records of this method; lane C's wave adds them to the registry


def test_entry_cites_only_defined_canon_ids():
    """The entry is a canon source: an id it names that the registry lacks fails the bundle tests."""
    cited = set(re.findall(r"CR-\d{3}", read(ENTRY)))
    assert cited, "the entry cites no canon id"
    assert cited <= registry_ids(), f"not defined in the registry: {sorted(cited - registry_ids())}"


def test_references_cite_no_dangling_canon_ids():
    defined = registry_ids() | RESERVED_IDS
    for name in REFERENCES:
        cited = set(re.findall(r"CR-\d{3}", read(REF / name)))
        assert cited <= defined, f"{name}: not defined in the registry: {sorted(cited - defined)}"


def bare_names(text: str) -> list[str]:
    """The name of the skill without "skill" or "instruction" in front of it, and outside a path."""
    found = []
    for match in re.finditer(r"(?<![\w-])cascade-review(?![\w-])", text):
        before = text[max(0, match.start() - 13) : match.start()]
        named = before.endswith(("skill `", "instruction `", "name: "))
        in_path = before.endswith("/") or text[match.end() : match.end() + 1] == "/"
        if not (named or in_path):
            found.append(text[max(0, match.start() - 30) : match.end() + 20])
    return found


@parametrize("name", ("SKILL.md",) + REFERENCES)
def test_the_name_is_never_bare_and_no_path_of_an_instruction_is_written(name):
    text = read(ENTRY if name == "SKILL.md" else REF / name)
    assert not bare_names(text), f"{name}: the name without 'skill' or 'instruction': {bare_names(text)}"
    assert not re.search(r"\.instructions\.md|\.github/instructions|gcw/instructions", text), (
        f"{name}: a repository path of an instruction — the installer rewrites them in the entry only"
    )


# --- the budget of a brief -------------------------------------------------------------


def measured_inputs() -> dict[str, tuple[str, int]]:
    """Every brief input the carrier supplies or projects: its text and its cap."""
    inputs = {
        "leg-brief.md": (fill_scalars(brief_input(REF / "leg-brief.md")), CAPS["brief"]),
        "legs/security.md": (read(REF / "legs" / "security.md"), CAPS["aspect_security"]),
        "scenario-matrix.md": (read(REF / "scenario-matrix.md"), CAPS["scenario_matrix"]),
        "pass-kinds.md": (read(REF / "pass-kinds.md"), CAPS["pass_kinds"]),
        "report-format.md": (brief_input(REF / "report-format.md"), CAPS["report_format"]),
        "findings-format.md": (brief_input(REF / "findings-format.md"), CAPS["findings_format"]),
        "owasp-asvs-l2.md": (brief_input(REF / "owasp-asvs-l2.md"), CAPS["asvs_l2"]),
        "catalogue.md": (catalogue_instance(), CAPS["catalogue"]),
    }
    for leg in ("quality", "design", "docs", "code"):
        inputs[f"legs/{leg}.md"] = (read(REF / "legs" / f"{leg}.md"), CAPS["aspect"])
    return inputs


MEASURED = (
    "leg-brief.md",
    "legs/security.md",
    "legs/quality.md",
    "legs/design.md",
    "legs/docs.md",
    "legs/code.md",
    "scenario-matrix.md",
    "pass-kinds.md",
    "report-format.md",
    "findings-format.md",
    "owasp-asvs-l2.md",
    "catalogue.md",
)


@parametrize("name", MEASURED)
def test_brief_input_within_its_cap(name):
    text, cap = measured_inputs()[name]
    assert tokens(text) <= cap, f"{name}: {tokens(text):.0f} tokens, over its cap of {cap}"


#: Inputs that differ per leg, and the companion that rides only the security leg of a web-facing pack.
PER_LEG = (
    "legs/security.md",
    "legs/quality.md",
    "legs/design.md",
    "legs/docs.md",
    "legs/code.md",
    "owasp-asvs-l2.md",
)
#: The caps of the default split that belong to no aspect and to no companion.
SPLIT_KEYS = (
    "brief",
    "zones",
    "pass_kinds",
    "scenario_matrix",
    "catalogue",
    "report_format",
    "findings_format",
    "stack_profiles",
    "decided",
)


def test_brief_total_within_the_rules_file_budget():
    measured = {name: tokens(text) for name, (text, _) in measured_inputs().items()}
    common = sum(measured[name] for name in MEASURED if name not in PER_LEG)
    not_from_carrier = CAPS["zones"] + CAPS["stack_profiles"] + CAPS["decided"]
    for leg in LEGS:  # measured carrier inputs and the caps of the rest, per leg
        assert common + measured[f"legs/{leg}.md"] + not_from_carrier <= DEFAULT_BRIEF_TOKENS, leg
    split = sum(CAPS[key] for key in SPLIT_KEYS)
    assert split + CAPS["aspect"] == 11_900 and split + CAPS["aspect_security"] == 12_400
    web_facing = split + CAPS["aspect_security"] + CAPS["asvs_l2"]
    assert web_facing == 30_400 > DEFAULT_BRIEF_TOKENS  # so the rules file of such a project must say it
    assert "31000" in read(REF / "rules-file.md")


# --- the rules file --------------------------------------------------------------------


def toml_blocks(path: Path) -> list[dict]:
    return [tomllib.loads(block) for block in re.findall(r"```toml\n(.*?)\n```", read(path), re.S)]


def documented_instance() -> dict:
    section = between(read(REF / "rules-file.md"), "## 10. The reference instance", "\n## 11.")
    return toml_blocks_text(section)[0]


def toml_blocks_text(text: str) -> list[dict]:
    return [tomllib.loads(block) for block in re.findall(r"```toml\n(.*?)\n```", text, re.S)]


def test_every_toml_block_of_the_rules_file_parses():
    blocks = toml_blocks(REF / "rules-file.md")
    assert len(blocks) == 7
    zones = [zone for pack in documented_instance()["pack"] for zone in pack["zones"]]
    assert len(zones) == len(set(zones)), "a zone stands in exactly one pack"


def test_documented_instance_equals_the_instruments_parity_fixture():
    own = REPO / RULES_FIXTURE
    fixture = own if own.is_file() else lane_file(RULES_FIXTURE, LANES["fixture"])
    if fixture is None:
        pytest.skip(
            "the instrument's parity fixture is not in this tree and no lane worktree holds it; "
            "compared where both are in one tree, at the latest at integration"
        )
    documented, parity = documented_instance(), tomllib.loads(read(fixture))
    for table in ("class", "pack", "prototype"):
        assert documented[table] == parity[table], f"the documented {table} differ from the fixture"
    assert all(documented["limits"][key] == value for key, value in parity["limits"].items())
    assert {"analyzer", "baseline", "secrets"} <= set(documented), "what a real instance declares"


# --- the command table against the instrument ------------------------------------------


SUBCOMMANDS = (
    "zones", "init", "open", "close", "attest", "status", "diff",
    "verdict", "decisions", "probe", "defer", "undefer", "reopen", "export",
)
GLOBAL_FLAGS = ("--repo", "--state", "--json")
COMMANDS = "### Commands"
RULES_FIXTURE = "tests/fixtures/cascade_reference/rules.toml"
#: What a lane puts into reach before integration: found by branch name, read-only, copied.
LANES = {
    "tool": ("feat/cascade-fullproject-a1-ledger", "feat/cascade-fullproject-a2-runs"),
    "fixture": ("feat/cascade-fullproject-a1-ledger",),
}
TOOL_ENTRY = "plugins/gcw-cascade/skills/cascade-review/tool/gcw_cascade.py"


def lane_file(relative: str, branches: tuple[str, ...]) -> Path | None:
    """A file of a lane's worktree, found by its branch name; None when no such worktree exists."""
    listed = subprocess.run(
        ["git", "-C", str(REPO), "worktree", "list", "--porcelain"],
        capture_output=True,
        text=True,
        check=False,
    )
    if listed.returncode != 0:
        return None
    worktree = None
    for line in listed.stdout.splitlines():
        if line.startswith("worktree "):
            worktree = Path(line[len("worktree ") :])
        elif worktree is not None and line.startswith("branch refs/heads/"):
            if line[len("branch refs/heads/") :] in branches:
                candidate = worktree / relative
                if candidate.is_file():
                    return candidate
    return None


def copy_instrument(target: Path) -> Path | None:
    """The instrument copied into `target`; None when nothing is in reach. Never run from a foreign tree."""
    own = SKILL / "tool" / "gcw_cascade.py"
    if own.is_file():
        shutil.copytree(own.parent, target / "tool")
        return target / "tool" / "gcw_cascade.py"
    source = lane_file(TOOL_ENTRY, LANES["tool"])
    if source is None:
        return None
    shutil.copytree(source.parent, target / "tool", ignore=shutil.ignore_patterns("__pycache__"))
    return target / "tool" / "gcw_cascade.py"


def command_table() -> dict[str, set[str]]:
    """Subcommand -> the flags the entry's command table names for it."""
    section = between(read(ENTRY), COMMANDS, "\n### ")
    table: dict[str, set[str]] = {}
    for row in section.split("\n"):
        if row.startswith("| `"):
            cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", row)[1:-1]]
            table.setdefault(cells[0].strip("`"), set()).update(re.findall(r"--[a-z][a-z-]*", cells[1]))
    return table


def test_command_table_names_the_frozen_subcommands_and_the_global_options():
    assert tuple(command_table()) == SUBCOMMANDS
    commands = between(read(ENTRY), COMMANDS, "\n### ")
    assert all(flag in commands for flag in GLOBAL_FLAGS)
    assert "--fix" in command_table()["decisions"] and "--commit" in command_table()["decisions"]


def test_every_subcommand_and_flag_of_the_table_is_in_the_instruments_help(tmp_path):
    entry = copy_instrument(tmp_path)
    if entry is None:
        pytest.skip(
            "the instrument is not in this tree (it belongs to lanes A1 and A2) and no lane worktree "
            "holds it; checked where it is, at the latest at integration"
        )

    def help_of(*args: str) -> str:
        done = subprocess.run(  # a subprocess of a copy: no test imports code from the skill carrier
            [sys.executable, "-I", "-B", str(entry), *args, "--help"],
            capture_output=True,
            text=True,
            cwd=tmp_path,
            env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
            check=False,
        )
        assert done.returncode == 0, f"{' '.join(args)} --help exited {done.returncode}"
        return done.stdout

    top = help_of()
    assert set(GLOBAL_FLAGS) <= set(re.findall(r"(--[a-z][a-z-]*)", top))
    listed = set(re.findall(r"^ {4}([a-z-]+) {2,}\S", top, re.M))
    for subcommand, flags in command_table().items():
        assert subcommand in listed, f"{subcommand} is not in the instrument's list of subcommands"
        shown = set(re.findall(r"(--[a-z][a-z-]*)", help_of(subcommand)))
        assert flags <= shown, f"{subcommand}: flags the help does not show: {sorted(flags - shown)}"


# --- the markdown of the skill: the lint and the fixer of the repository ----------------


def run_repo_script(script: str, *args: str) -> subprocess.CompletedProcess[str]:
    """A script of the repository, run as by hand — never imported from the skill carrier."""
    return subprocess.run(
        [sys.executable, "-B", str(REPO / "scripts" / script), *args],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
    )


def test_the_skill_passes_the_markdown_lint_of_the_repository():
    """The release preflight re-runs this lint over the checkout: one violation blocks a release."""
    done = run_repo_script("lint-markdown.py", str(SKILL))
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-1000:]


def test_the_skill_is_a_fixpoint_of_the_markdown_fixer():
    """The repository's contract: on a lint-green tree the fixer proposes nothing."""
    done = run_repo_script("fix-markdown.py", "--dry-run", str(SKILL))
    assert done.returncode == 0, done.stderr[-1000:]
    assert "Would fix 0 issues" in done.stdout, done.stdout[-3000:]


# --- the commands table carries every shipped refusal code (QW-9) ----------------


#: The exception classes whose first raise literal ships a code — the same
#: list the passthrough discipline below holds every ``_refuse(…, exc.code,
#: …)`` site to (ARC9-3: git plumbing raises through ``GitError``, the
#: declared scanner through ``SecretsError``).
CODE_CLASSES = ("Refused", "CascadeError", "LedgerError", "GitError", "SecretsError", "BriefError", "ZonesError", "RulesError")

_CODE = r"([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*)"
_LOWER_WARNING = r"([a-z][a-z0-9 ()-]*\s[a-z0-9 ()-]+)"

#: The extraction forms — one list for both directions of the fixpoint:
#: the shipped-code set and the per-site coverage accounting (T11-1) read
#: the same shapes, so a shape the extraction loses fails in both places.
EXTRACT_FORMS = (
    re.compile(r"\b(?:" + "|".join(CODE_CLASSES) + r")\(\s*\"" + _CODE + "\"", re.S),
    re.compile(r"_refuse\(\s*[^,]+,\s*[^,]+,\s*\"" + _CODE + "\"", re.S),
    re.compile(r"_text\(\s*[^,]+,\s*\"" + _CODE + "\"", re.S),
    re.compile(r"code(?:\s*:\s*str)?\s*=\s*\"" + _CODE + "\""),
    re.compile(r"=\s*f\"[^\"]*\"\s*,\s*\"" + _CODE + "\""),
    re.compile(r"warnings\.(?:append|extend)\(\[?\s*\"" + _CODE + "\""),
    re.compile(r"warnings\.(?:append|extend)\(\[?\s*f\"" + _CODE + "[\"':]"),
    re.compile(r"warnings\.(?:append|extend)\(\[?\s*\"" + _LOWER_WARNING + "\""),
    re.compile(r"\"code\":\s*\"" + _CODE + "\""),
    re.compile(r"code,\s*detail\s*=\s*\"" + _CODE + "\""),
    re.compile(r"print\(\s*f\"" + _CODE + r"[\":]"),  # W10-6: the NOT-BUILT print
)


def _shipped_refusal_codes() -> set[str]:
    """Every refusal/warning code the package raises, extracted from the sources.

    The raise forms: the first literal of the classes in ``CODE_CLASSES``;
    the third argument of ``_refuse(...)``; default and tuple assignments to
    ``code`` (the rules parser's ``_bad`` discipline — every call of the
    ``_bad`` family passes its code as the ``code=`` keyword, so the
    literal is always in the assignment form, W10-2); the
    ``_text(value, code, ...)`` required-text helper; ``warnings.append/
    extend`` literals — the uppercase codes, the f-string prefixes
    (``WORKTREE-KEPT``) and the lowercase multi-word warnings
    (``refs moved (legal)``); ``"code":`` report literals; the cli's
    ``code, detail = "INTERNAL", ...`` handler; and a bare
    ``print(f"NOT-BUILT: …")`` — the one exit-2 refusal a non-raise
    statement ships (W10-6).

    The passthrough forms (ARC9-3): ``_refuse(…, exc.code, …)`` and the
    constructor ``raise Refused(exc.code, …)`` ship the codes of the
    exception their ``except`` clause caught — so the caught class must be
    one the raise-site forms scan. A passthrough of an unscanned class
    would hide every code of that class from this extraction; the scan
    fails on the first such site.
    """
    passthrough = re.compile(r"_refuse\(\s*[^,]+,\s*[^,]+,\s*exc\.code")
    constructor = re.compile(r"raise\s+\w+\(\s*\w+\.code")  # W10-6: Refused(exc.code, …)
    shipped: set[str] = set()
    tool = REPO / "plugins" / "gcw-cascade" / "skills" / "cascade-review" / "tool" / "gcw_cascade"
    for src in sorted(tool.glob("*.py")):
        text = src.read_text(encoding="utf-8")
        for form in EXTRACT_FORMS:
            shipped |= set(form.findall(text))
        for site in re.finditer(r"except\s+([\w, ()]+?)\s+as\s+\w+\s*:", text):
            following = re.search(r"\n\s*except\s", text[site.end():])
            body = text[site.end(): site.end() + (following.start() if following else len(text))]
            if passthrough.search(body) or constructor.search(body):
                unknown = {name.strip("() ") for name in site.group(1).split(",")} - set(CODE_CLASSES)
                assert not unknown, (
                    f"{src.name}: a passthrough ships a class the extractor does not scan: {sorted(unknown)}"
                )
    return shipped


# --- per-site accounting: every code-shipping site is covered (T11-1) ---


_RAISE_SITE = re.compile(r"\braise\s+(" + "|".join(CODE_CLASSES) + r")\s*\(")
_REFUSE_SITE = re.compile(r"\b_refuse\s*\(")
#: The covered shapes of a ``raise <code-class>(`` site, anchored at the
#: site: a literal first argument; the constructor passthrough of W10-6;
#: the bare ``code`` parameter (the ``_text`` discipline — the codes ride
#: the module's ``_text(…, "CODE")`` call sites, form 3 — or the ``_bad``
#: discipline, a ``code="…"`` default, form 4); and a conditional literal
#: in the first argument (the cli's rules-problem remap).
_RAISE_LITERAL = re.compile(r"raise\s+(?:" + "|".join(CODE_CLASSES) + r")\(\s*\"" + _CODE + "\"", re.S)
_RAISE_CONSTRUCTOR = re.compile(r"raise\s+(?:" + "|".join(CODE_CLASSES) + r")\(\s*\w+\.code\b", re.S)
_RAISE_PARAM = re.compile(r"raise\s+(?:" + "|".join(CODE_CLASSES) + r")\(\s*code\s*[,)]", re.S)
_RAISE_CONDITIONAL = re.compile(r"raise\s+(?:" + "|".join(CODE_CLASSES) + r")\(\s*[^,]{1,120}\"" + _CODE + "\"", re.S)
#: The covered shapes of a ``_refuse(`` call: the three-argument recorder
#: of runs_close with its literal code, and its passthrough of a caught
#: exception's code. The two-argument builder of secrets.py is covered by
#: its own definition (a form-1 site of its own).
_REFUSE_LITERAL = re.compile(r"_refuse\(\s*[^,]+,\s*[^,]+,\s*\"" + _CODE + "\"", re.S)
_REFUSE_PASSTHROUGH = re.compile(r"_refuse\(\s*[^,]+,\s*[^,]+,\s*exc\.code\b", re.S)


def _refuse_helper_fixes_a_code(text: str) -> bool:
    """True when the module defines ``_refuse`` to build the coded error
    itself (the scanner's two-argument builder of secrets.py): every call
    of it ships that code, whatever its arguments."""
    start = text.find("def _refuse(")
    if start == -1:
        return False
    body = text[start : text.find("\ndef ", start)]
    return any(form.search(body) for form in EXTRACT_FORMS)


def _first_uncovered_refusal_site() -> str | None:
    """The first code-shipping site no extractor form covers, or None (T11-1).

    Every ``raise <code-class>(`` and every ``_refuse(`` call of the
    package must carry its code in a shape the extraction knows — a
    literal, a passthrough of a caught exception's code, the ``_text``
    parameter discipline, a conditional literal, or (for ``_refuse``) a
    module-local builder whose own body ships the literal. A site outside
    these shapes either hides a code from the two-sided fixpoint or ships
    one nothing accounts for."""
    tool = REPO / "plugins" / "gcw-cascade" / "skills" / "cascade-review" / "tool" / "gcw_cascade"
    for src in sorted(tool.glob("*.py")):
        text = src.read_text(encoding="utf-8")
        helper_fixes = _refuse_helper_fixes_a_code(text)
        has_text_sites = EXTRACT_FORMS[2].search(text) is not None
        has_code_defaults = EXTRACT_FORMS[3].search(text) is not None
        for site in _RAISE_SITE.finditer(text):
            covered = (
                _RAISE_LITERAL.match(text, site.start())
                or _RAISE_CONSTRUCTOR.match(text, site.start())
                or ((has_text_sites or has_code_defaults) and _RAISE_PARAM.match(text, site.start()))
                or _RAISE_CONDITIONAL.match(text, site.start())
            )
            if not covered:
                line = text.count("\n", 0, site.start()) + 1
                return f"{src.name}:{line}: `{site.group(0)[:48]}`"
        for site in _REFUSE_SITE.finditer(text):
            if text[site.start() - 4 : site.start()] == "def ":
                continue  # the definition, not a call site
            if _REFUSE_LITERAL.match(text, site.start()) or _REFUSE_PASSTHROUGH.match(text, site.start()):
                continue
            if helper_fixes:
                continue
            line = text.count("\n", 0, site.start()) + 1
            return f"{src.name}:{line}: `_refuse(...)`"
    return None


#: Catalog tokens the commands table names that no raise form ships — the
#: two-sided fixpoint's explicit allowlist (W10-1), composed from the
#: actual ``documented - shipped`` delta. Each entry states why the token
#: is in the catalog without a raise site. A new entry must be a token of
#: the same kind — an output state or a heading, never a refusal code
#: smuggled out of the fixpoint. T11-2: the command spellings (``close
#: --abort`` and friends) never enter the fixpoint at all — the documented
#: side excludes every token with ``--`` (a flag column spelling, not a
#: code) — so they need no entry here.
NON_RAISE_CATALOG_CODES: dict[str, str] = {
    "CLEAN": "the exit-0 verdict state the text verdict and the board print — an output, not a raise",
    "TRIAL": "the heading every step-1 verdict prints — an output, not a raise",
    "the harvest return to staging failed": "the close compensator's own-failure warning (W11-Q3) is a bare stderr print, not a warnings.append — no extractor form ships it",
}


def test_every_shipped_refusal_code_is_documented_in_the_entry():
    """The fixpoint between the shipped codes and the commands table is
    TWO-SIDED (W10-1). One direction: a code the package raises that the
    table does not name is an undocumented refusal — the Tech Lead cannot
    dispatch from the entry. The other: a code the table names that no
    form ships is drift of the mirror kind — a refusal the tool cannot
    produce (a lie in the dispatch document) or an extractor form that
    lost a shape. The catalog's non-raise tokens stand in an explicit
    allowlist, each with its cause."""
    shipped = _shipped_refusal_codes()
    assert len(shipped) >= 70, f"the extraction forms drifted: {len(shipped)} codes found"
    entry = read(ENTRY)
    documented = set(re.findall(r"`([A-Z][A-Z0-9]+(?:-[A-Z0-9]+)*)`", entry))
    # The lowercase multi-word warnings ride the same fixpoint (ARC9-3):
    # a shipped warning like ``refs moved (legal)`` must be named too.
    # T11-2: a token with ``--`` is a command spelling from the Flags
    # column of the table, never a code — it never enters the fixpoint.
    lower = set(re.findall(r"`([a-z][a-z0-9 ()-]*\s[a-z0-9 ()-]+)`", entry))
    documented |= lower - {token for token in lower if "--" in token}
    # T11-2: an allowlist key must name a token the entry really carries —
    # a typo in the dict must not open a hole in the fixpoint.
    assert set(NON_RAISE_CATALOG_CODES) <= documented, (
        "an allowlist key names no token of the entry: fix the key, the allowlist "
        f"never invents one: {sorted(set(NON_RAISE_CATALOG_CODES) - documented)}"
    )
    missing = shipped - documented
    assert not missing, f"refusal codes not documented in SKILL.md: {sorted(missing)}"
    unshipped = documented - shipped - set(NON_RAISE_CATALOG_CODES)
    if unshipped:
        upper = sorted(token for token in unshipped if re.fullmatch(r"[A-Z][A-Z0-9-]+", token))
        plain = sorted(unshipped - set(upper))
        message = ""
        if upper:
            message += (
                f"uppercase catalog tokens the package does not ship: {upper} — check the "
                "extractor forms of _shipped_refusal_codes first (a lost shape hides a real "
                "refusal); the allowlist takes only a token that is genuinely not a raise"
            )
        if plain:
            if message:
                message += "; "
            message += (
                f"lowercase catalog tokens the package does not ship: {plain} — extend "
                "NON_RAISE_CATALOG_CODES only with a non-raise token and its cause"
            )
        assert False, message


def test_every_code_shipping_site_is_covered_by_an_extractor_form():
    """T11-1: per-site accounting of the refusal fixpoint. Every
    ``_refuse(`` call and every ``raise <code-class>(`` of the package is
    covered by an extractor form or a known passthrough/parameter
    discipline, so a site with a shape the extraction does not know fails
    here FIRST — before its code can silently escape the two-sided catalog
    fixpoint."""
    uncovered = _first_uncovered_refusal_site()
    assert uncovered is None, (
        f"a code-shipping site no extractor form covers: {uncovered} — check the forms of "
        "_shipped_refusal_codes first (a lost shape hides a real refusal); a site that ships "
        "no code is reshaped, never allowlisted"
    )


# --- per-command row attribution (W12-D1) -----------------------------------------


_COMMANDS_TABLE = re.compile(r'"(\w+)": \("(\w+)", "(\w+)"\)')
_TOOL = REPO / "plugins" / "gcw-cascade" / "skills" / "cascade-review" / "tool" / "gcw_cascade"


def _command_handlers() -> dict[str, tuple[str, str]]:
    """The dispatch table of ``cli.py``: ``command -> (module, function)``."""
    text = (_TOOL / "cli.py").read_text(encoding="utf-8")
    start = text.index("COMMANDS: dict")
    end = text.index("LANE_A2", start)
    return {name: (module, function) for name, module, function in _COMMANDS_TABLE.findall(text[start:end])}


def _module_aliases(tree: ast.Module) -> dict[str, str]:
    """The ``gcw_cascade`` names one module imports: ``alias -> module[.name]``."""
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("gcw_cascade"):
            suffix = node.module[len("gcw_cascade"):].lstrip(".")
            for alias in node.names:
                name = alias.asname or alias.name
                if not suffix:
                    if (_TOOL / f"{alias.name}.py").is_file():
                        aliases[name] = alias.name  # a module of the package
                else:
                    aliases[name] = f"{suffix}.{alias.name}"
    return aliases


def _handler_callees(name: str, node, parents: dict[ast.AST, ast.AST], aliases: dict[str, str]) -> set[str]:
    """The resolved callees of one function.

    A ``Name`` call resolves to a module-local function or an imported
    package name; an attribute call resolves when its receiver is an
    imported module alias (``brief_mod.pack_view``). Instance-method calls
    are not resolved: the ledger's transaction machinery ships only the
    shared codes the entry's paragraph names. An edge is NOT followed when
    the call's innermost enclosing ``try`` consumes its exceptions (no
    handler re-raises): the callee's codes never reach the command there —
    ``status`` prints a failed zone table as a board note, ``init`` records
    a failed scanner version instead of refusing. A try without handlers
    (finally-only) consumes nothing: the ascent continues past it (F-1).
    Outside any try the edge is followed.
    """
    def handler_re_raises(handler: ast.ExceptHandler) -> bool:
        return any(isinstance(sub, ast.Raise) for sub in ast.walk(handler))

    def consuming_try_only(call: ast.AST) -> bool:
        # F-1/W13-ARC-1: a try with NO handlers (a finally-only or
        # else-only try) consumes nothing — the exception walks on — so the
        # ascent continues past it instead of calling the call consumed;
        # code under try/finally (tree_delta, write_masked) attributes.
        parent = parents.get(call)
        while parent is not None:
            if isinstance(parent, ast.Try):
                if not parent.handlers:
                    parent = parents.get(parent)
                    continue
                return not any(handler_re_raises(item) for item in parent.handlers)
            parent = parents.get(parent)
        return False  # outside any try: the callee's codes ship

    functions = {
        item.name
        for item in ast.parse((_TOOL / f"{name}.py").read_text(encoding="utf-8")).body
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    callees: set[str] = set()
    for sub in ast.walk(node):
        if not isinstance(sub, ast.Call):
            continue
        func = sub.func
        callee = None
        if isinstance(func, ast.Name):
            if func.id in functions:
                callee = f"{name}.{func.id}"
            elif func.id in aliases:
                callee = aliases[func.id]
        elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            alias = func.value.id
            if alias in aliases:
                callee = f"{aliases[alias]}.{func.attr}"
        if callee is None or consuming_try_only(sub):
            continue
        callees.add(callee)
    return callees


def _handler_reachable_codes() -> dict[str, set[str]]:
    """Every refusal code reachable from each command's handler function.

    The call graph walks module-local functions, package imports and module
    aliases from the handler the dispatch table names, and extracts the
    codes of every function it reaches with the same forms the two-sided
    fixpoint extracts. The graph errs toward attribution: a code the row
    does not name fails the test, never one it names in vain."""
    registry: dict[str, tuple[dict[str, ast.AST], dict[str, set[str]], dict[str, set[str]]]] = {}
    for src in sorted(_TOOL.glob("*.py")):
        module = src.stem
        if module == "__init__":
            continue
        text = src.read_text(encoding="utf-8")
        tree = ast.parse(text)
        aliases = _module_aliases(tree)
        functions = {
            item.name: item
            for item in tree.body
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        codes: dict[str, set[str]] = {}
        callees: dict[str, set[str]] = {}
        for fname, node in functions.items():
            segment = ast.get_source_segment(text, node) or ""
            shipped: set[str] = set()
            for form in EXTRACT_FORMS:
                shipped |= set(form.findall(segment))
            codes[fname] = shipped
            parents = {child: parent for parent in ast.walk(node) for child in ast.iter_child_nodes(parent)}
            callees[fname] = _handler_callees(module, node, parents, aliases)
        registry[module] = (functions, codes, callees)

    reachable: dict[str, set[str]] = {}
    for command, (module, function) in _command_handlers().items():
        seen: set[str] = set()
        codes: set[str] = set()
        stack = [f"{module}.{function}"]
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.add(current)
            module_name, _, function_name = current.rpartition(".")
            if module_name not in registry or function_name not in registry[module_name][0]:
                continue
            codes |= registry[module_name][1].get(function_name, set())
            stack.extend(registry[module_name][2].get(function_name, ()))
        reachable[command] = codes
    return reachable


def _row_codes() -> tuple[dict[str, set[str]], set[str]]:
    """The codes of every command row, and the codes of the shared paragraph.

    The Refuses cell is the last cell of its row and holds no literal pipe,
    so the row splits on pipes; the shared paragraph is the one that begins
    with the instrument line, where every command's common refusals stand."""
    upper = re.compile(r"`([A-Z][A-Z0-9]+(?:-[A-Z0-9]+)*)`")
    lower = re.compile(r"`([a-z][a-z0-9 ()-]*\s[a-z0-9 ()-]+)`")
    entry = read(ENTRY)
    shared: set[str] = set()
    rows: dict[str, set[str]] = {}
    for line in entry.splitlines():
        if line.startswith("The instrument is `tool/gcw_cascade.py`"):
            shared = set(upper.findall(line))
        if not re.match(r"\| `\w+` \|", line):
            continue
        cells = line.split("|")
        codes = set(upper.findall(cells[-2]))
        lowered = set(lower.findall(cells[-2]))
        rows[cells[1].strip().strip("`")] = codes | {token for token in lowered if "--" not in token}
    return rows, shared


def test_every_command_row_carries_the_codes_its_handler_ships():
    """The per-command half of the refusal fixpoint (W12-D1): the codes a
    command's handler can raise must stand in THAT command's row — the
    shared paragraph of the entry carries only what every command shares.
    The round-11 fix added RUN-ID-INVALID to the close and attest rows but
    left the sibling pack-resolution codes out, and nothing held the
    per-command attribution: this closes the sub-class mechanically. The
    call graph from each dispatch-table handler must be covered by its row
    plus the shared paragraph, and the assert names the FIRST command with
    a missing code. Mutation check: drop one of the pack codes from the
    close or attest row and this turns red."""
    rows, shared = _row_codes()
    handlers = _command_handlers()
    assert set(rows) == set(handlers), (
        "the rows of the entry and the dispatch table disagree: "
        f"{sorted(set(rows) ^ set(handlers))}"
    )
    reachable = _handler_reachable_codes()
    for command, codes in reachable.items():
        missing = codes - rows[command] - shared
        assert not missing, (
            f"the {command} row does not name codes its handler ships: {sorted(missing)} — "
            "add them to the row (or, when every command shares them, to the shared paragraph)"
        )


def test_a_finally_only_try_never_consumes_attribution():
    """F-1/W13-ARC-1: a try with no handlers (a finally-only try) consumes
    nothing — the exception walks on — so the attribution graph follows an
    edge out of it instead of stopping. ``gitutil.tree_delta`` stands its
    four ``_git`` calls under a try/finally: they must attribute, or a
    code reachable only through them would silently escape the
    per-command fixpoint. (``secrets.write_masked``'s finally-only calls
    are the same class; they resolve to no gcw_cascade callee and so ship
    no codes either way.) Mutation check: revert ``consuming_try_only`` to
    stopping at EVERY try and this turns red — the finally-only edge is
    swallowed again."""
    tree = ast.parse((_TOOL / "gitutil.py").read_text(encoding="utf-8"))
    aliases = _module_aliases(tree)
    functions = {
        item.name: item
        for item in tree.body
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    parents = {
        child: parent
        for parent in ast.walk(functions["tree_delta"])
        for child in ast.iter_child_nodes(parent)
    }
    callees = _handler_callees("gitutil", functions["tree_delta"], parents, aliases)
    assert "gitutil._git" in callees, (
        "the _git calls under tree_delta's finally-only try attribute to its caller (F-1)"
    )


if __name__ == "__main__":  # pragma: no cover - the generator, run by hand
    args = sys.argv[1:]
    if len(args) == 3 and args[0] == "asvs":
        raw = Path(args[1]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != ASVS_SHA256:
            raise SystemExit("refused: the export is not the pinned one (see ASVS_SHA256)")
        Path(args[2]).write_text(render_asvs(raw.decode("utf-8")), encoding="utf-8")
    elif len(args) == 3 and args[0] == "assets":
        target = Path(args[1])
        target.write_text(refresh_assets(read(target), Path(args[2])), encoding="utf-8")
    else:
        raise SystemExit(
            "usage: test_cascade_contracts.py asvs <export.csv> <out.md>\n"
            "       test_cascade_contracts.py assets <legs/security.md> <skills root>"
        )

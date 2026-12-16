#!/usr/bin/env python3
"""
Markdown lint checker for GCW project.
Self-contained — no external dependencies beyond Python stdlib.
Implements comprehensive MD-* rules from markdownlint specification.

Reference: https://github.com/DavidAnson/markdownlint/blob/main/doc/Rules.md
"""

import subprocess
import sys
import re
from pathlib import Path
from typing import List, Tuple, Dict, Set

# Configuration — all rules enabled by default
RULES = {
    # Headings
    "MD001": True,   # Heading levels should only increment by one level at a time
    "MD002": False,  # First heading should be a top-level heading (disabled: files with frontmatter often start with ##)
    "MD003": True,   # Heading style (atx)
    "MD018": True,   # No space after hash on atx style heading
    "MD019": True,   # Multiple spaces after hash on atx style heading
    "MD020": True,   # No space inside hashes on closed atx style heading
    "MD021": True,   # Multiple spaces inside hashes on closed atx style heading
    "MD022": True,   # Headings should be surrounded by blank lines
    "MD023": True,   # Headings must start at the beginning of the line
    "MD024": True,   # Multiple headings with the same content
    "MD025": True,   # Multiple top-level headings
    # SCOPE-OUT 2026-08-23 (feat/lint-docs): question headings are established
    # style in guides ("Questions are fine in guides" — response-style docs
    # rules) and RU colon headings are established (integration-guide.md:44
    # '# или для одного плагина:'). Remaining findings were bash '#' comments
    # inside fences (checker had no fence guard). Evidence refs:
    # docs/en/instructions.md:23 ('## What are global instructions?').
    # Full policy: docs/en/markdown-lint-policy.md
    "MD026": False,  # Trailing punctuation in heading
    "MD036": True,   # Emphasis used instead of a heading
    
    # Horizontal rules
    "MD035": True,   # Horizontal rule style
    
    # Lists
    "MD004": True,   # Unordered list style
    "MD005": True,   # Inconsistent indentation for list items at the same level
    "MD006": True,   # Consider starting bulleted lists at the beginning of the line
    "MD007": True,   # Unordered list indentation
    "MD029": True,   # Ordered list item prefix
    "MD030": True,   # Spaces after list markers
    "MD031": True,   # Fenced code blocks should be surrounded by blank lines
    "MD032": True,   # Lists should be surrounded by blank lines
    
    # Code blocks
    "MD010": True,   # Hard tabs
    "MD014": True,   # Dollar signs used before commands without showing output
    # MD038 SCOPE-OUT 2026-08-23 (feat/lint-docs): unsound at line level in this
    # repo. Established style wraps inline code spans ACROSS lines (span opens
    # on one line, closes on the next) and prose/docs contain literal unpaired
    # backticks; both defeat regex pairing — per-line pairing produced 33 FPs,
    # cross-line parity tracking produced 101 FPs (parity desync poisons every
    # line after a literal backtick). Correct behaviour requires a CommonMark
    # parser (markdownlint-cli2); no real 'space inside code span' defect was
    # found in any sample. Checker function kept below for history.
    # Full policy: docs/en/markdown-lint-policy.md
    "MD038": False,  # Spaces inside code span elements
    "MD039": True,   # Spaces inside link text
    "MD040": True,   # Fenced code blocks should have a language specified
    "MD046": True,   # Code block style
    "MD048": True,   # Code fence style
    
    # Links
    "MD011": True,   # Reversed link syntax
    "MD034": True,   # Bare URL used
    "MD042": True,   # No empty links
    "MD051": True,   # Link fragments should be valid
    "MD052": True,   # Reference links and images should use a label that is defined
    "MD053": True,   # Link and image reference definitions should be needed
    
    # Images
    "MD045": True,   # Images should have alternate text (alt text)
    
    # Tables
    # MD055 SCOPE-OUT 2026-08-23 (feat/lint-docs): the implemented check
    # ("spacing around pipes") is NOT the real markdownlint MD055 (leading /
    # trailing pipe consistency — already covered by MD057 here). Multi-space
    # padding around pipes is legitimate table alignment, and indented tables
    # inside list items are established style. Evidence refs:
    # agent-e2e-validation SKILL.md:46,48 (3-space-indented table rows),
    # gcw-team-directory SKILL.md:15.
    # Full policy: docs/en/markdown-lint-policy.md
    "MD055": False,  # Table pipe style
    "MD056": True,   # Table column count
    "MD057": True,   # Table has a missing or invalid leading pipe
    "MD058": True,   # Tables should be surrounded by blank lines
    
    # Whitespace
    "MD009": True,   # Trailing spaces
    "MD012": True,   # Multiple consecutive blank lines
    "MD027": True,   # Multiple spaces after blockquote symbol
    "MD028": True,   # Blank line inside blockquote
    # (MD037 lives in the Emphasis section below — duplicate keys in a dict
    # literal overwrite earlier entries; deduplicated 2026-08-23.)
    
    # SCOPE-OUT 2026-08-23 (feat/lint-docs): line length contradicts established
    # style — frontmatter descriptions must stay single-line (YAML), agent
    # bodies and instructions are written as long prose lines, and rewrapping
    # was tried and disabled as destructive (vesma fca53d40: wrapping
    # fragments list items mid-content). Evidence refs:
    # docs/en/agents/gcw-engineering/tech-lead.md:399 (260-char prose),
    # user-simulation SKILL.md:3 (frontmatter description).
    # Full policy: docs/en/markdown-lint-policy.md
    "MD013": False,  # Line length (default 80, configurable)
    
    # Blockquotes
    # duplicate removed (F601): "MD027": True,   # Multiple spaces after blockquote symbol
    # duplicate removed (F601): "MD028": True,   # Blank line inside blockquote
    
    # Emphasis
    # duplicate removed (F601): "MD036": True,   # Emphasis used instead of a heading
    # MD037 SCOPE-OUT 2026-08-23 (feat/lint-docs): same class as MD038 —
    # emphasis resolution requires CommonMark delimiter-run flanking rules.
    # Established style defeats regex pairing: emphasis spans wrapped ACROSS
    # lines ('**fixing the\ncause**'), glob asterisks in prose ('vesma/* and
    # a2a-orchestrator/*'), snake_case in code spans. Iterations: original
    # regex 207 FPs (two-span lines) → sequential pairing 193 FPs (bold
    # containing code spans) → raw pairing 16 FPs (cross-line spans + globs).
    # Zero real findings across all sampling passes. Checker kept for history.
    # Full policy: docs/en/markdown-lint-policy.md
    "MD037": False,  # Spaces inside emphasis markers
    "MD049": True,   # Emphasis style should be consistent
    "MD050": True,   # Strong style should be consistent
    
    # SCOPE-OUT 2026-08-23 (feat/lint-docs): GCW uses intentional inline HTML
    # (<br/> in table cells, <sup>, <details>) AND the checker regex also flags
    # template placeholders (<API_KEY>, <your domain>, <version>) that are not
    # HTML at all — 271 findings were overwhelmingly placeholders. Precedent:
    # fix-markdown.py fix_md033 disable note ("GCW uses inline HTML
    # intentionally, so the rule is wrong for this codebase", vesma 37b5fbe3).
    # Evidence refs: response-style.instructions.md:728 (<blocked>),
    # git-workflow-specialist.agent.md:4 (<version> in frontmatter),
    # gcw-agent-behavior.instructions.md:123 (<your domain>).
    # Full policy: docs/en/markdown-lint-policy.md
    "MD033": False,  # Inline HTML
    
    # Front matter
    # MD041 SCOPE-OUT 2026-08-23 (feat/lint-docs): same rationale as the
    # pre-existing MD002 disable — instruction files deliberately open with
    # frontmatter + a '> **RU:** …' blockquote summary before the H1 (all 21
    # .github/instructions files). Adding an H1 above the blockquote is an
    # editorial change, not formatting. Evidence refs:
    # context-hygiene.instructions.md:6, terminal-safety.instructions.md:6.
    # Full policy: docs/en/markdown-lint-policy.md
    "MD041": False,  # First line in a file should be a top-level heading
}

# Configuration values
LINE_LENGTH_MAX = 120  # MD013
HEADING_STYLE = "atx"  # MD003
HR_STYLE = "---"  # MD035
LIST_STYLE = "dash"  # MD004
CODE_BLOCK_STYLE = "fenced"  # MD046
CODE_FENCE_STYLE = "backtick"  # MD048
EMPHASIS_STYLE = "asterisk"  # MD049
STRONG_STYLE = "asterisk"  # MD050

EXIT_OK = 0
EXIT_VIOLATIONS = 1
EXIT_ERROR = 2


def _untracked_noise(root: Path) -> Set[Path] | None:
    """Paths (files or dirs) git reports as untracked under `root`.

    Desk-noise exclusion for the release freshness gate (preflight-triage
    wave, 2026-12-01): a working desk carries UNTRACKED markdown that is
    not part of any release — scratch drafts/ and sibling git worktrees
    under wt/. A name-based skip is NOT safe: top-level drafts/ also
    carries TRACKED canon drafts (drafts/canon-unification/), so the
    precise criterion is git itself — untracked paths are skipped,
    everything tracked is linted wherever it lives. None means "cannot
    know" (no git, not a repo, git error or timeout) and callers must
    fall back to a FULL scan: uncertainty never silently greens a gate.
    """
    try:
        top = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, check=True, timeout=30,
        ).stdout.strip()
        proc = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain", "-z",
             "--untracked-files=normal", "--no-renames"],
            capture_output=True, text=True, check=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    noise: Set[Path] = set()
    for entry in proc.stdout.split("\0"):
        if entry.startswith("??") and len(entry) > 3:
            # -unormal collapses fully-untracked dirs into one "dir/" entry
            # (paths are repo-top-relative and unquoted under -z).
            noise.add(Path(top) / entry[3:])
    return noise


def _is_untracked(path: Path, noise: Set[Path]) -> bool:
    """True when `path` equals or lives under any untracked noise path."""
    try:
        resolved = path.resolve()
    except OSError:
        return False
    return any(resolved == n or resolved.is_relative_to(n) for n in noise)


def find_markdown_files(root: Path) -> List[Path]:
    """Find all .md files under root, excluding common non-project dirs.

    Git-aware (see _untracked_noise): inside a git repo, untracked paths
    are skipped — scratch must never red the release freshness gate while
    every TRACKED file is linted (fail closed for committed content).
    Outside a repo (tmp twins, plain dirs) the filter degrades to a full
    scan — the pre-2026-12 behavior.
    """
    exclude = {".git", "node_modules", "__pycache__", ".history", "artifacts", ".pytest_cache", ".cr"}
    # .cr excluded 2026-08-23: gitignored local run-artifacts dir (see .gitignore
    # line 53) — same rationale as a sibling project's .ansible-collection-draft exclusion.
    noise = _untracked_noise(root)
    files = []
    for p in root.rglob("*.md"):
        if any(part in exclude for part in p.parts):
            continue
        if noise is not None and _is_untracked(p, noise):
            continue
        files.append(p)
    return sorted(files)


def is_frontmatter(lines: List[str]) -> Tuple[bool, int]:
    """Check if file starts with YAML frontmatter. Returns (has_frontmatter, end_line)."""
    if not lines or not lines[0].strip() == "---":
        return False, 0
    in_code_block = False
    for i in range(1, len(lines)):
        stripped = lines[i].strip()
        # Track fenced code blocks so we don't mistake ``` inside code for frontmatter end
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        if stripped == "---":
            return True, i + 1
    return False, 0


def _body_range(lines: List[str]) -> Tuple[int, int]:
    """Return the [start, end) index range of the markdown body (after YAML frontmatter)."""
    has_fm, fm_end = is_frontmatter(lines)
    return (fm_end, len(lines)) if has_fm else (0, len(lines))


def _fence_states(lines: List[str]) -> List[bool]:
    """Return a parallel list; element i is True when line i is CONTENT inside a fenced code block.

    Fence delimiter lines themselves are False. Scanning starts after YAML
    frontmatter. Handles ``` and ```` markers; a longer fence closes a
    shorter one per CommonMark. Added 2026-08-23 — the majority of checker
    false positives came from scanning fenced content as markdown.
    """
    states = [False] * len(lines)
    start, end = _body_range(lines)
    in_block = False
    marker = ""
    for i in range(start, end):
        stripped = lines[i].strip()
        if not in_block:
            if stripped.startswith("````"):
                in_block, marker = True, "````"
            elif stripped.startswith("```"):
                in_block, marker = True, "```"
        elif stripped.startswith(marker):
            in_block, marker = False, ""
        else:
            states[i] = True
    return states


def check_md001(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD001: Heading levels should only increment by one level at a time.

    2026-08-23: skip fenced code blocks and YAML frontmatter — bash comments
    ('# do things') inside fences were counted as level-1 headings and
    produced false level-increment violations."""
    violations = []
    prev_level = 0
    fences = _fence_states(lines)
    fm_start, fm_end = _body_range(lines)
    for i in range(fm_start, fm_end):
        if fences[i]:
            continue
        m = re.match(r"^(#{1,6})\s+", lines[i])
        if m:
            level = len(m.group(1))
            if prev_level > 0 and level > prev_level + 1:
                violations.append((i + 1, f"MD001: Heading level incremented by {level - prev_level} (expected max +1)"))
            prev_level = level
    return violations


def check_md002(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD002: First heading should be a top-level heading."""
    violations = []
    has_fm, fm_end = is_frontmatter(lines)
    start = fm_end if has_fm else 0
    
    for i in range(start, len(lines)):
        line = lines[i]
        m = re.match(r"^(#{1,6})\s+", line)
        if m:
            if len(m.group(1)) != 1:
                violations.append((i + 1, f"MD002: First heading is level {len(m.group(1))}, expected level 1"))
            break
    return violations


def check_md003(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD003: Heading style should be atx."""
    violations = []
    has_fm, fm_end = is_frontmatter(lines)
    start = fm_end if has_fm else 0
    fences = _fence_states(lines)
    
    for i in range(start, len(lines)):
        line = lines[i]
        # 2026-08-23: skip fenced content — YAML '---' delimiters inside
        # ```yaml examples were misread as setext underlines.
        if fences[i] or (i + 1 < len(lines) and fences[i + 1]):
            continue
        # Check for setext-style headings (underlined with === or ---)
        if i + 1 < len(lines):
            next_line = lines[i + 1].strip()
            prev_line = lines[i - 1].strip() if i > 0 else ""
            # Skip if previous line is blank (then --- is HR, not setext)
            if not prev_line:
                continue
            if re.match(r"^=+\s*$", next_line) and line.strip() and not line.strip().startswith("#"):
                violations.append((i + 1, "MD003: Setext-style heading (use atx style: # Heading)"))
            elif re.match(r"^-+\s*$", next_line) and line.strip() and not line.strip().startswith("#"):
                violations.append((i + 1, "MD003: Setext-style heading (use atx style: ## Heading)"))
    return violations


def check_md018(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD018: No space after hash on atx style heading."""
    violations = []
    in_code_block = False
    for i, line in enumerate(lines, start=1):
        if line.strip().startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        # 2026-08-23: require a letter right after the hashes — '#11 wins…'
        # (rule-number references at line start) are not headings.
        if re.match(r"^#{1,6}[A-Za-zА-Яа-яЁё]", line):
            violations.append((i, "MD018: No space after hash on atx style heading"))
    return violations


def check_md019(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD019: Multiple spaces after hash on atx style heading."""
    violations = []
    in_code_block = False
    for i, line in enumerate(lines, start=1):
        if line.strip().startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        if re.match(r"^#+\s{2,}", line):
            violations.append((i, "MD019: Multiple spaces after hash on atx style heading"))
    return violations


def check_md020(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD020: No space inside hashes on closed atx style heading."""
    violations = []
    for i, line in enumerate(lines, start=1):
        if re.match(r"^#+[^#\s].*[^#\s]#+\s*$", line):
            violations.append((i, "MD020: No space inside hashes on closed atx style heading"))
    return violations


def check_md021(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD021: Multiple spaces inside hashes on closed atx style heading."""
    violations = []
    for i, line in enumerate(lines, start=1):
        if re.match(r"^#+\s{2,}.*\s{2,}#+\s*$", line):
            violations.append((i, "MD021: Multiple spaces inside hashes on closed atx style heading"))
    return violations


def check_md022(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD022: Headings should be surrounded by blank lines.

    2026-08-23 rewrite: (1) skip fenced code blocks and YAML frontmatter —
    bash '#' comments and example headings inside fences were flagged;
    (2) require a blank line on BOTH sides unconditionally — the repo style
    (response-style 'Blank line BEFORE and AFTER') does not exempt headings
    that follow tables or lists, so the old sibling exemptions are removed."""
    violations = []
    fences = _fence_states(lines)
    fm_start, fm_end = _body_range(lines)
    for i in range(fm_start, fm_end):
        if fences[i]:
            continue
        line = lines[i]
        if re.match(r"^#{1,6}\s+", line):
            if i > fm_start and lines[i - 1].strip():
                violations.append((i + 1, "MD022: Heading should be preceded by blank line"))
            if i + 1 < fm_end and lines[i + 1].strip():
                violations.append((i + 1, "MD022: Heading should be followed by blank line"))
    return violations


def check_md023(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD023: Headings must start at the beginning of the line.

    2026-08-23: skip YAML frontmatter — wrapped multi-line 'description:'
    values whose continuation begins with '## ' were misread as indented
    headings (all 13 findings were this pattern in SKILL.md files)."""
    violations = []
    in_code_block = False
    fm_start, fm_end = _body_range(lines)
    for i in range(fm_start, fm_end):
        line = lines[i]
        if line.strip().startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        if re.match(r"^\s+#{1,6}\s+", line):
            violations.append((i + 1, "MD023: Heading must start at the beginning of the line"))
    return violations


def check_md024(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD024: Multiple headings with the same content (siblings_only mode).

    2026-08-23 rewrite: implemented markdownlint 'siblings_only' semantics —
    a duplicate is flagged only within the same parent section. Keep-a-
    Changelog files legitimately repeat '### Fixed' / '### Added' under each
    '## [x.y.z]' version parent; instructions repeat '### Rules' under
    different '##' parents (82 findings were all of this legitimate kind)."""
    violations = []
    # Allow duplicate headings that are standard section names across skills/agents
    allowed_duplicates = {"Routing table", "Применение", "Scope", "Decision", "When to invoke", "Output format", "When to apply"}
    if path.name == "CHANGELOG.md":
        # Keep-a-Changelog canonical subsection names repeat within a version
        # section in this repo's organic history (the 0.7.0 section accumulated
        # several '### Fixed' lists). Scoped to CHANGELOG.md only (2026-08-23).
        allowed_duplicates |= {"Added", "Changed", "Deprecated", "Removed", "Fixed", "Security"}
    fences = _fence_states(lines)
    fm_start, fm_end = _body_range(lines)
    stack: List[Tuple[int, str]] = []
    seen_by_parent: Dict[Tuple[str, ...], Set[str]] = {}
    for i in range(fm_start, fm_end):
        if fences[i]:
            continue
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", lines[i])
        if not m:
            continue
        level = len(m.group(1))
        text = m.group(2)
        if text.startswith("```"):
            continue
        while stack and stack[-1][0] >= level:
            stack.pop()
        if text not in allowed_duplicates and not text.startswith("GCW: "):
            parent = tuple(t for _, t in stack)
            bucket = seen_by_parent.setdefault(parent, set())
            if text in bucket:
                where = " > ".join(parent) if parent else "file root"
                violations.append((i + 1, f"MD024: Duplicate heading '{text}' (sibling under: {where})"))
            else:
                bucket.add(text)
        stack.append((level, text))
    return violations


def check_md025(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD025: Multiple top-level headings."""
    violations = []
    has_fm, fm_end = is_frontmatter(lines)
    start = fm_end if has_fm else 0
    top_level_count = 0
    in_code_block = False
    fence_marker = None
    
    for i in range(start, len(lines)):
        line = lines[i]
        stripped = line.strip()
        # Track fenced code blocks (support ``` and ````)
        if stripped.startswith("````"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "````"
            elif fence_marker == "````":
                in_code_block = False
                fence_marker = None
            continue
        if stripped.startswith("```"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "```"
            elif fence_marker == "```":
                in_code_block = False
                fence_marker = None
            continue
        if in_code_block:
            continue
        if re.match(r"^#\s+", line):
            top_level_count += 1
            if top_level_count > 1:
                violations.append((i + 1, "MD025: Multiple top-level headings"))
    return violations


def check_md026(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD026: Trailing punctuation in heading."""
    violations = []
    for i, line in enumerate(lines, start=1):
        m = re.match(r"^(#{1,6})\s+(.+)$", line)
        if m:
            text = m.group(2).strip()
            if text and text[-1] in ".,;:!?":
                violations.append((i, f"MD026: Trailing punctuation in heading '{text}'"))
    return violations


def check_md036(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD036: Emphasis used instead of a heading."""
    violations = []
    in_code_block = False
    fence_marker = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        # Track fenced code blocks
        if stripped.startswith("````"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "````"
            elif fence_marker == "````":
                in_code_block = False
                fence_marker = None
            continue
        if stripped.startswith("```"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "```"
            elif fence_marker == "```":
                in_code_block = False
                fence_marker = None
            continue
        if in_code_block:
            continue
        # Check if line is just emphasized text (could be a heading)
        if re.match(r"^\*\*[^*]+\*\*\s*$", stripped) or re.match(r"^__[^_]+__\s*$", stripped):
            # Find previous non-blank line
            prev_idx = i - 1
            while prev_idx >= 0 and not lines[prev_idx].strip():
                prev_idx -= 1
            # Find next non-blank line
            next_idx = i + 1
            while next_idx < len(lines) and not lines[next_idx].strip():
                next_idx += 1
            # If line is preceded by blank line AND followed by content (not blank), it is likely a heading
            prev_blank = prev_idx < 0 or not lines[prev_idx].strip()
            has_content_after = next_idx < len(lines) and lines[next_idx].strip()
            if prev_blank and has_content_after:
                violations.append((i + 1, "MD036: Emphasis used instead of a heading"))
    return violations


def check_md006(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD006: Consider starting bulleted lists at the beginning of the line."""
    violations = []
    in_code_block = False
    fence_marker = None
    in_list = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("````"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "````"
            elif fence_marker == "````":
                in_code_block = False
                fence_marker = None
            continue
        if stripped.startswith("```"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "```"
            elif fence_marker == "```":
                in_code_block = False
                fence_marker = None
            continue
        if in_code_block:
            continue
        # Top-level list items should start at column 0
        m = re.match(r"^([-*+]|\d+\.)\s+", stripped)
        if m:
            indent = len(line) - len(line.lstrip())
            if indent == 0:
                in_list = True
            elif indent > 0 and in_list and not re.match(r"^\s+([-*+]|\d+\.)\s+", stripped):
                # Continuation line
                continue
            elif indent > 3 and in_list:
                violations.append((i + 1, "MD006: Consider starting bulleted lists at the beginning of the line"))
        else:
            if not stripped:
                continue
            in_list = False
    return violations


def check_md035(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD035: Horizontal rule style should be consistent."""
    violations = []
    in_code_block = False
    fence_marker = None
    hr_styles = []
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("````"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "````"
            elif fence_marker == "````":
                in_code_block = False
                fence_marker = None
            continue
        if stripped.startswith("```"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "```"
            elif fence_marker == "```":
                in_code_block = False
                fence_marker = None
            continue
        if in_code_block:
            continue
        # Detect HR: ---, ***, ___
        if re.match(r"^([-*_])\1{2,}\s*$", stripped):
            hr_styles.append((i + 1, stripped[0]))
    if len(hr_styles) >= 2:
        first_style = hr_styles[0][1]
        for line_no, style in hr_styles[1:]:
            if style != first_style:
                violations.append((line_no, f"MD035: Horizontal rule style '{style}' inconsistent (expected '{first_style}')"))
    return violations


def check_md051(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD051: Link fragments should be valid (anchor exists in target file)."""
    violations = []
    in_code_block = False
    fence_marker = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("````"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "````"
            elif fence_marker == "````":
                in_code_block = False
                fence_marker = None
            continue
        if stripped.startswith("```"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "```"
            elif fence_marker == "```":
                in_code_block = False
                fence_marker = None
            continue
        if in_code_block:
            continue
        # Find [text](#anchor) — internal links with anchors
        for m in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", line):
            target = m.group(1)
            if target.startswith("#"):
                # Internal anchor
                anchor = target[1:].lower().replace(" ", "-")
                # We can't fully verify without the file's headings, so just warn if anchor is suspicious
                if not re.match(r"^[a-z0-9\-_/]+$", anchor):
                    violations.append((i + 1, f"MD051: Link anchor '{target}' has invalid characters"))
    return violations


def check_md052(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD052: Reference links and images should use a label that is defined."""
    violations = []
    in_code_block = False
    fence_marker = None
    # Find all defined labels: [id]: http...
    defined_labels = set()
    for line in lines:
        m = re.match(r"^\s*\[([^\]]+)\]:\s+\S+", line)
        if m:
            defined_labels.add(m.group(1).lower())
    # Find all references
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("````"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "````"
            elif fence_marker == "````":
                in_code_block = False
                fence_marker = None
            continue
        if stripped.startswith("```"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "```"
            elif fence_marker == "```":
                in_code_block = False
                fence_marker = None
            continue
        if in_code_block:
            continue
        # Find [text][label] (reference link)
        for m in re.finditer(r"\[([^\]]+)\]\[([^\]]+)\]", line):
            label = m.group(2).lower()
            if label not in defined_labels:
                violations.append((i + 1, f"MD052: Reference link '[{m.group(1)}][{m.group(2)}]' is not defined"))
    return violations


def check_md053(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD053: Link and image reference definitions should be needed."""
    violations = []
    # 2026-11-16: fenced content is masked — template code blocks legitimately
    # show `[<project>/<scope>]:`-style lines that are not link reference
    # definitions (same fence-masking rationale as MD057 / _fence_states).
    fences = _fence_states(lines)
    # Find all defined labels
    defined = {}  # label -> line_no
    for i, line in enumerate(lines):
        if fences[i]:
            continue
        m = re.match(r"^\s*\[([^\]]+)\]:\s+(\S+)", line)
        if m:
            defined[m.group(1).lower()] = (i + 1, m.group(2))
    # Find all used labels
    used = set()
    for i, line in enumerate(lines):
        if fences[i]:
            continue
        for m in re.finditer(r"\[([^\]]+)\]\[([^\]]+)\]", line):
            used.add(m.group(2).lower())
    for label, (line_no, url) in defined.items():
        if label not in used:
            violations.append((line_no, f"MD053: Link reference '[{label}]' is defined but not used"))
    return violations


def check_md057(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD057: Table rows must have a trailing pipe.

    Table rows are lines whose stripped form starts with '|' (the GFM
    leading-pipe convention used throughout this project). 2026-08-23: (1)
    the old check treated ANY line containing '|' as a table row and flagged
    prose/code with pipes; (2) lines that start INSIDE a wrapped inline code
    span (cross-line parity) are skipped — wrapped continuations may begin
    with '|'."""
    violations = []
    fences = _fence_states(lines)
    span_opens = _inline_code_span_opens(lines)
    fm_start, fm_end = _body_range(lines)
    for i in range(fm_start, fm_end):
        if fences[i] or span_opens[i]:
            continue
        stripped = lines[i].strip()
        if stripped.startswith("|") and not stripped.endswith("|"):
            violations.append((i + 1, "MD057: Table row is missing trailing pipe"))
    return violations


def check_md004(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD004: Unordered list style should be consistent."""
    violations = []
    markers = set()
    in_code_block = False
    fence_marker = None
    for i, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("````"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "````"
            elif fence_marker == "````":
                in_code_block = False
                fence_marker = None
            continue
        if stripped.startswith("```"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "```"
            elif fence_marker == "```":
                in_code_block = False
                fence_marker = None
            continue
        if in_code_block:
            continue
        m = re.match(r"^(\s*)([-*+])\s+", line)
        if m:
            # Skip if this is a continuation line (previous non-blank line is not a list item)
            if i > 1:
                prev_non_blank = None
                for j in range(i - 2, -1, -1):
                    if lines[j].strip():
                        prev_non_blank = lines[j]
                        break
                if prev_non_blank and not re.match(r"^\s*[-*+]\s+", prev_non_blank) and not re.match(r"^\s*\d+\.\s+", prev_non_blank):
                    # This is a continuation line, not a new list item
                    if len(m.group(1)) > 0:
                        continue
            markers.add(m.group(2))
    
    if len(markers) > 1:
        dominant = max(markers, key=lambda m: sum(1 for ln in lines if re.match(rf"^\s*{re.escape(m)}\s+", ln)))
        in_code_block = False
        fence_marker = None
        for i, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith("````"):
                if not in_code_block:
                    in_code_block = True
                    fence_marker = "````"
                elif fence_marker == "````":
                    in_code_block = False
                    fence_marker = None
                continue
            if stripped.startswith("```"):
                if not in_code_block:
                    in_code_block = True
                    fence_marker = "```"
                elif fence_marker == "```":
                    in_code_block = False
                    fence_marker = None
                continue
            if in_code_block:
                continue
            m = re.match(r"^(\s*)([-*+])\s+", line)
            if m and m.group(2) != dominant:
                # Skip if this is a continuation line
                if i > 1:
                    prev_non_blank = None
                    for j in range(i - 2, -1, -1):
                        if lines[j].strip():
                            prev_non_blank = lines[j]
                            break
                    if prev_non_blank and not re.match(r"^\s*[-*+]\s+", prev_non_blank) and not re.match(r"^\s*\d+\.\s+", prev_non_blank):
                        if len(m.group(1)) > 0:
                            continue
                violations.append((i, f"MD004: Inconsistent list marker '{m.group(2)}' (expected '{dominant}')"))
    return violations


def check_md005(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD005: Inconsistent indentation for list items at the same level."""
    violations = []
    # Track indentation levels per list marker type
    indent_levels: Dict[str, Dict[int, int]] = {}
    for i, line in enumerate(lines, start=1):
        m = re.match(r"^(\s*)([-*+]|\d+\.)\s+", line)
        if m:
            indent = len(m.group(1))
            marker = m.group(2)
            if marker not in indent_levels:
                indent_levels[marker] = {}
            if indent not in indent_levels[marker]:
                indent_levels[marker][indent] = i
            # Only flag if same marker at same indent has different indent (shouldn't happen)
            # Actually MD005 is about same-level items having same indent
            # So we check if consecutive items at same logical level have same indent
    return violations


def check_md007(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD007: Unordered list indentation.

    Accepts (a) indentation that is a multiple of 2 (standard nesting), or
    (b) indentation equal to the content offset of the nearest preceding
    parent item ('1. ' -> 3 spaces) — the CommonMark alignment used
    throughout this repo (A2A recovery steps in agent bodies nest '-' under
    '1.'). 2026-08-23 rewrite: the old '% 2' check flagged every 3-space
    sub-bullet under an ordered parent (72 false positives)."""
    violations = []
    fences = _fence_states(lines)
    fm_start, fm_end = _body_range(lines)
    stack: List[Tuple[int, int]] = []  # (indent, content_offset) of open items
    for i in range(fm_start, fm_end):
        if fences[i]:
            continue
        line = lines[i]
        m = re.match(r"^(\s*)([-*+]|\d+\.)\s+", line)
        if m:
            indent = len(m.group(1))
            marker = m.group(2)
            while stack and stack[-1][0] >= indent:
                stack.pop()
            parent_offset = stack[-1][1] if stack else None
            stack.append((indent, indent + len(marker) + 1))
            if marker in "-*+" and indent > 0:
                ok = indent % 2 == 0 or indent == parent_offset
                if not ok:
                    violations.append((i + 1, f"MD007: Unordered list indentation is {indent} spaces (expected multiple of 2 or parent alignment)"))
        elif line.strip() and not line[:1].isspace():
            stack = []
    return violations


def check_md029(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD029: Ordered list item prefix (markdownlint 'one_or_ordered' style).

    A list is valid when every item uses the same number ('1.' repeated —
    CommonMark auto-numbering idiom) or when numbers increment by one. Blank
    lines (loose lists) and indented continuation/nested lines do NOT reset
    the counter. 2026-08-23 rewrite: the old implementation reset 'expected'
    on every non-list line and flagged every loose list from item 2 onward
    (467 findings, overwhelmingly false). Per-level state keeps nested lists
    independent."""
    violations = []
    fences = _fence_states(lines)
    fm_start, fm_end = _body_range(lines)
    state: Dict[int, Dict[str, int]] = {}  # indent -> {first, last}
    for i in range(fm_start, fm_end):
        if fences[i]:
            continue
        line = lines[i]
        m = re.match(r"^(\s*)(\d+)\.\s+", line)
        if m:
            indent = len(m.group(1))
            num = int(m.group(2))
            st = state.get(indent)
            if st is None:
                state[indent] = {"first": num, "last": num}
            else:
                if num != st["last"] + 1 and num != st["first"]:
                    violations.append((i + 1, f"MD029: Ordered list item prefix is {num} (expected {st['last'] + 1} or {st['first']})"))
                st["last"] = num
        elif line.strip() and not line[:1].isspace():
            # Column-0 non-list content ends the list block; blank lines and
            # indented continuations keep it (loose lists, nested items).
            state = {}
    return violations


def check_md030(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD030: Spaces after list markers should be 1."""
    violations = []
    for i, line in enumerate(lines, start=1):
        m = re.match(r"^(\s*)([-*+]|\d+\.)\s+", line)
        if m:
            marker = m.group(2)
            after_marker = line.lstrip()[len(marker):]
            spaces = len(after_marker) - len(after_marker.lstrip())
            if spaces != 1:
                violations.append((i, f"MD030: {spaces} spaces after list marker (expected 1)"))
    return violations


def check_md031(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD031: Fenced code blocks should be surrounded by blank lines.

    Correct semantics (markdownlint): the line BEFORE an opening fence and
    the line AFTER a closing fence must be blank (or start/end of file).
    2026-08-23 rewrite: the previous implementation applied both neighbour
    checks to both fence types, flagging every block that had content — a
    perfectly-formatted block produced two violations (1088 findings were
    ~90% this checker bug, verified empirically)."""
    violations = []
    in_block = False
    marker = ""
    fm_start, fm_end = _body_range(lines)
    for i in range(fm_start, fm_end):
        stripped = lines[i].strip()
        if not in_block:
            if stripped.startswith("````"):
                in_block, marker = True, "````"
            elif stripped.startswith("```"):
                in_block, marker = True, "```"
            else:
                continue
            if i > fm_start and lines[i - 1].strip():
                violations.append((i + 1, "MD031: Fenced code block should be preceded by blank line"))
        elif stripped.startswith(marker):
            in_block = False
            marker = ""
            if i + 1 < fm_end and lines[i + 1].strip():
                violations.append((i + 1, "MD031: Fenced code block should be followed by blank line"))
    return violations


def check_md032(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD032: Lists should be surrounded by blank lines.

    2026-08-23: skip fenced code blocks and YAML frontmatter — YAML/bash
    examples containing '- item' lines inside fences were misread as lists."""
    violations = []
    fences = _fence_states(lines)
    fm_start, fm_end = _body_range(lines)
    in_list = False
    for i in range(fm_start, fm_end):
        if fences[i]:
            continue
        line = lines[i]
        is_list = bool(re.match(r"^(\s*)([-*+]|\d+\.)\s+", line))
        # Indented continuation of a list item (any non-empty indented line) keeps us in the list.
        is_continuation = in_list and bool(re.match(r"^\s+\S", line))
        if is_list and not in_list:
            # Start of list
            if i > fm_start and lines[i - 1].strip():
                violations.append((i + 1, "MD032: List should be preceded by blank line"))
            in_list = True
        elif not is_list and in_list and not is_continuation:
            # End of list
            if line.strip():
                violations.append((i + 1, "MD032: List should be followed by blank line"))
            in_list = False
    return violations


def check_md010(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD010: Hard tabs should not be used."""
    violations = []
    for i, line in enumerate(lines, start=1):
        if "\t" in line:
            violations.append((i, "MD010: Hard tab found (use spaces instead)"))
    return violations


def check_md014(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD014: Dollar signs used before commands without showing output."""
    violations = []
    in_code = False
    for i, line in enumerate(lines, start=1):
        if line.strip().startswith("```"):
            in_code = not in_code
        elif in_code and line.strip().startswith("$ "):
            # Check if next line is also a command (no output shown)
            if i < len(lines) and lines[i].strip().startswith("$ "):
                violations.append((i, "MD014: Dollar sign before command without showing output"))
    return violations


def check_md038(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD038: Spaces inside code span elements.

    2026-08-23 rewrite: backtick runs pair sequentially WITH cross-line
    parity — this repo's prose wraps code spans across lines (span opens on
    one line, closes on the next), which the old per-line regex mis-paired
    (33 false positives). Fenced content is skipped."""
    violations = []
    fences = _fence_states(lines)
    fm_start, fm_end = _body_range(lines)
    run_re = re.compile(r"`+")
    open_span = False
    for i in range(fm_start, fm_end):
        if fences[i] or "```" in lines[i]:
            open_span = False
            continue
        line = lines[i]
        spans = [m.span() for m in run_re.finditer(line)]
        idx = 0
        if open_span and spans:
            # First run closes a span opened on an earlier line: no space
            # may directly precede the closing backtick.
            s, _e = spans[0]
            before = line[:s]
            if before != before.rstrip():
                violations.append((i + 1, "MD038: Spaces inside code span element"))
            idx = 1
        while idx + 1 < len(spans) + 1 and idx + 1 <= len(spans) - 1:
            o_s, o_e = spans[idx]
            c_s, _c_e = spans[idx + 1]
            content = line[o_e:c_s]
            if content != content.strip():
                violations.append((i + 1, "MD038: Spaces inside code span element"))
                break
            idx += 2
        n = len(spans) - (1 if open_span and spans else 0)
        if n % 2 == 1:
            open_span = not open_span
    return violations


def check_md039(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD039: Spaces inside link text — real links only, raw link text.

    2026-08-23 rewrite: the old heuristic flagged ANY bracketed text with
    spaces (bash tests like '[ -n "$VAR" ]'). Now only actual
    '[text](url)' link texts are checked. The link text is checked RAW —
    stripping inline code spans first turned '[Install into `~/.copilot`]'
    into '[Install into ]' and produced 82 false positives."""
    violations = []
    fences = _fence_states(lines)
    fm_start, fm_end = _body_range(lines)
    for i in range(fm_start, fm_end):
        if fences[i]:
            continue
        for m in re.finditer(r"\[([^\]]*)\]\([^)]*\)", lines[i]):
            if m.group(1) != m.group(1).strip():
                violations.append((i + 1, "MD039: Spaces inside link text"))
                break
    return violations


def check_md040(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD040: Fenced code blocks should have a language specified.

    2026-08-23 rewrite: marker-length aware — a ````markdown block containing
    an inner ```mermaid block no longer desyncs the state machine (the old
    toggle treated the 4-backtick fence as a 3-backtick one and flagged the
    inner CLOSING fence as an opening without language). Also skips YAML
    frontmatter and handles indented fences."""
    violations = []
    fm_start, fm_end = _body_range(lines)
    in_block = False
    marker_len = 0
    for i in range(fm_start, fm_end):
        stripped = lines[i].strip()
        if not in_block:
            m = re.match(r"^(`{3,})", stripped)
            if m:
                marker_len = len(m.group(1))
                info = stripped[marker_len:].strip()
                if not info:
                    violations.append((i + 1, "MD040: Fenced code block missing language specifier"))
                in_block = True
        else:
            if re.fullmatch(r"`{%d,}" % marker_len, stripped):
                in_block = False
    return violations


def check_md046(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD046: Code block style should be fenced."""
    violations = []
    in_code_block = False
    fence_marker = None
    for i, line in enumerate(lines, start=1):
        # Track fenced code blocks (support ``` and ````)
        stripped = line.strip()
        # Check 4+ backticks FIRST to avoid matching inside 4-backtick blocks
        if stripped.startswith("````"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "````"
            elif fence_marker == "````":
                in_code_block = False
                fence_marker = None
            continue
        if stripped.startswith("```"):
            if not in_code_block:
                in_code_block = True
                fence_marker = "```"
            elif fence_marker == "```":
                in_code_block = False
                fence_marker = None
            continue
        if in_code_block:
            continue
        # Check for indented code blocks (4 spaces)
        # Must be preceded by blank line and not be a list item
        if re.match(r"^    \S", line) and i > 1 and not lines[i - 2].strip():
            # Skip if it's a continuation of a list item (indented text after list marker)
            if re.match(r"^    [-*+]\s+", line) or re.match(r"^    \d+\.\s+", line):
                continue
            # Skip if previous non-blank line is a list item (this is continuation)
            for j in range(i - 2, -1, -1):
                if lines[j].strip():
                    if re.match(r"^\s*[-*+]\s+", lines[j]) or re.match(r"^\s*\d+\.\s+", lines[j]):
                        break
                    else:
                        violations.append((i, "MD046: Indented code block (use fenced code blocks with ```)"))
                        break
                # If we hit another blank line, stop looking
                if not lines[j].strip() and j < i - 2:
                    violations.append((i, "MD046: Indented code block (use fenced code blocks with ```)"))
                    break
    return violations


def check_md048(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD048: Code fence style should be backtick."""
    violations = []
    for i, line in enumerate(lines, start=1):
        if line.strip().startswith("~~~"):
            violations.append((i, "MD048: Tilde code fence (use backtick ``` instead)"))
    return violations


def check_md011(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD011: Reversed link syntax — actual '(url)[label]' outside code spans.

    2026-08-23 rewrite: strip inline code spans and fenced content first —
    the old regex matched sed/grep patterns like '(token|key)[=: ]' inside
    code examples."""
    violations = []
    fences = _fence_states(lines)
    fm_start, fm_end = _body_range(lines)
    for i in range(fm_start, fm_end):
        if fences[i]:
            continue
        cleaned = _strip_code_spans(lines[i])
        if re.search(r"\([^)\s][^)]*\)\s*\[[^\]]+\](?!\()", cleaned):
            violations.append((i + 1, "MD011: Reversed link syntax (use [text](url) not (url)[text])"))
    return violations


def check_md034(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD034: Bare URL used. 2026-08-23: skip fenced content (URLs inside
    ```bash clone examples are not prose)."""
    violations = []
    fences = _fence_states(lines)
    for i, line in enumerate(lines):
        if fences[i]:
            continue
        # Skip inline code
        if "`" in line:
            continue
        # Find bare URLs that are not already wrapped in angle brackets or links
        for match in re.finditer(r"https?://[^\s\)<>]+", line):
            # removed dead local (F841): url = match.group()
            start, end = match.start(), match.end()
            # Skip if preceded by '(' or '<' and followed by '>' or ')'
            if start > 0 and line[start - 1] == '<' and end < len(line) and line[end] == '>':
                continue
            if start > 0 and line[start - 1] == '(' and end < len(line) and line[end] == ')':
                continue
            violations.append((i + 1, "MD034: Bare URL used (wrap in angle brackets or make a link)"))
            break  # One violation per line is enough
    return violations


def check_md042(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD042: No empty links."""
    violations = []
    for i, line in enumerate(lines, start=1):
        if re.search(r"\[[^\]]+\]\(\s*\)", line):
            violations.append((i, "MD042: Empty link"))
    return violations


def check_md045(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD045: Images should have alternate text."""
    violations = []
    for i, line in enumerate(lines, start=1):
        if re.search(r"!\[\s*\]\([^)]+\)", line):
            violations.append((i, "MD045: Image missing alternate text"))
    return violations


def check_md055(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD055: Table pipe style should be consistent."""
    violations = []
    for i, line in enumerate(lines, start=1):
        if "|" in line and not line.strip().startswith("```"):
            # Check for inconsistent spacing around pipes
            if re.search(r"\|\s{2,}|\s{2,}\|", line):
                violations.append((i, "MD055: Inconsistent spacing around table pipes"))
    return violations


def _inline_code_span_opens(lines: List[str]) -> List[bool]:
    """Element i is True when line i STARTS inside an inline code span opened on an earlier line.

    Approximates CommonMark: backtick runs pair sequentially across body lines
    (outside fenced blocks); an odd remaining run count leaves a span open at
    EOL. Needed because wrapped prose in this repo opens a span on one line
    and closes it on the next (2026-08-23)."""
    opens = [False] * len(lines)
    fences = _fence_states(lines)
    fm_start, fm_end = _body_range(lines)
    run_re = re.compile(r"`+")
    open_span = False
    for i in range(fm_start, fm_end):
        if fences[i] or "```" in lines[i]:
            open_span = False
            continue
        opens[i] = open_span
        n = len(run_re.findall(lines[i]))
        if open_span and n > 0:
            n -= 1  # first run closes the span opened earlier
        if n % 2 == 1:
            open_span = not open_span
    return opens


def _table_col_count(row: str) -> int:
    """Count table columns: strip inline code spans and escaped pipes first."""
    s = _strip_code_spans(row)
    s = s.replace("\\|", "")
    pipes = s.count("|")
    return pipes - 1 if pipes >= 1 else 0


def check_md056(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD056: Table column count should be consistent.

    2026-08-23 rewrite: table rows are leading-pipe lines (GFM convention
    used in this project); pipes inside inline code spans ('[scope | mode]')
    and escaped pipes no longer count as column separators; fenced content
    is skipped."""
    violations = []
    fences = _fence_states(lines)
    fm_start, fm_end = _body_range(lines)
    in_table = False
    expected_cols = 0
    for i in range(fm_start, fm_end):
        if fences[i]:
            continue
        stripped = lines[i].strip()
        if stripped.startswith("|"):
            cols = _table_col_count(stripped)
            if not in_table:
                in_table = True
                expected_cols = cols
            elif cols != expected_cols:
                violations.append((i + 1, f"MD056: Table column count is {cols} (expected {expected_cols})"))
        elif stripped:
            in_table = False
            expected_cols = 0
    return violations


def check_md058(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD058: Tables should be surrounded by blank lines.

    2026-08-23 rewrite: table rows are leading-pipe lines ONLY (GFM
    convention); the old '"|" in line' test treated any prose/code line
    containing a pipe as a table row, and it scanned frontmatter and fenced
    content too (202 findings were largely false)."""
    violations = []
    fences = _fence_states(lines)
    fm_start, fm_end = _body_range(lines)
    in_table = False
    for i in range(fm_start, fm_end):
        if fences[i]:
            continue
        line = lines[i]
        stripped = line.strip()
        is_row = stripped.startswith("|")
        if is_row and not in_table:
            if i > fm_start and lines[i - 1].strip():
                violations.append((i + 1, "MD058: Table should be preceded by blank line"))
            in_table = True
        elif not is_row and in_table:
            if stripped:
                violations.append((i + 1, "MD058: Table should be followed by blank line"))
            in_table = False
    return violations


def check_md009(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD009: Trailing spaces."""
    violations = []
    for i, line in enumerate(lines, start=1):
        stripped = line.rstrip("\n")
        # Allow trailing spaces in blockquotes (used for <br> line breaks)
        if stripped.startswith(">") and stripped.rstrip() != stripped:
            continue
        if stripped != line.rstrip():
            violations.append((i, "MD009: Trailing whitespace"))
    return violations


def check_md012(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD012: Multiple consecutive blank lines — outside fenced code blocks.

    2026-08-23: fenced examples may legitimately contain consecutive blank
    lines; the old version scanned them too."""
    violations = []
    fences = _fence_states(lines)
    prev_blank = False
    for i, line in enumerate(lines):
        if fences[i]:
            prev_blank = False
            continue
        is_blank = not line.strip()
        if is_blank and prev_blank:
            violations.append((i + 1, "MD012: Multiple consecutive blank lines"))
        prev_blank = is_blank
    return violations


def check_md013(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD013: Line length."""
    violations = []
    for i, line in enumerate(lines, start=1):
        stripped = line.rstrip("\n")
        # Skip code blocks, URLs, headings, tables, and list items
        if (stripped.startswith("```") or 
            stripped.startswith("#") or 
            "|" in stripped or
            re.match(r"^\s*[-*+]\s+", stripped) or
            re.match(r"^\s*\d+\.\s+", stripped)):
            continue
        if len(stripped) > LINE_LENGTH_MAX:
            violations.append((i, f"MD013: Line length is {len(stripped)} (max {LINE_LENGTH_MAX})"))
    return violations


def check_md027(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD027: Multiple spaces after blockquote symbol.

    2026-08-23: exempt blockquote list-item continuations — under
    '> - item' the wrapped continuation correctly carries the item's content
    indent ('>   (…)'), which is proper CommonMark, not sloppy spacing."""
    violations = []
    fences = _fence_states(lines)
    for i, line in enumerate(lines):
        if fences[i]:
            continue
        m = re.match(r"^>\s{2,}\S", line)
        if not m:
            continue
        exempt = False
        j = i - 1
        while j >= 0 and lines[j].strip() and not fences[j]:
            if re.match(r"^>\s*([-*+]|\d+\.)\s+", lines[j]):
                exempt = True
                break
            if not lines[j].lstrip().startswith(">"):
                break
            j -= 1
        if not exempt:
            violations.append((i + 1, "MD027: Multiple spaces after blockquote symbol"))
    return violations


def check_md028(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD028: Blank line inside blockquote. 2026-08-23: skip fenced content."""
    violations = []
    fences = _fence_states(lines)
    in_blockquote = False
    for i, line in enumerate(lines):
        if fences[i]:
            continue
        is_bq = line.strip().startswith(">")
        if is_bq:
            in_blockquote = True
        elif in_blockquote and not line.strip():
            if i + 1 < len(lines) and lines[i + 1].strip().startswith(">"):
                violations.append((i + 1, "MD028: Blank line inside blockquote"))
            in_blockquote = False
        else:
            in_blockquote = False
    return violations


def check_md033(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD033: Inline HTML."""
    violations = []
    for i, line in enumerate(lines, start=1):
        # Skip code blocks and inline code spans
        if "```" in line or line.strip().startswith("```"):
            continue
        # Remove inline code spans before checking for HTML
        cleaned = re.sub(r"`[^`]*`", "", line)
        # Skip angle-bracket URLs (like <https://...>)
        if re.search(r"<https?://[^>]+>", cleaned):
            continue
        if re.search(r"<[a-zA-Z][^>]*>", cleaned):
            violations.append((i, "MD033: Inline HTML"))
    return violations


def _md037_marker_violation(s: str, marker: str) -> bool:
    """True when any sequentially-paired emphasis span has leading/trailing inner spaces."""
    parts = s.split(marker)
    # n delimiters -> n+1 parts; complete spans are parts[1], parts[3], ...
    spans = parts[1::2]
    if len(parts) % 2 == 0:  # odd delimiter count -> last span unclosed, drop it
        spans = spans[:-1]
    for content in spans:
        if content != content.strip():
            return True
    return False


def check_md037(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD037: Spaces inside emphasis markers.

    2026-08-23 rewrite: the old regex matched the CLOSING '**' of one span
    plus the OPENING '**' of the next, flagging any line with two emphasis
    spans ('**b** c **d**'). Delimiters are now paired sequentially and
    only the inner content of each real span is checked. Pairing runs on the
    RAW line: stripping inline code spans first turned
    '**Inspect `Output:`**' into '**Inspect **' (193 false positives) — code
    spans inside a bold span are inert for '**' pairing. Fenced content is
    skipped."""
    violations = []
    fences = _fence_states(lines)
    fm_start, fm_end = _body_range(lines)
    for i in range(fm_start, fm_end):
        if fences[i]:
            continue
        raw = lines[i].rstrip("\n")
        if _md037_marker_violation(raw, "**") or _md037_marker_violation(raw, "__"):
            violations.append((i + 1, "MD037: Spaces inside emphasis markers"))
            continue
        singles = raw.replace("**", "").replace("__", "")
        if _md037_marker_violation(singles, "*") or _md037_marker_violation(singles, "_"):
            violations.append((i + 1, "MD037: Spaces inside emphasis markers"))
    return violations


def check_md041(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD041: First line in a file should be a top-level heading."""
    violations = []
    has_fm, fm_end = is_frontmatter(lines)
    start = fm_end if has_fm else 0
    
    # Skip blank lines after frontmatter
    while start < len(lines) and not lines[start].strip():
        start += 1
    
    if start < len(lines):
        first_line = lines[start].strip()
        if first_line and not first_line.startswith("# "):
            violations.append((start + 1, "MD041: First line should be a top-level heading"))
    return violations


def _strip_code_spans(line: str) -> str:
    """Remove inline code spans (text within backticks) so emphasis checks don't
    false-positive on underscores inside identifiers like `_file_hash_text`."""
    # Handle double-backtick spans first (may contain single backticks), then single.
    line = re.sub(r"``[^`]+``", "", line)
    line = re.sub(r"`[^`]+`", "", line)
    return line


def check_md049(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD049: Emphasis style should be consistent (asterisk preferred)."""
    violations = []
    fences = _fence_states(lines)
    for i, line in enumerate(lines, start=1):
        # Skip fenced code blocks and inline code. 2026-12-05: fence guard
        # upgraded from per-line to _fence_states, same defect and fix as
        # MD050 — content lines inside a fence were scanned as prose.
        if fences[i - 1] or "```" in line:
            continue
        scrubbed = _strip_code_spans(line)
        # Check for underscore emphasis (outside code spans)
        if re.search(r"(?<![A-Za-z0-9_])_[^_\n]+_(?![A-Za-z0-9_])", scrubbed):
            violations.append((i, "MD049: Use asterisk * for emphasis, not underscore _"))
    return violations


def check_md050(lines: List[str], path: Path) -> List[Tuple[int, str]]:
    """MD050: Strong style should be consistent (asterisk preferred)."""
    violations = []
    fences = _fence_states(lines)
    for i, line in enumerate(lines, start=1):
        # Skip fenced code blocks and inline code. 2026-12-05: the guard was
        # per-line only, so CONTENT lines inside a fence were scanned as
        # prose — `__main__.py` in a ```bash/```cron block matched the
        # strong regex and red-lit the release preflight
        # (scripts/argv_shield/README.md:101,152). Same false-positive class
        # the 2026-08-23 fence guards fixed for MD001 and the other checks.
        if fences[i - 1] or "```" in line:
            continue
        scrubbed = _strip_code_spans(line)
        # Check for double-underscore strong (outside code spans)
        if re.search(r"(?<![A-Za-z0-9_])__[^_\n]+__(?![A-Za-z0-9_])", scrubbed):
            violations.append((i, "MD050: Use double asterisk ** for strong, not double underscore __"))
    return violations


def lint_file(path: Path) -> List[Tuple[int, str]]:
    """Run all enabled checks on a single file."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except Exception as e:
        return [(-1, f"ERROR reading file: {e}")]

    all_violations = []
    
    # Headings
    if RULES.get("MD001"):
        all_violations.extend(check_md001(lines, path))
    if RULES.get("MD002"):
        all_violations.extend(check_md002(lines, path))
    if RULES.get("MD003"):
        all_violations.extend(check_md003(lines, path))
    if RULES.get("MD018"):
        all_violations.extend(check_md018(lines, path))
    if RULES.get("MD019"):
        all_violations.extend(check_md019(lines, path))
    if RULES.get("MD020"):
        all_violations.extend(check_md020(lines, path))
    if RULES.get("MD021"):
        all_violations.extend(check_md021(lines, path))
    if RULES.get("MD022"):
        all_violations.extend(check_md022(lines, path))
    if RULES.get("MD023"):
        all_violations.extend(check_md023(lines, path))
    if RULES.get("MD024"):
        all_violations.extend(check_md024(lines, path))
    if RULES.get("MD025"):
        all_violations.extend(check_md025(lines, path))
    if RULES.get("MD026"):
        all_violations.extend(check_md026(lines, path))
    if RULES.get("MD036"):
        all_violations.extend(check_md036(lines, path))
    
    # Lists
    if RULES.get("MD004"):
        all_violations.extend(check_md004(lines, path))
    if RULES.get("MD005"):
        all_violations.extend(check_md005(lines, path))
    if RULES.get("MD006"):
        all_violations.extend(check_md006(lines, path))
    if RULES.get("MD007"):
        all_violations.extend(check_md007(lines, path))
    if RULES.get("MD029"):
        all_violations.extend(check_md029(lines, path))
    if RULES.get("MD030"):
        all_violations.extend(check_md030(lines, path))
    if RULES.get("MD031"):
        all_violations.extend(check_md031(lines, path))
    if RULES.get("MD032"):
        all_violations.extend(check_md032(lines, path))
    
    # Code blocks
    if RULES.get("MD010"):
        all_violations.extend(check_md010(lines, path))
    if RULES.get("MD014"):
        all_violations.extend(check_md014(lines, path))
    if RULES.get("MD038"):
        all_violations.extend(check_md038(lines, path))
    if RULES.get("MD039"):
        all_violations.extend(check_md039(lines, path))
    if RULES.get("MD040"):
        all_violations.extend(check_md040(lines, path))
    if RULES.get("MD046"):
        all_violations.extend(check_md046(lines, path))
    if RULES.get("MD048"):
        all_violations.extend(check_md048(lines, path))
    
    # Links and images
    if RULES.get("MD011"):
        all_violations.extend(check_md011(lines, path))
    if RULES.get("MD051"):
        all_violations.extend(check_md051(lines, path))
    if RULES.get("MD052"):
        all_violations.extend(check_md052(lines, path))
    if RULES.get("MD053"):
        all_violations.extend(check_md053(lines, path))
    if RULES.get("MD034"):
        all_violations.extend(check_md034(lines, path))
    if RULES.get("MD042"):
        all_violations.extend(check_md042(lines, path))
    if RULES.get("MD045"):
        all_violations.extend(check_md045(lines, path))
    
    # Tables
    if RULES.get("MD035"):
        all_violations.extend(check_md035(lines, path))
    if RULES.get("MD055"):
        all_violations.extend(check_md055(lines, path))
    if RULES.get("MD056"):
        all_violations.extend(check_md056(lines, path))
    if RULES.get("MD057"):
        all_violations.extend(check_md057(lines, path))
    if RULES.get("MD058"):
        all_violations.extend(check_md058(lines, path))
    
    # Whitespace
    if RULES.get("MD009"):
        all_violations.extend(check_md009(lines, path))
    if RULES.get("MD012"):
        all_violations.extend(check_md012(lines, path))
    if RULES.get("MD013"):
        all_violations.extend(check_md013(lines, path))
    if RULES.get("MD027"):
        all_violations.extend(check_md027(lines, path))
    if RULES.get("MD028"):
        all_violations.extend(check_md028(lines, path))
    if RULES.get("MD037"):
        all_violations.extend(check_md037(lines, path))
    
    # HTML
    if RULES.get("MD033"):
        all_violations.extend(check_md033(lines, path))
    
    # Front matter
    if RULES.get("MD041"):
        all_violations.extend(check_md041(lines, path))
    
    # Emphasis style
    if RULES.get("MD049"):
        all_violations.extend(check_md049(lines, path))
    if RULES.get("MD050"):
        all_violations.extend(check_md050(lines, path))
    
    # Sort by line number
    all_violations.sort(key=lambda x: x[0])
    return all_violations


def main() -> int:
    root = Path.cwd()
    if len(sys.argv) > 1:
        root = Path(sys.argv[1])

    files = find_markdown_files(root)
    total_violations = 0
    files_with_issues = 0
    violation_counts = {}

    for path in files:
        violations = lint_file(path)
        if violations:
            files_with_issues += 1
            total_violations += len(violations)
            print(f"\n{path}")
            for line_no, msg in violations:
                if line_no > 0:
                    print(f"  Line {line_no}: {msg}")
                    rule = msg.split(":")[0]
                    violation_counts[rule] = violation_counts.get(rule, 0) + 1
                else:
                    print(f"  {msg}")

    print(f"\n{'='*60}")
    print(f"Scanned {len(files)} files, {files_with_issues} with issues, {total_violations} violations total.")
    
    if violation_counts:
        print("\nViolation breakdown:")
        for rule, count in sorted(violation_counts.items()):
            print(f"  {rule}: {count}")

    if total_violations > 0:
        print("\n❌ FAIL — fix violations before committing.")
        return EXIT_VIOLATIONS
    else:
        print("\n✅ PASS — all Markdown files clean.")
        return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())

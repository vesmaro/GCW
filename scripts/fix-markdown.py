#!/usr/bin/env python3
"""
Markdown auto-fixer for GCW project.
Automatically fixes common markdownlint violations.

Usage:
    python3 scripts/fix-markdown.py [--dry-run] [--rule MDXXX] [path ...]

Examples:
    python3 scripts/fix-markdown.py                    # Fix all files
    python3 scripts/fix-markdown.py --dry-run          # Preview changes
    python3 scripts/fix-markdown.py --rule MD040       # Fix only MD040
    python3 scripts/fix-markdown.py docs/en/*.md       # Fix specific files
"""

import sys
import re
import argparse
import subprocess
from pathlib import Path
from typing import List, Set, Tuple, Optional


def _untracked_noise(root: Path) -> Set[Path] | None:
    """Paths (files or dirs) git reports as untracked under `root`.

    Mirror of the lint gate's `_untracked_noise` (scripts/lint-markdown.py,
    preflight-triage wave 2026-12-01) — the fixpoint contract requires the
    FIXER and the CHECKER to walk the same file set: a desk carries untracked
    scratch markdown (drafts/, sibling worktrees under wt/) that is not part
    of any release, while tracked canon drafts under drafts/ stay in scope.
    None means "cannot know" — callers fall back to a FULL scan; uncertainty
    never silently narrows the walk.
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
    """Find all .md files under root (untracked desk noise excluded)."""
    exclude = {".git", "node_modules", "__pycache__", ".history", "artifacts", ".pytest_cache", ".cr"}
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
    """Check if file starts with YAML frontmatter."""
    if not lines or not lines[0].strip() == "---":
        return False, 0
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return True, i + 1
    return False, 0


def _in_fenced_block(lines: List[str], idx: int) -> bool:
    """Return True if the line at ``idx`` is INSIDE a fenced code block.

    Marker-length-aware state machine ported from the CHECKER's
    ``_fence_states`` (scripts/lint-markdown.py) — issue #60: the checker is
    the authority under the fixpoint contract ("a fixer rule may only change
    what the checker flags"), so the fixer's fence guard must classify lines
    exactly like the checker does:

    - an opening fence is a stripped line starting with `````` ```` (4+
      backticks) or ```` ``` ```` while no fence is open;
    - only a line starting with the SAME marker length closes it (a longer
      fence closes a shorter one per CommonMark; an inner ``` of a
      ````markdown demo block is CONTENT, not a toggle);
    - fence delimiter lines themselves are not "inside" the block they open
      (same as the checker's False on delimiters); a closing delimiter still
      reports True, matching the old parity counter's treatment.

    Scanning starts at index 0 of the given slice: through ``fix_file`` every
    fixer receives the markdown BODY (frontmatter already split off), so
    index 0 of the slice == the checker's ``_body_range`` start on the full
    file.

    The previous parity counter (odd number of ```-prefixed lines above
    ``idx``) treated every ```-prefixed line as a toggle, so content after an
    inner ``` of a ````markdown demo block looked OUTSIDE a fence — MD012
    collapsed consecutive blank lines there that the checker correctly left
    alone (issue #60 constructible bug). Before that, the guard only skipped
    the fence LINE itself and mangled code-block bodies (vesma bug-pattern
    ``37b5fbe3``).
    """
    in_block = False
    marker = ""
    for i in range(idx):
        stripped = lines[i].strip()
        if not in_block:
            if stripped.startswith("````"):
                in_block, marker = True, "````"
            elif stripped.startswith("```"):
                in_block, marker = True, "```"
        elif stripped.startswith(marker):
            in_block, marker = False, ""
    return in_block


def _eof_blank_run_in_fence(lines: List[str], fence_scan_offset: int = 0) -> bool:
    """True when the file-ending blank RUN lies inside a fenced code block.

    Issue #67: both EOF trailing-blank pops (``fix_md012``'s and ``fix_file``'s
    final one) used to strip blanks with no fence awareness, so a run of
    blanks at EOF inside an UNCLOSED fence — checker-silent, because
    ``check_md012`` skips fenced content — was still popped by the fixer. That
    is a fixer change without a checker flag: a fixpoint-contract violation
    constructible as ``"```\\ncode\\n\\n\\n"`` (0 occurrences in the tree; the
    fence state is evaluated with the marker-aware ``_in_fenced_block``
    machine on the slice ``lines[fence_scan_offset:]`` — through ``fix_file``
    that is the markdown BODY, frontmatter already split off, matching where
    the checker starts scanning. Blank lines never open or close a fence, so
    every blank of the run shares the state of its first line.)
    """
    run_start = len(lines)
    while run_start > 0 and not lines[run_start - 1].strip():
        run_start -= 1
    if run_start == len(lines):
        return False  # file does not end in blanks
    scan = lines[fence_scan_offset:]
    return _in_fenced_block(scan, run_start - fence_scan_offset)


def _mergeable_scalar_key(line: str) -> bool:
    """True iff ``line`` is a column-0 ``key: value`` scalar entry that a
    wrapped prose continuation may be merged into.

    Excludes:
    - non-key lines (opening/closing ``---``, prose, comments);
    - keys with empty values (``agents:`` — block content follows, never
      merge a col-0 line into it);
    - block-scalar indicators (``description: >`` / ``|``, with optional
      ``+``/``-`` chomping and digit indicators) — their body lines are
      literal content YAML itself preserves (issue #52 defect class:
      never merge block-scalar bodies).
    """
    if not re.match(r"^[A-Za-z0-9_-]+:", line):
        return False
    value = line.split(":", 1)[1].strip()
    if not value:
        return False
    if re.fullmatch(r"[|>][+-]?\d*", value):
        return False
    return True


def fix_yaml_frontmatter(lines: List[str]) -> List[str]:
    """Merge wrapped YAML scalar values back into a single line — RESTRICTED.

    Repairs exactly ONE damage shape: a prose continuation line at column 0
    immediately after a ``key: value`` line (the MD013 line-wrap artifact —
    MD013 wrapped long ``description:`` values mid-sentence without a YAML
    continuation indent, breaking the frontmatter parser). See the MD013
    disable history (vesma bug-pattern ``fca53d40``) and the 2026-08-23
    lint-debt cleanup.

    NEVER merges (issue #52 defects 1-2 — the old column-0-only
    ``starts_new_entry`` collapsed all of these into one invalid line,
    proposing 3 215 corrupting changes on a lint-green repo):

    - Indented list items (``  - name``, bare ``-``) — valid YAML
      block-list entries.
    - Nested keys at any indentation (``  key: value``) — valid YAML
      mappings.
    - Comment lines (``# ...``) — kept verbatim, line by line.
    - Block-scalar bodies (``key: |`` / ``key: >``) — literal content.

    Contract (issue #52 defect 3): a lint-green repo must be a fixpoint —
    running the fixer on it must produce ZERO changes. This fixer may only
    touch a line when it matches the narrow wrapped-scalar shape below.
    """
    has_fm, fm_end = is_frontmatter(lines)
    if not has_fm or fm_end <= 2:
        return lines

    # Structural YAML lines (at ANY indentation) must never be merged into a
    # previous line: list items ("- x" / bare "-") and "key: value" mappings.
    _list_item = re.compile(r"^\s*-\s")
    _bare_list_item = re.compile(r"^\s*-\s*$")
    _key_line = re.compile(r"^\s*[A-Za-z0-9_-]+\s*:")

    result = list(lines)
    i = 1
    while i < fm_end - 1:
        line = result[i]
        stripped = line.rstrip("\n")

        # Blank lines: pass through (MD013 wrap damage never contains them;
        # merging across a blank would be guesswork).
        if not stripped.strip():
            i += 1
            continue

        # Comments: keep verbatim, line by line (issue #52 defect 2 — the
        # old fixer glued 10-line frontmatter comment blocks into one line).
        if stripped.lstrip().startswith("#"):
            i += 1
            continue

        # Structural YAML at any indentation: never a continuation.
        if _list_item.match(stripped) or _bare_list_item.match(stripped):
            i += 1
            continue
        if _key_line.match(stripped):
            i += 1
            continue

        # Plain prose line. It is a wrapped continuation ONLY if the previous
        # line is a column-0 `key: value` scalar (the MD013-wrap shape) —
        # otherwise (prose after `---`, after a block scalar, after a blank)
        # leave it untouched.
        prev = result[i - 1].rstrip("\n")
        if _mergeable_scalar_key(prev):
            joined = prev.rstrip() + " " + stripped.lstrip()
            result[i - 1] = joined + "\n"
            del result[i]
            fm_end -= 1
            # Don't advance i — keep merging if more continuations follow.
            continue
        # Not a continuation of a scalar entry: standalone content. Leave
        # as is — a missed repair is safe, a wrong merge is corruption.
        i += 1

    return result


def fix_md009(lines: List[str]) -> List[str]:
    """MD009: Remove trailing whitespace (except in blockquotes)."""
    result = []
    for line in lines:
        stripped = line.rstrip("\n")
        if stripped.startswith(">") and stripped.rstrip() != stripped:
            # Preserve trailing spaces in blockquotes (used for <br>)
            result.append(line)
        else:
            result.append(line.rstrip() + "\n" if line.endswith("\n") else line.rstrip())
    return result


def fix_md012(lines: List[str]) -> List[str]:
    """MD012: Remove multiple consecutive blank lines — outside code blocks only.

    2026-08-23: fenced code blocks may legitimately contain consecutive blank
    lines (yaml/text examples); the old version collapsed them too.
    Issue #52 (defect 4): this fixer used to append a missing final newline
    ("ensure file ends with a single newline"). A missing EOL newline is NOT
    MD012 — the checker flags consecutive blank lines only — so the fixer
    proposed 4 phantom changes on a lint-green repo (integrations READMEs
    without a trailing newline). Removed: a fixer rule may only propose a
    change when the corresponding checker flags the same line. Trailing
    blank-line removal stays: the checker does flag runs of blanks at EOF.
    """
    result = []
    pending_blank = None
    for i, line in enumerate(lines):
        if not line.strip() and not _in_fenced_block(lines, i) and not line.strip().startswith("```"):
            if pending_blank is None:
                pending_blank = line
            # 2nd+ consecutive blank OUTSIDE a fence is dropped
            continue
        if pending_blank is not None:
            result.append(pending_blank)
            pending_blank = None
        result.append(line)
    if pending_blank is not None:
        result.append(pending_blank)
    # Remove trailing blank RUNS at end — but only while 2+ blanks remain AND
    # the run is outside any fenced block (issue #67: an unclosed-fence EOF
    # run is checker-silent, so popping it was a fixer change without a
    # checker flag). A single trailing blank line is NOT an MD012 finding (the
    # checker flags runs of 2+ only — verified: "a\\n\\n" passes check_md012),
    # so popping it was a phantom change on a checker-clean file. Same
    # semantics as fix_file's final pop below (issue #60: align the two).
    if not _eof_blank_run_in_fence(lines):
        while len(result) > 1 and not result[-1].strip() and not result[-2].strip():
            result.pop()
    return result


def fix_md013(lines: List[str]) -> List[str]:
    """MD013: DISABLED — line wrapping fragments list items and corrupts prose.

    This fixer inserted hard newlines to wrap long lines at 120 characters.
    Word-boundary wrapping cannot understand list-item structure: a long
    ``1. Classify the command ...`` item gets split mid-content, and the
    continuation line (indented prose) is no longer recognised as the same
    item by MD032/MD029 downstream — the item is then split into separate
    paragraphs and renumbered to ``1.`` repeatedly. GCW also has legitimately
    long lines (URLs, descriptions, table rows, agent bodies). Line wrapping
    is a formatter's job (e.g. ``prettier``), not a linter's regex job.
    Kept as a documented no-op; removed from the default FIXERS map. See
    vesma bug-pattern ``fca53d40``.
    """
    return lines


def fix_md022(lines: List[str]) -> List[str]:
    """MD022: Add blank lines around headings.

    2026-08-23: skip fenced code blocks — the old version inserted blank
    lines around bash '#' comments and example headings inside code fences,
    corrupting examples. Frontmatter is excluded upstream by fix_file()."""
    result = []
    for i, line in enumerate(lines):
        if re.match(r"^#{1,6}\s+", line) and not _in_fenced_block(lines, i):
            # Ensure blank line before
            if result and result[-1].strip():
                result.append("\n")
            result.append(line)
            # Ensure blank line after
            if i + 1 < len(lines) and lines[i + 1].strip():
                result.append("\n")
        else:
            result.append(line)
    return result


def fix_md031(lines: List[str]) -> List[str]:
    """MD031: Add blank lines AROUND fenced code blocks — never inside.

    The old implementation only checked whether the current line was a fence
    marker and unconditionally inserted a blank line after it, which put a
    blank line INSIDE the block (right after the opening fence and right
    before the closing fence). We now track open/close state: a blank line
    is inserted only BEFORE an opening fence and AFTER a closing fence,
    when the neighbouring line is non-blank content. Lines inside the block
    are passed through untouched. See vesma bug-pattern ``37b5fbe3``.
    """
    result = []
    in_block = False
    just_closed = False
    for line in lines:
        is_fence = line.strip().startswith("```")
        if is_fence:
            if not in_block:
                # Opening fence — ensure a blank line before it.
                if result and result[-1].strip():
                    result.append("\n")
                in_block = True
            else:
                # Closing fence.
                in_block = False
                just_closed = True
            result.append(line)
            continue
        # Non-fence line.
        if not in_block:
            if just_closed and line.strip():
                # Content immediately after a closed fence needs a separator.
                result.append("\n")
            just_closed = False
        result.append(line)
    return result


def fix_md032(lines: List[str]) -> List[str]:
    """MD032: Add blank lines around list blocks — boundary insertion only.

    2026-08-23: re-enabled with a fence-aware boundary-only implementation.
    Inserts a single blank line before the FIRST item of a list block and
    after the LAST item (when followed by non-blank content). Never touches
    spacing BETWEEN items (tight/loose list semantics preserved). Replaces
    the no-op disabled in vesma fca53d40 — that failure mode required MD013
    line-wrapping to fragment items first (MD013 fixer is itself a no-op
    now), and this version inserts at block boundaries only."""
    result = []
    in_list = False
    for i, line in enumerate(lines):
        if line.strip().startswith("```") or _in_fenced_block(lines, i):
            if in_list:
                in_list = False
                if result and result[-1].strip():
                    result.append("\n")
            result.append(line)
            continue
        is_list = bool(re.match(r"^(\s*)([-*+]|\d+\.)\s+", line))
        is_continuation = in_list and bool(re.match(r"^\s+\S", line))
        if is_list and not in_list:
            if result and result[-1].strip():
                result.append("\n")
            in_list = True
        elif not is_list and in_list and not is_continuation:
            if line.strip():
                result.append("\n")
            in_list = False
        result.append(line)
    return result


def fix_md033(lines: List[str]) -> List[str]:
    """MD033: DISABLED — inline HTML is legitimate in this project.

    This fixer used to strip every ``<tag>`` / ``</tag>`` from body lines,
    turning semantic markup like ``<a2a:target>X</a2a:target>`` into bare
    ``X`` and dropping ``<details>``/``<sup>``/``<br>`` entirely. GCW uses
    inline HTML intentionally, so the rule is wrong for this codebase.

    The function is kept as a documented no-op so an explicit
    ``--rule MD033`` invocation does not crash; it is removed from the
    default FIXERS map below. See vesma bug-pattern ``37b5fbe3``.
    """
    return lines


def fix_md038(lines: List[str]) -> List[str]:
    """MD038: DISABLED — regex mis-pairs backticks across separate code spans.

    On a line with several inline code spans (e.g. ``17 `*.instructions.md`
    files ... (`applyTo: '**'`)``) the ``\\s+`` variants of the regex treat
    two backticks that belong to DIFFERENT spans as an open/close pair and
    collapse the prose between them, dropping backticks and merging words.
    The ``[^`]+`` negation does not help because the gap between two spans
    contains no backticks. A safe fix requires a backtick-parity tokenizer,
    not a line regex; until then this fixer is a documented no-op and is
    removed from the default FIXERS map. See vesma bug-pattern ``37b5fbe3``.
    """
    return lines


def fix_md040(lines: List[str]) -> List[str]:
    """MD040: Add language specifier to bare code blocks — marker-length aware
    (issue #52 defect 4).

    The old toggle treated any ```-prefixed line as a simple flip (not
    marker-length aware), so the inner ```mermaid fence of a ````markdown
    demo block was read as an OPENING fence and got a bogus language tag
    (``` → ```text) inside the example. Mirrors the checker's v0.21.0
    rewrite (marker-length state machine) and skips frontmatter (the caller
    already splits it off, but keep the function safe standalone).
    """
    result = []
    in_code_block = False
    marker_len = 0
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not in_code_block:
            m = re.match(r"^(`{3,})", stripped)
            if m:
                marker_len = len(m.group(1))
                info = stripped[marker_len:].strip()
                if not info:
                    # Try to detect language from content. Preserve the
                    # opener's leading indentation (an indented fence inside
                    # a list item must stay indented — review finding 1 on
                    # issue #52: dropping it produced an asymmetric
                    # opener/closer pair and changed document structure).
                    lang = detect_language(lines, i)
                    indent = line[: len(line) - len(line.lstrip())]
                    result.append(f"{indent}{'`' * marker_len}{lang}\n")
                else:
                    result.append(line)
                in_code_block = True
            else:
                result.append(line)
        else:
            if re.fullmatch(r"`{%d,}" % marker_len, stripped):
                in_code_block = False
                marker_len = 0
            result.append(line)
    return result


def detect_language(lines: List[str], start_idx: int) -> str:
    """Detect language for code block based on content."""
    # Look at next few lines
    for j in range(start_idx + 1, min(start_idx + 5, len(lines))):
        content = lines[j].strip()
        if content.startswith("$") or content.startswith("# ") or content.startswith("make "):
            return "bash"
        if content.startswith("---") or content.startswith("name:"):
            return "yaml"
        if content.startswith("{") or content.startswith("["):
            return "json"
        if content.startswith("import ") or content.startswith("def ") or content.startswith("class "):
            return "python"
        if content.startswith("const ") or content.startswith("function ") or content.startswith("// "):
            return "javascript"
        if content.startswith("<"):
            return "html"
    return "text"


def fix_md049(lines: List[str]) -> List[str]:
    """MD049: DISABLED — regex emphasis-style rewrite corrupts snake_case.

    The ``_text_`` → ``*text*`` regex matches single underscores in
    identifiers and prose (``_a2a``, ``_send_``, dunders, ``send_a2a``),
    mangling them. A safe emphasis-style normaliser would need a real
    CommonMark emphasis parser, not a line regex. Kept as a documented
    no-op; removed from the default FIXERS map. See vesma bug-pattern
    ``37b5fbe3``.
    """
    return lines


def fix_md050(lines: List[str]) -> List[str]:
    """MD050: DISABLED — regex strong-style rewrite corrupts identifiers.

    The ``__text__`` → ``**text**`` regex matches MCP tool identifiers
    such as ``mcp__gcw-orchestrator__send_a2a`` and produces
    ``mcp**gcw-orchestrator**send…``. A safe strong-style normaliser
    would need a real CommonMark parser, not a line regex. Kept as a
    documented no-op; removed from the default FIXERS map. See vesma
    bug-pattern ``37b5fbe3``.
    """
    return lines


def fix_md003(lines: List[str]) -> List[str]:
    """MD003: DISABLED — setext misinterpretation of YAML delimiter.

    Reads the YAML document delimiter ``---`` immediately after a code-fence
    opener (e.g. `` ```yaml ``) as a setext heading underline, because the
    fence-opener line itself is NOT reported as "inside" the fenced block by
    ``_in_fenced_block`` — only lines after the opener are. So `` ```yaml ``
    is treated as heading text and ``---`` as its underline, and the fence
    opener is rewritten to `` ## ```yaml ``, breaking every skill/doc that
    shows a YAML example inside a code block.

    Isolation test: ``scripts/fix-markdown.py --rule MD003`` on
    ``path-scoped-rules/SKILL.md`` reproduces the damage (`` ```yaml `` →
    `` ## ```yaml ``). Kept as a documented no-op; removed from the FIXERS
    map. See commit history ``fix/bug-2c-markdown-fixer`` (``2f1982c``) which
    first isolated this. A safe setext→atx conversion requires a real
    CommonMark parser that tracks fence-opener vs fence-interior spans, not a
    per-line regex.
    """
    return lines


def fix_md029(lines: List[str]) -> List[str]:
    """MD029: DISABLED — renumbering ordered lists is destructive after fragmentation.

    This fixer renumbered every ordered-list item sequentially (``expected``
    counter, reset on non-list lines). Once MD013+MD032 fragment a multi-item
    list into separate single-item lists, the renumber sees each fragment
    as a new list and resets the counter to ``1.``, producing
    ``1. ... 1. ... 1. ... 1.`` instead of ``1. 2. 3. 4.``. Even without
    fragmentation, GCW uses explicit numbering in instructions (numbered
    steps, fixed references) where silent renumbering would mislead the
    reader. A safe renumber requires tracking list-item membership across
    wrapped continuation lines (an AST), not a per-line regex. Kept as a
    documented no-op; removed from the default FIXERS map. See vesma
    bug-pattern ``fca53d40``.
    """
    return lines


def fix_md030(lines: List[str]) -> List[str]:
    """MD030: Normalise spaces after list markers to exactly 1 — fenced-block
    aware, marker-with-content only (issue #52 defect 4).

    Three old defects made the fixer stricter than the checker on a
    lint-green repo (36 phantom proposals):

    - No fenced-block guard: the fixer re-spaced YAML example items inside
      ```text blocks (the checker skips fenced content).
    - ``re.sub(r"^(\\s*)([-*+])\\s+", ...)`` also matched the newline in a
      bare list-marker line (``        -\\n`` — an empty YAML sequence item
      inside a fenced example), inserting a space before the newline and
      thereby CREATING a real MD030 violation where the checker had none
      (checker counts space+newline as 2 spaces after the marker).
    - Issue #60: ``[ \\t]+`` re-spaced a TAB-separated marker (``-\\tx`` →
      ``- x``), but the checker counts separator CHARACTERS (a tab is 1) —
      ``-\\tx`` is 1 separator char and passes check_md030, so re-spacing
      it was a phantom change. Now the separator must be 2+ characters
      (``[ \\t]{2,}``) to match, mirroring the checker's ``spaces != 1``
      count exactly.
    """
    result = []
    for idx, line in enumerate(lines):
        if _in_fenced_block(lines, idx):
            result.append(line)
            continue
        # Fix unordered list markers — only when 2+ separator characters
        # follow the marker AND content follows the separator.
        cleaned = re.sub(r"^(\s*)([-*+])[ \t]{2,}(\S)", r"\1\2 \3", line)
        # Fix ordered list markers — same contract as above.
        cleaned = re.sub(r"^(\s*)(\d+\.)[ \t]{2,}(\S)", r"\1\2 \3", cleaned)
        result.append(cleaned)
    return result


def fix_md034(lines: List[str]) -> List[str]:
    """MD034: Wrap bare URLs in angle brackets.

    Skips lines inside fenced code blocks (the old fence-LINE-only check let
    URLs inside a ```bash block be wrapped, e.g. ``git clone https://...``
    became ``git clone <https://...>``) and any line containing inline code.
    """
    result = []
    for idx, line in enumerate(lines):
        # Skip lines INSIDE fenced code blocks and lines with inline code.
        if _in_fenced_block(lines, idx) or "`" in line:
            result.append(line)
            continue
        # Wrap bare URLs in angle brackets.
        # 2026-08-23: trailing punctuation (`,`, `;`) excluded from the match,
        # and the old (?!\))/(?!\>) lookaheads removed — they forced the
        # engine to backtrack INTO the URL when it was followed by ')' or '>',
        # splitting 'a2a-orchestrator' into 'a2a-orchestrato' + 'r' (caught by
        # the token-level content audit in feat/lint-docs).
        cleaned = re.sub(r"(?<!<)(?<!\()(https?://[^\s\)\]<>,;]+)", r"<\1>", line)
        result.append(cleaned)
    return result


def fix_md055(lines: List[str]) -> List[str]:
    """MD055: DISABLED — re-piping destroys table structure.

    The previous implementation ran ``re.sub(r"\\s*\\|\\s*", " | ", line)``
    on any line containing ``|``, which collapsed multi-row tables to one
    line and corrupted pipe characters inside code and prose. Table pipe
    spacing cannot be normalised safely with a per-line regex because it
    requires understanding the column grid across the whole table. Kept as
    a documented no-op; removed from the default FIXERS map. See vesma
    bug-pattern ``37b5fbe3``.
    """
    return lines


def fix_md058(lines: List[str]) -> List[str]:
    """MD058: Add blank lines AROUND tables — never collapse or re-pipe.

    A table row is a non-blank line whose stripped form starts with ``|``
    (the GFM leading-pipe convention used throughout this project). We
    only insert a single blank line before the first row and after the
    last row of a contiguous block. We NEVER modify lines inside the
    block, NEVER re-pipe, NEVER merge rows. 2026-08-23: skip fenced code
    blocks — '|' lines inside code examples must not gain blank lines.
    This avoids two regressions of the old implementation: (1) any prose
    line containing ``|`` was misclassified as a table; (2) the loose
    ``"|" in line`` test together with MD055 re-piping collapsed multi-row
    tables onto one line, which INCREASED the MD058 count from 240 to 851.
    See vesma bug-pattern ``37b5fbe3``.
    """
    result = []
    in_table = False
    for idx, line in enumerate(lines):
        in_fence = line.strip().startswith("```") or _in_fenced_block(lines, idx)
        is_table_row = line.strip().startswith("|") and not in_fence
        if is_table_row:
            if not in_table:
                # Table block starts here — ensure a blank line before it.
                if result and result[-1].strip():
                    result.append("\n")
                in_table = True
            result.append(line)
        else:
            if in_table:
                # Table block just ended. If the current line is content
                # (non-blank), insert a separating blank line; if it is
                # already blank, the separation exists, so just emit it.
                if line.strip():
                    result.append("\n")
                in_table = False
            result.append(line)
    return result


def fix_md007(lines: List[str]) -> List[str]:
    """MD007: Fix unordered list indentation to be multiple of 2.

    Skips lines inside fenced code blocks so indented ``-`` examples in code
    samples are not re-indented.
    """
    result = []
    for idx, line in enumerate(lines):
        if _in_fenced_block(lines, idx):
            result.append(line)
            continue
        m = re.match(r"^(\s+)([-*+])\s+", line)
        if m:
            indent = len(m.group(1))
            if indent % 2 != 0:
                # Round to nearest even
                new_indent = (indent // 2) * 2
                line = " " * new_indent + line.lstrip()
        result.append(line)
    return result


def fix_md024(lines: List[str]) -> List[str]:
    """MD024: Deduplicate headings by appending unique suffixes."""
    # This is complex to auto-fix; skip for now
    return lines


def fix_md026(lines: List[str]) -> List[str]:
    r"""MD026: DISABLED — trailing-punctuation stripping is destructive.

    The previous regex ``^(#{1,6}\s+)(.+)$`` matches any line starting with
    ``#`` followed by whitespace, with no fenced-code-block guard. Bash and
    shell comments inside code fences (``# comment:``) are treated as
    markdown headings and have their trailing colon stripped, corrupting
    example code. Even outside code blocks, stripping a trailing colon from
    a real heading is an editorial decision (``## Commands:`` is a valid
    section title), not a safe mechanical fix. Kept as a documented no-op;
    removed from the default FIXERS map. See vesma bug-pattern fca53d40.
    """
    return lines


def fix_md036(lines: List[str]) -> List[str]:
    """MD036: DISABLED — emphasis-to-heading conversion is destructive.

    The previous logic converted any ``**emphasis-only**`` line flanked by
    blank lines into an ``## H2 heading``. This mangles GCW's documentation
    convention of ``**❌ Wrong:**`` / ``**✅ Right:**`` callout labels (and
    ``**Decision:**`` / ``**Why:**`` style labels) into bogus H2 headings,
    which then pollute the table of contents, break the heading hierarchy,
    and get reprocessed by MD022 (blank lines around headings) and MD024
    (heading dedup). Converting emphasis to headings is an editorial
    decision, not a safe auto-fix. Kept as a documented no-op; removed
    from the default FIXERS map. See vesma bug-pattern fca53d40.
    """
    return lines


def fix_md037(lines: List[str]) -> List[str]:
    """MD037: DISABLED — emphasis-space normalisation needs a CommonMark parser.

    A line regex cannot reliably tell an OPENING ``**`` from a CLOSING one.
    A surgical "leading-space-only" attempt still failed the real-file test:
    ``**Version:** `v0.18.0``` had the space after the CLOSING ``**`` eaten
    (because ``:`` is not a word character, the lookbehind treated the
    closing marker as opening), producing ``**Version:**`v0.18.0```. Safe
    emphasis handling requires tracking open/close state across the line,
    i.e. a real parser. Kept as a documented no-op; removed from the default
    FIXERS map. See vesma bug-pattern ``37b5fbe3``.
    """
    return lines


def fix_md039(lines: List[str]) -> List[str]:
    r"""MD039: DISABLED — bracket-space stripping mangles inline code spans.

    The previous regex ``\[\s+([^\]]+?)\s+\]`` was meant to trim spaces
    inside markdown link text ``[ text ]``→``[text]``, but it matches ANY
    bracketed expression, including bash test syntax inside inline code
    spans: ``\`[ -n \"$VAR\" ]\```→``\`[-n \"$VAR\"]\```, which breaks the
    bash syntax (``[-n`` is not a valid test operator). The
    ``_in_fenced_block`` guard only skips fenced blocks, not inline code
    (single-backtick) spans, and distinguishing a markdown link ``[text]``
    from a bash bracket ``[ test ]`` inside inline code requires a
    CommonMark parser with link-span awareness, not a line regex. Kept as
    a documented no-op; removed from the default FIXERS map. See vesma
    bug-pattern fca53d40.
    """
    return lines


def fix_md041(lines: List[str]) -> List[str]:
    """MD041: DISABLED — auto-inserting a top-level heading is destructive.

    The previous logic inserted ``# Overview`` whenever the first
    non-frontmatter line was not already an H1. For banner-led documents
    (e.g. README, which opens with ``![banner](...)`` then ``# GCW``) this
    prepended a bogus ``# Overview`` above the banner. Choosing a heading
    title and placement is an editorial decision, not a safe auto-fix.
    Kept as a documented no-op; removed from the default FIXERS map. See
    vesma bug-pattern ``37b5fbe3``.
    """
    return lines


# Map of rule IDs to fix functions
# Order matters: MD012 (remove blank lines) must run LAST
# after all other fixers that may add blank lines (MD022, MD031, MD032, MD058)
#
# DISABLED fixers (kept as documented no-ops, NOT in the default map).
# Two groups: (A) wrong for this project, (B) unsafe as line-regex transforms
# proven by the real-file test (vesma bug-pattern 37b5fbe3).
#
#   MD003 — setext misinterpretation: reads YAML delimiter '---' immediately
#           after a ```yaml fence opener as a setext heading underline (the
#           opener line is not flagged "inside" the fence), converting
#           '```yaml' to '## ```yaml'. Breaks all skills with YAML examples
#           in code blocks. See vesma bug-pattern; isolated in
#           fix/bug-2c-markdown-fixer (2f1982c).
#
#   MD033 — strips legitimate inline HTML (<a2a:target>, <details>, <sup>).
#   MD041 — auto-inserts a bogus "# Overview" above banners/images.
#   MD049 — `_text_`→`*text*` regex corrupts snake_case identifiers.
#   MD050 — `__text__`→`**text**` regex corrupts MCP tool ids
#           (mcp__gcw-orchestrator__send_a2a).
#   MD055 — re-pipes every line with `|`, collapsing multi-row tables.
#   MD037 — cannot tell opening from closing `**` with a regex; ate the
#           space after `**Version:**` in the real-file test.
#   MD038 — regex mis-pairs backticks across separate code spans, dropping
#           backticks and merging prose between spans.
# Re-enabling MD037/MD038/MD049/MD050 requires a real CommonMark parser,
# not a line regex. See vesma bug-pattern 37b5fbe3.
#
#   MD013 — line wrapping fragments long list items mid-content, and the
#           continuation line is no longer part of the same item; GCW also
#           has legitimately long lines (URLs, descriptions, agent bodies).
#           (Checker-side scope-out too — see lint-markdown.py RULES.)
#   MD032 — RE-ENABLED 2026-08-23 with a fence-aware boundary-only
#           implementation (blank line before first item / after last item,
#           never between items). The fca53d40 failure mode required MD013
#           wrapping to fragment items first; MD013 is a no-op now.
#   MD029 — renumbering ordered lists resets each fragment to ``1.`` after
#           MD013/MD032 split the list; GCW also uses explicit numbering.
#   MD026 — strips trailing punctuation from ``#``-comment lines inside code
#           blocks (no fenced-block guard); also a real heading's trailing
#           colon is an editorial choice, not a defect.
#   MD036 — converts ``**❌ Wrong:**`` / ``**✅ Right:**`` callout labels into
#           bogus H2 headings, polluting the TOC and heading hierarchy.
#   MD039 — strips spaces from bash test syntax ``[ -n "$VAR" ]`` inside
#           inline code spans (the fenced-block guard does not cover inline
#           code); breaking bash syntax in code spans.
# Re-enabling MD013/MD032/MD029 requires a real CommonMark parser that
# tracks list-item spans, not a line regex. Re-enabling MD026/MD036/MD039
# requires a CommonMark parser that fences code blocks and resolves link
# spans. See vesma bug-pattern fca53d40.
FIXERS = {
    "YAML-FM": fix_yaml_frontmatter,  # Must be FIRST — repair broken frontmatter
    # MD003 DISABLED — setext misinterpretation: reads '---' after a fence
    # opener as setext underline, converting '```yaml' to '## ```yaml'.
    # MD007 DISABLED 2026-08-23 — the checker now accepts parent-aligned
    # 3-space sub-bullets under ordered items; reindenting them to 2 spaces
    # would be a style regression, and there are no real MD007 findings left.
    "MD009": fix_md009,
    # MD013 DISABLED — line wrapping fragments list items (fca53d40).
    "MD022": fix_md022,
    # MD026 DISABLED — strips punctuation from code-block comments (fca53d40).
    # MD029 DISABLED — renumbering resets fragmented lists (fca53d40).
    "MD030": fix_md030,
    "MD031": fix_md031,
    "MD032": fix_md032,  # Re-enabled 2026-08-23: fence-aware boundary-only insertion
    # MD033 DISABLED — see comment above.
    "MD034": fix_md034,
    # MD036 DISABLED — converts callout labels to bogus H2 headings (fca53d40).
    # MD037 DISABLED — see comment above.
    # MD038 DISABLED — see comment above.
    # MD039 DISABLED — strips spaces from bash test syntax in inline code (fca53d40).
    "MD040": fix_md040,
    # MD041 DISABLED — see comment above.
    # MD049 DISABLED — see comment above.
    # MD050 DISABLED — see comment above.
    # MD055 DISABLED — see comment above.
    "MD058": fix_md058,
    "MD012": fix_md012,  # Must be last!
}


def fix_file(path: Path, rules: Optional[List[str]] = None, dry_run: bool = False) -> int:
    """Fix a single file. Returns number of fixes applied."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except Exception as e:
        print(f"ERROR reading {path}: {e}", file=sys.stderr)
        return 0

    original = lines.copy()
    active_rules = rules if rules else list(FIXERS.keys())

    # CRITICAL: YAML frontmatter is parsed as YAML, not markdown. Split it
    # off so no markdown fixer (MD013 line-wrap, MD009 trailing-space, MD033
    # HTML removal, ...) ever mutates frontmatter lines. Otherwise long
    # `description:` values get wrapped mid-sentence, producing continuation
    # lines that start at column 0 with no YAML key — this breaks the VS
    # Code Copilot Chat frontmatter parser (verify gate: "multi-line
    # 'description' without YAML continuation marker ('>' or '|')"). Only
    # YAML-FM may touch frontmatter: it repairs previously-broken wrapped
    # values back into a single line.
    has_fm, fm_end = is_frontmatter(lines)
    if has_fm:
        frontmatter = lines[:fm_end]
        body = lines[fm_end:]
    else:
        frontmatter = []
        body = lines

    # YAML-FM repairs the frontmatter slice itself (operates only on FM lines).
    if "YAML-FM" in active_rules:
        frontmatter = fix_yaml_frontmatter(frontmatter)

    # Every other rule runs on the markdown body only.
    for rule in active_rules:
        if rule == "YAML-FM":
            continue
        if rule in FIXERS:
            body = FIXERS[rule](body)

    # Remove trailing newline issues in the body (MD009 cleanup) — body only.
    body = fix_md009(body)

    lines = frontmatter + body
    fixes = 0

    # Remove multiple consecutive blank lines at end — fence-aware (issue
    # #67): compute the run on the reconstructed full file, but evaluate fence
    # state on the BODY slice only (frontmatter may contain ```-prefixed
    # prose that would corrupt a full-file fence scan — the checker starts at
    # the body too). A run inside an unclosed fence is checker-silent; popping
    # it was a fixer change without a checker flag.
    if not _eof_blank_run_in_fence(lines, fence_scan_offset=len(frontmatter)):
        while len(lines) > 1 and not lines[-1].strip() and not lines[-2].strip():
            lines.pop()

    if lines != original:
        fixes = sum(1 for a, b in zip(lines, original) if a != b) + abs(len(lines) - len(original))
        
        if dry_run:
            print(f"Would fix {path} ({fixes} changes)")
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.writelines(lines)
            print(f"Fixed {path} ({fixes} changes)")
    
    return fixes


def main():
    parser = argparse.ArgumentParser(description="Auto-fix markdownlint violations")
    parser.add_argument("paths", nargs="*", help="Files or directories to fix")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without applying")
    parser.add_argument("--rule", action="append", help="Fix only specific rule(s)")
    args = parser.parse_args()

    if args.paths:
        files = []
        for p in args.paths:
            path = Path(p)
            if path.is_dir():
                files.extend(find_markdown_files(path))
            elif path.suffix == ".md":
                files.append(path)
    else:
        files = find_markdown_files(Path("."))

    total_fixes = 0
    for f in files:
        total_fixes += fix_file(f, rules=args.rule, dry_run=args.dry_run)

    print(f"\n{'Would fix' if args.dry_run else 'Fixed'} {total_fixes} issues in {len(files)} files")


if __name__ == "__main__":
    main()

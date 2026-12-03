"""Unit tests for scripts/fix-markdown.py — issue #52 fixer defects.

Regression coverage for the four defect classes reconstructed in issue #52:

1. [CRITICAL] fix_yaml_frontmatter collapsed valid YAML block lists
   (``agents:`` / ``tools:`` with indented ``- item`` entries) into one
   invalid line — the old ``starts_new_entry`` only recognized structural
   lines at column 0.
2. [HIGH] Frontmatter comment blocks were glued into the previous line.
3. [HIGH] A lint-green repo must be a fixer fixpoint (dry-run proposes 0).
4. [MEDIUM] Fixer-checker divergence: MD030/MD040/MD012 fixers proposed
   changes the checker does not flag.
"""

import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def _load_fixer():
    """Import scripts/fix-markdown.py (hyphenated name needs importlib)."""
    spec = importlib.util.spec_from_file_location(
        "fix_markdown", ROOT / "scripts" / "fix-markdown.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def fm():
    return _load_fixer()


def _load_checker():
    """Import scripts/lint-markdown.py (hyphenated name needs importlib)."""
    spec = importlib.util.spec_from_file_location(
        "lint_markdown", ROOT / "scripts" / "lint-markdown.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def lm():
    return _load_checker()


def _lines(s: str):
    return s.splitlines(keepends=True)


def _text(lines):
    return "".join(lines)


# ---------------------------------------------------------------------------
# fix_yaml_frontmatter — issue #52 defects 1-2 (YAML-FM)
# ---------------------------------------------------------------------------


class TestYamlFrontmatterBlockLists:
    """Defect 1: valid YAML block lists must stay untouched."""

    def test_agents_block_list_with_name_form_entries_untouched(self, fm):
        src = (
            "---\n"
            'name: "GCW: Tech Lead"\n'
            "description: lead\n"
            "agents:\n"
            "  - task-manager\n"
            '  - "GCW: Senior System Engineer"\n'
            '  - "GCW: Senior DBA"\n'
            "---\n"
            "# GCW: Tech Lead\n"
        )
        out = fm.fix_yaml_frontmatter(_lines(src))
        assert _text(out) == src

    def test_tools_block_list_untouched(self, fm):
        src = (
            "---\n"
            "name: x\n"
            "tools:\n"
            "  - read\n"
            "  - search\n"
            "  - sample-mcp/*\n"
            "---\n"
        )
        out = fm.fix_yaml_frontmatter(_lines(src))
        assert _text(out) == src

    def test_bare_list_marker_untouched(self, fm):
        # Empty YAML sequence items (bare '-') inside frontmatter examples.
        src = "---\nname: x\nitems:\n  -\n  -\n---\n"
        out = fm.fix_yaml_frontmatter(_lines(src))
        assert _text(out) == src

    def test_nested_keys_at_indent_untouched(self, fm):
        src = "---\nname: x\nouter:\n  inner: value\n---\n"
        out = fm.fix_yaml_frontmatter(_lines(src))
        assert _text(out) == src

    def test_idempotent_on_block_lists(self, fm):
        src = (
            "---\n"
            "agents:\n"
            "  - a\n"
            "  - b\n"
            "---\n"
        )
        once = fm.fix_yaml_frontmatter(_lines(src))
        twice = fm.fix_yaml_frontmatter(once)
        assert _text(twice) == _text(once) == src


class TestYamlFrontmatterComments:
    """Defect 2: frontmatter comments must stay verbatim, line by line."""

    def test_comment_block_verbatim(self, fm):
        comments = "".join(f"# comment line {i}\n" for i in range(1, 11))
        src = f"---\nname: x\n{comments}description: d\n---\n"
        out = fm.fix_yaml_frontmatter(_lines(src))
        assert _text(out) == src

    def test_comment_then_block_list_untouched(self, fm):
        # Real-world shape seen in retired agent bodies: a 10-line comment
        # block between model_tier and tool_profile, followed by a tools:
        # block list.
        src = (
            "---\n"
            "name: x\n"
            "# tool_profile: writer — declared so the generator picks it up\n"
            "# correctly (it reads tool_profile:, not tools:).\n"
            "tool_profile: writer\n"
            "tools:\n"
            "  - read\n"
            "  - edit\n"
            "---\n"
        )
        out = fm.fix_yaml_frontmatter(_lines(src))
        assert _text(out) == src

    def test_prose_after_comment_not_merged_into_comment(self, fm):
        # Prose continuation may only merge into a scalar key: value line,
        # never into a comment.
        src = "---\n# a comment\nstray prose\n---\n"
        out = fm.fix_yaml_frontmatter(_lines(src))
        assert _text(out) == src


class TestYamlFrontmatterWrapRepair:
    """The legitimate repair shape (MD013-wrap damage) must still be fixed."""

    def test_wrapped_description_repaired(self, fm):
        src = (
            "---\n"
            "name: x\n"
            "description: this is a very long description that was wrapped\n"
            "by the MD013 line wrap without continuation indent\n"
            "---\n"
            "# H\n"
        )
        out = fm.fix_yaml_frontmatter(_lines(src))
        assert _text(out) == (
            "---\n"
            "name: x\n"
            "description: this is a very long description that was wrapped"
            " by the MD013 line wrap without continuation indent\n"
            "---\n"
            "# H\n"
        )

    def test_double_wrap_repaired(self, fm):
        src = (
            "---\n"
            "name: x\n"
            "description: line one continues\n"
            "line two continues\n"
            "line three\n"
            "---\n"
        )
        out = fm.fix_yaml_frontmatter(_lines(src))
        assert _text(out) == (
            "---\n"
            "name: x\n"
            "description: line one continues line two continues line three\n"
            "---\n"
        )

    def test_repair_is_idempotent(self, fm):
        src = (
            "---\n"
            "name: x\n"
            "description: wrapped\n"
            "prose tail\n"
            "---\n"
        )
        once = fm.fix_yaml_frontmatter(_lines(src))
        twice = fm.fix_yaml_frontmatter(once)
        assert _text(twice) == _text(once)

    def test_block_scalar_body_not_merged(self, fm):
        # key: > / key: | bodies are literal content — never merge.
        src = "---\nname: x\ndescription: >\n  folded line one\n  folded line two\n---\n"
        out = fm.fix_yaml_frontmatter(_lines(src))
        assert _text(out) == src

    def test_empty_value_key_not_merged_into(self, fm):
        # 'agents:' with empty value starts a block — a col-0 prose line
        # after it is NOT merged (block content follows, never merge).
        src = "---\nname: x\nagents:\nnot-a-continuation\n---\n"
        out = fm.fix_yaml_frontmatter(_lines(src))
        assert _text(out) == src

    def test_no_frontmatter_passthrough(self, fm):
        src = "# Just a heading\n\nBody text.\n"
        out = fm.fix_yaml_frontmatter(_lines(src))
        assert _text(out) == src


# ---------------------------------------------------------------------------
# fix_md030 — issue #52 defect 4 (checker divergence)
# ---------------------------------------------------------------------------


class TestMd030:
    def test_fenced_yaml_examples_untouched(self, fm):
        # All 36 phantom proposals were list markers inside fenced blocks.
        src = "```text\n    - id: H1\n\n        -\n\n```\n"
        out = fm.fix_md030(_lines(src))
        assert _text(out) == src

    def test_three_space_marker_fixed(self, fm):
        out = fm.fix_md030(_lines("-   item\n"))
        assert _text(out) == "- item\n"

    def test_ordered_marker_fixed(self, fm):
        out = fm.fix_md030(_lines("1.   item\n"))
        assert _text(out) == "1. item\n"

    def test_bare_marker_no_space_inserted(self, fm):
        # The old regex matched the newline as \s+ and INSERTED a space,
        # creating a checker violation where none existed.
        out = fm.fix_md030(_lines("        -\n"))
        assert _text(out) == "        -\n"

    def test_already_one_space_untouched(self, fm):
        src = "- item\n  - nested\n1. step\n"
        out = fm.fix_md030(_lines(src))
        assert _text(out) == src


# ---------------------------------------------------------------------------
# fix_md040 — issue #52 defect 4 (checker divergence)
# ---------------------------------------------------------------------------


class TestMd040:
    def test_inner_fence_of_4_backtick_demo_untouched(self, fm):
        # The 3 phantom proposals were inner ``` fences of ````markdown
        # demo blocks — the old toggle was not marker-length aware.
        src = "````markdown\n```mermaid\nflowchart TD\n```\n````\n"
        out = fm.fix_md040(_lines(src))
        assert _text(out) == src

    def test_bare_fence_still_tagged(self, fm):
        out = fm.fix_md040(_lines("```\n$ make verify\n```\n"))
        assert _text(out) == "```bash\n$ make verify\n```\n"

    def test_indented_bare_fence_tagged_indent_preserved(self, fm):
        # Review finding 1 (issue #52): an indented bare fence inside a
        # list item must keep its leading indent when tagged — dropping it
        # produced an asymmetric opener/closer pair (opener de-indented,
        # closer keeps indent), changing document structure.
        src = "    ```\n    code\n    ```\n"
        out = fm.fix_md040(_lines(src))
        assert _text(out) == "    ```text\n    code\n    ```\n"

    def test_indented_bare_fence_two_space_indent_preserved(self, fm):
        src = "  ```\n  plain content\n  ```\n"
        out = fm.fix_md040(_lines(src))
        assert _text(out) == "  ```text\n  plain content\n  ```\n"

    def test_indented_fence_with_language_untouched(self, fm):
        # Info branch must keep the line byte-identical (indent included).
        src = "    ```text\n    x\n    ```\n"
        out = fm.fix_md040(_lines(src))
        assert _text(out) == src

    def test_tagged_fence_untouched(self, fm):
        src = "```python\nimport os\n```\n"
        out = fm.fix_md040(_lines(src))
        assert _text(out) == src


# ---------------------------------------------------------------------------
# fix_md012 — issue #52 defect 4 (checker divergence)
# ---------------------------------------------------------------------------


class TestMd012:
    def test_no_trailing_newline_appended(self, fm):
        # The old fixer appended a missing final EOL newline (4 phantom
        # proposals on integrations READMEs) — not MD012's contract.
        src = "text line\nno newline at end"
        out = fm.fix_md012(_lines(src))
        assert _text(out) == src

    def test_consecutive_blanks_collapsed(self, fm):
        out = fm.fix_md012(_lines("a\n\n\nb\n"))
        assert _text(out) == "a\n\nb\n"

    def test_fenced_consecutive_blanks_untouched(self, fm):
        src = "```\na\n\n\nb\n```\n"
        out = fm.fix_md012(_lines(src))
        assert _text(out) == src


# ---------------------------------------------------------------------------
# Green-repo fixpoint contract — issue #52 defect 3
# ---------------------------------------------------------------------------


class TestFixpointContract:
    """A lint-green repo must be a fixer fixpoint: dry-run proposes ZERO."""

    REPO_ROOT = ROOT

    def test_dry_run_proposes_zero_changes_on_repo(self, fm, capsys):
        """End-to-end: fix_file(dry_run=True) across every repo .md file.

        Cites the acceptance gate of issue #52: before the fix the same
        walk proposed 3 258 changes on a repo with 0 lint violations.
        """
        files = fm.find_markdown_files(self.REPO_ROOT)
        assert len(files) > 600  # sanity: we are walking the real repo
        total = sum(fm.fix_file(f, dry_run=True) for f in files)
        assert total == 0, (
            f"Fixer proposes {total} changes on the lint-green repo — "
            "a green repo must be a fixpoint (issue #52 defect 3)"
        )


# ---------------------------------------------------------------------------
# Fixer-checker divergences — issue #60 (fixpoint-contract class)
#
# Empirical checker semantics these tests pin (verified against
# scripts/lint-markdown.py before writing the fix):
#   check_md012("a\n\n")            -> no violation (single trailing blank OK)
#   check_md012 4-tick-demo blanks  -> no violation (marker-aware fences)
#   check_md030("-\tx")             -> no violation (tab counts as 1 char)
#   check_md030("- \tx")            -> violation   (2 separator chars)
# ---------------------------------------------------------------------------


class TestUntrackedDeskNoiseSkip:
    """Walker mirrors the lint gate's untracked filter (preflight-triage, 2026-12-01).

    The fixer and the checker must walk the same file set (fixpoint
    contract): untracked desk scratch (drafts/, wt/) is skipped, tracked
    content — including tracked files under drafts/ — stays in scope.
    """

    def test_skips_untracked_keeps_tracked(self, fm, tmp_path):
        import subprocess

        def _git(*args: str) -> None:
            subprocess.run(["git", *args], cwd=tmp_path, check=True,
                           capture_output=True)

        _git("init", "-q", str(tmp_path))
        _git("config", "user.email", "test@invalid")
        _git("config", "user.name", "test")
        drafts = tmp_path / "drafts"
        drafts.mkdir()
        tracked = drafts / "tracked.md"
        tracked.write_text("# tracked\n")
        scratch = tmp_path / "wt" / "sibling"
        scratch.mkdir(parents=True)
        (scratch / "scratch.md").write_text("noisy   text\n")
        _git("add", "drafts/tracked.md")
        _git("commit", "-qm", "init")

        files = fm.find_markdown_files(tmp_path)
        names = [p.relative_to(tmp_path).as_posix() for p in files]
        assert "drafts/tracked.md" in names
        assert all(not n.startswith("wt/") for n in names)

    def test_full_scan_outside_a_git_repo(self, fm, tmp_path):
        (tmp_path / "a.md").write_text("# a\n")
        files = fm.find_markdown_files(tmp_path)
        assert [p.name for p in files] == ["a.md"]


class TestMd012SingleTrailingBlankUntouched:
    """Issue #60(1): the inner pop removed ALL trailing blanks; the checker
    flags only runs of 2+. A single trailing blank is checker-clean, so the
    fixer must leave it (same contract as fix_file's final pop)."""

    def test_single_trailing_blank_untouched(self, fm):
        src = "a\n\n"
        out = fm.fix_md012(_lines(src))
        assert _text(out) == src

    def test_double_trailing_blank_still_collapsed_to_one(self, fm):
        out = fm.fix_md012(_lines("a\n\n\n"))
        assert _text(out) == "a\n\n"

    def test_no_trailing_blank_still_untouched(self, fm):
        src = "a\n"
        out = fm.fix_md012(_lines(src))
        assert _text(out) == src

    def test_fix_file_single_trailing_blank_is_fixpoint(self, fm, tmp_path):
        # End-to-end through fix_file: the MD012 stage must not hand the
        # final pop a "2+ blanks" shape it then cannot distinguish.
        p = tmp_path / "single_trailing_blank.md"
        src = "# Title\n\nbody\n\n"
        p.write_text(src, encoding="utf-8")
        fixes = fm.fix_file(p, dry_run=True)
        assert fixes == 0
        assert p.read_text(encoding="utf-8") == src


class TestMd012UnclosedFenceEofRun:
    """Issue #67: unclosed-fence trailing-blank phantom class.

    ``"```\\ncode\\n\\n\\n"`` — blanks at EOF inside an UNCLOSED fence — has 0
    check_md012 findings (fenced content is skipped), yet both EOF pops
    (fix_md012's trailing run pop and fix_file's final pop) stripped one
    blank: a fixer change without a checker flag, violating the fixpoint
    contract. Constructible, 0 occurrences in the tree. Both pops are now
    gated on the marker-aware fence state machine (_in_fenced_block)."""

    def test_checker_flags_nothing_on_constructible(self, lm):
        # Contract premise, pinned: the checker is silent on this input.
        from pathlib import Path

        findings = lm.check_md012(
            _lines("```\ncode\n\n\n"), Path("x.md")
        )
        assert findings == []

    def test_constructible_case_is_nochange(self, fm):
        # The exact constructible input from the issue.
        src = "```\ncode\n\n\n"
        out = fm.fix_md012(_lines(src))
        assert _text(out) == src

    def test_tagged_fence_eof_run_nochange(self, fm):
        # Tagged fence (isolates the case from MD040's legit bare-fence tag).
        src = "```text\ncode\n\n\n"
        out = fm.fix_md012(_lines(src))
        assert _text(out) == src

    def test_four_tick_unclosed_fence_eof_run_nochange(self, fm):
        # 4-tick unclosed fence: the inner 3-tick line is CONTENT (issue #60
        # state machine), the trailing blanks are fenced either way.
        src = "````markdown\ndemo\n```\n\n\n"
        out = fm.fix_md012(_lines(src))
        assert _text(out) == src

    def test_midfile_fenced_blank_run_nochange(self, fm):
        # Blanks inside a fence followed by a close + tail: untouched before
        # issue #67 by the main loop — must stay untouched (no regression).
        src = "```\ncode\n\n\n```\ntail\n"
        out = fm.fix_md012(_lines(src))
        assert _text(out) == src

    def test_closed_fence_eof_run_still_collapses(self, fm):
        # Blanks AFTER a closed fence are outside any fence: the checker
        # flags the run, the fixer must still collapse it to one blank.
        out = fm.fix_md012(_lines("```\ncode\n```\n\n\n"))
        assert _text(out) == "```\ncode\n```\n\n"

    def test_outside_fence_eof_run_still_collapses(self, fm):
        # No fence at all: pre-existing semantics preserved.
        out = fm.fix_md012(_lines("a\n\n\n"))
        assert _text(out) == "a\n\n"

    def test_fix_file_constructible_nochange(self, fm, tmp_path):
        # End-to-end: through ALL fixers + fix_file's final pop, the tagged
        # constructible file must be a fixpoint (dry-run proposes 0).
        p = tmp_path / "unclosed_fence_eof_blanks.md"
        src = "```text\ncode\n\n\n"
        p.write_text(src, encoding="utf-8")
        fixes = fm.fix_file(p, dry_run=True)
        assert fixes == 0
        assert p.read_text(encoding="utf-8") == src

    def test_fix_file_final_pop_fence_aware_in_rule_subset(self, fm, tmp_path):
        # fix_file's final pop must respect the fence even when the MD012
        # fixer itself never ran (rules= subset) — the audit item of #67.
        p = tmp_path / "rule_subset_unclosed_fence.md"
        src = "```text\ncode\n\n\n"
        p.write_text(src, encoding="utf-8")
        fixes = fm.fix_file(p, rules=["MD022"], dry_run=True)
        assert fixes == 0
        assert p.read_text(encoding="utf-8") == src

    def test_fix_file_final_pop_still_fires_outside_fence_in_rule_subset(
        self, fm, tmp_path
    ):
        # The gate must not over-block: outside a fence the final pop still
        # collapses a 2+ EOF blank run when MD012 is not in the rule set.
        p = tmp_path / "rule_subset_outside_fence.md"
        p.write_text("a\n\n\n", encoding="utf-8")
        fixes = fm.fix_file(p, rules=["MD022"], dry_run=True)
        assert fixes == 1


class TestMd030TabSeparatedMarkerUntouched:
    """Issue #60(2): the checker counts separator CHARACTERS (a tab is 1), so
    a tab-separated marker is checker-clean; re-spacing it was a phantom
    change. Separator must be 2+ characters to be fixed."""

    def test_single_tab_after_marker_untouched(self, fm):
        src = "-\ttab item\n"
        out = fm.fix_md030(_lines(src))
        assert _text(out) == src

    def test_ordered_single_tab_after_marker_untouched(self, fm):
        src = "1.\ttab step\n"
        out = fm.fix_md030(_lines(src))
        assert _text(out) == src

    def test_space_plus_tab_fixed(self, fm):
        # 2 separator characters — the checker flags this (verified).
        out = fm.fix_md030(_lines("- \tx\n"))
        assert _text(out) == "- x\n"

    def test_tab_plus_space_fixed(self, fm):
        out = fm.fix_md030(_lines("-\t x\n"))
        assert _text(out) == "- x\n"

    def test_double_tab_fixed(self, fm):
        out = fm.fix_md030(_lines("-\t\tx\n"))
        assert _text(out) == "- x\n"

    def test_multi_space_still_fixed(self, fm):
        # Pre-existing contract from issue #52 must not regress.
        out = fm.fix_md030(_lines("-   item\n"))
        assert _text(out) == "- item\n"


class TestInFencedBlockMarkerAware:
    """Issue #60(3): _in_fenced_block is now the checker's _fence_states
    state machine (ported, same name/API). The old parity counter treated
    every ```-prefixed line as a toggle, so content after an inner ``` of a
    ````markdown demo block looked OUTSIDE a fence."""

    DEMO = (
        "````markdown\n"
        "```text\n"
        "\n"
        "\n"
        "```\n"
        "````\n"
    )

    def test_content_after_inner_fence_of_4tick_demo_is_inside(self, fm):
        lines = _lines(self.DEMO)
        # idx 2 and 3: blanks after the inner ```text — checker says inside.
        assert fm._in_fenced_block(lines, 2) is True
        assert fm._in_fenced_block(lines, 3) is True

    def test_inner_3tick_fence_line_classified_as_content(self, fm):
        lines = _lines(self.DEMO)
        # idx 1 (```text) and idx 4 (```): content of the 4-tick demo.
        assert fm._in_fenced_block(lines, 1) is True
        assert fm._in_fenced_block(lines, 4) is True

    def test_after_closed_4tick_demo_is_outside(self, fm):
        lines = _lines(self.DEMO + "outside\n")
        # idx 5 is the CLOSING ```` delimiter: still reported True (same as
        # the old parity counter — callers either skip ```-prefixed lines
        # themselves or the regexes never match a fence line).
        assert fm._in_fenced_block(lines, 5) is True
        assert fm._in_fenced_block(lines, 6) is False

    def test_plain_3tick_fence_still_works(self, fm):
        lines = _lines("```\ncode\n```\nafter\n")
        assert fm._in_fenced_block(lines, 1) is True
        assert fm._in_fenced_block(lines, 3) is False

    def test_opening_delimiter_not_inside(self, fm):
        lines = _lines("```\ncode\n```\n")
        assert fm._in_fenced_block(lines, 0) is False

    def test_consecutive_blanks_inside_4tick_demo_untouched_by_md012(self, fm):
        # THE constructible bug (issue #60): the parity counter said the
        # blanks after the inner ``` were outside a fence, so fix_md012
        # collapsed them — while the checker (marker-aware) says the whole
        # demo body is fenced content and flags nothing.
        src = self.DEMO
        out = fm.fix_md012(_lines(src))
        assert _text(out) == src

    def test_inner_fence_of_4tick_demo_untouched_by_md030(self, fm):
        # Same guard class through another fixer: a list-looking line after
        # the inner ``` of a demo block must not be re-spaced.
        src = (
            "````markdown\n"
            "```text\n"
            "-  spaced example item\n"
            "```\n"
            "````\n"
        )
        out = fm.fix_md030(_lines(src))
        assert _text(out) == src
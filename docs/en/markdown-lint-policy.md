# Markdown Lint Policy — per-rule decisions

For contributors and agents running or changing `make lint-docs`
(`scripts/lint-markdown.py`). This file records the per-rule decisions from the
2026-08-23 lint-debt cleanup (branch `feat/lint-docs`): which findings were real
defects fixed in files, which were checker implementation bugs fixed in the
linter, and which rules were scoped out because they contradict the repo's
established style. Re-enabling a scoped-out rule requires a real CommonMark
parser (see "Future" below).

Policy frame: `lint-and-validate.instructions.md` — findings are FIXED, not
suppressed. Narrowing linter scope per-rule, with documented justification (the
rule conflicts with the repo's established style, or the rule cannot be
implemented correctly without an AST), is legitimate config work. There are no
blanket disables: 23 of 30 rule families remain enabled and enforced.

## Baseline and result

| Metric | Before (2026-08-23) | After |
| --- | --- | --- |
| Violations | 3 620 across 301 files | 0 across 499 files |
| `make lint-docs` | FAIL (exit 1) | PASS (exit 0) |
| `make verify` | green | green (no drift) |
| Content audit | — | 220/238 modified files token-identical; 18 files carry deliberate documented fixes |

## Decision classes

| Class | Meaning | Action |
| --- | --- | --- |
| FIX-FILES | Real markdown defect in the file | Fixed in files (scripted where mechanical) |
| FIX-CHECKER | Checker implementation bug — false positives | Checker rewritten to the real markdownlint semantics; remaining real findings fixed |
| SCOPE-OUT | Rule contradicts repo's established style, or cannot be implemented correctly without a CommonMark parser | Rule disabled in `RULES` with justification comment; evidence refs recorded here |
| CONFIG | Narrow, evidence-backed config (path-scoped or pattern-scoped) | Implemented in the checker config |

## Per-rule decision table

Counts are findings at baseline (before any change). One rule can appear with
more than one class when both checker bugs and real defects existed.

| Rule | Baseline | Decision | Justification (evidence refs at baseline) |
| --- | --- | --- | --- |
| MD001 heading increments | 28 | FIX-CHECKER | Checker scanned fenced content — bash `#` comments counted as H1. After fence/frontmatter guard: 0 real findings. |
| MD003 heading style | 5 | FIX-CHECKER | YAML `---` inside ```yaml examples misread as setext underlines. 0 real findings after guard. |
| MD004 list marker style | 4 | FIX-FILES | Wrapped prose lines starting with `+` (sentence wrap artifact), not lists. Rewrapped so `+` sits at end of previous line (`git-workflow.instructions.md:207`, `response-style.instructions.md:122`, `docs/en/adr/0024-…md:114`, `agent-architect.agent.md:75`). |
| MD007 ul-indent | 72 | FIX-CHECKER | 3-space sub-bullets under ordered parents (`1.` → content offset 3) are correct CommonMark, used repo-wide (tech-lead A2A recovery steps). Checker now accepts multiple-of-2 OR parent-aligned indent. |
| MD011 reversed links | 3 | FIX-CHECKER | sed/grep patterns `(token\|key)[=: ]` inside code matched the regex. After code-span strip + fence guard: 0 real findings. |
| MD012 multiple blanks | 60 | FIX-CHECKER + FIX-FILES | Checker (and fixer) scanned fenced content — blank lines inside code examples are legitimate. Guards added both sides; real double-blanks in prose removed. |
| MD013 line length | 488 | SCOPE-OUT | Established style: frontmatter descriptions must stay single-line (YAML), agent bodies / instructions are long prose lines (`docs/en/agents/gcw-engineering/tech-lead.md:399` = 260 chars; `user-simulation` SKILL frontmatter). Rewrapping was tried and disabled as destructive (vesma `fca53d40` — wrapping fragments list items). |
| MD022 blanks around headings | 212 | FIX-CHECKER + FIX-FILES | Checker flagged bash `#` comments and example headings inside fences; it also exempted list/table neighbours, contradicting the repo style (blank line required on both sides unconditionally). Guard + strictness fixed; real gaps closed in files. |
| MD023 heading indent | 13 | FIX-CHECKER | All 13 were wrapped `description:` continuation lines starting `## ` in SKILL frontmatter. Frontmatter guard added; 0 real findings. |
| MD024 duplicate headings | 82 | FIX-CHECKER + CONFIG + FIX-FILES | markdownlint `siblings_only` semantics implemented (repeated `### Fixed` under different `## [x.y.z]` parents is Keep-a-Changelog structure). CHANGELOG-scoped config allows the canonical KaC subsection names. Real dups fixed: CHANGELOG had `## [0.7.0] - 2026-06-24` twice (936/938) and a stray second `## [Unreleased]` (1243) — removed; `response-style-examples` had sibling `### ✅ Right (same content, clean)` ×2 — made domain-specific. |
| MD026 trailing punctuation in headings | 27 | SCOPE-OUT | Question headings are established style ("Questions are fine in guides" — response-style docs rules; `docs/en/instructions.md:23`), RU colon headings likewise (`docs/a2a/integration-guide.md:44`). Remaining findings were bash `#` comments inside fences. |
| MD027 spaces after blockquote | 4 | FIX-CHECKER | `>   (…)` lines are correct CommonMark continuations of `> - item` (content offset 3). Checker exempts blockquote list continuations; 0 real findings. |
| MD028 blank inside blockquote | 5 | FIX-CHECKER + FIX-FILES | Fence guard added; the one real case (`docs/en/toolsets.md:67`, blank between two migration callouts) converted to a `>` blank line — renders identically, one blockquote. |
| MD029 ordered list prefix | 467 | FIX-CHECKER + FIX-FILES | Checker reset the counter on every non-list line — every loose list (blank line between items) flagged from item 2 on. Rewritten to `one_or_ordered` per indent level (all-`1.` style and sequential both valid, blank lines don't reset). Real defect fixed: troubleshooter Workflow numbered 1,2,3,1,5,1,1 → renumbered 1–7. |
| MD031 blanks around fences | 1 088 | FIX-CHECKER + FIX-FILES | Checker applied both neighbour checks to both fence types — a perfectly-formatted block produced 2 violations (verified empirically). Rewritten to check blank-before-opening / blank-after-closing. ~10 real gaps fixed in files. |
| MD032 blanks around lists | 221 | FIX-CHECKER + FIX-FILES | Checker scanned fenced content (YAML `- item` examples). Guard added; real boundary gaps closed via the re-enabled fence-aware `fix_md032` (blank line before first item / after last item only — never between items, preserving tight/loose semantics). |
| MD033 inline HTML | 271 | SCOPE-OUT | GCW uses inline HTML intentionally (`<br/>`, `<sup>`, `<details>`) and the checker also flagged template placeholders that are not HTML at all: `<blocked>` (`response-style.instructions.md:728`), `<version>` (agent frontmatter), `<your domain>` (`gcw-agent-behavior:123`). Precedent: `fix_md033` disable note (vesma `37b5fbe3`). |
| MD034 bare URLs | 5 | FIX-CHECKER + FIX-FILES | Fence guard added (URLs inside ```bash examples are not prose). Real cases wrapped in `<>` (first fixed in the retired memory-operations instruction). |
| MD037 spaces in emphasis | 207 | SCOPE-OUT | Emphasis resolution requires CommonMark delimiter-run flanking rules. Established style defeats regex pairing: emphasis wrapped across lines (`**fixing the\ncause**`), glob asterisks in prose (`vesma/* and a2a-orchestrator/*`), snake_case in code spans. Three checker iterations each exposed a new FP class (207 → 193 → 16, all sampled FPs); zero real findings across all passes. |
| MD038 spaces in code spans | 33 | SCOPE-OUT | Same class as MD037: inline code spans legitimately wrap across lines, and prose/docs contain literal unpaired backticks; both defeat regex pairing (per-line: 33 FPs; cross-line parity: 101 FPs from parity desync). Requires a CommonMark parser; no real defect found in any sample. |
| MD039 spaces in link text | 9 | FIX-CHECKER | Old heuristic flagged any bracketed text (bash `[ -n "$VAR" ]`). Rewritten to actual `[text](url)` links only; raw link text (code spans inside link text are legitimate). 0 real findings. |
| MD040 fence language | 2 | FIX-CHECKER + FIX-FILES | Checker desynced on 4-backtick fences and flagged inner closing fences. Marker-aware rewrite exposed 4 real bare fences, all fixed: trace pseudo-block → `text`; three nested-fence demos used same-length outer fences (impossible in CommonMark) → outer fences converted to 4 backticks. |
| MD041 first-line H1 | 13 | SCOPE-OUT | Same rationale as the pre-existing MD002 disable: all 21 instruction files deliberately open with frontmatter + `> **RU:** …` blockquote before the H1 (`context-hygiene.instructions.md:6` etc.). Adding an H1 is editorial, not formatting. |
| MD046 indented code blocks | 3 | FIX-FILES | Real: 4-space wrapped continuations separated from their list item by blank lines became code blocks (`agent-authoring/SKILL.md`). Blank lines removed; continuations re-attached. |
| MD049/MD050 emphasis style | 1 | FIX-FILES | One `_Русский (перевод отсутствует)_` → asterisks (`docs/en/agent-test-protocol.md:3`). |
| MD055 table pipe style | 47 | SCOPE-OUT | The implemented check ("spacing around pipes") is not the real MD055 (leading/trailing pipe consistency — already covered by MD057). Multi-space padding is legitimate alignment; indented tables inside list items are established style (`agent-e2e-validation/SKILL.md:46`). |
| MD056 table column count | 39 | FIX-CHECKER + FIX-FILES | Checker counted raw `|` chars — pipes inside inline code spans (`[scope | mode]`) and fenced content miscounted. Rewritten: leading-pipe rows, code spans and `\|` stripped. Real defect fixed: `agent-e2e-validation` rubric table header 16 cols vs rows 15 — separator completed and one empty cell added per row (which check column is missing is unknowable; empty cell marks it honestly). |
| MD057 table trailing pipe | 7 | FIX-CHECKER | Checker treated any `|`-containing line as a table row (wrapped prose mentioning `main | master`). Rewritten: leading-pipe rows only, lines inside wrapped code spans skipped. 0 real findings. |
| MD058 blanks around tables | 202 | FIX-CHECKER + FIX-FILES | Same `"|" in line` defect as MD057 plus frontmatter/fenced scanning. Rewritten to leading-pipe rows; one real gap fixed. |
| Scope: `.cr/` | — | CONFIG | Gitignored local run-artifacts dir excluded from the file walk (same rationale as a sibling internal project's `.ansible-collection-draft` exclusion; `.history`, `artifacts` were already excluded). |

## Fixer safety notes

`scripts/fix-markdown.py` changes on this branch:

- `fix_md022`, `fix_md012`, `fix_md058` gained fenced-block guards (they
  previously mutated content inside code examples).
- `fix_md032` re-enabled with a boundary-only implementation (blank line before
  the first item / after the last item of a list block; never between items).
  The `fca53d40` failure mode required MD013 wrapping to fragment items first —
  MD013 is a documented no-op now.
- `fix_md007` removed from the default map — parent-aligned 3-space sub-bullets
  are legal per the MD007 checker rewrite; reindenting them would be a style
  regression.
- `fix_md034` regex fixed: trailing `,`/`;` excluded from URL matches, and the
  old `(?!\))`/`(?!>)` lookaheads removed — they forced backtracking INTO the
  URL (`a2a-orchestrator` → `a2a-orchestrato` + `r`), caught by the token-level
  content audit.

### Fixpoint contract (issue #52, 2026-09-14)

A lint-green repo must be a **fixer fixpoint**: `fix-markdown.py --dry-run .`
must propose ZERO changes when `make lint-docs` reports 0 violations. Before
this fix the fixer proposed 3 258 changes on the green repo — all corruption
or checker-divergence classes, reconstructed from a dry-run on main (the
original backlog file was lost; vesma `a7073604`):

| Rule | Was | Root cause | Disposition |
| --- | --- | --- | --- |
| YAML-FM | 3 215 | Column-0-only `starts_new_entry` collapsed valid block lists (`agents:`/`tools:` with indented `- item` entries) and comment blocks into one invalid line | Restricted to the exact MD013-wrap shape: merge only a column-0 prose line immediately after a `key: value` scalar; indented list items, nested keys, comments, and block-scalar bodies are NEVER merged |
| MD030 | 36 | No fenced-block guard (re-spaced YAML example items inside ``` blocks); `\s+` regex matched the newline of bare `-` items, INSERTING a space and thereby creating a real checker violation | Fence guard + content-required marker regex |
| MD040 | 3 | Fence toggle not marker-length aware — inner ``` fences of ````markdown demo blocks got a bogus language tag | Marker-length state machine mirroring the checker v0.21.0 rewrite |
| MD012 | 4 | Fixer appended a missing final EOL newline to integrations READMEs — a missing newline is not MD012 (checker flags consecutive blanks only) | Append removed; trailing blank-run collapse stays (checker flags those) |

Alignment rule going forward: **a fixer rule may only propose a change when
the corresponding CHECKER flags the same line.** Any fixer-only cosmetic
change breaks the fixpoint contract and trains contributors to distrust the
tool. Regression gate: `tests/test_fix_markdown.py::TestFixpointContract`
runs `fix_file(dry_run=True)` across the whole repo and fails on any
proposal.

### Fixpoint-contract divergences closed (issue #60, 2026-09-14)

Three residual fixer-checker divergences of the same class, none present in
the repo tree (dry-run stayed 0) but each constructible — closed and pinned
by 17 new tests in `tests/test_fix_markdown.py` (9 of them mutation-checked:
they fail on the pre-fix fixer):

| Rule | Constructible divergence | Disposition |
| --- | --- | --- |
| MD012 | Inner trailing-blank pop removed ALL trailing blanks; the checker flags runs of 2+ only, so a single trailing blank (checker-clean) was a phantom change | Pop now requires two blanks, same semantics as `fix_file`'s final pop |
| MD030 | `[ \t]+` re-spaced a tab-separated marker (`-\tx` → `- x`); the checker counts separator characters (a tab is 1), so the original was checker-clean | Separator must be 2+ characters (`[ \t]{2,}`), mirroring the checker's `spaces != 1` count |
| fences | `_in_fenced_block` parity counter treated every fence-marker line as a toggle, so content after an inner three-tick fence of a four-tick markdown demo block looked OUTSIDE a fence — MD012 collapsed blanks there the checker correctly leaves alone | Ported the checker's marker-aware `_fence_states` state machine into the fixer (same function name/API); all inline-content fixer guards now classify fences exactly like the checker |

## Verification gates used

1. `make lint-docs` → exit 0 (499 files, 0 violations).
2. `make verify` → green (manifests, shared-skill sync, tool profiles,
   registry/agent-docs drift).
3. Content audit: HEAD vs worktree token comparison — 220/238 modified files
   token-identical; the 18 diffs are the deliberate fixes enumerated above
   (fence language tags, `<>` URL wraps, CHANGELOG duplicate-heading removal,
   troubleshooter renumbering, heading dedupe suffixes, empty table cells, one
   `>` blank, emphasis style, 4-backtick fence conversions).

## Future

MD013, MD037, MD038 could be re-enabled with correct semantics by adopting a
real CommonMark parser (`markdownlint-cli2` with per-rule config), which the
a sibling internal project already uses. Until then, these rules stay scoped out
rather than emitting false signal that trains contributors to ignore the gate.

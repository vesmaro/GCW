# Analyzers: declared in the rules file, gated by the verdict

A static analyzer is a permanent build gate over a labelled baseline (rule 12). After a long cleaning it finds little that is new, and it costs little; it catches one class across the whole repository, which no reading does in one pass. A red analyzer, or a baseline entry without a reason, blocks the verdict (condition C6).

## 1. Declare an analyzer

One `[[analyzer]]` table in the rules file per tool: `name`, `argv`, `version_argv`, `report` (`rules-file.md`). The instrument runs it as an argument list, never through a shell, with its working directory inside the state directory.

- `argv` runs the analyzer. It may name `{dir}` — the root of the reviewed repository — and `{pin}` — the pinned commit.
- `version_argv` prints the version. An analyzer that prints none is red: the version is what makes a baseline comparable from one wave to the next.
- `report` is the format of the report the instrument reads: `json`, `jsonl`, `sarif` or `text`. A `report = "text"` analyzer is effectively always red when it emits anything — a text line cannot be matched against a baseline — so declare a machine format for every analyzer you declare.
- With no analyzer declared, `[analyzers] none_declared_reason` says why. A rules file with neither is refused wherever the rules file is loaded (`init`, `zones --rules`, `diff --rules`) (`RULES-INVALID` — an `[analyzers]` table without its `none_declared_reason`); declaring both at once is refused under `ANALYZER-FORMAT`.

## 2. The control probe of the analyzers: before a green is trusted

Rule 10 asks a control probe for the analyzers too: check the scan statistics before writing "zero findings". For each analyzer you declare, once, before the first wave:

1. Run `probe --wave <n> --analyzer <name>` on a tree where that analyzer has a known finding.
2. Open the report the probe stored under `<state>/probe-reports/<wave>/`. Count its findings.
3. The probe must have counted the same number as hits. A probe that counted fewer has not read the report — and a hit it did not read is not a clean hit.

The stored copy may be masked. The probe scans a report before it lands in `probe-reports/`, and a report that itself carries secret material lands masked — the mask replaces the finding's lines, and a JSON report does not survive that as a document (`rules-file.md`, §5). The count of step 2 is a check over a clean report; on masked bytes it cannot be made. The invariant of step 3 is untouched: the probe counts the raw bytes before the masking — what it counted is what the scan saw.

Three report shapes have failed exactly this control, and are recorded so that it is run:

| Report | Shape | What a reader misses |
|---|---|---|
| gosec, `-fmt json` | One object: `Issues`, `Stats`, `GosecVersion`, `Golang errors`. An issue carries `rule_id`, `file`, `line`, `severity` | A reader that asks for a key named `issues` finds none and reports zero findings. `Stats.files` equal to zero means that nothing was scanned. |
| staticcheck, `-f json` | One object per line. A diagnostic carries `code`, `location.file`, `location.line`, `message`, `severity` | A reader that asks for keys named `rule` and `file` at the top level reads an empty rule and an empty path, so no baseline entry can ever match. |
| SARIF | `runs[].results[]`; `ruleId`; `locations[].physicalLocation.artifactLocation.uri` and `.region.startLine` | A result without a location. |

The reader of the instrument is its own contract; these are the shapes of the tools. When the control fails, the analyzer stays undeclared until the reader knows its report: a green that hides findings is the hole the method exists to close.

## 3. Label: baseline or new

Every hit of a report is one of two things.

- **New:** a finding. It enters the fix round, or it is refuted by a run.
- **Baselined:** covered by an entry `[[baseline]]` of the rules file — `analyzer`, `rule`, `path`, an optional `line`, and `reason`. An entry matches a hit by analyzer, rule and path; `line`, when given, narrows it to that line.

`init` refuses an entry without a reason (`BASELINE-REASON`); `verdict` counts an entry without one as a violated C6.

Write `path` exactly as the analyzer prints it in the report the probe stored: relative to the tree root for most tools, absolute for some. Read one stored report before the first entry. An entry written the other way never matches, and its hit stays new.

## 4. A reason that holds

"By design" is a label with a reason, never silence. A reason names the fact that makes the hit acceptable and where that fact is checked.

- Holds: `InsecureSkipVerify is deliberate here: the peer is verified by the chain-and-pin check of this package, pinned by <test name>`.
- Holds: `these are deny-reason constants, not credentials; see the type they initialise`.
- Is no reason: `false positive`, `by design`, `won't fix`, or a restatement of the rule's text.

A hit that is not acceptable is fixed or refuted. It is never baselined to make an analyzer green.

A secret-class rule is never baselined as "by design": the entry's reason names the owner's acceptance decision.

## 5. What makes an analyzer red

`probe` writes its `probe_result`, then refuses `PROBE-RED` when:

- the version was not obtained;
- the exit code is neither 0 (clean) nor 1 (findings);
- the report did not parse in the declared format;
- a hit has no baseline entry: it is new;
- the statistics witness says nothing was scanned (a json report whose `Stats.files` is 0).

The record is written before the refusal: a red probe is evidence. Condition C6 holds when every declared analyzer is green of the current wave at the pin and every baseline entry has its reason. With no analyzer declared and the reason recorded, C6 holds trivially — and the review has given up the one instrument that covers the whole repository in one pass.

## 6. Pitfalls of analyzer reports

- **Capitalised keys.** gosec's report has `Issues` and `Stats`. A reader that asks for `issues` finds nothing and reports zero.
- **Another tree is scanned.** An analyzer run with a recursive pattern from a checkout that holds worktrees walks into every worktree: on the reference project 27 findings were reported 81 times, once per tree. Point the analyzer at the pinned tree.
- **Nothing was scanned.** Zero findings with zero files scanned is a broken run, not a clean one. The statistics of the scan are part of the control.
- **The version moved.** A new version brings new rules and renames old ones. The baseline is re-triaged for it; the version of every probe is in the ledger.
- **A line that moved.** An entry with a `line` stops matching when code is inserted above it. Give `line` only where one rule fires many times in one file.
- **Generated and test code.** Decide once, in the declaration, whether generated files are scanned, and record the decision in the reason of the first entry it produces.

## 7. What the Tech Lead does, and when

- **At `init`:** declare the analyzers the project's build already runs; run the control of section 2 on each; triage every hit into the baseline, with its reason, or into the first fix round.
- **After every fix round, and at every new pin:** `probe --wave <n>`. A new hit is a finding. A hit whose reason no longer holds is a finding.
- **Before writing "zero findings":** read the statistics of the scan.

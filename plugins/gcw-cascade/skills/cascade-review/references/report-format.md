<!-- gcw-cascade:notes -->
Implementer notes for the author of the brief renderer and of the `close` parser. Never rendered into a brief. Everything from the top of the file to the line `<!-- gcw-cascade:brief -->` is a note; the part after it is the brief input, measured against a cap of 600 tokens (2,208 bytes).

**Files.** The leg writes three files into `<state>/runs/<run-id>/`: `coverage.tsv`, `findings.md` (grammar in `findings-format.md`) and `report.md`. Encoding UTF-8, line ends LF; the parser tolerates a trailing CR on any line. The three files are raw output: the secret check of design 4.8 runs over them before anything enters the ledger.

**`coverage.tsv`.**

1. Skip blank lines and lines whose first character is `#`. The file has no header line.
2. Split each remaining line on TAB. Exactly four fields, else `COVERAGE-ROW-MALFORMED` (the line number is printed).
3. Field 1 `zone`: compared as an exact string. Not a zone id of the run's pack: `ROW-OUT-OF-PACK`.
4. Field 2: `READ/TOTAL`, regex `^([0-9]+)/([0-9]+)$`, else malformed. `TOTAL` unequal to the zone's file count at the pin: `ROW-COUNT-MISMATCH`. `READ` greater than `TOTAL`: malformed.
5. Field 3 `status`: one of `fully`, `partly`, `not read`, consistent with field 2 (`fully`: READ = TOTAL; `partly`: 0 < READ < TOTAL; `not read`: READ = 0), else malformed.
6. Field 4: free text without TAB and line end. It may be empty only for `not read`.
7. Several rows for one zone: the last row is the one that counts. The file is append-only by contract; the parser never requires a row to be the only one.
8. Credit: `fully` gives `look_credited`, outcome `findings` when a finding of this run cites the zone, else `clean`. `partly` prints `PARTIAL-READ` and gives no credit. `not read`, and a zone of the pack without a row, give no credit and are printed as open.

**`report.md`.**

9. The verdict line is the first non-blank line: `^(FULL COVERAGE|PARTIAL COVERAGE), ([0-9]+) findings \(P0 ([0-9]+) / P1 ([0-9]+) / P2 ([0-9]+) / P3 ([0-9]+)\)$`. Any other first line: `REPORT-MALFORMED`.
10. The terminator is the last non-blank line: `^<!-- gcw-cascade:end run=([A-Za-z0-9._-]+) -->$`. Absent: `INTERRUPTED`. Present with the id of another run: `REPORT-MALFORMED`.
11. Consistency, checked at step 10 of design 4.5 together with the findings: the total equals the number of finding blocks; each severity count equals the number of blocks of that severity; `FULL COVERAGE` holds if and only if every zone of the pack has `fully` as its last row. A difference: `REPORT-INCONSISTENT`.
12. Everything between the verdict line and the terminator is prose for the Tech Lead and is not parsed.

**Outcomes.** A finding reported here is open. The Tech Lead closes it as `refuted`, `fixed` or `risk_accepted` (definitions in `findings-format.md`); the verdict and the reports print the three outcomes separately. The leg's report has no field for an outcome: the decided register of a later brief carries it, one row per closed finding.

**Refusal semantics.** `COVERAGE-ROW-MALFORMED`, `REPORT-MALFORMED` and `REPORT-INCONSISTENT` extend the refusal list of design 4.5. Each refuses the close exactly like `FINDING-MALFORMED`: exit 1, `run_refused`, the run stays open. The named rule is the design's own: a finding never disappears and incomplete coverage is never credited. `close --abort` needs neither the verdict line nor the terminator (design 4.5: steps 1 to 3 and 10 only).
<!-- gcw-cascade:brief -->

# Leg report: the machine contract

Three files in the run directory, UTF-8, LF. Write them as you go: a resumed run starts at the first zone without a row. Machine lines are ASCII.

## `coverage.tsv`: one row per zone, appended after EACH zone

No header. Blank lines and lines starting with `#` are ignored. Four fields, one TAB (`<TAB>`) between them:

```text
<zone><TAB><read>/<total><TAB><status><TAB><what was checked>
```

- `zone`: the zone id, spelled exactly as in the zone pack.
- `<read>/<total>`: files read and files in the zone, two integers, no spaces. R and V: a file is read when read in full. P: when every component in it was probed. `total` equals the zone's file count.
- `status`: `fully` when read equals total; `partly` when some files were read; `not read` when none was (then `0/<total>`).
- `what was checked`: one line without a TAB: the questions answered and the runs made; for `partly`, also the files not read.

A zone without a row is open. Of several rows, the last one counts. Append; never rewrite the file.

## `report.md`: written last

Its first line, exactly this shape:

```text
FULL COVERAGE, 3 findings (P0 0 / P1 1 / P2 1 / P3 1)
```

`FULL COVERAGE` only when every zone of the pack is `fully`; otherwise `PARTIAL COVERAGE`, then the same counts. The four counts add up to the blocks in `findings.md`. Your findings stay open: the Tech Lead closes each one as `refuted`, `fixed` or `risk_accepted`. Then, as Markdown: disputes, one per line (`DISPUTE of D-n: scenario, recommendation`); checked and holds, with how each was checked; proposed regression tests (pass P).

Its last line, after your last `attest`:

```text
<!-- gcw-cascade:end run=<run-id> -->
```

## What `close` does with it

- No terminator: `INTERRUPTED`. The run stays open until resumed or ended with `close --abort`.
- A row that breaks the grammar, names a zone outside the pack or a wrong `total`: refused; the run stays open.
- `partly` and `not read` are not credited (`PARTIAL-READ`). An honest row costs nothing.
- A verdict line that disagrees with the rows or with the findings file: refused; the run stays open.
- You never conclude "clean". Only `verdict` does.

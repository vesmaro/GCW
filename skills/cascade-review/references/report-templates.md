# Report templates: the board, the reports, the accepted risks

Four things the Tech Lead writes, and none of them is invented twice: the instrument prints the facts (`status`, `verdict`, `decisions`, `export`); a report arranges them for the owner.

## Rules of every report

- The envelope of the progress-reporting canon: the board; what was done, each item with when; the findings; the verification numbers; what waits for the owner; the next step.
- **Every cascade report carries the wave ledger** (section 2): per wave — its number, the per-leg verdicts, findings opened / fixed / accepted, the clean-wave counter, the convergence status. Every counter and every verdict in it is derived from the ledger and the runs (`status`, `verdict`, `decisions`), pasted from the output — never hand-typed.
- A check mark stands on verified work only. A number is pasted from the output of the instrument, never recalled.
- The owner reads plain language: an internal code is expanded where it first appears; ids and commit hashes go to a footnote.
- Every report, an intermediate one included, is persisted with the task card when it is delivered. `export` gives the masked set for the card.
- A finding is quoted by its ledger fields: id, severity, title, zone. The raw output of a probe is never pasted into a report.

## 1. The coverage board

`status` prints it; paste it unedited. It shows, per zone, fifteen cells — five specialists by three pass kinds — each the number of credited clean looks, of three; a zone is `clean` when all fifteen hold three. Then the totals: clean cells, clean zones, open runs, open findings by severity, open disputes, defers.

The board says where the cascade stands. It never says "clean": that is the verdict's word.

## 2. The intermediate cascade report

At the end of a session, at an interruption, at the end of a wave. A message, not a document.

```markdown
Cascade review of <project> — <date> — wave <n>

Board
<the output of `status`, unedited>

Wave ledger
| Wave | security | quality | design | docs | code | Opened | Fixed | Accepted | Clean waves in a row | Convergence |
|---|---|---|---|---|---|---|---|---|---|---|
| <n> | <FULL / PARTIAL COVERAGE> | <…> | <…> | <…> | <…> | <n> | <n> | <n> | <n> | <same root cause after its fix: yes — wave stopped / no> |

Done since the last report
- <what> — when — which specialist (the worker and its run)

Findings of the period
- New: <n> (P0 a / P1 b / P2 c / P3 d); the P0 and P1 by title
- Closed: <n> refuted · <n> fixed (the commits) · <n> risk accepted (by whom)
- Disputes: <n> open, <n> settled

Verification
- Runs closed <n>; refused <n>, by refusal code
- Analyzers of wave <n>: green <n>, red <n>
- Looks by evidence origin: instrument <n> / reported <n>

Price
- Spend of the period <n> tokens; of the cascade so far <n>; against the corridor printed at step one

Waiting for the owner
- <one decision per line, each with a recommendation> — or: nothing

Next — the exact resume point
- Open runs: <ids>. `status`, then `open --resume <id>` or `close --run <id>`
- Cells without three looks: <zones>
```

## 3. The final cascade report

A consolidated document: the template `tpl-report-full.md` of skill `report-forms`, the container of a stage acceptance, under the rules of instruction `report-forms`. The verdict is written into it exactly as `verdict` printed it.

1. **Verdict.** The output of `verdict`, verbatim, with its heading `TRIAL — not a releasing verdict`. The pin, the date, the head of the ledger's chain. No verdict was reached: the report says so in its first line, with every reason the instrument printed.
2. **Perimeter.** Zones, files, lines; each excluded class with its file count; the packs; the hash of the rules file.
3. **Coverage.** The board; looks by evidence origin — in step 1 `instrument 0 / reported N`.
4. **Findings.** Totals by severity; closures by outcome — `refuted`, `fixed`, `risk_accepted`. Every P0 to P2 finding: id, title, zone, class, outcome; the commit of a fix; the authority of an acceptance.
5. **Wave ledger.** The table of section 2, one row per wave of the cascade: the per-leg verdicts, findings opened / fixed / accepted, the clean-wave counter, the convergence status — and the termination line: how many consecutive clean waves stand against the floor of two. Counters are derived from the ledger and the runs, never hand-typed.
6. **Accepted risks.** The list of section 4. An accepted P0 or P1 stands first.
7. **Disputes.** Each one, its settlement and its reference.
8. **Proof.** The analyzer probes of the last wave, with the versions; the harvested probes; the probes the Tech Lead ran by hand after the fix round.
9. **Price.** Measured, against the corridor printed at step one.
10. **What the verdict does not mean.** The trust model (`method.md`, section 4): the instrument does not prove that reading happened; every look is of one model family; a probe result is the leg's word in step 1.
11. **Next.** The verdict holds for the pin. Later commits pass the slice cascade; before a release cut, `diff --to <release commit>` and `verdict` are repeated.

## 4. The list of accepted risks

For the owner, in every report and in full in the final one. One line per finding closed as `risk_accepted`; `decisions` prints the register.

```markdown
Accepted risks — cascade review of <project> — <date>
Every P2 and above is listed; an accepted P3 is in the register of the ledger.

| Id | Title | Severity | Accepted by | On the evidence of | Accepted on |
|---|---|---|---|---|---|
| F-7 | <title> | P2 | owner | <the owner's word: date, reference> | <date> |
```

- Who may accept, by severity: P0 and P1 — the owner only; P2 — the owner or the Architectural Committee; P3 — the Tech Lead or a higher authority. Security class has a dedicated allocation (CR-091 D7): a security-P0 `risk_accepted` is the owner or the Architectural Committee only; a security-P1 one is the Tech Lead with a recorded reason plus owner notification in the report.
- Every line carries its evidence reference: the word of the owner, or the record of the committee. An acceptance without one is not an acceptance; `decisions` refuses it (`AUTHORITY`).
- A risk is accepted for the pin it was accepted at. At the next lap the list is read again: each line is kept, fixed, or closed.

<!-- gcw-cascade:notes -->
Implementer notes for the author of the brief renderer and of the `close` parser. Never rendered into a brief. Everything from the top of the file to the line `<!-- gcw-cascade:brief -->` is a note; the part after it is the brief input, measured against a cap of 600 tokens (2,208 bytes).

**Block grammar of `findings.md`.**

1. A block starts at a line matching `^#{2,6} F-([0-9]+)\s*$`; the capture is the local id. A heading with trailing text is not a block start (the parser anchors the end of the line the same way). The block runs to the next block start or to the end of the file.
2. Inside a block a field line matches `^([a-z_]+): (.*)$` at column 0 with a label from the closed list: `severity`, `title`, `zone`, `file`, `line`, `class`, `mechanism`, `scenario`, `proof`, `confidence`, `fix`, `same_pattern_elsewhere`, `duplicate`. The value is the rest of that line plus every following line up to the next field line or block start; continuation lines are stripped and joined with one space; blank lines inside a value are dropped. Any other line continues the value.
3. Every field is required exactly once, in the order of the template. A missing or repeated field: `FINDING-MALFORMED` (the local id and the label are printed). `title` is one line of at most 200 characters.
4. Scalars: `severity` is `P0`, `P1`, `P2` or `P3`; `line` matches `^[0-9]+$` and is above zero; the first word of `confidence` is `high`, `medium` or `low`; `class` is a catalogue id or `none`; `zone` is a zone id or `outside-pack`; `file` matches `^[A-Za-z0-9._/-]+$` with no `..` segment, no leading slash and no leading `./`. Anything else: `FINDING-MALFORMED`.
5. Tolerance: the parser strips one layer of surrounding backticks or double asterisks from a scalar value.
6. Citation: `file` exists at the pin and `line` is not past the end of the file, else `CITATION-INVALID` (the local id is printed). A refused finding is never dropped: the run stays open until the finding is corrected.
7. Zone: the instrument derives it from `file` and the zone table and records it in `finding_opened`. The written `zone` must equal it; `outside-pack` is right only when the derived zone is not in the run's pack. A difference: `FINDING-MALFORMED`.
8. Ledger id: assigned by the instrument as the next free `F-n`; `close` prints the mapping `F-<ledger> <- <run-id> F-<local>`. Local ids are unique within one run (a repeat is `FINDING-MALFORMED`) and need not be consecutive. The brief gives a resumed run its first free number (`FINDING_NEXT` in `leg-brief.md`).
9. Text outside blocks is not parsed and never creates a finding. The count in the verdict line of `report.md` is what makes a lost block visible (`REPORT-INCONSISTENT`, see `report-format.md`).
10. `close --abort`: every block that parses and cites the pin is opened; each block that does not is printed with its local id and is not opened.

**Outcomes.** A finding ends in one of three closures. Each is recorded by the Tech Lead with `decisions`, each is a live closure for verdict condition C4, and no code path from `close` writes one.

**Closure states, exhaustive (owner directive 2026-12-04).** A finding closes ONLY by a fix with its evidence (`fixed`), by a ratified accepted decision (`risk_accepted`, the authority its severity allows — owner-visible), or it was false (`refuted`). «deferred to a task» is not a closure state, and neither is «left for later» or «moved to the backlog»: an item pushed to a task queue stays an open finding, and the wave it was found in is not clean while it stands (verdict condition C4). «Needs verification» is open.

- `refuted`: it was false. Proof by a run or an exact citation. `decisions --refute F-n --evidence TEXT`.
- `fixed`: it was true. `decisions --fix F-n --commit SHA --evidence TEXT`. The instrument checks that the commit exists in the reviewed repository and is an ancestor of the current pin; otherwise `FIX-NOT-IN-PIN` and nothing is written — and a `--commit` that is not a commit of the repository is `FIX-NOT-A-COMMIT`. The evidence is the PoC red before the fix and green after it, and the mutation table. The looks of the changed zone were reset by the file change and are earned again at the new pin.
- `risk_accepted`: it is true and stays. `decisions --accept F-n --authority owner|archcom|tech-lead --evidence TEXT`. Authority by severity: P0 and P1, owner only; P2, owner or Architectural Committee; P3, the Tech Lead or a higher authority. Security class has a dedicated allocation (CR-091 D7): security-P0 closes only at owner|archcom, security-P1 at the Tech Lead with a recorded reason and owner notification. Text-carried until the instrument's `--accept` gains the class dimension (seeded in GCW/P9): the `decisions` validator stays fail-closed on the severity keying, it does not mint unauthorized authority.

The verdict and the reports print the three outcomes separately. The register of decided items in a later brief carries the outcome of each row.

**Recorded fields.** `finding_opened` carries `severity`, `title`, `class`, `same_pattern_elsewhere`, `proof` and `confidence` as reported values, as in the example of design 4.1. `mechanism`, `scenario`, `fix` and `duplicate` stay in the raw file under `runs/<run-id>/`.
<!-- gcw-cascade:brief -->

# Findings: the one format

Each finding is one block in `findings.md`, appended when found: labels lowercase, in this order. A value runs to the next label; indent a wrapped line by two spaces. Nothing outside a block is a finding.

```text
## F-1
severity: P1
title: A non-reading peer wedges every local Call
zone: ownwire
file: ownwire/conn.go
line: 88
class: DC-11
mechanism: The pong writer holds writeMu while parked in writeFull
scenario: A verified peer that stops reading wedges every call of the embedder
proof: probes/conn_block_test.go: red 3 of 3
confidence: high
fix: Bound the outbound direction; release parked writers
same_pattern_elsewhere: session.go:412, the grant write
duplicate: none; nearest is F-4
```

- `F-n`: in file order, from the first number your brief gives; the ledger id comes at `close`.
- `severity`: **P0** production-incident class (data loss, authentication bypass, crash of a healthy node); **P1** the default configuration is broken, or a cheap remote denial of service; **P2** a verified peer or a plausible operator mistake breaks a contract; **P3** a narrow defect, hygiene, a misleading document.
- `zone`: the zone id of `file`, or `outside-pack`.
- `file`, `line`: a path from the tree root and a line that exist at the pin.
- `class`: a catalogue id, or `none`.
- `mechanism`: what is wrong. `scenario`: the failure or attack, and who triggers it (peer, verified peer, operator, embedder).
- `proof`: quoted lines, or the probe and its output; for a citation the source that builds the value counts — standard library or dependency. "Dead", "unreachable" and "live" are reachability claims: they take a run.
- `confidence`: `high`, settled by a run or cited lines; `medium`; `low`, when `proof` names a probe still to run.
- `fix`: proposed, never applied.
- `same_pattern_elsewhere`: every site of the class sweep, or `none - searched: <how>`.
- `duplicate`: the nearest decided item, why it does not cover this, or `none`.

A malformed block or a citation missing at the pin: `close` refuses. A leg never closes a finding: the Tech Lead closes each one as `refuted`, `fixed` or `risk_accepted`. Disputes go in the report.

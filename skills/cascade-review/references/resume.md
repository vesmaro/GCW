# Resume: from the stop point to the next run

Resume, never restart (rule 8). The state of the cascade lives in the ledger, not in a conversation: a new session, a usage limit or a leg that crashed loses nothing that was written as it went. Derive the stop point from the instrument and ask nobody (CR-040). You never read a pack instead of a specialist.

## 1. The stop point, in this order

1. **The instrument runs.** `python3 -I -B <tool> --version`. It does not: a named stop. Without the instrument there is no verdict — the plugin is reinstalled, and no pack is read in the meantime.
2. **The pin.** `status`. When `HEAD` of the project is not the pin, nothing else is read first: the cascade moved, and step 4 says what a moved pin means.
3. **Open runs.** `status` prints them. For each run:
   - Its `report.md` ends with the terminator `<!-- gcw-cascade:end run=<run-id> -->`: the leg finished. `close --run <run-id>`.
   - No terminator: the leg was cut off. `open --resume <run-id>` continues it at the first zone without a row; `close --run <run-id> --abort` ends it and keeps the findings that parse. A resume needs a fresh `attest` — the new leg runs it first — or it is refused `NO-SHELL`.
   - A leg of the earlier session is still alive: end it before its run is resumed. Two legs never write one run directory.
4. **The worktrees.** `git -C <project> worktree list`. A `wt/cas-<run-id>` whose run is closed is removed from outside, with `git -C <project> worktree remove`; it is left alone while a process stands inside it.
5. **Open findings and disputes.** `decisions` lists them. Every open finding has one destination — the fix round, a refutation by a run, or an acceptance by its authority — and none is left unexplained. An open dispute is settled or taken to the owner.
6. **Defers and analyzers.** `status` prints live defers; `probe --wave <n>` shows whether every declared analyzer is green at the pin.

## 2. Continue

- Open runs: `open --resume <run-id>`, then dispatch the worker with the pointer prompt it prints.
- Cells without three looks: `open --wave <n> --pass {R,P,V} --leg <leg> --pack <pack> --model <name>`, then the pointer prompt.
- Open findings: one fix round (`fix-brief.md`), the integrator, the diff cascade — then step 3.

## 3. After the fix round: the new pin

1. `diff --to <new pin>`: the zones whose files changed lose their looks. `--reason "ZONE: why"` for each zone that emptied. Refused while a run is open (`RUNS-OPEN`).
2. `reopen --zone <zone> --reason "…" --from-finding F-n` for every zone of the lists "zones whose behaviour this fix may affect" whose files did not change: their files are the same, their behaviour is not.
3. `decisions --fix F-n --commit <sha> --evidence "…"` for each fixed finding. The commit must be an ancestor of the new pin (`FIX-NOT-IN-PIN`); the evidence is the PoC red before and green after, and the mutation table.
4. `probe --wave <n>`: every declared analyzer green at the new pin.
5. Run the harvested probes of the neighbouring zones by hand. A red one is a new finding.
6. The changed and the reopened zones are read again: three looks per kind per specialist. `verdict` says when it is enough — never the board by eye.

## 4. The word of the owner

The first `open` of a ledger refuses without `--consent REF`. The word the owner gave names what it covers: one pilot pack, or a lap. What it does not cover is priced again, as step one of the entry does, and asked again. A limit exhausted mid-pass is not a new word: the same word continues with `open --resume`.

## 5. The ledger is lost, or the machine changes

`init --restore <export dir>` installs a ledger from an export set. The set carries the rules file, so the restore is complete as it stands: the rules must hash to the value the exported ledger records (`RULES-MISMATCH` on a difference), and `--rules <file>` overrides the set's copy. `--backup-dir <dir>`, given at `init`, refreshes a copy after every `close`. Keep the state directory and the backup outside the container home: in a container the home is ambiguous, and `init` requires `--state` (`HOME-AMBIGUOUS`).

## 6. Never

- Read a pack yourself, or accept a reading a specialist did not write.
- Restart an interrupted pass: re-reading what was read is the cost the ledger exists to avoid.
- Resume a run in a worktree that was touched: `close` compares the tree with the pin, and any difference beyond the run's own probe files voids the run (`TREE-DIRTY`).
- Conclude "clean" from a board. Only `verdict`, exit code 0, is clean.
- Trust a handoff over the ledger: a handoff is a snapshot, and it is stale the moment it is read.

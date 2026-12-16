# Runbook: channel packs — release job steps 6d + 10 (sync-automation S2)

Status: **DRY-REGISTERED** — the stage runs only inside the GWS release
procedure (`release_job.sh` is not wired to any trigger), and its live half
fires only with the job's single `--attach-live` switch (P2). Enabling the
stage happens together with the attach contour, by one TL E2E verdict.
Before the first live run NOTHING is published by this stage.

Normative sources, in order:

- `drafts/sync-wave-gws-ds1-2026-12-15.md` — the gates P1..P10 (GWS
  position, ratified by the wave protocol D-S1);
- `drafts/sync-wave-protocol-2026-12-15.md` — the wave core + fix slice
  FC-7;
- `scripts/release/README.md` — the release contour this stage rides.

## What the stage does (and never does)

Steps 6d + 10 deliver the zcode and vscode channel packs of a release to
their marketplaces:

- **6d** (`build_channel_packs.sh`) — build + validate BOTH packs from the
  pinned commit, offline. The pack source is its own `git archive` cut (the
  release payload strips `plugins/*/skills` and `integrations/` — the FC-7
  finding), and the packs are built BY THE ENGINE IN THE CUT (same-commit
  rule, spec §9). Publishes nothing.
- **10** (`publish_channel_packs.py`) — FC-7 secret scan over the exact
  pack byte sets, then one commit + fast-forward push per marketplace
  (agent-plugins: the zcode instance under `plugins/gcw/zcode` + the gcw
  entry of the shared `marketplace.json`; vscode-plugins: the marketplace
  dist), then a byte-level verify against a fresh fetch with fail-loud
  verdicts `VERDICT[pack-zcode]` / `VERDICT[pack-vscode]`.

The stage NEVER:

- creates, edits or deletes a release object (CR-009/CR-020 monopoly — the
  object is GWS's; the stage only delivers an already-cut release into the
  distribution channel);
- force-pushes (P7: a denied or raced push refuses the run — re-fetch and
  re-run; the byte-equal no-op makes the repeat safe);
- publishes in fixture mode (a fixture has NO step 10 BY DESIGN);
- touches a foreign `marketplace.json` entry (P6 — asserted before the
  commit) or a non-gcw path of the marketplaces;
- publishes a release version that is not strictly greater than the
  published one (P8 — a backport release must not downgrade a channel;
  the pack surface of a backport is a separate GWS decision, executed by
  hand in the release report's train).

## Execution order (= the gates P1..P10, in the order they fire)

| # | Gate | Where | What the operator checks |
|---|---|---|---|
| P1 | Order: build early, publish strictly after step 9 | job structure | step 6d sits right after the digest manifest (offline); step 10 sits after `VERDICT[tag|publication|bytes]` and both post-verify gates — a pack leaves only when CR-020 (merge + tag + published object) is complete |
| P2 | One live switch | job flags | packs publish only under the same `--attach-live` as attach; without it the stage runs PLAN-ONLY (offline); fixture mode has no step 10 |
| P3 | Grammar gate before any push | S1 builder | both dists pass the S1 gates inside `build_dist` (layer 1 + layer 2) — an infected pack cannot reach step 10 |
| P4 | Derived version + idempotency | step 10 | the pack version is derived (`CHANGELOG` head == `$TAG`, checked as lockstep; there is NO second version input); a byte-equal repeat is no commit / no push |
| P5 | Verification verdicts | step 10 | `VERDICT[pack-zcode]`: remote `marketplace.json` gcw entry == builder fragment, entry version == release (SY-10-normalized), instance bytes == builder output; `VERDICT[pack-vscode]`: remote tree == fresh dist tree, `plugins/gcw/plugin.json` version == release. Any red kills the gate |
| P6 | Atomic bump, own entries only | step 10 | one commit per marketplace per release; only gcw entries change (value-level, asserted before the commit; the canonical `marketplace.json` dump form is byte-pinned against the live file) |
| P7 | Fast-forward only | step 10 | push failure = refuse + "re-fetch and re-run"; force is FORBIDDEN |
| P8 | Version monotonicity | step 10 | release version must be STRICTLY greater than the published gcw version; equal/lower refuses |
| P9 | Secrets | step 10 | FC-7 scans (pinned gitleaks, redacted) over the exact published byte sets BEFORE any push; no token in the stage (git credential helper); every refusal text is masked (`_mask`) |
| P10 | Landscape report | release report | the release report adds the marketplace surface: pack versions, marketplace commit SHAs, P5 verdicts; the train remains ONE train with ONE Specialist (CR-009) |

Prerequisites for a live run: the runner's git credentials may push to
`Korrnals/agent-plugins` and `Korrnals/vscode-plugins`; a git commit
identity on the runner (or `GCW_PLUGIN_COMMIT_NAME`/`GCW_PLUGIN_COMMIT_EMAIL`
— the shared contract of both channel publishes); PyYAML importable by the
job's `python3` (the builders refuse fail-closed without it); the pinned
gitleaks bootstrap (unchanged from step 4).

## Failure playbook (SY-08): «изданный релиз с красной ногой дистрибуции»

Qualification first: by P1 the packs move strictly AFTER the step 9
verdicts — if step 10 is red, the release OBJECT is already complete
(merge + tag + published object, CR-020) and consumers are in a safe state
(the marketplace serves the previous pack). This is **NOT a partially
published release and NOT a rollback reason**: rolling back the release
object would be a second release movement that breaks consumers for
cosmetics. It is a **published release with a red distribution leg**: the
release is not declared done in its distribution part until the leg is
green (honest reporting), and the release report says so.

**Escalation threshold: TWO consecutive red legs of the same stage.**
One red leg → diagnose, fix, re-run (a re-run is declared in the release
report). The second consecutive red of the same leg → STOP re-running,
escalate to the TL (the leg has a cause the pipeline cannot see —
credentials, a foreign hand on the marketplace, a policy divergence).

Rollback ruler — every rollback of a leg is a release movement, owner GWS
(CR-009):

- **push denied / remote moved** (P7 refusal): the consumer was NOT
  touched; re-fetch, re-run the stage. Idempotency (P4) makes the repeat
  a no-op or a clean fast-forward.
- **P5 verdict red after the push**: fail-closed; the release stays
  published; fix the cause and re-run (the publish half is a no-op, the
  verify half re-checks).
- **a WRONG pack got published** (defense in depth — the S1 gates make
  this technically improbable): GWS makes a `git revert` commit in the
  marketplace repo and re-publishes the corrected pack. Ordinary revert,
  NEVER force-push. The incident is recorded, and the release report
  marks the channel as re-published.

Report discipline while a leg is red — the owner-facing formula
(CR-011): **в чём проблема** (the leg, the verdict, the marketplace), **
что мешает** (the diagnosed cause: credentials / race / divergence / a
foreign commit), **что делать** (the concrete next action: re-fetch + re-run,
or escalation, or a revert + re-publish — with the owner-visible risk).
Two consecutive reds close the diagnosis and open the escalation.

## SY-07: re-sync note to the neighboring lines (FIRST autopublish only)

Precedent: c14c35b0; design §7. The installed-packs parity of the
**vscode-surface** and **mcp-fleet** lines shifted at the v2 merge 36c3456
and will shift again at the first autopublish: pack versions in both
marketplaces become release-train-driven (lockstep with `$TAG`), one
commit per release, only gcw entries.

Text to post to both lines (a memory card per line) BEFORE enabling the
stage live:

> [sync-automation → vscode-surface / mcp-fleet] Ступень 10 релизного
> поезда (channel packs) с этого релиза публикует паки каналов zcode и
> vscode при каждом релизе: версии записей в `marketplace.json`
> (agent-plugins) и в дисте vscode-plugins равны версии релиза
> (lockstep), один коммит на релиз «GCW vX.Y.Z marketplace
> distribution», трогаются только gcw-записи. Ваш паритет
> installed-packs, сдвинутый при v2-мерже 36c3456, сдвинется на первом
> автопублише. Сигнал дрейфа не меняется: равенство версий (борда S3
> сравнивает версии). Если линия держит собственную копию версии пака —
> ре-синк по факту первого автопублиша; дальше версия пака = версия
> релиза без ручных бампов.

## Registry upkeep (SY-01) and the version form (SY-10)

- **SY-01 — MCP-carrier registry** (`MCP_CARRIER_REGISTRY` in
  `installer/zcode_plugin_build.py`, pinned fact-base with provenance): a
  carrier change (new plugin carrying an MCP server, renamed server) is
  updated in the wave/review that changes the referenced canon set; the
  conversion table `_MCP_PLUGIN_PREFIXES` maps only the carriers the canon
  actually references, and the build refuses any unclassified grant
  (refuse-on-unclassified). The registry is module DATA — never a live
  marketplace read.
- **SY-10 — version normalization**: `normalize_version` in
  `installer/profiles/zcode_plugin.py` is the single `vX.Y.Z` ↔ `X.Y.Z`
  bridge (release tags carry `v`, marketplace entries do not). No step
  improvises the comparison; the function refuses anything that is not a
  numeric `X.Y.Z` (with or without one leading `v`).

## Files

| File | Role |
|---|---|
| `release_job.sh` | the orchestrator: step 6d (pack build) and step 10 (publish) wiring, the `--attach-live` switch |
| `build_channel_packs.sh` | step 6d: archive cut + build + validate both packs (offline) |
| `publish_channel_packs.py` | step 10: rebuild-compare, FC-7, publish + verify per channel, verdicts |
| `secret_scan.sh --gate-id` | the FC-7 scanner legs (the pinned step-4 bootstrap, renamed gates) |
| `installer/profiles/zcode_plugin.py` | the zcode pack publish/verify profile (P4..P8, SY-10) |
| `installer/zcode_plugin_build.py` | the S1 builder + the SY-01 carrier registry |

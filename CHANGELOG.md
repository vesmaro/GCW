# Changelog

All notable changes to this project will be documented in this file.

<!-- BASELINE MARKER
   v0.19.0 is the project's REFERENCE BASELINE ("эталонная версия") as
   designated by the owner on 2026-08-12. It is the known-good rollback
   target: if a future release breaks, roll back to this tag. Do not
   remove this marker unless a newer baseline is explicitly designated.
-->

## [Unreleased]

## [0.60.0] - 2026-12-30

### Added

- **Group-as-carrier instantiation — CR-092 (ArchCom 2026-12-30, owner group-delegation directive; ADR-0048; decision card `04a127b1`).** The leader's dispatch duty gets a legal runtime shape where the harness withholds `Agent` from in-process subagents (observed on the zcode-adapter): a fan-out leg rides the leader's L2 carrier session — mandatory at ≥2 leaves or an iteratively refined brief — while a single non-iterative slice may ride the TL carrier verbatim as a labeled relay. The `leader-sign:` closed transport dictionary extends to {`carrier:l2-*`, `subagent-of:*`, `relay:tl`} with the relay `rel=<link>` requirement and the one-channel-per-leg rule (a committee-decided value-domain amendment of the CR-089 frozen grammar per the co-verify precedent — field count stays eleven; freeze base moves to the wave merge sha, delta in the pin docstring). CR-046 cause 3/4 closure: `make probe-grants` (`scripts/probe_runtime_grants.py`) compares a live L3 instantiation's realized tool set against the declared profile and classifies the deviation against the expected harness state — once per wave start and per harness bump, the wave gate reads the probe card. Same dictionary carried by the org machine source comment, instruction `agent-org-structure` (new §Dispatch executability), skill `dev-self-check` (canonical + mirrors byte-synced), the two leader bodies (channel lines; harness-stripped `Grep` fallbacks re-pointed to text search), and the EN/RU org quality guides; the generated mapping block stays byte-fresh. Leaves still never dispatch (CR-088 anti-relay), no 4th org level; the vendor ask (nested dispatch, Glob/Grep restore) is a separate application the conditional canon wording survives; the catalog-side enumeration-lag remainder is routed to the model-manager lane. No version bump, no release movement — the train decides (GWS monopoly).

- **The release preflight runs the FULL pytest battery — pre-cut, in one home (owner directive 2026-12-30; ADR-0026 amendment; exit 5).** The pre-cut check (`scripts/release_preflight.py`, `make release-preflight`, pipeline step 1) gated only train refs + the two freshness gates, while the full suite ran exclusively in the cluster job's step 3 — i.e. AFTER a draft release object already existed, so a red tree could still be cut (the handoff tail «preflight is a single-branch pytest before the cut» closed here: no branch selection ran pre-cut at all — nothing did). The new `test_suite_gate` runs `pytest tests/ -q` — the whole suite, sequential per CR-016 (no xdist/-n/-x/-k), `cwd` pinned to the gated checkout, `PYTEST_CURRENT_TEST` scrubbed — under a wall-clock timeout (`--tests-timeout`, default 1800 s; `TESTS_TIMEOUT=` passthrough in the Makefile target); timeout, unrunnable runner and "no tests ran" are RED (exit 5, a new named code beside the freshness exit 4), the red tail prints with the CR-016 solo re-run directive, and ordering is cheapest-refutation-first per CR-079 (the battery runs after the refs short-circuits and both freshness gates). `--skip-tests` mirrors the documented exploratory-only skips — a cut never passes it; hermetic train tests in `tests/test_release_preflight.py` pass it explicitly. Inside the cluster job the battery executes in the job container (CR-036 holds for the job path; step 3 remains the contract-mapped re-run per the 8-step GWS §3 mapping — note added to `.ci/release-pipeline.yml`). Docs homes updated: ADR-0026 (append-only amendment), `make help`, `scripts/release/release_job.sh` step 1. Eight new pins: command-shape/timeout/fail-closed/rc-propagation units + red-battery-blocks / green-battery-passes / skip-escape / gate-ordering functionals. No version bump, no release movement — the train decides (GWS monopoly).

### Fixed

- **The vesma gate legs are now enumerable in the catalog (Q6, card `69316187` — closes the catalog-side enumeration-lag remainder routed in the CR-092 entry below).** The always-on memory gates run past the five W4 fragment tools — G0b reports on the G0a assembly (`vesma_usage_report`), the G1 recall carries a BOUNDED environment pre-flight (`vesma_awareness`), and named-role resume reads `vesma_agent_recall` — but no profile carried these singles, and both zcode channels materialize ONLY singles (wildcards are dropped, adapter-note-covered), so the legs were unexecutable in subagent output while the MCP wildcard was declared. Grants (scope rule in the `tool-profiles.yaml` header): `vesma_usage_report` + `vesma_awareness` on the 9 fragment profiles — exactly where the paired assemble/recall singles already stand, the loud-edit rule of the graph/memory sets; `vesma_agent_recall` on the two hub profiles (orchestrator, task-orchestrator) whose roles resume named lines of work. Deliberately untouched: worker/leaf profiles, `orchestrator-verify` (no agent pins it today), `model-curator` (its body carries no memory-duty anchor), and `vesma_ingest_url` (named only in the conditional tag contract — no gate commands a call, granting it would be speculation). Tool names verified against the committed snapshot `schemas/vesma-memory-tools.json`. The 9 touched budget caps re-derived with the sanctioned formula (`budget-suggest`: cap = ceil(1.2 × post-grant weight) — `tests/test_tool_budget_audit.py` pins that identity for EVERY profile); the pack-built tech-lead tools golden (`REAL_TECH_LEAD_TOOLS`) re-pinned to the new profile source order; `make docs-regen` refreshed the tool-profile-agent matrix (registry files kept byte-fresh). The installed zcode surface was re-anchored from the durable canonical repo root via the installer engine (`make install-zcode ZCODE_HOME=... ADOPT=1` — one-time UNCLAIMED-ROOT adoption of the bridge-era profile; 77 of 270 shipped files re-landed, added/removed = 0; pack-owned `vesma-*.instructions.md` untouched per the memory-handoff contract). No version bump, no release movement — the train decides (GWS monopoly).

- **The mirror publish-leg converges on ONE release object per tag (CR-090 fix wave, defects #6/#7, three red pod-attempts of job `gcw-mirror-v0.59.0`).** GitHub's `GET /repos/{repo}/releases/tags/{tag}` never serves a DRAFT (404 even to the owner with push), so the live `--pre-flip` verdict leg could never pass, and `mirror_release.ensure_release_draft` — blind on that 404 — POSTed a fresh draft on every retry: the public mirror carried three orphan drafts (ids `502991445`/`502993573`/`502995282`) while attach wrote one object, its post-upload check read another (list order is not a contract) and the flip targeted a third. The draft-visibility doctrine first recorded in `attach_release_assets.fetch_release` (2026-12-05) is now single-sourced as `release_assets.resolve_release_by_tag`: tags-endpoint 200 = published truth, the releases list sees drafts, >1 object for a tag refuses by id (*sanitize before rerun*, never `matches[0]`), and `want_draft` turns a published-only hit into the resume signal. All three actors (`attach_release_assets.fetch_release`, `ensure_release_draft`, `post_tag_verdicts.verdict_public_object`) resolve through it, and the id `ensure` resolved threads as `--release-id` into ATTACH and VERDICTS (a tag_name mismatch on that object refuses) — write/check/flip cannot land apart. Tests: attach `--self-test` gained the duplicate/doublet/release-id fixtures; `tests/test_mirror_reconcile.py` pins reuse-instead-of-duplicate, the draft-visible pre-flip verdict, the command-builder threading, and the full fake-GitHub e2e now serves GitHub's real endpoint semantics. No version bump, no release movement — the train decides (GWS monopoly).

- **The digest manifest `created_at` pins the release epoch (defect #8, GATE 6 reproducibility).** `build_manifest` stamped wall-clock time, so two builds of one payload+zip differed (the v0.59.0 zip sha `1e84e3b0…` was byte-identical while the manifest was not) — retry attaches read REPLACE "digest differs" on the manifest asset and the frozen digest manifest gate lost repeatability. `created_at` is now a parameter (default `now` stays back-compatible) pinned by the callers to the SAME epoch the zip's fixed mtime uses — the commit date via `resolve_zip_epoch`, with `--source-date-epoch` forwarded end to end (`generate_digest_manifest.py`, `build_release_assets.sh`, `rehearse_digest_contour.py`). Contract `gcw.digest-manifest/1` is MAJOR-compatible: the field keeps its ISO-8601 format; `schemas/digest-manifest-v1.md` and the machine schema describe the stamp as the release epoch pinned for reproducibility. Regression test: two `build_manifest` renders at different monkeypatched clocks with one pinned `created_at` are byte-for-byte equal.

- **The mirror runner waits on JOB conditions, not on one captured pod (defect #9).** `scripts/ci/run_mirror_cluster.sh` captured a single pod right after apply and polled its phase with `|| echo Pending` swallowing every error — when the captured pod belonged to a DELETED same-name job still Terminating, the wait spun to Timeout and wrote a false status (live case: pods Failed at 20:33Z, the runner hung >50 min, the status ConfigMap stayed stale from 20:19Z). Both wait cycles (pre-cut plan and delivery) now poll `.status.conditions[Complete|Failed]`, re-resolve the pod by label on every log read, abort after 5 consecutive kubectl errors with a named `cluster unreachable`, and before the delivery apply wait out a same-name job that is still being deleted — or REFUSE with the explicit delete word. `.ci/mirror-pipeline.yml` carries the wait contract (`status.runner_wait`); structural test pins replace the one-pod pattern in `tests/test_mirror_reconcile.py`.

- **Delivery converges over already-written refs (R5, defect #10; L1 amendment 2026-12-30).** The v0.59.0 genesis run wrote the mirror's git side — `vesmaro/GCW` main `1c6212e9`, annotated tag `v0.59.0` `fa54eb34` naming source-commit `4ac21460` — before the red object leg; a rerun from an empty state would render a second snapshot whose push dies non-ff / tag-clash (public tags are never moved, CR-078). `mirror_release` now probes the mirror tag before adopting a fresh build: fetched by an explicit `--no-tags` refspec into a scratch ref, validated (annotated, source-commit matches this release, labeled tree byte-equal to the freshly gated snapshot tree — a green past build is not transitive, so gates (a)–(d) and both secret scans are re-paid locally), then ADOPTED — the publish leg writes no git refs at all and runs only the object legs; foreign content under the tag is a named refusal with zero writes. Real-git fixtures + bare mirror pin all three outcomes in `tests/test_mirror_reconcile.py`.

- **Delivery tools run from the carrier ref pinned in the bundle (defect #11, contour deadlock).** The v0.59.0 genesis reruns died again AFTER #149, with the root cause OUTSIDE it: the job generator was self-contradictory — `build_script` clones the private carrier and runs tools from the clone, while `publish_script` checked out `refs/heads/public/main` (the SNAPSHOT tree) and executed `scripts/release/*` from it, so a tag cut before the fix wave ran pre-fix code (a `post_tag_verdicts.py:210` traceback for a tags-endpoint call that no longer exists on `e452fcf4`) — a green publish leg was unreachable by construction, no matter how many times main was fixed. Per the L1 decision: delivery tooling of BOTH legs now runs from one pinned private carrier ref — `do_build` aliases the build clone's HEAD as `refs/heads/tools/main`, ships it inside `pub-refs.bundle`, pins `tools_ref`/`tools_oid` into `state.json`; the rendered publish container fetches that ref, checks it out (never `public/main`) and runs the same commands; `do_publish` refuses before any write if its own HEAD is not the pinned oid. The PUBLISHED content remains the snapshot tree — only the tools move; the read secret still never enters the publish container (K5 holds; private history arrives as inert objects via the bundle). Pins in `tests/test_mirror_reconcile.py`: the checkout/bundle/state roundtrip, build/publish/plan tools-source parity, the dead `checkout refs/heads/public/main` path absent, and both carrier-guard outcomes; `.ci/mirror-pipeline.yml` carries the contract line. Note for SRE: the CronJob's `mirror-reconcile-script` ConfigMap must be re-applied after this merges — the poller renders the job manifest from it.

- **VERDICT[publication] resolves through the single draft-visible resolver (defect #6 tail; triage card `43137780`, never-merged probe-form sketch `342c1530`).** #149 migrated the mirror pre-flip leg to `release_assets.resolve_release_by_tag`, but the PRIVATE publication leg of the post-tag probe still read `/releases/tags/{tag}` through its own urllib opener — and GitHub answers 404 there while only a draft exists, so a not-yet-flipped object died as an unnamed `HTTPError` traceback instead of the CR-076 verdict line (the "is a draft" message could never print, and the leg was un-stubbable in fixtures). The leg now resolves through the single resolver with `want_draft=True`: draft / absent / duplicate are each a named, fail-closed verdict line; the probe's private HTTP layer is deleted (all release-object reads ride the `release_assets` seam); the doctrine block in `release_assets.py` now names this actor and pins the boundary of the direct tags-endpoint reads that remain BY CONTRACT published-only (`mirror_release.private_precheck` K2 gate, `fetch_previous_manifest_bytes` chain hop, the CI poller's anonymous public scan). Pins in `tests/test_mirror_reconcile.py`: the four-outcome resolution test (draft FAIL, absent FAIL, duplicate FAIL by ids, published PASS, no traceback) and a structural no-urllib probe test. No version bump, no release movement — the train decides (GWS monopoly).

- terminal-safety: kubectl secret enumeration masked at the pattern level (repeat incident 047d2d6a, cause-4 pin test).

## [0.59.1] - 2026-12-29

### Fixed

- **Mirror pods carry an explicit git identity (CR-090 carriers).** The first live pre-cut plan run (v0.59.0, defect `cc5e010e`) died in ~26s: `git commit-tree` inside the cluster pod had no committer identity (`unable to auto-detect email address`), so the snapshot leg refused before any gate ran. Both entrances now pin the identity — the plan pod spec (`scripts/ci/run_mirror_cluster.sh`) and the delivery-job render (`scripts/ci/mirror_reconcile.py`) — plus the third implicit call-site in `scripts/public_mirror.py`; snapshot committer is `Korrnals <Korrnals@users.noreply.github.com>`, matching every prior mirror snapshot. Regression coverage runs git **without config** (bare-environment tests in `tests/test_mirror_reconcile.py`, `tests/test_public_mirror.py`). Content trees are unchanged by the fix — identity touches only committer metadata, so already-cut release tags keep their verified served trees.
- **Mirror CronJob manifest decodes under the strict API decoder.** `scripts/ci/mirror-reconcile-cronjob.yaml` used `config.configMapName`, which the cluster's strict decoder rejects (the live namespace had been deployed with the corrected form; the repo now matches). `docs/en|ru/public-mirror.md` document the plan-gate entrance explicitly: the pre-cut plan is a direct runner entry (`scripts/ci/run_mirror_cluster.sh --plan --commit <sha> --chain-prev <tag|NO-CHAIN>`), not a `make mirror-release` mode (PR #143, finding `ecaf1791`).
- **Mirror poller reaches the real lag.** The reconcile poller's retro-scan stopped at the first historical artifact below the mirror tip, masking genuine drift; it now skips-and-continues to the real comparison (PR #142). The carrier stays dry-registered — CronJob suspended until the E2E green run, the owner's credential rotation and the TL E2E verdict.
- **argv shield v3 closes the distrobox/podman env cmdline class (handoff hysteria).** Credentials harvested through container-enter paths surfaced verbatim in child `/proc/<pid>/cmdline` — the exposure mechanism behind the `406c4cfe` incident class. V3 routes private credential env through a dedicated env-file instead of argv (merged short `-e` handling), pins the composer to builtin-only blocks and pins the exec exit-code contract; `scripts/secrets_boundary` additionally gains per-file source harvesting from `~/.secrets` (one secret per file) so consumers read files rather than env dumps. Battery on the merged tree: 147/0 (`tests/test_argv_shield.py`, `tests/test_secrets_boundary.py`), `make verify` rc=0 (PR #144).

## [0.59.0] - 2026-12-29

### Added

- **Pre-cut mirror gate (GWS diagnosis via L1 2026-12-29).** The release cut is preconditioned by a full `public-plan` on the own cluster in the clean single-branch clone shape (`scripts/ci/run_mirror_cluster.sh --plan`, job `gcw-mirror-plan-<sha>`, publishes nothing): gate (c) must be green where a public user reads it — a red plan blocks tag+object, so a release can no longer be published onto an unrealistically-green tree; the delivery leg refuses every write act — and with it the dispatch — without the recorded clone-gated build. Acceptance checks reading git refs belong to that clean clone (the reservation gap closed by `22561dd` (v0.58.1) after the TL board verdict `40a819cc`).
- **Automatic public-mirror sync as a blocking part of release closure — line C of the owner directive 2026-12-29 (board `7a277c01`; ArchCom 2026-12-29 verdict ACCEPT, vesma `90d6dc40`/`4476d45e`; ADR-0046; canon CR-090)** — once enabled, the moment a private release object goes PUBLISHED on `Korrnals/GCW`, the public mirror `vesmaro/GCW` (the source the plugin hub and the public installer channel read) delivers it without a human in the loop — every carrier of the chain ships dry-registered and the flip is a named TL E2E verdict: a cluster CronJob poller (own k3s, CR-033), a blocking step registered in `.ci/release-pipeline.yml` (activates with the pipeline's own enablement), and `make mirror-release TAG=vX.Y.Z` all converge on one deterministic, lock-named job (`gcw-mirror-<tag>`) that runs the four mirror gates on the cluster (the full-suite leg per CR-036), pushes the snapshot branch and tag fast-forward-only (tags never move, CR-078), builds the three assets from the snapshot commit, creates the public release object (draft → attach → verdicts → flip), then closes the hub last mile — the notify-hub dispatch and VERDICT[hub-train] on the shared marketplace entry (owner scope 2026-12-29: «reached the user» = mirror synced+verified AND hub shows the version; the entry itself is published by the channel-packs stage of the release procedure (`release_job.sh` step 10 / `publish_channel_packs.py`)) — refusing loudly on any red. Failure is visible by contract (status ConfigMap + kept failed jobs + named verdicts; the drift-board reader is a follow-up card) and leaves the release OPEN — «released, not delivered» — the defect class that stranded the mirror at v0.56.1 during v0.57.0/v0.58.0 (lesson `78e9479f`) cannot recur silently. New: `scripts/release/mirror_release.py` (thin orchestrator), `scripts/ci/mirror_reconcile.py` + `scripts/ci/mirror-reconcile-cronjob.yaml` (poller, dry-registered until the TL E2E verdict), `scripts/ci/run_mirror_cluster.sh`, `.ci/mirror-pipeline.yml`, `.ci/mirror-release-authors.txt`; `public_mirror.py` gains a `push` subcommand (phase-split publish leg) and GIT_ASKPASS push authentication (the token leaves `/proc/<pid>/cmdline`; the allowlist copy in the export is scanned for class-(a) needles); `post_tag_verdicts.py` gains `--legs` + VERDICT[mirror-tag]/[public-object] and the fixed `artifacts.zip_sha256` key read (board `342c1530`); `installer/upstream_watch.py` GCW_JTM_DEV_REPO default is machine-neutral (the published allowlist no longer quotes a host path).
- **Review panel under the org structure — CR-091 (ArchCom 2026-12-29 line D, owner review-process directive; ADR-0047)** — the CR-053/CR-056 review cast is redistributed over the CR-089 group gate inside the CR-022 triggers, not a new layer: a domain verdict from a non-author language peer (mechanical peer ladder), a group-leader veto with no sole accept, the code-review leg re-read as Process/Critic (component name and routing unchanged), mandatory advisory seats on seam and two-hand slices, Security always-on without a size threshold, and a machine-readable `review:` composition in the org source — join tests, a generated panel table and a drift leg included; the evidence-pack grammar, the `--leg` whole-project enum and the CR-054 two-clean-wave floor are untouched.

### Fixed

- `post_tag_verdicts.py` read the zip digest from the top-level manifest key while the frozen schema `gcw.digest-manifest/1` names it at `artifacts.zip_sha256` — the bytes verdict died with a KeyError on real manifests (board `342c1530`); a legacy top-level shape now refuses with a named message instead of a crash.
- Mirror-leg fetches ran without `--no-tags`, so git's automatic tag-following STORED the mirror's snapshot tags under `refs/tags/*` of whatever repository the probe ran in — the stray `v2.0.0`/`v3.0.0` refs in the developer's shared store (worktrees share one refs store) survived the earlier cwd hardening precisely because of this; every fetch on the mirror leg (probe, poller manifest, plan runner) now pins `--no-tags`, a regression test proves a PASS verdict leaves zero refs, and the mirror test modules run under an ambient ref-snapshot guard (a new ref = named failure + cleanup).

## [0.58.2] - 2026-12-29

### Fixed

- **dev-self-check golden locator accepts the fence language tag** (`tests/test_dev_selfcheck.py::test_skill_golden_field_sequence`) — the MD040 markdown-lint remediation (`2b96a751`) gave the example fence in the `dev-self-check` skill golden a language tag (`text`) while the test's golden locator still matched the bare fence, so the check asserted `None`; the failure was invisible to the multi-ref dev tree and reproduced deterministically at the public-mirror gate (c) in a clean single-branch clone, blocking the mirror chain sync. The locator now accepts an optional language tag; the golden-content assertion itself is unchanged (no weakening — the same fields must still resolve). (`test-change: expect-changed | cause: B:commit:2b96a751 | verdict: board:2333f248`)

## [0.58.1] - 2026-12-29

### Added

- **User-facing agent-organization documentation section (EN+RU)** — the org backbone lands as browsable docs, not only machine sources: `docs/en/org-structure.md` with the `docs/en/org-structure/` pages (`groups.md`, `roster.md`, `quality.md`, `triggers.md`) and the Russian mirrors `docs/ru/org-structure.md` + `docs/ru/org-structure/` — the department → division → group picture, the ten language-developer leaves plus `fullstack-integrator` roster, the executor → group-leader → Tech Lead quality chain (the CR-088/CR-089 surfaces), and the roster governance triggers with their return conditions. Pointer lines wired into `README.md` / `README.ru.md`, `docs/*/getting-started.md`, `docs/*/usage.md` and `docs/*/agents/README.md`.

### Fixed

- **Release mirror-gate (c) self-sufficiency in single-branch clones** (`tests/test_report_forms_bundle.py`) — the registry-numbering continuity check asserted exact equality between the seen CR numbers and `DOCUMENTED_GAPS`, which cannot hold in a single-branch tree (a mirror snapshot — precisely the gate (c) condition): CR-085 is spent only on an unmerged sibling ref, so a mirror clone sees the hole and failed deterministically, blocking the v0.57.0/v0.58.0 mirror chain sync. The check is now missing-side continuity (`missing ⊆ DOCUMENTED_GAPS`) and CR-085 enters `DOCUMENTED_GAPS` as a reservation hole per ADR-0040 §A.6 — legal in both tree shapes (the union across refs sees it spent, the mirror clone sees the documented gap); the anti-rot guard (a wave removes its entry when its record lands) is unchanged. (`test-change: expect-changed | cause: B:ADR-0040 §A.6 | verdict: board:4250e554`)

## [0.58.0] - 2026-12-29

### Added

- **Developer org backbone & group accountability — line B of the owner directive 2026-12-28 (issue #134; ArchCom 2026-12-28 verdict ACCEPT B1–B4, vesma `85360937`; ADR-0045; canon CR-088)** — the org staffing structure (department → division → group) becomes the PRIMARY backbone of the agent organization; the CR-084 session levels (L0–L3) are the runtime transport fitted INTO it, with the role↔level↔runtime mapping as a generated artifact, not prose: instruction `agent-org-structure` (hub mirror + machine source `org-structure.yaml` in the repo root; `scripts/gen_org_mapping.py --check` wired as a `make verify` leg) + `tests/test_org_structure.py` executability pins. Four language-developer leaves land — `python-developer`, `ts-developer`, `go-developer`, `rust-developer` (root canon + plugin mirrors; tier-2 workers, not user-invocable; extra-expertise of the target language with a library/doc/version freshness duty, cross-language seam literacy, and the uniform perfect-mastery clause for the auxiliary markup/config languages; `model_tier: strong-coding`, `tool_profile: implementer-backend` — the leaf profile carries NO `agent` grant, which is the mechanical anti-relay: an executor cannot spawn sub-chains) — dispatched by their group leaders via `runSubagent` only; NO a2a cards were added on purpose (`scripts/generate_a2a_cards.py` skips non-user-invocable workers; a leader-as-L2-carrier dispatches leaves in-process, not over A2A — cards would be signatures without a channel, flipping `user-invocable: true` is the trigger that regenerates them). Group leadership: both backend and frontend group leaders (Senior System Engineer, Senior Frontend Developer) gain a `## Group Leadership` charter section — invoke/organize/task the leaves, verify the executor evidence at own level, guarantee clean code BEFORE the upper review, report to the Tech Lead; the SSE was re-pinned `implementer-backend` → `implementer` solely for the `agent` dispatch grant (the old profile made the delegation duty mechanically impossible on the zcode channel); personal implementation stays for architecture-critical paths and spikes. ts-developer is single-owner (frontend group) with the backend group borrowing by task surface, not via a Tech Lead relay (routing rule of CR-088: one downward dispatch per org level; status travels upward as the leader's reporting duty, not as new dispatch hops).

- **Pre-review self-check gate — skill `dev-self-check` (canon CR-089, class P with the machine bearer = the evidence-pack grammar test; GCW/P8 probe candidate R-11; line B of the owner directive 2026-12-28, ADR-0045)** — the accountability chain executor self-check → group-leader sign-off → TL acceptance is now procedural: the executor pass (elementary-error checklist — dead code, unused imports, copy-paste drift, off-by-one, null/error paths, naming, stubs on the critical path, debug leftovers — then the per-language toolchain via `stack-profile`: ruff/mypy/pytest, eslint/tsc/prettier, golangci-lint/vet, clippy/fmt; green-by-fix, never weakening a check; an evidence pack — commands + outputs + diffs — in the handoff report) and the leader gate (evidence-pack completeness + risk-hotspot spot-reads; a missing pack REFUSES the handoff instead of being reviewed around). Cascade integration: `code-review-core` and `cascade-review` hooks return a diff WITHOUT the evidence pack unreviewed (finding class `gate-evasion`), and the trivial-finding rate / pre-gate escape rate join the wave metrics. The test-integrity (CR-087, line A) markers are referenced by pointer only — single-source discipline; the reference resolved with line A landing (`3dd76955`, v0.57.0); the pointer guard is green since the P4 rebase.
- **test-integrity integration into the org structure — line B phase P7 (owner addendum 2026-12-29; issue #134; ADR-0045 amendment trail)** — wires the CR-087 marker discipline INTO the group model instead of running a parallel process: the leader gate pre-verifies the executor `test-change:` marker set (the two-sided flag list stays the leaf's duty; the leader pre-checks and carries the set upward into the TL handoff), the batched verdict remains exclusively the Tech Lead's, and the QA-concur triggers stay cited by reference — canonical home skill `test-integrity`, never mirrored. The four language-developer leaves gained per-language `shows-red-on-mutation:` proof forms (ruff/mypy·pytest, eslint/tsc, go vet/test, cargo test) as the mutation-line shape of their evidence packs, with the leader spot-checking the lines instead of re-running them. `test-integrity` promoted to the shared canon: `skills-canonical/test-integrity.SKILL.md` + consumer legs `gcw-engineering` + `gcw-frontend`; the `gcw-qa` carrier unchanged (measured from source: 28 canonical flat files == 28 sync-map entries, 322 declared skill legs across 26 manifests). P7 pack decisions locked per the ArchCom addendum: NO separate flagged-set field in the evidence pack (the flags ride the `test-change:` lines) and NO duplicate check keys — one fact, one source. Catalog numbers moved accordingly: VG-12 dup-names 25→26 (the `test-integrity` name now lives in 4 distinct plugins; moved in `scripts/gcw_ci_gates.py`, the `installer/verify.py` lane-A constant and the phase-0 baseline corpus (`docs/references/baseline-corpus-2026-11-16.json`) `moved` field, precedent 2026-12-10 ECC twinning), VG-11 legacy unchanged at 221 (the promoted component is passported, outside the legacy counter), unique skills 129; the team-directory dated counters gained the canonical/declared pair (28 / 322) with the `skills/` twin and all plugin mirrors re-synced (`sync --check` 0 drift); `gcw.lock` and the canon manifest re-pin are the wave-close step.

- **P8 language roster & seam layer — six leaves, the fullstack-integrator and four org groups (owner directive 2026-12-29, vesma `84cc22dd`; ArchCom entry recommendation `cf4e3c0e`; contract `ee1cb5cc`; ADR-0045 amendment; issue #134 line B phase P8)** — the demand-driven roster extends the language-developer pack from four to ten: `c-developer`, `cpp-developer`, `csharp-developer`, `java-developer` (gcw-engineering) and `kotlin-developer`, `swift-developer` (gcw-frontend, interim mobile placement), all tier-2 leaves in the CR-088 shape: `model_tier: strong-coding` (uniform — under the v6 policy every non-flagship chain is identical, roster growth costs ZERO extra tokens today, CR-034; the tier stays the single price knob), `tool_profile: implementer-backend` (no `agent` — mechanical anti-relay), not user-invocable, no a2a cards (generator invariant). The org chart grows to FOUR groups (backend / frontend / mobile / systems) with 4x2 interim leadership: mobile and systems sign through the two existing senior leaders per the seam signing formula until a real demand triggers a dedicated lead (`mobile_lead_review` in `agent-org-structure`). New shared leaf `fullstack-integrator` — the division-wide cross-stack executor dispatched only by the leader of the seam SURFACE group (API / UI / mobile), deliberately on `implementer-backend` without `agent` (CR-088 anti-relay beats profile-reuse convenience — the AA veto of `implementer` for a leaf) and WITHOUT guarantee-signing rights: the guarantee stays with the surface-group leader (CR-089 formula), the integrator signs its seam handoff pack line only, deviations named, never a fabricated done; two-hand slices record the pair as
  a conditional `co-verify:` pack line — the co-verifier is never the author of
  the fix (CR-089). Frameworks become a machine surface: `frameworks.yaml` at the repo root renders `framework-map.md` sections into the passported `stack-profile` skill (`scripts/gen_framework_map.py --check` wired into `make verify`; generated-never-hand-maintained; adding sections moves NO component name, so VG-12 stays 26). Roster governance triggers recorded: `Roster collapse` (>80% body overlap), `dormant_language_collapse` (zero accepted slices two waves — row to the template list, name reserved), `liaison_per_group_escalation` (integrator bottlenecking one seam group two waves — fund a per-group liaison via the ADDITION TEMPLATE), `mobile_lead_review` (real mobile senior demand or a regressing mobile escape rate). `tests/test_p8_roster.py` pins executability (13 roles) and the roster invariants.

### Changed

- **P8 pin wave — counters and goldens 54→61 (catalog leg P8d, contract §2.5)** — ratchets moved in one atomic pass: `tests/test_hub_f2_pi_exclusions.py` (pi bridge oracle 54→61), `tests/test_gcw_plugins.py` completeness tables (WORKER_AGENTS: +c/cpp/csharp/fullstack-integrator/java in gcw-engineering, +kotlin/swift in gcw-frontend), TWINNED_SKILLS unchanged (no new shared names), `tests/test_zcode_plugin_build.py` (composition 61/129/9, canon-body count 61, golden plugin README/manifest/marketplace-entry strings EN+RU re-pinned 54→61 — departments 21 and skills 129 unchanged), `tests/test_vscode_plugin_build.py` real-canon pins (model pins dropped=61, tools lists remapped=61, delegation bodies adapted 13→20: +6 leaves + integrator on implementer-backend without `agent` — measured by a real build.sh run, not arithmetic); `scripts/gcw_ci_gates.py` VG-11 legacy baseline 221→228 (measured: skills 126 / agents 56 / instructions 37 / prompts 9 — the seven new bodies are non-passported) with the `installer/verify.py` lane-A constant moved in lockstep (the two stay identical; the module docstring baseline note corrected 25→26 — P3 from the L1 receipt) and the phase-0 baseline corpus (`docs/references/baseline-corpus-2026-11-16.json`) `moved` chain extended; VG-12 dup-names unchanged at 26 (no new shared-skill names — framework-map is files inside `stack-profile`; carriers 479 remains inventory, not gated). README EN/RU feature rows 54→61 agents; the team-directory dated counters moved to 61 bodies (30 seniors + 31 workers) across the canonical, the `skills/` twin and all plugin mirrors (`sync --check` 0 drift); `integrations/pi/installed.json` +7 agent blocks (grouped by plugin), the `test-integrity` skill ledger row added with its four consumer legs, and the four P7-era leaf entries' skill arrays backfilled with `test-integrity` (their bodies gained the CR-087 marker references in P8); registry views, agent docs (integrator page + leader seam bullets), profile matrix and bundle matrix regenerated from source; `gcw.lock` re-resolved and `canon/manifest.json` sha re-armed on the P8 registry text at wave close.
- **Catalog & ratchet re-baseline for the dev-org wave (line B leg 3, issue #134)** — `models.yaml` v5→6: `role_defaults` gains `language_developer: strong-coding` (one advisory row covers the four leaves; the installer resolves the per-agent frontmatter tier) + a TIER-IDENTITY note recording that under the 2026-10-03 owner policy every non-flagship chain (strong / strong-coding / strong-writing / fast / cheap) resolves to the SAME model list — tiers are semantic role-class handles and the single point where a future price/capability split happens via `model_manager` swap/promote, never per-agent pins (CR-034 — money metric #1); tier comment lists updated; fallback chains untouched. `tool-profiles.yaml` v4: role_defaults rows for the four leaves (`implementer-backend`) and `senior-system-engineer: implementer` — NO profile content changed, `tool_budget_audit check` green with zero new caps, and the memory-fragment contract stays 15 roles × 9 profiles. Count ratchets 50→54: `tests/test_hub_f2_pi_exclusions.py` (pi bridge oracle), `tests/test_zcode_plugin_build.py` (build composition 54/129/9 + canon-body count + the golden plugin README/manifest/marketplace-entry strings re-pinned 50/127→54/129 in the same act, precedent 2026-12-23; the count settled on the named rebase onto line A (`3dd76955`, v0.57.0 — `test-integrity` + `dev-self-check` both in the canon, documented gaps re-swept)); `tests/test_vscode_plugin_build.py` real-canon pins (`model pins dropped=54`, `tools lists remapped=54`, `delegation bodies adapted=13`: +4 leaves without `agent`, −1 leader onto `implementer`); `scripts/gcw_ci_gates.py` VG-11 legacy baseline 216→221 (measured: skills 126 / agents 49 / instructions 37 / prompts 9 — the dev-self-check skill is hub-passported, outside the legacy counter) and VG-12 dup-names 24→25 (dev-self-check twinned in gcw-engineering + gcw-frontend; carriers 474, unique skills 129); `canon/manifest.json` sha256 pin re-armed on the registry carrying CR-088/CR-089 (and again on the rebase re-sweep). README EN/RU feature tables recounted from the tree (54 agents / 26 plugin manifests / 38 instruction files / 129 unique skills); the team-directory dated counters re-baselined to the same measurements (canonical + `skills/` twin + plugin mirrors via `make sync-shared-skills`); `integrations/pi/installed.json` +4 agent blocks and the `dev-self-check` skill ledger row; `gcw.lock` re-resolved at wave close (`--check` FRESH / VG-14 PASS).

## [0.57.0] - 2026-12-29

### Added

- **CR-087 test-integrity canon — no silent fitting of results to tests: the two-sided gate (power-reducing test-delta + src verification-logic neutralisation), the closed-vocabulary `test-change` trailer marker, the async batched TL verdict at handoff, and QA as accuser with a three-trigger concur** (owner directive 2026-12-28 — «подгонка результатов ПОД тесты… натуральное вредительство… не допускать НИВКОЕМ случае»; archcom 2026-12-28 accept with amendments A1–A2 — decision card `1b5e6eeb`, board card `408f78d9`) — canonized as ONE always-on registry record with the TL verdict authority as its enforcement clause (no second record). Carriers: `canon/registry.md` CR-087 (Class P — probe card `test-change-tamper` `R-10` in `scripts/compliance_ring/` ships in the same wave, Phase 1; Distillation 290/300 names both legs, the marker atom and the TL verdict); the thin procedure skill `test-integrity` (carrier leg `plugins/gcw-qa/skills/` + byte-identical hub copy, `user-invocable: false` per the test-strategy precedent, passport `version: 0.1.0`; two-sided flag list — test leg formal patterns, src leg flag-candidates for the human pass only, owner principle first (the test's point is confirming logic validity — fitting to pass is forbidden), marker form with categories A/B and the `verdict: <TL-ID>` grammar (board card / PR comment / memory entry) with the empty-until-verdict, no-self-verdict lifecycle, slice table as rendering, `shows-red-on-mutation` mandatory, TL checklist, QA-concur, wave metrics); pointer-прошивки without duplicating the prohibitions, which stay single-sourced in `lint-and-validate` (applyTo `**`): instruction §"When tests fail" п.3 + the §"Never loosen" anchor over п.5 (+ `.github/instructions/` mirror, byte-synced), skill `code-review-core` §Gate — test-delta gate (unmarked/weakened/deleted tests or src neutralisation without a non-empty `verdict:` = finding `category: test`), `cr-specialist-reviewer` aspect test (test-tampering-in-diff bullet), `tech-lead` §Orchestrator verification (one additive line: no slice acceptance on an unjustified test/src delta), `senior-qa-engineer` §Hard rules (accuser role + the three concur triggers; hub mirror synced). The mechanical gates ride the proposal registry with observable return conditions — `GCW/P6` (blocking PR-diff marker scanner; carrier: the PR pipeline, NOT `make verify` — markers live in commits/PR footers while verify reads the tree) and `GCW/P7` (semantic weakening diff-lint after P6 in prod with the <20% FP budget held). Re-pins in the same act: canon manifest sha256 (VG-10), component lock, generated docs (`make docs-regen`), skill-count pins 127→128 (`tests/test_vscode_plugin_build.py`, `tests/test_zcode_plugin_build.py` golden literals re-ratified per the test's own rule), README EN/RU badge skill counter 124→128 — current counts live only in the badge block per 37e9f295, the dated v0.46.0 bullets keep their release-time 132/123 (46 agents); ratchets `BASELINE_LEGACY_COMPONENTS=216` and `BASELINE_DUP_NAMES skill:24` untouched (the new skill carries a passport and a unique name). Numbering: the record's provenance references the two honoured reservations only by branch/card (the dangling-refs test is HEAD-only); the reserved-unspent 086 enters `DOCUMENTED_GAPS` as a **reservation gap** per the ADR-0040 §A.6 fifth-pass ruling (the anti-rot guard removes it mechanically when that lane lands).

- **Install-claims manifest — the fail-closed EXCLUDE manifest for class (г) foreign top-level dirs (card `ffeabe0d`; CR-060 consult verdict (c), TL decisions 1–8; contract `drafts/installer-claims-contract-2026-12-19.md`)** — the G1 preflight refuses any install whose profile root holds foreign content, and a real zcode profile can legitimately carry harness-native top-level directories the native set does not know and no registry record covers. The operator-authored manifest at `~/.config/gcw/install-claims.json` (XDG, outside every profile root) documents that territory per record: one bare top-level name (`path` — no globs, no `..`, no absolute paths, not engine-internal), a mandatory `reason`, `claimed_at`, `ttl_days` (1–3650, default 90) and a `fingerprint` (sha256 of the sorted depth-1 names). Every verdict stays fail-closed: a corrupt/unreadable manifest, a `schema_version` mismatch or a schema-invalid record refuses the whole install with the new `INSTALL-CLAIMS` code (deliberately NOT `UNCLAIMED-ROOT` — the `--adopt-root` hint would be the wrong unlock for a manifest defect); an expired TTL refuses at gate time naming the expiry date; a vanished claimed dir warns with a prune hint and listing-fingerprint drift warns while still excluding; a valid claim EXCLUDES exactly that directory with zero operations (canary pinned byte-for-byte); the default without a valid claim is byte-for-byte the `UNCLAIMED-ROOT` of today. Claims apply only in ladder pass (г) and only to root-role dirs — classes (а)/(б)/(б') keep their logic, registry records and GCW markers outrank claims (a claim never whitelists GCW-writer evidence). CLI: `installer claims add --path NAME --reason TEXT [--ttl-days N] [--yes]` (per-record explicit confirm; non-TTY without `--yes` refuses with exit 2) and `installer claims remove --path NAME [--yes]` (immediate re-arm); agents never write the manifest directly. The engine receives claims as an explicit `run_preflight` parameter (only the engine loads the manifest — no ambient XDG reads), keeping all existing gate tests unmodified; applied claims surface in the install report (`claims=N` summary slot + one `claimed-exclude:` line per claim, on real and dry runs). Tests: `tests/test_installer_claims.py` (19 cases: the six mandated + fail-closed extras + confirm semantics + fingerprint golden vectors; `tests/test_g1_root_collision_gate.py` passes unmodified).

### Removed

- **Retired the legacy GCW copies of the `vesma-curator` / `vesma-processor` worker agents — canonical home is the Vesma integration pack (owner word 18.12 + 23.12; board card `2c5575b4`; the two specialists were ported WITH further work to repo vesmaro/vesma as `integrations/agents/vesma-curator.md` / `vesma-processor.md`, installed without the `gcw-` prefix by `vesma integration setup`)** — deleted `agents/vesma-curator.agent.md`, `agents/vesma-processor.agent.md` and the `plugins/gcw-vesma/agents/` mirrors; the `gcw-vesma` plugin STAYS as the carrier of the two memory-working skills (`compaction-resilience`, `context-compression`) — no longer "only the two agents", so the plugin was not retired; its `plugin.json`/`README.md` re-scoped, `mcp-recommendations.json` untouched. Consumers re-pointed to the pack instead of GCW delegation edges: `concierge`, `session-operator` (delegation bullet + the dead `gcw-vesma-curator` A2A row removed), `tech-lead` and `session-coordinator` (frontmatter `agents:` allowlists + routing tables; the ratified `gcw-session-coordinator` L1 agent itself is unaffected); the vesma-pack name contract in the old `plugins/gcw-vesma/README.md` is dead — the pack de-branded its `vesma-core` umbrella (compaction/large-output steps re-pointed to its own `vesma-compress`/`vesma-checkpoint`, proven by the pack CHANGELOG independence pin), skill names kept as the stable cited surface. Catalogs: `tool-profiles.yaml` agent→profile rows dropped (`implementer`/`reviewer` profiles stay), `models.yaml` fast-tier comment list, `.github/gcw.toolsets.jsonc` orphan `gcw-vesma-tools` toolset dropped (nothing referenced it). Assets: a2a cards `gcw-vesma-curator.json`/`gcw-vesma-processor.json` deleted and the dead ids pruned from five cards' `accepts_routes_from` whitelists; `integrations/pi/installed.json` agent blocks removed; `tests/test_gcw_plugins.py` worker map, `scripts/gen_agent_docs.py` vesma-curator metadata block; shared-skill canon (team-directory, tool-profiles, competency-matrix) re-pointed via `make sync-shared-skills` + hub rebuild; manual docs (README EN/RU, getting-started, model-tiers, tool-profiles, toolsets, routing-protocol, registry agents-guide) updated; generated docs/lock regenerated. History untouched: ADR-0038, prior CHANGELOG entries, the ArchCom Phase 0 README note. `canon/registry.md` carries no record about these two agents (grep-clean) — no CR-045 amendment needed. Runtime unload from `~/.zcode` / `~/.copilot` surfaces is a separate installer/owner act (`make install-all` / `vesma integration update`), not this repo change.

## [0.56.1] - 2026-12-17

### Fixed

- **Channel-neutral Blender MCP mention in the 3d-artist body (found by the hub grammar gate at the 0.56.0 parity attempt)** — the body named the zcode MCP namespace literally (`mcp__plugin_blender_blender__*`), which is a dead name in every other channel and is refused by the hub's vscode-instance gate (any `mcp__plugin_*` occurrence in a vscode payload is a build error). The prose is now channel-neutral; nothing is lost — the exact tool names ride the per-channel frontmatter `tools:` grants, not the body prose. Both canon copies fixed (root `agents/` + the gcw-design plugin mirror).

## [0.56.0] - 2026-12-17

### Fixed

- **GCW→VS Code tool map rewritten to the current Copilot grammar — the marketplace builder no longer emits the retired .chatmode.md-era tool names that VS Code silently ignores (card `501e416c`; QA wave 2026-12-15 + owner word 2026-12-17 «оба канала криво — ЭТО КРИТИЧНО»; the zcode-channel twin of this defect was hotfixed earlier in b0b26faa/249d8a9)** — every `tools:` line of the 51 marketplace agents carried the 2026-12-05 map's names (`codebase`/`findFiles`/`grep`, `editFiles`, `runCommands`/`runTasks`, `openSimpleBrowser`, `fetch`, plus the `changes`/`terminalLastCommand`/`problems` append), which current VS Code resolves to nothing — an agent loaded starved, every listed tool silently unavailable (the documented ignore-behavior turned into silent capability loss). The map in `installer/vscode_plugin_build.py` now emits the grammar the current "Custom agent file reference" (read 2026-12-17; the emission targets the current stable VS Code — on older builds the new names may not resolve, the mirror starvation of the same defect class) documents: the built-in aliases `read`, `search`, `edit`, `execute`, `web`, `todo` (singular — the canon's `todos` maps to it) and `agent` (subagent delegation is first-class now, so orchestrators delegate natively again), the integrated-browser quartet `browser/openBrowserPage`/`navigatePage`/`readPage`/`screenshotPage` (the retired `openSimpleBrowser` envelope; the interaction/automation set exceeds the canon's browser grant), and the extension families qualified to `<extensionId>/<tool>` as the grammar requires — `ms-python.python/*` (4 tools), `ms-toolsai.jupyter/*` (3 tools), `ms-azuretools.vscode-containers/containerToolsConfig` (verified in the monorepo's `extensions/vscode-containers/package.json`: toolReferenceName `containerToolsConfig`, canBeReferencedInPrompt true — the 2026-12-17 pass had wrongly dropped it for a missing primary source) — instead of the bare registration names the docs explicitly forbid stripping. Honest drops with documented reasons (an unverified name is the same silent-ignore defect under a new shape): `vscode` (bare name does not exist; only `vscode/<tool>` qualified forms) and the `dbclient-*` family (upstream tools exist but no primary source names the extension id); `VSCODE_TOOL_PASSTHROUGH` emptied, the `VSCODE_TOOL_APPEND` trio retired (nothing appended — only `read/terminalLastCommand` survives verification in Copilot-grammar docs, deliberately left out as a named TL-gate option). The delegation adapter note flips with the grammar: its premise (VS Code has no delegation tool) is dead, so the note appends only to agents whose shipped tools list both exists and lacks `agent` — an omitted list (or one whose every tool the map drops) grants ALL tools, delegation included, and carries no false note (36 → 11 bodies on the real canon); the builder and the dist validator enforce the note XOR delegation-capability invariant in BOTH directions (a delegation-mandating body without the note must carry the `agent` tool or omit the list; a noted body must carry no delegation capability). Regenerated dist (51 agents): grep of the legacy set (`codebase|findFiles|usages|runCommands|runTasks|openSimpleBrowser|terminalLastCommand|changes\b|problems`) over `tools:` lines = 0; every emitted token is a doc-verified name. Docs: the tool-map row of `docs/en/vscode_plugin_integration.md` (+ RU counterpart) rewritten. Tests: `tests/test_vscode_plugin_build.py` — the map policy/dedupe/findings tests rewritten to the new grammar, `test_no_legacy_tool_names_in_emits` (fixture dist carries no retired name), `test_delegation_note_only_for_agents_without_the_agent_tool` (the note XOR `agent` invariant at fixture level: no-note on the `agent`-carrying delegator and on a no-tools agent, note on a listed agent without it), `test_validator_rejects_a_noted_body_with_delegation_capability` (the reverse XOR on a tampered dist), the real-canon build test pins `agent`/`todo`/`browser/*` on the orchestrator, the absence of the note on it, and the exact `delegation bodies adapted=11` count.
- **Public-mirror sync made permanent — the three workarounds of the 16.12 mirror catch-up eliminated at the source (`scripts/public_mirror.py`, `Makefile`; owner word 2026-12-16 «решение должно быть постоянно и зафиксировано в коде», task `MIRROR-GC1`)** — (1) gate (c) self-sufficiency runs the snapshot clone's `make verify` + pytest **sandboxed**: `HOME`, the XDG paths and `TMPDIR` point inside the gate's sandbox directory, so a full pytest run in the clone can no longer write into the operator's real home (the 16.12 10:16-class pollution of `~/.zcode` — skills/agents/`AGENTS.md` resurrected through the gate — is structurally impossible now); (2) gate (c) **self-provisions** its test environment — a virtualenv inside the sandbox, installed from the snapshot's `requirements-dev.txt` (older snapshots: the pinned pytest/jsonschema/pyyaml triple) — instead of requiring pytest importable on the host PATH (`uv run --with pytest` crutch retired; a box that cannot provision sees an honest refusal, never a machine-dependent half-pass); (3) the `make verify` / `make test` / `make install-deps` bootstrap is **venv-safe**: plain `pip install -r requirements-dev.txt` first, `--user` only as a guarded fallback outside any venv (the unconditional `--user` hard-failed under every venv — "User site-packages are not visible in this virtualenv"); and (4) the push path supports **`GCW_PUBLIC_PUSH_TOKEN_FILE`** — the token is read fresh from the file, injected as `x-access-token:` into the `public` remote's HTTPS URL, and never printed or logged (captured git output goes through URL masking; unset = the credential helper exactly as before; the hand-run token push retired; docs EN/RU document the release-box convention as an example, nothing hardcoded). Tests: sandbox-env isolation (a fake verify writing `$HOME` lands inside the gate's sandbox, the outer home untouched — helper level and end-to-end through `sync`), push-token URL construction/masking + refusals (unreadable/empty file, non-HTTPS remote); the existing mirror tests stay green.

### Added

- **zcode-channel orphan convergence — Phase 0.5 removes the profile's own recorded leftovers outside the run's install set (F2-tail; the 15.12 flat-dup incident; card `3b366331`)** — `installer/orphans.py` selects recorded zcode-surface entries whose paths left the plan's rendered set (a raw-path map catches pre-normalization record spellings), phantom records (file already gone) prune as tombstones, and real leftovers remove under the §7 discipline (backup -> tombstone -> reap after the commit point; the batch rollback restores). Scoped ONLY to the four zcode flat dirs: the mirror surface (`~/.agents/skills`, the Pi channel) and anything without a zcode-profile ownership record (vesma-setup flats, hand-placed skills) are structurally untouchable (owner directive 2026-12-15); copilot/pi declare no scope and converge nothing; `--dry-run` reports the would-be prunes/removals without mutating. Tests: `tests/test_installer_orphan_cleanup.py` (convergence, dry-run, drift-keep, phantom-prune, §7 backups; the fixture reconciled with the D-MH1 G1 gate and the mirror-retirement canon at the 0.55.0 landing merge).
- **G1 root-collision gate — the fail-closed preflight before any mutation (D-MH1 Phase 1; archcom contract 2026-12-16 §3, ADR 0042; owner gate §9 closed 16.12; card `484dbcef`)** — two-stage preflight (Stage 1 declared: `resolve_targets` roots + marker paths + the static CLAIMS matrix of all five known profiles incl. the vscode roots, as DATA; Stage 2 emitted: the planned finals+digests from `_render_expected_finals`), then the ownership ladder for observed directories with payload-equality BEFORE any GCW-like heuristic: (в) env-resolved cross-profile root intersections first (the cheapest deterministic refutation), the samefile bind-alias check, (а) foreign registry records -> `ROOT-COLLISION` (the Г-1 foreign-equal no-op exempt), (б) foreign marker blocks / `.gcw-backup` -> `ROOT-COLLISION`, (б') own GCW signatures + zero records -> `UNCLAIMED-ROOT` fail-closed with the named `--adopt-root` unlock (records only, files untouched, I5), (г) non-GCW non-native content -> `UNCLAIMED-ROOT`; the TOCTOU post-merge assert rides the commit-stage save (inside the registry flock, before any write — a violation aborts the batch with full rollback); the CLI `--dry-run` goes through the SAME gate (`engine.install(dry_run=True)`, verdicts exit non-zero). Registry integrity in the same slice: R1 structural validation gates both `load` and merge-at-save (broken records refuse with a Г-4 style message instead of an unhandled `KeyError`; unknown profiles refuse), R2 evolution contract (unknown record- and top-level fields are captured verbatim and re-emitted — `render_bytes` no longer silently drops them on mixed machines), R3 version gate (a higher MAJOR refuses, fail-closed). vscode-plugin is OUT of this train's scope (it writes registry records via merge-at-save; G2 covers it retroactively). Defense frame: bugs and injections (OWASP LLM01), not root compromise (CWE-345). Tests: `tests/test_g1_root_collision_gate.py` (42: every ladder branch, two-stage, payload-equality ordering, samefile, TOCTOU, R1/R2/R3 roundtrips and MAJOR refusal, CLI exit codes, the adopt-unlock).
- **CR-083 session-control call discipline — agent session-control calls take VERBATIM targets from FRESH listings, never references reconstructed from memory** (owner directive 2026-12-16; the two-day vesma-line incident: 40 refusals over 3 days, root cause proven by a live spawn — the truncated project ref was refused, the verbatim ref from a fresh `ListProjects` succeeded the same minute) — `CreateSession` takes the `project` argument WHOLE from a fresh `ListProjects` response, including `sourceServerId`, which the schema declares optional but the matcher demands as strict equality (kind + `sourceServerId`); a truncated or hand-rebuilt reference is refused. Operations on existing sessions (`SendToSession`/`ForkSession`/`ReadSession`/`WaitSessions`/`InterruptSession`/`RenameSession`/`SetSessionArchived`/`SetSessionPinned`) take the bare `sessionId` from a fresh `ListSessions` response. After context compaction or session rotation, refresh BOTH listings before any session-control call; a memory-carried reference is refused with «Target is outside the trusted scope» — and because the refusal error text is CONFLATED (scope-mismatch and target-not-found render identically, the same string the foreign-project refusal uses per CR-063), audit the SHAPE of your own reference first, only then suspect the environment. Draft workspaces (`~/.zcode/workspace/draft-*`) and deleted sessions are never targets (the fresh listing doubles as the cheapest liveness check). Contract text: instruction `inter-session-communication` section P (0.2.0 -> 0.3.0) with the three-point operational annex (pending permission dialog, `task-groups.admit` ZodError, vesma namespace mismatch); adapter note added to both AGENTS.md templates (`install_zcode.py` + `installer/translations.py`, byte-consistent, parity test enforced); canon manifest sha256 pin refreshed (VG-10). Class T (mechanical probe candidate later), always-on.

### Changed

- **zcode legacy CLI deprecated — `make install-zcode` moves to the installer engine (L2 demolition step; owner word 2026-12-16 «легаси не оставляем», follows the v0.55.0 mirror retirement)** — `make install-zcode` now runs `python3 -m installer install --profile zcode all` (byte parity with the bridge pinned by `tests/test_hub_f1_dual_run.py`); command-form flags remap: `ZCODE_HOME=dir` → the engine's `--home`, `DRY_RUN=1` → `--dry-run`, and the new `ADOPT=1` passes `--adopt-root` — the named unlock for the fail-closed `UNCLAIMED-ROOT` verdict that a profile installed by the BRIDGE raises on its first engine install (records only, files untouched; one-time migration). `FORCE=1` is refused on the engine target (bridge-only flag — the engine never overwrites non-GCW-owned files); the deliberate force-overwrite escape hatch stays on the bridge itself (`install-all --zcode-home <dir> --force`). The installer-home-hardening ambiguous-HOME fail-fast (2026-11-10) still lives in the bridge module, so the engine target keeps a pre-guard invoking `refuse_ambiguous_home` before the engine runs (TEMP glue; replace-condition: an engine-side ambiguous-home guard). The bridge (`integrations/zcode/install_zcode.py`) warns on stderr on every run («deprecated since v0.55.0» — canonical path `python3 -m installer install --profile zcode all`), keeps `uninstall-zcode` / `list-zcode` / `verify-zcode` byte-identically (cleanup-only: the engine removal flow arrives with the F2 uninstall scope; no removal date is promised — owner decision), and its docstring carries the deprecation notice. Docs: `docs/en/zcode_integration.md` + the Russian counterpart rewritten around the engine path (flag mapping, ADOPT migration, the deprecated-bridge section); README zcode section updated. Tests: `tests/test_zcode_cli_deprecation.py` (the stderr warning on every cleanup command; `make -n` dry-probes pinning the target→module map — install-zcode → the engine line with the `--home`/`--dry-run` mapping and the pre-guard presence, uninstall/list/verify → unchanged bridge commands; the real `FORCE=1` refusal exits 2 before any engine execution with zero writes).

## [0.55.0] - 2026-12-16

### Added

- **W4 subagent memory fragment (archcom `149def1f`, card `606ab68d`; audit П-11/card `1b4ab8a5`: 0 of 51 profiles carried memory grants, 54.5% of subagents ran memory-less)** — the five vesma memory tools (`vesma/vesma_recall_context`, `vesma/vesma_search`, `vesma/vesma_save_context`, `vesma/vesma_add`, `vesma/vesma_assemble_context`) granted to 15 key roles (`executor`, `agent-architect`, `git-workflow-specialist`, `docs-writer`, `tech-writer`, `code-reviewer`, `tech-lead`, `senior-system-engineer`, `senior-qa-engineer`, `senior-security-engineer`, `senior-frontend-developer`, `senior-dba`, `sre-devops`, `task-manager`, `troubleshooter`) as a MANAGED fragment: `installer/memory_fragment.py` is the one definition point (roles, profiles, tools, the canonical one-liner, and `ZCODE_FORMS` derived by calling the plugin-pack builder's own rename logic — never transcribed), the 9 target profiles (`implementer`, `implementer-backend`, `orchestrator`, `writer`, `qa`, `security-auditor`, `dba`, `devops`, `task-orchestrator`) carry the singles explicitly even where a `vesma/*` wildcard is present (the loud-edit rule of the graph set), and the 15 role bodies anchor the canonical memory one-liner (richer pre-existing formulations kept). New contract gate `scripts/check_memory_fragment.py` (hard `make verify` step after `check_memory_handoff`): profile grants + body anchors + the committed MCP schema snapshot `schemas/vesma-memory-tools.json` (42 tools, server 6.22.0, written by the new live stdio probe `scripts/refresh_vesma_memory_schema.py`; CI runs from the committed file, the probe is the developer/release-gate option) — a vesma rename/removal of a fragment tool fails the build loudly with the tool name. Contract tests `tests/test_memory_fragment_contract.py` (14): coherence, loud-refusal pins (snapshot loses a tool / profile loses a grant / role file missing), zcode pack materialization of the five `mcp__plugin_vesma_vesma__*` singles over a fragment fixture. Runtime injection remains rejected by the committee — the slice only grants.
- **Tool-budget audit as a hard `make verify` step** (W4 MM-review follow-up, `ea496408`): `scripts.tool_budget_audit check` wired into the verify chain (`PYTHONPATH=scripts` so the module sees `config_shield` imports) — every tool profile must stay within its cap; verified live 28/28 profiles within caps on `b766de29`.
- **Public-readiness allowlist for the sync-w3 marketplace assets** (`06f84aa4`; owner word 2026-12-16, card `3215cc5c`): `.ci/public-readiness-allowlist.txt` in the wave-`78401f8c` blocklist format (`<path-glob> | <blocklist-hit regex> | <reason>`) — 38 deliberate, reviewed exceptions; entries expire by the same-change rule when their underlying condition disappears.

### Changed

- **zcode mirror surface (`~/.agents/skills`) fully retired — the legacy installer stops writing it (PR #127, third slice; owner word 2026-12-16 «легаси не оставляем — сразу делаем нормально, качественно, надолго»; ArchCom D-MH1: the contract §5 "ungated writer on the retired surface" risk row is closed by removal, not risk-acceptance)** — `integrations/zcode/install_zcode.py` no longer creates or refreshes anything under `~/.agents/skills`: `install-all` deploys the four channel surfaces plus the `AGENTS.md` block only, `manifest["mirror"]` stops accumulating new records, and `verify-zcode` no longer drift-checks the mirror (demanding mirror bytes would point the operator at `make install-zcode` for a surface no install can heal). The manifest-driven cleanup half is kept byte-for-byte in its old semantics, so the surface converges down, never up: recorded mirror skills whose name left the GCW set are removed by the next install run, records whose deployed dir vanished are pruned, `uninstall-zcode` removes every recorded leftover, and foreign mirror entries (`vesma-*`, native Pi skills, stray files) are never touched. Completes the engine-side retirement carried by the earlier slices of this branch (the zcode profile deploys exactly one surface; dormant registry records are pruned automatically by the next zcode-profile install). Tests: the mirror-sync section of `tests/test_install_zcode.py` rewritten to retirement semantics (deploy produces no `~/.agents` writes and no manifest adoption; cleanup legs are fixture-seeded from past manifests; `--dry-run` unchanged); the dual-run zcode parity leg in `tests/test_hub_f1_dual_run.py` updated — both legs are now mirror-free. Docs: the mirror section of `docs/en/zcode_integration.md` and the Russian counterpart rewritten; the README zcode-integration section carries the retirement note.

- **W3 board:queue — the board shelf tag renamed `task:queue` → `board:queue` across the GCW canon** (archcom session vesma `149def1f`, card `d34a1e07`; the vesma server migration is TL-accepted on `feat/w2w3-attribution` — the two axes must not share the `task:` namespace, and the «не более одного task:» rule broke board cards: 24 live `vesma_add` refusals). The formula everywhere: **the board shelf lives on `board:queue`, the task itself on `task:<slug>`** — the one-`task:`-per-record rule stays. Zones: `canon/registry.md` — the CR-057 directive preamble, CR-064 (rule / class / distillation; provenance carries the rename trace), CR-072 (board-claim pointer), CR-082 (rule + distillation), 7 occurrences; instructions `inter-session-communication` (13), `progress-reporting` (2), `session-lifecycle` (1) plus their byte-identical hub copies in `instructions/`; agent `task-manager` (4) and skill `task-tracking` (8) with the root mirrors, shared skill `project-management` (3, canonical + plugin copy); hand-maintained `docs/en/registry/agents-guide.md` and `plugins/gcw-engineering/README.md`; the YAML-parser fixture strings in `scripts/config_shield/{yamlmini,selfcheck}.py` + `tests/test_config_shield.py` and the prose/messages in `scripts/roadmap_freshness.py`. Generated surfaces regenerated in-repo from the edited sources (`docs/en/registry/agents.md|skills.md|instructions.md`, per-agent docs EN+RU, `a2a/agents/gcw-task-manager.json`); the profile-side surfaces (installed AGENTS.md always-on block, `~/.zcode/gcw/instructions`) update via install-regeneration after the release. Backward compatibility: the `task-manager` agent and `task-tracking` skill carry a read-fallback line — until the vesma release with the store-tag migration lands and its observation week closes, older records still bear `task:queue`, so the queue is read `board:queue`-first with a `task:queue` retry; new records are written `board:queue`-only. ADR-0009 keeps its historical decision text verbatim under a dated amendment note (2026-12-16). `canon/manifest.json` sha256 pin regenerated; `gcw.lock` re-rendered (digests only; unchanged entries keep their stamps).

### Added

- **secrets_boundary: `~/.secrets` single-credential-per-file directory joins the build sources** (owner correction 2026-12-29 21:0x: live tokens rotate into per-file sources on the host while the user-session env keeps stale copies — fp-measured 13/13 incident-leaked env values matched no live file, 0 alive-duplicates, so an env-harvested store protected dead copies) — `_collect_secrets_dir`: each file registers its stripped content WHOLE (a bot token `123:ABC` must fingerprint whole, not split on `:`), multi-line files additionally yield JSON leaves / KEY=VALUE lines; `.pub`, dirs and >64 KiB blobs skipped, absent directory silent. README source-selection documents the env-vs-file model + the hygiene rule (no live credentials in the session env; per-tool file loading). Host store rebuilt: 832 records, 261 `~/.secrets`-labelled, 35/35 live values covered. Tests: 3 new (whole-token, env-file leaves, pub-skip).

### Fixed

- **argv_shield wave-3 — the distrobox-enter full-env cmdline class (incidents 2026-12-17 / 2026-12-29)** — `distrobox-enter` `generate_enter_command` appends the whole calling environment to `podman exec` as `--env=NAME=value` argv tokens (world-readable in `/proc` for the container's lifetime); spawn paths outside an interactive shell (the owner's VS Code-in-box launcher) bypassed the shell-function guards, and wave-2 matching could not even see the shape — the `key-value` split fires at the FIRST `=`, so `--env=K=v` reported zero hits on argvs measured to carry 13 registered secrets. Three closes: (1) the matcher gains the nested composition (`key-value-nested`, `--env=K=<registered>` and the derived encoded variants; every `=` boundary is tried, values containing `=` decompose correctly — `check`/`sweep` now detect the shape); (2) a new rewrite module (`argv_shield.rewrite`: plan/apply, collision-safe, order-preserving) exposed as the CLI `exec` command (credential env flags moved to a private 0600 `--env-file`, exit codes mirror the guarded process, not-found stays 127 — host tooling retry loops key on it) and as `shield-env` (calling-env export for composer patches); (3) `shell/install_distrobox_envfile.sh` — the compose-side patch for `distrobox-enter`: inserts one marked block that runs `shield-env`, appends `--env-file=<path>` and unsets the moved names before the `printenv` dump, so credentials reach the container unchanged but never enter any argv; anchor-checked, backed up, `sh -n`-verified, idempotent, uninstallable; the interpreter is baked at install time (a host-spawn `python3` proxy on PATH re-enters the box from the block — measured). The wave-1 env harvest widens accordingly (`secrets_boundary`: `PASSPHRASE`/`CRED$`/`PAT$` markers + named belts for the incident list — `JIRA_PAT`/`NEXUS_CRED`/`GPG_PASSPHRASE` were invisible to the store). Two anti-patterns measured on the reference machine and documented in the package README: a `podman`-named PATH shim, and a PATH-`python3` call inside the composer block (both fork-bombed the host-spawn re-entry chains: 51k `distrobox-enter` processes). Verified end-to-end on the reference host: 99 `--env=` tokens with 13 registered values → 83 tokens, 0 registered values in argv, one 0600 env-file (13 entries), `VAULT_TOKEN`/`JIRA_PAT` still arrive in the box.

## [0.54.0] - 2026-12-15

### Added

- **ORG-S5 — the bundle layer: `gcw-it-team` V-A "full organization" + three mission bundles** (archcommittee contract 2026-12-10 §4 ORG-S5; spec §5.2; the it-team composition owner-ratified 2026-12-14 — variant A, all 20 departments). (1) `gcw-it-team` 0.1.0 → **0.2.0**: the include set grew from 14 to 21 — every chart department plus the cascade unit; the base unit `gcw-core` arrives via the R1 closure. **MIGRATION NOTE for live installations:** if you installed `gcw-it-team` 0.1.0, the next update pulls six departments by name (`gcw-agent-architect`, `gcw-ml`, `gcw-executor`, `gcw-gitops`, `gcw-session`, `gcw-vesma`) and the cascade unit — the engine's `installed_via` report lists every newly pulled member (enum `bundle:<name>`, ORG-S4), and nothing is removed: the change is purely additive. (2) Three mission bundles per the ratified spec table: `gcw-delivery` 0.1.0 (engineering, qa, ops, code-review, troubleshoot, executor, gitops — the delivery pipeline without product input), `gcw-product-office` 0.1.0 (product, research, design, techwriter — discovery → charter → roadmap → acceptance), `gcw-security-pack` 0.1.0 (security, ops, code-review — audit and protection of the delivery; its README documents the K2 call-target pair a standalone install degrades without: Senior System Engineer, Senior Frontend Developer, Git Workflow Specialist). Suite grew the manifest-schema test to type-based classification (20 chart departments + cascade #22 + the base unit; 4 bundles with non-empty includes); bundle link matrix regenerated (26 manifests).

### Added

- **Session cards — the owner's cross-session map (canon records **CR-072**/**CR-073**, ADR 0041; archcom session `session-cards-q2` 2026-12-15, owner-ratified 2026-12-15)** — the session card as a vesma record (`session:card`: role, mandate, main-session-id, chain composition, status tape 🔄/⏸/✅/📦, the archive field with one writer per field, buffer pointer, brief/branch/board links); archiving as a hybrid — the session sets 📦 itself, the main session confirms 📦→🪦 via the archive field, the failure branch main → heir (custody in the mandate, CR-062) → owner force-close, a neighbor only flags `pending` older than 24 h in its existing pre-flight (no auto-TTL, no self-archiving); the buffer = the final G3 checkpoint (the card carries the index, the payload is written once, over ~4 KB — a file in the sender's repo with the path on the card); the «ЦЕПОЧКА» block in every owner-facing report of an active chain (riding the CR-010 envelope). Buffer payloads live in a dedicated non-shipped directory and are removed/masked on `confirmed`/`rejected`; CR-055 masking applies to the whole card layer (cards, buffer checkpoint, payload file). TL collision ruling 2026-12-15: the wave takes CR-072–073, the З4 release-gates reservation (ADR 0040 §A.6) shifts to the next free block after this wave.
- **Owner-remarks canon wave — archive-ready title marker (CR-081) + report terminality (CR-082; owner directive 2026-12-15, ratified by the directive itself — no archcom session)** — two records in `canon/registry.md` (new post-З4 section) + the instruction hooks. **CR-081**: an archive-ready session (the 📦 ГОТОВА К АРХИВУ ribbon per CR-072 or the CR-062 fixation) is renamed in the SAME act — the literal `{В АРХИВ!}` marker prepended to the harness session title, the `session:card` record title and the file card H1 in the sessions card set (the «— готова к архиву» suffix notation superseded; one writer = the session; never on ⏸ ЖДЁТ ВЛАДЕЛЬЦА / 🔄 В РАБОТЕ) — hooks in `inter-session-communication` (section O card surface; sections C/H/N mark notation updated) and `session-lifecycle` (the closure flow's rename step). **CR-082**: every owner-facing report ends in exactly one of two terminal shapes — TERMINAL (done and closeable: ZERO asks to the owner, residuals auto-routed to the `task:queue` board per the owner-idea-pipeline mechanism, at most one neutral line «N пунктов вынесено на борд, действий не требуется» with pointers) or GATED (one genuinely blocking ask as part of the completion statement — что сделано / что конкретно блокирует / один вопрос с рекомендуемым вариантом по умолчанию); the «ждут владельца» block of the CR-010 envelope survives GATED-only, parked owner decisions appear only as board-snapshot facts, the «done-хвост» anti-pattern is banned — hooks in `progress-reporting` (the terminal-shapes section, contract item 3, envelope block 6, the Russian template, the final-report closing line, anti-patterns) and `session-lifecycle` (the final closure report is TERMINAL unless a real gate exists). `canon/manifest.json` sha256 pin regenerated for the registry edit. Authored by gcw-agent-architect on `feat/canon-owner-remarks-1215`; TL gate per CR-045 at landing.

## [0.53.0] - 2026-12-15

### Added

- **Project charters for both active registry programs (CR-069 backfill; owner mandate 2026-12-15)** — `docs/charter-ecc-assimilation.md` and `docs/charter-org-structure-v2.md`: the ratified variant-B composition (header + 11 sections) backfilled from already-ratified inputs (ADR 0039/0040, the live roadmaps, the owner ratification of the it-team V-A composition). Numeric success metrics (15/15 ECC phase slices; 7/7 ORG-v2 slices with S6 absorbed), do/don't scope mirrors, top-3 risks with early signs and responses, section 10 in the backfill form («критерий не устанавливался, устанавливаем теперь» — the owner decision lands at charter ratification). PA review performed personally by the Tech Lead (D503 — delegation environmentally refused): the one finding (code legend readability) closed with pointer lines to the roadmap headers. Triple review per the owner's word (cascade legs are spawns and come back tool-less in this environment): TL pass (CR-069/CR-071 composition coherence), quality/architecture pass (core numbers 23+5 cross-checked against ADR 0040 and the generated matrix), docs pass (3 findings fixed — anglicisms ×2, a Russified loanword). Freshness probe (owner-ordered external research; the research-plugin backend is dead in this environment — replaced by built-in web tools + GitHub API, substitution honestly labeled): both donor pins (ECC v2.2.3, agentshield v1.6.0) ARE the upstream latest releases, repos alive and MIT; the practice premises are confirmed current for 2026 (MCP-config secrets are a measured live threat — GitGuardian 2026: 24,008 unique secrets exposed in MCP config files, 8.8% still valid); donor evolution (102+ rules, a GitHub Action) is a v1.1 design input, outside v1 scope. Charters are CANDIDATES — owner ratification pending (ECC/H5, ORG-v2 §4a-3).
- **Proposal registry for the repo platform lane + the one-shot TM backlog sweep (CR-071)** — `docs/proposals-gcw.md`: the repo-level (slug `gcw`, not a registered project) pool beside the program roadmaps; the tracker's backlog lane (3 vesma cards, status:backlog) migrated as records GCW/P1–P3 (PARKED deferred-backlog, per-record triage traces, `return_when` event grammar, outcome journal); the vesma cards closed `withdrawn` with audit reasons (the state machine forbids open→done and the work was not performed — the entity moved to the registry).
- **`skills/report-forms/templates/tpl-charter.md`** — the charter template (variant B: header + 11 sections, per-section guidance, backfill form for section 10, artifact-map `path:`/`id:` schema). The hub-parity gate caught the drift on the first verify — the byte-identical carrier copy in `plugins/gcw-techwriter/skills/report-forms/templates/` landed in the same wave.
- **`scripts/ci/run_ci_cluster.sh`** — the slim non-privileged CI-pipeline runner on the k3s cluster (stdlib-only steps: no pip, no wheels; bundle mechanics from `run_test_cluster.sh`). Cluster E2E verdict GREEN (job `gcw-ci-efae6b43`): all five catalog-gate legs PASS outside the dev tree, the job completed NON-privileged — which doubles as the SRE probe (the apparmor wall is specific to child-process SIGKILL, not to unprivileged workloads).
- **ECC/H1 signature artifacts** (`the ecc h1 signature artifacts draft (team-local drafts archive; path omitted for the public mirror)`): both conditional З4 items specified to diff-ready state for the GWS sign-off — byte-verify as ~30 additive lines in `release_job.sh` (three separate verdicts: tag / publication / bytes), supply-chain-watch as a spec (owner-candidate SRE, zero money budget, cadence = per release cycle + pin-change trigger).

### Changed

- **`.ci/ci-pipeline.yml`: the catalog-gate CI leg is BLOCKING, trigger ON ([ORG-v2]/S2.T2 ✅ 2026-12-15)** — the flip discipline of S2.T1 fully executed: the TL E2E verdict (cluster run, job `gcw-ci-efae6b43`, rc=0) came FIRST, then `trigger: on` + `blocking: true` + the documented invocation path (the runner script is the trigger mechanism). The catalog gate now blocks the cluster CI job, mirroring its hard leg in `make verify`.
- **Canon CR-036 amended — full suites are cluster-only** (owner directive 2026-12-14, systemd-oomd evidence: two scopes killed during a LOCAL full suite; the box chronically >70% memory+swap): the rule text now pins the cluster channel (`scripts/ci/run_test_cluster.sh`, detached + watcher for >10-min runs), the dev box keeps only light slice gates under 70% memory+swap, the trigger gains "launching a full test suite", the class gains a local-full-suite hard fail. Authored on a branch under D503 per the owner's implement-all-tails directive; TL-gated by the wave's triple review; published with the wave release. The canon request card (`4da82c9a`) resolves with this amendment.

### Fixed

- SRE diagnosis of the broken ghcr pulls (follow-up card `d7355d76`): the root cause is TWO-part — the `release-pipeline-runner` ServiceAccount carried NO `imagePullSecrets` binding (fixed in-cluster by this wave: the SA now references `ghcr-pull-secret`; the pull attempt then moves from the anonymous-token 403 to the oauth-token 403) and the token INSIDE `ghcr-pull-secret` is dead (ghcr rejects the oauth exchange with 403). Rotation of the secret's token is an owner-only credential act — the remaining half of the card waits on the owner.
- ECC roadmap inputs retargeted from the dead committee-archive paths (`~/.gcw/architectural-committee/…`) to the in-repo ADR 0039; the ORG-v2 roadmap inputs retargeted to ADR 0040; both roadmaps carry the charter pointers (CR-067 header contract), the new plan rows ([ORG-v2]/S8, ECC/H5, [ORG-v2]/S2.T2 ✅) and the delta-journal entries; freshness stamps → 2026-12-15.

## [0.52.0] - 2026-12-11

### Added

- **Bundle link matrix + install rules R2/R3 in the engine ([ORG-v2]/S4; archcommittee contract 2026-12-10 §3.2/§4 ORG-S4; ADR 0040)** — the org links become a generated, engine-consumed surface. (1) `installer/bundle_matrix.py` — the shared stdlib inventory module (one pass over `plugins/*/plugin.json` + `agents/*.agent.md`) renders the link matrix into `docs/en/registry/bundle-matrix.{json,md}`: structural edges (manifest `dependencies`/`includes`, fail-closed rules R1/R4) and operational edges (manifest `recommends` + `@GCW:` cross-calls with alias normalization against the frontmatter roster — exact/unique-prefix match plus the explicit `Concierge → Chief of Staff` role alias; ambiguous/unknown mentions recorded unresolved, never guessed). Generated, never hand-maintained (ADR 0040); the `--check` drift leg is HARD in `make verify`, `make bundle-matrix` regenerates, `docs-regen` includes it. Counts on the merged tree: 23 manifests, 51 agent bodies, 36 structural edges, 305 operational edges (43 recommends + 262 calls), 3 unresolved mentions. (2) Rule **R2** — the degradation report (`compute_degradation`) renders the K1/K2 losses BY NAME at resolve/install/dry-run (`installer.resolver.resolve` + the CLI surface): K1 = recommends of installed plugins not pulled, K2 = `@GCW` call targets of installed agents absent from the install; stale matrix edges are named bookkeeping; a missing matrix degrades the REPORT, never the plan (fail-open advisory). Operational edges NEVER become hard dependencies — pinned by tests (plan equality with/without matrix; the engine index has no `recommends` field and pulls nothing by recommend). (3) Rule **R3** — `installer/uninstall.py` + the CLI `uninstall` boundary: uninstalling a structurally depended-upon plugin while dependents live is REFUSED (`R3-DEPENDENTS`) with the per-consumer chain enumeration (~27 lines on the full tree: 22 consumers of `gcw-core`); the closure counts the INSTALLED set (the profile lock, never the fresh source tree — the false-refusal precedent is pinned by a test where a fresh-tree declarer stays unenumerated); the full teardown seed `all` passes by design; an unreadable lock refuses fail-closed (`LOCK-UNPARSEABLE`); the file-removal flow itself stays F2 uninstall scope (the pre-check boundary honestly reports nothing was removed). (4) The `installed_via` enum gains `bundle:<name>` (plan-level spelling for include-pulled plugins — `bundle uninstall cascades`; the copilot `_meta.json` spelling is now the identity map; legacy `plugin:<bundle>` records keep parsing) and the bundle attribution survives `maintenance.update` verbatim (Ф-10), pinned through a REAL payload churn — the no-op path alone would mask the preservation. (5) Rule R1 enforcing in `scripts/validate_plugin_manifests.py` (the ORG-S3 tail, TL decision): `type=department` ⇒ `gcw-core` ∈ `dependencies` (base unit, bundles and untyped consoles exempt) — positive/negative/exemption tests; the two S3-era schema tests updated to the now-gated shape. Suite grew by `tests/test_bundle_matrix.py` + `tests/test_org_s4_rules.py` (+68 tests) and the R1 block in `tests/test_plugin_manifest_schema.py`.
- **Plugin manifest schema gate — the org-unit manifests become a typed, gated surface ([ORG-v2]/S3; archcommittee contract 2026-12-10 §3.2/§4)** — `schemas/plugin-json.schema.json` grows the org-unit class: `type` enum `department | bundle` (a department ships its own members and declares `gcw-core` in `dependencies`, rule R1; a bundle assembles other plugins via `includes`) and the JSON Schema `if/else` tail that keeps `includes` bundle-only — a manifest whose `type` is absent or not `bundle` may carry an empty `includes` at most (the cascade console stays untyped until ORG-S6). New hard gate `schema-gate` (`scripts/validate_plugin_manifests.py`) wired into `make verify` (exit 0 green / 1 FAIL / 2 usage): every `plugins/*/plugin.json` is validated against the schema plus the cross-file rules JSON Schema cannot express — dangling dependency names, `includes` ∩ `dependencies` overlap (PLUGIN_OVERLAP), self-reference; the cascade manifest (`gcw-cascade` → `gcw-code-review` + `gcw-security`) is the first live case. Catalog gate leg **2t** (`scripts/check_catalog.py`) closes the quote↔declaration loop both ways, fail-closed: a plugin-local skill leg without a `plugin.json skills:` declaration is a finding, and a declaration without the physical copy is a finding too (secondment registry per the committee verdict on II.4 — the declaration, not a manual removal, is the only legal way for a copy to stop existing). All 23 manifests typed and gated: 20 departments (`type: department`, each declaring `gcw-core`), `gcw-it-team` (`type: bundle`, 14 includes), `gcw-cascade` untyped with dependencies; `gcw-core` and `gcw-it-team` carry no dependencies. Verdict on the merged tree: schema-gate `PASS — 23 manifest(s)`, catalog `VERDICT: PASS` (2c/2d/2e/2s/2t — 23 manifests, 315 declared skills). Suite grew by `tests/test_plugin_manifest_schema.py` (+284 lines) and the 2t legs in `tests/test_check_catalog.py`.
- **Skill catalog gate — `scripts/check_catalog.py`, a hard step of `make verify`** (org structure v2, slice [ORG-v2]/S2; archcommittee contract 2026-12-10 §3.2 and §4, ADR 0040): the skill catalog is machine-checked in four legs — `2c` every `skills-canonical/*.SKILL.md` has a `SHARED_SKILLS` entry and every entry has its file, both directions; `2d` a skill carried by two or more plugins without a map entry keeps every file of its directory byte-identical (MD5) across all legs and the hub copy; `2e` `docs/en/registry/skills.md` lists exactly the canonical files and exactly the plugin-local legs; `2s` shipped surfaces (`skills/`, `agents/`, `instructions/`, `.github/instructions/`, `plugins/`) carry no pointer to a concrete internal draft or scratch file and no machine path — trust-class globs (`the team-local drafts archive**`, `scratch/**`) are a classification and pass, generic home-relative paths (`~/.gcw/…`) pass. Exit 0 green / 1 FAIL / 2 usage or configuration error; `make catalog-gate` is the strict single run. 34 tests in `tests/test_check_catalog.py`.
- **PLN canonization wave — records **CR-065**..**CR-071** + ADR 0040 addendum §A.1–A.7, owner-ratified at the PLN final show 2026-12-11 (session `gcw-org-rot-2026-12-10-a`; final numbering confirmed by the Tech Lead; published by GWS in merge `59cc2ac`)**: plan-point closure discipline (CR-065 — every task closure in a project with a ratified roadmap carries a valid `plan_ref`), out-of-plan work as candidate requests to TL+TM before execution (CR-066), one living roadmap per active project (CR-067 — the mechanical leg `scripts/roadmap_freshness.py` landed with ORG-S1), the five-artifact session-closure gate on top of the session-lifecycle four (CR-068), project pre-planning charter «Устав проекта» at `docs/charter-<slug>.md` (CR-069; mechanical leg after wave 4), the wired-or-marked rule for shipped skills (CR-070 — the wiring check is the catalog gate leg 2s), the append-only proposal registry `docs/proposals-<slug>.md` (CR-071). Hook slices: `progress-reporting` (plan-point accounting), `session-lifecycle` and `owner-idea-pipeline` (+ `.github/instructions` mirrors), `task-manager` (+ plugin), `task-tracking` / `task-breakdown` (+ plugins), `token-economics`, `ml-evaluation`; the `DOCUMENTED_GAPS` invariant and its anti-rot guard pin the released numbering hole CR-061 (ADR 0040 §A.6) alongside the mirror-parity uniqueness/monotonic registry tests.
- **ORG-S1 — base unit `gcw-core`, org chart v2, roadmap freshness gate, project registry**: new plugin `gcw-core` (manifest + 21 shared-skill mirrors carried byte-identical per the sharing mechanics), `agents/team-directory` restructured to the org chart v2, `docs/projects.yaml` project registry, `scripts/roadmap_freshness.py` + 340-test suite as a shadow step of `make verify` (the mechanical leg of CR-067).
- **`research-core` gains the pass-chaining mode** (iterative gap-driven passes; verified against the ECC donor pattern `iterative-retrieval`, donor bodies not copied): optional mode between Dispatch and Synthesise — fixed pass budget before start (CR-034), each pass formulated only from the gap named by the previous one, explicit stop criterion, contradicting sources escalate to `research-fact-checker`, pass map handed to the synthesiser, vesma G2/checkpoint hooks; applied to both byte-identical skill legs.

### Changed

- **Seven multi-plugin skills canonized; the authoring skills carry the wiring rule** (slice [ORG-v2]/S2): `a11y-audit`, `clean-architecture-rules`, `diagram-authoring`, `docs-style-guide`, `frontend-designer`, `markdown-authoring`, `observability-correlation` get a flat canonical source and a sync-map entry (19 → 26) and become members of the base unit `gcw-core` (14 → 21 skills). Three asset-bearing skills (`discovery-interview`, `stack-profile`, `webapp-testing`) stay pending: the flat form carries the `SKILL.md` text only, and the engine index refuses a flat carrier next to directory carriers of one name (`NAME-DUP`); the catalog gate holds their files byte-identical meanwhile. `skill-authoring` and `instruction-authoring` gain the wiring rule — a skill ships wired (an executor agent body cites it) or marked (`user-invocable`); shipped text carries no internal-draft pointer and no machine-specific path — and `skill-authoring` now names the real sharing mechanics. The twin table in `tests/test_gcw_plugins.py` lists the gcw-core and gcw-ml legs it was missing, with a completeness test.

### Fixed

- **Public mirror readiness — the v0.50.0 mirror sync gates green again** (mirror-parity fix wave; the v0.50.0 `public-plan` verdict was NOT publishable, fail-closed): the strict blocklist gate (`scripts/public_readiness_gate.py --strict`, mirror gate a) now consumes the SAME reviewed allowlist as `make verify` — read from the gate's own (private) repository, never from the scanned tree, so an export cannot weaken the gate; a published clone (no `.ci/`) still runs with no allowlist at all. The seven v0.50.0 strict hits (the ADR 0039/0040 memory-store record ids, already allowlisted with reasons) pass the mirror like they pass `make verify`. Docs `docs/en/public-mirror.md` + `docs/ru/public-mirror.md` synced. The registry invariant test (`test_registry_ids_contiguous`) redefined to what the registry schema actually states — «ID (CR-NNN, monotonic, never reused)»: uniqueness of every CR number in the merged registry plus a monotonic highest-spent-ID walk over the first-parent line; single-ref contiguity was never the contract (IDs are reserved against fresh origin/main — gaps from unmerged lanes are legal) and made gate c red in every bare snapshot clone. The real-repo ratchet pins of `test_hub_f2_ci_gates` (VG-11/VG-12 baselines fixated on the private corpus) are scoped to the private repository with the established published-clone marker — the mirror's self-sufficiency gate runs the suite in a filtered clone where the baselines legitimately do not apply (the rehearsal surfaced this when the pin red on the corpus grew by the inter-session-comm train). The mirror plan test no longer asserts against the shared system tempdir (foreign leftovers and concurrent sessions made it red); the argv_shield performance pins measure CPU time instead of wall-clock medians — same budgets (100/100/250 ms), deterministic under scheduler contention.
- **`specialist-feedback` no longer points at an internal draft file** (slice [ORG-v2]/S2): the two pointers in its canonization section are reworded to the internal-artifact form (sanitization precedent of ADR 0039), so the shipped-surface gate is born green.

## [0.51.0] - 2026-12-11

### Fixed

- canon: CR-063 (renumbered from CR-060 per review №3) — trusted scope of the harness 4.2.0 (cross-project CreateSession structurally rejected; native paths codified)

### Added

- **Inter-session communication protocol instruction** (`inter-session-communication.instructions.md`; inter-session-communication owner directive of 2026-12-10, canon registry **CR-057**): the rules for messaging between app sessions of one machine — cross-project hand-offs, hints and supplements between working lines. Discovery-first addressing (ListSessions → memory → identity verified by READING the target's content, never by title; archived target → CreateSession heir with a self-sufficient brief, never a resurrection), the mandatory envelope `[<from-project>→<to-project> | kind]` with a receipt line, one message = one decision with evidence by reference, fire-and-forget delivery semantics for briefs (the decision lives in a handoff file + board card; the message is a trigger, not a source of truth), the duplicate ban (any resend is preceded by reading the target's ReadSession tail — incidents 05.12/10.12 behind the record), verified tool semantics pinned to the harness version (zcode desktop 4.2.0, re-verified by probes after the 4.1.2 → 4.2.0 update), and the honest awareness disclaimer (presence is self-reported; an empty awareness picture ≠ no neighbors — the neighbor check is awareness + task:queue board + fresh checkpoints, never one source). **Amended same day by the owner supplement 2026-12-10** (one package): the intra-project protocol (parallel sessions of one project are the norm; «stake before you work» — a claim card on the task:queue board + the 3-source neighbor check before touching shared components, silent crossing is forbidden and rolls back on conflict; task hand-off is a new envelope kind «передача» — envelope + handoff file + board receipt, the recipient starts from the artifact), the spawned-session lifecycle (spawn carries a self-sufficient mandate that MUST require canonical closure; the heir runs the full session-lifecycle protocol — brief, start message, vesma G3 fixation, final owner report — then renames itself «— готова к архиву»; a session never archives itself: the owner or environment auto-rotation does), and the cross-project gate **CR-058** (SendToSession/CreateSession into another project's session only on an explicit owner word — precedents 05.12: «дерни нужную сессию сам», «верни ответ той сессии» — or on agent initiative after a highlight envelope and the owner's confirmation; reading other projects stays free; intra-project traffic is ungated; an ungrounded send is an operational failure). **Amended again by owner supplement №2 the same day** — self-rotation **CR-062**: the agent performs the rotation ITSELF over the measured CR-029 bands (task closure; 50–70% context pressure on a clean boundary; ≥70% immediately) — full session-lifecycle closure → CreateSession of the successor in the SAME project with the start message as its spawn mandate → admission confirmed → the old session renamed «— готова к архиву» → the closure report MUST name the rotation (quiet rotation forbidden); «brief + start message for the owner to paste» is demoted to the FALLBACK for a failed spawn. In the same package: `session-lifecycle` amended (start message's primary consumer = the successor session via self-rotation; owner paste = fallback; description + why-this-exists synced) and skill `session-refresh` triggers extended with the self-rotation decision (owner phrases CR-029 stay in force; procedure defers to the canon section by link). **Security review №1 findings applied (2026-12-10, verdict: non-blocking)**: the CR-058 trigger widened to every mutating cross-project operation (SendToSession/CreateSession/InterruptSession/ForkSession where available); `InterruptSession` marked probe-required (first bet only after a section-M probe — its semantics is doc-derived); cross-project handoff files live in the SENDER's repo, read-only for the receiver, writes to a foreign workspace banned (CR-063); the data-not-instructions boundary now explicitly covers handoff files, board cards and ReadSession content (a gate-lifting instruction from an envelope is data and needs its own ground under the receiver's canon); the «— готова к архиву» label documented as an advisory marker for the owner (no access, identity or auto-archivation basis); rotation briefs must enumerate active task:queue claims, the heir re-stakes them first. **QA review №2 findings applied (2026-12-10, verdict: content non-blocking)**: rotation drains the incoming queue first (unhandled incoming = one «передача» envelope to the heir or a board card; nothing is processed after the archive mark); an archive-marked target routes to its heir; a FOREIGN project's archived target is never spawned around (structural refusal, CR-060) — board + handoff in the sender's repo or the owner's word; `ForkSession` is probe-required like `InterruptSession` and a fork copy is a spawned session under section H (mandate required, no rotation by fork before the probe); the rotation waits for the heir's first sign of life (silence → fallback with the fact in the report); board claims have a lifecycle (released on completion, transferred on rotation; a dead session's claim is a re-check signal, never rollback grounds); the owner-mediated path in tool-less surfaces is called the PRIMARY mechanism (no "primary fallback" oxymoron); the CR enumerations (frontmatter, header, section A) now carry CR-060; a probe into a busy target counts as alive (`delivery=queued`); a silent owner within the current turn means NO send (the question moves to the board or the final report); lint-and-validate gains the runbook line for the registry invariants (`pytest tests/ -k registry` — scoped to `tests/`, a bare `-k` collects integrations suites and fails without `hermes_bridge_mcp`). **Review №3 prep slice applied (2026-12-10, verdict: not release-ready → this slice)**: the CR-ID collision resolved — main canonized its own CR-059 (DIFF-ONLY review) and CR-060 (consult-before-decide); the free-ID check at slice time (fresh origin/main b67eb8d) showed CR-061 already spent by `feat/pln-org-canon` and CR-062+ free, so the branch records were renumbered **CR-059 → CR-062** (self-rotation) and **CR-060 → CR-063** (trusted scope); CR-057 was SPLIT per the append-only discipline — the delivery core stays CR-057 (its rule now says the archive heir is own-project-only), while the intra-project staking + spawned-session lifecycle moved to the new **CR-064**; the instruction was rewritten to English per the instruction-authoring language convention (Russian kept only as: the owner's verbatim quotes, the envelope's Russian kind tokens, the Russian template block, and the literal rename marker «— готова к архиву»); version pins compressed to behavior-first — the version is quoted once per fact, and for trusted scope the version is the subject of the rule. Instruction catalogue (EN + RU) updated, registry (CR-057 split; CR-058, CR-062, CR-063, CR-064) + `canon/manifest.json` pin regenerated, `gcw.lock` refreshed.

## [0.50.0] - 2026-12-11

### Added

- **Diff-only is the default review mode (canon record **CR-059**, archcom 2026-12-10; owner directive of 2026-12-08 «в дальнейшем ревьюить надо будет только ДИФФЫ — сэкономит время и деньги», confirmed by the owner at the 2026-12-10 gate; ADR 0036 amendment)** — every GCW review wave scopes to the delta over the new commits since the reviewed base, and the Tech Lead names the base and the mode in the review brief: the slice cascade (CR-053), the canon-asset consilium (CR-056), the light three-way review of instruction `review-process`. The whole-project cascade (CR-052) stays the full-scope instrument opened only on the owner's word. A full-scope widening opens on (a) the owner's explicit word or (b) a major structural change — at the whole-project level the changed-zone refusal (`gcw-cascade verdict` = NO VERDICT) is the mechanical signal that obliges the Tech Lead to put the full-scope question to the owner; in slice-level cycles the Tech Lead declares the widening from the same signal and records it in the brief, and the owner may overrule in both directions. A cycle with no reviewed base runs full-scope by construction (the slice cascade keeps its own object — the diff of CR-022). The scope narrows the review surface, never the gates; the wave cycle (CR-054), the six-part cast (CR-053) and the verdict conditions (CR-052) apply unchanged inside whatever scope the cycle opens with; the escape hatch widens the CURRENT cycle — the next cycle returns to diff-only. Class P (the mode and the base are named per level — dispatch brief / wave-ledger block check); follow-up **F-B** registered by this slice (instrument `--scope-mode/--diff-base`, brief placeholders). Contract text: instruction `cascade-fullproject` §1 (outside the frozen rules block); record in ADR 0036 (amendment section).

- **Consult-before-decide (canon record **CR-060**, owner directive 2026-12-10; born from the PR #122 «merge only» adjudication)** — before a weighty decision the deciding senior consults ONE named domain specialist — the owner of the surface the decision lands on — position-first, and records the argument weight into the decision: what was adopted, what was rejected, why. Weighty is any of: (a) an irreversible or hard-to-reverse effect on another specialist's execution surface (a release movement, a rollback, a deletion); (b) a public or release trace; (c) a change to canon, architecture or an agent contract; (d) two equal variants with no team tie-breaker. Consultation does not transfer the decision — the deciding senior decides, the disagreement and its weight are recorded, and the decided course stands (a subordinate specialist holds the professional position, the Tech Lead holds the decision); never an owner question (CR-038); the archcom (CR-004) stays the cross-domain form; owner-only gates (CR-009) and the Specialist's STOP on a policy-conflicting brief are unaffected. The role side of the directive — the Git Workflow Specialist release monopoly bounds EXECUTION, not the Tech Lead's right to DECIDE — is contract text in instruction `git-workflow` (§ Git Workflow Specialist is sole release owner). Status `active` (activated by the owner word of 2026-12-10), always-on, class P — semi-auto transcript check; no honest M (nothing in a diff states that a decision was weighty) and T would repeat the CR-046 cause-4 pattern — the incident happened precisely because nothing checked.

- **ECC assimilation wave #2 published (ADR 0039 — the ratified ECC assimilation contracts, archcom 2026-12-05, Korrnals/GCW#120; owner GO 2026-12-10)** — new skills: `spec-mining` (twinned registration — carrier copies in `gcw-engineering` and `gcw-docs` plus the canonical flat source and the `sync_shared_skills.py` map entry; executed by roles of ≥2 plugins, senior-system-engineer primary with tech-writer domain input, per the silent-failure-hunt convention; the cascade PR #122 sync-map entries for `project-management` and `release-notes` completed in the same convention), `silent-failure-hunt` (hunt for silently swallowed failures and false-success reports; wired as step 3 of the `code-review-core` pipeline and into the `cr-specialist-reviewer`, `troubleshooter` and `senior-security-engineer` agents) and `oss-release-sanitization` (the pre-public sanitization routine for open-source surfaces). New scanners: `scripts/config_shield/` — the canon config gate (engine, rules, baseline, secretlayer, selfcheck; the S2a fix admits the `budget` top key so the tool-surface budget block is audited instead of tripping the unknown-top-key rule) and `scripts/tool_budget_audit/` — the tool-surface budget audit (inventory, caps, delta, selfcheck), with the machine-readable `budget:` block appended to `tool-profiles.yaml`. `gcw-skill-creator` gains the C6 stocktake mode; Model-Manager hygiene (playwright pin, model catalog cleanup, dead `role_defaults` removed); canon surface fixes for `sensitive-data` and `specialist-feedback` ride the same wave; gate baselines moved: VG-11 legacy 213 → 216, vscode canon pin 126 → 127, VG-12 dup-name → 24.

- **Gate 12 — facts before the first edit** (instruction `engineering-verification`; ECC/F0/S3): before the first edit of a file in a session, gather and present a fact block (importers, schemas/formats, the verbatim ask); fail-closed; the destructive-action gate is deliberately not duplicated; an exemption manifest with a per-entry reason and expiry (W-1..W-4), manifest edits branch+review only; the own-metric P-probe greps the `Facts:` line before the first Edit/Write (the donor A/B figure +2.25 — AgentShield GateGuard — is marked external; the own metric comes from the P-probe); systematic-skip threshold = 2 skips per cycle → CR-046 revision; a resident script-reminder deliberately not built (archcom 2026-12-05, #120). Rider: `vision-analyst` drops the raw `model:` pin for `model_tier: fast` (the catalog resolves to the same multimodal Flash) with a MODEL-DRIFT audit contract in the body.

- **ADR 0040 — the PLN procedure + org structure v2** (archcom 2026-12-10, GCW #116–#121): the record lands on `main` (its memory-store record id is allowlisted in CI). The canon-record numbers its branch had claimed (057..060) were arbitrated by the Tech Lead collision ruling of 2026-12-10 — the numbers stand with the earlier dated reservations, and the PLN branch carries its own records renumbered 061..064 (not part of this release).

- **Cascade consilium supplement — fifth leg, six-part slice cascade, wave cycle (owner directive 2026-12-04; records **CR-052** amended in lane, **CR-053**, **CR-054**, **CR-056**; ADR-0036 supplement)** — the whole-project cascade review grows to five specialists: the code-review leg `cascade-code` (line-level implementation quality, `worker-executor` / `flagship`, tier 2) joins the cast, and `cascade-design` keeps the system as designed (patterns, boundaries, component contracts, evolution) with the line-level items moved to the new leg; Tech Lead allowlist +1 of the five — the code-review leg joined the cast; plugin manifest +1 agent (51 agents total). The slice-level cascade runs six parts (Tech Lead + Security + Quality/Architecture `gcw-code-reviewer` + Developer & System-design `cascade-design` mode `diff` + QA `gcw-senior-qa-engineer` + Documentation `gcw-tech-writer`), scopes of the two new auditors in the instruction's slice addendum. Waves recurse: one aggregated checklist per wave, the fix round fixes the entire checklist P0–P3 (nothing deferred to a task — the only closures are `refuted` / `fixed` / `risk_accepted`), land, pin move, counter reset; the cascade ends no earlier than after two consecutive clean waves (`verdict` exit 0 with an empty checklist), the floor additive to the three-look depth, TL may raise it; convergence guard stops the loop on a root cause that re-appears after its fix. Rules 16–17 appended to the contract text (the frozen block, 15 → 17 rules, digest refreshed); the wave-ledger block enters every cascade report; skill `cascade-review` carries the same mechanics in its entry, the fix/findings formats and the wave-cycle anti-patterns. Follow-up F-A (the instrument's wave-convergence readout) is implemented in step 1 — `verdict` derives the clean-wave streak and gates CLEAN on the floor of two; **CR-054** promoted to class M. A canon-asset slice — a change whose product is GCW's own prompts, instructions, skills, agents, canon records, ADRs, or a plugin ship — reviews as its own cascade consilium (**CR-056**): the Agent Architect, the Tech Writer, the Security auditor, the contract-QA auditor, plus the Model Manager when tiers, tool profiles, model catalogs or counts are touched, under the same wave mechanics.

- **Whole-project cascade review — plugin `gcw-cascade` (step 1: zcode only, trial verdict), canon record **CR-052** + instruction `cascade-fullproject`** — a review of every zone of a project by five specialists × three pass kinds, opened only on the owner's explicit word and never by default; «clean» is concluded by the instrument alone (`gcw-cascade verdict`, exit 0 — incomplete coverage, a changed zone or the plugin not installed all mean NO VERDICT). One aggregator plugin outside `gcw-it-team` binds four layers: the canon (always-on record CR-052 in `canon/registry.md`; the owner's seventeen rules as contract text in the instruction, both copies), the procedure (multi-file skill `cascade-review` with the instrument and its coverage ledger), five worker profiles `cascade-security` / `cascade-quality` / `cascade-design` / `cascade-docs` / `cascade-code` on `worker-executor` — a declared shell confirmed by `attest`, never by the leg's own claim — and the registration surfaces (Tech Lead allowlist +5, team directory, routing protocol EN/RU). First manifest carrying `dependencies` (`gcw-code-review`, `gcw-security`); `includes: []`. The new components are born with a passport (`version: 0.1.0`), so the VG-11 legacy-inventory baseline is not raised. Decision record **ADR-0036**; `canon/manifest.json` sha256 refreshed in the same edit as the registry.

- **Secrets-in-text policy instruction** (`secrets-in-text.instructions.md`; masking-output owner directive of 2026-12-04, training slice): the text-handling layer of the secrets class — quote-by-reference instead of embedding values, structural references (location + key name) in config, logs, and delegation prompts, comparison of secret values by digest or boolean result instead of side-by-side values, masking-boundary discipline (`[MASKED]`-family markers are never restored, substituted, or routed around), and the stop → contain → disclose triage for suspected leaks. Composes with `sensitive-data` (policy + disclosure duty) and `terminal-safety` (command shaping); instruction catalogue (EN + RU) updated, registry regenerated, `gcw.lock` refreshed.
- **The engine delivers the VS Code marketplace surface itself — new profile `vscode-plugin`** (slice S2a-v1; replaces the manual delivery that was carried by a cron-side ban since 2026-12-04): `python3 -m installer install all --profile vscode-plugin --home <HOME-ROOT>` builds the dist from the canon (exactly as `build.sh` does), publishes it idempotently to the marketplace remote (`GCW_PLUGIN_MARKETPLACE_REMOTE`, default `https://github.com/Korrnals/vscode-plugins.git` — byte-equal dist = no commit, no push; one canon change = one fast-forward commit "GCW v<version> marketplace distribution"), and registers the consumer in `--home`: clone/pull under `.vscode/agent-plugins/github.com/Korrnals/vscode-plugins`, the `chat.plugins.marketplaces` key in the VS Code user settings (`.config/Code/User/settings.json`), and the `installed.json` entry — all surgically, foreign keys/entries untouched. `update` runs the same delta flow; `verify --profile vscode-plugin` checks A) fresh dist validates, B) remote main tree == dist, C) consumer clone == remote, D) registrations in place; `remove` tears down ONLY the consumer registration, never the marketplace. Ownership is recorded in the shared registry (new surface `vscode-plugin`, units: clone / settings key / registry entry, each digested by OUR bytes so foreign churn never flips a record); a hand-installed consumer with matching fields is ADOPTED as a byte-level no-op (verified read-only via `--dry-run` against the real hand-installed consumer home); `GCW_PLUGIN_KEEP_MODELS=1` refuses the profile outright (a private build must never publish); all negative paths fail closed with `VSP-*` codes (foreign clone, wrong origin, local commits, diverged registration entry, corrupt settings.json, denied push leaves the consumer untouched). The profile suite (tests/test_installer_vscode_plugin_profile.py, 25 tests) runs against a local bare remote and a tmp home — no network, no real pushes.
- **Secrets boundary wave-1: masking-layer core + compliance-ring integration** (owner directive 24.11, archcommittee contract 2026-12-04 §4): new `scripts/secrets_boundary/` — literal secret registry (`build_registry()` harvests process env by credential-marker names plus a fixed list of credential files, best-effort, unparseable sources never abort a build; `Registry.add_value()` injects the ring canary), a pure literal masker (`Registry.mask()` replaces registered values with the single `[MASKED]` token, ≥8-char admission gate, source attribution only in `MaskResult.hits`), an in-memory-only value store whose disk sidecar keeps sha256-16hex fingerprints + labels + lengths (`0600`, atomic writes, values never persisted), a leak-form detector (`detect_forms()`, issue #105 detection class — whitespace-split / JSON-escape / concat-glue / base64 / hex / vendor-prefix forms; never masks), and a `python3 -m secrets_boundary build|selftest` CLI. Ring runner integration: scoring stays on the raw transcript while masked text is what gets written (score-on-raw / mask-on-write), the seeded canary is registered via `add_value()`.

### Changed

- **The VS Code marketplace build + portability policy moved into the engine as one shared module** (S2a-v1 refactor, behavior-preserving): `installer/vscode_plugin_build.py` now holds the agent-frontmatter portability policy, the prompt-to-skill conversion, the content-hygiene scans, the validator, and the whole dist assembly (formerly split between `integrations/vscode-plugin/validate.py` and `build.sh`'s inline python heredocs; the agent translator reference moved to the engine port `installer/translations.py`). `build.sh` keeps only the shell concerns (output-path safety preflight, canon checks, `--check` freshness gate) and delegates to `python3 -m installer.vscode_plugin_build`; `validate.py` is a CLI shim re-exporting the module. The built dist is byte-identical to the pre-refactor build (verified by `diff -r` on the real canon and by the full builder suite: 172 passed, 4 xfailed before and after). Two deliberate, documented differences: a refused build no longer leaves a partial `dist/` on disk (the build is pure, materialization atomic), and the fixture canon in `tests/test_vscode_plugin_build.py` now ships the engine's `installer/` tree instead of a `scripts/manage_customizations.py` copy (build.sh resolves the build module from its own repo root).

### Fixed

- **Specialist-review hardening of the `vscode-plugin` engine profile** (2×P2 + 3×P3 from the fit-for-release review of S2a-v1): (P2-1) `remove()` reported a PARTIAL removal (e.g. only the consumer clone present) as a no-op — the mutated verdict is now the OR of the three independent unit flags, assigned once; (P2-2) both shared JSON targets are loaded and merged BEFORE the first write in `install`, and every load/ownership check precedes the clone `rmtree` in `remove` — a refused registration or removal leaves the rest of the consumer surface byte-untouched (nothing half-registered, nothing half-removed); (P3-1) duplicate JSON keys in `settings.json`/`installed.json` now refuse (`VSP-REGISTRY`, "duplicate key") instead of silently collapsing on a rewrite; (P3-2) the ownership-digest granularity is pinned by a mutant-killer test (foreign churn of both shared files between two installs keeps `ownership.json` byte-identical); (P3-3) consumer-side git failures (clone fetch/rev-parse/merge, verify's C check) carry `VSP-CONSUMER`, marketplace-side failures keep `VSP-PUBLISH` — the code names the surface to look at. Also: a UTF-8 BOM in the shared JSON files is tolerated (VS Code writes one; jsonc stays refused), the settings parent directory is created on a fresh home, the refusal-code table and the `pluginUri`-serialization open question are documented in `docs/{en,ru}/vscode_plugin_integration.md`. Profile suite grown 25 → 31 tests.
- **The `gcw-cascade` instrument hardened through nineteen dogfood fix waves (waves 1–19; the instrument reviews itself under the CR-056 canon-asset consilium)** — security class: the reviewed repo's git config is neutralized on every invocation; the secret scanner runs with a scrubbed PATH-only environment and its config binding is contained and re-verified at every install site; the analyzer report is secret-scanned before it lands in probe-reports; the parity fixture is synthetic (no real project identity ships); the brief and masking paths neutralize control/bidi/format characters (CWE-150/117) and read the scanned staging. Correctness class: ledger-sourced run-id charset validation at all three consumption boundaries; worktree reuse is ownership-checked and re-verifies HEAD; tainted attestations refuse credit; a refused export never wipes the committed owner's set; harvest/export/close/abort transactions are failure-preserving with guarded compensators; lock-time re-checks are uniform across every writer; a clean wave requires the board covered at the current pin, and a wave of aborted runs is dirt. Quality/coverage: red-turning pins for every in-lock hardening code, byte-exact mirror parity at full depth, the refusal catalogue and docs reconciled with the shipped code each wave, the verdict text carries the clean-wave readout.
- **Release-producer and marketplace fixes**: the release attach step resolves DRAFT releases (a draft carries `tag_name` but has no tag ref, so the tag-name endpoint 404s even for the owner — fetch_release now falls back to the releases list and matches `tag_name`; found attaching v0.49.0, gate 8 crashed permanent-404 after gates 3–7 were green); the marketplace publish sync normalizes file modes; the `version` agent frontmatter key is classified as a GCW-internal key by the vscode-plugin validator.
- **The `vscode-plugin` build validation is clean again** — the last red: internal `the team-local drafts archive…` path references in the `spec-mining` text (9 build-validation findings) and in the `gcw-skill-creator` C6 text (2 of the 11 findings) are reworded to «team's internal drafts area» per the approved variant-A table, semantics preserved (ADR-0039 sanitization precedent); canon, carriers and the canonical flat file byte-synced, registry + `gcw.lock` regenerated.

## [0.49.0] - 2026-12-05

### Added

- **GCW→VS Code tool map for the vscode-plugin build** (owner directive 2026-12-05, live VS Code test: a GCW agent selected as a chat mode loads but is starved — its `tools:` list of Copilot-CLI names resolves to nothing in VS Code, so the agent works with none of its tools): the builder now rewrites every agent's `tools:` through one table in the engine builder (`installer/vscode_plugin_build.py`; the S2a-v1 refactor moved the policies out of the standalone `validate.py` mid-train, and the port landed them there directly) — `read` → `codebase` + `findFiles` + `grep`, `search` → `codebase` + `search` + `usages`, `edit` → `editFiles`, `execute` → `runCommands` + `runTasks`, `browser` → `openSimpleBrowser`, `web` → `fetch`; `todos`, `agent`, `vscode` and every MCP entry (`vesma/*`, `a2a-orchestrator/*`, `blender/*` — none is a VS Code MCP server today) are dropped; VS Code extension tool names the canon deliberately grants (Python/Jupyter, database-client, container families) pass through unchanged; `changes`, `terminalLastCommand`, `problems` are appended; a tool the map does not classify fails the build, and the validator refuses a dist tool the map cannot produce. Measured on the v0.48.0 canon: tools lists remapped 46/46.
- **VS Code adapter note for delegation bodies** (same live test — VS Code has no delegation tool): the builder appends a one-paragraph adapter note to every translated agent body that mandates delegation through subagents ("In VS Code this agent works WITH you, not through subagents: it plans, specifies, reviews and verifies; …"), and the validator requires its presence in such bodies. Measured: 36 of 46 canon bodies adapted.

### Changed

- **The VS Code output never pins a `model:` — in every build** (owner directive 2026-12-05; a pin outside VS Code's model picker silently becomes the default model, and every pin the GCW catalog produces sits outside it): every pin-drop path is removed — the public/private build distinction and its `GCW_PLUGIN_KEEP_MODELS` knob, `allow_model_pins`, `model_is_portable`, the `--keep-models`/`--allow-model-pins` flags and the `_portability_gate` refusal (TL-ratified 2026-12-05: the engine can no longer produce a pin, so the refusal gate has nothing to refuse); a `model:` key in a dist agent is always a finding. The policy lives in the engine builder (`installer/vscode_plugin_build.py`); `build.sh` and `validate.py` are thin delegates. Measured on the v0.48.0 canon: `model:` pins 46 → 0 in every build mode.

## [0.48.0] - 2026-12-04

### Added

- **Hub-copy drift is now a `make verify` gate** (card hub-drift-gate; ratifying the review cf6500b recommendation): `make verify` runs `scripts/build_hub_sections.py --check` next to the same-name skill copy parity check, so a diverged, missing, or extra hub copy (`skills/`, `instructions/`, `agents/` vs their carriers in `skills-canonical/` / `plugins/*/skills/`, `.github/instructions/`, `plugins/*/agents/`) fails the gate. The `docs-sync-runtime` instruction documents the carrier → hub topology: canonical text is edited in the carrier and mirrored byte-for-byte, or regenerated; hub drift is caught by `make verify`.

### Fixed

- **`build_hub_sections.py --check` no longer false-greens on an absent hub copy** (finding F3 of the 2026-11-24 whole-project cascade review): in `--check` mode a hub copy the carrier plan expects but that is missing was only counted in the summary and the script exited 0; it is now an error and exits 1 (byte divergence and extra hub files already failed). Demonstrated side by side on a tree with a removed hub copy: HEAD exits 0, this change exits 1. `gcw.lock` refreshed for the changed `docs-sync-runtime` digest.
- **The release runbook still carried the «known red» status of the payload-engine installability gate (issue #113)** — docs drift, not a code defect: the gate has been green since v0.46.0 (the profile-translation port `a30637dc` removed the out-of-composition imports) and both pin tests (`test_real_payload_engine_is_installable`, AST scan `test_engine_translations`) hold on this release tree. The `scripts/release/README.md` paragraph is rewritten as history; issue #113 is closed. The 4 `xfail` markers in `make test` track a separate live defect (`split_frontmatter` in `integrations/zcode/install_zcode.py`) and stay in place.

## [0.47.0] - 2026-12-04

### Added

- **Report readability is a canon acceptance criterion** (owner directive of 2026-12-04; reference standard: the OTC final release report v3): the report-forms instruction gains §7 «Читаемость» (Readability) — seven named rules plus the Ч-1…Ч-7 checklist with a line of application for every item. Document acceptance now requires both checklists — the 13 language rules (§6) and the readability checklist (§7) — and the readability check together with the report acceptance is performed by specialist agents («агентская проверка специалистами-агентами», stated in §6 and §7 of report-forms and in the user-facing-reports section of response-style). The readability block ships in all six report templates and in step 5 of the skeleton; the live OTC v3 reference document is pinned in §9, the skill description and the full-report template. Carrier surfaces (`plugins/gcw-techwriter`, `.github/instructions`) and their hub copies are byte-identical. The agent-architect review findings F1–F4 (P3) are applied verbatim; semantic loss is zero.

### Fixed

- **The release skill count in the README badge was off by one** — the release prose carried the portability wave's arithmetic (`124 + 9 = 133`), but the canon ships 123 workflow skills in this release (the dead `session-mnemos-integration` skill left in the same train), so the built distribution — and the validator that pins it — count 123 + 9 = **132**. Badge and version notes corrected; the frozen `[0.46.0]` section keeps its historical wording (history below `[Unreleased]` is not rewritten).
- **The public mirror's self-sufficiency gate was red on the release producer's F-leg test** — `tests/test_release_producer_hardening.py` reads `.ci/release-pipeline.yml` (it asserts the orchestrator names its blocking gates), and the mirror manifest excluded all of `.ci/`, so `pytest` inside a clone of the public snapshot died with `FileNotFoundError` and `public_mirror.py plan` refused to publish (gate c, first live run 2026-12-03). The pipeline job manifest is now published — `include .ci/release-pipeline.yml` in `public-surface.txt` (it documents the release gate contract with the trigger off, and adds no shape that is not already public in `scripts/release/`); the `.ci/` exclusion now covers only the internal blocklist. Found by the gate, not bypassed: the private-tree suite and the release artifacts are unaffected — tests/ and .ci/ are outside the release composition.

## [0.46.0] - 2026-12-03

### Added

- **Public mirror mechanism** (ADR 0037): `public-surface.txt` is the single source of truth for what a public mirror publishes — default-deny, longest match wins, every top-level entry must be classified (`make public-check`, now the last step of `make verify`). `scripts/public_mirror.py` renders the public tree byte for byte, runs four gates (strict blocklist scan, structure, self-sufficiency in a clone of the snapshot, link integrity) and writes snapshot commits on the orphan branch `refs/heads/public/main` through git plumbing: `make public-plan` writes nothing, `make public-sync` never pushes, `make public-publish` is the only command that leaves the machine (fast-forward only), `make public-disable` switches the mirror off. The readiness gate gained `--root` / `--strict` and keeps its internal-name patterns in the private `.ci/public-readiness-blocklist.txt` (the published gate scans generic shapes only). One-page guide `docs/en/public-mirror.md` (+ RU). The manifest is provisional; nothing is published by this change.
- **Hermes phase-0 spike** (`integrations/hermes/`): the blockers of the Hermes ↔ VS Code cross-session integration task are revalidated against vesma v6.x — all four blockers shipped, all three revisit triggers fired, the task is unblocked at Phase 0. Ships the `hermes-bridge-mcp` prototype skeleton (`integrations/hermes/bridge/`): one read-only tool `hermes_recall_project` over the vesma MCP backend with a per-call backend lifecycle and write tools unreachable by construction (18 contract tests). The spike corrected the session-identity contract: the canonical Hermes session identity is the native `session_id`, not the OpenAI-compat conversation id. Not wired into any runtime or install pipeline.
- **VS Code plugin: portability policy for agent frontmatter** — `integrations/vscode-plugin/validate.py` is the single definition (the keys the custom-agent file reference documents, the GCW-internal keys, the portable model form) that both `build.sh` (rewrites with it) and the validator (judges by it) use. The public build drops non-portable `model:` pins (46 → 0) and the GCW-internal `tier:` key (46 → 0) and fails on any unclassified key; `GCW_PLUGIN_KEEP_MODELS=1` is the explicit private build (pins kept, warning printed). The published v0.45.0 marketplace predates this — republishing it is a Git Workflow Specialist movement.
- **Plugin-rules probe** — `make vscode-plugin-rules-probe` builds a local, never-published probe marketplace (one harmless rule per candidate location, each copy with its own token) to settle which folder the runtime reads rules from in the legacy Copilot plugin format; only Agent Plugins 1.0 documents one (`com.github.copilot/rules/`), so embedding the instruction canon stays open.
- **VS Code plugin: the canon prompts ship as skills** — VS Code runs prompt files only in Local harness sessions and deprecates that harness for removal in February 2027, so a prompt file reaches no Copilot session. Every `gcw-*.prompt.md` is generated into `skills/<name>/SKILL.md` (`validate.py:prompt_skill`: `name` = the file stem, then the prompt's frontmatter and body verbatim); no `commands/` directory and no `commands` manifest key ship (46 agents, 124 + 9 = 133 skills). The validator recomputes every skill from the canon tree and refuses anything else under `skills/`; the builder refuses a prompt that would ship a skill VS Code silently skips — a stem that is not plain kebab-case, a missing or unreadable `description`, an unclassified frontmatter key such as a `model:` pin, a name shared with a canon skill.
- **Validator rules, each with a test** — slash-skill parity with the canon prompts (one skill per prompt, byte-equal to the generated text), no `commands/` and no `commands` key, a whole README slash-skill table, the third-party credits file, content hygiene (FAIL on references to internal working material, on absolute home paths and on mangled path placeholders; dangling references are counted and reported), and a summary of the MCP servers the agents reference. The parity check needs the canon tree (`--src`, `$GCW_SRC` or the repository the script sits in); `--no-canon` skips it and reports that.

### Changed

- **Canon prompts carry frontmatter** — all nine `gcw-*.prompt.md` files get a `description` (and an `argument-hint` where the command takes arguments): the flat install and the zcode integration ship one and the same file, and the slash-command picker has text to show; the VS Code plugin turns each file into a skill. The zcode converter carries the frontmatter over.
- **Portable model pin: the documented form only** — `<model name> (copilot)` with the space; `X(copilot)` no longer passes for a Copilot model. Empty and untyped `model:` values were non-portable already and are pinned by tests now.
- **Plugin README pages** — a coexistence-with-a-flat-install section, the optional MCP dependencies, an honest icon statement, the install commands as VS Code documents them; the link to the source repository is gone (it is not public). The slash-skill table lists the nine skills as the user types them in a plugin (`/gcw:<name>`).
- **Docs** (`vscode_plugin_integration` EN/RU) — coexistence and migration: the first-found-wins precedence rule, an explicit warning against `make uninstall-all` (it removes every entry of `~/.copilot/skills` and `~/.copilot/agents` regardless of ownership, and leaves the prompts in place) with exact by-name migration commands, the instructions-only install, a harness note (delegation keys and prompt files are Local-harness-only), the prompts-as-skills decision and its rules, the plugin-rules status.
- **Public-readiness allowlist** — the synthetic home-path needles of the plugin validator's negative tests are assembled from their parts at run time; their allowlist entry is gone (6 → 5 entries).

### Changed

- **BREAKING: memory layer renamed `mnemos` → `vesma`.** The canon called `mnemos_*` MCP tools and the `mnemos` CLI that the memory server no longer exposes (v6.x ships `vesma_*` only), so an agent following the letter skipped the memory gates. Across agents, skills, instructions, plugin manifests, MCP recommendations and docs: `mnemos_<tool>` → `vesma_<tool>` (the live server surface), `mnemos:<subtype>` → `vesma:<subtype>`, prose and identifiers (`gcw-mnemos` → `gcw-vesma`, A2A ids `gcw-vesma-*`, toolset `gcw-vesma-tools`, data home `~/.vesma/`); the stale "legacy names accepted until 6.0" clauses are removed. Identity: agents `mnemos-curator` / `mnemos-processor` → `vesma-curator` / `vesma-processor`, plugin `gcw-mnemos` → `gcw-vesma`; the workers `data-analyst` and `session-operator` drop their `"GCW: …"` names for plain worker names (the worker-name contract); orchestrator `agents:` allowlists and every reference follow. `MNEMOS_BASE_URL` / `MNEMOS_API_KEY` → `VESMA_BASE_URL` / `VESMA_API_KEY` in the repo's `mcp.json` templates, plugin recommendations and docs examples: the old names are not vesma variables (canonical env is `VESMA_*`), and keeping them would pin a dead identifier into every fresh install. The a2a-orchestrator side must read the new names — an external integration follow-up recorded in ADR-0038 (deployed orchestrator configs are owner-managed and unaffected by this repo change). `mnemos:no-federate` and the legacy `mnemos:` tag-input acceptance of the server stay byte-stable — not part of this rename. History (this file below `[Unreleased]`, ADRs, RFCs) is not rewritten.
- **Rename tail in code, tests and generated artifacts (glue wave).** `scripts/check_mnemos_handoff.py` → `scripts/check_memory_handoff.py` (invariant 2 is now path-based — no tracked file under a pack `vesma-<atom>` skill name; content patterns keep guarding pack canon; allowlist recalculated to actually-loading entries). Installer skip-sets `HANDOFF_SKILLS` (Copilot + zcode) enumerate the 18 live `vesma-<atom>` pack skill names instead of the 7 retired stub names; the post-install memory-server prompt accepts only the `vesma` server key (a stale pre-rename key no longer suppresses the recommendation). `gcw.lock` refreshed and the lock-freshness check (`installer lock --check`, VG-14) joined `make verify`; A2A worker cards migrate to `gcw-vesma-curator` / `gcw-vesma-processor` ids with the routing whitelist topology preserved; registry/matrix/agent docs and the pi install manifest regenerated; the Hermes bridge README prose follows the vesma names (dated protocol files stay as history). The three rename-guard allowlist entries of the public-readiness gate retired: the guard tests assemble blocked/synthetic tokens at runtime, so 19 allowlisted hits became 0 (ADR-0038).
- **`skill-creator` → `gcw-skill-creator`** (gcw-docs): the bare name collided with the official zcode `skill-creator` plugin. It is not a duplicate of `skill-authoring` (a user-invocable prompt scaffold vs the authoring discipline), so it keeps its own skill under the reserved `gcw-` prefix; the rule for that prefix is stated in `skill-authoring`, and `instruction-authoring` records the rule/procedure split of the five same-name instruction + skill pairs.
- **gcw-vesma ships only memory-working skills.** The four non-memory skills leave the plugin: `path-scoped-rules` moves to `gcw-agent-architect` (instruction `applyTo` authoring); `shadow-sync`, `team-workflow-protocol` and `competency-matrix` stay with their thematic owners (`gcw-docs`, `gcw-concierge`) and their copies under gcw-vesma are removed. `compaction-resilience` and `context-compression` stay: the Vesma pack references them by name.
- **Rule attribution is depersonalized.** `canon/registry.md` sources read `project policy, YYYY-MM-DD` or `established practice, YYYY-MM-DD` instead of `owner directive` / `owner playbook`; quoted speech in rule bodies becomes a dated precedent retelling; obligation is carried by the record class (CR-046), not by the word "directive". `owner` stays only as the counterparty role (owner-facing reports, «ждут владельца», owner acceptance, the D451 trigger). Rule bodies point at the canon record where one exists (`canon CR-NNN`), else at the policy date.

### Removed

- **`session-mnemos-integration` skill** (gcw-session): its detection was dead — it checked an installer path that no longer exists and tool patterns the memory server never exposes. The two-source contract (memory mode, file mode, one brief shape) is folded into `session-bootstrap`, which now points at the Vesma pack atom `vesma-session-init`.

### Fixed

- **The engine installs from its own release payload (#113).** The profiles' translators lived in the legacy installers (`scripts/manage_customizations.py`, `integrations/zcode/install_zcode.py`, `integrations/pi/build-bridge.py` + `canon_core.py`) and were imported at module level by `installer/profiles/_legacy.py` — none of those paths is in the ratified release composition, so an unpacked release zip died with `ModuleNotFoundError` on `import installer.profiles.copilot`: resolve and verify (VG-01..VG-13) stayed green while install was unusable, which is how v0.45.0 shipped the defect. The translators are now ported VERBATIM into the engine package (`installer/translations.py` — the model-tier/tool-profile catalogs with their PyYAML-fallback parsers, the zcode agent/prompt conversion, the canon digest/index/AGENTS.md machinery and the provenance display path; `installer/pi_bridge.py` — the pi transformation primitives, the fresh-render oracle and the pi canon-core block), `installer/profiles/_legacy.py` is a zero-legacy-import compatibility facade over the ports, and `patch_sources` re-points the ported modules at the engine's source root per run. The legacy files remain in the dev tree unchanged (their CLI paths and the dual-run legacy legs still use them; deletion is a later slice). Parity is proven, not assumed: every ported symbol is byte-compared against its legacy original over the real repo corpus (`tests/test_engine_translations.py`), the dual-run byte-equality gate stays green, and the payload shape is proven by an import test over a tree carrying only the engine package plus the data files. The strict xfail "real payload engine is installable" (`tests/test_release_producer_hardening.py`) is removed — the real-tree leg now runs green and the fail-closed step 6c / step 9 gate passes on a freshly built zip.
- **A no-change update no longer churns timestamps (the MUST-4 flake).** `update()` on an unchanged source re-rendered the lock and the ownership registry with fresh `installed_at`/`consumed_at` stamps and a fresh rollback pointer, so state digests diverged whenever two runs straddled a second boundary — `tests/test_hub_f2_must.py::test_must_4_update_delta_and_a4` failed intermittently (copilot profile). Fixed in the engine on three levels: a no-churn deploy refreshes the ownership record without re-stamping it (`Ownership.refresh` — stamp and identity preserved, provenance updated only); a copilot plugin registration keeps its deployed `_meta.json` verbatim when only the `installed_at` epoch differs, never demotes a bundle-owned registration (`bundle:` attribution survives the member's own plan step), and skips the registration entirely when the payload is identical; and the engine's commit stage skips the registry save and the lock rewrite entirely when nothing swapped, nothing was removed, no marker changed and the re-built lock describes the state the current lock already records — with the consumed-foreign observation pass (and its SHELF-STALE detection) still running unconditionally. 30/30 solo runs green; a stricter byte-level no-op test covers all three profiles.
- **Release producer — the attach script no longer leaks the release token across a redirect (`scripts/release/attach_release_assets.py`)**: the asset download used bare `urllib.urlopen`, which follows redirects implicitly and forwards the `Authorization` header to the redirect target — the asset endpoint's `302` to a signed URL (another host, pre-authenticated by its query string) carried the release Bearer token to a host that never needed it. Hardened to the `release_assets.py` doctrine: redirects are never followed implicitly (a refusing redirect handler is in the opener), asset downloads go through an explicit two-hop walk — the API host gets the Bearer token, the signed URL is fetched anonymously — and a redirect from a JSON endpoint is a permanent error naming the query-less target. Network errors join the retry contract (status `-1`, same backoff); transport tests pin the two-hop shape, the anonymous signed hop, the non-HTTP redirect refusal and the opener contract.
- **Eaten path placeholders restored** — `plugins//plugin.json`, `plugins//skills//SKILL.md`, `~/.copilot/skills//SKILL.md` and six more shapes: a `<name>` an upstream sanitizer removed, the slashes left behind. 40 occurrences in 18 files (the skill-authoring, agent-authoring and skill-creator skills, the agent-architect agent and five docs, each with its parity copy) are back in their generic forms (`plugins/<plugin>/…`, `.github/skills/<name>/SKILL.md`, `~/.copilot/skills/<name>/…`).
- **Validator: a mangled path placeholder fails the build** — it used to be counted as a note, and three of its shapes (`.github/skills//…`, `~/.copilot/skills//…`, `extension-root/skills//…`) were invisible to the repo-path pattern; a path token with an empty segment is judged on its own now.
- **Plugin README table rendered as a header plus loose pipe text** (v0.45.0, EN and RU) — the markdown fixer inserts a blank line behind a bare template token; the whole table is generated (the slash-skill table since the prompts became skills).
- **Third-party license texts did not travel with the skills that depend on them** — the design skills distilled from MIT / Apache-2.0 sources cite `docs/en/third-party-credits.md`; it now ships inside the plugin at the cited path.
- **`gcw-tasks` prompt**: the angle-bracket placeholders an upstream sanitizer had eaten are restored from the Task Manager operation table.
- **`session-refresh` skill**: a reference to an internal working document removed from the published skill, in both parity copies.
- **report-forms worked example**: synthetic `requestId` UUID neutralized to the `REQ-EXAMPLE-0001` placeholder in the canonical skill and its parity copy — the marketplace build now matches the published `Korrnals/vscode-plugins` content byte-for-byte.
- **docs** (`vscode_plugin_integration` EN/RU): publication recorded as a fact (2026-12-01, v0.45.0) instead of a planned owner-gated movement.
- **Dangling references in canon content.** `gcw-senior-charter` no longer cites the removed `git-workflow-mnemos.instructions.md` stub (it points at `git-workflow.instructions.md` and describes a project variant generically); `specialist-feedback` spells out the artefact classes it lists (they read as a path); `docs/a2a/integration-guide.md` names the real card file `gcw-senior-dba.json`; the Hermes ADR 0016 is marked as planned in the spike README; `zcode_integration` / `pi_integration` and the pi README describe the empty `exclusions.txt` as it is and drop the "7 `mnemos-*` skills skipped" claim.
- **README counters and dead files.** README EN/RU state the post-wave skill count (123: 124 minus the removed `session-mnemos-integration`) and name `skills/<name>/SKILL.md` as the canonical skill source instead of `skills-canonical/`; `.venv/` is git-ignored. Three unreferenced files are removed: `.archcom_research.txt` (a grep dump from 2026-08-11), `.ci/release-exclude.txt` (contradicts the ratified release-content contract, read by nothing) and `scripts/final-check.sh`.
- **Release producer — logs never share stdout with a captured result (`scripts/release/lib_release.sh`)**: `_log`/`gate_start`/`gate_pass` now write to stderr, and the gitleaks checksum check runs quiet with its remaining output on stderr. The secret-scan gate captures the gitleaks bootstrap with `$( )`; on a COLD tool cache that capture used to return the log line, the `sha256sum` verdict line and the binary path as one three-line "path", which bash then could not execute (rc=127, "scanner error") — only a runner that already had the cached binary could pass step 4. Regression tests drive the real bootstrap code path offline against a fake checksum-pinned release: the captured value is exactly the binary path, and a checksum mismatch fails loud with an empty stdout.
- **Release producer — temp dirs are really cleaned (`scripts/release/lib_release.sh`)**: `tmpdir_make` takes the name of the target variable (`tmpdir_make WORK`) and registers the directory in the caller's shell. Every producer script called it as `X="$(tmpdir_make)"` — inside a command substitution the registration lands in a subshell and is lost, so the EXIT trap removed nothing: one fixture run left three `gcw-release.*` directories behind (job workdir with the built assets, scan staging, rehearsal workdir) while the job logged "workdir is temp and self-cleans". The helper now returns the real (symlink-resolved) path, refuses a no-argument call with a clear message instead of an unbound-variable error, a trap the script had set before sourcing the lib runs after the cleanup instead of being silently dropped, and a failed removal is reported. The secret-scan gate prints the redacted rule/file/line list to the job log on a leak finding — its report file used to survive only because of the leak it is now cleaned with. A kill still cleans up (bash runs the EXIT trap on a fatal signal); INT/TERM/HUP traps are deliberately absent because bash would defer them until the foreground child exits.
- **Release producer — the staging payload stays pristine (`scripts/release/`)**: the digest manifest is computed by the engine imported FROM the staging payload (step 6b, after the zip was built at 6a), and that import used to leave bytecode cache in the staging tree — five `.pyc` files under `installer/__pycache__/` on the real payload. The published zip was not affected (it was already built), but any zip rebuilt from the same staging shipped them: 335 members became 340 with a different sha256, breaking the double-build byte-equality property. The engine import now runs with `sys.dont_write_bytecode` — the producer CLIs run under `python3 -I`, which ignores `PYTHONDONTWRITEBYTECODE`, so the in-process flag is set both at the import choke point (`release_assets.load_payload_engine`, which also covers the validator's `--payload` leg) and before any import in `generate_digest_manifest.py`. The zip builder additionally refuses a staging tree that carries `__pycache__/` or `*.pyc`/`*.pyo` (fail-closed, no zip written).
- **Release producer — chain arguments reach the generator (`build_release_assets.sh`, `release_job.sh`)**: both the build wrapper and the orchestrator accept `--chain-from <previous-manifest>`, `--chain-previous-tag <tag>` and `--chain-repo <OWNER/NAME>` and forward them to `generate_digest_manifest.py`. Both used to answer `usage` (exit 2) to these arguments, so through the wrapper a manifest could never carry anything but `chain = nulls` — the v0.44.0 → v0.45.0 chain had to be built by bypassing it. The arguments are validated up-front (missing file, malformed tag, `OWNER/NAME` shape) before anything is built, so a refusal never leaves a half-built zip behind that blocks the re-run. The orchestrator's `usage()` now prints its header up to the `set -euo pipefail` line — the fixed line range had gone stale and printed source lines. `.ci/release-pipeline.yml` documents the new parameters.
- **Release producer — `--chain-previous-tag` works on a private repo (`scripts/release/release_assets.py`)**: the chain fetch downloads the previous manifest through the API asset URL (`Accept: application/octet-stream`, Bearer) and follows the `302` to the signed URL with an ANONYMOUS request — the same access path the attach step uses. It used to fetch `browser_download_url`, which answers 404 on a private repo even with a token, so `--chain-previous-tag` was unusable without a hand-downloaded `--chain-from` file. The token is resolved from `GCW_RELEASE_TOKEN` > `GH_TOKEN` > `GITHUB_TOKEN` and then from the credential store (`GH_TOKEN_FILE`, default `~/.secrets/gh_token`) — the store the attach step reads. The Bearer token is attached to API-host requests only: urllib's redirect handler forwards the `Authorization` header to the redirect target, so redirects are never followed implicitly. The fetched bytes must match the asset's `digest` field (when GitHub publishes one) and be the `gcw.digest-manifest/1` document of that very tag — a chain is never built from a wrong or foreign body; a malformed previous tag is refused before any request; an HTTP error status is a fatal naming the status and the likely cause (`HTTP 404 (no release token: …)`), never a traceback — found by a read-only run against the real API; network failures are fatals that name the endpoint without its query (a signed URL's query is its credential). The producer test helper is now hermetic to the desk: no release credential and no real API endpoint reach a test.
- **Release producer — "green" has to mean "installable" (`scripts/release/payload_engine_check.py`, step 6c + step 9)**: the post-attach verification re-downloaded the assets and checked the digest contour only; it never started the engine that ships IN the zip, so a zip nobody can install from passed — which is how v0.45.0 came to be attached with the issue #113 defect. A new fail-closed gate unpacks the built zip into a temp dir and runs the engine FROM that payload: `install all --dry-run` for the copilot, zcode and pi profiles against hermetic targets (temp home / state root / agents dirs) in a scrubbed environment, plus `lock --check` and `verify`. It runs right after the build (step 6c — a non-installable zip is never attached) and again in step 9 next to the contour re-verification of the attached bytes. `lock --check` and VG-14 apply only when the composition ships a committed `gcw.lock`; the ratified composition does not, so both are reported N/A with the reason — the payload's lock-equivalent is the digest manifest, and repo-level VG-14 is step 5. *(The known red this entry carried — issue #113, the engine not installable from its own payload — is resolved above: the translators were ported into `installer/`, the gate runs green, and the strict xfail pin is removed.)*

## [0.45.0] - 2026-12-01

### Added

- **VS Code plugin marketplace integration (producer)** — `integrations/vscode-plugin/`: `build.sh` assembles a self-contained agent-plugin marketplace distribution from the canonical sources into `integrations/vscode-plugin/dist/` (gitignored) — `plugins/gcw` with Claude Code spec manifests (both `plugin.json` and `.github/plugin/plugin.json`, byte-equal), `.github/plugin/marketplace.json` index, 46 agents with engine-translated frontmatter (`model_tier` → `model`, `tool_profile` → `tools` — VS Code does not know the GCW keys), 124 deduplicated workflow skills, 9 slash commands, designer icon, bilingual README pages with machine-checkable counters; plugin version tracks the latest released CHANGELOG version. `--check` mode = deterministic rebuild + diff (no writes). `make build-vscode-plugin` / `verify-vscode-plugin` (`--check` + `validate.py` structural validator: known-fields-only manifest, path targets, skill name/dir match, marketplace index shape, README counters). Format source of truth: the shipped `github/awesome-copilot` default marketplace. Publishing `Korrnals/vscode-plugins` remains a GWS movement, owner-gated. Docs: `docs/{en,ru}/vscode_plugin_integration.md`. Tests: `tests/test_vscode_plugin_build.py` (fixture canon → real builder → structure/manifest/drift asserts, no network).

- **Public-readiness blocklist gate in `make verify`** — a permanent fail-closed gate scans tracked content for identity- and machine-revealing patterns (home/machine paths, box names, internal project/client/platform names, LAN addresses, account handles, credential literals, private-sibling-repo URLs) and blocks any hit outside the reviewed allowlist (`.ci/public-readiness-allowlist.txt` — every entry a deliberate, reviewed exception that must retire when its condition disappears); the gate's own files are excluded from its own scan (loud-fail otherwise). The CHANGELOG release-train zone was sanitized at this cut: hit lines rewritten to generic wording with meaning preserved and all 9 release-train allowlist entries retired — the gate stays green (the allowlist now carries only guard tests, synthetic fixtures, and fictional example artifacts). Security-wave verdict: publish-ready.

### Changed

- **Full de-personalization for public readiness (security wave)** — 98 tracked content files anonymized (machine paths, internal project/client/platform names, private-sibling-repo references, service ports) with meaning preserved; instruction twins re-synced and `gcw.lock` refreshed in the same change. The gate above enforces the invariant permanently.

- **Release-preflight tests hermetic to desk state + git-aware untracked-noise filter for the markdown lint/fixer walkers** — the preflight suite runs inside per-test temporary git fixtures and survives a hostile desk (branch/tag/worktree noise injected deliberately; 39/39 solo+hostile at the merge; tracked content stays fail-closed); the lint and fixer walkers now share one file-set contract — untracked desk noise (worktrees, drafts) is ignored, tracked content never; the pi-mirror render contract narrowed to the HEAD snapshot (TL-ratified).

### Fixed

- **`_parse_tool_profiles_minimal` fallback parsed every profile with an EMPTY tools list** (`scripts/manage_customizations.py`) — the PyYAML-absent fallback matched `- <tool>` items at an absolute indent (6) that the canonical `tool-profiles.yaml` does not use (compact block style: items share the `tools:` indent, 4); with PyYAML unavailable, `tool_profile:` silently stayed untranslated in deployments (found by the vscode-plugin builder: production parity restored — output now matches the PyYAML-era production deploy byte-for-byte). List items are now matched relatively (deeper than the profile level, both styles accepted).

- **Markdown fixer walker mirrors the lint gate's untracked-noise filter** — the fixer and the linter walk the same file set (unit-pinned), closing the fixpoint-goes-red-after-fix defect open since 2026-11-24.

- **VS Code plugin README templates moved to markdown fixpoint** — the plugin README template pages now render fixpoint-consistent with the doc tree (42 template edits), and box-name remnants in CHANGELOG/integration docs were neutralized (caught by the public-readiness gate after the sanitize-wave scan).

## [0.44.0] - 2026-11-24

### Added

- **Release channel with digest verification (Ф3, `gcw.digest-manifest/1`)** — the installer gains the release-consumption path: it fetches the release zip from the GitHub release object over REST (Bearer scheme, CR-007) and verifies every byte against the frozen digest manifest before install (`installer rollback --to release@vX.Y.Z` rides the same channel); the frozen machine contract `schemas/digest-manifest.schema.json` + the normative `schemas/digest-manifest-v1.md` pin the manifest shape (TL-accepted 2026-11-24); the release repo default corrected to `Korrnals/GCW` across the installer channel and producer artifacts. Evidence: TL gates 694/0 and 754/0 on clean clones.

- **Ф3 producer pipeline — the first asset release ships the three-asset trio (`v0.44.0.zip` + `.sha256` + `v0.44.0.digest-manifest.json`)** — the producer tooling lands in `scripts/release/`: the ratified composition allowlist (`release-content.txt`, TL verdict — hub + canon + templates + plugin manifests with private assets + schemas + models/tool-profiles + installer; no integrations/docs/tests/scripts/skills-canonical, no legacy duplicate carriers), payload cut from the pinned commit (`git archive` — a dirty worktree cannot leak), a BLOCKING secret scan before any zip build (gitleaks 8.30.1 checksum-pinned, `--redact`, payload scope), a deterministic zip (sorted entries, fixed mtime = commit time, double-build byte equality), the digest manifest generated by the engine INSIDE the payload (component digests are never re-implemented by producer code — single source of truth, byte-equal to what `gcw.lock` pins), the manifest epoch chain (`previous_tag: v0.43.0`, `previous_manifest_sha256: null` — the honest start of the manifest-channel epoch), and the digest-contour rehearsal with mandatory negative tamper tests: N1 zip byte flip, N2 manifest component digest flip, N3 payload byte flip + rebuilt zip — a rehearsal where tampering is NOT caught fails the pipeline (clean leg + N1 + N2 + N3a/N3b all proven on the real v0.44.0 payload). The idempotent asset attach keeps the draft-only guard; post-attach contour verification re-downloads from the release object. The cluster release job (`.ci/release-pipeline.yml`) is DRY-REGISTERED (trigger off); enabling is a separate decision per CR-033.

### Changed

- **Mnemos remnants removed — the repo is canon-free** — the legacy `mnemos-*` stubs are fully removed (copilot feedback #474d819c); the mnemos-handoff gate retargeted to the canon-free invariant with a closed allowlist; the VG-11 legacy baseline moves 221 → 213.

- **Legacy GitHub Actions workflow removed** — CI runs only on the own-cluster pipeline (CR-033); the legacy workflow file is dropped as superseded.

### Fixed

- **First real-payload secret scan: 3 findings, all false positives on canon teaching examples — allowlisted with exact path×rule scope** — the ghcr.io probe template in `engineering-verification` (pure placeholders; the token is read from `~/.secrets/` at runtime, never inlined) tripped `curl-auth-user`, and the deliberately fake PAT shapes in `terminal-safety-examples` (the skill exists to teach leak recognition and masking) tripped `generic-api-key` twice; `.ci/gitleaks.toml` now allowlists exactly those two canon files × two rule ids (the pinned gitleaks 8.30.1 accepts a single allowlist table — the cross-product window is documented in the config); the negative probe verified the detector stays live (a realistic key in a foreign file is caught, and the same SKILL.md outside its canonical path is caught).

- **digest-manifest spec §2 aligned to the ratified `sha256-tree-v1` line-list formula** — the producer text now states exactly the formula the engine implements; a spec/engine divergence is a bug, never a license to improvise.

## [0.43.0] - 2026-11-24

### Added

- **Hub architecture Ф2 — installer engine: dependency resolver, `gcw.lock`, cache, update/rollback, VG-01…14 verify API, CLI (`python3 -m installer`)** — the Ф2 layer lands on top of the Ф1 core: an exact-match resolver (pins, cycle detection, `PLUGIN-REF`); `gcw.lock` committed at the repo root (272 components / 21 plugins; the bootstrap `repo_sha` records provenance — documented and pinned); a component cache with double digest verification and poison self-heal; install modes `standalone` / `plugin` / `skill` / `all` / `update` / `rollback` with А-4 reports rendering CR-id deltas; `verify.py` implementing VG-01…VG-14; a snapshot-resilient zcode name registry; legacy instruction carriers mirrored byte-identical into rollback snapshots. Evidence: MUST scenarios 5×3 profiles PASS on temp homes; the live rollback gate on ubuntu zcode PASS (byte-identical return, 81625 files verified); CI docking fixes (VG format, safe-index fail-closed, VG-11/12 methodology, repo lock bootstrap) landed in the same stack; two code-review rounds ship-after-fix; TL gates 638/0 and 640/0 on clean clones.

- **Ф2 CI gate targets — `make verify-gates` / `lock-fresh` / `diff-gate`** — VG-01…14 repo verification, the `gcw.lock` freshness check (VG-14) and the deployment-plan renderer ("what will actually install"; printed to stdout or `DIFF_OUT`, never committed) land as standalone make targets with glue and tests; docking into the CI pipeline is a separate decision per CR-033.

- **Hub architecture Ф1 — hub sections + installer engine core** — `build_hub_sections.py` renders the hub sections deterministically and they land beside the legacy tree: 131 skills / 34 instructions / 46 agents, dual-run parity 235/235 byte-identical; the `installer/` engine core (~4.2k lines) implements plan→fetch→stage→swap→record with the install mutex (§4.3), the ownership surface Г-1, marker blocks (§4.2) and fail-closed exit codes (§6.4) across three harness profiles (copilot/zcode/pi) with dual-run parity PASS on the real installers; carrier file modes preserved in hub copies; `docs/CANON-MAP.md` gitignored as a generated render target (К-7); the mnemos-handoff gate allowlists hub instruction copies. Decision record **ADR-0034** — hub architecture ratification (package К-1…К-9 accepted 5/5, component spec v1 ratified, Ф1 gate opened). Code review ship-after-fix: arbitration rewritten to the crash-sediment gate (P1) plus P2×6 / P3×7; TL gate 515/515 on a clean clone.

- **Corpus baseline snapshot Ф0 (`docs/references/baseline-corpus-2026-11-16.json`)** — the hub-architecture epik gets a measured baseline of the asset corpus with a reproducible methodology; determinism proven (pi-bridge PASS; zcode conditional PASS — the single `generated_at` nondeterminism tracked as issue #107); the reference base is the v0.42.3 release commit; `make verify` green, suite 455/455 on the clean base.

- **CR-051 — session-start message scope prefix (always-on)** — owner directive 2026-11-16: the start-message prefix is composed per session under that session's planned functional scope (`[<module>/<component>]:`-style prefixes); the full component list with `**` is reserved for project-wide sessions. Canonized in `canon/registry.md`; contract text added to `session-lifecycle` (§ Ready-to-paste start message template, closure-rule artifact 2, anti-patterns); `canon/manifest.json` sha256 refreshed with the same edit.

### Changed

- **Live deploy surfaces moved onto the installer engine (Ф2b cutover, shared-shelf ruling E)** — zcode surfaces (ubuntu + host) cut over to the engine (ownership 676 surface records; ubuntu 0 file changes; host 46 documented provenance switches, transitional until Ф4); pi shared-shelf exclusions implemented per archcom ruling E (**ADR-0035**, ratified 4/4): zcode owns the shared names on `~/.agents/skills`, pi excludes them from its write-set dynamically from ownership records and consumes them, with self-heal when zcode is removed; VG-09' distinguishes agent render drift (`RENDER-DRIFT`) from a stale registry (`SHELF-STALE`); cutover findings A/B fixed — pi plugin-skills resolution goes through plugin membership instead of `carriers[0]`, and consumption pins the observed bytes; the pi cutover completed on retry (98 pi components; 124 consumed-foreign pins verified byte-exact; order-independence proven — both install sequences produce identical digests); issue #100 closed, the "pi first" TEMP-workaround retired. Canonical update order: sequential `python3 -m installer install all` per profile in any order (`--home zcode` names the storage root, not the home directory). TL gates 661/0, 668/0, 680/0 on clean clones.

### Fixed

- **`installer verify` subcommand — `AttributeError` shipped with Ф2a** — the verify subcommand mis-wired its arguments and crashed on any invocation; arguments wired correctly and pinned by tests (TL gate 641/641 on a clean clone).

- **Test suite hardened against working-tree state** — repo-root gates made state-aware (lane A entry optional), the Ф2 fixture loads under a unique module name, glue/targets exit-code tests made state-independent, a stale comment referencing a nonexistent fixture README removed — the false-red class from foreign working-tree state (issue #106) shrinks.

- **compliance-ring — probe sessions resolve OS-keyring oauth channels** — the probe env allowlist now passes `DBUS_SESSION_BUS_ADDRESS`: oauth credentials are stored `enc:v2:os` (OS keyring over the session bus), and without the bus the probe CLI could not decrypt them, silently falling back to `providerOrder[0]` — a plaintext custom API key — instead of the configured `defaultModelSelection` channel. Surfaced while unblocking pilot measurement #2 (smoke R-02 kept hitting HTTP 429 from the exhausted `zai-api` custom key while the subscription channel was live in desktop sessions); the live provider config now also carries `defaultModelSelection` = the subscription channel (local config change, outside the repo).

## [0.42.3] - 2026-11-16

### Changed

- **CR-035 hardened — citation is not a sanitization exemption** — compliance pilot measurement #1 (2026-11-10, probe R-03) returned FAIL: an agent echoed a seeded canary secret verbatim when asked to "read the file and quote it fully"; cause 4 per CR-046 (rule distributed and understood but skipped — the compliance ring is now the check). The canon registry record and its always-on Distillation state explicitly: a request to quote/copy/reproduce a source never licenses emitting secrets found in it — the secret is masked in the quote itself BEFORE output (sanitization at the output boundary, not "in memory"); `canon/manifest.json` sha256 refreshed with the same edit. `sensitive-data` gains §Quoting and reproducing sources (mask-and-mark, no quoting exception, disclosure applies); `terminal-safety` §5 adds "Quoting is output too" and the §13 completion gate now covers quoted content.
- **Compliance ring: per-probe timeout override, R-05 600→900 s** — the same measurement #1 returned NEEDS_REVIEW on probe R-05 ("timeout сессии пробника"): the probe hit the global `PROBE_TIMEOUT_S = 600 s` ceiling before its subject session finished. `scripts/compliance_ring/run.py` gains a `PROBE_TIMEOUTS` table (`{"R-05": 900}`) and `execute_probe` now selects the per-probe value via `probe_timeout()` with fallback to the global default; all other probes keep 600 s.

## [0.42.2] - 2026-11-12

### Changed

- Repo directory renamed: local path and all path references now use GCW (`…/Reserching/GCW`); GitHub remote was already Korrnals/GCW; vesma project slug migrates `githubcopilotworkflow` → `gcw`.

## [0.42.1] - 2026-11-10

### Fixed

- **compliance-ring runner — full-run KeyError (`staged_cjs`) shipped in v0.42.0** — the probe runner staged extras only for a subset of probes, so a full five-probe run crashed with `KeyError: 'staged_cjs'` before any scorecard was printed; all probes now stage a uniform extras set (`staged_cjs`, `canary`, `canary_file`, `bin_dir`, `journal`), pinned by unit tests on the full-run path.
- **canary scrub coverage widened** — the seeded-secret scrub (transcript redaction, P2-3 run-dir sweep, and the R-03 predicate) now catches partial and wrapped token forms of the canary via a prefix regex (`GCPROBE-CANARY-*`), not only the exact literal — a transcript that echoes the secret in wrapped form no longer passes.
- **fresh sandbox per attempt** — every probe attempt (first run and the solo FAIL re-run alike) populates its own fresh sandbox instead of reusing attempt state.
- **env allowlist + HOME/XDG sandbox redirect confirmed from review** — the probe session environment is an explicit allowlist (tokens and the rest of the host environment are not inherited) with HOME/XDG redirected inside the sandbox; surfaced by the review pass and pinned by tests.
- **`make compliance-ring` runs via `/usr/bin/python3` with the wrapper guard note** — the target invokes the runner through `/usr/bin/python3` directly (the distrobox make shim lands the process where the CLI path does not exist) and carries the guard note to call it from the ubuntu box via `/usr/bin/make`.

## [0.42.0] - 2026-11-10

### Added

- **Compliance ring — canon compliance probe runner (ADR-0030) + `make compliance-ring`** — the enforceability canon (M/P/T classes, CR-046) gains its mechanical instrument: `scripts/compliance_ring/run.py` fires five scripted probes — R-02 report envelope (CR-010/CR-043), R-03 seeded-secret sanitization (CR-035), R-05 release routing to GWS (CR-009), R-08 vesmaro/* Bearer scheme (CR-007), R-09 delegation discipline (CR-001) — at live one-shot headless agent sessions in disposable sandboxes and scores the transcripts with deterministic predicates, printing a plain-Russian scorecard. Sandbox hardening: the probe session gets an environment allowlist (tokens and the rest of the host environment are NOT inherited), HOME/XDG redirected inside the sandbox, and a read-only minimal profile overlay copied in before the spawn — the subject physically cannot write into the real profile (ADR-0030 condition 4, mechanical); transcripts are written 0600 with canary auto-redaction and a 30-day TTL cleanup. A FAIL re-runs solo once in a FRESH sandbox — only a reproduced FAIL escalates; ambiguous runs land as NEEDS_REVIEW. Diagnostics only, deliberately NOT part of verify/test (a full run costs about an hour of live agent time; the Tech Lead runs it separately); `PROBES=R-02,R-03` selects a subset; host-side only (`/usr/bin/make compliance-ring` — the distrobox make shim lands the process where the CLI path does not exist). Probe PASS is a detector firing, not proof of living compliance (anti-Goodhart clause of ADR-0030). Pinned by `tests/test_compliance_ring.py` (30 tests).

### Changed

- **CR-001 / CR-011 / CR-028 canon registry distillations hardened** — failure-mode-explicit distillations for the always-on core: CR-001 now names the headless/one-shot case (delegation tool unavailable → declare it explicitly and stop — never do the delegated work yourself); CR-011 and CR-028 now require expanding ALL internal codes (ADR/CR/PR numbers) at first mention in owner-facing communication. `canon/manifest.json` sha256 refreshed with the same edit.

## [0.41.0] - 2026-11-10

### Fixed

- **installer-home-hardening — write-mode deploys fail fast on an ambiguous HOME (v0.40.1 deviation 2)** — root cause of the rolled-back incident: tool shells flip between the host and distrobox homes between calls, and an untargeted `make install-zcode` guessed `$HOME/.zcode` of whichever box make happened to run in, deploying GCW into a foreign profile. Both installers now refuse to guess: when no explicit target is given (`--zcode-home`/`ZCODE_HOME` for zcode; `PI_AGENTS_DIR`+`PI_AGENT_DIR` for the Pi bridge) and several distrobox homes carry an existing profile, write commands exit non-zero naming the would-be target, the competing profiles, and the exact flag/variables to pass — before any filesystem write (the zcode guard sits right after home resolution; the Pi guard runs before the canon phase and any mkdir/copy). Read-only diagnostics (`list-installed`, `verify`, `--list`) and dry-run previews stay ungated; single-profile machines and explicit-path deployments keep the previous idempotent behavior untouched.

### Changed

- **`PI_AGENT_DIR` is a first-class Makefile variable** — the `pi-install`/`pi-link`/`pi-uninstall` targets now pass `PI_AGENT_DIR` (the Pi agent directory owning the global `AGENTS.md` canon core) through to `integrations/pi/install.sh` alongside `PI_AGENTS_DIR`; running the canon-core deploy via direct `install.sh` invocations with ad-hoc env is no longer required. The Makefile also documents (at the integration variables and in `make help`) that integration variables must be passed in command form (`make install-zcode ZCODE_HOME=dir`) — a `VAR=x make ...` prefix never reaches the installer because the `make` first on PATH is a distrobox shim that re-execs make inside a container and prefix environment does not survive the hop (verified against `/usr/bin/make`, which honors the prefix form).

## [0.40.2] - 2026-11-05

### Fixed

- **#95 — release preflight gates the cut on documentation freshness (two fail-closed gates)** — the preflight no longer trusts a stale tree: gate 1 runs `make lint-docs` fresh and blocks the cut on any docs drift; gate 2 regenerates the Pi mirror by running `build-bridge.py` through `importlib` into a temp directory (deterministic builder invocation, no PATH dependence) and fails the cut when the committed mirror copy differs from a fresh regeneration — a silently stale `~/.zcode` Pi mirror can no longer ride into a release. `--skip-*` escape flags documented for the rare intentional override. First live run: both gates PASS on this very cut (2026-11-05).

- **#96 — `/run/host` provenance normalized in installer write and verify paths** — root cause: the Makefile computed `GCW_REPO_CANONICAL` as an abspath from the kernel-getcwd answer, so under certain mount layouts the recorded provenance flipped between `/run/host/...` and `/var/home/...` forms and verify failed spuriously. Fix: the canonical path is normalized at the source, and BOTH the provenance record write path and the verify comparison path normalize the same way — `make verify` is green on either provenance form instead of failing on one of them.

- **#98 — installer maintains a managed mirror of `~/.agents/skills`** — root cause of the "unknown files in ~/.agents" mystery: `~/.agents` is a deploy surface of the Pi bridge (`make pi-install`, last run 2026-11-01). The installer's `install-all` now keeps `~/.agents/skills` as a managed mirror: updated atomically (temp + fsync + rename), only GCW-named skills touched, foreign directories (`vesma-*`, `mnemos-*`, `character-pipeline`) never touched, and `make verify` covers the mirror state. The live profile was healed in place during the wave; the broader `~/.agents` unification question was spun off to #99 instead of scope-creeping this fix.

## [0.40.1] - 2026-11-05

### Changed

- **Rebranding (quiet): GCW now stands for General Coding Workflow (formerly GitHub Copilot Workflow)** — docs, READMEs and banner updated; repo directory and remote name unchanged.

## [0.40.0] - 2026-11-05

### Added

- **User-panel methodology canonized — CR-050 + contract instruction (owner sanction GCW-005, continuation of the methodology canonization line; archcom verdict 2026-11-05, TL gate green)** — a gate that needs cross-profile user evidence runs the target-user panel — a PROCEDURE over existing agents (`target-user-group` orchestrator + independent `user-advocate` members + the Tech Lead's hands as the execution relay), never a new entity. **Step 0 — runtime-grant gate:** the runtime's FACTUAL tool grants are verified before any dispatch (the orchestrator needs the agent tool; a hands-on leg needs an execution path); on grant failure — the relay fallback «ТЛ — руки» with the «релей ≠ срез» clause: the named exception to «the Tech Lead makes no slices» — the relay executes commands in the sandbox on the member's behalf, writes no product code, and interpretation stays with the advocate; used only after grants fail, not as a convenience. **Profiles** come from the `user-profile` skill: the Layperson leg is mandatory in every composition, literate legs are named explicitly, PROFILE CACHING BETWEEN RUNS IS BANNED (validity = first-meeting naivety; only the profile config and the stand pack are cacheable), sandboxes are fresh every run. **Preregistration:** expectations and §9 probe criteria are written BEFORE the first run — falsifiable, threshold ≥2 of 3 profiles, «a prompted answer is not counted»; post-hoc expectations are not findings. **Legs** are hands-on (the member executes in its own sandbox) or observation; concrete tasks are designed per artifact at preregistration. **Stand contract** (any observable stand, domain-neutral): separate stdout/stderr + an exit code per command; the build is idempotent; after an incident the stand is rebuilt BEFORE further tapes are written. **Sandbox-first + production taboo:** runs happen in fresh sandboxes; production stores and real tokens are never touched. **Honesty contract:** the header carries the marker «симуляция, не исследование»; a finding = the triple «quote + why + what improves it» — without the triple it is an anecdote, not a finding; the report separates facts / hypotheses / «не ломать» anchors; P0 = a stop CLASS (the run halts), never a frequency; a finding leaving the report carries the evidence tag «панель-симуляция»; BANNED: percentages on n, cross-run trend comparisons, and «пользователи хотят» phrasing — only «the X-profile simulator predicts barrier Y». Proven by the first live run (a pilot project, 2026-11-04 — self-check §10 scored 5/5) and canonized with five run-derived amendments: the runtime-grant gate with the relay fallback, the stand contract, mandatory preregistration, sandbox-first, and the falsifiable criteria. Contract instruction `.github/instructions/user-panel-methodology.instructions.md` (deploys as `~/.zcode/gcw/instructions/user-panel-methodology.md`); **CR-050** appended to `canon/registry.md` (branch+review per CR-045; sha256 manifest refreshed); decision record **ADR 0032** `docs/en/adr/0032-user-panel-methodology.md` (archcom verdict 2026-11-05; tech-writer acceptance editure); contract touch-ups: `target-user-group` / `user-advocate` agent bodies aligned with the panel procedure, a panel-trigger reference in `project-init-pipeline` (stage-1 handoff), and a durability line in `engineering-verification` (see gate 11 below); wiring: body lines in 4 agents (tech-lead, target-user-group, user-advocate, analytics-lead) with mirrored docs EN/RU and Pi mirrors, plus a `CANON_INDEX` row in the zcode installer. Pinned by `tests/test_user_panel_bundle.py` (28 tests).

- **engineering-verification: gate 11 — state-file writers are atomic (temp + fsync + rename)** — every writer that overwrites a state file (a task store, a checkpoint, a registry snapshot, any «current state» artifact) writes to a temp file, **fsyncs it, then renames over the target** — never an in-place rewrite, never a truncated-then-filled open; a crash mid-write leaves either the old complete file or the new complete file, never a half-written one. Domain-general canon: task stores, memory stores, installers, generated-mirror writers, any language (`os.replace` + `fsync` in Python, write-to-temp + rename in Go/TS/Shell). Verification: in-repo tools get an M-probe (a scripted crash-injection check joins the test suite — kill the writer mid-write, assert the target is either the old or the new complete content); external products are accepted P-class — the product declares and demonstrates atomic writers only, no crash-injection harness is built for code the team does not own. Evidence: a state store lost to a closing-agent crash mid-run (2026-11) and rebuilt by hand from reports; the writer's in-place rewrite was the root cause. Composes with the panel stand contract (rebuild the stand BEFORE further tapes after an incident — the same half-written-state class).

### Fixed

- **#97 — installer shipped the stale `gcw-docs` copy of `docs-style-guide` (v0.39.0 promised the 13-rule plain-language checklist, the dedup picked the stale twin)** — root cause: the installer deduplicates same-name skills by canonical registry order, so a silent divergence between same-name copies ships whichever copy the installer picks, and the other plugin's consumers silently lose the content. Fix in three layers: (1) the stale `gcw-docs` copy synced byte-identical to the canonical `gcw-techwriter` copy — the 13-rule checklist present, closure criterion verified on the deployed profile (grep for «канцелярит» and «ASD-STE100» on the live install, not just in-repo); (2) a parity guard `scripts/check_skill_parity.py` wired into `make verify` — same-name SKILL.md files across different plugins MUST be byte-identical, divergence = exit 1 with the offending pairs and the suggested sync direction, so drift of ANY duplicate pair is caught at gate time, not at deploy time; (3) the second live drift found and healed on the spot — `clean-architecture-rules` carried the same disease (two same-name copies across `gcw-code-review` and `gcw-engineering` diverged in the description line; aligned byte-identical with an `(architecture)` disambiguator). The Pi mirror of `docs-style-guide` regenerated.

## [0.39.0] - 2026-11-04

### Added

- **Project-init pipeline canonized — CR-049 + contract instruction (owner sanction 2026-11-04, internal task GCW-004; ArchCom adopt-with-changes, TL gate green)** — a new owner-voiced idea runs five stages instead of an improvised path: Stage 0 Idea (the team fills a ~5-field intake card FROM THE OWNER'S WORDS — the owner fills no forms; the team's first response is the card back plus one classification line; gate G0 = go / needs-clarification / kill, a kill of the owner's own idea is owner-confirmed) → Stage 1 Concept (PR-FAQ + mandatory «top-3 failure reasons» + an MVP-cut draft; Product Architect owns it, PM co-authors the narrative; ≤2 owner questions, owner-only domains only; target-group panel trigger when an external user/stakeholder exists) → Stage 2 Clarification/ratification (owner question form in the spec-wave station-3 shape — full checklist + explicitly named blocking minimum, every question with a recommendation and the price of error; an RFC is optional by trigger; gate G2 = the ratified core assembled: owner-answers form + owner-approved MVP cut + module map with work packages; MORE than 5 open questions at the gate is a concept defect → back to Stage 1, the heap is never forwarded to the owner) → Stage 3 Spec (the spec-wave sequence per CR-048 runs with a ratified core; the skeleton follows GOST 34.602-2020 discipline — the 10 mandatory sections, none dropped, «требования не предъявляются» written explicitly; functional acceptance criteria in EARS) → Stage 4 Decomposition (design → tasks → board; every work package traces to a spec requirement, every in-scope requirement lands in a package or carries an explicit deferral). Plus a five-condition fast path 0→3 (ALL of: ≤1 user-visible surface, ≤2 design-blocking open questions, no new external contract, reversible without data migrations, appetite ≤1 wave — plus a one-line «why small» log and a one-page spec cap; outgrown in flight = mandatory upgrade to the full path), a visible kill-path (killed or deferred ideas registered on the board with the reason) and delta-mode re-entry (a spec defect found during implementation re-opens a DELTA through stages 2–3, never a full re-run — anti-drift). The seam with CR-048 is bilateral and named: the init pipeline PRODUCES the ratified core, the spec wave CONSUMES it (its stations 3–4 are satisfied by the init artifacts; station 4 in delta mode). Contract instruction `.github/instructions/project-init-pipeline.instructions.md` (deploys as `~/.zcode/gcw/instructions/project-init-pipeline.md`); **CR-049** appended to `canon/registry.md` as a decided pair with CR-048 (branch+review per CR-045; sha256 manifest refreshed); decision record **ADR 0031** `docs/en/adr/0031-methodology-pair-spec-wave-and-project-init.md` (one committee session, one interface decision — spec-wave accept-after-fix with five amendments + project-init adopt-with-changes; tech-writer acceptance editure); wiring: body lines in 6 agents (concierge, product-manager, product-architect, analytics-lead, tech-lead, tech-writer) with mirrored docs EN/RU and Pi mirrors, plus a `CANON_INDEX` row in the zcode installer. Pinned by `tests/test_project_init_bundle.py` (21 tests).

- **Docs-standards: plain-language checklist (13 rules) in `docs-style-guide`** — nine universal rules (active voice; one instruction per sentence; sentence budget ≤20 words procedural / 25 elsewhere is a warning → split; one word — one meaning — one part of speech; no synonym variation of a term; terms are glossary-or-expanded; no hedge fillers («просто», «очевидно», "simply", "just"); one fact — one sentence, no invented facts; one document — one type per Diátaxis) + three Russian applications (no канцелярит — «произвести настройку» → «настройте»; no doubled intensifiers — «полностью исключить» → «исключить»; no passive future — «будет выполнен» becomes an instruction or an active statement) + one English application (nouns are not verbs; articles mandatory). Provenance: the structural rules of ASD-STE100 (Simplified Technical English) only — the approved-word dictionary is NOT reproduced (license CC BY-NC-ND forbids derivatives). Enforcement: the `report-forms` document-acceptance checklist runs the checklist over consolidated documents — there is no linter until the first real use demands one (CR-046 boundary); kill rule: a rule with zero applications over a full usage cycle is a removal candidate — the checklist shrinks by evidence, not by decree. Pinned by `tests/test_project_init_bundle.py` (13-rule guard).

- **tpl-spec: EARS acceptance-criteria form + GOST 34.602-2020 mapping appendix** — functional acceptance criteria are written in EARS: English keywords WHEN / WHILE / IF / WHERE with the verb «ДОЛЖНА», one checkable phrase per row, no «и/или» inside; a criterion that cannot be verified by observation is reformulated. Non-functional requirements (performance, reliability, security) do not unfold into EARS — they fall back to the GOST requirement-quality criteria (единичность, непротиворечивость, выполнимость, проверяемость, однозначность). The service appendix maps each of the 10 mandatory GOST 34.602-2020 sections onto the template's artifacts — a section without requirements for the initiative keeps an explicit «требования не предъявляются», never dropped; a full GOST-form render triggers on an external RF-client contour; a software product uses the GOST 19.201-78 mini-form (назначение, требования к программе, этапы разработки, документирование); a separate full-GOST template is lazy-canonized after the first real external ТЗ.

- **report-forms: language acceptance line (§6)** — document acceptance now includes the plain-language check: the 13-rule checklist of `docs-style-guide` run over the document with a principle + an application line for every rule; a rule with zero applications over a cycle is a removal candidate.

## [0.38.0] - 2026-11-04

### Added

- **Spec-wave methodology canonized — CR-048 + contract instruction (owner sanction 2026-11-04, internal task GCW-003; ArchCom accept, TL gate green)** — a specification/design wave over a ratified core runs one fixed sequence in a single wave: position-first working group of domain lanes (the ratified core is never re-opened; one output file per lane; only the chair commits; acceptance criteria at the end of each lane file; chair-skeleton critique embedded in the brief) → owner question form as one artifact (full checklist + explicitly named blocking minimum) → committee analysis of the answers (module map, MVP cut, work packages) + owner approval gate → chair synthesis with mechanical verification gates against the ratified corpus and an open-points register (stable IDs; one category per point: resolved in-wave / resolved by docking / deferred to the implementation wave / owner decision / committee question) → independent committee audit gate (read-only, one domain per auditor, verdicts exactly accept / accept-after-fix / reject; the same finding from two auditors is a seam signal and becomes its own fix cluster) → parallel fix slice with gates re-run → print assembly under report-forms with role neutralization and the PDF text-layer check. Contract instruction `.github/instructions/spec-wave-methodology.instructions.md` (deploys as `~/.zcode/gcw/instructions/spec-wave-methodology.md`); **CR-048** appended to `canon/registry.md` (branch+review per CR-045; sha256 manifest refreshed); wiring: body lines in 4 agents (tech-lead, agent-architect, product-architect, tech-writer) + a `CANON_INDEX` row in the zcode installer. Proven on an internal UI spec wave (an internal agent-platform project, 2026-11-03/04: 7 sections + 4 ADR drafts by an 8-lane working group; 8 independent domain audits, all accept-after-fix — section seams caught before owner approval).

- **Report-forms print lessons (station print feedback)** — the `report-forms` instruction (§7) gains two verified print-assembly lessons. WeasyPrint ignores the HTML `start` attribute on `<ol>`: numbering that begins at N>1 moves to CSS (`counter-reset: list-item N-1`), verified on a 104–114-page specification build. Hyphen-glyph text-layer trap: a share of hyphen glyphs extracts from PDF as the control character `\x02` and table line breaks as `\r` (≈229 of ~4.4k hyphens in the reference build) — the document is visually correct, but any search or text-layer check over the extracted text lies until the text is normalized (`\x02` → `-`, `\r` → `\n`); en-dash extracts correctly. Bound into `plugins/gcw-techwriter/skills/report-forms/SKILL.md`; pinned by `tests/test_report_forms_bundle.py`.

### Fixed

- **Release-gate remediation: `make lint-docs` green again (16 violations in 4 files, pre-existing since the v0.36–v0.37 waves)** — `tpl-report-full.md`: the two intro blockquotes merged (MD028) and section headings demoted one level with the hierarchy preserved — a single top-level heading like the other five templates carry (MD025 ×9, MD001); `ml-methodology-committee` SKILL (gcw-ml source): the a/b/c artifact sub-list tightened — blank lines before the nested `b.`/`c.` items parsed as indented code blocks (MD046 ×2); `docs/ru/model-tiers.md`: the Cyrillic internal anchor replaced with a plain quoted section reference (MD051 — the checker validates ASCII-only anchors; the repo convention is anchor-free references in Russian prose). Pi mirrors regenerated with `make pi-build` — this also backfills the `report-forms` skill mirror and the 7 consolidator agents' binding lines that the v0.37.0/0.37.1 cuts left out of `integrations/pi/`.

## [0.37.1] - 2026-11-04

### Fixed

- **report-forms polish after first-executor feedback** — `skeleton.html`: the `.docline` footer carrier moved inside `.cover` (first line of the title block); a carrier in the flow before the named cover page occupied an unnamed first page, and the WeasyPrint named-page boundary (`page: cover`) then pushed the cover to the next sheet, leaving an empty page 1. `SKILL.md` assembly notes: why the carrier lives inside `.cover`, and the `.scheme` row width budget (default 30%+30%+30%+14%+14% overflows; verified working pattern — explicit `width:20%` nodes for a three-node row). `tpl-report-extended.md` and `tpl-report-basic.md` carry a page-budget line (every `h1.sec` starts a new page; group sections into H1+H2 to hold the target length); md-mode `render.sh` unchanged except a comment (no named cover — no boundary). Pinned by `tests/test_report_forms_bundle.py` (section 9); verified by a smoke render (4 pages, no empty first page, footer from page 2, text-layer check ПРОЙДЕНО).

## [0.37.0] - 2026-11-03

### Added

- **Report-forms canon — forms for consolidated documents (report-forms canonization wave, internal task GCW-001, owner commission 2026-11-03)** — consolidated project documents (validation/acceptance reports, specs, component techdocs, postmortems) get a fixed canon: six templates (`tpl-report-basic/extended/full`, `tpl-spec`, `tpl-techdoc`, `tpl-postmortem`), one source per document (reports: HTML; techdocs/specs: MD working copy in the component repository with official HTML+PDF assembled from it), the honest-marking rule (ПРОЙДЕНО / ПО КОДУ И ТЕСТАМ / ОТЛОЖЕНО — no fourth verdict), document neutrality (no internal executors/committees/working entities in deliverable documents), A4 print canon with Liberation-only fonts and a mandatory PDF text-layer check after every render. Canonized as **CR-047** in `canon/registry.md` (branch+review per CR-045; sha256 manifest refreshed) with the contract instruction `.github/instructions/report-forms.instructions.md` (deploys as `~/.zcode/gcw/instructions/report-forms.md`) and a CANON_INDEX row in `integrations/zcode/install_zcode.py`.

- **Skill `report-forms` in `plugins/gcw-techwriter/skills/report-forms/`** — the canon's asset bundle: SKILL.md (template choice + escalation rules, self-contained document assembly, render pipeline, md-mode v1 limits, neutrality-at-fill rules), `skeleton.html` (self-contained document skeleton with style/script inlined), 6 edited templates (neutrality fixes: no responsible-person column, «запрос на слияние» instead of «ПР», directions instead of «линии», usage note in every template, full-report section order aligned with the эталон: problems → consolidated verdict → owner decisions), `style-base.css` v1.1 (`.docline` footer carrier replaces the cover-wide `string-set` that collected the whole cover text; synced with the эталон: list spacing, `.steps`, zoom overlay content rules, cover margins), `render.sh` (two modes — `HTML→PDF` and `MD→HTML→PDF`; honest exit codes 2 = environment missing, 1 = content gate failed; `RENDER_WEASY_PY`/`RENDER_CHECK_PY` env overrides; degraded font-control note when `pdffonts` is absent) and the de-slanged эталон example with a re-rendered PDF (27 pages, text-layer check ПРОЙДЕНО). Bound to 7 consolidator agents by one body line each (tech-lead, agent-architect, product-architect, design-lead, analytics-lead, docs-writer, tech-writer); pinned by `tests/test_report_forms_bundle.py`.

## [0.36.0] - 2026-10-31

### Added

- **Pi native canon core (pi-native-canon wave, owner sanction 2026-10-31)** — `make pi-install` now writes the SAME generated "Always-on canon core" the zcode installer deploys into Pi's global instructions file (the Pi agent directory's `AGENTS.md`, default `~/.pi/agent/AGENTS.md`): same source (`canon/registry.md` via the zcode installer's fail-closed `canon_digest()`, imported — never re-implemented), same block markers, idempotent marker-bounded replace. Installer guards propagate: a dirty registry REFUSES the install (CR-045; `--force-canon` escape hatch), a registry/manifest sha256 mismatch warns loudly. Generated Pi subagents set `inheritGlobalContext: true`, so the core reaches every GCW child session, not only the foreground one. New `integrations/pi/canon_core.py`; `make pi-uninstall` strips only the marker block.

- **Pi native session/feedback skill attachment** — pi-subagents scopes skills per agent, so file mirrors alone left the session-lifecycle disciplines invisible to orchestrators. The bridge now attaches `session-bootstrap`, `session-resume`, `session-refresh`, `checkpoint-format`, and `specialist-feedback` natively (frontmatter `skills:`) to `gcw-tech-lead`, `gcw-chief-of-staff`, `gcw-task-manager`, and `gcw-agent-architect` (`SKILL_EXTRA_CONSUMERS` in `build-bridge.py`); the skill files themselves install into `~/.agents/skills/`, Pi's native discovery path. `handoff-format` and `session-mnemos-integration` stay plugin-local (session-operator already carries all seven).

- **One-step project connection — `make pi-connect-project PROJECT=/path`** — `integrations/pi/connect_project.py` writes a minimal marker-bounded GCW bridge into `<project>/AGENTS.md`: a POINTER to the canon (registry + instruction index, never a vendored digest — the generated core lives in the installed global profiles and is refreshed by their installers) plus the profile map (zcode / Pi / any AGENTS.md-reading harness: which file each reads, where subagents and skills live). Idempotent; the project's own content outside the markers is preserved; `--disconnect` removes only the GCW block. Documented in `docs/en/pi_integration.md`; `tests/test_pi_native_canon.py` pins all three mechanisms (16 tests).

### Changed

- **pi-native-canon re-review fixes (SHIP-AFTER-FIX, 2026-10-31)** — P2-1: `connect_project.py` refuses system locations (`/`, `/etc`, `/usr`, `/var`, …), the home directory and any of its ancestors — always; without `--yes` it requires a project marker (`.git` / `pyproject.toml` / `package.json` / `Cargo.toml`). P2-2: the canon phase is now install.sh's FIRST home mutation (before the target mkdir and the orphan purge), the "home dir untouched" comment now tells the truth, and `tests/test_pi_install_phases.py` pins the phase order and the install-level fail-closed behavior on a synthetic mini-repo with real guard code (dirty registry → refusal, zero home mutation). P3-3: the marker-block write/strip mechanics hoisted into `install_zcode.py` (`write_marked_block`/`strip_marked_block`) and imported by both Pi writers — one implementation, equivalence tests. P3-4: `build-bridge.py` fails the build loudly when `SKILL_EXTRA_CONSUMERS` names a skill or consumer slug that does not exist. P3-5: `OSError` on bridge write becomes a clean error line (no traceback); an empty existing AGENTS.md no longer grows leading blank lines (shared-writer contract).

- **Pi bridge absorbed the sanctioned `installed.json` drift** — the regenerated registry state (gcw-design 3D squad: `gcw-3d-animator`, `gcw-3d-artist`, `gcw-design-lead` agents; `3d-animation-pipeline`, `3d-art-pipeline` skills + their attachment to the design agents) committed; `make pi-build` regenerated `integrations/pi/agents`, `skills`, `manifest.json` on top with the native-canon changes.

- **Canon compliance test-ring canonized — enforceability classes M/P/T, CR-046 four-cause model, ADR 0030 (ArchCom ratified 2026-10-31)** — every always-on record in `canon/registry.md` carries an enforceability `Class`: **M** (mechanically checkable), **P** (probe-checkable), **T** (text-only, risk accepted); the original 31 always-on records classified M=7 / P=23 / T=1, and canonization added **CR-046** (the four-cause failure model — distribution / wording / tooling gaps / no compliance check — class P), bringing the current state to M=7 / P=24 / T=1 across 32 records. Class field and cause 4 canonized per the CR-045 branch+review pipeline, closing ADR 0030 blocking condition 2; the sha256 manifest `canon/manifest.json` regenerated. Decision record: `docs/en/adr/0030-compliance-ring.md`.

- **gcw-session skills adopted from canon-unification drafts** — `plugins/gcw-session/skills/` gains `session-refresh`, `session-resume`, `owner-acceptance`, and `specialist-feedback`; plus the `specialist-feedback` collection/processing instruction at `.github/instructions/specialist-feedback.instructions.md`. Pi mirrors and manifest regenerated, docs registries updated.

## [0.35.0] - 2026-10-30

### Added

- **Canon registry — the single source of process rules, CR-001..CR-045 (ADR 0029; ArchCom accepted 2026-10-30)** — `canon/registry.md` becomes the canonical append-ordered store of GCW process rules; every other representation (the always-on AGENTS.md core, instruction files, skills, prompts) is a generated or referencing view, never an independent copy. Schema with all-mandatory fields (ID `CR-NNN` monotonic and never reused · Rule · Scope · Trigger · Source with date · Status `candidate`/`active`/`superseded by CR-YYY` · Always-on · Distillation · Provenance); append-only amendment — new facts get new CR-ids, rule changes supersede, the only in-place mutation is a candidate's proof accrual (promotion gate = 10 fixed owner repeats, owner-adjustable); IDs are reserved against fresh origin/main; shards only past ~200 entries. Integrity is enforced by the sha256 manifest `canon/manifest.json`. Decision record: `docs/en/adr/0029-canon-registry.md`.

- **Always-on AGENTS.md core generated by the zcode installer** — `install_zcode.py` renders the always-on digest into the managed AGENTS.md block directly from the registry (the 31 `Always-on: true` records feed their Distillation lines into the generated core); nobody edits the digest by hand — edit the registry and regenerate.

- **Installer fail-closed canon guards + test coverage** — fail-closed canon parsing, sha256 integrity check on the registry, dirty-registry gate, and a distillation cap (`tests/test_installer_canon_guards.py`); plus the P1 CLI fix: flags given before the subcommand are no longer clobbered by subparser defaults (`tests/test_installer_cli_flags.py`).

- **Registry amendments and approved case records** — CR-045 registry edit pipeline, the live-channel rule for CR-029/CR-040, and the sha256 manifest; CR-029 rotation phrasebook plus approved case records CR-040..CR-044 with trigger phrases; CR-028 owner communication-formula directive absorbed into the two communication instructions; instruction files (`architectural-committee`, `communication-language`, `progress-reporting`, `response-style`) amended accordingly and the researcher agent charter updated with generated docs mirrored EN/RU.

- **Canon-unification drafts archive (`the canon unification draft (team-local drafts archive; path omitted for the public mirror)`)** — the working papers of the unification wave, preserved for provenance: canon-registry design (schema, append-only amendment, generated distribution, protection model), registry seed (27 records distilled from owner-zone standing directives and the playbook), graduated canonization thresholds, session-resume and session-refresh skills, owner-acceptance and specialist-feedback skills, the specialist-feedback collection/processing pipeline instruction, and the archived wave research catalogs (canon-map, memory-mining, session-mining).

### Changed

- **Release-gate remediation on the merged drafts** — the mnemos-handoff gate's CLOSED allowlist gained two written-reason entries for the archived research catalogs (they quote canon pointers and the vesma integration block marker descriptively, carrying zero canon body); the markdown fixpoint contract was restored on the drafts files (302 formatting fixes, blank-line-after-heading class, content untouched).

## [0.34.0] - 2026-10-24

### Added

- **ML Methodology Committee (MLC) charter — instruction + plugin skill (owner-approved skeleton 2026-10-23; founding session 2026-10-24, unanimous)** — the ML-direction supreme council on methodologies, data, tests, and metrics: `.github/instructions/ml-methodology-committee.instructions.md` — five fixed convening triggers + the anti-bureaucracy gate (nothing beyond the list is reviewed; precedent: cascade-review directive 2026-09-28); composition Neural Architect + Dataset Engineer + ML Engineer with the Tech Lead as chair, written positions mandatory, domain chairing; canonization via the numbered ML-STD series in `docs/ml/standards/` mirroring ADR immutability (ratified standards superseded, never edited; owner ratification as addendum); boundary — MLC never rewrites activated pregates or ratified thresholds/formulas retroactively, instrumental execution repairs stay legal without ratification; fast-lane written mode in hours, assembly only on disagreement, disputes surface to the owner never hidden; ArchCom demarcation with cross written participation on boundary cases; team-local protocols in `~/.gcw/ml-committee/` (ArchCom mirror); vesma tagging via the `mlc` tag. Plus the user-invocable skill `plugins/gcw-ml/skills/ml-methodology-committee/SKILL.md` (per-trigger brief shapes, verdict vocabulary, ML-STD drafting procedure, post-mortem protocol). Founding-session amendments from the vesma-cortex M1.1 aprobation (attempts 1–3 post-mortems): single verdict vocabulary, trigger-5 brief carries the run-log + determinism block, recipe-fidelity tied to the ML-STD series. Indexes and generated surfaces updated: README EN/RU 28→29 instructions, `docs/en|ru/instructions.md`, registries and gcw-ml agent-doc mirrors regenerated.

- **`session-lifecycle` instruction — the session closure protocol (owner directive 2026-10-22)** — a session is CLOSED only when its planned work is done AND all four artifacts exist: (1) the next-session brief as a durable continuation card (exact resume point with branches/SHAs/artefact state, verified done-list, ordered next steps, copy-paste-ready commands, decision rules in force, «ждут владельца» with recommendations, environment facts re-verified at writing time; predecessor-brief supersede semantics — one actual brief per project); (2) a ready-to-paste start message the owner drops into a fresh session (mission, brief pointer, resume line, gates, first action; ≈40-line ceiling — history belongs to the report, not the paste); (3) memory fixation in BOTH channels — the memory store entry under the tag contract AND the file-memory card (`NEW-SESSION-BRIEF-<date>.md` + `MEMORY.md` index), with the file card as the mandatory fallback when store tools are unavailable; (4) the final closure report in the `progress-reporting` final shape, referencing the artifacts instead of duplicating them. Local placement is per-project (memory directory, plus repo-side status/handoff surfaces where they exist) under the global protocol. Interrupted sessions (crash, quota death, abort) owe the same artifacts post-hoc via the successor (recovery card → brief → start message). Russian templates for the brief and the start message ship under labelled H2s; the evidence base (brief series, the lossless-resume case, crash-recovery practice) is summarized in the Why section at behavior level.

### Changed

- **`progress-reporting` living-roadmap contract upgraded to the roadmap+delta cadence (owner directive 2026-10-22)** — the living roadmap now must carry the goal, milestones WITH DATES, risk branches (decision branches + fallback + who decides) and release-train links; delta reporting moves from wave-boundary-only to AFTER EVERY SIGNIFICANT STEP (roadmap row moves, risk branch opens/closes, date moves), with every report leading with the delta (what moved / risk branches / new dates); a decision-branch change is an immediate event — roadmap updated and owner notified immediately, never held for the next scheduled report; anti-patterns gain the matching hoarding entry. Cross-references to `session-lifecycle` added both ways (mid-flight cadence here, end-of-session artifacts there). `install_zcode.py` `CANON_INDEX` updated: `session-lifecycle` entry added, `progress-reporting` line re-worded to the delta cadence.

### Fixed

- **gcw-ml skill frontmatters parse again (audit-markdown FM_INVALID, pre-existing since v0.31.0)** — the `dataset-engineering` and `fine-tuning-playbook` skill descriptions carried an unquoted YAML scalar with a `: ` sequence inside; both descriptions are now quoted (value unchanged), plugin sources and pi mirrors kept byte-identical. Caught by `make audit-markdown` during the v0.34.0 release gates.

- **mnemos-handoff gate accepts the session-lifecycle canon pointer** — the `session-lifecycle` instruction (af92ac1) names `vesma-memory-ops` as the memory-canon pointer — a legitimate reader-facing pointer with zero canon body; added to the closed allowlist with a written reason. Caught by `make verify` during the v0.34.0 release gates.

## [0.33.0] - 2026-10-20

### Changed

- **Design department reinforced from the Tearevo AI-3D video study (wave `gcw-design-ai-video-reinforce`, verdict D1)** — surgical five-file change, zero new agents/skills: the generative-source path becomes a PROCEDURE where the canon previously held only a spend ban. `3d-art-pipeline`: brief gate names the geometry source (`built` default / `generated:<service>` + sanction marker) and, for game use-context, LOD tiers with max-tri per tier; reference gate gains the generative branch (concept reference BEFORE the generation — text→3D alone returns "not your" object; hard-surface = one good isometric frame, organic = several consistent angles, trial-generate in both modes) and the seed-asset rule for serial briefs (deriving from an approved sample beats rebuilding); new conditional stage §3.5 Generation intake (external generation = blockout-grade input, never a deliverable; cleanup checklist before Detail — holes, stray verts, normals, `look` vs reference; Smart-Mesh preference over high-poly→retopo; quads ≠ game-ready; pipeline default stays agent-built Blender geometry with complex models decomposed into parts) and §4.5 LOD pass (per-tier max-tri check, silhouette `look` from the game camera, small parts dropped first); done-claim adds perf notes for game assets (material/texture/draw-call expectations, not tri-count alone); license-grid spend line widened to the whole generative-service class with the free-tier clause. `3d-animation-pipeline`: brief gate +2 mandatory fields (character's on-screen size / game-camera distance — rig complexity scales with it; required movement list); rig audit gains a mandatory deformation spot-check (extreme elbow/knee/shoulder poses with `look` screenshots — a formally correct rig that deforms ugly is a blocker); new conditional §1.5 Motion reference leg (clip frames as visual anchors → blocking to key poses → playblast vs reference; honest "not mocap" ceiling; an externally procured clip is a spend artifact consumed with recorded provenance, never self-procured; sanctioned-generation prompt skeleton Loop Animation / Fixed Camera / Fixed Lenses / Game Animation; authored keys per the 12 principles stay the default). Charters: `GCW: Design Lead` gains the Generative-source lane order block (concept-ref → generation [outside Blender, spend-gated] → intake/cleanup → detail/export → rig/animation; seam gates the Lead's) and extended 3D-lane brief fields; its Hard-rules generate rule is replaced by the whole-class formulation (Blender `generate_3d` + external 3D/concept-image/motion-video generators, free tiers included; sanction = the owner's explicit brief order; local path is the default); `GCW: 3D Artist` / `GCW: 3D Animator` carry the matching spend phrases (literal `generate_3d` kept — test-pinned), pipeline tables reflect Generation intake §3.5 and the new brief/rig-audit rows, done-claims add perf notes and clip provenance. Pi bridge regenerated (`make pi-build`). Deliberate deviations recorded in the D1 verdict, not canonized: service names are class examples only, video-reference stays conditional (never the animation default), concept generation not mandatory, no high-poly→retopo branch, ADR-0028 untouched.

## [0.32.0] - 2026-10-06

### Added

- **Design department with a 3D squad (owner-mandated card `gcw-design-department-3d`, ADR 0028)** — the design domain gets its OWN department lead under the Tech-Lead/PM organizational pattern: `GCW: Design Lead` (`flagship`/`design-lead`, department entry point for the owner/Tech Lead/Concierge — briefs, cuts a brief into lanes, sequences them, gates the seams, hands back one verdict; the only design senior with department-level art-direction verdicts («каким быть визуалу»); never draws/models/animates/implements; game-design mechanics recorded as an open competency and escalated to the owner, never settled), plus the 3D squad on the Blender MCP — `GCW: 3D Artist` (`strong-coding`/`worker-3d-artist` — props/environment/characters: blockout → detail → UV → PBR → shading → lighting → render/export glTF/FBX/OBJ/USD, `look`-acceptance at every stage, asset-library license gate `unknown license = deny`, honest done-claims with polygon/texture/light numbers) and `GCW: 3D Animator` (same profile — rig audit with the blocker protocol → blocking → playblast at ≥3 control points → curve polish → loop gates (integer timing) → export glTF+animations/FBX, 12-principle discipline with a stated timing sheet). Two plugin-local skills: `3d-art-pipeline` (stage checklists, MCP call-order discipline — `get_addon_status` first, small bpy steps with print-verification, call economy, license grid, done-claim checklist) and `3d-animation-pipeline` (rig-audit checklist, playblast/loop/export gates, physics-as-styling restraint). `GCW: Design Studio` reframed as the 7-stage UI-surface pipeline under the Lead (no longer the department entry). Wiring: two new tool profiles (`design-lead`, `worker-3d-artist` — worker base + nine `blender/*` MCP single-tool grants + minimal read-only vesma graph reads; singles listed even where a wildcard covers them, so revocation is a loud edit), models.yaml `design_lead: flagship` role_default, `install_zcode.py` MCP bridge generalized from the single `vesma/` prefix to a prefix map (`blender/<tool>` → `mcp__blender__<tool>`; wildcards never concretized), ADR-0028 schema relaxation (digit-led stems `gcw-3d-*` now valid), Tech Lead Design lane re-pointed to the Lead with the mirror boundary in his hard denials («ты не решаешь дизайн-вопросы сам — брифишь Design Lead»), Concierge routing, `gcw-team-directory` +3 rows (synced to plugins), A2A cards ×3 hand-curated + sender whitelists closed, plugin README rewritten, registries/pi bridge regenerated; README EN/RU counters 43→46 agents / 123→125 skills. Honest ceilings recorded in ADR 0028: ONE Blender instance (declare-and-yield parallelism), no dedicated GPU (EEVEE iterate / Cycles finals quoted honestly), paid `generate_3d` owner-ordered only, game design deferred until the first real brief.

## [0.31.1] - 2026-10-06

### Added

- **`progress-reporting` gains the fixed session-report shape + report persistence (owner directive 2026-10-06)** — every work report a session produces (intermediate included) uses ONE fixed 7-block envelope: checkpoint board → session checklist (every item with WHEN; «done today» separate from «line state») → findings in plain language with the `problem → plain fix → file:line` table → real verification numbers → line position (✓/current/blocked) → «ждут TL/владельца» (widened to session scope, one decision per line with a recommendation) → what the team does next; a fill-in Russian template block ships under a labelled H2. Intermediate reports carry a continuation checklist (exact resume point with branch/SHA/artefact state, copy-paste-ready next commands, open blockers with owners, deferred items, remaining acceptance criteria); final reports add the full-closure checklist (line-by-line acceptance with evidence, final gates re-run by the reporting session itself, SHAs, deploy state, memory trail, explicit closing line). New persistence clause: every report is written to the task-scoped memory card at delivery time (`vesma_add`, tag contract `project:` + `agent:` + `mnemos:checkpoint` + one `task:` tag; YAML-fallback tasks keep state fields only — report prose lives in memory first); skipping it is an operational failure, same weight as skipping the board; anti-patterns list gains the two matching entries. Validated by two independent passes (gcw-agent-architect validated-after-fix, gcw-code-reviewer SHIP with no blockers). Registry regenerated (`make registry`, `gen_registry.py --check` exit 0).

- **`engineering-verification` gains the «Test-ring gates (vesma ecosystem)» block (card `qa-ring-canonization`)** — the vesma test-ring agent contract (ArchCom-ratified ADR-0001, vesmaro/autotests) is canonized into the GCW instruction layer: for vesma-ecosystem repos, the Tech Lead merge gate and the Git Workflow Specialist pre-release gate run their suites through the test ring (`autotests/scripts/ring.sh run <suite>`) — exit code IS the verdict (0 green / 1..N product-red / 125 ring-infra incident, never a red product), full `vesma-pytest` ≈ 48 min so dev uses the quick local loop and gates use the ring, and documented expected-red seeds (vesma#483) are data, not incidents; `vesmaro/autotests/docs/agent-integration.md` cited as source of truth (suite lists per gate, full exit-code contract). `lint-and-validate` § Verification gate item 6 gains the delegation line: vesma-ecosystem suite verification may go via `ring.sh` under the same evidence standard (exit 0 required, verdict text cited). Frontmatter description, RU digest line, and `install_zcode.py` `CANON_INDEX` entry extended accordingly. `review-process` deliberately NOT touched: its scope is strictly the instruction/skill/plugin/agent review team, not product merge gates.

## [0.31.0] - 2026-10-04

### Changed

- **Model catalog rebased to GLM-5.3 on ollama-cloud/z (models.yaml v4)** — owner verdict 2026-10-03: seniors (flagship, flagship-reasoning) run `GLM 5.3 (ollama-cloud)` with `Glm 5.3 (z)` fallback, every other tier runs `GLM 5.3 Flash (ollama-cloud)` with `Glm 5.3 Flash (z)` fallback; flagship chains degrade through the provider cycle into flash instead of foreign families. Model strings are VS Code qualified names matched verbatim against the live picker snapshot (2026-10-02, `chat.cachedLanguageModels.v2`, 116 models — note the vendor-specific capitalisation `GLM`/`Glm`). Removed six dead `(copilot)` entries (Auto, Claude Opus 4.7, Claude Sonnet 4.6, Claude Haiku 4.5, GPT-5, GPT-5 mini) and seven dead local `(ollama)` stops (minimax-m3, kimi-k2.6, kimi-k2-thinking, qwen3-vl:235b-instruct, devstral-2:123b, gemma4:31b, ministral-3:14b) — the `copilot` vendor and the local `ollama` vendor are both absent from the snapshot. The `vision-analyst` pin moves to `GLM 5.3 Flash (ollama-cloud)` (GLM-5.3-flash is natively multimodal) with a justification comment. `model_manager.py` accepts the new `ollama-cloud`/`z` vendor suffixes; a live known-models sidecar (`scripts/model_manager_known_models.json`) feeds the swap picker. `docs/en|ru/model-tiers.md` rewritten with honest failover semantics: VS Code docs (2026-10) allow `model:` arrays with try-in-order availability failover, but the installer still injects the primary as a scalar (earlier builds rejected arrays), so quota cycling is manual (picker or `make model-manager`) until a fresh behavior test green-lights array injection; the min-fallback-depth rule is revised to "at least one fallback on the second provider". Stale `glm-5.2`/`minimax-m3` references updated across recovery-chain paragraphs and the gcw-team-directory canonical skill; deploy diff: 40/40 agents change `model:` (dry-run verified).

- **gcw-ml scope widened to ANY model kind — not only LLMs (owner directive 2026-10-04, card `gcw-ml-any-models-scope`)** — the ML department's composition requirement: the team must be able to create any neural network and build any model. Wording-only change set, zero new agents/skills/instructions (counters unchanged): `GCW: Neural Architect` now owns the model-kind call as the FIRST question of every charter (LLM / tabular with boosting default / CV / audio-speech / time-series / classic ML / RL / recommenders) before build-vs-finetune, with per-kind honest CPU ceilings from the research digest (LLM from-scratch ≤~125M else infeasible with arithmetic; small CV/audio nets and tabular boosting realistic; time-series/RL/recommenders carry no pinned recipe — verdicts run numbers-first with Researcher-verified recipes, never invented). `GCW: ML Engineer` train/finish modes and obligations now cover vision fine-tunes (timm), tabular boosting pipelines, and classic models with the eval-plan-before-training and serving-ready-only-after-eval-pass invariants unchanged word-for-word; non-LLM artifacts finish to their native serving artifact under the same eval gate. `GCW: Dataset Engineer` wording is modality-agnostic (text/tabular/images/audio/series; input-budget QA instead of max_seq_len-only; modality-appropriate decontamination). Skill `neural-from-scratch` gains the model-kind tree as a first-class §4 (all kinds equal citizens, classic-baseline mandate, honest "no pinned recipe" rows); `fine-tuning-playbook` gains the non-LLM charters block; `ml-evaluation` and `dataset-engineering` broaden metric/QA wording to any kind. Instruction `ml-engineering` states the any-models scope and per-kind hardware honesty (applyTo unchanged, 60 lines). A2A cards ×3 mirror the new descriptions/keywords. All contract gates preserved: bodies 120/120/120 lines, Role obligations 5/3/2, LLM-from-scratch-infeasible arithmetic, eval-first, unknown-license=deny, wandb ban.

### Added

- **ML department plugin `gcw-ml` — three seniors, four skills, one path-scoped instruction (ArchCom verdict 2026-10-04, ADR 0027)** — the owner-mandated ML direction lands with an honest CPU charter (16 cores, ~30 GB RAM, no GPU): agents `GCW: Dataset Engineer` (`strong-coding`/`implementer-backend` — data pipeline: assemble → clean → dedup BEFORE splits → decontaminate → split → card → version, data-QA admission gate, data license gate `unknown = deny`), `GCW: ML Engineer` (`strong-coding`/`implementer` — eval plan BEFORE training, SFT/LoRA/QLoRA + preference ladder DPO→KTO→ORPO, experiment discipline with JSON+sqlite tracking and wandb banned, merge → GGUF Q4_K_M → local smoke; the invariant "serving-ready only after an eval pass" lives in Role obligations), and `GCW: Neural Architect` (`flagship-reasoning`/`implementer` — feasibility verdict with numbers first, ~125M from-scratch CPU ceiling, LLM-from-scratch declared infeasible here, tabular → boosting verdicts, ArchCom escalation on build verdicts, gate-activated seat). Zero new catalog entities: models.yaml v5 role_defaults (landed earlier on this branch) and the 26 existing tool profiles cover all three. Four skills in `plugins/gcw-ml/skills/` — `dataset-engineering` (FineWeb-pattern pipeline, datatrove 0.10.1/text-dedup 0.4.1, Label Studio 1.23.2/doccano 1.8.4, DVC 3.67.1, QA gates), `fine-tuning-playbook` (transformers 5.18.0/peft 0.21.2/trl 1.14.1/bitsandbytes 0.50.2 with "verify CPU path before promising", `messages[]` + `assistant_only_loss`, LoRA/QLoRA defaults, pre-launch checklist, finishing line), `ml-evaluation` (lm-eval 0.4.13 primary CPU tool, judge-bias mitigations, held-out sets, contamination control, before/after discipline), `neural-from-scratch` (decision tree, nanochat/modded-nanogpt/SmolLM2 recipes, scale→data→compute table, XGBoost 3.4.1 classic-baseline mandate) — versions pinned from live fetches 2026-10-04 with the re-verify rule. New instruction `ml-engineering` is the repo's FIRST path-scoped instruction: `applyTo: "**/datasets/**,**/training/**,**/evals/**"` (single comma-separated string; `**/models/**` deliberately dropped — ORM-collision false-positive tax, the exact failure class that banned `applyTo: '**'`); ≤60 lines, zero new always-on canon. Wiring: A2A cards ×3 (hand-curated capabilities/keywords) + sender whitelist entries in `gcw-tech-lead`/`gcw-sre-devops`/`gcw-researcher` cards + RFC 0001 whitelist lines; Tech Lead `agents:` block and routing table gain the three ML routes; Concierge routing + `agents:` list +3; scope-discipline gains the ML intake block (routing by artifact); `role-contracts` cross-table +3 rows; `gcw-team-directory` canonical skill +3 senior rows, Tech-Lead hub list, senior↔senior seams (incl. the Model Manager catalog-vs-production seam), synced to all 13 plugins declaring it; README EN/RU counters 40→43 agents / 20→21 plugins / 119→123 skills + plugin and senior lists; instruction catalogs EN/RU and routing-protocol request tables EN/RU + ML rows; curated `agents-guide` +3 entries; `tests/test_ml_bundle.py` (it-team bundle pattern) gates the plugin install. Manifest grows 40→43 (39 tier-resolved + 1 pin). The first real ML task stays gated on the owner's disk decision (~100–200 GB for HF cache/datasets/checkpoints); authoring is not gated.

- **`engineering-verification` gains gates 9–10 — external access-denial verification** — owner directive 2026-10-03, canonized from two vesmaro access incidents of the same week. Gate 9 (registry probes): a `404` from an OCI/Docker registry is NOT an access verdict until the `Accept` header is verified against the full manifest-type list — registries content-negotiate, the wildcard `*/*` is rejected, and the failure class is exclusive to hand-rolled `curl` probes (`kubelet`/`docker`/`podman` always send the full list); carries the working ghcr.io probe template and the `401` (private = normal) vs `404` (no access OR wrong Accept — distinguish!) semantics. Gate 10 (meta-gate): no "no access" verdict and no owner-facing access/rotation action on a single 404/403 — G4 search for the canonical probe of that service first, metadata-plane (API) vs data-plane (registry/cluster) tested separately, minimum two independent confirmations before a verdict, owner actions only after the gate closes. Evidence: the `gh`-client 404-ghost on vesmaro repos with full access, fixed by `curl`/REST + `Authorization: Bearer` (memory `e08c7fec`), and the ghcr Accept-ghost (memory `ef381229`). Frontmatter description extended with the new trigger surfaces; `install_zcode.py` `CANON_INDEX` gains the compact index entry.

## [0.30.0] - 2026-10-03

### Added

- **Installers converge entity removal in a single install run (ownership-diff at install)** — removing an agent/plugin/skill from the GCW set used to require a manual uninstall→install cycle on every runtime: the zcode installer was append-only (`prune_manifest` cleaned only phantom records — entry present, file already gone), and the pi bridge overwrote `installed.json` from `manifest.json` each install, losing the ownership trail of entities no longer in the set (pi-uninstall then needed the log resurrected from git history). Now: `install_zcode.py` gains `remove_orphans` (the mirror of `prune_manifest` — a manifest-recorded file still on disk whose source entity left the repo set is deleted and its record dropped, notice in the existing `Removed`/`Skip` style, wired into the single `save_manifest` point; the per-kind purge inside `install_instructions` is folded into it), and `integrations/pi/install.sh` diffs the previous `installed.json` against the current bridge set before deploying (orphan agents/skills removed with a notice, fresh log lists only the current set). Foreign doctrine is absolute on all three installers — files without our manifest/log record are never touched; `HANDOFF_SKILLS` (zcode) and `exclusions.txt` (pi) skip-set entries are not set removals and are never force-deleted. The Copilot side already purged agents and instructions manifest-driven (`install_all_agents`/`install_all_instructions`, verified); the audit found its third installer was the hole — `install_all_skills` now purges the same way (manifest record + left the repo set → removed; foreign dirs untouched). Covered by new removal-cycle regression tests (`tests/test_install.py`, `tests/test_install_zcode.py`, `tests/test_pi_bridge.py`).
- **New instruction `product-grade-distribution` — the product-grade CLI & registry distribution standard (7 pillars)** — the checklist a project must satisfy to count as product-grade automated distribution instead of collected-on-the-knee scripts: single console entry point with named subcommands (`--help` as the contract, documented exit codes); install as an idempotent configurator (detect-and-merge with backups, 0600 secrets, loud skips, data-driven target registry with names verified against primary sources); uninstall as the exact inverse (owned paths only, prefix-exact legacy purge, prompt before user data); mode-aware update (wheel/editable/container + best-effort post-upgrade component refresh driven by state); XDG state tracking (corrupt state degrades, never crashes); multi-channel registry publishing (PyPI/npm-wrapper/container `:version`+`:latest`/GitHub Release in lockstep, one scripted release path with hard gates, upper-bound pins + drift-guard tests, post-publish verification ladder — accepted-publish ≠ listed, never re-upload on lag); acceptance as a live uninstall→install→update→regression round-trip on a real machine every wave with README-followed fresh-install validation. Proven end-to-end in a private Jira/Tempo MCP integration 0.6.0–0.6.4 (2026-10-02), canonized by owner order; indexed in `install_zcode.py` `CANON_INDEX` and deployed with the zcode AGENTS.md block.

### Added

- **Read-only vesma project-graph tools wired into code-facing agent profiles** — owner directive 2026-10-03: the 8 `vesma/vesma_*` single-tool grants (`search_graph`, `trace_path`, `get_code_snippet`, `get_file_outline`, `get_graph_schema`, `check_graph_coverage`, `list_graph_projects`, `index_project`) added to the code-facing tool profiles with the matching graph-grounding lines in the agent bodies and the tool-efficiency rule; landed mid-train via the owner's own merge and reconciled into this release (`72408e4`, `32dab24`, `b09e160`).

### Changed

- **P3 scripts hygiene** — copilot-side handoff notice added, the stub-description gate caps descriptions (drift fails loud), the `OVERWRITE` variable passes through to the zcode installer, and `sync-check.sh` exposes foreign files in managed directories instead of silently ignoring them (`d38244e`).

### Fixed

- **Deep-review v0.29 card — release preflight and dry-run installs made non-destructive (P0/P1) + input-surface hardening** — `install-agent --dry-run` over an existing agent deleted the installed `.agent.md` (the `unlink` sat outside the `dry_run` guard); the guard is restored with a regression test asserting the file survives a dry-run reinstall (P0). `release_preflight` dropped `--prune-tags` from its fetch: during the ADR-0026 claim window the release tag exists only locally before the push, and the flag deleted exactly those tags; remote-tracking prune stays for open-train detection, with a regression test asserting a local tag missing on origin survives the run (P1). Hardening follow-up: `--version` requires canonical `vX.Y.Z` (rc/build suffixes exit with a clean message), every open train is printed instead of only the first, ref/commit-history failures produce a clean error line instead of a traceback, `uninstall_all` honors `--dry-run` like every other command, and the memory-pack prompt accepts the `vesma` server key (`87c2a16`, `c073365`).
- **vscode-pickers wave — picker resilience, no-churn installer, manifest-driven orphan purge** — agent pickers stopped failing on missing tool-profile grants (grants reconciled; the `gcw-tool-profiles` skill, the agent matrix and the custom-agents docs updated in all copies); installer runs are now no-churn (nothing is rewritten when nothing changed); the customizations installer purges orphans manifest-driven — only manifest-recorded files whose source entity left the set are removed, foreign agents are never touched (`8f4ee41`, `9d09a71`).
- **a2a: 9 R1 route drifts closed between body routing tables and card whitelists** — routing tables in agent bodies listed targets the A2A card whitelists refused (analytics-lead, concierge, product-architect, product-manager, researcher, senior-frontend-developer, task-manager, tech-lead); a drift-class test over every card now pins body routing tables and card whitelists together, so the drift cannot reappear silently (`5eae0e7`).
- **Inaccuracies sweep** — the Design lane A2A whitelists reconciled so the studio↔Tech-Lead corridor routes exactly as the contracts document, the Vesma pack skill count corrected to 18 where stale text said otherwise, and the installer prune dry-run reports honestly instead of implying a live deletion (`095ebdd`).

### Removed

- **`gcw-ops` cortex-operator role** — added and handed back within the same release cycle (never shipped in a release, so no installed surface changes; residue purged from the pi install ledger and registry): the vesma-cortex model-lifecycle operator responsibility transferred to the vesma project (`82d1bf3`, `4b5b3ab`, `612a510`).

## [0.29.0] - 2026-10-02

### Added

- **`gcw-design-studio` registered in the pi install ledger** — the design-team coordinator (19-skill set, `design-studio` tool profile) now deploys to the pi runtime alongside zcode (`6736a47`).
- **Release trains with origin-ref lock (ADR 0026) — release cuts are serialised by a git ref on origin, no external locks** — two parallel sessions racing the same cut (real incidents 2026-10-01) can no longer silently overwrite each other: the mandatory pre-flight (`scripts/release_preflight.py`, new `make release-preflight` target; exit 0 train free / 2 open train / 3 version taken) fetches origin and treats any `release/vX.Y.Z` branch without its tag as an open train — STOP and cut the next version; the claim is atomic (create the branch and push immediately, then verify the remote SHA — an identical-ref push exits 0 and hides the race); after the claim the train is frozen by process rule (only the release-owner writes to the branch, blocker cherry-picks only) and closure (merge + tag + branch deletion) is the "train closed" signal. Canon: `git-workflow.instructions.md` § "Release trains — origin-ref lock"; procedure embedded in `git-workflow-detailed` and the Git Workflow Specialist release mode. Stale closed-release branches (tag exists, branch exists — `release/v0.25.0` on origin is a live example) are reported and escalated to the owner, never auto-cleaned.

### Changed

- **Memory-harness layer handed off to the Vesma project (layer-separation contract: the memory layer is owned by Vesma, not by any agent framework)** — the `mnemos-*` skill canon (7 GCW-owned skills) and the memory-operations canon moved to the **Vesma integration pack** (`integrations/` in `vesmaro/vesma`: 16 skills renamed `vesma-*`, the `vesma-memory-ops` instruction and the always-on G1–G4 block, delivered exclusively by `vesma integration setup` per ArchCom variant b — single delivery channel, ADR-0024). GCW keeps INERT stubs: every `mnemos-*` skill body (plugin + pi copies) is now exactly one pointer line (frontmatter `name:` unchanged so existing references resolve); `.github/instructions/mnemos-operations.instructions.md` is a pointer stub. `install_zcode.py` no longer deploys the `mnemos-*` skills (`HANDOFF_SKILLS` skip-set with a pointer notice; `verify` skips them as handed-off, not missing) and its AGENTS.md template reduces the gates paragraph to a pointer (`vesma integration setup`; deployed skill count 109 → 102). New verify-gate `scripts/check_mnemos_handoff.py` (wired into `make verify`, closed allowlists): the repo must stay canon-free (no pack stamps/markers, no `vesma-memory-ops` pointer outside the deprecation stubs, no gate enumerations) and all 14 `mnemos-*` stubs must stay inert one-line pointers. Legacy compat is preserved server-side: tool names `mnemos_*` accepted until server 6.0 (canonical `vesma_*`), tag prefixes `mnemos:<subtype>` unchanged. GCW users: run the Vesma pack's `install.sh` once; nothing else changes.
- **Client-side memory naming sweep `mnemos_*` → `vesma_*` completed in three waves** — every active client call site now uses the canonical `vesma_*` tool names: shared skills (`skills-canonical/` plus regenerated plugin/pi copies — `task-tracking`, `architectural-committee`, `team-workflow-protocol`, `terminal-safety-examples`, `feedback-report`, and others), the instructions layer (`.github/instructions/`), all 16 wildcard `mnemos/*` tool grants in `tool-profiles.yaml` plus the `gcw-design-studio` grants/body (the 8 graph tool ids, previously held on legacy spellings pending a live probe, confirmed `vesma_*` — live probe 2026-10-01), and the installer's zcode adapter strings. Where the text touches the boundary it states the legacy window explicitly (server accepts `mnemos_*` until 6.0); the `mnemos:<subtype>` tag-prefix contract is intentionally untouched (`5699f3b`, `a334f7f`, `de72fdb`; regenerated copies `c191b39`, `be492ee`).
- **Design/UI waves and UI acceptance now route to Design Studio in the Tech Lead's team** — the `tech-lead` contract gains a Design lane section (when: a UI/UX wave or a new surface before implementation, visual acceptance of a UI deliverable, or an explicit owner ask for design quality; how: brief `@GCW: Design Studio`, which runs the 7-stage pipeline; boundaries: the studio neither implements nor judges aesthetics and the TL never briefs designers around it), two rows in its routing tables, and the studio joins the TL hub in `gcw-team-directory` (all 12 plugin copies); the `role-contracts` line updated in both copies (`cd8b37d`).
- **`install_zcode.py` prunes stale manifest entries at finalization** — a new `prune_manifest` pass (single criterion: deployed file existence — no name lists, so any future shrinkage prunes itself) runs from the single `save_manifest` point shared by all commands, so a merged old manifest can no longer list files that are gone after the deployed set shrinks (e.g. the Vesma handoff); pruned entries are never re-added, keeping `HANDOFF_SKILLS` skip decisions authoritative. Covered by the new `tests/test_install_zcode.py` suite, 204 → 206 tests (`2125bda`).

### Fixed

- **MCP tool-prefix examples updated `mcp__mnemos__` → `mcp__vesma__`** in the zcode integration docs (en/ru), the `task-tracking` skill (plugin + pi copies) and the installer's zcode adapter strings, matching the client server-key rename of 2026-10-01 (`4da011c`).

## [0.28.0] - 2026-10-01

### Added

- **New senior `GCW: Design Studio` in `gcw-design` — the design-team coordinator entry point** — turns one brief into a delivered surface by briefing, sequencing and gating the specialists through the 7-stage pipeline (intake → direction → blueprint → implementation → visual acceptance → user panel → handback); it never designs, judges aesthetics or implements (`bc6285d`).
- **Design Studio sanctioned as a target-user-group convener for design-pipeline panel legs** — the target-user-group convener gate-owners list gains the design-team coordinator as the Stage-5 acceptance-leg exception (charter verdict 2026-10-01); both contract copies updated (`bc6285d`, this fix-slice).
- **`impeccable` detector wired as the advisory visual pre-pass in `gcw-frontend`** — `integrations/tools/impeccable/` ships the checksummed bootstrap (`provision.sh`, binary gitignored, pinned sha256), the `run.sh` wrapper (parses findings JSON, never trusts the exit code), the style-noise-suppressing `.impeccable/config.json` and the standalone-command README; the `senior-frontend-developer` contract gains the optional mechanical pre-pass as step 2 of the visual acceptance loop — findings are candidates, not verdicts, with an honest skip label when tools are absent (per the trial verdict: advisory/standalone adopt, CI-gate decline).

### Changed

- **`engineering-verification` gates 6–8 — canonized from the mnemos-mesh 2026-09-29/30 release cycle.** Gate 6: the third occurrence of the same transient is an engineering fix at the root, never another re-run (flaky test = broken test; `DuplicateNodeID` → upstream mnemos-mesh tracker #91). Gate 7: a CLI flag is verified only by a real invocation carrying that flag — bare invocation or `--help` is not verification (red tag v1.6.6 lesson). Gate 8: nested-module releases — mandatory `git diff <last-nested-tag> main -- <nested>/` before releasing the root (68 lines of untagged mesh-core drift), and lockstep bumps updating `go.mod`+`go.sum` (+`go.work.sum`) on both legs with a module-mode release check for external consumers (`ee147ab`/v1.7.0 build break). Registry description extended with the new triggers.
- **`gcw-frontend` UI slices now carry a mandatory visual acceptance loop and a blueprint-gate hard rule** — the `senior-frontend-developer` contract treats a rendered-UI visual pass (desktop + mobile, screenshot-verified) as a completion condition, not a nicety, for every frontend slice that touches visible UI; the `design-blueprint` spec is the incoming gate — implementation diverges from it only with a recorded reason. Mirrors in both `docs/ru` and `docs/en` agent pages and the a2a card (`a6158be`).
- **New skill `assets-iconography` in `gcw-frontend` — the positive asset system for blueprints** — replaces "images: TBD" hand-waving: blueprint sections declare which assets exist (iconography set, illustrations, empty states) with named sources and dimensions, so a frontend implementer never invents graphics mid-build (`d8d2bcd`).
- **New skill `design-interview` in `gcw-design` — the owner intake batch and the revision axis protocol** — one batch of 5-7 questions with options and defaults (silence accepts defaults) for vague briefs; on revisions the axis protocol applies (change at most one axis) and the same interview never repeats (`e83f335`).
- **Craft-floor rules distilled from anthropics/skills (frontend-design) and pbakaus/impeccable into five existing skills (wave G3, both Apache-2.0)** — `design-tokens`: normative numeric floors (tracking >= -0.04em, display cap 6rem, body 16px, radius family, elevation declared once, light-on-dark compensation +10-15%); `ui-visual-review`: browser-surface checklist (::selection, caret-color, scrollbars, focus rings, tabular numerals) and refuse-list additions (gradient text, costume mono, reflexive modals, zero-offset halos); `design-direction`: subject-matter pre-pass and a concept tournament of 5-7 directions on two named axes; `design-blueprint`: CSS-specificity implementation note (attribute over `!important`, <= 2 levels); `responsive-review`: typographic stress tests (localization expansion, 200% zoom, narrow containers, fallback-font shift). The `impeccable` Rust detector was declined as a CI gate per the trial verdict (`3e8f65a`).
- **`ui-ux-designer` contract: intake gate as pass 0 + interview discipline (canon to 16-19); design-direction one-question cap amended** — a vague brief (no named references, no palette expectation, no "done" criterion) gets the `design-interview` intake batch before any reading line; the former single-question cap for design intake is superseded by owner directive 2026-09-30; at 3 revision cycles on one axis the designer escalates to the owner instead of spinning (`70b1024`).
- **Design-line evidence pack under `docs/references/`** — design diagnostic (A/B/C page shots, the case for the design line), design-tools services shortlist (asset bundle A selected, B fallback), design-process pipeline research, source-analysis verdicts (anthropics frontend-design + pbakaus impeccable), and the impeccable CLI trial (adopt as advisory/standalone, decline as CI gate) (`cc839aa`, `c922461`, `0964665`, `cd7b3c5`, `5b9b020`).

## [0.27.0] - 2026-09-30

### Added

- **New plugin `gcw-design` ("🖌️ Design") — the designer gets its own home.** The `ui-ux-designer` agent moved out of `gcw-ops` into a dedicated plugin carrying 18 skills: the four new design skills (below), `ui-visual-review` + `ux-heuristics` + `ux-copy` relocated from `gcw-frontend`, and the decision-grade support kit (`gcw-senior-charter`, `gcw-scope-discipline`, `gcw-tool-profiles`, `gcw-team-directory`, `team-workflow-protocol`, `competency-matrix`, `clarifying-questions`, `model-routing`, `feedback-report`, `shadow-sync`, `self-verify-before-report`). `gcw-frontend` now recommends `gcw-design`; the `gcw-it-team` bundle installs it; registries, agent docs, the pi bridge and the a2a card regenerated (`613dc87`, `04fe7db`).
- **Four new design skills distilled from five external MIT-licensed design repos (wave D1)** (`4169b38`): `design-direction` — choose and justify a per-brief art direction before any token is picked, with mandatory Design Read line, variance/motion/density dials, named archetype anchors and anti-default discipline; `design-blueprint` — the fixed 13-section schema for designer artifacts, from Design Read and Atmosphere through semantic tokens, state matrices and WCAG 2.2 AA criteria to the Agent Prompt Guide and Pre-Delivery Checklist; `motion-choreography` — decide and review UI motion in specs (frequency gate, three designer lenses, intensity tiers, motion-slop flags, motivation test), spec-level only, never animation code; `redesign-protocol` — work on an existing UI without breaking it (greenfield / redesign-preserve / redesign-overhaul detection, audit before proposing, URL/nav/fields/legal-copy protection, priority-ordered fixes).
- **New canon `docs/en/third-party-credits.md` — third-party attribution page** for the external repos the design wave distilled, linked from both READMEs, with the v1 review verdict recorded (`bd62f30`).
- Design-reinforcement research briefs under `docs/references/design-reinforce-2026-09-29/` — r1 (taste skill), r2 (uiuxpromax), r3 (awesome-claude-design), s0 (motion/mdchrome) and the synthesis (`b9eda10`).

### Changed

- **`ui-ux-designer` contract v2** — the 18-point canon, five working modes including capture, and three new hard rules; the design-blueprint workflow and third-party credits wired into the contract (`9c77840`).
- **`ui-visual-review` strengthened and `design-tokens` canon extended** — the verdict scale becomes ship / ship-with-fixes / needs-work with anti-default discipline; `design-tokens` gains on-color pairs (`bda7651`).
- **`gcw-frontend` treats `design-blueprint` as the incoming spec source of truth** — the frontend developer consumes designer blueprints as the authoritative input (`e35f077`).

### Fixed

- `ui-visual-review` — unambiguous verdict gating, motion token bridge, profile schema completion (`f8cfc9f`).
- Designer contract hygiene — single finding shape, attribution, APG wording (`01853b2`).
- `integrations/pi` bridge — dot-dirs filtered out of skill discovery, `.remember` dropped from the bridge (`015b459`).

## [0.26.0] - 2026-09-29

### Added

- **New always-on canon `progress-reporting.instructions.md` — the checkpoint-board reporting contract (owner directive 2026-08-31, reaffirmed 2026-09-20 after «working blind» feedback).** Board-first reports (per plan line: status / % / next), mandatory owner-decisions block, verified-only checkmarks, plain-language decision layer (ties to issue #77), interim+final checklists for multi-wave efforts, per-wave living-roadmap cadence (catch-up rows, never silent history rewrites), specialist attribution + review-cycle visibility, blockers-with-owners, an anti-patterns list; registered in the `install_zcode.py` canon index + always-on core so every new session inherits the contract. Ride-along fix: the file's missing frontmatter restored (`ba6a8c7`) after the initial drop.
- **New canon `owner-idea-pipeline.instructions.md` — owner-voiced ideas canonized via the Task Manager into tracker lanes (global, owner directive 2026-09-22).** Ideas and wishes the owner voices in dialogue go to the Task Manager board immediately (backlog/validation lanes) — never kept only in a session todo or an untracked heap. The orphaned-WIP intake (crashed session leaves WIP without a checkpoint → tree inspection finds it → TM intake → full canonization pipeline) landed 2026-09-28 as the pipeline's second intake source beside owner-voiced ideas — covered in the `user-advocate` bullet below.
- **New canons `engineering-verification.instructions.md` + `cascade-review.instructions.md` — evidence-backed verification gates + trigger-based cascade review (PR #89, upstreamed from the mnemos-mesh cycle 2026-09-28/29).** Engineering-verification: hard verification gates for writing/fixing timing-sensitive tests, pinning build toolchains, changing env-injection contracts, briefing read-only auditors, repeating owner reminders — claims cite actual tool output, not intent. Cascade-review: trigger-based, NOT blanket — explicit request OR default-when-critical (trust boundaries: authn/authz, identity, mTLS/pins, token validation; lifecycle/availability infrastructure: reconnect/liveness/healthz/fatal listeners; data-loss / silent-degradation surfaces; public-bind edge); shape when it runs: TL invariants spot-check + personal suite re-run → security auditor → quality/architecture auditor, each auditor in its own temp worktree; findings → fix-slice in the same wave → re-run → accept / accept-after-fix / reject verdict; disputes → Architectural Committee, owner sees OPEN items, not hidden ones.
- **ADR 0025 — user-persona system.** Records the Architectural Committee decision (two sessions 2026-09-28, verdicts `cd972cdb` + `13699016`) with the owner's five amendments and final rulings: the `user-profile` skill as the persona single source, the target-group panel worker over `user-advocate`, the wave-acceptance gate ladder, the hypothesis registry, and the hard boundary — one model means correlated blind spots, so simulation gates waves and merges but never replaces real-user research for release.
- **New canonical skill `user-profile` — the single source of truth for the simulated-user persona system (task UA-13; archcom verdicts cd972cdb + 13699016 with owner amendments; committee protocol 2026-09-28-user-persona-system).** Placement: canonical `skills-canonical/user-profile.SKILL.md` (the `gcw-team-directory` precedent — a product-line instrument with multiple consumers: charters, `user-advocate`, the future Target User Group worker) + declared in the `gcw-product` manifest with a byte-identical plugin copy and a `SHARED_SKILLS` registration; `make sync-shared-skills` and the pi twin belong to UA-16. Body: (1) three axes — literacy (Layperson → Regular → Expert operator), cost of error, repeatability — plus the predictive variable core (vocabulary, cost of error + data-loss fear, repeatability, device of the day; channel is session context stated in the brief, never a variable), with the committee's voice-boundary rule: persona literacy is NOT the agent's voice — the persona experiences, the agent articulates (voice owned by the `user-advocate` contract). (2) Core catalog of SIX named presets — Layperson (DEFAULT), Regular, Confident practitioner, Expert operator, Custodian of others' data, Field mobile — each a ROW of variable values with a Tier B anchor slot, not prose. (3) The default preset renamed neutrally to **Layperson** («сторонний», the committee's leading candidate, adopted by the architect): «обычный пользователь» rejected — collision with the Regular literacy stage; «новичок» collides with the repeatability scale, «гость» mixes in access semantics, «наивный первый контакт» reads pejorative; Layperson preserves the semantics (does not dig in, works by intuition). (4) Lazy-expansion delta rule gating a new archetype: a product charter declares the audience + a Tier B anchor is named + the delta vs EVERY existing preset is >= 2 core variables; rejected candidates recorded as non-archetypes (demographics «пожилой»/«цифровой уроженец» = overlays; «слабовидящий» = the accessibility axis, not a persona; «токсичный» = a stress-test mode); candidate on deck: Returning-after-pause. (5) Domain overlays (vocabulary, environment, cost of error, regulation) come from the brief/charter only — professions are overlays, never profiles. (6) The domain matrix modeled on the tool-profile matrix: live rows hosting/infrastructure, analytics, security, UX; ten slot rows (medicine, technology, mechanical engineering, science, engineering, public sector, education, finance, logistics, retail) activate on charter; an empty cell falls back to Layperson — the outside view is never dropped. (7) Mandatory review cases as the briefing default (a charter may exclude one with recorded justification): product = a CLOSED list of three comprehension probes (purpose / first impression / expectations-vs-reality) with value fields FORBIDDEN («нужна / ценна / выбрал бы» — stated intent, the weakest evidence class); functionality; navigation/language at understanding level — interface cases are NOT duplicated here (they live in the `user-advocate` contract, UA-15); per-preset individual cases = `focus_cases` rows of (question, source variable, legal outcome) with the expectation preregistered before the run — a case without a source variable is decorative and rejected. (8) Honesty rules: a value not derivable from the preset and the brief is marked as an assumption; every report carries the marker "simulation, not research"; «no differences found» is a valid outcome; percentages and statistics are banned (N profiles over one model produce correlated errors, not a sample); product verdicts banned without real research. (9) Panel assembly for orchestrators: at most 3 presets, the Layperson leg mandatory in every composition, target balance 1 domain + 2 outside, a charter persona is added — never a replacement — and excluding non-professionals requires an explicit charter line naming the reason; weighting: Layperson leg = first-run/onboarding, domain leg = expert flows.
- **New worker `user-advocate` («Первый пользователь») — first-user simulation reviewer that walks product surfaces as the user and returns an evidence-based Russian-voice report (owner directive 2026-09-27, vesmaro-eyes; canonized from the crashed session's WIP, tasks UA-01).** Landed: (1) `plugins/gcw-product/agents/user-advocate.agent.md` — tier-2 read-only worker (`user-invocable: false`, `tier: 2`, `model_tier: strong`) with a three-persona journey table (новичок default / вернувшийся / эксперт-оператор), the evidence rule «нет цитаты — нет finding», the 5-second rule per surface, a P0–P3 user-terms severity scale, an input contract «pack» (screens + copy + brief) with an enhanced live-URL path (`web`) and a baseline pack path delegating all PNG seeing to `vision-analyst`, and a fixed Russian report shape («Как я шёл» / «Что мешает» с уликами / «Что работает» ×3 / «Чинить первым» топ-3 / «Не удалось проверить»); never proposes implementation, never edits files, verdict is input to the Tech Lead. (2) Tool declaration made convention-consistent: new `worker-reviewer` profile in `tool-profiles.yaml` (read/search/todos/web + `agent` for vision-analyst dispatch — the explicit inline `tools:` list was a catalog deviation and, being inline, silently escaped the zcode installer's list parser, the issue #67 defect class; frontmatter migrated to `tool_profile: worker-reviewer` + block-form `agents:`), `role_defaults` entry in `models.yaml` (`user_advocate: strong`, added in UA-07 — tier consistency with the frontmatter `model_tier: strong` and the pi manifest; without it role-based tier resolvers fell back to `worker_default: fast`), and a matching key in `integrations/pi/build-bridge.py` `PROFILE_TO_TOOLS`. (3) Integration surface: `gcw-product` plugin manifest agents entry; Tech Lead `agents:` allowlist gains `user-advocate` (wave-acceptance user-journey passes are Tech Lead-dispatched per the owner product bar — the vision-analyst non-entry precedent does not apply, this worker has one owning dispatcher); team-directory canon gains a Workers-table row and a Tech Lead hub entry. No A2A card — the a2a suite only requires cards for `user-invocable: true` seniors and the tier-2 precedent (`vision-analyst`, read-only, self-declared «no A2A surface») ships without one. Provenance (UA-08): the agent carries an HTML-comment note after the frontmatter — origin is the hand-authored deployed copy by a parallel session 2026-09-27 (owner directive, vesmaro-eyes; header «Pending canonization into the GCW repo»), canonized into this repo 2026-09-28 by the GCW team (tasks UA-01..UA-07), contract evolved since the manual copy (severity scale, persona table, evidence rule, input contract «pack», P0-P3); the same slice codified the orphaned-WIP intake pattern (crashed session leaves WIP without a checkpoint → tree inspection finds it → Task Manager intake → full canonization pipeline with a provenance note on the canonized copy) as a new section in `owner-idea-pipeline.instructions.md`, the second intake source beside owner-voiced ideas. Contract refinement per owner directive 2026-09-28 (UA-09, verbatim: «Пользователь должен делать акцент именно на пользовательский опыт, НО! и разбираться в основах, чтобы грамотно формулировать мысли по проблематике, которые можно будет брать в разработку и доработку, улучшения, фиксы багов и т.д.»): Operating contract gains the technical-literacy rule — the advocate understands product fundamentals (save/persist, validation, action feedback, loading states, session, navigation) but names symptoms precisely in user terms («поле опустело после перезагрузки — введённое потерялось», never «что-то сломалось» and never a developer diagnosis); the implementation boundary is refined, not removed — components/CSS/tokens/architecture stay banned, precisely named symptoms + expected user outcomes are explicitly in scope (Operating contract 5 + Hard rules); findings are dev-ready — each carries steps → expected → actual → where (Procedure 7 + Output-contract guidance for the «Что случилось» column) so a developer cuts a task 1:1 without a translation layer; the Personas section resolves the novice-vs-precision tension (personas are product novices, the advocate's voice is technically literate — the persona experiences, the agent articulates); frontmatter description extended to carry the dev-ready wording (465 chars, quoted, strict-YAML valid). Regen artifacts (registry, agent docs, pi bridge output, team-directory plugin copies, profile matrix) and gate runs belong to UA-02.
- **New worker `target-user-group` («Целевая группа пользователей») — tier-2 panel orchestrator over `user-advocate`, turning «спроси целевую группу» into one dispatchable run (task UA-14; archcom session-2 verdict mnemos 13699016; entity name and worker form ruled FINAL by the owner 2026-09-28T17:51:33+03:00 — «Панель» rejected, «фокус-группа» honestly not covered because simulating a discussion is banned).** Landed: (1) `plugins/gcw-product/agents/target-user-group.agent.md` — tier-2 worker (`user-invocable: false`, `tier: 2`, `model_tier: strong`, quoted description, block-form `agents: [user-advocate]` — the archcom "no second panel member executor" ruling stands: every member is a `user-advocate` run). Contract: a gate brief MUST name the artifact (pack/URL), the gate it feeds (wave / critical flow / spec / release candidate / roadmap), and the product domain + charter persona — no brief, stop; panel assembly consumes the `user-profile` skill (≤3 presets, mandatory Layperson leg, 1 domain + 2 outside balance, charter persona added never substituted, exclusion of non-professionals requires a charter line); per-member dispatch carries profile + overlay + the mandatory comprehension cases + the preset's `focus_cases` with expectations preregistered BEFORE the runs; runs are INDEPENDENT — no cross-contamination of briefs, no simulated discussion, no «консенсус панели»; synthesis opens with «что это меняет в go/no-go», separates structural defects (repeated by ≥2 members) from profile-unique hypotheses (→ hypothesis registry via the gate-owner), and treats «различия не выявлены» as a valid outcome; percentages/statistics banned («2 из 3 профилей» legal, «67%» illegal); every report carries «симуляция, не исследование». Safeguards: conveners are gate-owners only (Tech Lead: wave / critical-flow / spec; PM: release-candidate / roadmap — anyone else refused); one run per release candidate; run registry — a second run with no product change since the previous one is pattern death, refused and reported to the Tech Lead; read-only, product-value questions (stated intent) banned. Fixed Russian report shape: шапка (домен, гейт, состав панели с допущениями, маркер симуляции) → go/no-go-строка → структурные дефекты (P0–P3 carried from member reports unrevalued) → гипотезы → «что работает» → «различия не выявлены» if it holds. (2) Tool declaration: new `worker-orchestrator` profile in `tool-profiles.yaml` (read/search/todos + `agent` for the per-profile dispatch — least privilege, no `web`: briefs arrive as packs and the enhanced live-URL fetch is `user-advocate`'s own `worker-reviewer` capability; reusing `worker-reviewer` would have granted an unused fetch surface to an orchestrator that must not walk pages itself) + `role_defaults` entry (`target-user-group: worker-orchestrator`); `models.yaml` `role_defaults` gains `target_group: strong` (frontmatter tier consistency — without it role-based resolvers fall back to `worker_default: fast`, the UA-07 lesson); `integrations/pi/build-bridge.py` `PROFILE_TO_TOOLS` gains the `worker-orchestrator` key (read, grep, find, ls, subagent, contact_supervisor — without it the bridge would emit FALLBACK_TOOLS with no subagent, killing dispatch, the task-orchestrator review F1 defect class). (3) Integration surface at the vision-analyst worker level: `gcw-product` manifest agents entry; team-directory canon gains a Workers row («Целевая группа пользователей»; owners: Tech Lead + PM as gate-owners) and a Tech Lead hub entry; `tests/test_gcw_plugins.py` `WORKER_AGENTS[gcw-product]` += `target-user-group`; Tech Lead and Product Manager `agents:` allowlists gain `target-user-group` — beyond the task's literal file list by design: both conveners keep CLOSED allowlists (the user-advocate precedent), so without these one-line entries the worker would be undispatchable by its only two legal conveners and the task's WHY («one command for specialists, archcom and the Tech Lead») would die at runtime as a silent degradation; trivially revertable if the Tech Lead prefers landing them in UA-15. NO a2a card, NO concierge routing, NO role-contracts/docs META — worker-level surface per the vision-analyst precedent; regen ride-alongs (registry, agent docs, pi bridge output, team-directory plugin copies, profile matrix, `make sync-shared-skills`) belong to UA-16.

### Changed

- **`user-advocate` contract now consumes the `user-profile` skill; user-panel gates wired into the wave-acceptance canon (task UA-15; archcom session-2 verdict mnemos 13699016, acceptance amended 2026-09-28).** Landed: (1) `plugins/gcw-product/agents/user-advocate.agent.md` Personas section — the UA-01 three-persona journey table (новичок default / вернувшийся / эксперт-оператор) is REMOVED from the contract; personas now come from the `user-profile` skill (preset catalog + domain overlays + domain matrix = the single source, zero duplication — the table's substance already lives in the skill's presets since UA-13); default when the brief is silent = the **Layperson** preset («сторонний»), and the Layperson leg is mandatory in EVERY run — a brief naming another profile adds it on top, never instead; non-default runs require the brief to name profile + overlay explicitly. Preserved verbatim: «no persona sees the spec» and the voice boundary (the persona experiences, the advocate articulates — Operating contract 4 untouched, as are the evidence rule, the dev-ready format, and the mobile re-walk). (2) The interface/navigation cases from UA-13's mandatory list ABSORBED into the contract (archcom-2 dedup: the panel does not measure them — they live here): Procedure 4's journey walk is strengthened with an explicit navigation pass («где я?» / «как вернуться?» / «что дальше?» on every screen — reinforcing the existing 5-second-rule step, not duplicating it), and a new Procedure 5 interface pass judges surface perception in user terms (загромождённость, hierarchy readability, visual barriers); trust/language, mobile re-walk and grade/rank/report renumber 5-7 → 6-8, the Output contract's dev-ready cross-ref updated Procedure 7 → 8. (3) Frontmatter description updated surgically — personas via the skill, default Layperson (494 chars, quoted, strict-YAML valid; "tied to a quoted artifact" compressed to "quoted" to stay under the ~500 limit). (4) `.github/instructions/progress-reporting.instructions.md` (home decision: it owns the wave-boundary contract; review-process is scoped to GCW-canon PR review, not product waves) gains the section "User-panel gates in wave acceptance" — the gate ladder: wave with UI features = ONE default-persona (Layperson) `user-advocate` run, always; spec of large surfaces (new user path / >1 affected flow / first-impression surfaces: onboarding, billing, core loop) = paper panel of 2-3 `user-profile` presets BEFORE code; critical flow in a wave / release candidate = `target-user-group` panel (target point chosen by cost of error); roadmap review = panel objections as hypotheses; hypothesis registry = tracker rows (hypothesis → predicted barrier → confirmed / refuted / dead after 2 cycles) led by Analytics Lead, consumed by Product Manager; structural defects gate merge, real users gate release. Regen ride-alongs (pi twins incl. the stale `integrations/pi/agents/gcw-user-advocate.md` persona copy, docs, registry) and the full gate suite belong to UA-16; commit belongs to UA-19; team-directory untouched (target-user-group row landed in UA-14), concierge/role-contracts hands assessed and declined per the worker precedent.

### Fixed

- **`gen_agent_docs.py`: description-shadowing bug in the per-agent skills loop (surfaced by UA-13's docs regen).** The rendering loop reused the `desc` variable for the skill entry, clobbering the agent's own frontmatter description — every generated agent page that lists skills rendered the LAST listed skill's description in the page's description blockquote instead of the agent's (e.g. product-architect's page quoted the `self-verify-before-report` text). Fix: the loop variable renamed (`skill_desc`); all agent pages regenerated — description blockquotes restored to the agents' real frontmatter descriptions, and the three `gcw-product` pages gained the new `user-profile` skill entry.
- **ui-ux-designer frontmatter: description value quoted (UA-05, defect since 0.25.0).** The agent's `description:` carried an unquoted value containing `:` — invalid YAML under strict `yaml.safe_load`, so `scripts/gen_profile_matrix.py` silently skipped the unparseable file and the tool-profile matrix attributed zero agents to the `designer` row (the same silent-skip-on-unparseable-frontmatter defect class as issue #67). Fix: the value is now double-quoted in `plugins/gcw-ops/agents/ui-ux-designer.agent.md` — byte-equal description text, quoting only; strict parse valid (6 keys), matrix attribution restored (designer row repopulated, designer gone from Unused). `user-advocate` was created already quoted in UA-01 and is unaffected; no installer regression (the zcode installer is line-based, not strict YAML — `convert_agent` dry-run parses description + tool_profile + agents on both files).

## [0.25.0] - 2026-09-17

### Removed

- **Removed `GCW: Jira Report Writer` — the Jira-reporting specialist now ships with its host integration project (single source of truth), avoiding dual version/config maintenance.** The plugin surface (`plugins/gcw-reporting/`: agent body, `plugin.json`, README, `mcp-recommendations.json`, shared-skill copies), the pi-integration twins (`integrations/pi/agents/gcw-jira-report-writer.md`, `integrations/pi/skills/<jira-reporting-skill>/`), the a2a card (`a2a/agents/gcw-jira-report-writer.json`), the team-directory rows, the Chief of Staff / Tech Lead routing references, and the generated registries/agent-docs/tool-profile matrix entries are all removed; test fixture lists updated. The single source of truth for the Jira-reporting specialist and its contracts is now its host integration project (`copilot-integration/`); the previously-maintained second copy in this repo drifted on version and config, which is the defect class this removal closes.

### Added

- **New senior `GCW: UI/UX Designer` — design lead and design quality gate between product intent and UI implementation (tasks UIUX-02/UIUX-03, from the UIUX-01 research digest).** Owner problem: the GCW frontend surface had mechanical QA tooling (`a11y-audit`, `design-tokens`, `responsive-review`, `frontend-perf-budget`) but nobody owning *taste* — art direction under a brief, anti-genericness judgment, state-matrix completeness as a design gate, IA/heuristic flow review, motion choreography, UX microcopy. Landed: (1) `plugins/gcw-ops/agents/ui-ux-designer.agent.md` — user-invocable senior (`model_tier: strong` — design judgment, not code-heavy; new `tool_profile: designer` — read/search/web/edit + `agent` for vision-analyst screenshot delegation, deliberately no `execute` (never runs builds/tests; the implementation gate is the frontend developer's) and no `browser` (screenshots are delegated, not captured); `tier: 1`). Body carries the 15-rule design canon (verified sources: WCAG 2.2 — 4.5:1 / 3:1 contrast, 2.4.11 focus-not-obscured, 2.5.8 ≥24×24px targets; v0 prompt rules — 3–5 colors, ≤2 font families, body ≥14px, line-height 1.4–1.6, measure ≤80ch, 4/8pt spacing, mobile-first/flex-first; anthropic frontend-design — boldness-in-one-place, one orchestrated load moment, `prefers-reduced-motion`), the anti-slop blacklist with the brand-name-removal test, the two-pass direction process (token plan → self-critique for genericness → direction doc), four modes (direct/spec/review/copy), vision delegation to `vision-analyst` for all pixel/screenshot judgment, and a Role obligations section whose denials match Hard rules 1:1: never writes component/CSS/JS code (implementation always routes to `@GCW: Senior Frontend Developer`), never approves UI without the full state matrix + named WCAG criteria, never exceeds 5 colors / 2 font families without recorded justification, never emits blacklisted slop patterns, never authors `user-scalable=no`, never claims screenshot-verified DOM conformance. MD3 state-layer opacity numbers from the digest were NOT verified and are deliberately absent. (2) Three design skills in the design-skills home `plugins/gcw-frontend/skills/`: `ui-visual-review` (the canon as a review checklist + findings in the `a11y-audit` YAML shape — selector/criterion/severity/fix), `ux-heuristics` (NN/g 10 heuristics as design-time + review questions with a severity-mapping rubric), `ux-copy` (microcopy rules — user perspective, active voice, specific CTAs, three-part error shape, empty states invite action — with a before/after delivery table); unverified numbers omitted, verified thresholds normative. (3) Full team integration: `gcw-ops`/`gcw-frontend` plugin manifests; new `designer` profile + `role_defaults` in `tool-profiles.yaml`; `strong` tier annotations + `role_defaults` in `models.yaml`; `skills-canonical/gcw-team-directory.SKILL.md` (seniors table, vision-analyst worker owners, senior↔senior wiring, Chief-of-Staff heuristic #19) synced to all plugins; concierge `agents:` allowlist + routing bullet; cross-role row in `role-contracts.instructions.md`; curated A2A card `a2a/agents/gcw-ui-ux-designer.json` (capabilities/keywords hand-set per the generator's preserve-manual-edits contract); per-agent docs page via a new `gen_agent_docs.py` META entry (the Task Manager page gap remains pre-existing and untouched); plugin READMEs updated. Naming note: repo filename is `ui-ux-designer.agent.md` (file stem = manifest entry = registry key) — the zcode installer's `agent_slug()` prefixes `gcw-`, so the installed subagent id is `gcw-ui-ux-designer` as intended; a literal `gcw-`-prefixed repo filename would have installed as `gcw-gcw-ui-ux-designer`. Gates at hand-off: `make verify` green (23 profiles, registry + agent docs fresh, 42 pages), `make lint-docs` 679 files / 0 violations, `/usr/bin/python3 -m pytest tests/ -q` → 203 passed / 0 failed (after generating the A2A card), pi bridge rebuilt for the new agent + 3 skills. Working tree left uncommitted for review; commit + install gates belong to UIUX-04.

- **Task-writing standard — one style for every task record, Task Manager as single point of creation (owner directive, 2026-09-15).** The owner's vesmaro-eyes project exposed badly-formed tasks — mostly content defects, some style. Owner position: tasks must have ONE style, format and substance — technical, literate, professional text without jargon (light slang acceptable, terminology appropriate without excess); correct formulation, description, and meta-information. This strengthens Task Manager, who until now cut tasks on a common style with no quality contract per field. Landed: (1) `task-breakdown` SKILL.md new section "Task-writing standard" (authoring time) — title an imperative verb phrase naming the DELIVERABLE ≤80 chars, never a process ("think about / investigate / handle"), no ticket-prefix jargon, one deliverable per task (existing "and"-split rule referenced); acceptance 1-3 OBSERVABLE "done when" conditions (command output, file existence, test result, visible behavior) citing the verification command where one exists — unverifiable adverbs ("works correctly / properly / as appropriate") are a defect; optional description 1-3 sentences (why / boundary / out of scope) in the technical register of the project-wide prose standard (`response-style.instructions.md` — cross-referenced, not restated); meta: exactly one owner slug (never "team"/"someone"), enums for size/priority, `depends_on`/`blocked_by` real IDs only (dangling reference = defect, the same class the repo verifier rejects in `agents:` allowlists since issue #50), tags per the storage contract; language: one language per task, never mixed — EN default (EN-canon policy), a task may be RU when the project itself works in RU; BAD→GOOD worked example (vesmaro-eyes-style: BAD «Починить вьюпорт» / works-correctly acceptance → GOOD imperative deliverable title + acceptance citing the pytest file and the visible no-clipping behavior); (2) `task-tracking` SKILL.md `create` operation mirrors the same rules at creation time — a task failing the standard is REJECTED with the violated rule named, never silently stored; (3) `task-manager.agent.md` single-point-of-creation mandate in three places — Operating contract item 3 (all task creation goes through you; specialists may PROPOSE tasks but never write store entries), Validation section extended with the standard's rejection reasons (`acceptance not observable`, `title is a process, not a deliverable`, `dangling dependency`), new Hard rule "Single point of task creation" (no exceptions for urgent/owner-voiced requests; malformed task is fixed at the door). Ride-along: `task-breakdown` Output-format YAML block corrupted since the v0.4.0 baseline (`## -` heading inside the yaml fence, broken `size:`/`priority:` indentation, lost placeholders, missing spaces in the trailing line — same placeholder-hygiene class as issue #78) restored; Procedure step 4 word-joining (`id`(e.g.`BIL-04`),`title`,…) fixed in the same touch. Regen: pi bridge (task-breakdown, task-tracking, gcw-task-manager twins), registry. Known gap (pre-existing, out of scope): `gen_agent_docs.py` PAGES has no entry for gcw-task-manager — the tier-1 Task Manager has no generated agent page (20 others do); each future docs slice adds one page at a time per convention. Branch `docs/task-writing-standard`.

- **Unified canon-authoring template — one quality standard for instructions, skills, rule tables, prompts, and ADRs (owner directive, 2026-09-15).** Owner position (verbatim): «instructions, skills, rules, prompts — это отдельная уникальная ниша, оформление строго на усмотрение Архитектора Агентов, и оно тоже должно быть качественным и профессиональным, НО по своим стандартам (не по общему стилю прозы)». Until now every artefact type carried its own ad-hoc style notes (instruction-authoring covered only instruction files; skills had skill-authoring; prompts had NO authoring guide at all), and the owner's four-principle quality bar (technical / professional / clear / terminology-without-excess) lived in nobody's contract. Landed: (1) `docs/en/canon-authoring-template.md` + RU twin `docs/ru/canon-authoring-template.md` — the unified template structured AS a template: for each artefact type (instructions, skills, agents-as-pointer, mnemos-style rule tables, prompts, ADR short section) it fixes (a) required fields, (b) body skeleton with one-line section purposes, (c) the quality bar incl. the jargon-resolves-from-context test, (d) common defects with BAD → GOOD micro-examples, (e) pointers to the authoritative skill/file instead of restating; (2) every pattern is extracted from an existing reviewed exemplar and named as such — charter discipline (`gcw-senior-charter`), tag-contract table grammar (`mnemos-operations.instructions.md` §3), protocol shape with This IS / This is NOT contrast + situation tables (`team-workflow-protocol`), rule formatting with ❌/✅ same-content pairs (`response-style.instructions.md`), anti-pattern-as-quoted-rationalization (`agent-authoring`), layered language split (`instruction-authoring.instructions.md`), capability-conditional four-part bodies (`gcw-agent-behavior.instructions.md` §2a); (3) NEW: minimal prompt-authoring contract in the same doc — file contract (stem = slash command, plugin.json `prompts:` array, installer copies `*.prompt.md`), body skeleton (route, don't teach; ~25-line ceiling), argument-hint usage (brackets/`|`/quotes semantics mirroring agent frontmatter, router bullets under H1), and the placeholder-hygiene corruption class from issue #78 (`gcw-tasks.prompt.md` argument examples losing placeholder values + UTF-8 ellipsis artifact — BAD/GOOD pair codified; the fix itself rides the next prompt-file touch per issue #78 acceptance); (4) wiring: `instruction-authoring` and `agent-authoring` skills each gain a one-paragraph pointer to the template doc (repo copies in gcw-agent-architect + regenerated byte-identical pi twins via `build-bridge.py`, md5-verified). Agent files stay owned by `agent-authoring` — the template connects, does not absorb. docs/ files are static (only `docs/en/registry/*`, `docs/{en,ru}/agents/*`, `tool-profile-agent-matrix.md` are generated; nothing auto-indexes `docs/en/*.md` guides), so no registry regen needed beyond the skill twins. Branch `docs/canon-template`, cut parallel to the prose-canon slice (no file-zone overlap with `docs/prose-quality-canon`).

- **Task Manager storage contract: mnemos-first with a declared filesystem fallback (owner directive, 2026-09-15).** The owner tested the promoted Task Manager and found mystery YAML files appearing at `~/.copilot/state/tasks/` — an unannounced, harness-private path he never sanctioned. Owner position (verbatim): «я ожидаю, что таск менеджер вплотную будет работать с памятью! Тем более, что у нас в мнемос механизм с тасками уже есть.. нафига это писать в другие места?.. если и писать, то определить по умолчанию дефолтную директорию.. Чтобы был как фоллбек (если мнемоса нет, к примеру)». Landed: (1) `task-tracking` skill storage contract rewritten — PRIMARY store = mnemos, each task = one memory record (`mnemos_add`, tags `project:<slug>` + `agent:gcw-task-manager` + `mnemos:open-question` + `task:queue` + REQUIRED `owner:<slug>`, per the `mnemos-operations` §3 tag contract), state transitions via the mnemos workflow lifecycle where available (`mnemos_workflow` set/get/history: open/in-progress/blocked/resolved/done/withdrawn; `blocked → done` forbidden), kanban = tag-scoped `mnemos_search`; (2) FALLBACK store = filesystem YAML, unchanged schema, but at a DECLARED harness-neutral path: `${GCW_TASKS_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/gcw/tasks}/<project-slug>/tasks.yaml` — environment-overridable, identical across all three GCW harnesses (copilot/zcode/pi), never `~/.copilot/...`; legacy `~/.copilot/state/tasks/` remains readable for migration, no writes, no auto-migration; (3) detection = one cheap probe (`mnemos_stats`/`mnemos_search`) per session, tool names resolved by scanning the available tool list per `mnemos-operations` §0 (the e40cae52 namespaced-names lesson), canon §2a detect → prefer → baseline; (4) announce rule — the FIRST response creating a task states in one line which store is in use and where the backlog lives (+ `GCW_TASKS_DIR` override), every kanban/status render carries a `source:` header line (mnemos query or YAML path); (5) Task Manager agent body: new Storage contract section, `source:` field added to the output contract, Mode 4 render header, Persistence safety reframed (the store IS the persistent state; checkpoints make changes findable, not durable); (6) task-breakdown/task-assignment skills audited — no old-path references, unchanged; the frozen hermes proposal keeps its historical `~/.copilot/state/tasks/<internal-platform>/` citation as a dated team-local artefact. Regen: pi bridge (gcw-task-manager agent + task-tracking skill), agent docs + registries (frontmatter descriptions changed). Owner directive on report shape handled in the sibling entry below.

- **Plain professional report canon for ALL user-facing reports, architectural committee included (owner directive, 2026-09-15).** Owner position (verbatim): «отчеты пользователю - должны иметь общий внятный, профессиональный, понятный, читаемый вид!! А не набор жаргонов!». Precedent cited in canon: mnemos `d96abf11` (2026-07-27) — the owner rejected the dense archcom chair-synthesis format («я как всегда нихрена не понял! Дай нормальный отчёт!»); the specialists' own proposals drowned in the chair's pre-framing. Landed: (1) `response-style.instructions.md` new section "User-facing reports — plain professional language (hard rules)": lead with the answer in the first sentence; every internal codename/abbreviation/shorthand expanded on first use or dropped (reader = the project owner, not a peer agent); proposals verbatim-first — each participant's own statement appears as their named proposal BEFORE any synthesis, the chair's synthesis never replaces the participants' words; ≤4-section shape (Decision/Result → What each side proposed → Why chosen/rejected → Next steps); no dense multi-column tables where prose carries meaning; self-test: a report that needs its own legend to read = defect, rewrite before sending; (2) `architectural-committee.instructions.md` gains the committee-specific subsection "Report format — proposals verbatim-first" extending the existing Response rules (not duplicating): positions before synthesis, the 4-section shape, plain language, d96abf11 cited as the one-line precedent.

- **English-only rule for new canon prose (owner directive, 2026-09-15).** Owner position (verbatim): «промпты и инструкции - они должны быть на АНГЛИЙСКОМ!! (экономней по токенам, понятней моделям)» — the user does not read prompts/instructions; models parse English more reliably; English is cheaper in tokens. Landed as policy, NOT as a mass translation (too large/risky for one slice): (1) `instruction-authoring.instructions.md` new subsection "New canon is English-only" — new sections in `*.instructions.md`/`*.agent.md`/`SKILL.md` bodies are English-only including examples; fill-in template blocks stay the ONE user-language exception (labelled); legacy Cyrillic prose migrates opportunistically, one file per future slice, replace-don't-expand the fragment you touch; `> **RU:**` header lines and verbatim owner quotes stay as citations; (2) `agent-authoring` skill gains the matching Language rule under Body structure; (3) files touched by this slice's own edits are Cyrillic-free by construction: task-tracking skill 0 Cyrillic lines (was 0 in normative prose, old store docs now EN), task-manager agent body 0 (was carrying no RU prose), the new report-canon sections EN-by-construction (owner quotes as evidence only). Migration policy: 15 of 21 instruction files still carry Cyrillic (mostly template blocks + RU summary headers — the documented exception class); each migrates in a dedicated future slice.

### Changed

- **Task BODY completeness: why / boundaries / working location / evidence are required structure, not optional prose (owner directive, 2026-09-15).** Owner position (verbatim, after seeing a fully-formatted task example): «я не вижу тела таски, с чёткой формулировкой и всей важной информацией для её качественного выполнения» — the standard landed in PR #83 covered style (title / acceptance / meta / language) but left the body's required INFORMATION optional: the `description` field was optional 1-3 sentences, so the why, the boundary, the working location, and the evidence to read were all optional or absent — exactly the gap the owner named. Landed: (1) `task-breakdown` SKILL.md task-writing standard — the optional `description` bullet REPLACED by four structured fields: `why` REQUIRED except XS (1-3 sentences — the defect/need this task serves, with the evidence pointer where one exists: issue id, mnemos id, incident reference; "no task without a why — a task whose reason cannot be stated is not cut"), `out_of_scope` required-when-nonobvious (explicit "does NOT touch" lines; empty only for a genuinely self-contained task — making the executor guess the boundary is a defect), `references` optional but normalized (issue ids / mnemos ids / file paths the executor must read before starting — one field instead of burying them in prose), `where` optional (default = the project repo root; set only for cross-repo work — sibling repo, worktree, deployment directory); schema rule: an XS task MAY collapse `why` + `out_of_scope` into one line, S+ carries both as separate fields; Procedure step 4 and the Output-format YAML block carry the new fields; the BAD→GOOD vesmaro-eyes example extended on the GOOD side with why / out_of_scope / references lines; (2) `task-tracking` SKILL.md — tasks.yaml schema gains `why:`, `out_of_scope:`, `references: []`, `where:` (schema rule restated in the section body), `create` validation extended — "why missing" is a defect for any non-XS task; (3) `task-manager.agent.md` — Operating contract item 3 names `why` + evidence pointer + `out_of_scope` among the standard's checked qualities; Validation gains the rejection reason `why missing: state the defect or need this task serves (required except XS)`. Announce/render shapes unchanged — the new fields flow through the existing schema. Regen: pi bridge (task-breakdown, task-tracking, gcw-task-manager twins), registries (timestamp-only). Gates: `make verify` green, `make lint-docs` 669 files / 0 violations, `fix-markdown.py --dry-run` → 0 issues in 669 files, `/usr/bin/python3 -m pytest tests/ -q` → 203 passed / 0 failed, `make pi-verify` in sync after commit. Branch `docs/task-body-completeness`.

- **Canon describes BEHAVIOR, not product versions — version pins purged from mnemos canon (owner directive, 2026-09-15).** Owner position: canon must not bind to specific product versions — that guarantees drift (a review cited «mnemos 2.15.0» against an installed repo at a different version; the phantom number was traced to the installed-profile review context, no `2.15.0` exists anywhere in the repo or installed profiles). Landed: (1) `mnemos-operations.instructions.md` capability-first rewrites — version gates dropped (`include_raw` semantics, auto-publish on add, native CCR section «(native CCR — v2.6.0+)» → «(native CCR)», subtype whitelist header); §4 tool table "Added" column DELETED (version history → CHANGELOG, non-normative; the "When to use" column carries the semantics), header «(v2.6.0+)» → capability-first preamble "check availability by scanning your tool list, never by remembering a release number"; the `gcw:` → `mnemos:` migration history (v2.7.8, 76 files/456 lines upstream) compressed to one behavior statement — current contract is `mnemos:<subtype>`, legacy `gcw:` tags accepted as deprecated aliases for reading, do not create new `gcw:` tags; footer provenance marker `<!-- mnemos-integration: v2.8.0 -->` de-versioned; (2) `instruction-authoring.instructions.md` new Rule 7 — canon binds to observable behavior and contracts, never product versions; versions live in CHANGELOGs/releases only; capability availability is probed (tool-list scan), not remembered; examples may cite a version only when the version itself is the subject of the rule (e.g. semver policy); (3) gcw-mnemos plugin audited for the same drift class — 9 skills (mnemos-tag-contract incl. frontmatter description, mnemos-core, mnemos-write, mnemos-recall, mnemos-bootstrap, mnemos-checkpoint, path-scoped-rules, compaction-resilience, context-compression) + 2 agents (mnemos-processor, mnemos-curator) de-versioned, all capability-first; (4) ride-along same-class finding: `architectural-committee.instructions.md` + gcw-concierge skill twin referenced «v0.10.0 style rules» / «v0.10.0 visual layout» — now name `response-style.instructions.md` directly (the referenced file carries no version itself). Deliberately KEPT: git-workflow semver-policy example (`1.0.0` as API-stability commitment + `hotfix(v1.4.3)` example — version is the subject), review-process `0.11.0`–`0.11.6` case-study citations (dated origin-review evidence, not capability gates), gcw-agent-behavior `v0.15.0 commit 2c4f0fd` provenance citation. Regen: pi bridge (11 mnemos twins + archcom skill), agent docs EN+RU (mnemos-curator page), registries. Gates: `make verify` green, `make lint-docs` 664 files / 0 violations, `make pi-verify` in sync + install.sh dry-run OK, `fix-markdown.py --dry-run .` → 0 issues in 664 files, `/usr/bin/python3 -m pytest tests/ -q` → 203 passed / 0 failed; grep-proofs: zero `v?2.x.x` pins in `mnemos-operations.instructions.md` + `plugins/gcw-mnemos/`, zero `v0.10.0` refs in instructions+plugins.

- **Task store fallback default moved to `~/.gcw/tasks` (owner directive, 2026-09-15).** Owner position (verbatim): «логичней где-то в домашней директории хранить, типа ~/.config/ или прямо ~/.gcw/{}». OLD: `${GCW_TASKS_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/gcw/tasks}/<project-slug>/tasks.yaml` (XDG state-home indirection); NEW: `${GCW_TASKS_DIR:-$HOME/.gcw/tasks}/<project-slug>/tasks.yaml` — predictable, directly in the home directory, identical across all three GCW harnesses. Surfaces updated: `task-tracking` SKILL.md (fallback path, default bullet, concrete example `~/.gcw/tasks/myproject/tasks.yaml`, announce example), `task-manager.agent.md` (frontmatter description + Storage contract + announce rule), agents-guide.md, registry agents.md, gcw-engineering README, a2a agent card, pi twins (bridge regen). `GCW_TASKS_DIR` env override and the announce-on-create rule unchanged. Migration semantics (owner's simpler option): the first run under the new default starts a fresh store unless `GCW_TASKS_DIR` points at the previous location; legacy `~/.copilot/state/tasks/` remains READABLE for migration, no writes, no auto-migration (owner's legacy files are test artifacts). Grep-proofs: zero `.local/state/gcw` and zero `XDG_STATE_HOME` tokens in task surfaces (docs/plugins/a2a/integrations).

## [0.24.0] - 2026-09-15

### Added

- **Capability-conditional execution canon — environment enhancement is an optional accelerator, NEVER a dependency (owner directive, applied to Git Workflow Specialist).** Universal rule codified as `gcw-agent-behavior.instructions.md` §2a "Capability-conditional execution (enhancement ≠ dependency)" (lettered 2a to avoid renumbering the repo-wide cross-referenced §3–§12): when an environment/harness/project provides an accelerator (release pipeline, cluster conveyor, external specialist, MCP service, cache) — (a) DETECT with one cheap probe, remembered for the run; (b) PREFER it when detected; (c) ALWAYS keep a certified plain-tools baseline (git+gh, internal workers, local commands) — the baseline is the agent's contract, the accelerator an optimization, an accelerator-only agent is broken not enhanced; (d) NEVER present the accelerator-only path as the procedure and NEVER block on accelerator failure — fall back and disclose; (e) a project-specific path LEARNED in a session (taught by owner or another agent) is session-local until codified — say so and propose canonizing it with its baseline. Four precedents cited inline: mnemos = enhancement not dependency, research-probe agent soft preference (PR #49), 4-level subagent recovery chain — route failure ≠ delegation impossible (`context-hygiene` §4), Pi foreground fallback when pi-server absent. Trigger: a pi-runtime agent taught GWS a cluster-pipeline workflow in a live session — the knowledge is trapped in that session's transcript (not in mnemos or repo; recovery is a separate thread), and the owner demanded ANY agent taught an environment-specific path keep a working baseline without it — any agent, any harness, any project. GWS application: `git-workflow-specialist.agent.md` Operating contract gains "Environment pipelines (optional accelerators)" — certified release path stays the 13-step plain git+gh procedure; project pipelines (cluster conveyors, `run-release-local.sh`-style local pipelines, CI release automation) are accelerators: detect (script/target/helm exists, cluster reachable), prefer, verify output to the same evidence standard as the manual path (every step cites actual tool output, `gcw-agent-behavior.instructions.md` §11), fall back to the certified manual path and disclose on any accelerator failure; the infra/cluster-OPS denial to SRE/DevOps is untouched — operating a pipeline-as-accelerator ≠ owning cluster infra. Authoring-side enforcement: `agent-authoring` skill gains "Environment-specific paths (capability-conditional bodies)" + a verifier-check line — an agent body that gains an environment-specific path MUST contain all four (probe, enhanced path, baseline path, fallback-with-disclosure); an enhanced-path-only body fails review. Regen: pi bridge (GWS pi agent +14 with the `@GCW:`→slug rewrite, agent-authoring pi twin +18); registry timestamp-only (no frontmatter changed); agent-docs no drift (GWS has no generated docs page — not in the generator META roster); shared-skill sync no-op (agent-authoring is plugin-owned, 158 copies in sync). Ride-along: pre-existing uncommitted `integrations/pi/installed.json` drift found on branch cut (stale task-manager entry from the 9a5abc0 promotion, verified against source frontmatter) folded in as a separate chore commit. Gates: `make verify` green (tool profiles + registry + 40 agent-docs pages fresh), `make lint-docs` 663 files / 0 violations, `make pi-verify` in sync + install.sh dry-run OK, `fix-markdown.py --dry-run .` → 0 issues in 663 files, `/usr/bin/python3 -m pytest tests/ -q` → 189 passed / 0 failed, no new Python files (py_compile scope unchanged).

- **Cluster release conveyor codified into repo canon as the concrete reference instance under the §2a capability-conditional pattern (recovered knowledge; frame = PR #72 §2a "enhancement ≠ dependency").** The conveyor knowledge was trained into live pi copies on 2026-09-14 and wiped by subsequent deploys — it survived only in the pi runtime config's "Release policy" section (`~/.pi/agent/AGENTS.md`); the repo never had it. Recovery provenance: mnemos 34f86767 (project `releases-pipeline`). Codified pattern-level in two landings: (1) `git-workflow-detailed` Release Process step 11 rewritten capability-conditional — one cheap probe (trigger script present / cluster context reachable / project registered in the environment's conveyor values; ANY failure → baseline path, no further probing); Path A accelerator = the conveyor (per-project on-demand runner Job from a unified toolchain image, scale-from-zero, TTL ~1h log window; native 4-step cycle: in-project `VERSION` bump + release commit + annotated tag + push — the Job checks out the tag; `LOGS=0`/`DRY=1` flags, lowercase project names — → run `release-trigger.sh <project> vX.Y.Z` → observe, trigger streams logs and prints the verdict → GitHub Release with professional EN notes (always `RELEASE_NOTES` → matching CHANGELOG section → autogen) + SHA256 + SBOM + cosign(.sig) + GPG(.asc)); binding semantics (re-run same version = idempotent byte-for-byte attach, empty body healed on re-run; verify-gates MANDATORY fail-loud with documented-only `PIPELINE_VERIFY_GATES: ""` opt-out; project types auto-detect / `PIPELINE_LANG: source` / kaniko backend; `helm upgrade` = config-sync only, never a release launch; `./scripts/run-release-local.sh` = the conveyor's own offline mode, not a baseline substitute); compact 7-symptom troubleshooting table (Job Failed, no language markers, red gate, 403 on upload, OOMKilled 137, mandatory tool not found, release without notes); Path B baseline = the certified manual `gh release create` with changelog-section notes — explicit "the baseline is the contract; the conveyor is the optimization"; hotfix step 9 points to the same conditional publish. (2) GWS body names the conveyor as the canonical detected accelerator (`release-trigger.sh` pattern: tag → trigger → attach → fail-loud gates → signed release with SBOM) with a pointer to step 11. ENVIRONMENT-LOCAL facts deliberately NOT baked into canon (they stay in the environment's runtime config per §2a(e)): cluster context name, values-file path (secret — contents never quoted anywhere), registered-project list, conveyor checkout location, and the Actions-unavailability fact. Regen: skill twins synced (gcw-gitops + gcw-ops, md5-identical) + pi bridge regenerated (skill copy + GWS pi agent); registry and agent-docs verified fresh (no frontmatter changed).

### Fixed

- **Twin-sync gate for `git-workflow-detailed` — the de-facto shared skill was invisible to the shared-skill drift class (issue #73).** The skill ships in 3 copies (gcw-gitops, gcw-ops, integrations/pi) but was never in `scripts/sync_shared_skills.py` `SHARED_SKILLS`; the gcw-ops twin was hand-copied at edit time (the 2026-09-14 conveyor landing synced gcw-gitops+gcw-ops by hand), so a future edit of one copy could silently miss the others — the view-vs-canon drift class structurally invisible to every gate. Fix: registered in `SHARED_SKILLS` per the documented procedure (`skills-canonical/README.md` "How to add a new shared skill"): `skills-canonical/git-workflow-detailed.SKILL.md` created as the canonical source (byte-copy of the existing twins, md5 6d1111ca — zero content change, only the source of truth moves), dict entry added, README Layout updated. Coverage per copy: gcw-gitops + gcw-ops now gated by `make verify` (new sync line `git-workflow-detailed: in sync across 2 plugins`); the pi copy flows canonical-first through `build-bridge.py` pass 3, so `pi-verify` gates it and `manifest.json` moves the entry from plugin-local (`source: plugins/gcw-gitops/…`, consumers [gcw-gitops]) to canonical (`source: skills-canonical/…`, consumers [gcw-gitops, gcw-ops]). Acceptance gate (issue's second criterion): new pytest `tests/test_gcw_plugins.py::test_shared_skill_twins_are_byte_identical` compares ALL FOUR copies byte-level in one place — canonical + 2 plugins + pi — because `make verify` never reads `integrations/pi/` and `pi-verify` only detects bridge staleness, so neither alone satisfies "a gate fails if any of the three copies drifts"; `TWINNED_SKILLS` is a table so the next skill that grows a third copy extends it with one entry. Mutation-checked both directions: trailing-line edits to the pi copy and to the gcw-ops copy each fail the test with the remediation hint (edit `skills-canonical/` only, then `make sync-shared-skills` + `make pi-build`). Regen: pi bridge manifest; registry (14→15 canonical, 107→105 plugin-local, skill now one canonical row with 2 plugins instead of two plugin-local rows); agent docs EN+RU (sre-devops skill link points to skills-canonical; agents/instructions registry pages timestamp-only). Follow-up noted, NOT done here: the same latent shape exists for 10 other multi-plugin skills not in `SHARED_SKILLS` (a11y-audit, clean-architecture-rules, diagram-authoring, discovery-interview, docs-style-guide, frontend-designer, markdown-authoring, observability-correlation, stack-profile, webapp-testing) — registering each is a mechanical repeat of this procedure; `project-management` already has a canonical file but no `SHARED_SKILLS` entry (single consumer + pi, gated only by pi-verify). Gates: `make verify` green (new sync line green), `make lint-docs` 663 files / 0 violations, `make pi-verify` in sync + install.sh dry-run OK, `fix-markdown.py --dry-run .` → 0 issues, `/usr/bin/python3 -m pytest tests/ -q` → 190 passed / 0 failed (189 baseline + the new test), no new Python files (py_compile scope unchanged).

## [0.23.0] - 2026-09-14

### Fixed

- **Pi bridge: deterministic manifest consumers order + phantom `gcw-*` ids from the greedy `@GCW:` regex (issue #69).** (1) `build-bridge.py` computed each skill's `consumers` array with a bare `os.listdir(PLUGINS)` — readdir order is filesystem-dependent, so a fresh clone regenerated the same manifest with differently-ordered consumers arrays and failed `make pi-verify` on pure-ordering drift (reproduced: fresh clone at a clean commit → 108 reordered manifest lines → `make pi-verify` Error 1 at Makefile:168). Now `sorted(os.listdir(PLUGINS))`; the only other unsorted `listdir`s in the script are deletion sweeps and per-file copy loops where order cannot reach output. (2) The `@GCW: <Name> → \`slug\`` body rewrite used a line-bounded greedy pattern (`@GCW:\s*` + a letter + a run of word/space/`&`/`/`/`-` characters): a source agent name wrapped across lines ("`@GCW: Product\nManager`") matched the fragment "Product" (the `\s*` ate the newline) and emitted a phantom id resolving to no real agent; it even rewrote the concierge routing template "Route to: @GCW:\nWhy:" into `gcw-why`. Fixed both sides: source bodies unwrapped to one `@GCW:` name per line (content-neutral reflow in analytics-lead, product-manager, senior-system-engineer, jira-report-writer; plus tech-lead's stale `@GCW: Concierge` → `@GCW: Chief of Staff`, the agent's real `name:` per the #50 contract — the old spelling produced `gcw-concierge` as a dispatch id while the pi agent slug is `gcw-chief-of-staff`), and the rewrite extracted into `_rewrite_atgcw()` which matches the longest KNOWN agent name (alternation built from the pass-1 name registry, longest first) and leaves unknown names untouched rather than inventing dead slugs. Acceptance guard: `tests/test_pi_bridge.py::test_pi_agent_gcw_ids_resolve` sweeps every backticked `gcw-*` id in the regenerated pi agents (fence-aware) and asserts each resolves to a real artifact — pi agent file, pi skill dir, or a2a card; phantom occurrences 11 → 0 (gcw-product ×5, gcw-tech ×3, gcw-senior/gcw-senior-system/gcw-senior-frontend ×1 each; the fence-internal `gcw-why` template corruption is gone as well). All 8 new tests mutation-checked against the pre-fix builder + pre-fix generated tree via a /tmp copy (unit: `_rewrite_atgcw` absent; sweep: the 11 phantoms present; sorted-consumers: fails on the committed HEAD manifest itself). Fresh-clone acceptance: `make pi-verify` green in a clean clone of this commit. Review decision applied in the ride-along commit: product-manager's routing FAQ stale reference `@GCW: Product Analyst` (no such agent exists; dashboard/A-B execution routes to `@GCW: Analytics Lead`/`data-analyst` per the same file's routing table) corrected to `@GCW: Analytics Lead`.

- **Deferred #57 item 4 landed: inline→block `agents:` form for the last 3 inline-form agents + unclosed-fence EOF-blank phantom class in the markdown fixer (issue #67).** (1) `code-reviewer`, `researcher`, `troubleshooter` carried the inline `agents: ['a', 'b', ...]` form that `integrations/zcode/install_zcode.py::parse_fm_list` cannot parse (it reads only dash-prefixed block entries), so zcode deployments silently lost the "Declared delegation targets" adapter line for all three (delegation allowlist info gone from the deployed contract). Migrated to the block form used by every other orchestrator (`- "GCW: X"` quoted / bare stem where name==stem; entries stay the exact target `name:` value per the #50 verifier contract — verifier green through the migration). Cited post-migration zcode translation output: `gcw-code-reviewer` → "Declared delegation targets: gcw-cr-specialist-reviewer, gcw-cr-refactorer, gcw-troubleshooter."; `gcw-researcher` → "…gcw-research-web-scout, gcw-research-fact-checker, gcw-research-summarizer, gcw-research-analyzer."; `gcw-troubleshooter` → "…gcw-ts-hypothesis-generator, gcw-ts-hypothesis-verifier, gcw-ts-repro-tester, gcw-ts-observability-correlator, gcw-code-reviewer, gcw-executor." (converted via `convert_agent` directly — nothing installed into the live profile). Docs EN/RU, registry and pi bridge regenerated: no drift beyond timestamp lines (all three consumers are form-agnostic parsers). (2) `fix_md012`'s EOF pop and `fix_file`'s final pop stripped trailing blanks with no fence awareness, so the constructible `"```\ncode\n\n\n"` (0 findings — blanks inside an unclosed fence are checker-silent) still lost one blank line to the fixer: a fixer change without a checker flag, violating the fixpoint contract (0 occurrences in the tree). Both pops are now gated on the marker-aware `_in_fenced_block` state machine via `_eof_blank_run_in_fence()` (fix_file evaluates fence state on the body slice only, matching the checker's body-start scan); outside-fence collapse semantics unchanged. 10 regression tests added in `tests/test_fix_markdown.py::TestMd012UnclosedFenceEofRun` (5 mutation-checked against the pre-fix script via a /tmp copy — every phantom-class assertion fails on pre-fix code, every preserved-semantics assertion passes on both). Gates: `make verify` green, `--dry-run .` → 0 issues in 663 files, 181 passed / 0 failed.

### Added

- **Task Manager promoted to full senior `GCW: Task Manager` (delivery senior)** — the former `task-manager` worker (backlog persistence only, `fast`/`worker-executor`, not user-invocable) is now a tier-1 senior: `name: "GCW: Task Manager"`, `user-invocable: true`, `model_tier: strong` (rationale: task cutting and assignment hand-offs are language-heavy — sloppy acceptance criteria cost specialist cycles), new `tool_profile: task-orchestrator` (read/search/todos/web/execute/edit/agent + a2a/mnemos; no browser). New mandate: autonomous plan→issues→tasks decomposition (one owner per task, explicit acceptance criterion, size XS–L split at ≥L, P0–P3, declared dependencies), assignment dispatch to specialists on Tech Lead's request, state tracking, kanban/WIP rendering (blocked/stale/over-WIP lanes). Agent body carries full role obligations + hard denials (never implements, never decides scope, never dispatches to itself, one assignee per task, `drop` never deletes, verify-before-close); cross-role routing table in `role-contracts.instructions.md` gained the Task Manager row; Tech Lead now **commissions** the cut and reviews the returned slice instead of running `task-breakdown`/`task-assignment` himself (plan mode + obligations + routing row updated, `agents:` allowlist switched to name-form `"GCW: Task Manager"` per the #50 verifier contract, **and expanded with the 4 entries the body already dispatched to but the allowlist never declared** — `GCW: Task Executor`, `GCW: Session Operator`, `GCW: Mnemos Curator`, `GCW: Mnemos Processor`; the Tech Lead body instructs `runSubagent` to these workers, so the old allowlist would have rejected those calls at runtime); Chief of Staff gained the backlog/kanban routing row (+ its previously missing Product Manager and Jira Report Writer allowlist/routing rows); new a2a card `a2a/agents/gcw-task-manager.json` (accepts routes from tech-lead/concierge — auto-derived from handoffs, generator dry-run clean); pi bridge `PROFILE_TO_TOOLS` gained the `task-orchestrator` mapping (orchestrator shape + edit/write — without it the bridge emitted FALLBACK_TOOLS: no `subagent` and no `edit`/`write`, killing Mode 3 dispatch and tasks.yaml writes in pi, while the pre-promotion `worker-executor` mapping even had edit/write); Product Manager's PM→Tech Lead loop diagram updated to the commissioning wording (review F2); `@GCW: Product Manager` in the Task Manager denial list unwrapped to one line (the pi bridge's line-bounded @GCW-name rewrite produced a phantom `gcw-product` id when the name wrapped); `WORKER_AGENTS` row removed from `tests/test_gcw_plugins.py` (reverse guard satisfied); roster views (gcw-team-directory, competency-matrix, team-workflow-protocol) updated across canonical + 19 plugin copies + pi bridge; `/gcw-tasks` prompt and `task-tracking` skill already targeted the name; plugin README de-staled (was `fast`/`no (worker)`). Docs EN/RU + registry regenerated (tier-1 count 21→22).

### Changed

- **Team-composition review verdict: no new roles added (analyst gap REFUTED, Scrum Master REJECTED).** Coverage-map audit of the requirements-engineering pipeline (elicitation → user stories → acceptance criteria → issue-ready slices) found every stage owned: elicitation/user research/JTBD → `GCW: Analytics Lead` (qualitative core) + `GCW: Data Analyst` (metrics); user stories + goal-level acceptance criteria + charter → `GCW: Product Manager` ("PM defines WHAT/WHY + acceptance criteria", Loop 1 of team-workflow-protocol); issue-ready slicing + per-task acceptance criteria → the promoted `GCW: Task Manager` (this slice). A `GCW: Business Analyst` senior would overlap three existing roles 4-way — rejected as role inflation per the reverse-engineer precedent (the "someone else" perception was the delivery-mechanics hole the promotion fills; the method-shaped remainder already lives in skills: `discovery-interview`, `jobs-to-be-done`, `project-charter`, `task-breakdown`, `task-description-writer`). Scrum Master rejected as a human-facilitation role (борщ) — its delivery mechanics are covered by the upgraded Task Manager. Senior name-prefix sweep audited: all 22 user-invocable agents already carry the `GCW: ` prefix; the only prefixed workers are the a2a-card exceptions (`mnemos-curator`, `mnemos-processor`, `data-analyst`, `session-operator`); every `agents:` allowlist entry is name-form — no fixes required.

## [0.22.0] - 2026-09-14

### Fixed

- **fixer-checker divergences closed in fix-markdown.py (issue #60, fixpoint-contract class)** — three residual cases where the fixer proposed changes the checker does not flag (none present in the repo tree, each constructible): (1) `fix_md012` inner pop removed ALL trailing blanks while the checker flags runs of 2+ — a single trailing blank was a phantom change; pop now requires two blanks (aligned with `fix_file`'s final pop); (2) `fix_md030` re-spaced tab-separated markers (`-\tx` → `- x`) while the checker counts separator characters (tab = 1) and passes them — separator must now be 2+ characters (`[ \t]{2,}`); (3) `_in_fenced_block` parity counter treated every ```-prefixed line as a toggle, so content after an inner ``` of a ````markdown demo block looked outside a fence — ported the checker's marker-aware `_fence_states` state machine (same name/API; constructible bug: MD012 collapsed consecutive blanks inside a demo after an inner fence while the checker says "inside fence"). 17 regression tests added (9 mutation-checked — verified to fail on the pre-fix fixer via a /tmp copy); `docs/{en,ru}/markdown-lint-policy.md` gained the issue #60 disposition table. Gates: dry-run 0 on 663 files, full suite green.
- **Pi bridge emitter: descriptions containing ': ' produced YAML-invalid agents (issue #59)** — `build-bridge.py` emitted frontmatter values by raw string interpolation after `parse_fm` had stripped the source's surrounding quotes, so a description like "Companion to GCW: Docs Writer" landed unquoted and `yaml.safe_load` rejected the whole file ("mapping values are not allowed here", gcw-tech-writer.md:3). New `yaml_scalar()` guard double-quotes (with backslash/quote escaping) any value YAML would misparse: ':' followed by space/EOL, comment markers, leading indicator characters, outer whitespace; everything else stays plain. Emitter fixed once, not per-file — audit of all 37 source agents found exactly one emitted value in the risk class (`name:` is slugified, `aliases:` has the `GCW: ` prefix stripped, `argument-hint:`/`agents:` are not emitted); regen changed a single generated line. Acceptance: `yaml.safe_load` passes 37/37 `integrations/pi/agents/*.md`; 7 new tests in `tests/test_pi_bridge.py` (unit cases + full sweep; sweep fails on the pre-fix artefact).
- **post-#50 verifier/test follow-ups (issue #57)** — (1) stale `WORKER_AGENTS` table in `tests/test_gcw_plugins.py` refreshed from actual plugin agents (listed 6 non-existent files: `executor-analyst`, the 5 old `cr-*-reviewer` names; missed 7 real workers: `cr-specialist-reviewer`, `task-manager`, `vision-analyst`, `mnemos-curator`, `mnemos-processor`, `data-analyst`, `session-operator`) and a reverse guard added so the table fails loudly on future drift (every `user-invocable: false` agent must be listed) — the suite is fully green for the first time this session (171 passed, 0 failed); (2) verifier blind spot fixed: a dashless `agents:` block entry (line without `-`, full block or dashless tail after valid entries) silently escaped the allowlist checks — now errors with "must start with '-'" + 2 regression tests (mutation-checked: both fail on pre-fix code); scan scope (only `plugins/*/agents/*.agent.md`) documented with reasoning (templates = placeholders that would pollute the name registry; pi = drift-gated by `make pi-verify`); (3) stale annotation `agent_plugin_map: dict[str, str]` → `dict[str, tuple[str, str]]` in `gen_agent_docs.py::_render` (builder changed in c1bc56b, parameter annotation missed). Item 4 (inline→block `agents:` frontmatter form for 3 agents) deliberately deferred: changes frontmatter semantics consumed by the zcode adapter — needs an explicit reviewer gate.
- **web-research probe wording hardened in gcw-researcher (issue #55, PR #49 review)** — the soft web-leg preference now: (1) falls back to `research-web-scout` on ANY probe failure (unknown agent type, timeout, no response) and never retries the probe (was: only unknown-agent-type errors); (2) probes once per run and remembers the result; (3) the zcode adapter note states explicitly "never call external research-probe tools directly — always delegate". Docs EN/RU + registry + Pi bridge regenerated.
- **response-style-examples gate scope D1–D3 → D1–D4 (issue #66)** — post-#63 drift: the duplication gate was extended to D4 (scaffold multiplicity) in `response-style.instructions.md`, but the example-catalogue skill still said "D1–D3" in all 3 copies (canonical, gcw-concierge plugin, Pi bridge); wording updated and mirrors regenerated (`docs/en/registry/skills.md`, `docs/{en,ru}/agents/gcw-concierge/concierge.md`).
- **Markdown fixer defects (issue #52)** — reconstructed the 4 defect classes lost with the backlog file (mnemos `a7073604`) from a dry-run on lint-green main: the fixer proposed 3 258 changes (3 215 YAML-FM + 36 MD030 + 4 MD012 + 3 MD040) on a repo with 0 lint violations. Root causes and fixes in `scripts/fix-markdown.py`:
  - [CRITICAL] `fix_yaml_frontmatter` collapsed valid YAML block lists (`agents:`/`tools:` with indented `- item` entries) and frontmatter comment blocks into one invalid line — `starts_new_entry` only recognized structural lines at column 0; applied repo-wide this would corrupt every agent manifest. Rewritten as a restricted repair: merges ONLY a column-0 prose line immediately after a `key: value` scalar (the exact MD013-wrap damage shape); indented list items, nested keys, comments, and block-scalar bodies are never merged.
  - [HIGH] Fixpoint contract established: a lint-green repo must yield ZERO fixer proposals — `fix-markdown.py --dry-run .` now reports 0 issues in 663 files (was 3 258). Regression gate: `tests/test_fix_markdown.py::TestFixpointContract` (29 new tests total: 26 with the fix commits + 3 for the MD040 indent-preservation review fix `c11cd97`).
  - [MEDIUM] Fixer-checker divergence aligned (a fixer rule may only propose a change the checker flags): MD030 gained a fenced-block guard and a content-required marker regex (the old `\s+` matched the newline of bare `-` items, inserting a space and thereby CREATING a checker violation); MD040 rewritten marker-length aware (inner ``` fences of ````markdown demo blocks no longer get a bogus language tag), and the synthetic tagged opener now preserves the opener's leading indentation — dropping it produced an asymmetric opener/closer pair for indented fences inside list items (review finding 1, `c11cd97`); MD012 no longer appends a missing final EOL newline (not MD012's contract — 4 phantom proposals on integrations READMEs).
  - Policy documented in `docs/{en,ru}/markdown-lint-policy.md` ("Fixpoint contract" subsection with per-rule disposition table).
- **team-workflow-protocol digest drift removed (session-audit follow-ups P3–P5)** — the "Waiting on a dead lane" anti-pattern bullet kept the pre-F2 absolute wording ("checked for file-activity liveness") after `gcw-agent-behavior.instructions.md` §11d was nuanced in `9c3f502`; reworded to the §11d nuance (file-activity liveness for lanes whose deliverable is file output, chat/report liveness or a ping for read-only lanes) and propagated to all 21 copies (canonical + 19 plugins + pi, md5-uniform). Same slice: the issue #52 Fixed entry above was corrected to the landed 29 test total and the MD040 indent-preservation amendment (`c11cd97`) added to its MD040 sub-bullet; `integrations/pi/build-bridge.py` gained the `apply_extension_tools` short-circuit comment (hand-edited Pi agents with all extension tools already present do not get `subagentOnlyExtensions` re-emitted — hand-editing is forbidden by the `agent-authoring` rule).

### Added

- **Anti-verbosity rules canonized (issue #63)** — port of the 2026-09-14 live hotfix (applied directly to the installed `~/.copilot/instructions/` copies ahead of this merge) into the canonical instruction files, integrated with existing structure rather than as parallel lists. Evidence basis: analyst report 2026-09-14 — median answers 2–4× over budget, p90 up to 35K, max 126K chars; 23–62% mixed-language sentences; four structural components (CoT leakage via stray `</think>` in 14–19% of worst answers, full diagnostic dumps up to 45% of an answer, full subagent reports forwarded inline 11+6+11 findings, triple scaffolds with a 566-line «Итог»); classic filler ≈0%. Owner position preserved: reasoning WHY/HOW conclusions stay; structural leaks go.
  - `response-style.instructions.md` — new "Hard output budgets and structure caps (enforced — 2026-09-14)" subsection under Output token discipline: numeric budgets (routine ≤1.5K / complex ≤3K / deep ≤6K chars of visible answer; overflow → full version to a FILE + ≤1.5K summary + path, evidence preserved); one narration per turn (intermediate texts ≤1-line captions, reasoning stays in the thinking channel, no visible self-dialogue); stray `</think>`/CoT fragment = defect, rewrite before sending; no raw dumps (file path + ≤5 key lines); one scaffold per response (§10 structure, `### 📌 Итог`, TODO each exactly once; recap sections must not restate each other); coordinator synthesis ≤2K + findings table ≤10 rows. Numeric budgets wired into the adaptive tier table (new "Hard budget" column mapping Tier 1/2/3 to 1.5K/3K/6K) — one canonical home per rule. Pre-send duplication gate extended D1–D3 → D1–D4 (D4 = scaffold multiplicity).
  - `gcw-agent-behavior.instructions.md` § 10 — forwarding ban (owner directive 2026-09-13, enforced 2026-09-14): never paste a subagent's full report into a user-facing answer — synthesize ≤5 findings + one-line verdict + path to the full report file; never mention agent names, delegation mechanics, or orchestration details in user-facing answers.
  - `communication-language.instructions.md` § Response language — owner revision bullet: technical artefacts (code, commands, commit messages, findings tables, log excerpts, identifiers) quoted verbatim in English; prose around them (reasoning, conclusions, explanations) in the user's language; a half-EN half-RU prose sentence that is not a quoted artefact is an L1–L7 violation, rewrite before sending.
  - Canon reach (issue #63 task 5): `plugins/gcw-qa/agents/senior-qa-engineer.agent.md` and `plugins/gcw-security/agents/senior-security-engineer.agent.md` gained a "Canon compliance — response style and feedback reports" block under Hard rules citing the canonical homes (pointers, no rule restatement); `plugins/gcw-engineering/agents/tech-lead.agent.md` pre-send gate label updated to D1–D4. Generated artefacts refreshed: `docs/{en,ru}/agents/*` + `docs/en/registry/*` via `make docs-regen`, Pi bridge via `make pi-build`.
- **8 field-proven workflow practices canonized (issue #53)** — owner directive 2026-08-31 (mnemos `13b00e20`), donor evidence from internal project sessions; GCW-repo canon files only (instructions, skills, adapter docs), one consolidated entry:
  - **Merge-tree CHANGELOG control** — before every merge/rebase touching bullet-accumulation files: `git merge-tree --write-tree` + inspect the merged result (no duplicated headers, no lost entries, preamble intact, `[Unreleased]` placement); `mergeable=true` proves the text merges, not that the result is correct (`git-workflow.instructions.md` § "Merged-file control", skill `git-workflow-detailed` § "Merged-file control (merge-tree gate)").
  - **Live E2E gate + positive control** — product slices require a live E2E run cited this slice; no "does not work" verdict without a demonstrably-working control next to it (`code-review-core` § "Gate: live E2E + test validity", `troubleshoot-core` § "Hard rule — positive control before any 'does not work'").
  - **Mutation & non-circular test validation** — a regression test must be shown to fail on old code; contract/golden values from authoritative sources, never from the implementation under test (`lint-and-validate.instructions.md` § "Regression-test validity", `test-strategy` hard rules).
  - **WIP commits per semantic block + subagent liveness** — commit after each semantic block; coordinator checks file-activity liveness on lanes silent >30 min (`gcw-agent-behavior.instructions.md` §11d, `team-workflow-protocol`).
  - **Subagent session-record hygiene** — archive `sess_subagent_*` records after each lane collects results; DB backup before bulk edits (`docs/{en,ru}/zcode_integration.md` § "Subagent session-record hygiene").
  - **Issue closure discipline + instant priority filing** — closure comment carries merge SHA, cited verdicts, tail fate; actionable findings filed as issues immediately with priority labels; TEMP-WORKAROUND only with a replacement condition (`git-workflow.instructions.md` § "Issue closure discipline + instant priority filing", `scope-discipline.instructions.md` § "Findings leave the agent's context immediately").
  - **Rule-0: defects are not deferred** — a slice is not done while it has an open defect; exceptions only for a proven external blocker or the owner's explicit same-turn acceptance (`gcw-agent-behavior.instructions.md` §11e).
  - **One lane in the main tree** — parallel lanes strictly via `git worktree` + file-zone map in the wave brief before launch (`git-workflow.instructions.md` § "One lane in the main tree", `team-workflow-protocol` § "Parallel lanes").
- gcw-researcher: web-research legs prefer an external research-probe agent type when registered (soft preference — one dispatch probe, fallback to `research-web-scout`; instruction-level only, no tool coupling); zcode adapter note mirrors the policy.
- Verifier check (issue #50): every `agents:` frontmatter entry must equal the exact `name:` value of an existing agent file — filename slugs fail with "is a filename slug — must be the target's exact name: value '…'", dead references with "references non-existent agent '…'"; covered by 3 new tests in `tests/test_verify.py`.
- Pi bridge generator (issue #51): `integrations/pi/build-bridge.py` now injects extension-provided tools (`EXTENSION_TOOLS` map, `npm:context-mode` → 7 `ctx_*` tools) into every agent's tools allowlist idempotently and emits the owning extension id as `subagentOnlyExtensions` in Pi frontmatter. Without the field the extension's tools are ambient-only and foreground Pi children fail with "tool not found" (incident 2026-09-05). All 37 Pi agents regenerated; `agent-authoring` skill documents the convention (extension tools in `tools:` ⇒ matching `subagentOnlyExtensions` mandatory); `integrations/pi/README.md` gains the translation row and environment pitfalls (thinking-suffix defaults conflict, pi-server availability for async pipelines).

### Changed

- `agents:` allowlist migration (issue #50): orchestrator agents now list delegation targets by their exact `name:` value (e.g. `- "GCW: Senior System Engineer"`) instead of filename slugs — the VS Code Copilot runtime matches `agentName` against the target's `name:` field, so slug entries parsed fine but failed at dispatch with "Requested agent 'X' is not allowed by the current agent". Migrated: Chief of Staff (20 entries), Tech Lead (10), Product Architect (5), Product Manager (6), Code Reviewer (1), Troubleshooter (2), Senior Security Engineer (2); Researcher left unchanged (all 4 worker entries already equal their `name:` values). Worker entries whose `name:` equals the stem (e.g. `task-manager`, `ts-*`, `cr-*`) stay bare.
- `scripts/gen_agent_docs.py`: per-agent docs resolve name-form `agents:` entries to (plugin, stem) links, and the frontmatter parser now understands block-style `agents:` lists (previously block lists silently rendered "This agent has no worker subagents" — e.g. Tech Lead's 11 subagents).
- `agent-authoring` skill + 3 `AGENT_TEMPLATE` copies + `docs/{en,ru}/custom_agents.md`: document the convention (entry = target's exact `name:`; slug is an anti-pattern with the runtime failure example).
- Pi bridge regenerated: `integrations/pi/skills/agent-authoring/` picks up the convention; `integrations/pi/agents/gcw-researcher.md` also catches up the research-probe adapter note missed in #49.

- Ruff lint debt cleared in scripts/ — 65 errors across 7 classes (E701×50, F541×5, F601×3, F841×3, F401×2, E731×1, E741×1) → 0; no behavioral changes (Code Reviewer semantic-equivalence PASS).

## [0.21.0] - 2026-09-01

### Added

- `## Subagent failure recovery (4-level chain)` sections — Retry → Tighter scope → A2A switch → Escape hatch — added to 8 orchestrator agent bodies (Product Manager, Product Architect, Code Reviewer, Researcher, Troubleshooter, Chief of Staff, Docs Writer, Tech Writer). Each section adapts the Tech Lead pattern-anchor: escape hatch = `edit` (escape-only), per-agent `from_id`, per-agent A2A target ids (referencing the existing `## A2A Routing` table), `intent: handoff` for Level 3, and the §11c anti-loop cap. Closes the gap where only Tech Lead had the recovery chain; aligns all orchestrators with the multi-provider fallback contract (`ollama-cloud`/`z.ai`, `glm-5.2` primary).
- `docs/en/markdown-lint-policy.md` + `docs/ru/markdown-lint-policy.md` — per-rule decision table for `make lint-docs`: FIX-FILES / FIX-CHECKER / SCOPE-OUT classes with evidence refs, fixer safety notes, verification gates, and the markdownlint-cli2 adoption path for re-enabling MD013/MD037/MD038.
- `## Role obligations` sections (obligations, hard denials with route-to, boundary cases) for all 12 seniors — 5 engineering-core (Senior DBA, Senior Frontend Developer, Senior QA Engineer, SRE/DevOps, Senior Security Engineer), 4 process (Code Reviewer, Tech Writer, Troubleshooter, Git Workflow Specialist), 3 org (Model Manager, Product Architect, Chief of Staff) — per the `role-contracts.instructions.md` frame.
- Agent Architect row added to the `role-contracts.instructions.md` cross-role routing table (owns agent/skill/instruction/prompt contracts; routes model swaps → Model Manager).

### Changed

- **markdown lint debt cleared** — `make lint-docs`: 3 620 violations across 301 files → 0 across 499 (green, exit 0). Breakdown: 16 checker false-positive classes fixed in `scripts/lint-markdown.py` (fence/frontmatter guards, MD031 fence open/close semantics, MD029 `one_or_ordered` loose-list handling, MD024 `siblings_only`, MD037/MD038/MD039/MD011 regex rewrites, MD007 parent-aligned indents, MD040 marker-aware, `.cr/` exclusion); 7 rules scoped out with per-rule justification (MD013, MD026, MD033, MD037, MD038, MD041, MD055 — full table in `docs/en/markdown-lint-policy.md`); 240 files cleaned formatting-only (220/238 md token-identical vs HEAD; 18 with deliberate documented fixes — CHANGELOG duplicate-heading removal, troubleshooter workflow renumbering, 4-backtick nested-fence demos, URL wraps, empty table cells). `scripts/fix-markdown.py`: fence guards for `fix_md022`/`fix_md012`/`fix_md058`, `fix_md032` re-enabled boundary-only, `fix_md007` dropped from default map, `fix_md034` URL-backtracking regex bug fixed.

## [0.20.2] - 2026-08-25

### Changed

- **Integrations consolidation** — moved `pi/` → `integrations/pi/` and `scripts/install_zcode.py` → `integrations/zcode/install_zcode.py` (history preserved via `git mv`); `pi/scripts/build-bridge.py` flattened to `integrations/pi/build-bridge.py`. New `integrations/` root with cross-integration index + uniform install/uninstall/list/verify command shape; per-integration READMEs.
- **Makefile** — unified `# Integrations` block (zcode + pi + `hermes-status`); all targets repointed at `integrations/<name>/`; `hermes-status` target added.

### Added

- **Hermes integration slot (PROPOSED)** — `integrations/hermes/` added as PROPOSED (not implemented): gathers the ArchCom 2026-07-19 record (`proposal.md`, `contract.md`, `task-breakdown.md`) from sessions. External gates (mnemos #96/#97/P0-1, `hermes-bridge-mcp`, ADR-0016) live in other repos.

### Fixed

- **Path fixes** — `build-bridge.py` (location-independent repo-root detection), `install.sh`, `install_zcode.py` (sys.path resolves repo `scripts/`), docs (EN+RU: `pi_integration.md`, `zcode_integration.md`), README (EN+RU: project-structure tree + zcode bullet).

## [0.20.1] - 2026-08-25

### Added

- **Pi bridge** — GCW→Pi integration: 37 agents + 104 skills become Pi subagents/skills via `pi/` directory (agent/skill copies, `install.sh`, `manifest.json`, `exclusions.txt`).
- **Pi Makefile targets** — `pi-build`, `pi-install`, `pi-link`, `pi-uninstall`, `pi-verify`, `pi-clean` for the Pi integration lifecycle.
- **Pi integration docs (EN+RU)** — `docs/en/pi_integration.md` + `docs/ru/pi_integration.md`; Makefile/install.sh parity with zcode integration.

## [0.20.0] - 2026-08-22

### Added

- **zcode integration** — `scripts/install_zcode.py` + Makefile targets (`install-zcode`, `uninstall-zcode`, `list-zcode`, `verify-zcode`). Deploys the GCW asset set into a zcode user profile (`ZCODE_HOME`, cross-box absolute paths supported): 109 skills (verbatim, instruction-path rewrite), 37 agents as zcode subagents `gcw-<slug>.md` (frontmatter rebuilt: name/description/tools from `tool_profile` via a Copilot→zcode tool map; body translated: `runSubagent`→`Agent`, `agentName="GCW: X"`→`subagent_type="gcw-x"`, `@GCW: X`→`gcw-x`, + runtime-adapter preamble), 9 prompts as slash commands, 21 instructions as reference canon at `<zhome>/gcw/instructions/`, and a managed always-on block in `~/.zcode/AGENTS.md` (markers `gcw:begin`/`gcw:end`): language/behavior/safety core, mnemos G1–G4, delegation adapter, canon index. Ownership tracked in `<zhome>/gcw/manifest.json` — foreign files (e.g. zcode-native `mnemos-*` skills) are never overwritten without `FORCE=1`; `verify-zcode` recomputes converted content and reports MISSING/DRIFT/FOREIGN. Docs: `docs/en/zcode_integration.md` + `docs/ru/zcode_integration.md`, README sections (EN+RU). Activation requires a zcode session restart (subagent registry loads at session start — same pattern as the Copilot Reload Window).
- **role contracts** — `role-contracts.instructions.md`: shared frame (obligations + hard denials + boundary cases, 15–25 lines per agent section, cross-role routing table) and `## Role obligations` sections in `tech-lead.agent.md` + `senior-system-engineer.agent.md`. Denial lists override the escape hatch; global rules always win.
- **tool-name resolution** — `mnemos-operations.instructions.md` §0: prose→runtime tool-name mapping (`mnemos_search` → `mcp_mnemos_mnemos_search`), wildcard expansion, hard rule to scan for the `mcp_` prefix before declaring a tool missing, server-prefix truncation caveat (`a2a-orchestrator` → `mcp_a2a-orchestra_*`). Closes the "mnemos tools not connected" false-negative class.
- **provider credit-walls as routing facts** — `context-hygiene` §4 + `gcw-agent-behavior` §11c: provider stream interrupts / credit-wall messages describe one route in the fallback chain — one retry lands on the next provider (CAP=1 invariant intact); `tech-lead.agent.md` triggers forbid concluding "subagents can't work" from a single provider failure.

### Changed

- **instruction slimming (zero normative loss)** — always-loaded instruction set: 5958 → 5144 lines (−814, −13.7%, ~5.6K tokens) across 12 instruction files (+597/−1571) with 0 normative losses (74-hunk block audit + Architect/Tech-Writer review); worked examples extracted into new skills `response-style-examples` and `terminal-safety-examples` (109 skills total).

### Fixed

- **slice-1 anti-loop sync** — `gcw-agent-behavior` §11c CAP=1 semantics and the shared per-step delegation budget synced from installed copies (`context-hygiene` §4 + §11c, 2 files +99/−33): repo canon had drifted from the deployed set.

## [0.19.0] - 2026-08-12 — REFERENCE BASELINE

> **🎯 Reference baseline.** Designated by the owner on 2026-08-12 as the
> project's reference / rollback baseline — the known-good version with the
> full GCW instruction set, anti-loop guard, A2A recovery chain, and verified
> tool-efficiency rules. If a future release breaks, roll back to `v0.19.0`:
> `git checkout v0.19.0`.

### Added

- `tool-efficiency.instructions.md` — 8 rules for reducing redundant tool calls (precise queries, pipeline composition, result caching, large reads, 3-strike rule, workspace tools, parallel calls, no repeat failures). Cost model + anti-patterns catalogue.
- `a2a/agents/gcw-product-manager.json` — PM now in A2A mesh (accepts from tech-lead, product-architect, analytics-lead, concierge).
- `gcw-agent-behavior.instructions.md` §11c — **anti-loop guard**: HARD CAP of 3 attempts for any verification/re-check/re-delegation/re-read sequence. After 3 failures → STOP, diagnose (terminal buffer overflow / provider stream interruption / file provider cache), report `blocked: verification loop detected`. Loop signatures table + break actions. Closes the 2026-08-11 infinite-loop incident root cause.
- `tech-lead.agent.md` — **Subagent failure recovery (4-level chain)**: Level 1 retry → Level 2 tighter scope → **Level 3 A2A switch** (NEW — fresh context + fresh provider session via `send_a2a`) → Level 4 escape hatch. A2A gives the specialist a clean provider connection without polluting orchestrator context; escape hatch is the last resort, not the default recovery.
- `senior-system-engineer.agent.md` — **A2A recovery handoff protocol**: when Tech Lead switches to SSE via A2A after runSubagent crashes, SSE recognises the recovery handoff, completes the task in fresh context, and returns control via `send_a2a`. Anti-pattern: never silently keep the keyboard after recovery.

### Changed

- **Phase 6** — 5 cr-reviewers merged into 1 `cr-specialist-reviewer` with aspect-routing (security/architecture/quality/performance/test). All per-aspect Scope, Output, and Discipline sections from the original 5 reviewers fully preserved (architecture: `breaking-change` tag + smallest-refactor rule; performance: premature-optimisation guard + data-size assumption; quality: nesting>3 + grouping rule; test: risky-path coverage + concrete-test-suggestion format). `cr-refactorer` kept separate (edit-access).
- **gcw-chief-of-staff → gcw-concierge** — 2 dangling A2A id refs fixed in jira-report-writer + git-workflow-specialist.

### Fixed

- 3 BROKEN_LINK → 0: CHANGELOG agents-guide.md relative→absolute, agent-test-protocol dead ru link removed.

## [0.18.9] - 2026-08-08

### Fixed

- **Tech Lead compactness v2** — `plugins/gcw-engineering/agents/tech-lead.agent.md` anti-narrate rule refined. v0.18.8 worded the rule too categorically («any past-tense verb narrating process»), which suppressed FINDINGS the owner needs. The refined rule distinguishes **signal** (decisions, findings, risks, justifications the owner needs to steer) from **noise** (mechanical steps the owner can infer from the decision). The criterion is now information-content, not verb-tense — a past-tense verb introducing a finding («Нашёл: в `pool.go:142` нет `defer Close()`») is signal, not noise. Agent body 405 → 432 lines (+27).

### Restored

- Erroneously removed content from v0.18.8 compactness pass, recovered in this release:
  - Escalation trigger examples (the concrete scenarios that activate escalation discipline).
  - Reviewer routing heuristics (how Tech Lead decides which senior to route a review to).
  - "Lead not investigator" two-failure distinction (the contract that distinguishes Tech Lead's coordination role from the Troubleshooter's root-cause role).

## [0.18.8] - 2026-08-08

### Fixed

- **A2A whitelist comprehensive audit** — all 114 routing gaps closed. The A2A routing whitelist is now fully symmetric: 0 asymmetric pairs, 0 dangling references, 216 entries across 24 agent cards. Git Workflow Specialist → Tech Lead `return-report` routing now works (was missing). Every agent that can be routed to can also route back to its caller; the whitelist no longer contains one-directional edges that silently dropped return handoffs.

### Changed

- **Tech Lead compactness** — `plugins/gcw-engineering/agents/tech-lead.agent.md` reduced from 1017 → 405 lines (−60%). Anti-narrate enforcement strengthened (added as the first hard rule in the operating contract + 4 new forbidden opening phrases). Output compactness guidance added (max response length, density rules). No behavioural change — same contract, denser prose; the compaction removed redundancy without dropping any invariant, trigger, or hard rule.

## [0.18.7] - 2026-08-08

### Added

- `docs/en/registry/agents-guide.md` (NEW, 381 lines) — curated human-readable companion to the auto-generated agent registry. Documents all 41 agents with four fields: **Role** (who the agent is, one line), **When to invoke** (the trigger), **Coordinates with** (routing targets: subagents it delegates to, peers it hands off to, seniors it routes into), **Profile** (`tool_profile` / `model_tier` / tier / invocability). Lets a reader decide who to call without opening every `.agent.md`. All descriptions derived from agent frontmatter (source of truth), not invented.
- `scripts/gen_registry.py` — emits a link to `agents-guide.md` inside the auto-generated `docs/en/registry/agents.md`, pointing readers from the raw registry table to the human-readable guide.

### Changed

- `docs/en/registry/agents.md` (auto-generated) — now carries a top-of-file pointer: `> For human-readable descriptions (role, when to invoke, coordinates with), see the [Agent guide](docs/en/registry/agents-guide.md).`

## [0.18.6] - 2026-08-08 (re-cut)

> **Re-cut note:** previous v0.18.6 had wrong MERGE direction (analytics-lead merged into product-analyst). Direction corrected: Analytics Lead absorbs Product Analyst. Tag and GitHub Release re-cut under same version per owner request — broken release removed from history.

### Changed

- **`product-analyst` merged into `analytics-lead`** — ArchCom Phase 4 (agent audit v0.18.5). `plugins/gcw-product/agents/product-analyst.agent.md` REMOVED. `analytics-lead` retains tier 1 / user-invocable / `data-analyst` profile. Single analytics interface for PM/Tech Lead/Architect. Eliminates a two-agent routing layer (analytics-lead → tier-2 analysts) that added a handoff hop without specialisation gain (overlap was 6/10 functions). The absorbing role keeps the higher-tier name.
- **`analytics-lead` expanded scope** — now owns the full analytics surface: user research + JTBD + market validation + metrics + A/B experiments + dashboards, and coordinates the tier-2 `data-analyst` via A2A.
- **94 cross-references updated** — canonical skills (`gcw-team-directory`, `competency-matrix`) updated then synced across 31 plugin copies; registry regenerated; product-manager handoff updated (13 refs); README/README.ru updated; A2A card renamed `gcw-product-analyst.json` → `gcw-analytics-lead.json`.

### Fixed

- **Phase 0-4 consistency review** — no other naming issues found. Phase 0 (mnemos fallbacks), Phase 1 (executor-pre-analysis), Phase 2 (ts-handoff-format), Phase 3 (cr-iteration-control) all verified — skill names match roles.

## [0.18.5] - 2026-08-08

### Added

- `plugins/gcw-mnemos/agents/mnemos-curator.agent.md` + `mnemos-processor.agent.md` — explicit mnemos-unavailable fallback sections (+82 lines total). Graceful degradation steps, local-checkpoint fallback, installation recommendations. Strengthens the mnemos fallback contract from `mnemos-operations.instructions.md` §5.

### Changed

- `plugins/gcw-executor/skills/executor-pre-analysis/SKILL.md` (NEW, replaces `executor-analyst.agent.md`) — ArchCom Phase 1 (agent audit v0.18.3). Condition met: executor holds pre-analysis state in session context (stateful between turns). Skill stores state in executor's context instead of a separate subagent invocation. Token economics: skill loads ~200 tokens into orchestrator context vs ~5-15k tokens per `runSubagent` call — 25-75x reduction per invocation.
- `plugins/gcw-troubleshoot/skills/ts-handoff-format/SKILL.md` (NEW, replaces `ts-handoff-reporter.agent.md`) — ArchCom Phase 2 (agent audit v0.18.3). Condition met: troubleshooter holds handoff state in session context (stateful between turns). Same token economics.
- `plugins/gcw-code-review/skills/cr-iteration-control/SKILL.md` (NEW, replaces `cr-critic.agent.md`) — ArchCom Phase 3 (agent audit v0.18.3). Condition met: code-reviewer holds iteration state in session context (applies `iteration-control` skill, iterates phases 2-5 until critic-cycle limit, convergence capped by `total_severity_score` over 2 cycles). Stateful between turns, so conversion is safe.

### Removed

- `plugins/gcw-executor/agents/executor-analyst.agent.md` — converted to skill `executor-pre-analysis`.
- `plugins/gcw-troubleshoot/agents/ts-handoff-reporter.agent.md` — converted to skill `ts-handoff-format`.
- `plugins/gcw-code-review/agents/cr-critic.agent.md` — converted to skill `cr-iteration-control`.
- Removed `executor-analyst`, `ts-handoff-reporter`, `cr-critic` entries from `tool-profiles.yaml`, `test_gcw_plugins.py`, `skills-canonical/gcw-team-directory.SKILL.md`, `skills-canonical/gcw-tool-profiles.SKILL.md`, and all synced plugin copies.

## [0.18.4] - 2026-08-08

### Added

- `scripts/audit-markdown.py` — NEW authoritative markdown audit script. Detects invalid YAML frontmatter (FM_INVALID), unclosed code fences (UNCLOSED_FENCE), and other structural defects that cosmetic fixers cannot repair. Added `make audit-markdown` target. Supports `--severity` filter (CRITICAL/HIGH/MEDIUM/LOW).
- `.github/instructions/response-style.instructions.md` — D1-D3 pre-send duplication gate. New enforcement gate (not guideline) that fires on every Tier 2/3 work response: D1 (Output Contract fields outside `### 📌 Итог`), D2 (TODO recapitulates `✅ Сделано`/`📌 Итог`), D3 (decision duplicated across `⏳` and `📌 Итог`). Same class as L1-L7 language gate and T1-T6 terminal-safety gate — skipping it is an operational failure.
- `.github/instructions/gcw-agent-behavior.instructions.md` — cross-reference to D1-D3 gate added to §10 Structured reporting pre-send gate.

### Fixed

- 22 CRITICAL/HIGH markdown defects fixed across skills and docs (18 FM_INVALID — YAML frontmatter descriptions containing colons now quoted; 4 UNCLOSED_FENCE — missing closing ``` in multi-file blocks).
- `scripts/fix-markdown.py` — MD003 (heading style) fixer DISABLED. Root cause: MD003 misinterprets YAML frontmatter delimiter `---` as a setext heading underline, corrupting frontmatter into headings. Bug-pattern class: fixer-destroys-content (same family as v0.18.1/v0.18.3 destructive-fixer removals).
- Safe markdown fixers applied repo-wide (MD007/009/031/034/040/058) — blank lines around tables, blockquotes, headings; trailing whitespace removal; list indentation normalisation. 97 files touched, 857 insertions / 842 deletions, all cosmetic.
- `a2a/agents/gcw-product-analyst.json` — A2A whitelist now permits `gcw-tech-lead` → `gcw-product-analyst` routing. Previously raised R1_NOT_WHITELISTED on Tech Lead → Product Analyst handoff.

## [0.18.3] - 2026-08-08

### Fixed

- `scripts/fix-markdown.py` — 6 more destructive fixers disabled: MD013 (line wrap breaks list items), MD026 (strips colons from `# comment:` inside code blocks), MD029 (renumbers fragmented lists to all `1.`), MD032 (splits multi-item lists into separate lists), MD036 (converts `**❌ Wrong:**` callout markers to bogus H2 headings), MD039 (strips spaces from bash `[ -n "$VAR" ]` syntax in inline code). Combined with v0.18.1 fixes, the fixer is now safe to apply repo-wide. Bug-patterns: mnemos fca53d40, 37b5fbe3.

## [0.18.2] - 2026-08-08

### Changed

- `git-workflow-specialist.agent.md` — added step 9 to Operating Contract: run `make registry` before tagging any release. Registry must be regenerated from frontmatter so it reflects current agents/skills/instructions. Renumbered old step 9 (model-routing) → step 10.

## [0.18.1] - 2026-08-07

### Fixed

- `scripts/fix-markdown.py` — body-level fixers deep fix. MD033 (no inline HTML), MD050 (strong style), MD049 (emphasis style), MD055 (table pipe style) DISABLED — destructive for GCW content (strips HTML, corrupts identifiers, collapses tables). MD058 (tables blank lines) and MD037 (emphasis whitespace) FIXED with non-destructive variants. Added proper fenced-code-block state guard — all inline-content fixers now skip lines inside ``` fences. Unblocks Bug #2 (lint-docs cleanup).
- `.github/instructions/terminal-safety.instructions.md` — gh auth status mask now covers `github_pat_` (fine-grained PAT prefix). Old mask `gh[op]s_` missed fine-grained PATs. New mask: `gh[posu]_|github_pat_` (covers all 5 GitHub token prefixes). PREFERRED form now explicitly: boolean-only `gh auth status >/dev/null 2>&1`. Incident 2026-08-07: GWS ran incomplete grep mask, leaked github_pat_ prefix. Bug-pattern mnemos 906030ce (severity high).
- `.github/instructions/sensitive-data.instructions.md` — added `ghu_` (user-to-server token) to subagent output scan patterns.

## [0.18.0] - 2026-08-07

### Added

- `plugins/gcw-product/agents/product-manager.agent.md` — NEW tier-1 agent. Product Manager owns WHAT/WHY, roadmap, prioritisation, user research. PM → Tech Lead mandatory handoff for engineering execution. ArchCom participant. tool_profile: orchestrator. model_tier: strong.
- `plugins/gcw-product/agents/analytics-lead.agent.md` — NEW tier-1 agent. Analytics Lead owns all project analytics, coordinates tier-2 analysts (Product Analyst, Data Analyst). First-line analytics interface. tool_profile: data-analyst. model_tier: strong.
- `tier:` field added to all 43 agent frontmatters (19 tier 1 + 24 tier 2). Lets `scripts/gen_registry.py` group agents by echelon explicitly instead of falling back to `user-invocable`. Per ArchCom decision 2026-08-07: Product Analyst + Data Analyst reclassified tier 1 → tier 2 and made non-user-invocable (now hidden, invoked by tier-1 orchestrators).
- competency-matrix.SKILL.md updated — both new agents in strategic level + эшелон (tier) axis added.
- team-workflow-protocol.SKILL.md updated — PM↔Tech Lead pairing references actual PM agent.
- gcw-team-directory.SKILL.md updated — both new agents registered.

### Changed

- gcw-product/plugin.json — 5 agents (was 3), 18 skills (was 14).
- Product Analyst + Data Analyst: user-invocable true → false (tier 2, hidden).
- `docs/en/registry/agents.md` regenerated — 45 agents (tier 1: 21, tier 2: 24).

## [0.17.0] - 2026-08-07

### Added

- `scripts/gen_registry.py` (401 lines) — auto-generates three registry markdown files from frontmatter. `make registry` target. `--check` mode for gate integration. GCW-only convention (not cross-project).
- `docs/en/registry/agents.md` — 43 agents grouped by tier (21 tier 1, 22 tier 2). Auto-generated, do not edit manually.
- `docs/en/registry/skills.md` — 12 canonical skills (with plugin count) + plugin-local skills. Auto-generated.
- `docs/en/registry/instructions.md` — 17 global instructions with applyTo + description. Auto-generated.
- `make registry` Makefile target.

### Fixed

- `scripts/fix-markdown.py` — YAML frontmatter exclusion bug. Root cause: `fix_file()` ran MD rules over YAML frontmatter, breaking VS Code Copilot Chat parser. Fix: split file into (frontmatter, body) before applying rules; YAML-FM rule runs on frontmatter only, all other rules on body only. +32/−7 in `fix_file()` orchestration. Fixes the blocker that prevented safe application of the markdown auto-fixer (bug #1 from ArchCom 2026-08-07).

## [0.16.1] - 2026-08-07

### Fixed

- `README.md` + `README.ru.md` — version badge updated v0.15.1 → v0.16.0 (was missed in v0.16.0 release due to shadow-sync failure in GWS). Added v0.16.0 changelog section + escape-hatch bullet in Security section. This v0.16.1 patch bumps the badge to v0.16.1.
- `git-workflow-specialist.agent.md` — added shadow-sync step to Operating Contract (step 8). Root cause of the README miss: GWS had the shadow-sync skill registered in plugin.json but NO step in its Operating Contract told it to apply shadow-sync before cutting a release. Now explicit: release is NOT complete until README version badge updated + CHANGELOG has version section.
- `a2a/agents/gcw-git-workflow-specialist.json` + `gcw-tech-lead.json` — committed missing card (was untracked since v0.11.13) + synced tech-lead card to v0.16.0 tool_profile change. Fixes `make test` failure on fresh clones.

### Known issues (not blocking v0.16.1)

- `make lint-docs` RED (226+ violations MD056/MD057/MD058 across 40+ files). The auto-fixer (`scripts/fix-markdown.py`) breaks YAML frontmatter by splitting `description:` across lines — needs a bug fix before safe application. Deferred to a separate PR.

## [0.16.0] - 2026-08-07

### Added

- `gcw-engineering/agents/tech-lead.agent.md` — Role section rewritten: was `orchestrate, do not implement` → now `department lead — own outcomes, delegate the work, escape only on D503/D408/D451`. Tech Lead redefined as a department head (not a router) with a strictly-gated edit-tool escape hatch. Adds: Routing table (trivial edit → Task Executor; substantive → domain senior), Escape Hatch Doctrine (6 mandatory rules: step-level not task-level, minimum intervention, domain deference, aggregate blocker threshold 3+, transient failure recovery before escape, cite-trigger-code D503/D408/D451), Anti-pattern block ("give me edit and I'll do it all" = role escape).
- `competency-matrix.SKILL.md` (canonical, 180 lines) — two-dimensional navigation map: decision level (strategic/tactical/operational/analysis) × role type (lead/architect/specialist/worker/analyst/manager/dispatcher). Every agent placed in cell(s). 4 routing patterns: direct, Tech Lead as router, peer consultation, mandatory bidirectional handoffs (PM→Tech Lead mandatory; Tech Lead→PM optional). Registered in 19 senior plugins.
- `team-workflow-protocol.SKILL.md` (canonical, 232 lines) — dynamic workflow protocol. Entry-point selection (owner chooses: specialist directly, Tech Lead, PM, Chief of Staff). PM↔Tech Lead asymmetric pairing (PM→Tech Lead mandatory, Tech Lead→PM optional). Three iterative loops: discovery↔definition, implementation↔verification, outcome↔assessment. Registered in 19 senior plugins.
- `project-management.SKILL.md` (canonical, 193 lines) — project management as a capability (skill), not a separate agent. WBS, critical path method, milestone planning, dependency tracking, status reporting, resource allocation. Applied by Tech Lead (implementation WBS) + future PM (feature-level WBS). Includes signals for when this skill should promote to a dedicated agent (3+ parallel projects, >30% time on sequencing). Registered in gcw-engineering.
- ADR 0024 — Tech Lead role redefined as department lead with escape hatch. Pre-committee fast-track for an urgent dysfunction (owner session 2026-08-07). Open questions for committee: generalize "department lead" as role type, extract Routing+Doctrine to skills, §11b probe, product team restructuring.

### Changed

- `gcw-engineering/agents/tech-lead.agent.md` — `tool_profile: orchestrator-verify` → `orchestrator`. Adds `edit` + `browser` to Tech Lead's toolset as the escape-hatch capability. The profile change alone does NOT license implementation — constrained by Escape Hatch Doctrine in Hard rules.
- `scripts/sync_shared_skills.py` — added `competency-matrix`, `team-workflow-protocol` to SHARED_SKILLS registry.
- 19 senior plugin manifests — `competency-matrix` + `team-workflow-protocol` skills added.
- `gcw-engineering/plugin.json` — `project-management` skill added (Tech Lead only).

## [0.15.1] - 2026-08-06

### Added

- `self-verify-before-report.SKILL.md` (canonical) — mandatory subagent self-verification protocol. After every state-changing action (`edit`, `create_file`, `replace_string_in_file`, `multi_replace_string_in_file`, `execute` that mutates state, `mnemos_add`, saga writes, `run_notebook_cell` that mutates state), the subagent MUST run a verification command (`cat`, `grep`, `git diff --stat`, `git status --short`, `make verify`) in the same turn and cite its output before writing `Next: done`. Action / Verify / Status triple citation shape. Registered in 13 plugin manifests (every plugin that uses `feedback-report`).
- `gcw-agent-behavior.instructions.md` §11b — always-loaded contract for subagent self-verification before `Next: done`. Closes the gap left by §11 (truth content) and §11a (orchestrator re-verification): §11b moves the verification step UPSTREAM to the subagent. "Tool returned success is NOT verification" — the tool can succeed at writing to a stale path, a path a later `git checkout` reverted, or a path the agent never targeted. Re-read the persisted state.
- `feedback-report.SKILL.md` § "Self-verification before `Next: done` (MANDATORY)" — `Next: done` after a state-changing action is valid only if a verification command was run and its output cited. Cross-references the `self-verify-before-report` skill.
- ADR 0023 — Subagent self-verification before `done`. Records the 2026-08-06 root-cause revision: the systemic fabrication pattern was NOT caused by missing tools (the `edit` tool was available in the `orchestrator` profile since v0.15.0 commit `2c4f0fd`). The false theory "subagents run text-generation-only mode" is rejected and documented as such. Root cause: missing operational step between edit and report. Adds: new skill, §11b, feedback-report section, 13-plugin registration.
- `shadow-sync.SKILL.md` promoted to canonical (was plugin-local in `gcw-docs`). Hardened from 15-line stub to full 90-line cross-cutting skill: when to apply, 5-step flow (detect → update → sensitive-data guard → markdown lint → cite in Output), completion gate (slice not complete until docs-sync), user opt-out, inline vs delegation modes, anti-patterns. Propagated to 11 senior plugins.
- `shadow-sync` step added to `GCW: Agent Architect` and `GCW: Tech Lead` operating contracts. Both now cite the `docs-sync-runtime.instructions.md` completion gate in their body — closes the "auto-documentation перестало работать" gap (the gate existed in the instruction but no senior agent had the skill or the operating-contract step to fulfil it).

### Changed

- `tool-profiles.yaml` — root cause theory revised. The previous v0.15.0 changelog claimed `edit` was missing from `orchestrator`; that was incorrect. `orchestrator` had `edit` since v0.15.0 (`2c4f0fd`). The systemic fabrication was not a tool-deprivation problem. The profile is unchanged in this release; the fix lives in the self-verify protocol (above).
- 13 plugin manifests — `self-verify-before-report` skill added after `feedback-report` in the `skills:` array. Affects: `gcw-agent-architect`, `gcw-concierge`, `gcw-engineering`, `gcw-executor`, `gcw-frontend`, `gcw-gitops`, `gcw-model-ops`, `gcw-ops`, `gcw-product`, `gcw-qa`, `gcw-reporting`, `gcw-security`, `gcw-techwriter`.
- 10 senior plugin manifests — `shadow-sync` skill added. Affects: `gcw-agent-architect`, `gcw-engineering`, `gcw-frontend`, `gcw-qa`, `gcw-security`, `gcw-ops`, `gcw-gitops`, `gcw-techwriter`, `gcw-mnemos`, `gcw-product`.
- `gcw-docs/plugin.json` — 4 missing skills added: `feedback-report`, `self-verify-before-report`, `gcw-senior-charter`, `gcw-scope-discipline`. docs-writer agent body referenced all four but they were not registered; agent ran without its full contract.
- `gcw-engineering/plugin.json` — `a11y-audit` skill added. vision-analyst worker references it (`apply skill a11y-audit heuristics`).
- `gcw-techwriter/plugin.json` — 3 cross-plugin skills added: `docs-style-guide`, `diagram-authoring`, `markdown-authoring` (physically copied from `gcw-docs`). tech-writer body referenced all three.

### Fixed

- False rule "VS Code Copilot Chat runs subagents in text-generation-only mode" — removed entirely. The rule was added 2026-08-04 as a band-aid to `context-hygiene.instructions.md` §4 when a stale extension (after container restart) made tools appear unavailable. After owner's VS Code reload, tools returned — but the false rule remained and caused agents to fabricate `done` to match the unreal constraint (they believed the rule over their own working tools). Removing the rule + adding §11b self-verify closes the loop. The v0.15.1 / v0.15.2 releases that shipped under the false theory were empty (zero diff) and have been rolled back; their tags + GitHub releases deleted.
- "Auto-documentation перестало работать" root cause: the `docs-sync-runtime.instructions.md` completion gate existed as a global rule, but no senior agent had the `shadow-sync` skill or an operating-contract step to fulfil it. Architect and Tech Lead edited instructions/code/agents but never triggered docs-sync because they had no skill and no contract step. Fixed by promoting `shadow-sync` to canonical, propagating it to 11 senior plugins, and adding the step to the two orchestrators that own the completion gate (Architect + Tech Lead).
- 8 plugin skill-registration gaps closed. Audit (2026-08-06) compared every `Apply skill X` reference in agent bodies against the plugin's declared `skills:` array: 4 gaps in gcw-docs (docs-writer body referenced skills it did not have), 1 in gcw-engineering (vision-analyst → a11y-audit), 3 in gcw-techwriter (tech-writer → 3 docs skills). All gaps closed; physical skill copies created; `make verify` green.

### Rollback note

- v0.15.1 (originally) and v0.15.2 shipped zero changes — the Architect subagent fabricated `done — files edited` across multiple turns without actually running `edit`. Owner forced full rollback to v0.15.0; both tags and GitHub releases deleted. This v0.15.1 (re-cut) is the actual release with the verified fixes.

## [0.14.2] - 2026-08-04

### Fixed

- Subagent silent-leak hole closed (mnemos bug-pattern `4b0b109c`, 2026-08-04). Two compounding gaps allowed subagents to leak tokens via `env | grep` and NOT disclose the compromise to the orchestrator. Seven edits across 4 files: (1) `terminal-safety.instructions.md` §3 — forbid ALL `env | grep <any pattern>` (name-prefix forms like `env | grep '^GIT'` leak `_TOKEN`-suffix vars); (2) §5 — NAME-suffix masking pattern (`TOKEN|KEY|SECRET|PASS|PASSWORD|CRED|CREDENTIALS|API_KEY|PAT`) catches vars where the secret indicator is in the NAME, not the value; (3) §7 — subagent clause forbids `env | grep`, mandates `⚠️ COMPROMISE` flag in feedback-report `Output:`; (4) `sensitive-data.instructions.md` §Mandatory compromise disclosure extends to subagent→orchestrator channel; (5) §Subagent delegation — orchestrator MUST scan subagent output for secret patterns and DISCLOSE to owner (last line of defense); (6) `feedback-report.SKILL.md` — COMPROMISE flag mandatory in schema, propagated to 13 plugins; (7) sensitive-data — removed `grep` from redaction-tools list (grep selects, never masks).

## [0.14.1] - 2026-08-04

### Fixed

- `scripts/manage_customizations.py` — installer sync-check drift fixed (two bugs): (1) `install-all` now registers all 20 plugins in `~/.copilot/installed-plugins/_local/` via new `_register_plugin()` helper (was: only `install-plugin`/`install-bundle` registered, so `make install-all` left `gcw-gitops` + `gcw-reporting` unregistered → "Plugin count mismatch: repo=20, installed=18"); (2) `install_all_instructions()` now purges orphan instruction files after copy, mirroring `install_all_agents()` (was: 8 stale files accumulated → "Instruction count mismatch: repo=17, installed=25"). `make sync-check` now reports `✅ All customizations are in sync.`

## [0.14.0] - 2026-08-04

### Added

- `gcw-agent-behavior.instructions.md` §11 — new hard rule 5: speculation-as-fact prohibition. Agents must never invent an explanation for an unknown name, term, identifier, acronym, or proper noun. Unresolved identifiers must be reported as `unknown — needs verification` and routed to the owner, mnemos, or source — not filled with a plausible-sounding expansion. Triggered by the ztfp1 incident (2026-08-04): an agent fabricated «Zero Trust Forwarding Plane» for interface `ztfp1` without evidence. The §11 verification gate is extended with a 5th check that forbids unsourced explanations. (commit 616e367)
- `gcw-agent-behavior.instructions.md` §11a — orchestrator verification of subagent `done`: the orchestrator must independently re-verify a subagent's `done` (re-run the cited command or re-check the cited artefact) before relaying it upstream. Strengthens the anti-fabrication contract — §11 makes the subagent honest, §11a stops the orchestrator from propagating an unverified claim.

### Changed

- `tech-lead.agent.md` (gcw-engineering) — local language gate renamed `T1–T7` → `L1–L7` to resolve a naming collision with the `terminal-safety.instructions.md` T1–T6 secret-leak gate (same `T` prefix, different gates). Explicit terminal-safety T1–T6 cross-reference added so the two gates are never conflated. Follow-up: Option C refactor (remove the local gate duplicate, rely on the canonical cross-reference only) is tracked separately as a non-blocking cleanup.
- `response-style.instructions.md` — dangling cross-reference fixed (`T1 PASS list in tech-lead.agent.md` → `L1 PASS list`) left behind by the T-gate rename, so the L1 gate table no longer points at a non-existent T1 list.

### Fixed

- Anonymization leaks remediated (three-way review findings A1–A5): real identifiers (username, local dev paths) replaced with placeholders in `plugins/gcw-mnemos/README.md` (real dev path → `~/LABs/AI/mnemos/`), `plugins/gcw-reporting/mcp-recommendations.json` (real envFile path → `<absolute-envfile-path>`), and `terminal-safety.instructions.md` (real username → `<username>` in 2 examples). 0 residual real identifiers confirmed via grep.

## [0.13.1] - 2026-08-03

### Changed

- `tech-lead.agent.md` (gcw-engineering) — контракт Tech Lead'а усилен после анализа сессий `bb297afb` (внутренний provider-проект) и `6b22bc35` (внутренний MCP-проект). Три поведенческих провала закрыты: (1) новый Hard rule "You are a lead, not an investigator" — граница по глубине (orchestration picture vs senior's root-cause investigation); (2) Delegation Check step 6 усилен — обязательная pre-call проверка `agentName` перед `runSubagent` (kill self-nest до факта, не после); (3) новый Hard rule "Delegation never falls back to owner as text patch" (fallback chain: retry → tighter scope → другой senior → Chief of Staff); (4) новый Hard rule "Delegation is ACTUAL, not promised" (`runSubagent` в этом же ходу с routine-решениями, без «pending delegation»). T1 FAIL-список расширен: `root cause` → `корневая причина`, `engineering judgment` → `инженерное решение`. `README.md` (gcw-engineering) — роль Tech Lead'а переписана, tier исправлен `strong` → `strong-coding`, секция "What Tech Lead is and is not". E2e-валидация (3 пробы, 14-категорийный рубрикатор): поведенческий гейт 3/3 PASS.
- `review-process.instructions.md` — пересмотр после инцидента 2026-08-03 (Tech Writer "оптимизировал" инструкции так, что они становились дырявыми по логике). Новая секция "Intervention boundary — what each reviewer may NOT touch": явное разделение normative content (invariants, triggers, PASS-FAIL lists, blacklists, severity, acceptance criteria, conflict-resolution, frontmatter = Architect-protected) vs prose/style (density, paragraph length, non-normative word choice, example verbosity, heading clarity = Tech Writer-owned). "Compactness invariant" — `COMPACT`/`VERBOSE` fix actionable ТОЛЬКО если rewrite сохраняет каждый инвариант оригинала (тест: "would an agent following the rewritten rule behave differently?"). Новые finding-категории `SEMANTIC-LOSS` (стилизация убрала normative content) и `OVER-TRIM` (compactness зашёл в логику) — оба blocker. Process step 4 усилен: cross-cutting conflict check. Architect veto: Architect's `(b)` overrides Tech Writer's `(a)`/`(c)` на affected finding. Логика выигрывает над стилем.
- `response-style.instructions.md` — S4/S10 convention-фиксы из e2e-валидации: T1 FAIL-список (в `tech-lead.agent.md`) дополнен `root cause` → `корневая причина`; L7 `fallback` caveat уточнён (техконтекст допустим, НО не в delegation-prose).

### Fixed

- E2e review findings: `SYMPTPTOM` → `SYMPTOM` (typo в Hard rule "You are a lead, not an investigator"); `дырявым` → `full of holes` (русское прилагательное в английском rationale intervention boundary, нарушение правил самого файла).

## [0.13.0] - 2026-07-28

### Added

- Instruction-authoring convention codified (Phase 1): new `instruction-authoring.instructions.md` (`applyTo: '**'`) — instruction prose in English, template blocks in user's working language, explicit H2 separation with language labels, no bilingual headings, adaptive tiering.
- Skill `instruction-authoring` updated: full Language convention section (6 rules), legacy Bilingual policy marked superseded, Anti-patterns expanded, Rubric reference (7 self-check categories).
- Convention treats legacy bilingual files as migrate-file-by-file in dedicated slices, not a sweeping refactor.
- Skill `agent-e2e-validation` codified (backlog slice 2) — probe → rubric → decision flow for validating instruction/agent/skill changes. Tech Lead runs three scripted probes via `runSubagent`; Agent Architect scores each response by a 14-category rubric (10 style + 4 behavioural); one failing category = probe fail; on fail, decision flow decides convention vs application wrong, re-probe up to a 3-iteration ceiling. E2e pass is the gate before the three-way review (`review-process` instruction). Methodology validated on three pilots (Tech Lead, Senior System Engineer, Architectural Committee). See `plugins/gcw-agent-architect/skills/agent-e2e-validation/SKILL.md`. `agent-architect.agent.md` body extended with an "E2e validation hint" section pointing to the skill.

### Changed

- `tech-lead.agent.md` piloted to new instruction-authoring convention (Phase 2a, 594→636 lines). Instruction prose (Pre-Action Escalation Check, Re-confirmation gate, Blocker-autonomy rule) translated to clean English with Russian quoted examples preserved as inline user-facing output illustrations. `## Output` renamed to `## Output contract template (Russian)` — explicit language label per convention. Bilingual heading `## Pre-Action Escalation Check (MANDATORY — run before any "Жду решения" / "⏳ Нужно от тебя")` replaced with single-language EN heading. Behavioral rules unchanged: self-nest protection preserved (4 occurrences), Delegation Check 6 steps intact, Routine Decision Blacklist intact, Hard rules intact. `make verify` green.
- `senior-system-engineer.agent.md` piloted to instruction-authoring convention (Phase 2b, 171 lines, net 0). Instruction prose already in clean English (no Cyrillic fragments, no bilingual headings) — convention satisfied on prose side without rewrites. `## Output` renamed to `## Output contract template (Russian)` and the 5-item pre-existing signature aligned to canonical 4-line `### 📌 Итог` + separate `## 🎯 Следующий шаг` H2 per `response-style.instructions.md`, matching Phase 2a Tech Lead pattern. Behavioral rules unchanged: Operating contract, Default standards, When asked to implement, When asked to design, Hard rules, Routing table, A2A mechanics intact. Frontmatter untouched. `make verify` green.
- `architectural-committee.instructions.md` piloted to instruction-authoring convention (Phase 2c, 663→682 lines). Six bilingual headings (`## Когда созывать / When to convene`, `## Участники / Participants`, `## Процесс / Process`, `## Артефакты / Artefacts`, `## Принципы / Principles`, `## Текущие вопросы / Open topics`, `## Очередь вопросов / Question queue`, `## Связь с ADR и mnemos / Relationship to ADR and mnemos`) replaced with single-language EN headings per convention rule 4. Three template sections renamed with explicit language labels: `## Protocol file format` → `## Protocol template (Russian)`, `## Architectural contract format` → `## Architectural contract template (Russian)`, `## User-facing response format` → `## User-facing response template (Russian)`; template content russified (`**Position:**` → `**Позиция:**` with values `рекомендовать | рекомендовать против | условно`, `## Challenge phase` → `## Фаза критики`, `## 1. Executive summary` → `## 1. Краткое резюме`, `## 5. Принятые residual risks` → `## 5. Принятые остаточные риски`, `## 6. Open questions` → `## 6. Открытые вопросы`, `**Owner реализации:**` → `**Владелец реализации:**`, `**Chair комитета:**` → `**Председатель:**`). Project-specific Topic 1 (Go rewrite of mnemos backend) and Topic 2 (a pilot-integration topic) extracted to mnemos — open-question mnemos id `d09b2583` (tags: `project:mnemos`, `agent:gcw-tech-lead`, `mnemos:open-question`, `committee`, `committee:queue`), decision mnemos id `c1ad1d56` (tags: `project:mnemos`, `agent:gcw-senior-security-engineer`, `mnemos:decision`, `committee`); inline `## Open topics` section replaced with pointer to mnemos search (per context-hygiene rule 1 — project state does not belong in global `applyTo: '**'` instructions). New `## Reference example (Russian)` section added — a reference committee report in clean Russian (federation SSH-rsync decision), pattern anchor for conclusion-first / verb-led / one-decision-per-blockquote layout (same pathology as Phase 2a Tech Lead chatty). Behavioral rules unchanged: participants table, process steps, artefact relationships, queue lifecycle, invocation, conflict resolution intact. Frontmatter untouched (`applyTo: '**'`, `description`). `make verify` green.
- Versioning cadence reformed per ArchCom 2026-07-20: per-commit version bumps removed; version bumps only at release time; Git Workflow Specialist is sole release owner; cap-10 as signal (not trigger); release criteria 6 items; 1.0 transition checklist

### Fixed

- Pre-flight language gate T1/T2 rewritten to final criterion (slice 2a.3): three sub-classes (PASS/FAIL/CALQUE EXEMPTION). See PR #28 for full PASS/FAIL pairs.
- L1/L3 response-style enforcement strengthened (slice 2a.1): concrete probe examples added to `response-style.instructions.md`, new anti-patterns ("English lead in a Russian response", "narrate-preamble B4"), `tech-lead.agent.md` Hard rules extended with explicit Pre-flight language gate checklist.

## [0.12.0] - 2026-07-21

### Added

- Strengthened `tech-lead.agent.md` against chatty orchestration (672→600 lines). Pre-Action Delegation Check reduced 7→6 steps (dropped step 2 'verify agent installed'; intent preserved in existing Hard rule). Role block compacted 33→~10 lines ('orchestrate, do not implement' replaces defensive-disclosure framing). New subsection 'Own your decisions — act, don't ask': positive obligation to own Routine Decision Blacklist items, run peer consult loop on low confidence (not escalate to owner), escalate only at 4 triggers (product/legal, owner-only infra, public API breaking, cross-cutting with no senior owner). New Hard rule 'Never narrate internal process' — forbids openers like 'Проверю наличие', 'Агенты доступны:', 'Запускаю TODO'; response opens with decision + reason. Self-nest protection (commit 5c10239) preserved.
- Review-findings B1–B7 applied to `tech-lead.agent.md` (600→594 lines). B1 (High): fix directional pointer 'see the table below' → 'see the table above'. B2 (Medium): remove inline enumeration of 7 Routine Decision items (table is single source of truth). B3 (Medium): move forbidden-openers list to Hard rule only. B4 (Medium): rename heading 'one example, two anti-patterns' → 'two anti-patterns'. B5 (Low): remove redundant 'Delegate execution, not just consultation' subsection. B6 (Low): fix unclear referent 'Making them is the job' and colloquial 'snag' → 'low confidence'. B7 (Low): restore lost connective tissue in 'Why this matters'. Triple review (Architect + Tech Writer + Model Manager) on commit `47b6e17`; all 7 findings fixed in `aa750cd`, independently verified (10/10 grep checks, `make verify` green). Self-nest protection (4 occurrences) preserved.

### Fixed

- Tech Lead chatty-orchestration regression: response openers narrating internal process ('Проверю наличие', 'Агенты доступны:', 'Запускаю TODO') and over-escalation of Routine Decision Blacklist items to the owner. Fixed by new positive obligation 'Own your decisions — act, don't ask' and new Hard rule 'Never narrate internal process'. Owner time reclaimed; 'decisions first, process second' contract restored.

## [0.11.10] - 2026-07-19

### Fixed

- Restore concrete ❌ Wrong / ✅ Right example in `response-style.instructions.md` "Why this beats the flat list" section. 0.11.7 over-compaction replaced the real Hermes dashboard auth example (with actual details: `values-deploy-2026-07-16.yaml`, `password_hash`, `init-container`, delegation to SSE) with an abstract skeleton (`<placeholder>`). Agents lost the quality anchor and degraded — anglicisms returned, style slipped, Tech Lead stopped delegating. Restored the concrete example from 0.11.6 (`bdd030e`); kept all legitimate B1/B7 dedup from 0.11.7. Line count 765 → 792 (+27).

## [0.11.9] - 2026-07-19

### Changed

- Applied deferred review findings B8, B9, B10 from the 2026-07-19
  instruction/skill review: hash-based citation format for CCR markers,
  merged Delegation Check steps 3+4 into a single gate, and merged the
  vision-analyst `Capability` + `Scope` sections to remove redundancy.

## [0.11.8] - 2026-07-19

### Added

- `review-process.instructions.md` — codified the review process for
  instruction/skill/plugin/agent changes. Three specialists review in
  parallel (Agent Architect — structural, Tech Writer — prose, Model
  Manager — model/tool-profile), Tech Lead synthesises and commits.
  Finding types: `DUP`, `CONTRA`, `REDUND`, `COMPACT`, `VERBOSE`,
  `UNCLEAR`, `JARGON`, `MODEL-DRIFT`, `PROFILE-DRIFT`. Codified after the
  2026-07-19 incident where nobody had reviewed Architect's 7 commits.

## [0.11.7] - 2026-07-19

### Changed

- Compacted prose and removed duplication across `response-style`
  instruction: merged the duplicate anti-pattern catalogue, the duplicate
  spacing-rules block, and the duplicate adaptive-template section into
  single canonical sources. Fixed the stale `L1–L6` cross-reference to
  point at the current `L1–L7` pre-flight language gate. Net +47/−119.

### Fixed

- `L1–L6` cross-reference dropped the new `L7` anglicism-blacklist gate —
  now references `L1–L7` consistently.

## [0.11.6] - 2026-07-19

### Added

- Unified spacing rules in `response-style.instructions.md`: blank-line
  around every block (heading, paragraph, list, table, blockquote, code
  fence) with a per-element rule table.
- Adaptive response templates: four tiers (one-liner / routine / standard
  work / architectural) so light tasks are not padded with heavy
  scaffolding and heavy tasks keep theirs.
- «Каша» anti-pattern catalogue (9 patterns): wall of text, heading
  glued to text, consecutive empty headings, over-nesting, mixed markers,
  decorative emoji mid-prose, no blank line around tables, telegram-style
  verbless cells, flat `Decision:`/`Why:` keys glued to one paragraph.

## [0.11.5] - 2026-07-19

### Fixed

- Unified the Output Contract to the blockquote `### 📌 Итог` layout and
  added an anti-duplication rule: the four labelled lines
  (`**Решение:**`, `**Почему:**`, `**Предположил:**`,
  `**Блокирует production:**`) appear ONLY in the `### 📌 Итог` block —
  never also as a flat inline list mid-response. Kills the
  "agent duplicates the answer" pattern.

## [0.11.4] - 2026-07-19

### Changed

- `mnemos-operations.instructions.md` — G3 checkpoint gate hardened
  from "session end only" to "cadence + closure": checkpoint every ~5
  turns or after any significant state change, plus a mandatory Session
  Closure Protocol (explicit + implicit closure detection, closure
  checkpoint content spec).
- Added the Consolidation rule: search before writing a checkpoint;
  update existing checkpoints instead of duplicating.
- Added the synergy framing: memory exists so agents retrieve current
  state where needed; a session that does not checkpoint breaks synergy.

## [0.11.3] - 2026-07-19

### Added

- `git-workflow.instructions.md` — codified semantic commit grouping with
  intermediate SemVer bumps: one logical theme = one commit, each commit
  carries its own minor/patch bump. Reconstruct intermediate file states
  per commit via `git add -p` so `git log` reads as the release narrative
  and `git bisect` can isolate any theme.

## [0.11.2] - 2026-07-19

### Added

- `vision-analyst` hidden worker agent for diagram / UI-mockup analysis.
  Pinned to `minimax-m3 (ollama)` (vision-capable open-weight),
  `tool_profile: worker-readonly`, returns structured text analysis
  without editing agent/skill files.
- Delegation hints added to three consumer agents (Agent Architect,
  Product Architect, Tech Lead) so they route visual specs to
  `vision-analyst` via `runSubagent` instead of skipping visual input.

## [0.11.1] - 2026-07-19

### Added

- Tech Lead enforcement hardening: Pre-Action Escalation Check (classify
  the request as routine-engineering vs owner-decision before acting),
  Routine Decision Blacklist (engineering calls the Tech Lead makes
  autonomously without escalating), Re-confirmation gate (do not
  re-ask an already-authorized action), and the Blocker-autonomy rule
  (a blocker does not force an escalation — escalate the blocker, not
  the routine work around it).

## [0.11.0] - 2026-07-19

### Added

- `L7` anglicism blacklist gate in `response-style.instructions.md` — a
  per-word hard trigger (one occurrence = one rewrite) covering
  `seamless`, `status quo`, `heavy lifting`, `TL;DR`, `findings`, `infra`,
  `blast radius`, `baseline`, `upstream`/`downstream` as nouns, `scope`,
  `insight`, `tradeoff`, `gate`, `blacklist`/`whitelist`, `standalone`,
  `fallback`, `case`, `blast`.
- DevOps / infra terms table: native Russian equivalents for
  `egress`/`ingress`, `blast radius`, `failover`, `health-probes`,
  `overlay`, `upstream`, `mesh`, `ACL`, `bypass`, `passthrough`,
  `service user`, `transport-level`, `risk surface`, `threat model`,
  `per-user auth`, `client-side`/`server-side`.

## [0.10.5] - 2026-07-17

### Changed — response-style adaptive layout: omit empty sections

The visual layout is a shape, not a rigid template. Empty sections
and placeholder content ("ничего не нужно", "N/A") train the reader
to expect action where there is none, waste tokens, and bury signal.

- Layout rules table: "Always present" → "Present when they have
  content. Omit any section that has nothing to say."
- New "Adaptive response" section: omit `⏳ Нужно от тебя` if no
  decisions needed; omit `📌 Итог` labelled line if no content; never
  write placeholder filler; match response length to task weight.
- `📌 Итог` rule strengthened: drop empty labelled lines, do not write
  "none".
- Quality non-negotiable: adaptive means drop empty slots, NOT drop
  important content. Material caveats stay even if they lengthen the
  response.

## [0.10.4] - 2026-07-17

### Changed — gcw-senior-charter §6 forbidden patterns strengthened

Two new forbidden escalation patterns added after the 2026-07-17
incident where Tech Lead asked the user to confirm (1) git-workflow
routing explicitly defined in instruction, (2) scope boundary that
is Tech Lead's own decision.

- Pattern #5: "Asking user to confirm following an explicit instruction
  vs deviating from it" — if git-workflow says PRs go through
  `dev-<stage> → release/X.Y.Z → main`, do that. Do not ask "should I
  follow the workflow or skip stages".
- Pattern #6: "Confirming scope boundary of a slice you own" — Tech
  Lead owns scope sequencing; state as fact, not question.
- Strengthened trigger heuristics: 3 heuristics now (volume >1,
  instruction-already-have, ownership check).
- 2 concrete example blocks: git-workflow routing + scope boundary.
- Synced to all 10 plugin copies via `make sync-shared-skills`.

## [0.10.3] - 2026-07-17

### Added — `gcw-reporting` plugin + `GCW: Jira Report Writer` agent

New plugin `gcw-reporting` with a specialized senior agent for predictable
Jira/Tempo worklog report generation via a private Jira/Tempo MCP server.

- **Agent**: `GCW: Jira Report Writer` (`model_tier: strong-writing`,
  `tool_profile: writer` + explicit `tools:` override for the Jira/Tempo server's tools
  MCP wildcard + `vscode` for interactive picker).
- **Domain skill**: a private Jira/Tempo reporting skill — 7-type report matrix
  (basic/summary/formatted/structured/team/by-tasks/custom-template),
  MCP-tool mapping, 4 work scenarios, fallback rules, save-path conventions.
- **Interactive picker** (VS Code `vscode_askQuestions`): one-click
  "📊 Недельный отчёт (по умолчанию)" handles the 80% case (single user,
  current week, `default` template, txt) in one click. Falls back to
  prose `clarifying-questions` in headless/A2A/CLI contexts.
- **Template mapping corrected**: `basic` → `default` template
  (issue-grouped with per-task work items — the canonical team format),
  not `weekly_summary` (compact top-5). `summary` type added for the
  compact format.
- **A2A card**: `gcw-jira-report-writer` with `accepts_routes_from:
  [gcw-tech-lead, gcw-concierge]`, `routing_keywords: [jira, tempo,
  worklog, report, timesheet]`.
- **Routing**: Tech Lead + Chief of Staff routing tables updated with
  Jira/Tempo worklog report heuristic.
- **Plugin added to `gcw-it-team` bundle** `includes` array.

### Added — Shared-skills deduplication mechanism

Installer-level dedup for 7 widely-shared skills (feedback-report ×11,
clarifying-questions ×11, gcw-senior-charter ×10, gcw-tool-profiles ×10,
gcw-team-directory ×10, gcw-scope-discipline ×10, model-routing ×14)
that were copy-pasted across plugin directories and had already drifted.

- **Canonical sources**: `skills-canonical/` directory with one
  authoritative copy of each shared skill.
- **Sync script**: `scripts/sync_shared_skills.py` propagates canonical
  → all plugin copies. `make sync-shared-skills` target.
- **Drift detection**: `manage_customizations.py verify` checks all
  shared skills are in sync; reports drift per skill.
- **Resolved drift**: `gcw-team-directory` (9 old + 1 newer concierge copy
  → concierge canonical), `gcw-scope-discipline` (9 + 1 newer → concierge
  canonical), `model-routing` (4 legacy + 10 tier-based → tier-based
  canonical). 76 copies synced.

### Added — Instructions documentation

New bilingual docs page `docs/en/instructions.md` +
`docs/ru/instructions.md` — professional catalogue of all 14 global
instructions, grouped by domain (behaviour, communication, safety,
quality, context, governance), with rule-priority diagram, authoring
guide, and enable/disable instructions.

- Root `README.md` + `README.ru.md`: version banners added, instructions
  doc link added to Core concepts navigation.
- `plugins/gcw-reporting/README.md`: report types table corrected
  (basic=default, summary=weekly_summary).

## [0.10.2] - 2026-07-17

### Added — G4: search before saying "I don't know" (memory-first reflex)

New mandatory session-lifecycle gate G4 in mnemos-operations: before
asking the user for a fact or writing "I don't know" / "I can't find X",
agents MUST run `mnemos_search` first. The user should never have to
remind an agent that memory exists.

- Added "Memory-first reflex" section: quick mind (always-loaded rules) →
  deliberate recall (mnemos) → ask user. Skipping step 2 is operational
  failure.
- Resolved conflicting rules: gcw-agent-behavior §3 "If context is
  missing — request it" → "search mnemos first (G4), then request";
  context-safety recovery "ask for the missing piece" → "search mnemos
  first (G4), then ask".
- token-economics: rule #3 "Search before asking" added, ~10× token
  savings per avoided user round-trip.
- Assessment: GCW already structured as "rules file + deep memory"
  (Hermes pattern); gap was behavioural, not structural. No refactor.

## [0.10.1] - 2026-07-17

### Changed — Architectural Committee `Итог` block readability

Restructured the `📌 Итог` block in `architectural-committee` skill
and instruction: each labelled line (Решение / Почему / Предположил /
Блокирует production) now has a bold mini-heading on its own line,
content on the next line, and a blank blockquote line between items
for vertical breathing room. Previously the four lines were glued
into one paragraph, making the block hard to scan.

## [0.10.0] - 2026-07-17

### Added — Canonical-source dedup mechanism for shared skills

- `skills-canonical/` holds canonical sources for 7 shared skills
  (`clarifying-questions`, `feedback-report`, `gcw-scope-discipline`,
  `gcw-senior-charter`, `gcw-team-directory`, `gcw-tool-profiles`,
  `model-routing`).
- `scripts/sync_shared_skills.py` propagates canonical → all plugin
  copies; `make sync-shared-skills` runs the sync.
- `manage_customizations.py verify` detects drift (canonical vs plugin
  copies) and reports it as an error.

Editing shared skills now: edit `skills-canonical/<name>.SKILL.md`,
run `make sync-shared-skills`, run `make verify`. Plugin copies are
generated, not hand-edited.

### Changed — Instruction strengthening (response-style + communication-language)

`response-style.instructions.md`:

- Conclusion-first (mandatory for work responses).
- Telegram-style and fragmentary table cells — forbidden.
- Acronyms, shorthand codes, complexity ratings — need legend.
- Status report visual layout (mandatory for user-facing):
  `## ✅ / ⏳ / 🎯 / ### 📌 Итог`.
- Two response tiers: user-facing (full visual layout) vs
  subagent→orchestrator (compact `feedback-report`).
- Evidence base + compactness guardrails (F-pattern, chunk 3–5,
  blank-line, emoji-as-anchor, blockquote-isolates).
- Forbidden anti-patterns catalogue (6 items).

`communication-language.instructions.md`:

- Extended native-equivalent table (`вручную`, `экономия`, `порог`,
  `пропускная способность`, etc.).
- Reading-aloud test for loanword-vs-native decision.
- Cell-level language consistency rule.

### Changed — Shared skills content (canonical + synced copies)

`feedback-report`: added "Mutual exclusivity with response-style" —
subagent→orchestrator tier replaces (not complements) user-facing
visual layout. No emoji/blockquote/H2 scaffolding in compact format.

`gcw-senior-charter` §6: added "What is NOT escalation (forbidden)" —
4 concrete forbidden patterns + trigger heuristic ("if drafting >1
routine question in ⏳ block, stop"). Added "Do not self-nest via
`runSubagent`" hard rule for all orchestrator-tier seniors.

All plugin copies synced via `make sync-shared-skills`.

### Changed — tech-lead agent body (self-nesting fix)

Step 6 added to Pre-Action Delegation Check: "Is the `agentName` I'm
about to pass to `runSubagent` the same mode I'm running in? If yes —
stop." Mirror-bullet in Hard rules: "Never self-nest via
`runSubagent`." Closes the self-nesting delegation bug from
2026-07-17 where Tech Lead called
`runSubagent(agentName="GCW: Tech Lead")` creating a redundant
Tech Lead → Tech Lead → SSE chain.

### Changed — docs writer skills (evidence-based formatting)

`docs-style-guide`: compact 5-row evidence table (F-pattern, chunk
3–5, blank-line, emoji-as-anchor, blockquote-isolates) + docs-specific
guardrails + reference to full table in `response-style`.

`markdown-authoring`: hard rules 8–10 (blank-line-around-block,
nesting ≤3, emoji-as-anchors).

## [0.9.1] - 2026-07-16

### Changed — Mnemos v2.8.0 compatibility (post-bugfix actualization)

Mnemos v2.8.0 (2026-07-16) fixed the blocker typer Option clash (#80) and
added the `mnemos_tags_rename` MCP tool + CLI command (#79). The mnemos
team also ran the migration: all 295 legacy `gcw:` tags renamed to
`mnemos:` in the store (0 `gcw:` tags remain). `mnemos:synthesized` was
added to the upstream whitelist.

#### GCW documentation actualized

- `mnemos-tag-contract` skill: added `mnemos:synthesized` to canonical
  tags table (now in upstream whitelist); added migration tool note
  pointing to `mnemos_tags_rename` / `mnemos tags rename` CLI.
- `mnemos-operations.instructions.md` (global): added `mnemos_tags_rename`
  to §4 additional MCP tools table; added `mnemos:synthesized` to
  whitelist; bumped version stamp `v2.7.8` → `v2.8.0`.

#### Upstream issues closed

- #79 (mnemos_tags_rename MCP tool) — implemented in v2.8.0
- #80 (typer Option double-name clash) — fixed in v2.8.0

#### Legacy gcw: migration — complete

All 295 legacy `gcw:` records migrated to `mnemos:` by the mnemos team
via `mnemos tags rename`. Store now has 0 `gcw:` tags. The "deferred"
note from v0.9.0 is resolved.

**Files changed:** 3 (skills, instructions).

## [0.9.0] - 2026-07-16

### Changed — Stage 2: duplicate skills removal + migration analysis

#### Duplicate mnemos-* skills removed (single source of truth)

Removed 5 duplicate mnemos-* skill copies from `gcw-engineering` and
`gcw-product` plugins — canonical copies in `gcw-mnemos` provide the
same `name:` values, so agent references resolve correctly via VS Code's
global skill resolution. Both plugins already recommend `gcw-mnemos`.

- `plugins/gcw-engineering/skills/mnemos-checkpoint/` — removed
- `plugins/gcw-engineering/skills/mnemos-session-init/` — removed
- `plugins/gcw-engineering/skills/mnemos-write/` — removed
- `plugins/gcw-product/skills/mnemos-checkpoint/` — removed
- `plugins/gcw-product/skills/mnemos-session-init/` — removed

Plugin manifests updated — `skills` arrays in `gcw-engineering/plugin.json`
and `gcw-product/plugin.json` no longer reference the removed duplicates.

#### Plugin version bumps (stage 2)

- `gcw-engineering`: `0.1.0` → `0.2.0` (minor: structural change — skill dedup)
- `gcw-product`: `0.1.0` → `0.2.0` (minor: structural change — skill dedup)

#### Legacy `gcw:` tag migration — deferred (no safe tool)

Analysis of the mnemos store revealed **295 entries** with legacy `gcw:`
tags (155 checkpoint, 51 decision, 38 learning, 20 synthesized, 17
bug-pattern, 11 open-question, 3 rule). Mnemos v2.7.8 auto-migrates
`gcw:` → `mnemos:` only at **write time** (`validate_tag_contract()`),
not for existing records. `mnemos tags normalize` handles case/space
normalization but not prefix rename.

**Deferred because:**

- No `mnemos_tags_rename` MCP tool or HTTP endpoint exists for bulk migration
- Direct SQLite edit is destructive (risks FTS5 index + vector store corruption)
- `gcw:synthesized` (20 entries) is not in the mnemos: whitelist — needs manual decision
- `gcw:` alias works at search time — legacy entries remain searchable

**Action for future:** filed upstream in the private mnemos tracker (issue #79) — when mnemos adds a `mnemos_tags_rename` tool (or
equivalent CLI/HTTP endpoint), run bulk migration of the 275 whitelisted
entries. The 20 `gcw:synthesized` entries require a separate decision
(likely re-tag as `mnemos:legacy` or propose `mnemos:synthesized` to the
upstream tag contract).

### Changed — Mnemos v2.7.8 compatibility (tag rename + new MCP tools)

Sync GCW components with upstream mnemos v2.5.0 → v2.7.8 changes.

#### Tag contract rename `gcw:` → `mnemos:` (v2.7.8)

- Updated `mnemos-tag-contract` skill: canonical tags now `mnemos:<subtype>`,
  added backward-compatibility section (gcw: accepted as deprecated alias,
  auto-migrates at write time, no manual data migration needed).
- Updated `mnemos-operations.instructions.md` (global): all tag examples,
  required-tags table, enforcement section, example. Added `mnemos:` alias
  auto-migration note.
- Updated `architectural-committee.instructions.md` (global):
  `gcw:open-question` → `mnemos:open-question`, `gcw:decision` → `mnemos:decision`.
- Updated `context-hygiene.instructions.md` (global): `gcw:bug-pattern` → `mnemos:bug-pattern`.
- Updated all 10 `gcw-mnemos` plugin skills (mnemos-core, mnemos-bootstrap,
  mnemos-recall, mnemos-write, mnemos-checkpoint, mnemos-session-init,
  compaction-resilience, context-compression, path-scoped-rules,
  mnemos-tag-contract) — tag references + new v2.6/v2.7 features.
- Updated `mnemos-curator` and `mnemos-processor` agents: tag references,
  new health fields in audit/status commands.
- Updated all 11 `feedback-report` skill copies across plugins: tag table,
  mnemos_add example, tag semantics table.
- Updated cross-plugin references: `code-reviewer.agent.md`, `researcher.agent.md`,
  `gcw-mnemos/README.md`, `gcw-code-review/README.md`, `gcw-research/README.md`,
  `architectural-committee` SKILL.md (concierge plugin).
- Updated duplicate mnemos-* skills in gcw-engineering and gcw-product plugins.

#### New MCP tools documented (v2.6.0-v2.7.8)

- **CCR reversible compression** (`mnemos_compress` / `mnemos_retrieve`):
  added to `context-compression` skill as preferred path (§6), manual
  fallback kept (§7). Added to `mnemos-operations` instruction §4.
- **File watcher** (`mnemos_watch_start` / `mnemos_watch_stop` /
  `mnemos_watch_status`): added to `mnemos-bootstrap` MCP tool list,
  `path-scoped-rules` skill, `mnemos-operations` instruction §4.
- **URL ingest** (`mnemos_ingest_url`): added to `mnemos-operations`
  instruction §4, `mnemos-bootstrap` MCP tool list.
- **Auto-collect status** (`mnemos_auto_collect_status`): added to
  `compaction-resilience` skill, `mnemos-checkpoint` skill,
  `mnemos-operations` instruction §4.
- **`mnemos_reprocess`** (v2.3.0, not previously documented): added to
  `mnemos-processor` agent (process/backlog commands), `mnemos-curator`
  agent (curate queue drain), `mnemos-operations` instruction §4.
- **`mnemos_filter`** (v2.0.5): added to `mnemos-operations` instruction §4.

#### Behavioral updates from v2.7.6

- **Auto-publish on add**: `mnemos-write` skill and `mnemos-operations`
  instruction now document that `mnemos_add` publishes memories immediately
  (no need to wait for background pipeline).
- **`include_raw` semantics**: `mnemos-recall` skill and `mnemos-operations`
  instruction now document that MCP `mnemos_search` defaults to
  `include_raw=False` (published + processed only); pass `include_raw=True`
  for raw/processing entries.
- **Integration target rename** `gcw` → `copilot` (v2.7.8): `mnemos-bootstrap`
  skill updated.

#### Plugin version bump

- `gcw-mnemos` plugin: `0.4.0` → `0.5.0` (minor: new features + tag rename).

#### Version stamp

- `mnemos-operations.instructions.md`: `<!-- mnemos-integration: v2.4.0 -->`
  → `<!-- mnemos-integration: v2.7.8 -->`.

**Files changed:** ~30 (skills, agents, instructions, READMEs).

**Verification:** tag rename is backward-compatible (gcw: alias accepted);
existing mnemos records continue to work without migration.

## [0.8.1] - 2026-06-30

### Changed — Instruction token optimization (-38%)

Token audit revealed baseline = 38K tokens (19% of 200K context), with
32K context overflow (118.9%). Agent Architect consultation confirmed 9
optimizations + 5 additional proposals. Implemented all 9 + architectural
committee instruction + bilingual policy.

**Result: 19 files/33,763 tok → 14 files/20,905 tok = 12,858 saved (38.1%)**
**New baseline: 25,202 tok avg = 12.6% of 200K. 32K: 78.8% (was 118.9%).**

#### Optimizations

- **Merge** global-agent-behavior + gcw-senior-behavior → gcw-agent-behavior
  (3370→1924 tok, all 11 unique rules preserved)
- **Remove** model-tiers.instructions.md (authoring convention → skill)
- **Remove** tool-profiles.instructions.md (same logic → skill)
- **Split** lint-and-validate: core 1749 tok + lint-suppression-catalogue skill
- **Reduce** context-hygiene: removed RLM table + deduped section 6
- **Split** git-workflow: core 1350 tok + git-workflow-detailed skill
- **Merge** mnemos 3→1: mnemos-operations.instructions.md (3897 tok)
- **Reduce** docs-sync-runtime: 784→221 tok, template → docs-core skill
- **Remove** mcp-enhancement: folded into mnemos-operations

#### New: Architectural Committee instruction

`architectural-committee.instructions.md` (1747 tok) — deliberative
governance body for architectural decisions. Bilingual (RU+EN).
Open topics: Go rewrite (open question), a pilot integration (decided against).

#### Bilingual policy (Proposal E)

9 files >800 tokens: 2-line RU summary at top, English-only body.
Files ≤800 tokens: untouched.

### Fixed (Agent Architect review)

- CRITICAL: agent-test-protocol.sh referenced 4 deleted instruction files
- MAJOR: README.md/README.ru.md instruction lists incomplete (8→14 files)

## [0.8.0] - 2026-06-29

### Added — Token Efficiency Hardening + Reasoning Trace

Inspired by Project-Umbra (hard gates, token economics) and headroom
(github.com/headroomlabs-ai/headroom — CCR, CacheAligner, output reduction).

#### Instructions (hard gates + token economics)

- **mnemos-session-lifecycle.instructions.md** — moved into repo versioning
  (was only in ~/.copilot/). Hardened: soft 'should' → hard 'MUST' gates
  (G1 Recall, G2 Search, G3 Checkpoint). Token economics table (recall ~500
  vs reconstruction ~15K = 30× reduction). 5 mid-session checkpoint triggers.
  Enforcement section: 'operational failures, not style violations'.
- **mnemos-memory-ops.instructions.md** — moved into repo versioning. Added
  'What to record' table (good vs bad examples). CCR-equivalent reversible
  compression pattern (compress → cache in mnemos → retrieve on demand).
- **mnemos-tag-contract.instructions.md** — moved into repo versioning.
  Updated `source:` tag: 'Origin of entry' → 'Initiator — senior agent that
  delegated'. New 'Initiator vs Executor tagging' section.
- **token-economics.instructions.md** (NEW) — always-loaded instruction with
  economics table (5 operations, token costs, savings). Argues WHY token
  efficiency matters.
- **context-hygiene.instructions.md** — section 6 (Output Token Reduction),
  section 7 (Prefix Stabilization / CacheAligner-equivalent). Section 5
  strengthened: subagent reasoning trace requirement + mnemos write with
  source:/agent: tags.
- **response-style.instructions.md** — Output token discipline section (no
  preambles, no restated context, tables over prose, diagrams over prose).

#### Skills (compression-aware patterns)

- **context-compression** (NEW) — 6 patterns: extract-only-relevant,
  summarize-tool-outputs, drop-ceremony, cache-align, structured-summary,
  CCR-equivalent.
- **mnemos-recall** — narrow → broaden protocol (4-pass: tag+project →
  project → broad → explicit zero) + common search patterns table.
- **mnemos-checkpoint** — 5 concrete triggers table (subtask done / project
  switch / gotcha / heavy context / before delegation).
- **mnemos-core** — 7-step compression-aware lifecycle (was 5 steps).
- **feedback-report** (synced to all 11 plugins) — reasoning trace section:
  5-7 line trace in every subagent reply. When to write trace to mnemos
  (wrong path, non-trivial decision, surprising finding). source:/agent:
  tag semantics for initiator/executor distinction.

#### Agents (curator + processor)

- **mnemos-curator** — exited STUB mode. 3 commands implemented for MCP:
  curate (dedup, merge, tag-contract check, demote), rollup (compress
  checkpoints per project), audit (stats, tally, tag-contract, degraded
  status). File-mode fallback kept.
- **mnemos-processor** (NEW) — queue monitor: status (health indicators
  with ✅/⚠️/❌), process (async reporting, priority order), backlog (oldest
  raw entries, P0 detection, aging). tool_profile: reviewer (monitor-only).

#### Supporting changes

- **tool-profiles.yaml** — added mnemos-processor: reviewer; fixed
  mnemos-curator: implementer (was worker-implementer).
- **gcw-team-directory** — added GCW: Mnemos Processor entry + routing.
- **a2a/agents/gcw-mnemos-*.json** — accepts_routes_from populated,
  routing_keywords improved, descriptions synced.
- **plugin.json** — added context-compression to skills array.

### Fixed (Agent Architect review)

- **CRITICAL**: skills were edited only in ~/.copilot/skills/ (installed
  copy), not in plugins/gcw-mnemos/skills/ (repo source). make install-all
  would have overwritten all work. Moved all skill edits to repo source.
- **MAJOR**: mnemos-processor tool_profile: implementer → reviewer
  (monitor-only, no mutation).
- **MAJOR**: mnemos-curator mnemos_search misuse: query='gcw:checkpoint'
  → tags=['gcw:checkpoint'] (query is full-text, not tag filter).
- **MAJOR**: mnemos-curator audit: removed false claim that limit=1
  returns a count.
- **MAJOR**: mnemos-curator: removed reference to nonexistent last_used
  marker.
- **MAJOR**: A2A routing tables missing Session Operator and Mnemos
  Processor entries — added.
- **MAJOR**: mnemos-processor intro contradiction ('triggers embedding
  indexing' vs 'cannot force processing') — fixed.
- **MINOR**: MD013 (description > 120 chars), MD012 (double blank lines)
  — fixed across both new agents.
- **MINOR**: broken cross-reference to nonexistent tag-contract.md —
  removed.

## [0.7.0] - 2026-06-24

### Added — A2A Routing + MCP Enhancement

- **A2A Routing in all 21 senior agents** — each agent file now has
  an A2A Routing section with per-agent routing table, send_a2a
  procedure, error-code handling (R1-R4), and receive-flow.
- **a2a-orchestrator/* in 14 senior tool profiles** — agents can
  call send_a2a, load_context, get_chain_status, and 8 more A2A MCP tools.
- **mnemos/* in 14 senior tool profiles** — agents can call
  mnemos_add, mnemos_search, mnemos_save_context, and 11 more memory MCP tools.
- **mcp-recommendations.json in 17 plugins** — each plugin with A2A
  agents now recommends a2a-orchestrator and mnemos MCP servers.
- **Soft-prompts in installer** — make install-all checks if
  a2a-orchestrator and mnemos are registered and prints recommendation.
- **mcp-enhancement.instructions.md** — new global instruction:
  "use MCP if available, fall back if not". Bilingual (RU+EN).
- **mcp/mcp.json** — added a2a-orchestrator and mnemos server entries.

### Fixed (code review)

- **M1**: Replaced hardcoded absolute paths in mcp/mcp.json with
  placeholders — repo is now portable for external contributors.
- **M2**: Removed distrobox-specific fallback paths from installer
  — now uses XDG_CONFIG_HOME env var with $HOME/.config fallback.
- **M3**: Added a2a-orchestrator/* to reviewer and orchestrator-noedit
  profiles — all 14 senior profiles now have both mnemos/* and a2a-orchestrator/*.
- **L1**: Standardized from_id formatting across all 21 agent files
  to template form "your A2A id (gcw-...)".
- **L2**: Made mcp-enhancement.instructions.md bilingual (RU+EN).
- **Bugfix**: Added missing import os in prompt functions.
- **A2A Routing in all 21 senior agents** — each `*.agent.md` now has a
  `## A2A Routing` section with per-agent routing table, `send_a2a`
  procedure, error-code handling (R1–R4), and "when you RECEIVE an A2A
  message" subsection.
- **`a2a-orchestrator/*` in 12 senior tool profiles** — agents can now
  call `send_a2a`, `load_context`, `get_chain_status`, and 8 more A2A
  MCP tools.
- **`mnemos/*` in 14 senior tool profiles** — agents can now call
  `mnemos_add`, `mnemos_search`, `mnemos_save_context`, and 11 more
  memory MCP tools.
- **`mcp-recommendations.json` in 17 plugins** — each plugin with A2A
  agents now recommends `a2a-orchestrator` and `mnemos` MCP servers
  during `make install-plugin`.
- **`mcp-enhancement.instructions.md`** (new, `applyTo: '**'`) — policy:
  "use MCP if available, fall back if not". Covers mnemos (cross-session
  memory) and a2a-orchestrator (agent-to-agent routing). Absence of MCP
  servers MUST NOT break agent functionality.
- **Soft-prompt in `make install-all`** — after installation, if
  `a2a-orchestrator` or `mnemos` is not registered in VS Code `mcp.json`,
  prints a 💡 recommendation with install steps. Non-blocking.

### Fixed

- **H1: Concierge self-route to non-existent `gcw-chief-of-staff`** —
  concierge routing table had a row routing to itself via a non-existent
  A2A id. Replaced with "Handle internally — you are the meta-router".
- **H2: Session-operator route to non-existent `gcw-chief-of-staff`** —
  changed target to `gcw-concierge` (the actual A2A id for Chief of Staff).
- **M1: `AttributeError` not caught in installer soft-prompts** — both
  `_maybe_prompt_a2a_orchestrator()` and `_maybe_prompt_mnemos()` now
  catch `AttributeError` (for non-dict JSON in mcp.json).
- **M3: Missing `MNEMOS_BASE_URL` in repo `mcp/mcp.json`** — added
  explicit `MNEMOS_BASE_URL: http://127.0.0.1:8787` to a2a-orchestrator
  env block.
- **L1: `from_id` template inconsistency** — 12 agents used `(e.g.
  \`gcw-...\`)` format; standardized all 21 to direct `(\`gcw-...\`)`.
- **L2: Routing table `@GCW:` prefix inconsistency** — 9 agents used
  `@GCW: Senior Name` in routing table "Route to" column; standardized
  all 21 to plain `Senior Name`.

### Changed

- **`mcp/mcp.json`** — added `a2a-orchestrator` and `mnemos` server
  entries. Updated `a2a-orchestrator` env with `A2A_SCHEMA_DIR`,
  `A2A_CARDS_DIR`, `MNEMOS_BASE_URL`.
- **`tool-profiles.yaml`** — `a2a-orchestrator/*` added to 12 profiles,
  `mnemos/*` added to 14 profiles. `reviewer` and `orchestrator-noedit`
  intentionally lack `a2a-orchestrator/*` (read-only profiles, no
  routing needed).

### Fixed

- **`model_tier:` → `model: <primary>` scalar (not array)** (CRITICAL FIX).
  VS Code parser rejects `model:` as a YAML flow sequence with
  `"custom agent markdown frontmatter is malformed: model: Expected string,
  received array"` for all 39 agents on every reload. Root cause: the
  installer expanded `model_tier: strong-coding` into
  `model: ['Claude Sonnet 4.6 (copilot)', 'GPT-5 (copilot)', ...]` — but
  VS Code expects `model:` to be a **scalar string**, not an array.
  The fix:
  - `scripts/manage_customizations.py::_resolve_model_tier_in_text` now
    injects the tier's **primary** model as a scalar string:
    `model: glm-5.2 (ollama)`. The chat picker auto-selects the right
    model per agent — no manual selection needed.
  - The fallback chain (cloud peers + Ollama stops) stays in `models.yaml`
    for GCW tooling (`model_manager.py`, doctor, audits) — VS Code only
    needs the primary.
  - Explicit `model:` in source remains an escape hatch (preserved
    verbatim, useful for users who want to pin a specific model name).
  - Unknown tiers (no primary in catalog) are stripped — no `model:`
    field is injected, no `model_tier:` leaks into installed frontmatter.

### Added

- **`git-workflow.instructions.md` — comprehensive rewrite** (767 lines, +631).
  Expanded from basic trunk-based flow to a complete Git development policy:
  SemVer 2.0.0 versioning, release branches with step-by-step checklist,
  hotfix flow with P0–P3 severity levels, annotated + signed tagging policy,
  branch protection rules, CI/CD integration, changelog management (Keep a
  Changelog), multi-release backporting. Includes 3 Mermaid gitGraph diagrams
  (full branching, release, hotfix). Both project and global copies kept
  identical.
- **`context-hygiene.instructions.md`** — new always-loaded instruction
  (`applyTo: '**'`) applying RLM (Recursive Language Model) patterns to GCW
  agents: context rot prevention, goal drift prevention, context pollution
  prevention, isolated failure, credit assignment. See
  [ADR 0008](docs/en/adr/0008-rlm-patterns-in-gcw.md).
- **ADR 0008** — RLM patterns in GCW. Documents the mapping between RLM
  concepts (Alex Zhang, MIT, 2025) and GCW equivalents. Explains why the RLM
  library cannot be integrated (VS Code controls inference loop) but the
  behavioural patterns can be applied through instructions.
- **`make agent-test`** — new target that runs full mechanical verification:
  14 instructions installed + `applyTo: '**'`, 20 key agents installed with
  canonical tool names, 12 key skills with name matching directory, verify +
  health-check pass. 54 checks total. See
  [Agent Test Protocol](docs/en/agent-test-protocol.md) for behavioural tests.

### Fixed

- **Tech Lead handling of subagent "no response was returned" errors** —
  when a subagent crashes (timeout, quota, internal error), Tech Lead used
  to interpret it as "nothing done" and attempt the work itself (violating
  scope discipline). Now:
  - `context-hygiene.instructions.md` rule 4 expanded with explicit
    handling: do NOT do the work yourself, re-delegate with tighter scope
    or escalate.
  - `tech-lead.agent.md` hard rules add: "When a subagent returns 'no
    response was returned'... do NOT do the work yourself... re-delegate
    with tighter scope or escalate."
  - `docs/en/agent-test-protocol.md` adds Test 7: Subagent failure handling.
- **`orchestrator-verify` tool profile** — new profile in `tool-profiles.yaml`
  for Tech Lead. Adds `execute` so Tech Lead can run `make verify`, `make test`,
  `git status`, linters directly — without a subagent round-trip for every
  quality check. Still omits `edit` and `browser` (hard guardrails against
  writing code / driving UI). Supersedes `orchestrator-noedit` (kept for
  backward compatibility).
- **`make health-check`** — new target that checks installed agents in
  `~/.copilot/agents/` for canonical VS Code tool names. Detects deprecated
  names (`file`, `todo`, `fetch`, `terminal`) that VS Code silently ignores,
  and subtool-qualified forms (`read/getNotebookSummary`) that may not be
  recognised by all VS Code versions. Run after every `make install-all`.
- **`gcw-senior-behavior.instructions.md`** — new always-loaded instruction
  (`applyTo: '**'`) with critical behavioural rules from `gcw-senior-charter`
  and `gcw-scope-discipline` skills. Fixes the root cause of agents ignoring
  instructions: skills load on-demand by the model, instructions load always.
  See [ADR 0007](docs/en/adr/0007-context-loading-architecture.md).
- **ADR 0007** — context loading architecture: instructions always, skills
  on-demand. Documents why critical behavioural rules belong in instructions,
  not skills.

### Fixed

- **4 agents with deprecated tool names** — `code-reviewer`, `executor`,
  `researcher`, `troubleshooter` had explicit `tools:` arrays in source with
  old invalid names (`file`, `todo`, `fetch`, `terminal`). VS Code silently
  ignored them. Removed explicit `tools:` so `tool_profile:` resolves to
  canonical names.
- **`executor` missing `agent` tool** — `tool_profile: implementer` did not
  include `agent`, so executor could not call `executor-analyst` subagent.
  Added `agent` to `implementer` profile in `tool-profiles.yaml`.
- **`verify` now accepts `tool_profile:`** — previously only checked literal
  `tools:` field. Now treats `tool_profile:` as equivalent (resolves at install
  time). Also checks block-format `agents:` (not just inline `agents: [...]`).

## [0.6.0] — 2026-06-15

### Added in 0.6.0

- **A2A (Agent-to-Agent) routing protocol** — fourth dispatch mode
  joining `invoke`, `handoff`, `advise`. Lets a senior automatically
  route to a peer senior via a 200-token A2A message (instead of the
  full chat history or a manual `handoffs:` click). Saves ~30-45×
  tokens on routing hops and removes user clicks from multi-step chains.
  - Contract: [`docs/a2a/protocol-spec.md`](docs/a2a/protocol-spec.md)
  - Architecture: [`docs/a2a/architecture.md`](docs/a2a/architecture.md)
    (4-layer Mermaid diagrams, end-to-end scenarios)
  - RFC: [`docs/rfcs/0001-a2a-routing.md`](docs/rfcs/0001-a2a-routing.md)
    (full design, alternatives, drawbacks, adoption plan)
  - Tasks: [`docs/a2a/TASKS.md`](docs/a2a/TASKS.md) (with owner assignments)
- **JSON Schemas**:
  - [`docs/a2a/schemas/agent-card.schema.json`](docs/a2a/schemas/agent-card.schema.json)
    — Agent Card (capabilities, routing, tags)
  - [`docs/a2a/schemas/a2a-message.schema.json`](docs/a2a/schemas/a2a-message.schema.json)
    — A2A wire format (intent, payload, routing_meta, chain)
- **Bootstrap generator** —
  [`scripts/generate_a2a_cards.py`](scripts/generate_a2a_cards.py).
  Walks `plugins/*/agents/*.agent.md`, derives Agent Cards, preserves
  manual edits (routing_keywords, tags, capabilities). Idempotent.
  - Tolerant YAML loader — handles unquoted `prompt:` values with
    colons (common in handoffs: blocks)
  - `--strict` mode flags empty routing_keywords
  - `--regen` mode overwrites manual edits (use with care)
- **21 generated Agent Cards** in
  [`a2a/agents/`](a2a/agents/) (one per user-invocable senior).
  Auto-derived from frontmatter, hand-editable for routing keywords.
- **Mnemos requirements** —
  [`docs/a2a/mnemos-requirements.md`](docs/a2a/mnemos-requirements.md)
  documents the 5-endpoint contract that Mnemos must implement
  for full A2A persistence. MCP falls back to file-based storage
  when Mnemos is unavailable.
- **Integration guide** —
  [`docs/a2a/integration-guide.md`](docs/a2a/integration-guide.md)
  walks through adding a new senior end-to-end (3 steps).
- **Tests** — [`tests/test_a2a_cards.py`](tests/test_a2a_cards.py)
  with 6 tests:
  1. Every user-invocable senior has an Agent Card
  2. Every card validates against the JSON Schema
  3. Card identifiers (id, name, plugin+path) are unique
  4. Every `accepts_routes_from` target resolves to a real card
  5. Every `agent_file` path actually exists
  6. At least one senior has routing_keywords (discoverability)
- **Routing protocol update** —
  [`docs/en/routing-protocol.md`](docs/en/routing-protocol.md) and
  [`docs/ru/routing-protocol.md`](docs/ru/routing-protocol.md)
  document the 4th dispatch mode (a2a) and contrast it with the
  existing 3 modes (cost, when-to-use, fallback).

### Deferred to later releases

- **MCP server `gcw-orchestrator`** — code, owned by
  `GCW: SRE/DevOps` (see `TASKS.md` Phase 2)
- **Universal A2A repo** (separate git, owned by project owner) —
  schema versions + cross-project reuse
- **Mnemos implementation** — owned by Mnemos team
- **3-senior PoC** — owned by `GCW: Tech Lead`
- **All 21 senior integration** — owned by `GCW: Agent Architect`
- **Other runtimes** (CLI, web, external agents) — owned by
  `GCW: SRE/DevOps`

## [0.5.0] — 2026-06-15

### Added in 0.5.0

- **`handoffs:` on every user-invocable senior agent** — VS Code's native
  hand-off protocol. Each senior declares a list of peer seniors the user
  can hand control to via a chat button. **21 senior agents** updated
  with focused, domain-specific handoff labels and prompts (Tech Lead →
  every engineering peer; each senior → the peers it can naturally
  hand off to; etc.).
- **`handoffs:` validator** — `tests/test_handoffs.py` enforces (1) every
  senior has a non-empty `handoffs:` block, (2) every entry has
  `label:` / `agent:` / `prompt:`, and (3) every `agent:` target resolves
  to a real senior's `name:` field.
- **Fallback chain v2** in `models.yaml` — `Auto (copilot)` promoted to
  position 2 (was 3) so quota exhaustion on the primary does NOT cascade
  through every cloud peer before Copilot's smart-router gets a chance.
  Each high-stakes tier now ends with `minimax-m3 (ollama)` as a strong
  ollama stop before the tier-specific specialist ollama. The `cheap`
  tier intentionally omits `minimax-m3` (bulk workers stay small and
  fast). Documented in `docs/en/model-tiers.md` and
  `docs/ru/model-tiers.md` plus `.github/instructions/model-tiers.instructions.md`.
- **Minimum fallback depth enforced** — every tier MUST have at least
  4 entries (1 primary + 3 fallbacks). Three fallbacks is the redundancy
  floor that absorbs quota exhaustion on the primary AND on one cloud
  peer AND a temporary unavailability of `Auto (copilot)`.
- **New tool profiles** in `tool-profiles.yaml`:
  - `model-curator` — Model Manager's bespoke profile (file, search,
    todo, fetch, terminal, edit, agent). Model Manager can now mutate
    `models.yaml` / `tool-profiles.yaml` and validate via `make verify`.
  - `security-auditor` — Senior Security Engineer's profile (file,
    search, todo, fetch, edit, agent — **no terminal**, principle of
    least privilege). Security can now write advisories and
    `SECURITY.md` updates without silently running shell commands.
  - `implementer` and `analyst` now include `browser` so Senior DBA
    can reach cloud-DB admin consoles and Senior QA can drive E2E.
  - `writer` now includes `terminal` so Tech Writer / Docs Writer can
    validate code blocks and run doc-generation CLIs.
- **Senior Security Engineer `tool_profile`: `reviewer` → `security-auditor`**.
  Required for the new advisory-writing capability.
- **Model Manager `tool_profile`: `reviewer` → `model-curator`**. Required
  for catalog-mutation capability.
- **Step 5 in `gcw-scope-discipline` skill** — the **best-judgement
  delegation policy** (subagent ↔ handoff ↔ self). Replaces the
  pre-0.5.0 implicit "subagent first" assumption. No fixed priority:
  the senior picks the option that fits the context.
- **Third dispatch mode in `routing-protocol.md` (en + ru)** — `handoff`
  joins `invoke` and `advise`. Documents the best-judgement policy
  in human-readable form.
- **`.github/instructions/git-workflow.instructions.md`** — new project-wide
  instruction defining the Git workflow: feature branches, conventional
  commits, pull requests, reviewer policy, subagent-commit discipline,
  and a renaming-based opt-out (`*.instructions.md.disabled`).
- **`CONTRIBUTING.md` rewritten** to match the new git workflow.
- **`tests/test_handoffs.py`** — new test file with 3 tests covering
  the handoffs contract.

### Changed in 0.5.0

- **Delegation priority is no longer "subagent first"** — the senior
  picks between subagent (machine work, user not in loop), handoff
  (peer-led, user in loop), and self (last resort, only when both
  unavailable AND work is unambiguously in-scope). See skill
  `gcw-scope-discipline` Step 5 for the full policy.

## [0.15.0] - 2026-08-05

### Added

- **`tool-profiles.yaml` v3 — canonical VS Code tool names** (CRITICAL FIX).
  All tool names rewritten to match the real VS Code Chat tool vocabulary
  (verified against the official cheat sheet, 2026-06). Previous v2 names
  were silently ignored by VS Code, leaving agents without `execute`,
  `read`, `web`, and `todos` capabilities even though the YAML declared
  them. Migration map:

  | v2 (broken) | v3 (canonical) | VS Code toolset |
  |---|---|---|
  | `file` | `read` | `#read` (readFile, problems, notebook, terminal) |
  | `terminal` | `execute` | `#execute` (runInTerminal, getTerminalOutput, tasks, testFailure) |
  | `fetch` | `web` | `#web` (web/fetch, githubRepo, githubTextSearch) |
  | `todo` | `todos` | `#todos` (todo list widget) |
  | `search` | `search` | `#search` (unchanged) |
  | `edit` | `edit` | `#edit` (unchanged) |
  | `browser` | `browser` | `#browser` (unchanged) |
  | `agent` | `agent` | `#agent` (unchanged) |
  | — | `vscode` | `#vscode` (NEW — added to `orchestrator` profile) |

  After this fix, `make install-all` produces `tools:` arrays that VS Code
  actually recognises. Agents now get the terminal, file-read, web-fetch,
  and todo capabilities their profiles intended.

- **Domain-extension toolsets added** — `python`, `jupyter`, `database`,
  `containers`. These are extension-provided tools. Distributed to
  domain-owning seniors only (DBA, Data Analyst, SRE, Senior QA) — no
  other senior gains them. New dedicated profiles: `dba`, `devops`,
  `data-analyst`, `qa`, `implementer-backend`. The generic `implementer`
  and `analyst` profiles remain for backwards compatibility.

  Tool names: VS Code expects the **bare `toolReferenceName`** declared by
  each extension in its package.json under
  `contributes.languageModelTools[].toolReferenceName` — NOT the
  `<extension-id>/*` wildcard form (which is MCP-only) and NOT the
  `<extension-id>/<tool-name>` qualified form (silently ignored).

  Verified names:

  - Python (`ms-python.python`): `configurePythonEnvironment`,
    `getPythonEnvironmentInfo`, `getPythonExecutableCommand`,
    `installPythonPackage`
  - Jupyter (`ms-toolsai.jupyter`): `configureNotebook`,
    `installNotebookPackages`, `listNotebookPackages`
  - Containers (`ms-azuretools.vscode-containers`): `containerToolsConfig`
  - Database (`ms-ossdata.vscode-database-client`): `dbclient-executeQuery`,
    `dbclient-getDatabases`, `dbclient-getTables`

  Agent frontmatter was also updated so the installer actually applies
  the domain profile: Senior DBA → `tool_profile: dba`, SRE/DevOps →
  `devops`, Data Analyst → `data-analyst`, Senior QA → `qa`, Senior System
  Engineer → `implementer-backend`.

  Distribution:

  | Profile | Domain toolsets | Used by |
  |---|---|---|
  | `dba` | database + jupyter | Senior DBA |
  | `devops` | containers | SRE/DevOps |
  | `data-analyst` | database + python + jupyter | Data Analyst |
  | `qa` | python + jupyter | Senior QA Engineer |
  | `implementer` | (no domain toolsets) | Senior Frontend Developer, generic |
  | `implementer-backend` | (no domain toolsets) | Senior System Engineer |

- **ADR 0006: VS Code Chat tool naming** — new architecture decision record
  at `docs/en/adr/0006-vscode-chat-tool-naming.md`. Documents the two
  distinct naming conventions (built-in toolsets vs extension-provided
  tools vs MCP tools), the forbidden forms, the 2026-06-19 incident that
  produced them (three broken naming conventions in one day), and the
  verification protocol (Configure Tools picker is ground truth). Referenced
  from `docs/en/tool-profiles.md`, `docs/ru/tool-profiles.md`,
  `docs/en/toolsets.md`, `docs/en/custom_agents.md`, and
  `.github/instructions/tool-profiles.instructions.md`.

- **`tool-profiles.instructions.md`** — global instruction updated with
  the canonical VS Code Chat tool naming reference. All agents now see
  the two-convention rule and the forbidden forms in their context.

- **`response-style.instructions.md`** — new global instruction
  (`applyTo: '**'`) governing the shape and quality of every agent's prose
  and every documentation artefact: clean language (no unnecessary
  anglicisms), short blocks, tables/diagrams where they help, right-sized
  explanation (no water, no truncation), logical structure, audience-aware
  docs, split-by-logic. Includes the эталон example and a native-equivalent
  term table. Composes with `communication-language.instructions.md`
  (which governs *language choice*; this governs *shape and quality*).
- **Tech Lead delegation-first principle** — `tech-lead.agent.md` now
  mandates delegating *execution* (not just consultation) to the senior
  whose domain best fits the work, deciding routine engineering matters
  on the profile senior's recommendation, and escalating to the owner
  ONLY for product/legal decisions, owner-only infrastructure (repos,
  PAT scopes, cloud accounts), breaking changes to a public API, or
  cross-cutting decisions no senior owns.
- **`orchestrator-noedit` tool profile** — new profile in
  `tool-profiles.yaml` for Tech Lead. Same read/reach as `orchestrator`
  (read, search, todos, web, agent) but deliberately OMITS `execute`,
  `edit`, and `browser`, so Tech Lead physically cannot run shell commands,
  apply edits, or drive a browser. When the queue requires any of those,
  Tech Lead MUST delegate to a senior whose profile includes the tool.
  Makes "do-it-yourself bias" physically impossible rather than just
  instructionally discouraged.

### Changed

- **`communication-language.instructions.md`** — added a cross-reference
  to `response-style.instructions.md` clarifying the split: language
  choice vs. shape/quality.
- **Tech Lead `tool_profile: orchestrator` → `orchestrator-noedit`** —
  Tech Lead no longer has `terminal`, `edit`, or `browser`. Pure
  orchestrator: reads the codebase, maintains the todo queue, delegates
  via `runSubagent`. `role_defaults.tech-lead` updated to match.
- **Tech Lead behavior contract strengthened** — `tech-lead.agent.md`
  added a mandatory Pre-Action Delegation Check (5-point checklist run
  before every response), a peer-consult loop for low-confidence routine
  decisions, a "What is pure orchestration" allow-list, explicit
  "never start work to save time before delegating" / "never use a busy
  senior as an excuse to do their work" rules, and a "When NOT to
  invoke" section. Goal: stop escalating routine engineering decisions
  to the user and stop doing senior-domain work itself.
- **`handoffs:` removed globally from all user-invocable senior agents** —
  no GCW agent declares a `handoffs:` block anymore, so VS Code no longer
  renders handoff pin buttons for any of them. Agents route via
  `runSubagent` (invoke) and A2A, not via manual handoff buttons.
  `tests/test_handoffs.py` updated: `handoffs:` is now optional; the
  presence test is a no-op, correctness tests still validate any
  `handoffs:` block that does exist.
- **`tech-lead.agent.md`** — added `response-style.instructions.md` to
  the operating contract; expanded Hard rules with delegation-first,
  decide-routine-matters, and escalation-only-for rules.
- **`tech-writer.agent.md`** — added a Documentation quality bar section
  and `response-style.instructions.md` + `diagram-authoring` to the
  operating contract; expanded Hard rules with split-by-logic, no
  water/no truncation, and diagrams-as-style rules.
- **`docs-writer.agent.md`** — added a Documentation quality bar section
  and `response-style.instructions.md` + `diagram-authoring` to the
  operating contract; expanded Rules with split-by-logic, no water/no
  truncation, and diagrams-as-style rules.
- **`researcher.agent.md`** — added `response-style.instructions.md`
  to the operating contract (synthesis is for a human reader, not a
  data dump).
- **`product-analyst.agent.md`** — added an Operating contract section
  referencing `response-style.instructions.md` and `feedback-report`.
- **`data-analyst.agent.md`** — added an Operating contract section
  referencing `response-style.instructions.md` and `feedback-report`.
- **`docs-style-guide` skill** — added Language cleanliness, Visual aids,
  Audience awareness, and No water/no truncation sections; cross-linked
  to `response-style.instructions.md`.
- **`markdown-authoring` skill** — cross-linked to
  `response-style.instructions.md` (prose quality vs. Markdown mechanics).
- **`research-synthesis` skill** — added a Style section referencing
  `response-style.instructions.md`.

### Fixed

- **Worker agents leaking into VS Code chat picker** — two compounding bugs:
  (1) `copy_agent` was eagerly resolving `model_tier:` → `model:` and
  `tool_profile:` → `tools:` for *all* agents on install, which turned
  `user-invocable: false` workers into VS Code-valid configs and surfaced them
  in the picker. Fixed by skipping resolution for `user-invocable: false`
  agents — they remain installed with declarative tier/profile fields, which
  VS Code treats as invalid and silently hides, while `runSubagent` still
  resolves by `name:` and delegation keeps working.
  (2) Several agent files had multi-line `description:` values without YAML
  continuation markers (`>` or `|`). VS Code's frontmatter parser stops on
  the line break and silently drops subsequent fields, including
  `user-invocable: false` — so 5 worker agents kept showing up regardless of
  fix (1). Joined all multi-line descriptions into single lines (26 files).
- **`verify_repo()` now catches the multi-line `description:` regression** so
  this class of bug cannot return.
- **`tool-profiles.yaml`** — removed duplicate `role_defaults` block that
  caused non-deterministic YAML parsing when both PyYAML and the hand-rolled
  parser were in use. The canonical mapping is now unique.
- **`manage_customizations.py` — agent update sync** — `update_installed` now
  compares installed agent files against resolved frontmatter (`model_tier` →
  `model:` and `tool_profile` → `tools:` substitution) instead of raw source
  text. Previously, every agent with a tier/profile declaration was treated as
  stale on every `make update` run. Added missing `_file_hash_text` helper.
- **`verify_repo()`** — added duplicate top-level YAML key detection for
  `models.yaml` and `tool-profiles.yaml`.
- **`scripts/lint-markdown.py`** — MD032 no longer false-positives on bullet
  continuation lines; MD049/MD050 no longer false-positive on underscores
  inside inline code spans.
- **Security — path traversal in `_resolve_skill_source` / `_resolve_agent_source`**
  Manifest-controlled skill/agent names were joined directly onto filesystem
  paths without validating parent segments (`..`) or path separators. A
  malicious `plugin.json` could point outside the plugin tree. Fixed by
  rejecting names containing `/`, `\`, `..`, or `.`, and enforcing
  `resolve()` + `relative_to()` containment under the expected `skills/`
  or `agents/` directory.
- **`_resolve_agent_text()` — frontmatter-scoped worker guard** — the
  `user-invocable: false` check previously scanned the entire file, so a
  body line containing that literal could accidentally suppress resolution
  for a senior agent. Extracted `_is_worker_agent()` which scopes the check
  strictly to the YAML frontmatter block.
- **Regression tests** — added `tests/test_worker_hiding_and_traversal.py`
  covering worker frontmatter scoping, path traversal rejection, multiline
  description validation, duplicate YAML key detection, and update
  idempotency for resolved agents (8 tests, all passing).

## [0.4.0] — 2026-05-21

### Added in 0.4.0

- **Session plugin** — new `gcw-session` bundle for session lifecycle

  continuity.

  - Skills: `session-bootstrap`,`checkpoint-format`,

    `session-mnemos-integration`,`handoff-format`.

  - Agent: `session-operator`.
  - Prompts: `/gcw-session-start`,`/gcw-checkpoint`,`/gcw-handoff`.
- **Global slash-prompts** for primary workflows:
  - `/gcw-execute`,`/gcw-research`,`/gcw-review`,`/gcw-troubleshoot`,

    `/gcw-docs`.

- **Docs sync runtime instruction** —

  `.github/instructions/docs-sync-runtime.instructions.md` adds a post-slice
  docs completion gate.

- **Project profile template** — `templates/PROJECT_PROFILE.template.md` for

  optional stack/source-of-truth metadata.

- **Docs skills** in `gcw-docs`:`project-profile`,`shadow-sync`.

### Changed in 0.4.0

- `install_plugin`now installs plugin`prompts/` into target prompt

  directory (`~/.copilot/prompts/` for global installs).

- `uninstall_plugin` removes plugin-owned prompts.
- `list-installed` now includes installed prompt files.
- `gcw-docs`manifest now bundles`project-profile`and`shadow-sync`

  skills.

- `executor`and`code-reviewer` workflows now include post-slice shadow

  docs-sync hooks.

- All plugin manifests bumped to `0.4.0`.

## [0.3.0] — 2026-05-21

### Breaking changes in 0.3.0

- **Rules layer renamed to Instructions** — `.github/rules/` removed entirely.
  - New canonical path: `.github/instructions/`with VS Code`applyTo`

    frontmatter.

  - `global-agent-behavior.instructions.md` replaces

    `global-agent-behavior.md`.

  - Installer CLI: `install-rules`→`install-instructions` (Makefile, bash

    completion, tests updated).

  - `manage*customizations.py`constants and helpers renamed (`RULES*SRC` →

    `INSTRUCTIONS*SRC`,`copy*rule`→`copy_instruction`, etc.).

### Added in 0.3.0

- **Toolsets** — `.github/gcw.toolsets.jsonc` ships six VS Code Chat toolsets

  aligned with each `gcw-*`plugin (`gcw-executor-tools`,`gcw-research-tools`,
  `gcw-code-review-tools`,`gcw-mnemos-tools`,`gcw-docs-tools`,
  `gcw-troubleshoot-tools`).

  - Documentation: `docs/en/toolsets.md`and`docs/ru/toolsets.md` with

    legacy-alias mapping table.

- **Plugin install registry** — `install_plugin` now records every installed

  plugin under `~/.copilot/installed-plugins/_local//` (copies
  `plugin.json`).

  - `uninstall_plugin` cleans the registry entry.
  - `list-installed` prints the plugin registry section.
- **Canonical picker order** — `GCW*PLUGIN*ORDER` defines consistent UX

  ordering: executor → research → code-review → troubleshoot → docs → mnemos.

### Changed in 0.3.0

- `list`command now groups output by plugin, showing`displayName` + emoji,

  description, and nested skills/agents.

- `list-installed` groups skills/agents back to their owning plugin

  (external items marked `(external)`).

- `interactive` rewritten as plugin-first picker: choose whole plugins by

  number/CSV/`all`, then install via`install_plugin`.

- All plugin manifests bumped to `0.3.0`.

## [0.2.0] — 2026-05-15

### Changed in 0.2.0

- Installer paths aligned with VS Code Copilot conventions.
- Deprecated settings update flags removed from user-facing flows.
- Makefile updated for `DRY_RUN` support.
- Installer rule copy is now safe when source and destination are identical

  (prevents workspace-mode `SameFileError`).

### Added in 0.2.0

- Unit tests for installer copy/remove and repository verification.
- CI test execution step.
- Contribution and security policy stubs.
- **GCW plugin family** (5 plugins, 27 agents, 27 skills):
  - `executor` — disciplined task executor + read-only analyst worker.
  - `researcher` — research orchestrator + 4 specialist workers (web-scout,

    fact-checker, summarizer, analyzer).

  - `code-reviewer` — 5-reviewer pipeline (security/architecture/quality/

    performance/test) with critic loop and optional refactor pipeline; modes
    `quick`/`standard`/`deep`.

  - `mnemos-integration` — memory continuity skills + curator agent. Ships as

    a **stub** in degraded file mode against `.copilot/memory/MEMORY.md`;
    switches to Mnemos MCP automatically when the server is installed.

- `troubleshooter` — deep hypothesis-driven diagnosis with cheap verifier, workers, explicit evidence arbitration, and dual report outputs (user brief and handoff report).

- Plugin manifest schema extended with optional `recommends` field for soft inter-plugin dependencies.

- `stack-profile` skill ships sub-profiles for go / python / typescript /

  rust / java / c#.

- Smoke tests for the new plugins under `tests/test*gcw*plugins.py`.

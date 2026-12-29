# ADR 0046: Automatic public-mirror sync — a release is not closed until the mirror carries it

**Date:** 2026-12-29
**Status:** Accepted (Architectural Committee 2026-12-29 — the chair's verdict:
*hybrid automation adopted as the blocking leg of release closure*; the
security P0 objections were closed during the critique phase, no P0
objection remained at the vote). Implementation proceeds in the same
wave as this ADR: the mirror runner, the pipeline manifests and the new
canon record CR-090 land together.
**Decided by:** Architectural Committee, 2026-12-29 — Tech Lead (chair),
SRE/DevOps, Git Workflow Specialist, Senior System Engineer, Product
Architect, Senior Security Engineer. The requirement is the owner's
directive of 2026-12-29: as soon as a release lands in the private
repository, the public mirror must pick it up automatically.
**Relationship to ADR 0037:** this ADR **complements** ADR 0037, it does
not override it. 0037 defines the mirror mechanism and the push
discipline; this ADR defines who triggers that mechanism, when, and what
"the release is closed" now means. It supersedes one manual step only:
step 4 of *Publishing a release* in `docs/en/public-mirror.md` (create
the public GitHub release and attach assets) becomes an automatic leg.
Number reserved against fresh `origin/main` plus in-flight branches
(CR-026); 0045 is the last taken.

## Context

The plugin hub (marketplace entries with `source: vesmaro/GCW`) and the
public installer channel read releases — tags, objects, assets — from
the public mirror; the working repository is private. The mirror
mechanism itself (ADR 0037) is sound: four export gates, snapshot
commits, fast-forward-only push. Everything around it is manual: an
engineer runs `make public-publish`, then creates the public release
object by hand and attaches the assets (step 4 of the guide).

The defect: releases v0.57.0 and v0.58.0 were published in the private
repository while the mirror still carried v0.56.1 — two releases never
reached users of the public channel. A manual sync is a standing
residual: every release reopens it, no probe surfaces the lag, and
nothing at release-close time depends on delivery having happened.

The forces are canon: CI runs only on our own cluster (CR-033); full
suites run only on cluster compute (CR-036); releases are the Git
Workflow Specialist's monopoly — merge + tag + published object
(CR-009, CR-020); public tags never move (CR-078); API calls go over
REST with a bearer token (CR-007).

## Decision

**Hybrid automation with a blocking close: three entrances, one cluster
runner, one extended release definition.** Ten rules fix it.

1. **The trigger is a published private release object, not a tag.** The
   automation acts when the private repository reports a release in
   state `published` (never draft or prerelease), whose author is on the
   release-engineer allowlist, whose tag is annotated, and whose commit
   is on `main`. A bare tag push never publishes anything.
2. **Three entrances, one lock.** Primary today: a CronJob poller on the
   cluster (15–30 minute tick, `Forbid`) compares published private
   releases against the public remote — the public remote is the only
   state, no cursor. A blocking `mirror-sync` step in
   `.ci/release-pipeline.yml` is registered by the same manifest change
   and activates at the Ф3 trigger flip. Manual: `make mirror-release
   TAG=vX.Y.Z`. All three create the same Job, named `gcw-mirror-<tag>`
   — the deterministic name is the lock: `AlreadyExists` plus `Forbid`
   gives one runner per version, whoever knocked.
3. **One Job, two phases, split credentials.** The Job runs on our own
   k3s cluster (CR-033), namespace `gcw-ci-test`, privileged as the
   export gates already require. Phase one (initContainer): fetch,
   render the snapshot, run gates (a)–(d) — no write credential.
   Phase two (publish container): push and REST — no read credential.
   Secrets mount per container as files, never environment; the
   `emptyDir` between the phases carries artifacts and no secrets.

   ```mermaid
   flowchart LR
     REL["private published<br/>release object"] -->|"REST poll + author allowlist"| POLL["CronJob poller"]
     POLL & FR["Ф3 mirror-sync step"] & MK["make mirror-release"] -->|"gcw-mirror-TAG<br/>AlreadyExists lock"| JOB["Job: two phases"]
     JOB -->|"push ff + tag<br/>draft → assets → pre-flip VERDICTs<br/>flip (last write)"| OK["close-proof tail green<br/>→ release closed"]
     JOB -->|"red"| VIS["job non-zero +<br/>mirror-sync-status<br/>→ drift board (planned)"]
   ```

4. **Gate (c) is paid in full, inside the job — and gates the cut.**
   The self-sufficiency gate runs the complete test suite against the
   public snapshot (CR-036); the private-suite verdict is not reused —
   different tree, and the snapshot is what a public user receives. No
   shortcut flag is allowed in the release path: it would remove the
   only mirror-specific gate. The full run also PRECEDES the release
   cut as a cluster plan job (`scripts/ci/run_mirror_cluster.sh --plan`
   → job `gcw-mirror-plan-<sha>`, publishes nothing; RED = the tag and
   release object are not cut). Ref-reading acceptance checks execute
   in the clean one-branch clone shape, never a working tree with
   extra refs (the reservation gap closed by 22561dd, board verdict 40a819cc).
5. **Push discipline is inherited from ADR 0037, not re-invented.**
   Fast-forward only; public tags never move (CR-078). A diverged remote
   is a refusal. The `--rerender` leak-response path stays an operator
   procedure behind explicit confirmation — automation never rerenders,
   never forces.
6. **Flip is the last write act; the close proof follows it.** Push
   branch and tag, create the public release object as a draft, build
   and attach the assets from the snapshot commit, verify the pre-flip
   truth — `VERDICT[mirror-tag]` plus `VERDICT[public-object]` in
   draft-shape mode (`--pre-flip`) — then flip to `published`: the
   single point of no return, the leg's last write. The same job ends
   with the close-proof tail: `VERDICT[public-object]` on the published
   object, then `VERDICT[hub-notify]` and `VERDICT[hub-train]` (rule 9)
   — the published verdict cannot exist before the flip and is never
   faked. A run resumed past a published object writes nothing and
   re-reads the tail, so delivery converges idempotently; unchanged
   trees no-op, matching tags skip, foreign objects refuse.
7. **Release closure includes delivery — CR-090.** A new canon-registry
   record (CR-090) will state: a product that declared a public mirror
   or hub channel has not closed a release until the mirror branch
   reaches the snapshot of the release commit, the public tag equals
   `vX.Y.Z`, the public release object is published with assets built
   from that snapshot, and the two named verdicts — `[mirror-tag]` and
   `[public-object]` — are green. CR-020 keeps its signed text and
   gains only a "See also: CR-090" line (the record is the architect's
   under CR-045; this ADR records the decision, not the registry edit).
8. **Failure is visible, never silent.** The Job exits non-zero (failed
   jobs are kept for inspection) and writes the `mirror-sync-status`
   ConfigMap — attempted tag, result, error tail; the drift-board
   reader is a registered follow-up card (planned consumer). The
   release stays open as "released, not delivered"; silent skip is
   forbidden. The kill-switch: a pause flag the poller reads before
   every job creation on every tick; on/off is a manual owner or Tech-Lead act.
9. **The hub last mile: named leg verdicts, observation boundary.**
   "The release reached the user" = mirror synced and verified AND the
   hub shows the version (owner scope refinement of 2026-12-29; the
   committee's initial design kept the hub as pure observation — see
   Alternatives considered). In the close-proof tail, `VERDICT[hub-notify]`
   fires a `repository_dispatch` (`gcw-release-delivered`) on the hub
   repository `vesmaro/agent-plugins`, whose hub-side workflow listens
   there and re-resolves; our contour dispatches only, never edits that
   workflow, and carries the token in the `Authorization` header only
   (CR-007). `VERDICT[hub-train]` proves the shared `marketplace.json`
   record for `gcw` carries the release tag; the record is published by
   the release pipeline's channel-packs step (step 10), so a lagging
   entry is a named red verdict pointing at that step, never a silent
   gap. Red hub verdicts keep delivery open; skipping the hub is a
   printed protocol bypass (CR-019). Beyond these two proofs the hub's
   own re-indexing stays SLA observation, calibrated against the first
   end-to-end automated release — never a blocker on our release.
10. **The root distribution fix ships in this slice (P0).** A
    machine-path needle reached the published tree through the gate's
    own allowlist. Three closes, none of them optional before the first
    automated snapshot: `installer/upstream_watch.py` gets a
    machine-neutral default; the literal entry is deleted; and the
    allowlist copy inside the export is scanned by the readiness gate
    without inheriting the skip path that hides the allowlist itself.
    The push path authenticates via `GIT_ASKPASS` — the token never
    appears in the command line or the remote URL, with the credential
    helper emptied and terminal prompting off.

## Consequences

- **The release definition expands.** The Git Workflow Specialist
  closes a release only after probes 1–2 (the two mirror verdicts) are
  green; cluster compute for gate (c) is planned into the release train
  up front (CR-036).
- **Every release pays a full suite against the snapshot.** Tens of
  minutes of cluster-only compute — the honest price of a blocking
  delivery check; the private verdict no longer buys anything for the
  mirror. Dry-era honesty: the plan job pulls apt/PyPI over live
  transport today; wheels (contract §6) before the automatic cut path.
- **The public tag history becomes an integrity contract.** A skipped
  version (the v0.57.0 case) is a documented gap — a line in the
  release notes plus a board card — never a silent hole and never a
  retro-fit after a newer tag, which would regress the mirror tip.
- **The cluster now holds the mirror token: a new secret surface.**
  One fine-grained token for push and REST, scoped to the public
  repository's contents and releases only, ≤90 days, file mounts only;
  the private-side read token stays separate and narrower.
- **The last mile adds a third secret surface:** the hub dispatch
  token — single-repository scope (`vesmaro/agent-plugins`), mounted
  only in the publish container, with the same file-mount and rotation
  rules as the mirror write token.
- **`docs/en/public-mirror.md` step 4 becomes an automatic leg.** The
  rewrite belongs to the implementation slice, not to this ADR; the
  manual operator path (cluster builds, engineer pushes from the release
  box) survives as the emergency runbook — automation can fail.

## Alternatives considered

- **Inline release-job step as the only trigger.** Rejected: the Ф3
  pipeline runs with its trigger off today and releases are cut by
  hand, so there is nothing to hang the step on until the flip; and a
  job that dies between the tag and the sync produces exactly the
  silent lag being fixed.
- **Poller only, without blocking release closure.** Rejected: it
  decouples cause from effect — "closed" would still be compatible
  with "never delivered"; the residual would be institutionalized, not
  removed.
- **Leaving the hub notify as pure observation (the committee's
  initial design).** Rejected by the owner's scope refinement of
  2026-12-29: a silently stale hub is the same distribution defect seen
  from the other side — `hub-notify` and `hub-train` became named leg
  verdicts; only the hub's final re-indexing stays SLA observation.
- **Closure defined on the private object, an external reconcile
  service catching up.** Rejected (Product Architect): the
  institutionalization of the defect — "done" would again mean "maybe
  delivered later, by someone else".
- **GitHub Actions or a hosted webhook.** Rejected: CI runs only on our
  own cluster (CR-033); a webhook adds an external service to delivery.
- **Re-wording CR-020 instead of a new CR-090 record.** Rejected: it
  breaks the provenance of a signed rule and imposes a mirror duty on
  every product, including products without a mirror.
- **A preview period or a draft tag in the public branch.** Rejected:
  a designed window of two truths about one version number, duplicating
  the private draft machinery.
- **Reusing the private full-suite verdict in place of gate (c).**
  Rejected: that verdict is taken on the private tree; the snapshot is
  a different tree, and the fast flag would drop the only
  mirror-specific gate.
- **Pushing from the operator's release box as the standing path.**
  Rejected: that is the single point of failure this defect proved.
  The split pattern remains an emergency runbook only.
- **Separate build and publish pods instead of two phases in one Job.**
  Rejected: not required by the threat model once per-container secret
  mounts hold; one Job keeps the artifact handoff in an `emptyDir`.
- **Retro-syncing v0.57.0 after v0.58.0 has landed.** Rejected: it is
  physically a regression of the public tip — the v0.57.0 tree is
  older, and a fast-forward-only history cannot go backwards.

## References

- Owner directive, 2026-12-29 (verbatim in the committee protocol).
- Architectural Committee protocol and architecture contract, 2026-12-29:
  team-local records — cited by date and card, not by path.
- Vesma: committee decision `90d6dc40`; ratified contract `4476d45e`
  (both unchanged by the amendments). Carried on `feat/release-auto-sync`:
  hub last mile `d3736636`, close-proof order `2f085c3e`, pre-cut gate `54bf0083`.
- Related ADRs: 0037 (the mirror mechanism — complemented, not
  superseded, except its manual step 4), 0026 (release trains — the
  plan the gate (c) compute is reserved in), 0033 (hub — the last mile
  rule 9 closes).
- Related canon: CR-007, CR-009, CR-020 (See-also only), CR-026, CR-033,
  CR-036, CR-045, CR-076, CR-077, CR-078; CR-090 — this wave's record.
- Repo artifacts: `scripts/public_mirror.py` (gates, push);
  `scripts/release/mirror_release.py` (the orchestrator — this wave);
  `scripts/release/post_tag_verdicts.py` (the probe —
  `VERDICT[mirror-tag]` / `VERDICT[public-object]`, with the
  `--pre-flip` draft-shape mode);
  `.ci/release-pipeline.yml` (the `mirror-sync` step);
  `.ci/mirror-pipeline.yml` and the CronJob manifest (registered with
  trigger off — dry-registration, live after one green cluster run and
  the chair's E2E verdict); `installer/upstream_watch.py` (rule 10);
  `docs/en/public-mirror.md` §Publishing a release.
- Board: task card `7a277c01` (release-auto-mirror-sync); lesson card
  `78e9479f` — process lesson: a sync deferred as manual residual
  becomes a distribution defect (the v0.57.0 gap).

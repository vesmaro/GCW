---
name: git-workflow-detailed
description: (GCW Ops) Full branching model, SemVer versioning, PR workflow, release process (13 steps), release-train lock (pre-flight, claim, freeze, close), hotfix flow (10 steps), tagging policy, branch protection, CI/CD integration, changelog management, multi-release backporting. Load when you need the detailed procedure.
---

# Git workflow — detailed procedures

This skill holds the full branching, versioning, release, hotfix, tagging,
branch-protection, CI/CD, changelog, and backporting procedures. It is the
reference companion to `.github/instructions/git-workflow.instructions.md`,
which holds the core rule (no commits to `main` without a reviewed PR), the
commit message format, and the subagent invocation discipline.

---

## Branching model — trunk-based with short-lived feature branches

| Branch | Lifetime | Purpose | Merged into |
| --- | --- | --- | --- |
| `main` | permanent | Protected baseline. Always green. | — |
| `feat/...` | hours–days | New feature / slice. | `main` via PR (squash) |
| `fix/...` | hours | Bug fix. | `main` via PR (squash) |
| `docs/...` | hours | Documentation-only change. | `main` via PR (squash) |
| `refactor/...` | days | Refactor with no behavior change. | `main` via PR (squash) |
| `chore/...` | hours | Tooling / scripts / housekeeping. | `main` via PR (squash) |
| `release/...` | days | Release stabilisation. | `main` via PR (merge commit) |
| `hotfix/...` | minutes | Production emergency. | `main` via fast-forward |
| `experiment/...` | days | Spike / throwaway. **Never merged.** | — |

Naming convention: `<type>/<ticket-id-or-slug>` (kebab-case slug).
Examples: `feat/0.5-handoff-fallback`, `fix/verify-yaml-extra-spaces`,
`docs/clarify-tier-fallback`, `refactor/extract-orchestrator-core`,
`release/v1.4.0`, `hotfix/v1.4.3`.

The set of valid `type` values follows the **Conventional Commits** spec
(see the core instruction for the type table).

### Full branching diagram

```mermaid
gitGraph
   commit id: "baseline"
   commit id: "feat-A" tag: "v1.3.0"
   branch feat/new-api
   checkout feat/new-api
   commit id: "wip"
   commit id: "done"
   checkout main
   merge feat/new-api type: SQUASH
   branch release/v1.4.0
   checkout release/v1.4.0
   commit id: "stabilize"
   commit id: "fix-1"
   checkout main
   merge release/v1.4.0 type: NORMAL
   commit id: "tag" tag: "v1.4.0"
   branch hotfix/v1.4.1
   checkout hotfix/v1.4.1
   commit id: "critical-fix"
   checkout main
   merge hotfix/v1.4.1 type: FAST_FORWARD
   commit id: "tag" tag: "v1.4.1"
   branch feat/next-release
   checkout feat/next-release
   commit id: "wip-2"
   checkout main
   merge feat/next-release type: SQUASH
```

---

## Versioning Policy (SemVer)

This project follows [Semantic Versioning 2.0.0](https://semver.org/).

### Format

```text
MAJOR.MINOR.PATCH[-prerelease][+build]
```

Example: `1.4.2`, `1.4.2-rc.1`, `1.4.2+build.42`.

### When to bump

| Change type | Version bump | Example |
| --- | --- | --- |
| Breaking change (incompatible API change) | MAJOR | `1.4.2` → `2.0.0` |
| New feature (backward-compatible) | MINOR | `1.4.2` → `1.5.0` |
| Bug fix (backward-compatible) | PATCH | `1.4.2` → `1.4.3` |
| Internal / refactor / docs (no API change) | no bump | — |

### Pre-release suffixes

| Suffix | When to use | Stability |
| --- | --- | --- |
| `-alpha.N` | Early internal testing, API may change drastically | Low — expect breakage |
| `-beta.N` | Feature-complete, testing with external users | Medium — minor changes possible |
| `-rc.N` | Release candidate, no new features, only bug fixes | High — release unless critical bug found |

Pre-release versions have lower precedence than the release version:
`1.4.0-rc.1` < `1.4.0`.

### Build metadata

`+build.N` — optional, appended after pre-release. Does NOT affect precedence.
Use for CI build identification: `1.4.2+build.142`.

### 0.x.x rules (initial development phase)

- `0.x.x` = anything may change at any time, no SemVer guarantees.
- `0.MINOR.PATCH` — a MINOR bump MAY include breaking changes during 0.x.
  This is the only phase where breaking changes do not require a MAJOR bump.
- `1.0.0` = first stable public release. SemVer fully applies from here.
- During 0.x, communicate breaking changes in CHANGELOG and commit messages
  with `BREAKING CHANGE:` footer.

### Version source of truth

The canonical version is recorded in `CHANGELOG.md`:

- `## [Unreleased]` — accumulates changes for the next release.
- `## [X.Y.Z] - YYYY-MM-DD` — released version section.

The latest released version = the topmost dated section in `CHANGELOG.md`.

---

## Pull Request workflow

### Before opening a PR

**1. Sync with `main`**: `git fetch origin && git rebase origin/main`. If rebase
conflicts, resolve and continue. Avoid `git pull --no-rebase` (merge commits
pollute the branch log).

**2. Local checks MUST pass**:

```bash
make lint         # syntax check
make lint-docs    # markdown lint
make verify       # repo integrity (manifests, frontmatter, schema)
make test         # pytest
```

**3. Lint and validation findings must be FIXED, not suppressed** (see
`lint-and-validate.instructions.md`).

**4. Update CHANGELOG.md** under `## [Unreleased]` with a bullet for your change.

**5. Update docs** that reference the change (post-slice docs sync — see
`docs-sync-runtime.instructions.md`).

### Opening a PR

- Push your branch: `git push -u origin feat/...`.
- Open a PR via `gh pr create` or the GitHub UI. The PR title MUST be a
  conventional commit message (e.g. `feat(0.5): add handoffs: to all seniors`).
- The PR body MUST include:
  - **What** changed (1-3 bullets).
  - **Why** (1-2 bullets; the user problem).
  - **How to verify** (commands the reviewer can run).
  - **Risks** (anything the reviewer should double-check).
  - **Linked issue** (e.g. `Closes #123`).
- **At least one approving review** is required before merge. The reviewer
  is a `GCW: Senior System Engineer` or any user-invocable senior whose domain
  covers the change. For agent-system changes, the reviewer MUST be
  `GCW: Agent Architect`.

### Merging

- **Squash-merge by default** for `feat/*`, `fix/*`, `docs/*`, `refactor/*`,
  `chore/*` — keeps `main` history linear.
- **Merge commit** allowed for `release/*` (preserves release history).
- **Fast-forward only** for `hotfix/*`.
- **Never force-push** to `main`, `release/*`, or any shared branch.
- After merge, **delete the feature branch** on origin (GitHub does this
  automatically when "Delete branch" is checked on squash-merge).

### Merged-file control (merge-tree gate)

Run before EVERY merge or rebase of a branch whose diff touches
bullet-accumulation files — `CHANGELOG.md` first of all, any
`[Unreleased]`-style accumulation section. A conflict-free merge is not a
correct merge: two branches appending at the same anchor produce zero
conflicts and a silently wrong merged file (duplicated `## [X.Y.Z]`
headers, foreign bullets interleaved into a closed release section, lost
entries, broken preamble).

**1. Produce the merged result without touching the working tree:**

```bash
git merge-tree --write-tree --messages HEAD origin/feature-branch
```

Outputs a tree OID plus the conflict list. Exit 0 = merges cleanly;
exit 1 = conflicts (resolve them first). A clean exit is the START of the
check, not the end.

**2. Read the merged file FROM the tree OID and inspect it** (example for
`CHANGELOG.md`):

```bash
git show <tree-oid>:CHANGELOG.md | head -80
```

**3. PASS-FAIL checklist (all five, else the merge does not proceed):**

| # | Check | FAIL when |
| --- | --- | --- |
| 1 | No duplicated section headers | `## [Unreleased]` or `## [X.Y.Z]` appears twice in the merged file |
| 2 | No lost entries | every bullet present on either side is present in the merged file (count bullets per section, both sides vs merged) |
| 3 | Preamble intact | the header above `## [Unreleased]` (project title, baseline marker, notices) is byte-identical to `main`'s |
| 4 | New entries land in `[Unreleased]` | a side's new bullets ended up inside the topmost dated `## [X.Y.Z]` section (closed release) instead of `[Unreleased]` |
| 5 | No interleaved foreign bullets | one side's bullets are not spliced into the middle of the other side's contiguous run in the same section |

**4. On FAIL:** fix the placement in the feature branch (edit, commit,
re-run the gate) — never "fix it later on main" and never force the merge
through.

Rebases take the same gate: run `git merge-tree --write-tree origin/main
<rebased-branch>` after the rebase and before the push/merge.

Field evidence (an internal project, 2026-08-31): a "clean" rebase landed release
bullets into a closed `## [0.7.0]` section with `mergeable=true` shown the
whole time; only the merged-file read caught it.

---

## Release train lock (pre-flight, claim, freeze, close)

Releases may be assembled **from any session**; two sessions can start a
cut at the same time. The train lock (ADR 0026) serialises them with a
git ref on origin — no external locks. Four phases, in order:

**1. Pre-flight (mandatory).** Run `make release-preflight` (=
`scripts/release_preflight.py`). It fetches origin and classifies
`release/*` refs: a train branch **without** its version tag = OPEN
train → **exit 2 = STOP**: "train vX.Y.Z is already running (another
session owns it) — cut the NEXT version", and report the block to the
wave owner. Version already taken by branch/tag → exit 3. Exit 0 prints
the latest tag and the proposed next version (SemVer from commit
history since the tag: breaking → major, or minor during 0.x; feat →
minor; otherwise patch). Detection invariant: a closed release always
ends with merge + tag + **deletion of the remote train branch**, so
"`release/*` on origin" ⇔ train open. Branch WITH its tag = stale
closed release → reported, escalated to the owner, never auto-cleaned.

**2. Claim (atomic).** Create the branch and push it to origin
**immediately**, before any release content work. First pusher wins and
becomes the release-owner. A plain push is not enough — pushing an
identical ref exits 0 ("Everything up-to-date") and hides the race, so
always verify the SHA:

```bash
git switch -c release/vX.Y.Z origin/main
git push -u origin release/vX.Y.Z
git ls-remote --heads origin refs/heads/release/vX.Y.Z
# remote SHA must equal local HEAD — otherwise you lost the race
```

Push rejected, or remote SHA differs → lost race: stop and cut the
**next** version.

**3. Fill (freeze in force).** Only the release-owner writes to the
train branch (blocker cherry-picks per the stabilization rules). New
merges into `main` ride the NEXT train. The freeze is a **process
rule** — an advisory ref cannot technically stop another clone; this is
an accepted boundary (ADR 0026), violations surface in review.

**4. Close.** Continue with steps 4–13 below; the final branch deletion
(step 12) is the "train closed" signal that keeps the pre-flight rule
simple.

---

## Release Process — step-by-step checklist

A numbered checklist that an agent or human can follow end-to-end.

**The 13-step process is the ONLY path to a version bump.** There are no
per-commit version bumps. Commits add bullets to `## [Unreleased]` in
`CHANGELOG.md`; releases promote `[Unreleased]` to a dated release section
with a SemVer bump. See `git-workflow.instructions.md` § "Versioning
cadence" for the release criteria and the Specialist's role as sole
release owner.

**Step 0 — Specialist decides release scope.** The Git Workflow
Specialist reviews `[Unreleased]` in `CHANGELOG.md` against the release
criteria (see "Release cadence and trigger criteria" below). If criteria
are met, proceed to step 1. If not, wait — half-finished releases are
unacceptable. Only `@GCW: Git Workflow Specialist` (or the owner
directly) decides when to cut a release. Then run the **release-train
pre-flight** (`make release-preflight`) — exit 2 (open train) or exit 3
(version taken) aborts the cut here, before any branch is created (see
"Release train lock" above).

**1. Ensure all planned features are merged to `main`** — no open PRs blocking
the release.

**2. Run full local checks** — all must be green, fix any failures before
proceeding:

```bash
make lint && make lint-docs && make verify && make test
```

**3. Cut release branch — this IS the claim (atomic, ADR 0026)**:

```bash
git checkout main
git pull origin main
git checkout -b release/vX.Y.Z
git push -u origin release/vX.Y.Z
git ls-remote --heads origin refs/heads/release/vX.Y.Z
# remote SHA must equal local HEAD — otherwise you lost the race
```

Push immediately; the first session whose push lands owns the train.
On rejection or SHA mismatch: stop and cut the next version (see
"Release train lock" above).

**4. Update version in `CHANGELOG.md`** — move `[Unreleased]` entries to a new
section `## [X.Y.Z] - YYYY-MM-DD`. Create a fresh empty `## [Unreleased]`
above it.

**5. Commit the version bump**:

```bash
git add CHANGELOG.md
git commit -m "chore(release): vX.Y.Z"
```

**6. Push the release branch**:

```bash
git push -u origin release/vX.Y.Z
```

**7. Open PR** `release/vX.Y.Z` → `main` with title `chore(release): vX.Y.Z`.
PR body: list the changes included in this release (from CHANGELOG).

**8. After approval and merge** (merge commit, not squash): proceed to tagging.

**9. Create annotated tag** on the merge commit:

```bash
git checkout main
git pull origin main
git tag -a vX.Y.Z -m "Release vX.Y.Z"
```

For official releases, use a signed tag: `git tag -s vX.Y.Z -m "Release vX.Y.Z"`
(requires configured GPG/SSH signing key).

**10. Push the tag**:

```bash
git push origin vX.Y.Z
```

**11. Publish the GitHub Release object** (mandatory — not optional;
capability-conditional per `gcw-agent-behavior.instructions.md` §2a
"enhancement ≠ dependency"). A pushed tag is NOT a release. The GitHub
Release object is what users see on the Releases page; without it the
release does not exist from the user's perspective. This step was skipped
on v0.14.0 (the tag was pushed, the Release was not) — do not skip it on
ANY path. The step has two paths: the environment's cluster release
conveyor (accelerator) and the certified manual publish with plain git+gh
(baseline). **The baseline is the contract; the conveyor is the
optimization** — the release must be producible on either path, and an
accelerator failure falls back to the baseline with the fallback disclosed
in the report.

**Probe first — one cheap check, result remembered for the run.** The
conveyor is available when ALL of these hold: the conveyor's trigger
script (`release-trigger.sh`) is present and resolvable, the cluster
context is reachable, and the project is registered in the environment's
conveyor values. If ANY check fails, you are on the baseline path —
proceed to Path B without further probing.

**Path A — cluster release conveyor (accelerator, preferred when the
probe passes).** The conveyor spawns a per-project runner Job on demand
(scale-from-zero, self-destructs by TTL ~1h — the log-reading window;
nothing idles in the cluster between releases) from a unified runner
image carrying the full release toolchain (go/python/node/rust +
goreleaser/cosign/syft/gh/gpg/kaniko). The trigger script is
self-sufficient: it renders the Job for the named project, pulling the
chart remotely when no local checkout exists. Its native cycle:

1. In the project: bump `VERSION` → release commit per the repo's own
   convention (`release(vX.Y.Z): ...`, pre-push policies respected) →
   annotated tag `vX.Y.Z` → push. The release version IS the tag — the
   Job checks out the tag. (Steps 4–10 of this checklist produce exactly
   this state; the conveyor's cycle starts where they end.)
2. Run the trigger: `release-trigger.sh <project> vX.Y.Z` from the
   conveyor checkout. Version is optional (defaults from the values).
   Flags: `LOGS=0` — do not stream logs; `DRY=1` — render the Job
   manifest without applying. The project must be registered in the
   environment's values `projects[]`; project names are lowercase.
3. Observe: the trigger streams the Job logs and prints the verdict. The
   Job itself is queryable with `kubectl` in the conveyor's namespace
   (exact context/namespace from the environment's runtime config).
4. Result: a GitHub Release with artefacts and professional EN notes
   (always: `RELEASE_NOTES` → the matching `CHANGELOG` section → autogen
   from commits), plus SHA256 checksums, SBOM, cosign signature (`.sig`)
   and GPG signature (`.asc`).

Conveyor semantics (binding when you take Path A):

- **Re-run of the same version = idempotent attach.** The release is not
  recreated; artefacts and signatures are appended byte-for-byte, and an
  empty body of an existing release is healed with notes on re-run.
- **Verify-gates are MANDATORY** — the `verify`/`lint`/`test`/`security`
  make-targets run inside `$PROJECT_DIR` before publishing; a red gate
  fails the release (fail-loud). Opt-out is documented-only
  (`PIPELINE_VERIFY_GATES: ""` — loud WARN in the logs); silencing gates
  without a documented reason is forbidden.
- **Project types:** go/python/node/rust auto-detected by markers;
  collections/libs without a package → `PIPELINE_LANG: source`
  (git-archive release); containers → `PIPELINE_DOCKER_BACKEND: kaniko` + `DOCKER_IMAGE`.
- **`helm upgrade` of the conveyor chart is config-sync only** (secrets,
  project list) — never a release launch.
- **No cluster available?** The conveyor has its own offline mode:
  `./scripts/run-release-local.sh` from the project root (credentials
  from env / `PIPELINE_ENV_FILE` / the environment's credential files).
  This is the conveyor's local variant — not a substitute for Path B.

Conveyor troubleshooting (read before escalating):

| Symptom | What to do |
| --- | --- |
| Job Failed | `kubectl logs` the Job — the last 5-10 lines name the cause |
| `no language markers` | set `PIPELINE_LANG` (`source` for collections/libs) |
| Red verify-gate | The gate is the value: fix the project; opt-out only documented |
| 403 on artefact upload | Release token (classic PAT) lacks repo scope — fix it in the conveyor values |
| OOMKilled (exit 137) | Raise the Job memory limit in the conveyor values |
| Mandatory tool not found | Tool missing from the runner image — extend `Dockerfile.pipeline` |
| Release published without notes | Impossible on the current conveyor (since v0.3.10); legacy empty bodies are healed by a trigger re-run |

> **Environment specifics stay environment-local.** Cluster context name,
> values-file path (secret — never quote its contents, never commit it),
> the registered-project list, and the conveyor checkout location live in
> the environment's runtime config (e.g. the harness's global AGENTS.md or
> env profile). Read them there; never hardcode them here (§2a(e)).

**Path B — certified manual publish with plain git+gh (baseline; works
everywhere).** Extract the `## [X.Y.Z]` section from `CHANGELOG.md` as the
release notes, NOT the whole file (`--notes-file CHANGELOG.md` dumps every
version). Save the section to a temp file, then create the release with
`--verify-tag` so the command fails loudly if the tag from step 10 was not
pushed:

```bash

# Extract only this release's section (replace X.Y.Z with the real version).
awk '/^## \[X\.Y\.Z\]/{sec=1} /^## \[/{if(sec&&!/X\.Y\.Z/)sec=0} sec' \
  CHANGELOG.md > /tmp/release-notes-vX.Y.Z.md
gh release create vX.Y.Z \
  --title "vX.Y.Z" \
  --verify-tag \
  --notes-file /tmp/release-notes-vX.Y.Z.md

```

`--verify-tag` requires the tag to already exist on the remote (step 10).
Attach build artifacts with `gh release upload vX.Y.Z <file>` if applicable.
The GitHub UI is a fallback only — the Release object MUST be created; if
you use the UI, you still owe the verification sub-step below.

**Verify the Release object exists** (mandatory sub-step on BOTH paths —
this is the check that catches a skipped publish):

```bash

gh release view vX.Y.Z

```

The command must print the release (title, notes, tag, assets). If it errors
"release not found", the release was NOT created — repeat step 11 before
continuing (Path A: re-run the trigger — idempotent attach; Path B: re-run
`gh release create`). Do NOT proceed to step 12 on a missing release.

> **Release completion gate.** The release is NOT complete until ALL THREE
> are true:
>
> - **(a)** the tag is pushed to origin
>   (`git ls-remote --tags origin | grep vX.Y.Z` returns the tag);
> - **(b)** the GitHub Release object is created
>   (`gh release view vX.Y.Z` succeeds, exit 0);
> - **(c)** `gh release view vX.Y.Z` shows the correct title and notes.
>
> If any of the three is missing, the release is incomplete — go back and
> fix the missing piece. The v0.14.0 incident was condition (b) failing
> silently because the tag push (a) was mistaken for a complete release.

**12. Delete the release branch** on origin:

```bash
git push origin --delete release/vX.Y.Z
```

**13. Announce the release** — update README, notify stakeholders, post in
the project channel.

### Release cadence and trigger criteria

The Git Workflow Specialist evaluates ALL criteria together. No single
criterion forces a release. Half-finished releases are unacceptable.

| # | Criterion | Type | Deciding? |
|---|---|---|---|
| 1 | Logical group complete (feature + bugfixes fully done) | Readiness | YES |
| 2 | Cap reached (≥10 patch-level changes in [Unreleased]) | Signal | NO — attracts attention, does not force |
| 3 | Owner requests release | Request | YES |
| 4 | Breaking change ready for release | Readiness | YES |
| 5 | 14-day floor (no [Unreleased] untouched >14 days without deferral note) | Signal | NO |
| 6 | CI green at cut time | Gate | YES (non-negotiable, but not a trigger) |

**Deciding** (1, 3, 4) — without them, no release. **Signals** (2, 5) —
attract Specialist's attention, but do not force. **Gate** (6) — mandatory,
but not a trigger.

If 10 patches accumulated but a feature is not finished → Specialist
waits. If 3 patches but feature is done and owner asks → Specialist
releases.

### SemVer bump at release

| Change type | Bump (pre-1.0) | Bump (post-1.0) |
|---|---|---|
| `feat:` (new feature) | MINOR | MINOR |
| `fix:` / `refactor:` / `docs:` / `test:` / `chore:` | PATCH | PATCH |
| `feat!:` (breaking) | MINOR + `BREAKING CHANGE:` footer | MAJOR |

### [Unreleased] is the accumulation buffer

The `## [Unreleased]` section in `CHANGELOG.md` is the logical staging
area. Merged PRs add bullets there. The Specialist's job is to decide
when to promote `[Unreleased]` to a dated release section with a version
bump. The 13-step release process above is the ONLY path to a version
bump. There are no per-commit version bumps.

### Git Workflow Specialist is sole release owner

Only `@GCW: Git Workflow Specialist` (or the owner directly) decides when
to cut a release and applies the version bump. Other agents delegate git
workflow / release / hotfix / tagging tasks to the Specialist per
`scope-discipline.instructions.md` hard routing rule.

### Transition to 1.0

`1.0.0` is a public API stability commitment, not a version counter
threshold. The owner evaluates before declaring 1.0:

- Public API documented and frozen — no pending breaking changes
- At least one external adopter has run a release cycle without issues
- Test coverage at agreed threshold (QA Engineer signs off)
- CHANGELOG cleaned; migration guide `0.x → 1.0` written (Tech Writer)
- Owner explicitly declares "1.0 ready" — never automatic

Post-1.0, breaking changes → MAJOR bump (not minor). The `0.x` "breaking
= minor + `BREAKING CHANGE:` footer" rule retires at 1.0.

---

## Release Branches — detailed flow

### When to cut

Cut a release branch when a release is **feature-complete** on `main`. No new
features will be added to this release.

### Release branch naming

`release/vX.Y.Z` (e.g. `release/v1.4.0`).

### Release flow

**1.** Cut from `main` at the point of feature freeze.

**2. Stabilization period**: only bug fixes, docs, test improvements allowed.
**No new features** on release branches.

**3.** If a bug is fixed on `main` first, cherry-pick it to the release branch:

```bash
git checkout release/vX.Y.Z
git cherry-pick [commit-sha]
```

**4.** Merge direction: `release/vX.Y.Z` → `main` (merge commit, preserves history).

**5.** After merge: tag the release (see Release Process), delete the release branch.

### Release diagram

```mermaid
gitGraph
   commit id: "feat-freeze"
   branch release/v1.4.0
   checkout release/v1.4.0
   commit id: "stabilize"
   commit id: "fix-1"
   commit id: "fix-2"
   checkout main
   merge release/v1.4.0 type: NORMAL
   commit id: "tag" tag: "v1.4.0"
```

---

## Hotfix Flow — detailed

### When

A production-critical bug that **cannot wait** for the next regular release.

### Severity levels

| Level | Name | Description | Action |
| --- | --- | --- | --- |
| P0 | Critical | Production down, data loss | Hotfix immediately, no feature work until shipped |
| P1 | High | Major functionality broken | Hotfix within hours |
| P2 | Medium | Workaround exists | Can wait for next patch release |
| P3 | Low | Minor issue | Regular fix branch, next release |

P0 and P1 trigger the hotfix flow. P2 and P3 use the normal `fix/*` branch flow.

### Branch from

The release tag (`vX.Y.Z`) or the active release branch.

### Hotfix branch naming

`hotfix/vX.Y.Z` where Z is the **patch increment**.
Example: `hotfix/v1.4.3` for a fix on top of `v1.4.2`.

### Hotfix flow

**1. Branch from the tag**:

```bash
git checkout -b hotfix/vX.Y.Z vX.Y.Z
```

**2. Fix the bug** and add a test that reproduces it.

**3. Run local checks**:

```bash
make lint && make lint-docs && make verify && make test
```

**4. Open PR** `hotfix/vX.Y.Z` → `main` (or → active `release/*` if one exists).

**5. Fast-forward merge only** (no squash — preserve the hotfix commit identity).

**6. Tag the patch release**:

```bash
git tag -a vX.Y.Z -m "Hotfix vX.Y.Z — [short description]"
```

**7. Push the tag**:

```bash
git push origin vX.Y.Z
```

**8.** **If a `release/*` branch exists**: cherry-pick the hotfix to it too:

```bash
git checkout release/vX.Y.Z
git cherry-pick [hotfix-commit-sha]
```

**9. Create GitHub Release** for the patch version — same
capability-conditional publish as release step 11 (probe → conveyor if
detected, else `gh release create` with the hotfix changelog section as
notes).

**10. Delete the hotfix branch** on origin.

### Hotfix diagram

```mermaid
gitGraph
   commit id: "tag" tag: "v1.4.0"
   branch hotfix/v1.4.1
   checkout hotfix/v1.4.1
   commit id: "critical-fix"
   checkout main
   merge hotfix/v1.4.1 type: FAST_FORWARD
   commit id: "tag" tag: "v1.4.1"
```

---

## Tagging Policy

### Annotated tags only

**Never use lightweight tags.** Always use annotated tags:

```bash
git tag -a vX.Y.Z -m "Release vX.Y.Z"    # annotated
 # NOT: git tag vX.Y.Z                     # lightweight — forbidden
```

Annotated tags store metadata (author, date, message) and are GPG/SSH-signable.
Lightweight tags are just pointers — no metadata, no signing.

### Tag format

| Tag format | Meaning | Who creates it |
| --- | --- | --- |
| `vX.Y.Z` | Stable release | Release process (step 9) |
| `vX.Y.Z-rc.N` | Release candidate | Release process (pre-release) |
| `vX.Y.Z-beta.N` | Beta pre-release | Release process (pre-release) |
| `vX.Y.Z-alpha.N` | Alpha pre-release | Release process (pre-release) |

### Tag message

- Release: `Release vX.Y.Z`
- Hotfix: `Hotfix vX.Y.Z — [short description]`
- Pre-release: `Release candidate vX.Y.Z-rc.N`

### Signed tags

For **official releases**, use signed tags (`git tag -s`) with a configured
GPG or SSH signing key. This provides cryptographic provenance.

```bash
git tag -s vX.Y.Z -m "Release vX.Y.Z"
```

Signed tags are recommended but not mandatory for pre-releases.

### Never delete or move published tags

Tags are immutable once pushed. Deleting or force-moving a published tag is a
**destructive action** (see `destructive-actions.instructions.md`) and requires
explicit per-turn confirmation. If a tag is wrong, create a new version tag
instead.

---

## Branch Protection Rules

Configure on GitHub: **Settings → Branches → Branch protection rules**.

| Branch pattern | Protection rules |
| --- | --- |
| `main` | Require PR, require 1+ review, dismiss stale reviews, require status checks (`lint`, `lint-docs`, `verify`, `test`), require linear history, no force-push, no deletion |
| `release/*` | Require PR, require 1+ review, require status checks, no force-push, no deletion |
| `hotfix/*` | Require PR, require 1+ review (fast-forward allowed), require status checks, no force-push |

### Required status checks

From the Makefile targets:

| Check | Make target | What it validates |
| --- | --- | --- |
| `lint` | `make lint` | Python syntax compilation |
| `lint-docs` | `make lint-docs` | Markdown structure and common issues |
| `verify` | `make verify` | Repo integrity: manifests, frontmatter, schema |
| `test` | `make test` | pytest test suite |

### Rules detail

- **Require linear history** on `main` — enforces rebase/squash, no merge
  commits from feature branches (merge commits are allowed only from
  `release/*` branches).
- **Allow force-push**: nowhere on protected branches.
- **Allow deletions**: nowhere on protected branches.
- **Dismiss stale reviews**: when new commits are pushed, previous approvals
  are dismissed — forces re-review.

---

## CI/CD Integration

What runs when:

| Trigger | What CI does | Purpose |
| --- | --- | --- |
| PR opened/updated | `make lint && make lint-docs && make verify && make test` | Gate merge — must be green |
| Push to `main` | Full test suite + build artifacts + deploy staging (if configured) | Keep `main` always green |
| Tag `vX.Y.Z` pushed | Full test + build release artifacts + create GitHub Release + deploy production (if configured) | Release automation |
| Tag `vX.Y.Z-rc.N` pushed | Full test + build RC artifacts | Release candidate validation |

### Build artifacts

- Attach to GitHub Release: binaries, docs, checksums.
- **Release artifacts are immutable** — once published, never overwritten.
  If a release is broken, publish a new patch version, do not re-publish.

### CI failure policy

CI **must fail the PR** if `lint` / `lint-docs` / `verify` / `test` is red.
No merging with red CI. See `lint-and-validate.instructions.md` — findings
must be **fixed**, not suppressed.

---

## Changelog Management

Format: [Keep a Changelog](https://keepachangelog.com/) + Conventional Commits
mapping.

### `CHANGELOG.md` structure

```text
CHANGELOG.md

[Unreleased]

  Added
  • New feature X

  Fixed
  • Bug Y

[1.4.0] - 2026-06-24

  Added
  • Feature A

  Changed
  • Updated dependency B

  Fixed
  • Bug C
```

### Rules

- **Every PR must update `[Unreleased]`** with a bullet describing the change.
- **At release time**: move `[Unreleased]` content to `## [X.Y.Z] - YYYY-MM-DD`,
  create a new empty `## [Unreleased]` above it.
- **Auto-generation** (optional): tools like `conventional-changelog` or
  `semantic-release` can automate changelog entries from commit messages.
  Document as optional — manual entries are the default.

### Conventional Commit → Changelog section mapping

| Commit type | Changelog section |
| --- | --- |
| `feat` | Added |
| `fix` | Fixed |
| `perf` | Changed |
| `refactor` | Changed (if user-visible) |
| `docs` | (not in changelog unless user-facing) |
| `style` | (not in changelog) |
| `test` | (not in changelog) |
| `build` | (not in changelog) |
| `chore` | (not in changelog) |
| `BREAKING CHANGE` | Changed + highlight at top of section |

---

## Multi-release Support / Backporting

### When supporting multiple release lines

Example: `release/v1.3.x` and `release/v1.4.x` maintained simultaneously.

- **Maximum supported release lines**: 2 (current + previous) unless project
  policy explicitly states otherwise.
- Each active release line has its own `release/*` branch and receives patch
  releases only.

### Backporting policy

| Change type | Backport? |
| --- | --- |
| Security fixes | Yes — backport to all active release lines |
| Critical bugs (P0/P1) | Yes — backport to all active release lines |
| Regular bug fixes (P2/P3) | Optional — backport if low-risk |
| New features | No — features go to `main` only, next minor release |
| Refactors | No — too risky for stable branches |

### Backporting flow

**1. Fix on `main` first** — always. The fix lands in `main` via normal PR flow.

**2. Cherry-pick to active release branches**:

```bash
git checkout release/v1.3.x
git cherry-pick [commit-sha]
git push origin release/v1.3.x
```

**3. Label PRs** with `backport/v1.3.x` to track which release branches need
the fix.

**4. Tag patch releases** on each release branch that received the backport.

---

## See also

- `.github/instructions/git-workflow.instructions.md` — core rule, commit
  format, subagent discipline, opt-out.
- `lint-and-validate.instructions.md` — finding → fix, not suppress; CI gates.
- `docs-sync-runtime.instructions.md` — post-slice docs sync.
- `destructive-actions.instructions.md` — what counts as destructive in git.

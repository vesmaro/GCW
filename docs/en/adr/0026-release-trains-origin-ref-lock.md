# ADR 0026: Release trains with origin-ref lock

**Date:** 2026-10-01
**Status:** Accepted
**Decided by:** Owner (directive) + Tech Lead (design) + Agent Architect (canon, helper, procedure)

## Context

Releases are cut by `@GCW: Git Workflow Specialist` (GWS), but the
**caller** may be any session: the owner's chat, a wave orchestrator, a
Tech Lead lane. Two parallel sessions of the same project can therefore
start the release procedure at the same time. On 2026-10-01 this
happened for real: both sessions cut a release branch from `main` and
raced to merge their own change set first — the train went out with
whichever session pushed last, the other session's set silently slipped
out of the release, and neither session knew it had lost the race until
after the tag.

The root cause: "the release procedure has started" was invisible to
other sessions. A local `release/*` branch carries no signal at all —
the other session cannot see it. Nothing in the 13-step release process
(prior art, `git-workflow-detailed`) serialised the cut itself.

The owner's directive (2026-10-01):

- Releases may be assembled **from any session**.
- From the moment one session starts the release procedure, the
  **current train is frozen**: no new content joins it.
- Filling of `release/vX.Y.Z` is controlled by GWS.
- A session that did not make the train forms the **next** one.

## Decision

The train lock is a **git ref on origin**. No external lock, no lock
file, no forge configuration. Lifecycle:

### 1. Pre-flight (mandatory before any release procedure)

Fetch origin and classify every `release/*` ref:

- `release/vX.Y.Z` exists on origin **without** a matching `vX.Y.Z` tag
  → **open train** → STOP: "train vX.Y.Z is already running (another
  session owns it) — build the next version". Mechanised as
  `scripts/release_preflight.py` (exit 2), wired as `make
  release-preflight`.
- The invariant that makes detection this simple: a **closed** release
  always ends with `merge --no-ff` into `main` + tag + **deletion of the
  remote train branch** (already step 12 of the release process).
  Therefore "`release/*` exists on origin" ⇔ train open, and
  `_finished` branches never accumulate.

### 2. Claim is atomic via ref push

Starting the procedure = create `release/vX.Y.Z` locally and push it to
origin **immediately**, before any release content work. First pusher
wins and becomes the release-owner. Because a push that lands on an
identical remote ref reports "Everything up-to-date" and exits 0 (it
does NOT reject), the claim is push **plus SHA verification**:

```bash
git push -u origin release/vX.Y.Z
git ls-remote --heads origin refs/heads/release/vX.Y.Z
# remote SHA must equal local HEAD — otherwise you lost the race
```

A session that loses the race (push rejected, or remote SHA differs from
its local HEAD) stops and cuts the **next** version.

### 3. Freeze (process rule)

After the claim, new merges into `main` ride the **next** train. Only
the release-owner writes to the train branch (blocker cherry-picks per
the existing stabilization rules). This freeze is **enforced by
process, not by technology**: an advisory git ref cannot technically
stop another clone from merging to `main` or pushing to the train
branch. Forge-level branch protection could enforce it technically, but
is out of reach here (see Alternatives) — the gap is an **accepted
boundary**, recorded here.

### 4. Close

Version bump / changelog on the train branch → `merge --no-ff` into
`main` → annotated tag on the merge commit → push `main` + tag → delete
the remote train branch. The deletion IS the "train closed" signal that
keeps rule 1 simple.

A **stale** branch (`release/vX.Y.Z` and tag `vX.Y.Z` both exist —
closed release whose branch never got deleted) is a broken invariant:
the pre-flight reports it and escalates to the owner. There is **no
auto-cleanup** — deleting a remote branch is a destructive op
(`destructive-actions.instructions.md`) and stays a human decision.

## Alternatives considered

| Alternative | Verdict |
|---|---|
| File lock in a shared directory (`flock`, lockfile in the repo) | **Rejected.** Sessions run in different worktrees, containers, sometimes different machines — no shared lock namespace. A lockfile committed to the repo is not atomic either: two sessions both "take" it in their local trees, and the race resumes at push time. |
| Forge branch protection (GitHub ruleset on `release/*`) | **Rejected.** Requires admin rights on the remote, only exists where the forge exists (foreign clones, local-only remotes, moving the repo = re-setup), and cannot express "first writer wins, then exclusive": it blocks every pusher or none. Also useless for the pre-flight detection half of the problem. |
| Lock as a repo file with merge-conflict arbitration | **Rejected.** Resolution happens after both sessions already did the work — that is exactly the "who merged last wins" race this ADR closes, moved one step earlier. |
| External lock service (DB, Redis) | **Rejected.** New infrastructure to run and authenticate against for a problem git already solves with one ref. |
| Timestamp/JSON marker object pushed to origin | **Rejected.** A ref is a first-class, push-atomic, listable pointer that `git ls-remote` reads in one call; a blob marker needs a fetch + parse convention and can silently diverge from the branch it claims to guard. |

## Consequences

- **Positive.** Train ownership is observable by every session with one
  `fetch` + `ls-remote`; the claim is atomic (git receive-pack
  serialises ref creation); the loser has a deterministic next action
  (cut the next version) instead of a merge war; closed trains leave no
  branch litter because closure deletes the ref.
- **Positive.** Zero new infrastructure: the lock lives in the same
  origin the release already pushes to, survives session crashes (a
  crashed owner still owns the train — the next session sees the open
  branch), and is auditable from git history alone.
- **Negative.** The freeze (post-claim exclusivity) is a **process
  rule** without technical enforcement in this environment — a
  misbehaving session can still push to the train branch or merge to
  `main` mid-train. Detection is perfect, prevention is not; violations
  surface in review and are escalations, not silently absorbed.
- **Negative.** A crashed/abandoned train (open branch, owner gone)
  blocks new releases until a human deletes the stale branch —
  deliberately so: no auto-cleanup of someone else's ref.
- **Operational.** `scripts/release_preflight.py` + `make
  release-preflight` are the mechanised pre-flight (exit 0 free / 2 open
  train / 3 version taken); GWS canon embeds pre-flight → claim → fill →
  close. Detection assumes exact-version branches (`release/vX.Y.Z`);
  if long-lived maintenance lines (`release/vX.Y.x` backporting per
  `git-workflow-detailed`) are ever adopted, the open-train rule needs a
  line-branch exception.
- **Operational (amendment 2026-12-30, owner directive).** Two blocking
  gates joined the pre-flight since the original text, ordered cheapest
  refutation first (CR-079): freshness (lint-docs + pi-mirror, exit 4 —
  issue #95 lineage) and the FULL pytest battery (exit 5). The battery's
  single home is the pre-flight leg itself: `scripts/release_preflight.py`
  runs `pytest tests/ -q` sequentially (CR-016 — no xdist, no `-k`
  selection) under a wall-clock cap (`--tests-timeout`, default 1800 s);
  a timeout, an unrunnable runner or "no tests ran" is RED, never a skip.
  Before this amendment the tree was gated pre-cut only by the light
  slice checks — the full suite ran exclusively in the cluster job's
  step 3, i.e. AFTER a draft object already existed. `--skip-tests` is
  the exploratory/status escape only, exactly like the freshness skips —
  a release cut must never pass it. Inside the cluster job the battery
  executes in the job container, so CR-036 (full suites never on the dev
  box by default) is honoured for the job path; the manual
  `make release-preflight` before a cut runs it against this checkout —
  measured 2026-12-30: ~2600 tests, ~8 min, hermetic and offline, under
  the ~10-minute synchronous band of CR-036; the growing edge moves the
  leg to `scripts/ci/run_test_cluster.sh`, not the cap upward.

## References

- `.github/instructions/git-workflow.instructions.md` § "Release trains
  — origin-ref lock" — the canon
- `skills-canonical/git-workflow-detailed.SKILL.md` § "Release train
  lock (pre-flight, claim, freeze, close)" — the procedure
- `plugins/gcw-gitops/agents/git-workflow-specialist.agent.md` — release
  mode steps
- `scripts/release_preflight.py` — pre-flight helper; `make
  release-preflight`
- Owner directive 2026-10-01 — release-train exclusivity (this card)
- Release incidents 2026-10-01 — two parallel sessions raced the same
  cut; loser's change set silently missed the train

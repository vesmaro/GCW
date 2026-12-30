# Public mirror

**English** | [Русский](../ru/public-mirror.md)

GCW is developed in a private repository. The public repository is a mirror:
it receives exactly the files that `public-surface.txt` publishes, byte for
byte, as a chain of snapshot commits that carries no private history. This
page answers four questions in five minutes — what goes out, who decides,
how to switch it off, where to change it — and then the release order, the
leak procedure and the questions that come up every time.

> **The whole mechanism in one sentence.** `public-surface.txt` is the only
> place that decides what is public; everything else — the tool, the gates,
> the branch, the push — only executes what it says.

## How it works

| Piece | Where | Role |
| --- | --- | --- |
| Manifest | `public-surface.txt` (repository root) | The single source of truth: `include` / `exclude` rules. |
| Tool | `scripts/public_mirror.py` | Renders the public tree, runs the gates, writes snapshot commits, pushes. |
| Public branch | `refs/heads/public/main` | An orphan branch: snapshot commits only, each with the previous snapshot as its parent. |
| Public tags | `refs/public-tags/vX.Y.Z` | Annotated tag objects; the name space never meets the private tags. |
| Remote | `public` | The public repository. Added by `enable`, removed by `disable`. |
| Blocklist gate | `scripts/public_readiness_gate.py` | Scans the public tree in strict mode: every hit outside the private reviewed allowlist refuses. |

Three invariants, each one enforced by the tool:

- **Default-deny.** A path is published only when a rule says so. When
  several rules match, the longest path wins — a nested rule overrides the
  rule of its directory.
- **Nothing is transformed.** A published file is byte-identical to the
  private blob; the tool re-hashes every rendered file to prove it. Content
  that must not be public has to live under an excluded path.
- **No private history.** The public branch starts from an empty root. A
  snapshot commit knows only its own tree, the previous snapshot, and the
  private commit it was taken from (named in its message).

```mermaid
flowchart LR
    A[private repository] -->|filter by public-surface.txt| B[public tree]
    B --> C{gates a–d}
    C -->|all green| D[snapshot commit on public/main]
    D -->|fast-forward push| E[public repository]
```

## The manifest

One line per rule, a comment per line, no globs and no other syntax:

```text
include docs/                     # user guides, ADRs, generated docs
exclude drafts/                   # internal research — never published
include .ci/gitleaks.toml         # read by the release secret scan
```

- A rule path is repository-relative, without a leading slash; a trailing
  slash on a directory is allowed.
- A rule matches its own path and everything below it.
- **Every top-level entry of the repository needs a rule with exactly its
  name.** An entry without one refuses the export — a new directory is not
  published by accident, it is classified first (`make public-check`).
- A rule for a path that does not exist is allowed: it is a reservation
  ("if this ever appears, it stays private").

**Who decides.** The owner decides what stays private; the public-surface
inventory proposes the changes; the decision is a manifest line with its
reason. The current classification is *provisional* — "everything tracked,
except the internal paths below" — and is refined by that inventory.

| Not published | Why |
| --- | --- |
| `drafts/` | Internal research and working papers. |
| `.ci/`, except `public-readiness-allowlist.txt`, `gitleaks.toml` and `release-pipeline.yml` | Internal cluster pipeline, scan configuration, the private blocklist of names the readiness gate looks for. The exceptions are read by `make verify`, by the release scan, and published as the pipeline's own contract. |
| `.archcom_research.txt` | Internal working draft of the architecture committee. |
| `docs/references/`, except `baseline-corpus-2026-11-16.json` | Research dumps with screenshots; the baseline is read by the installer engine. |

## Commands

| Command | Does | Leaves the machine? | Writes to the repository? |
| --- | --- | --- | --- |
| `make public-check` | Every top-level entry is classified. Also the last step of `make verify`. | no | nothing |
| `make public-plan` | What would be published, the diff against the public branch, every gate. Exit 0 = publishable, 2 = refused. | no | nothing |
| `make public-sync` | Gates, then a snapshot commit on `public/main`. | no | one commit and the branch |
| `make public-publish` | `sync` plus the push: the branch (fast-forward only) and every public tag the remote lacks. | **yes** | as `sync` |
| `python3 scripts/public_mirror.py push` | publish an ALREADY-built snapshot: the branch (fast-forward only) and every local public tag the remote lacks — the second phase of the cluster job (gates ran in the build phase). | **yes** | nothing |
| `make public-disable` | Removes the remote and the local branch. | no | configuration and the branch |
| `python3 scripts/public_mirror.py enable --remote <url>` | Adds the remote `public` and verifies read access with `git ls-remote`. | reads only | configuration |

Make variables: `REF=<commit-ish>` (default `HEAD`), `TAG=vX.Y.Z`, `FAST=1`
(`public-plan` only: skip the self-sufficiency gate). All of it is one tool,
`scripts/public_mirror.py`, with the subcommands `plan`, `sync`, `push`,
`enable`, `disable` and `check`.

Nothing is written before every gate has passed: `plan` builds its tree, its
commit and its test sandbox in a temporary directory, and `sync` moves the
branch only afterwards — a refused run leaves not one byte behind.

## Gates

Both `plan` and `sync` run all four. `plan --fast` skips only (c).

| Gate | Checks | Red means |
| --- | --- | --- |
| (a) strict blocklist scan | `scripts/public_readiness_gate.py --root <export> --strict`: identity- and machine-revealing patterns — paths, internal names, addresses, credential shapes, record ids. Only the reviewed allowlist of the gate's own (private) repository applies — never one carried by the scanned tree. Because the allowlist file itself is on the public surface, the copy inside the export is additionally scanned for class-(a) machine paths with no exemptions: an entry that quotes an identity needle publishes that needle (CR-090 wave). | A hit in a published file that no reviewed allowlist entry covers. Fix the content in the private repository, keep it under an excluded path, or (deliberate mention only) add an exact reviewed entry to `.ci/public-readiness-allowlist.txt`. |
| (b) structure | No symlink leaving the published tree, no gitlink/submodule, no empty directory, no file over 5 MiB, executable bits exactly as in the source. | A file the public tree cannot carry as is. |
| (c) self-sufficiency | A clone of the snapshot commit, taken the way a public user takes it: `make verify` and the full pytest suite both green there. The clone runs **sandboxed**: its own `HOME` — the XDG paths and `TMPDIR` point into the gate's sandbox directory, so nothing the clone runs can write into the operator's real home — and its own test virtualenv, installed from the snapshot's `requirements-dev.txt` (older snapshots without the file get the pinned dev triple: pytest, jsonschema, pyyaml). Both steps run **unprivileged**: under uid 0 the gate drops to the first available unprivileged account (uid 1000, `tester`, `nobody`) and hands the sandbox tree over to it — the suite simulates failures through chmod-denials, which root silently bypasses (`eb1f20ae`). | The public tree depends on something that is not published — or the box cannot provision the sandbox virtualenv (no pip network, no venv/ensurepip): an honest refusal, the gate never falls back to whatever the host happens to have installed; a root run with no unprivileged account to drop to is likewise a named refusal, never a false red on the tree. |
| (d) link integrity | Every mention of an excluded path in published text. A *link* to an unpublished path blocks; a prose mention is listed for review. | A link that would be broken in the public repository. |

The list of prose mentions under (d) is a review list, not a verdict: a
historical note ("the research lives in `drafts/`") is legitimate, a runtime
read is not — and a runtime read makes itself known through (c).

## Publishing a release

The public repository is the home of releases for the installer: the release
channel that public users read looks there.

1. Cut the private release as always — the private tag `vX.Y.Z` exists.
2. Take the snapshot of the release commit and cut the public tag:
   `make public-sync TAG=vX.Y.Z` when `main` *is* the release commit,
   otherwise `make public-sync REF=vX.Y.Z TAG=vX.Y.Z`. The tool refuses a tag
   whose snapshot is not taken from the tagged commit, and a tag that already
   exists — a public tag is never moved.
3. `make public-publish` — pushes the branch and the tag. Steps 2 and 3 are
   one command when nothing else is pending: `make public-publish TAG=vX.Y.Z`.
4. The public GitHub release on `vX.Y.Z` is created with the assets built
   from the snapshot commit — by the delivery leg below (automatic since
   CR-090), or by the release engineer by hand only as the runbook path.

Without `TAG=` the same two commands publish whatever is on `main` as the
next snapshot — no tag, no release.

### Push authentication

By default the push of `make public-publish` authenticates through git's
credential helper, like any other push. On a release box where the mirror
token lives outside the helper, point the `GCW_PUBLIC_PUSH_TOKEN_FILE`
environment variable at a readable file that holds the token (one line):

```bash
GCW_PUBLIC_PUSH_TOKEN_FILE=/home/<user>/.secrets/gh_token make public-publish TAG=vX.Y.Z
```

The path above is an example of the box convention, not a default — nothing
in the code or the Makefile hardcodes it. The tool reads the file fresh on
every push and answers git's own credential prompts from it (GIT_ASKPASS:
the username is the GitHub app username `x-access-token`, the password is
the file's token), so the secret never enters a command argument, a URL or a
log — an argv URL with userinfo was visible in the git process's
`/proc/<pid>/cmdline` (CR-090 wave). Git output is captured, and every
message that could carry a URL is masked first. An unreadable or empty token
file, or a non-HTTPS remote URL, refuses the push with the fix named —
without echoing the token. With the variable unset the push behaves exactly
as before.

## Automatic delivery (CR-090)

The mirror is part of the release: with a public mirror declared, the release
is not closed until the mirror carries the tag, the snapshot and a published
public release object — the hub and the public installer channel read the
mirror repository, not the private one (`canon/registry.md` CR-090, ADR 0046).
Since the ArchCom verdict of 2026-12-29 the chain runs itself **once enabled**;
every carrier ships dry-registered and the flip is a named TL E2E verdict:

```mermaid
flowchart LR
    R["private release object<br/>PUBLISHED"] --> P["cluster poller /<br/>release-job step /<br/>make mirror-release"]
    P --> J["job gcw-mirror-TAG<br/>own cluster, one lock"]
    J --> B["build: gates a–d,<br/>full suite on the snapshot"]
    B --> U["publish: push ff-only + tag,<br/>draft → assets → pre-flip verdicts →<br/>flip (last write)"]
    U --> H["hub last mile:<br/>notify-hub dispatch →<br/>VERDICT hub-train"]
```

Facts that matter to operators:

- **The event is a PUBLISHED private release object**, never a bare tag: an
  author outside `.ci/mirror-release-authors.txt`, a draft, or a commit off
  main refuses the leg (CR-090 predicate).
- **Three entrances, one lock.** The cluster CronJob reconciles every tick
  (dry-registered until its E2E verdict), the release pipeline carries a
  blocking mirror step (registered with the pipeline; it activates when that
  pipeline's own trigger flips), and `make mirror-release TAG=vX.Y.Z`
  (`scripts/ci/run_mirror_cluster.sh`) is the hand entry; all create the same
  job name `gcw-mirror-<tag>` — a second run for one tag answers AlreadyExists.
- **Failure is loud.** A red leg keeps the release open as «released, not
  delivered»: a non-zero job (last three kept), the `mirror-sync-status`
  ConfigMap (it also carries the hub-entry probe; its drift-board reader is a
  registered follow-up — until then the ConfigMap and job logs are the operator
  view), and
  named verdicts (`VERDICT[mirror-tag]`, `VERDICT[public-object]`,
  `VERDICT[hub-notify]`, `VERDICT[hub-train]`). Nothing swallows a failure;
  `--rerender`/force never runs automatically — the leak response below stays
  a human procedure.
- **The gate runs before the cut (GWS diagnosis 2026-12-29).** The release
  procedure requires a full `public-plan` on the cluster BEFORE the cut — gate
  (c) green in the **clean single-branch clone** shape a public user gets,
  never a working clone with extra refs (`scripts/ci/run_mirror_cluster.sh
  --plan`, job `gcw-mirror-plan-<sha>`, publishes nothing). The entry to this
  leg is the runner itself — `scripts/ci/run_mirror_cluster.sh --plan --commit
  <sha> --chain-prev <tag>`; `make mirror-release` never forwards the plan (its
  recipe calls the runner with `--tag` only), so the pre-cut plan has no make
  target. The leg carrier
  enforces the other half mechanically: a build without the recorded clean-clone
  gate refuses every write act — push, attach, flip, dispatch. Until the plan
  entry rides the pipeline's own flip, its place in the cut sequence is the
  GWS procedure (declared precondition), not an automatic machine gate.
- **The secret scan runs inside the leg too (card 66e46208, CR-035).** The
  private contour's step 4 applies to the bytes the mirror publishes: the
  build phase scans the payload with the shared pinned-gitleaks scanner
  (`scripts/release/secret_scan.sh`, gate `mirror/assets`) BEFORE the zip and
  leaves the `.release-scan-done` marker the builder demands and strips
  before zipping; the publish phase first scans the release notes (gate
  `mirror/notes` — the CHANGELOG section is not part of the payload) and does
  it BEFORE any write act — no push on a red note. A leak or a scanner error
  is the named `VERDICT[secret-scan:…]: ABORT`, rc≠0: the job goes red and
  the status ConfigMap records it. Skipping the call delivers nothing either —
  the marker guard in the builder stays the second belt.
- **One release object per tag (v0.59.0 fix wave).** Every actor of the
  publish leg — draft creation, asset attach, the pre-flip and close-proof
  verdicts, the flip — converges on ONE release object. Resolution runs
  through a single draft-visible resolver
  (`scripts/release/release_assets.py::resolve_release_by_tag`): GitHub's
  `/releases/tags/{tag}` endpoint never serves a draft (404 even to the
  owner), which made the old direct read (a) unpassable for `--pre-flip` on
  the live mirror and (b) blind in `ensure_release_draft`, which POSTed a
  fresh draft on every retry — the v0.59.0 mirror carried three orphan
  drafts while attach wrote one object, its post-upload check read another
  and the flip targeted a third. Now: an existing draft is REUSED, a
  published-only object is the resume signal, more than one object for the
  tag is a named refusal listing the ids — *sanitize before rerun*, never
  list order. The id `ensure` resolved is threaded as `--release-id` into
  `attach_release_assets.py` and `post_tag_verdicts.py`. The manifest's
  `created_at` pins the release epoch (the commit date, the same fixed time
  the zip is built with), so a retry of one payload+commit rebuilds a
  byte-identical digest manifest — SKIP, not "digest differs" — and the
  frozen-manifest gate becomes reproducible.
- **Convergence over already-written refs (v0.59.0, L1 amendment
  2026-12-30).** The genesis run wrote the mirror's git side — the snapshot
  commit and its annotated tag — before the release-object leg died, so a
  re-run from an empty state would render a second snapshot no push can
  deliver (tags are never moved, CR-078). The build leg now probes
  `refs/tags/{tag}` on the mirror first: when it exists, the tag is fetched
  by an explicit refspec into a scratch ref (the `--no-tags` doctrine — no
  auto-following writes), and validated: annotated type, its source-commit
  trailer naming this release commit, and the labeled commit's tree
  byte-equal to the freshly gated snapshot tree — a green past build is not
  transitive, so gates (a)–(d) and both secret scans are re-paid locally on
  every rerun. A valid tag is ADOPTED: the publish leg then writes no git
  refs at all (equal oids skip) and runs only the object legs. A tag over
  foreign content is the named `REFUSED: mirror tag … labels foreign
  content` — sanitize or re-cut under a new version, never force.
- **Delivery tooling runs from the carrier ref pinned in the bundle (defect
  #11, L1 2026-12-30).** Both containers of the delivery job run the delivery
  scripts (`mirror_release.py`, `public_mirror.py`, `post_tag_verdicts.py`,
  the attach tool) from ONE pinned private carrier ref — never from the
  snapshot tree. `do_build` aliases the build clone's HEAD as
  `refs/heads/tools/main`, ships it inside `pub-refs.bundle` and pins its oid
  into `state.json`; the publish container checks that ref out and runs from
  it, and `--mode publish` refuses (`carrier tools … pinned`, exit 2) if the
  working tree is not that oid — before any write. The genesis rerun of
  v0.59.0 died precisely on the missing half of this contract: its publish
  leg checked out the snapshot branch and executed pre-fix scripts from the
  tag's own tree, so a green object leg was unreachable no matter how many
  times main was fixed — a contour deadlock. The published content remains
  the snapshot tree: the carrier ref moves the TOOLS only, the bundle carries
  private history into the publish container as inert git objects while the
  read secret still never enters it (K5 unchanged). The pre-cut plan pod runs
  its tools from the same clone (the carrier), so all three entrances share
  one tools source.
- **The runner waits on job conditions, not on one captured pod (v0.59.0).**
  `scripts/ci/run_mirror_cluster.sh` polls the batch Job's conditions
  (`.status.conditions` Complete/Failed) and re-resolves the pod by label
  whenever it reads logs: the v0.59.0 runner bound its wait to one pod
  captured at apply time — a Terminating pod of the deleted same-name job —
  and the error-swallowing poll reported Pending for >50 minutes after the
  real pods had Failed. Five consecutive kubectl errors now abort by name
  (`cluster unreachable`), and a same-name job still being deleted is
  waited for before apply — or REFUSED with the explicit delete word.
- **The hub is the last mile (owner scope 2026-12-29).** «The release reached
  the user» means mirror synced+verified AND the hub shows the version: after
  the flip the leg dispatches the hub repository to re-resolve
  (`VERDICT[hub-notify]`) and proves the shared marketplace entry carries the
  tag (`VERDICT[hub-train]`). The entry itself is published by the release
  pipeline's channel-packs step (step 10) — while that pipeline is
  dry-registered a red hub-train verdict on a manual run is the expected
  shape, named and pointing at step 10, never a silent gap.
- **The kill-switch is a word, not a flag.** Enabling and pausing the trigger
  is an owner/Tech Lead decision; the pause mechanism is a ConfigMap the poller
  reads before acting.
- **History gaps are written down.** A version the mirror skips stays a named
  line in the next public release note, never a silent hole; the poller never
  retro-publishes below the mirror tip. What enters the mirror with each
  release is decided by the release train itself (CR-020/CR-090).
- **The manual escapes carry their CR-019 trace.** `--rerun` re-attaches the
  three assets behind an already published public object: **temp** — operator
  repair of a bad upload or bytes mismatch (the digest class of board
  `342c1530`); it never moves a tag (CR-078), changed product content goes out
  as a new version; **replace-condition** — the leg re-runs the digest contour
  on every path including a resume, so `--rerun` stays incident-only and leaves
  the runbook when the automated chain covers asset repair end to end.
  `--skip-hub` bypasses the hub dispatch legs and PRINTS the protocol line:
  **temp** — incident isolation and pre-enablement runs while the
  `gcw-release-delivered` listener in `vesmaro/agent-plugins` is not yet wired
  (**issue**: follow-up board `c98d2386`); **replace-condition** — once that
  listener and pipeline step 10 ship, a normal run has no reason to pass it.
  Neither flag ever quiets a verdict: both print what they skipped, and the
  release stays open on anything red.

The build phase runs with a read-only credential and the publish phase with
the mirror write token plus the hub dispatch token — each container mounts only
its own secrets as files (`GCW_PUBLIC_PUSH_TOKEN_FILE`, answered to git through
GIT_ASKPASS; `GCW_HUB_TOKEN_FILE`, sent in the Authorization header only:
tokens never enter an argv element, a URL or a log).

## Changing what is public

1. Edit `public-surface.txt`: one line, with the reason in a comment.
2. Run `make public-check` (the classification is complete) and
   `make public-plan` (what changes publicly, and every gate).
3. Commit. The next `make public-sync` or `make public-publish` publishes the
   new surface.

If the *content* of a file is the problem, the manifest is the wrong lever:
content is never transformed on the way out. Change the file, or move it
under an excluded path.

## Switching the mirror off

1. `make public-disable` — removes the remote `public` and the local branch
   `public/main`. From now on `public-publish` refuses: there is nowhere to
   push to.
2. On the hosting side, delete, archive or make private the public
   repository — by hand; the tool never does this. Clones and forks made by
   others cannot be recalled.
3. Optional: drop the mechanism itself in a normal commit (`public-surface.txt`,
   `scripts/public_mirror.py`, the five make targets, the tests, this page) —
   or leave it: without the remote it is inert. Revoke the token if a
   dedicated one was used for the remote.

The manifest, the tool, the tests and the docs stay in the repository after
step 1; local public tags under `refs/public-tags/` stay too.

## If something leaked

A published secret stays leaked: revoke or rotate it first — rewriting the
branch does not help against it.

1. Remove the content in the private repository and commit. If a whole path
   must stay private from now on, add its `exclude` line in the same change.
2. Point the local public branch at the last clean snapshot:
   `git update-ref refs/heads/public/main <last-clean-commit>` — or remove it
   to start from an empty history: `git update-ref -d refs/heads/public/main`.
3. `python3 scripts/public_mirror.py sync --rerender --push` — every gate runs
   again, then the branch is pushed with `--force-with-lease` (the push is
   refused if the remote moved in the meantime). This is the only way the
   tool ever rewrites the public branch, and it never happens by accident:
   without `--rerender` a diverged remote is a refusal.
4. Tags are never moved: a leaked public tag is deleted by hand
   (`git push public :refs/tags/vX.Y.Z`) and the release is cut again under a
   new version.
5. Ask the hosting support to purge cached views; assume that clones made
   before the fix still carry the content.

## For readers of the public repository

The public repository is a read-only mirror. Issues and pull requests are
welcome there; changes are made in the private repository and arrive with
the next snapshot. `public-surface.txt` in the root tells you exactly what
is published and why each entry is or is not there. In a public clone
`make verify` prints that the readiness gate scans "with the generic patterns
only": the list of internal names it looks for in the private repository is
itself not published.

## FAQ

**`plan` refuses with "unclassified top-level entries".**
A directory or file was added at the root without a rule. Add
`include <entry>` or `exclude <entry>`, with a comment.

**A change in the private repository produced no snapshot.**
The public tree did not change — the commit touched only excluded paths.
`sync` says "already carries this public tree".

**"The public branch on the remote is not an ancestor of the local snapshot."**
Someone pushed to the public repository by hand, or the local branch is
stale. Local behind the remote: `git fetch public main:public/main`. A real
history rewrite: the leak procedure above.

**"The remote already has main but there is no local public/main."**
A fresh clone, or the branch was removed by `disable`. Restore it with
`git fetch public main:public/main`, then sync.

**Why is a file with an un-reviewed mention still refused?**
Because strict mode honors only the allowlist reviewed in the private
repository (`.ci/public-readiness-allowlist.txt`, read from the gate's own
repository). A mention covered by a reviewed entry passes the mirror like
it passes `make verify`; anything else — including a permissive allowlist
slipped into the published tree itself — refuses.

**Can I publish a file with a few lines removed?**
No. Zero transformation is a checked property. Keep the private parts in an
excluded file.

**Which identity do the snapshot commits carry?**
The one configured in git (`user.name`, `user.email`). `plan` prints it,
because it becomes public.

## See also

- ADR 0037 — the decision and the alternatives that were rejected:
  [adr/0037-public-mirror.md](adr/0037-public-mirror.md).
- ADR 0046 — automatic delivery: why and how the mirror leg became part of
  release closure: [adr/0046-release-auto-mirror-sync.md](adr/0046-release-auto-mirror-sync.md).

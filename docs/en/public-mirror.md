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
| `.ci/`, except `public-readiness-allowlist.txt` and `gitleaks.toml` | Internal cluster pipeline, scan configuration, the private blocklist of names the readiness gate looks for. The two exceptions are read by `make verify` and by the release scan. |
| `.archcom_research.txt` | Internal working draft of the architecture committee. |
| `docs/references/`, except `baseline-corpus-2026-11-16.json` | Research dumps with screenshots; the baseline is read by the installer engine. |

## Commands

| Command | Does | Leaves the machine? | Writes to the repository? |
| --- | --- | --- | --- |
| `make public-check` | Every top-level entry is classified. Also the last step of `make verify`. | no | nothing |
| `make public-plan` | What would be published, the diff against the public branch, every gate. Exit 0 = publishable, 2 = refused. | no | nothing |
| `make public-sync` | Gates, then a snapshot commit on `public/main`. | no | one commit and the branch |
| `make public-publish` | `sync` plus the push: the branch (fast-forward only) and every public tag the remote lacks. | **yes** | as `sync` |
| `make public-disable` | Removes the remote and the local branch. | no | configuration and the branch |
| `python3 scripts/public_mirror.py enable --remote <url>` | Adds the remote `public` and verifies read access with `git ls-remote`. | reads only | configuration |

Make variables: `REF=<commit-ish>` (default `HEAD`), `TAG=vX.Y.Z`, `FAST=1`
(`public-plan` only: skip the self-sufficiency gate). All of it is one tool,
`scripts/public_mirror.py`, with the subcommands `plan`, `sync`, `enable`,
`disable` and `check`.

Nothing is written before every gate has passed: `plan` builds its tree, its
commit and its test sandbox in a temporary directory, and `sync` moves the
branch only afterwards — a refused run leaves not one byte behind.

## Gates

Both `plan` and `sync` run all four. `plan --fast` skips only (c).

| Gate | Checks | Red means |
| --- | --- | --- |
| (a) strict blocklist scan | `scripts/public_readiness_gate.py --root <export> --strict`: identity- and machine-revealing patterns — paths, internal names, addresses, credential shapes, record ids. Only the reviewed allowlist of the gate's own (private) repository applies — never one carried by the scanned tree. | A hit in a published file that no reviewed allowlist entry covers. Fix the content in the private repository, keep it under an excluded path, or (deliberate mention only) add an exact reviewed entry to `.ci/public-readiness-allowlist.txt`. |
| (b) structure | No symlink leaving the published tree, no gitlink/submodule, no empty directory, no file over 5 MiB, executable bits exactly as in the source. | A file the public tree cannot carry as is. |
| (c) self-sufficiency | A clone of the snapshot commit, taken the way a public user takes it: `make verify` and the full pytest suite both green there. The clone runs **sandboxed**: its own `HOME` — the XDG paths and `TMPDIR` point into the gate's sandbox directory, so nothing the clone runs can write into the operator's real home — and its own test virtualenv, installed from the snapshot's `requirements-dev.txt` (older snapshots without the file get the pinned dev triple: pytest, jsonschema, pyyaml). | The public tree depends on something that is not published — or the box cannot provision the sandbox virtualenv (no pip network, no venv/ensurepip): an honest refusal, the gate never falls back to whatever the host happens to have installed. |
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
4. The release engineer creates the public GitHub release on `vX.Y.Z` and
   attaches the assets built from the snapshot commit.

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
every push, injects the token into the HTTPS URL of the `public` remote as
`x-access-token:<token>@`, and never prints it: git's output is captured,
and every message that could carry a URL is masked first. An unreadable or
empty token file, or a non-HTTPS remote URL, refuses the push with the fix
named — without echoing the token. With the variable unset the push behaves
exactly as before.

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

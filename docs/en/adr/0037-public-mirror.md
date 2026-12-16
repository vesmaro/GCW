# ADR 0037: public mirror — a filtered snapshot branch published from the private repository, without history and without transformation

**Date:** 2026-12-02
**Status:** Accepted (owner directive 2026-12-01 — work stays in the private repository, only a filtered surface goes out; project decision by the Tech Lead 2026-12-02)
**Decided by:** Owner (directive), Tech Lead (project decision). Implementation: Senior System Engineer.

## Context

The owner directed (2026-12-01) that GCW stays in the private repository
(`Korrnals/GCW`) and that the outside world receives only a filtered
surface, on a separate branch that carries nothing but what is meant to be
public. The mechanism had to be documented on one page, transparent, easy to
switch off, and easy to correct without an investigation through piles of
documents.

The repository could not be published as it is:

- The git history carries 800+ commits of private material; which of them
  are fit to publish is not decidable commit by commit.
- Part of the tree is internal by nature: research papers, the cluster
  pipeline configuration, working drafts, and — after the public-readiness
  wave — the gate's own list of internal names the gate exists to catch.
- The content was de-identified in place (98 files); the gate that guards
  the de-identification applies an allowlist for deliberate mentions in
  tests. An allowlist is a property of the private tree, not of a public one.

## Decision

**The public repository is a mirror fed by snapshot commits from the private
one.** Five rules define it.

1. **One source of truth.** `public-surface.txt` at the repository root is
   the only place that decides what is public. Rules are `include <path>`
   and `exclude <path>`; a path is published when the longest matching rule
   says `include` (default-deny; a nested rule overrides the rule of its
   directory). Every top-level entry of the repository must be classified;
   an unclassified entry refuses the export.
2. **Zero content transformation.** A published file is byte-identical to
   the private blob. Whatever cannot be published as it is must live under
   an excluded path. The property is checked: the tool re-hashes every
   rendered file.
3. **An orphan branch, written by plumbing.** `refs/heads/public/main`
   carries only snapshot commits — the tree is exactly the filtered tree,
   the parent is the previous snapshot, the message names the private
   commit. Objects are created through a temporary index and a temporary
   object store; the working tree, the real index and the real object store
   are untouched until every gate has passed.
4. **Four gates before every snapshot.** (a) strict blocklist scan — no
   allowlist, not one hit; (b) structure — no symlink out of the tree, no
   gitlink, no oversized file, executable bits as in the source; (c)
   self-sufficiency — `make verify` and the full pytest suite green in a
   clone of the snapshot; (d) link integrity — no link to an unpublished
   path, every prose mention of an excluded path listed for review.
5. **Fast-forward only.** `git push public public/main:main` and nothing
   else leaves the machine. A diverged remote is a refusal;
   `--force-with-lease` exists only behind an explicit `--rerender`, the
   leak-response procedure. Public tags are annotated objects under
   `refs/public-tags/vX.Y.Z`, cut only from the commit the private tag
   points at, and never moved.

Two supporting decisions:

- **The gate keeps no internal name in its published source.** The literal
  patterns that spell out internal names moved to
  `.ci/public-readiness-blocklist.txt`, which stays private; the gate reads
  it from its own repository, so a scan of a published tree still knows the
  names. In a public clone the gate runs with the generic shapes only and
  says so in one line.
- **The manifest starts provisional.** "Everything tracked, except
  `the team-local drafts archive`, `.ci/` and `.archcom_research.txt`", plus the nested rules the
  structure inventory found (the two `.ci` files the repository's own checks
  read; the research dumps under `docs/references/`). The public-surface
  inventory refines it.

## Rationale

- **Why snapshots rather than a history.** A snapshot has a reviewable
  surface: one tree, four gates, one verdict. A filtered history has neither
  — every past commit becomes a claim about what was fit to publish at the
  time.
- **Why a manifest rather than conventions.** "Default-deny plus a mandatory
  classification of every top-level entry" turns a forgotten directory into
  a hard stop instead of a leak. The file is small enough to read in a
  minute and carries its reasons inline.
- **Why no transformation.** A transformation is a second copy of every
  published file with its own review burden, and every transformation rule
  is a place where a mistake becomes a leak or a corrupted public file. The
  invariant "public bytes = private bytes" can be checked mechanically.
- **Why nothing is written before the gates.** A refused run leaving
  objects or a half-moved branch behind is the kind of state that needs an
  investigation afterwards. Here a refusal is indistinguishable from not
  having run at all.
- **Why the gates include the repository's own checks.** Self-sufficiency
  is what makes the mirror useful rather than merely clean: a public user
  clones, runs `make verify`, and gets the same green the private tree gets.

## Alternatives considered

- **Publish the repository as it is.** Rejected: the history and part of the
  tree are private by the owner's decision; no commit-by-commit review can
  make 800+ commits a fit public record.
- **Rewrite the history with `git filter-repo`.** Rejected: keeps every
  past commit as a public claim, needs path *and content* rewriting (the
  de-identification was done in place, the old content is still in the
  history), and cannot run the gates on the result the way a snapshot can.
- **Squash the whole tree into one commit, re-squashed per release.** A
  special case of the snapshot chain with no parent. Rejected in favour of
  a parented chain: public users get a readable "what changed since the
  previous snapshot" diff, and the branch stays fast-forwardable. The
  `--rerender` procedure can fall back to the parentless form when a leak
  demands an empty history.
- **Make the public repository the canonical one.** Rejected: it inverts
  the owner's directive — the team would work in public, and every internal
  path would need a second home.
- **Transform content on the way out** (strip sections, rewrite links,
  substitute names). Rejected: see the rationale — unreviewable second copy,
  no mechanical proof.
- **A second, hand-maintained public repository.** Rejected: two trees
  drift, and every drift is either a leak or a broken public build. The
  mirror has one tree and one filter.

## Consequences

- **The public repository is a read-only mirror.** Issues and pull requests
  there are welcome; changes are made in the private repository and arrive
  with the next snapshot. Nothing is ever committed on the public side.
- **The public repository is the home of releases for the installer:** the
  release channel that public users read looks there. A public release tag
  is cut from the private release commit; the assets of the public release
  are built from the snapshot commit.
- **Adding a top-level directory or file is no longer a local decision.**
  It needs a line in `public-surface.txt`, and `make verify` fails until it
  has one.
- **Content that must not be public has to move under an excluded path
  before it is committed.** Deliberate mentions covered by the private
  allowlist are, by construction, not publishable: the strict gate fails on
  them until the content itself changes.
- **The published gate is weaker in a public clone** (generic shapes only).
  That is intended: the names it would look for are the thing being
  protected.
- **`disable` is three steps and leaves the repository intact:** remove the
  remote and the branch, deal with the hosting side by hand, optionally drop
  the mechanism in a normal commit.

## Open questions

- The provisional classification is refined by the public-surface
  inventory; every refinement is a manifest line with its reason.
- The installer's default repository value is switched to the public
  repository by its own change; this ADR fixes the order only.

## References

- One-page guide: `docs/en/public-mirror.md` (RU: `docs/ru/public-mirror.md`).
- Tool: `scripts/public_mirror.py`; manifest: `public-surface.txt`.
- Blocklist gate: `scripts/public_readiness_gate.py`; private patterns:
  `.ci/public-readiness-blocklist.txt`.
- Release-train pre-flight: ADR 0026.

---
name: changelog-writer
description: (GCW TechWriter) Write changelogs and release notes that humans actually read.

user-invocable: false
---

# changelog-writer

Used by `GCW: Tech Writer` to convert commits/PRs into user-meaningful
changelogs.

## Format

Follow **Keep a Changelog**+**SemVer**:

```markdown

## [1.4.0] - 2026-05-20

### Added

- Bullet describing user-visible feature.

### Changed

- Bullet describing behaviour change (with migration note if needed).

### Deprecated

- Feature scheduled for removal; named replacement and removal version.

### Removed

- Removed feature; link to deprecation notice.

### Fixed

- User-visible bug fix.

### Security

- Vulnerability addressed; CVE if assigned.

```

`Unreleased` section at top accumulates entries between releases.

## SemVer cues from changelog

- `Added`/`Fixed` only → patch.
- `Added` features (backward-compat) → minor.
- `Removed`/ breaking`Changed` → major.

## Style rules

- One bullet, one change. No bundled "various fixes".
- User-facing language: "Login now rejects empty passwords" — not

  "Refactor `auth.py:validate_login`".

- Link the PR or ticket at end of bullet: `(#421)`.
- Group breaking changes at top of `Changed` with **BREAKING:** prefix.
- Migration notes inline or linked.

## Release notes (longer-form)

Release notes for a tagged release expand on the changelog:

- Highlights (3-5 bullets, prose-friendly).
- Upgrade guide (what to change in code/config).
- Known issues.
- Acknowledgements.

## Hard rules

- Never write changelogs after the release — write as PRs merge.
- Never use internal codenames in user-facing notes.
- Security fixes get an entry even if details are withheld.

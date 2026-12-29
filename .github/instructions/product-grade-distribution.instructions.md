---
applyTo: '**'
description: Shipping, installing, updating, or auditing a distributable CLI tool / language package / container — the 7-pillar product-grade distribution checklist (single entry point, idempotent install, exact-inverse uninstall, mode-aware update, state tracking, multi-channel publishing, live round-trip acceptance); hand-rolled scripts are not product-grade
---

# Product-Grade CLI & Registry Distribution Standard

Seven pillars that a project must satisfy to count as **product-grade
automated** distribution. A distribution slice is done when all seven
hold — verified, not assumed — regardless of how good the core code is.
The standard is project-agnostic; examples anchor multiple stacks
(Python / Node / Go / containers) so no rule reads as one-stack-only.

Provenance: proven end-to-end across an internal project's releases
0.6.0–0.6.4 (2026-10-02), canonized by owner order (2026-10-03).

Applies to any slice that ships, installs, updates, uninstalls, or
publishes a distributable artifact — and to any audit or review of such
a surface.

## The anti-pattern this standard prevents

**"Collected-on-the-knee scripts"** — a distribution story that is a
pile of hand-run commands, where each fresh machine is configured by an
operator following tribal memory. Its five failure shapes:

- manual config edits done by hand during setup;
- an install that dumps files with no inverse;
- an update that forgets the components it deployed earlier;
- single-channel publishing (one registry, everything else manual);
- docs that claim what the code does not do.

Each pillar below converts one of these shapes into a checkable
requirement. "Works on my machine after I hand-edited three config
files" is the definition of **not done**.

## Pillar 1 — Single console entry point with named subcommands

- **One command, named subcommands.** The core function (`serve` /
  `run` / the domain verb), `install`, `uninstall`, `update`,
  component management (`install-<component>` or a `manage` group),
  and `--version` are all subcommands of a single console command.
  Stack anchors: a Python console-script entry point (argparse
  subparsers / click / typer), an npm `bin` command, a Go cobra root
  command, a container entrypoint wrapping the same CLI.
- **`--help` is the contract.** Every subcommand self-documents its
  usage; exit codes are stable and documented (0 = success, non-zero
  classes per failure kind). If the answer to "how do I do X" requires
  reading the source or asking the author, the entry point fails.
- **No scattered scripts.** Setup split across helper shell scripts, a
  Makefile the user must reverse-engineer, or "run these 12 commands
  from the README" is the anti-pattern in disguise.

## Pillar 2 — Install is an idempotent configurator, not a file dump

- **Idempotent.** Running install twice changes nothing the second
  time: no duplicate entries, no lost data, no second backup trail.
- **Detect, merge, preserve.** Existing state is detected before
  writing; shared config files are MERGED with foreign entries
  preserved — another tool's sections survive the install.
- **Backup before rewrite.** Every rewrite of a shared config file is
  preceded by a backup (timestamped copy or equivalent), and the user
  is told where the backup is.
- **Secrets discipline.** Secrets are written with 0600 permissions
  and never printed, logged, or echoed — including in dry-run/plan
  output (composes with `sensitive-data`).
- **Unsupported targets skip loudly.** A target the tool cannot
  configure is skipped with an explicit printed reason — never
  silently ignored, never half-configured.
- **Data-driven registry, verified names.** Targets/components live in
  a registry with a per-target plan (files to write, checks to run);
  naming conventions (paths, service names, key names) are verified
  against the target's primary sources (its own docs / `--help`) at
  authoring time — never guessed from memory.

## Pillar 3 — Uninstall is the exact inverse

- **Owned paths only.** Removes exactly what install recorded (see
  pillar 5); a foreign file is never touched.
- **Legacy purge, prefix-exact.** Leftovers of previous versions are
  purged with prefix-exact globs; a glob that could match a foreign
  path is a defect.
- **Ask before user data.** Deleting user data or secrets requires an
  explicit prompt; configs and caches may go silently, user content
  never.
- **The package manager owns the package.** The tool uninstalls its
  deployed artifacts, not itself from under the package manager
  (`pip uninstall`, `npm rm -g`, the OS package tool).
- **Report everything.** Every action — removed / kept / skipped with
  reason — is printed. A silent uninstall is a failed uninstall.

## Pillar 4 — Update is mode-aware

- **Detect the mode first.** Wheel/index package vs editable checkout
  vs container: package mode → package-manager upgrade; editable →
  VCS pull + reinstall; container → image pull + recreate. Unknown
  mode → printed guidance and non-zero exit, never a guess.
- **Refresh deployed components after upgrade.** Components the tool
  deployed earlier (configs, hooks, integrations) are refreshed from
  the new package's data — best-effort, driven by the state file; a
  stale or missing state file prints a hint and NEVER changes the
  update exit code. The classic failure this kills: the package
  updates, the deployed components keep running the old version.
- **Print old → new.** Every update prints the version transition.

## Pillar 5 — State tracking

- **Record what was deployed.** Component installs are written to a
  state file under the platform's XDG state dirs (`~/.local/state/<tool>/`
  or the OS equivalent): which component, where, which version, when.
- **State enables three pillars.** Exact removal (pillar 3),
  post-update refresh (pillar 4), and audit ("what has this tool
  deployed on this machine?").
- **Corrupt state degrades, never crashes.** An unreadable or corrupt
  state file is a warning + recovery hint; the tool keeps functioning.

## Pillar 6 — Registry publishing: multi-channel, gated, verified

- **All channels in lockstep.** A release lands on the language
  package index (PyPI etc.), an optional npm wrapper for discovery, a
  container image tagged with BOTH `:version` and `:latest`, and a
  GitHub Release with artifacts + curated notes (summary / highlights
  / verification steps / compatibility) — from one version source of
  truth bumped in lockstep across all wrappers. Keep-a-Changelog is
  maintained and promoted per release.
- **One scripted release path with hard gates.** The release runs via
  one script/CI path: full CI green with the exact expected test
  counts verified (not "CI passed" unread); two same-cause failures =
  STOP and fix the cause — re-running through is forbidden (a
  release-time tightening of the `engineering-verification` transient
  rule).
- **A public mirror or hub channel is a release channel too (CR-090).** When the
  product feeds a public mirror repository whose releases the hub/installer
  channel reads, mirror sync is not a post-release courtesy: the delivery leg
  (snapshot, tag, public release object, named mirror verdicts) belongs inside
  this pillar's gated publish path, automated and fail-loud — a release whose
  mirror lags is an undelivered release. Definition: canon CR-090.
- **Upper-bound pins + drift-guard tests.** Runtime-critical SDK
  majors carry upper-bound pins; drift-guard tests resolve a FRESH
  install with the newest allowed deps. Rationale: an unpinned major
  breaks every fresh install while existing environments keep working
  — CI in a warm environment cannot see it.
- **Post-publish verification ladder.** Accepted-publish ≠ listed:
  moderation/CDN lag is expected, the registry's JSON/metadata API is
  authoritative, and re-uploading because of lag is FORBIDDEN (that is
  how duplicate versions happen). Then smoke the shipped artifact
  itself: run the container's `--version`, `pip download` / `npm pack`
  the published version, run a real client handshake against it.

## Pillar 7 — Acceptance is a live round-trip on a real machine, every wave

- **The loop.** Every release wave runs, on a clean real machine:
  uninstall → install → smoke/handshake → update transition (verify
  the component refresh actually fires) → functional regression on
  real data (totals/counters preserved across the update).
- **Docs verified against code, same wave.** Every claim in README/docs
  is checked against the code in the same wave; the install procedure
  is validated by literally following the README top-to-bottom on the
  clean machine.
- **Why the fresh-install test is irreplaceable.** Code tests run in
  prepared environments; the round-trip catches what they structurally
  cannot. Evidence: in an internal project's 0.6.0–0.6.4 cycle it was the
  README-following fresh-install step — not any test suite — that
  caught an unpinned-dependency breakage behind fully green CI.

## Conflict resolution

- Composes with `engineering-verification` — its gate 7 (a flag is
  verified only by an invocation carrying it) is pillar 7's smoke
  check; its gate 6 (repeated transients → root fix) is pillar 6's
  two-failures-stop rule applied at release time.
- Composes with `lint-and-validate` — a red release gate is fixed,
  never suppressed or waived.
- Composes with `destructive-actions` — the uninstall and backup rules
  above are the distribution-specific shape of the confirmation gate.
- A stricter project-local standard wins within its domain; this file
  is the floor for every project that ships an installable artifact. A
  project failing a pillar is reported as not product-grade — the
  finding is tracked and fixed, not reclassified as acceptable.

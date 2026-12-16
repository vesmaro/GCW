# The rules file: the declared perimeter of a review

The rules file is TOML. The Tech Lead writes it and gives it to `init` with `--rules FILE`: the only way a file of the reviewed repository is imported. The instrument reads it with `tomllib` and records the SHA-256 of its bytes in the ledger. Every value in it is declared content: nothing in it is read from the reviewed tree.

## 1. How it is written

1. `init` without `--rules` writes a skeleton whose values are `EDIT-ME`, and refuses it (`RULES-DRAFT`).
2. Edit the skeleton: the classes, the packs, the limits, and the parts your project declares — analyzers, a baseline, the scanner.
3. Repeat `init` with `--rules <file>`. The copy in the state directory is the one the ledger knows: a later change goes through `diff --to <sha> --rules <file>`, never by editing that copy (`RULES-CHANGED`).

Unknown keys are refused (`RULES-INVALID`): a key the instrument does not read would be a promise nobody keeps.

## 2. `[[class]]` — the ordered classes

The classes are an ordered list. The first class whose `include` glob matches a file takes it; a file taken by one class is never seen by the next. A file no class takes is a refusal (`UNCLASSIFIED`, the file is named), so end the list with a class that takes everything that remains.

```toml
[[class]]
name = "go"                      # lowercase letters, digits, '.', '_', '-'; unique
include = ["**/*.go"]            # at least one glob, relative to the tree root
group = "directory"              # "directory" | "one" | "excluded"
test = "**/*_test.go"            # optional; splits a directory group into a production zone and a test zone
exclude = ["**/testdata/**"]     # optional; matched files leave this class for the next one
title = "…"                      # the heading of the zone; required when group is "one"
web_facing = false               # optional; see section 7
```

- `group = "directory"`: one zone per directory of the matched files. The zone is named by the directory path; with `test`, each directory gives a production zone and a test zone named `<directory> (test)`.
- `group = "one"`: one zone holding every matched file, named by `name`, with `title` as its heading.
- `group = "excluded"`: the files leave the perimeter. `init` prints each such class with its file count: an exclusion is declared, never silent.

Globs match the whole path from the tree root. `*` and `?` never cross a `/`. `**` matches any number of path components, and a `**/` that ends a component also matches none — `**/*.go` takes `main.go` too.

## 3. `[[pack]]` — the zone packs

One run reviews one pack. Every non-empty zone must stand in exactly one pack (`PACK-COVERAGE`); an empty zone may be listed. There is no pack balancer in step 1: the Tech Lead declares the packs. Section 11 says how to size them.

```toml
[[pack]]
name = "core"
zones = ["agentclient", "agentclient (test)", "contract", "contract (test)"]
web_facing = false               # optional; see section 7
```

## 4. `[[analyzer]]` and `[[baseline]]`

Declared and labelled as `analyzers.md` describes; the format is here.

```toml
[[analyzer]]
name = "gosec"                   # unique
argv = ["gosec", "-no-fail", "-quiet", "-exclude-generated", "-fmt", "json", "{dir}/..."]
version_argv = ["gosec", "-version"]
report = "json"                  # json | jsonl | sarif | text — a machine format, always

[[baseline]]
analyzer = "gosec"
rule = "G101"
path = "policy/audit.go"
line = 76                        # optional: only where one rule fires many times in one file
reason = "deny-reason constants, not credentials: see the type they initialise"
```

- `argv` runs as an argument list, never through a shell, with the working directory inside the state directory. `{dir}` is the root of the reviewed repository; `{pin}` is the pinned commit. `version_argv` resolves the same `{dir}` and `{pin}` placeholders as `argv`. The analyzer runs with `PATH=/usr/local/bin:/usr/bin:/bin` — nothing else is on the path; a hand-installed binary outside these directories is not found, and the refusal names the command.
- A `report = "text"` analyzer must print nothing when it is clean: any non-empty line of its report is a hit, and a baseline cannot silence it — a text line names no rule and no path to match.
- `reason` is mandatory on every baseline entry (`BASELINE-REASON`).
- With no `[[analyzer]]`, say why: `[analyzers]` with `none_declared_reason = "…"`. The two are exclusive (`ANALYZER-FORMAT`).

## 5. `[secrets]` — the secret scanner

The instrument carries no secret pattern. The scanner is declared here, and without it `close` and `export` refuse (`SECRET-SCANNER`): fail-closed. `probe` refuses the same way when it reaches the scanner check — the report of each analyzer it runs is scanned before it lands in `probe-reports/` — while a probe whose rules declare no analyzer has nothing to scan and completes without one.

```toml
[secrets]
argv = ["gitleaks", "dir", "--config", "{config}", "--redact", "--report-format", "json", "--report-path", "{report}", "--no-banner", "{dir}"]
version_argv = ["gitleaks", "version"]
config = "/path/outside/the/reviewed/tree/gitleaks.toml"
```

- `argv` holds `{dir}` and `{report}` exactly once each: the directory scanned and the JSON report the instrument reads. `{config}` may appear too.
- `config` is the scanner's own rule file, outside the reviewed tree; its hash enters the ledger.
- The report format of step 1 is gitleaks JSON: `report` may state `gitleaks-json` and nothing else.
- Declare the binary and the configuration the project's release gate pins. The instrument reads only the coordinates of a finding — file, line, rule — never a value. On a hit, the lines the finding flags are replaced by a marker naming the rule, the file and the line — the flagged value is never read and never copied, and it is the masked copy that enters the state directory.

The state directory stays secret-clean across a restore: `init --restore` accepts only an export in this instrument's format. The rules installed with the export must hash to the value the exported ledger records (`RULES-MISMATCH` — a rewritten `rules.toml` inside the export refuses the same way); a damaged or foreign set is refused before anything is installed (`EXPORT-INVALID`, `CHAIN-BROKEN`, `TOOL-DIGEST-MISMATCH`), and a refused restore installs nothing. Every export this instrument produced was scanned before it became final, at export time (`SECRET-UNMASKED`); restore runs no scan of its own. What restore verifies is the integrity of the set it accepts — the chain, the tool digest, the rules hash — not its provenance: nothing on restore distinguishes an export this instrument wrote from a set forged to be self-consistent by the same user, and such a set passes the gates by design — the same-user trust boundary of the state directory.

## 6. `[limits]` — resources, and the budget of a brief

```toml
[limits]
max_open = 4                     # cap on open runs
brief_tokens = 13000             # the total budget of one brief
cores = 8                        # the CPU budget; each run gets a slice of it
memory_gb = 16

[limits.security]                # optional: the total budget of one leg's brief, when it differs
brief_tokens = 31000
```

**The budget of a brief is a limit of the rules file, never a constant of the renderer.** The legs are five — `security`, `quality`, `design`, `docs`, `code` — and the total is `[limits] brief_tokens` (13,000 when the line is absent), or `[limits.<leg>] brief_tokens` for that leg. Above it the render refuses before a run is paid for (`BRIEF-OVER-BUDGET`). One input, one cap; the caps are the default split of the total, in tokens (UTF-8 bytes / 3.68):

| Input | Cap |
|---|---|
| The brief template, its scalars filled | 1,500 |
| The zone pack: file lists with line counts | 1,100 |
| The aspect — `security` measures 3,459; the other legs are below 1,200 | 3,000; `security` 3,500 |
| The situation matrix | 1,800 |
| The catalogue | 1,800 |
| The pass kinds | 500 |
| The report format | 600 |
| The findings format | 600 |
| The stack profiles of the pack | 700 |
| The register of decided items | 300 |
| The companion of the security leg, a web-facing pack only | 18,000 (measured 17,647) |
| **Sum** | **11,900** — `security` 12,400; a web-facing security pack 30,400 |

The first lever is the pack: a smaller pack shortens the zone list and the run. The second is the limit: raise it for one leg when the project needs it, as a web-facing security pack does. `max_open`, `cores` and `memory_gb` are required (`LIMITS-MISSING`).

## 7. `web_facing` — the classes the network reaches

Declare `web_facing = true` on a class whose zones are a surface the network reaches: an HTTP API, a browser-facing surface, authentication of humans, upload or download of files, a web service. A pack is web-facing when it holds a zone of such a class, or says so itself.

One consequence, and it is mechanical: the security leg's brief of a web-facing pack carries the full OWASP ASVS companion (`owasp-asvs-l2.md`). No leg and no renderer judges whether a pack is web-facing; the flag decides. For a project without such classes nothing changes. Declare the limit of that leg in the same edit: the companion is about 17,600 tokens.

## 8. `[prototype]` — optional

What `zones --format prototype` prints around the zones: `preamble` (a list of lines), `section_packages`, `section_other`. It exists so that the instrument reproduces an earlier zone list byte for byte.

## 9. What the rules file refuses

| Refusal | Where | Cause |
|---|---|---|
| `RULES-MISSING`, `RULES-INVALID` | any command | the file is not there, or is not valid TOML, or holds an unknown key or value |
| `RULES-DRAFT` | any command that loads a rules file (`init`, `zones --rules`, `diff --rules`) | a value is still `EDIT-ME`: the skeleton was written, edit it and repeat |
| `LIMITS-MISSING` | any command that loads a rules file (`init`, `zones --rules`, `diff --rules`) | `max_open`, `cores` or `memory_gb` is absent, or a limit has an unknown key |
| `BASELINE-REASON` | any command that loads a rules file (`init`, `zones --rules`, `diff --rules`) | a baseline entry without a reason, or naming an analyzer that is not declared |
| `ANALYZER-FORMAT` | any command that loads a rules file (`init`, `zones --rules`, `diff --rules`) | an analyzer with an unknown report format, or `[analyzers]` beside an `[[analyzer]]` |
| `UNCLASSIFIED` | `zones`, `init`, `diff` | a file no class takes |
| `PACK-COVERAGE` | `init`, `diff` | a non-empty zone in no pack, or in two |
| `RULES-CHANGED` | every ledger-opening command (shared) | the rules file differs from the ledger's and no `--rules` was given |
| `SECRET-SCANNER` | `close`, `probe`, `export` | no scanner is declared, it did not run, or the scanner config no longer hashes to the value the ledger recorded (the binding moved; re-run init) |
| `BRIEF-OVER-BUDGET` | `open` | the brief of a leg is over its budget |

## 10. The reference instance

A synthetic reference cascade: 102 files, 63 zones of which seven are empty, 31,536 lines — the exact synthetic figures of the instrument's own parity fixture, which ships in the repository's test fixtures; a synthetic tree carries no project's identity. The classes, the packs, the limits and the prototype below are those of the instrument's own parity fixture for this tree — with them `zones --format prototype` reproduces the prototype's zone list byte for byte. The fixture declares no analyzer and no scanner, because it serves the `zones` command; a real instance declares both, and the two tables at the end are that addition.

```toml
# gcw-cascade rules of the reference fixture — the transcription of
# gen-zones.sh (the per-zone coverage list of a synthetic reference cascade).
#
# Acceptance: `zones --format prototype` with this file reproduces
# zones.expected byte for byte. The tree, the names and the numbers are
# synthetic — the fixture must not carry any real project's identity — while
# the structural shape mirrors a real transcription: one production and one
# test zone per package (empty ones printed too), eight single-file-group
# zones. The prototype groups adjacent lines; the class list groups the
# whole file list; the two agree on this tree. Every string the prototype
# prints is read here from its source; the class order is the prototype's
# classify() order, first match wins.

[[class]]
name = "go"
include = ["**/*.go"]
group = "directory"
test = "**/*_test.go"
[[class]]
name = "specdocs"
include = ["docs/specs/**"]
group = "one"
title = "specifications — docs/specs"
[[class]]
name = "moduledocs"
include = ["docs/modules/**"]
group = "one"
title = "module notes — docs/modules"
[[class]]
name = "decisions"
include = ["docs/decisions/**"]
group = "one"
title = "decisions — docs/decisions"
[[class]]
name = "releasedocs"
include = ["docs/releases/**"]
group = "one"
title = "release notes — docs/releases"
[[class]]
name = "profiles"
include = ["docs/profiles/**"]
group = "one"
title = "profiles — docs/profiles"
[[class]]
name = "docs"
include = ["docs/**"]
group = "one"
title = "other documentation — docs/ (remaining)"
[[class]]
name = "rootdocs"
include = ["README.md", "INTEGRATION.md", "Makefile"]
group = "one"
title = "root documents and build entry — README.md INTEGRATION.md Makefile"
[[class]]
name = "scripts"
include = ["scripts/**"]
group = "one"
title = "build scripts — scripts/**"

# Every non-empty zone in exactly one pack. The packs are declared here
# by hand: there is no pack balancer in step 1. An empty zone may be listed.

[[pack]]
name = "core"
zones = [
  "svc00",
  "svc00 (test)",
  "svc01",
  "svc01 (test)",
  "svc02",
  "svc02 (test)",
  "svc03",
  "svc03 (test)",
  "svc04",
  "svc04 (test)",
  "svc05",
  "svc05 (test)",
  "svc06",
  "svc06 (test)",
  "svc07",
  "svc07 (test)",
  "svc08",
  "svc08 (test)",
  "svc09",
  "svc09 (test)",
  "svc10",
  "svc10 (test)",
  "svc11",
  "svc11 (test)",
  "svc12",
  "svc12 (test)",
  "svc13",
  "svc13 (test)",
  "svc14",
  "svc14 (test)",
  "svc15",
  "svc15 (test)",
  "svc16",
  "svc16 (test)",
  "svc17",
  "svc17 (test)",
]

[[pack]]
name = "internal"
zones = [
  "internal/mod0 (test)",
  "internal/mod1 (test)",
  "internal/mod2 (test)",
  "internal/mod3",
  "internal/mod4",
  "internal/mod5",
  "internal/mod6",
  "internal/mod6 (test)",
  "internal/mod7",
  "internal/mod7 (test)",
]

[[pack]]
name = "generated"
zones = [
  "ext/bind",
  "ext/bind (test)",
  "gen/src",
]

[[pack]]
name = "documents"
zones = [
  "decisions",
  "moduledocs",
  "profiles",
  "releasedocs",
  "rootdocs",
  "scripts",
  "specdocs",
]

[analyzers]
none_declared_reason = "parity fixture: the zones command runs no analyzer"

# No scanner is declared: a real project declares gitleaks in [secrets], and
# `close` refuses SECRET-SCANNER without one. The zones command needs none.

[limits]
max_open = 4
brief_tokens = 13000
cores = 2
memory_gb = 8

# What `zones --format prototype` prints around the zones: the prototype's
# lines below its two header lines (tree, commit, stamp).
[prototype]
preamble = [
  "# A zone is FULLY READ only when every file listed under it was read in full.",
  "# Production and test files of a package are separate zones.",
]
section_packages = "## Go packages"
section_other = "## Documents and infrastructure (non-Go)"


# The parity fixture stops at the tables above. A real instance adds the
# analyzer, the baseline and the secrets binding — the three tables a review
# runs on:

[[analyzer]]
name = "gosec"
argv = ["gosec", "-fmt", "json", "./..."]
version_argv = ["gosec", "-version"]
report = "json"

[[baseline]]
analyzer = "gosec"
rule = "G104"
path = "ext/bind/file0.go"
line = 42
reason = "accepted: audit errors are handled at the call site"

[secrets]
argv = [
  "gitleaks", "dir",
  "--config", "{config}",
  "--redact",
  "--report-format", "json",
  "--report-path", "{report}",
  "--no-banner",
  "{dir}",
]
version_argv = ["gitleaks", "version"]
config = "/etc/gcw-cascade/gitleaks.toml"
```

## 11. Sizing a pack

One run reads one pack, and the pack's zone list is an input of the brief (cap 1,100 tokens, about 4,000 bytes: a path and a line count per file). The packs of the fixture above group the tree by kind; a paid run wants them smaller. The pilot pack of the reference project is the three packages where its three severe defects lived, each with its tests — 36 files:

```toml
[[pack]]
name = "pilot"
zones = ["ownwire", "ownwire (test)", "dnsplugin", "dnsplugin (test)", "internal/framesched", "internal/framesched (test)"]
```

A zone stands in exactly one pack: declaring `pilot` means removing its six zones from `core` and `internal`.

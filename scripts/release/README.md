# scripts/release/ — Ф3 release pipeline infra (own-cluster CI, CR-033)

Gate contract: GWS proposal §3 as relayed in the TL brief (2026-11-24) —
8 contract steps mapped to steps 0-8 in the orchestrator, step 9 closes
with post-attach verification. Blocking gates: **step 4 secret-scan
BEFORE zip**, **step 6c the engine from the payload must plan an
install** and **step 7 digest rehearsal with negative tamper tests**.
Every step is fail-loud: any non-zero aborts the job before attach.

Status: **DRY-REGISTERED** (`.ci/release-pipeline.yml` has `trigger: off`).
Nothing triggers the job; attach defaults to dry-run; enabling happens only
after the TL E2E verdict.

Asset + manifest contract: **frozen `gcw.digest-manifest/1`** — normative
text `schemas/digest-manifest-v1.md`, machine contract
`schemas/digest-manifest.schema.json` (TL-accepted, 2026-11-24). The
producer tooling implements exactly that pair; divergence is a bug, never
a license to improvise.

## Files

| File | Role |
|---|---|
| `release_job.sh` | orchestrator, steps 0-9 (real) / 4F-8F (fixture) / `--self-test` |
| `prepare_payload.sh` | step 0: `git archive` of the pinned commit, cut to the ratified composition (`release-content.txt`), composition guards |
| `release-content.txt` | the zip composition allowlist (TL verdict 2026-11-24): hub + canon + templates + plugin manifests w/ private assets + schemas + models.yaml + tool-profiles.yaml + installer/; NO integrations/docs/tests/scripts/skills-canonical, NO legacy plugins/*/skills\|agents |
| `secret_scan.sh` | step 4 BLOCKING: pinned gitleaks, `--redact`, payload scope |
| `build_release_zip.py` | step 6a: deterministic zip — sorted entries, fixed mtime = commit time (`--source-date-epoch`/`GCW_SOURCE_DATE_EPOCH` for fixtures); double build == byte equality (VG-13) |
| `generate_digest_manifest.py` | step 6b: the `gcw.digest-manifest/1` document + `.sha256` sidecar; digests from the ENGINE IN THE PAYLOAD; canon pins + cr_count; generator stamp from the payload's `installer.lock.GENERATOR`; chain via `--chain-from`/`--chain-previous-tag` |
| `validate_digest_manifest.py` | manifest validator: schema layer (jsonschema, stdlib structural fallback) + contour layer (zip byte gate, sidecar agreement, guarded unpack, §1.3 field-by-field against the unpacked tree) |
| `rehearse_digest_contour.py` | the FULL rehearsal (build → clean leg → negatives N1 zip-flip / N2 digest-flip / N3 payload-flip) — the deep form of step 7 |
| `release_rehearsal.sh` | step 7 BLOCKING: clean leg via the validator + negative legs N1/N2 |
| `attach_release_assets.py` | steps 8-9: idempotent attach (retry/replace, draft-only guard), `--verify-only` |
| `payload_engine_check.py` | step 6c + step 9: unpacks the built zip and runs the engine FROM that payload — `install all --dry-run` for copilot/zcode/pi (hermetic targets, scrubbed env), `lock --check`, `verify`; fail-closed |
| `build_channel_packs.sh` | step 6d (sync-automation S2): build + validate BOTH channel packs from the pinned commit — its own `git archive` cut (the payload strips `plugins/*/skills` + `integrations/`, FC-7) built BY the engine in the cut (same-commit rule); offline, publishes nothing |
| `publish_channel_packs.py` | step 10 (sync-automation S2): rebuild-compare → FC-7 scans → publish + verify per channel, fail-loud `VERDICT[pack-zcode]/[pack-vscode]`; `--live` only under the job's `--attach-live` (P2), strictly after step 9 (P1); playbook in `runbook-channel-packs.md` |
| `runbook-channel-packs.md` | the channel-packs stage runbook: P1..P10 as execution order, the SY-08 failure playbook (two red legs = escalation) and the SY-07 re-sync note |
| `mirror_release.py` | CR-090 mirror leg (archcom 2026-12-29, ADR-0046): private predicate (K2) → snapshot+tag via `public_mirror.py sync` → release-content ⊆ snapshot → assets from the SNAPSHOT commit → `push`/ensure-draft/attach/mirror-verdicts/contour/flip in the credential-bearing phase, then the hub last mile (notify-hub dispatch + VERDICT[hub-train] on the marketplace entry; the train itself is step 10 publish_channel_packs.py); modes build\|publish\|full\|verify, exit 0/1/2; cluster phase-split per `.ci/mirror-pipeline.yml` |
| `release_assets.py` | shared producer library: engine-of-the-tree loading, manifest assembly, contour verification, deterministic zip, guarded unpack |
| `lib_release.sh`, `pins.env` | helpers + tool pins (single source of truth) |

## Digest discipline (single source of truth)

Component digests in the manifest are NEVER computed by producer code:
`release_assets.load_payload_engine()` imports `installer.index` (and
`installer.lock.GENERATOR` for the generator stamp) FROM the tree being
processed — the release zip's own engine, or the dev repo for fixtures
(loud NOTICE). The manifest digest is byte-equal to what `gcw.lock` pins
because the SAME engine code computed both (spec §2, §4 step 4).

The zip mtime epoch is resolved from the release commit's time and applied
through `time.gmtime` — release bytes do not depend on the machine TZ.

**Staging stays pristine.** The engine import runs with
`sys.dont_write_bytecode` (the producer CLIs run under `python3 -I`, which
ignores `PYTHONDONTWRITEBYTECODE` — the in-process flag is the switch that
holds), and the zip builder refuses a staging tree that carries
`__pycache__/` or `*.pyc`/`*.pyo`. Bytecode is build noise: a zip rebuilt
from a staging tree the engine was imported from would not be
byte-identical to the first build.

## Pins

- gitleaks **8.30.1**, tarball sha256 pinned in `pins.env`; bootstrap
  re-verifies the checksum and the cached binary digest EVERY run;
  `GITLEAKS_BIN` override is accepted only if its `version` matches the pin.
- python3 stdlib only inside the job (no pip installs); schema validation
  degrades to the stdlib structural validator with a NOTICE — CI
  (`make test`) runs the full jsonschema validator against the same frozen
  schema. bash 5.x.

## Shell hygiene (`lib_release.sh`)

- **Logs go to stderr, always.** A helper's stdout is a RESULT the caller
  captures with `$( )` (`bootstrap_gitleaks` returns the binary path). A
  log line printed to stdout inside such a helper corrupts the captured
  value — the cold-cache gitleaks bootstrap once returned a three-line
  "path" and the scanner gate failed with rc=127.
- `die` prints to stderr and exits 2 — the code travels through `$( )`.
- **Temp dirs**: `tmpdir_make VAR` creates a 0700 dir, registers it for
  cleanup and assigns its real (symlink-resolved) path to `VAR` in the
  caller's shell. Never call it as `VAR="$(tmpdir_make)"` — command
  substitution runs it in a subshell, the registration dies with that
  subshell and the EXIT trap cleans nothing.
- The lib owns the EXIT trap: a trap the script had set before sourcing
  runs AFTER the temp-dir cleanup (never silently dropped). A kill also
  cleans up — bash runs the EXIT trap on a fatal signal; INT/TERM/HUP
  traps are deliberately absent because bash would defer them until the
  foreground child exits (a killed gate would hang before cleaning).

## Installability gate (step 6c, repeated in step 9)

The digest contour proves BYTES — schema, zip sha256, sidecar agreement,
component digests recomputed by the released engine. It never starts the
engine's install path, so a zip whose engine cannot plan an install from
its own tree passes the contour and is still unusable. `release_job.sh`
therefore runs `payload_engine_check.py --zip <tag>.zip` as a BLOCKING
gate right after the build (nothing attaches if it fails) and again in
step 9 next to the contour re-verification of the attached bytes.

The gate unpacks the zip with the shared §5 guards into a temp dir and
runs `python -m installer` FROM the unpacked tree (child flags `-B -E -s`,
never `-I` — since 3.11 it implies `-P` and the payload package would not
resolve):

1. provenance — `import installer` resolves to the unpacked tree;
2. `install all --dry-run` for `copilot` (`--home`), `zcode` (`--home`) and
   `pi` (`--agents-dir` / `--agent-dir`), all against a temp `--state-root`
   and a scrubbed environment (`HOME` is a temp dir; no profile or `GCW_*`
   variable leaks in from the job) — the operator's real profile is never
   read or written;
3. `lock --check` and `verify` — VG-01..VG-13 always; `lock --check` and
   VG-14 only when the composition ships a committed `gcw.lock`. The
   ratified composition does not, so both are reported **N/A with the
   reason** (the payload's lock-equivalent is the digest manifest the
   contour verifies; repo-level VG-14 is step 5) — never a silent skip,
   never a structural red.

Every leg must exit 0; a failing leg's output tail goes to stderr.
Fixture mode skips the gate BY DESIGN (a fixture payload carries no
engine package) and says so.

**History — issue #113 (fixed in v0.46.0).** The engine used to import
modules outside the release composition (`installer/profiles/_legacy.py`
pulling `manage_customizations`, `install_zcode` and the pi bridge), so
the three `install --dry-run` legs failed with `ModuleNotFoundError:
manage_customizations` while provenance and `verify` stayed green. Since
the profile translations were ported into `installer/` (commit
`a30637dc`), the payload ships everything the engine imports and all
three legs are expected GREEN; a red leg is a REAL failure and still
blocks the attach — never bypassed, skipped or downgraded to a warning.
The gate is pinned by `tests/test_release_producer_hardening.py`
(`test_real_payload_engine_is_installable` runs it on a payload cut from
HEAD exactly as the pipeline cuts it) and by
`tests/test_engine_translations.py` (structurally: no `installer/**`
module may import the legacy paths, manipulate `sys.path` or reach
through `profiles._legacy`).

## Release-object ownership (hard rule)

The release OBJECT is created by GWS (CR-009/CR-020 monopoly). This job
NEVER creates releases — `attach_release_assets.py` attaches the three
assets to an existing draft; a published release refuses attach unless
`--rerun` is passed explicitly.

## The frozen manifest (shape)

```json
{
  "format": "gcw.digest-manifest/1",
  "tag": "v0.44.0",
  "created_at": "2026-11-24T12:00:00Z",
  "repo_commit": "<40-hex>",
  "digest_algorithm": "sha256-tree-v1",
  "generator": {"name": "gcw-installer", "version": "1.0.0"},
  "artifacts": {"zip": "v0.44.0.zip", "zip_sha256": "<64-hex>"},
  "coverage": {"skills": 131, "agents": 46, "instructions": 34, "prompts": 9, "plugins": 21},
  "canon": {"registry_sha256": "<64-hex>", "manifest_sha256": "<64-hex>", "cr_count": 50, "updated": "..."},
  "components": [{"kind": "skill", "id": "shadow-sync", "version": "1.1.0",
                   "digest": "sha256:<64-hex>", "source_path": "skills/shadow-sync",
                   "carrier": "skills/shadow-sync"}],
  "chain": {"previous_tag": null, "previous_manifest_sha256": null}
}
```

`chain` fills from the PREVIOUS release manifest (`--chain-from <file>` or
`--chain-previous-tag <tag>` via REST/Bearer); nulls on the first asset
release. Both the build wrapper (`build_release_assets.sh`) and the
orchestrator (`release_job.sh`) accept `--chain-from`, `--chain-previous-tag`
and `--chain-repo` and forward them to `generate_digest_manifest.py`; they
are validated up-front (missing file, malformed tag, `OWNER/NAME` shape)
before anything is built. Rules (kind `rule`) never appear in `components[]` — they ride
the canon block (К-3).

## Fixture test (publishes nothing)

```bash
mkdir -p /tmp/gcw-f3-fixture/payload/{canon,skills}
cp canon/registry.md canon/manifest.json /tmp/gcw-f3-fixture/payload/canon/
cp -r skills/first-skill /tmp/gcw-f3-fixture/payload/skills/
bash scripts/release/release_job.sh --fixture /tmp/gcw-f3-fixture/payload \
  --tag v0.0.0-fixture --commit 0000000000000000000000000000000000000000
```

The fixture payload MUST carry `canon/registry.md` + `canon/manifest.json`
(a release without its canon epoch is not shippable — spec §1). Fixture
mode runs scan → build (pinned epoch; the commit is not a real git object)
→ rehearsal (with negative tamper legs) → attach PLAN ONLY (network
hard-disabled), skipping repo gates 0-3,5 BY DESIGN with explicit notice.
The channel-packs step 10 is ABSENT in fixture mode BY DESIGN — a fixture
publishes NOTHING (P2).

## Token handling

`GCW_RELEASE_TOKEN` > `GH_TOKEN` > `GITHUB_TOKEN` (spec §6; attach keeps
`GH_TOKEN_FILE`), Bearer scheme (CR-007), never printed or logged;
gitleaks findings are always `--redact`ed.

Prod runs MUST set `GCW_RELEASE_TOKEN` explicitly in the runner env
(profile-injected `GH_TOKEN` values may carry a different org scope);
the token scope decides the 404-ghost behaviour on fine-grained PATs.

The chain fetch (`--chain-previous-tag` without `--chain-from`) resolves
the token in that order and then falls back to the credential store
(`GH_TOKEN_FILE`, default `~/.secrets/gh_token` — the store the attach
step reads). Its transport is the API asset URL, never
`browser_download_url` (which 404s on a private repo even with a token):

1. release lookup — Bearer;
2. `GET /repos/{repo}/releases/assets/{id}` with
   `Accept: application/octet-stream` — Bearer, the API answers `302`;
3. the signed URL from the `Location` — **anonymously**.

The Bearer token is attached to API-host requests only: urllib's default
redirect handler would forward it to the redirect target, so redirects
are never followed implicitly (`release_assets._NoRedirect`). The fetched
bytes must match the asset's `digest` (when GitHub publishes one) and be
the `gcw.digest-manifest/1` document of that very tag.

# secrets_boundary — literal masking core (GCW secrets boundary, wave-1)

Literal secret masking for outgoing agent texts (owner directive 24.11,
archcommittee contract 2026-12-04 §4). Values registered from process env,
well-known credential files, or injected at runtime are replaced verbatim
with the single token `[MASKED]`. A companion detector finds *derived*
leak forms (base64/hex/JSON-escaped/line-split) without ever mutating text.

**Intended for**: post-factum masking at write time (compliance-ring
transcripts, logs). The live agent output channel is a separate boundary
workstream (vesma B1); this package does not sit in that channel.

## Interface (pinned — integration depends on it)

```python
from secrets_boundary import build_registry

registry = build_registry()                 # env + credential files, best-effort
registry.add_value(canary, "ring-canary")   # runtime injection (ring canary)
result = registry.mask(text)                # -> MaskResult(text, replacements, hits)
forms = detect_forms(text, registry)        # -> [(kind, start, end)]
```

- `MaskResult.hits` is a list of `(source_label, count)` tuples; the source
  label is never embedded into the masked text.
- `mask` is a pure function: literal whole-value replacement only, no
  heuristics, no side effects. Values shorter than 8 chars are never
  registered. When one value contains another, the longest wins.
- `detect_forms` is read-only detection (issue #105 class): kinds are
  `literal`, `whitespace-split`, `json-escape`, `concat-split`, `base64`,
  `hex`, `vendor-prefixed`. Spans refer to the original text.

## What reaches disk

Only a fingerprint sidecar: `sha256` 16-hex prefix + source label + value
length + record `kind` + `first_seen`/`last_seen` ISO dates (UTC) per
registered value (and per encoded form of it — see "Derived forms"
below), at
`~/.local/state/gcw/secrets-boundary/fingerprints.json`
(mode `0600`, atomic writes, merged across builds). Values and reversible
derivatives never touch disk. Optional `config.json` next to it:
`{"vendor_prefixes": ["sk-", "Bearer "]}` (best-effort, optional).

**Rotation hygiene (v2, safe to cron).** The store is merge-only —
`build` never deletes — so fingerprints of rotated secrets would
otherwise live forever and produce hits after every rotation
(incident #103 class). Since v2 every record carries two stamps:
`first_seen` (earliest date the record key was observed; informational,
merges keep the earliest) and `last_seen` (the build date that last
re-registered the value). Every build re-registers all still-current
values, so **a live value of ANY age keeps a fresh `last_seen`**, while
a rotated value stops being re-registered and ages out. `purge` cuts on
`last_seen` — never on `first_seen` — which makes it rotation-safe:

```bash
PYTHONPATH=scripts python3 -m secrets_boundary purge [--older-than 30]
```

`purge` drops records last confirmed by a build more than N days ago
(default 30), prints a JSON count report, keeps the 0600 + atomic-write
discipline, and rewrites the file only when something was actually
removed. Report semantics: `removed` — records whose `last_seen` is
older than the cutoff (treated as rotated); `retained` — records with a
valid `last_seen` inside the window (live values); `retained_unknown_age`
— records without a well-formed `last_seen` (pre-v2 stores, carried-over
ghosts whose value was not re-registered): **retained, never guessed** —
re-run `build` once and any still-current value gains fresh stamps.
One cadence rule: the store only knows values from the last build, so
run `build` at least as often as the purge window — a purge can then
never remove a live value, and the next build restores anything a
long-stale store lost. The argv-shield cache refreshes from the sidecar
within its normal TTL (≤ 300 s), so a purge takes full effect on
matching within that window.

**Derived forms in the sidecar (v2).** For every registered value the
build also fingerprints its standard-alphabet base64 (raw/unpadded,
urlsafe) and hex (lower/upper) encodings, labelled with `kind`:
`literal` / `base64` / `hex`. Only the fingerprints are stored — never
the encoded forms themselves. These are what the argv shield's
opt-in derived matching (default on in v2, `GCW_ARGV_SHIELD_DERIVED=0`
to disable) looks up; false-positive measurements are documented there.

**The fingerprint store is NOT a password vault.** A 64-bit sha256 prefix
is dictionary-attackable for low-entropy values — treat the sidecar as
sensitive material. Do not back it up, sync it, or copy it off-machine.
Accepted risk (documented residual): OS-keyring secrets (e.g. oauth
credentials stored via the session keyring) are NOT harvested into the
registry — they never appear in the scanned credential files.

## CLI

```bash
PYTHONPATH=scripts python3 -m secrets_boundary build     # counts only, values never printed
PYTHONPATH=scripts python3 -m secrets_boundary selftest  # synthetic in-memory checks
PYTHONPATH=scripts python3 -m secrets_boundary purge [--older-than DAYS]  # rotation hygiene
```

## Source selection

- env: names matching
  `(?i)(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|PASSPHRASE|CRED$|PAT$)`
  plus a fixed well-known list; path-like suffixes (`_PATH`, `_FILE`,
  `_CREDENTIALS`, ...) are denied; ≥8-char values only.
  IMPORTANT (host convention 2026-12-29): env copies of long-lived
  credentials go stale after rotation — the measured incident dump
  carried 13 env values, NONE of them live. The env surface is a
  detection net, not the source of truth; the per-file directory below
  is what the store must reflect after every rotation. The canonical
  hygiene rule (proposed to canon, owner-surface): session/user
  environments should not carry live credentials at all — keep them in
  per-tool files and load per tool.
- `~/.secrets` (single-credential-per-file directory, `SECRETS_DIR`):
  the stripped file content is registered WHOLE (a bot token like
  `123:ABC` must fingerprint whole, not split on `:`), multi-line files
  additionally yield JSON leaves or `KEY=VALUE` lines; `.pub` files and
  blobs over 64 KiB are skipped; the directory is optional (absence is
  silence). Rebuild the store after credential changes — rotation moves
  the live value into these files, and an env-built store would protect
  dead copies.
- credential files (fixed list, best-effort): zcode credentials/provider
  config, `~/.netrc`, `~/.git-credentials`, gh hosts, aws/gcloud/azure
  configs, doctl, kubeconfig (JSON string leaves with credential-ish keys
  or long bare tokens, netrc fields, git-credential passwords), private
  ssh keys `~/.ssh/id_*` (each PEM body line registered literally).
  Unparseable files never abort a build — they are counted in
  `registry.stats["parse_failures"]`.

## Known limitations

- Masking is literal only: reformatted/derived forms must go through
  `detect_forms` (detection, not masking).
- `detect_forms` cost scales linearly with values x variants; at large
  registry sizes budget the call accordingly (masking stays the cheap pass).
- git-credential *usernames* and netrc *machine* names are deliberately not
  registered (identifiers that legitimately appear in normal output).
- The long-token fallback (whitespace-free values of 20+ chars inside
  credential files) may register non-secrets — over-masking is the accepted
  fail-safe direction.
- No unicode normalization: NFC/NFD differences count as different values.

## Tests

```bash
python3 -m pytest tests/test_secrets_boundary.py
```

Synthetic fixtures only — no real credential values are ever used in tests.

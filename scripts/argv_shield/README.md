# argv_shield — keep registered secrets out of process argv (wave-2)

Incident #103 class: a provider API key passed as a command-line argument
is readable by any process of the same UID through `/proc/<pid>/cmdline`
for the whole lifetime of the process. This package closes that class in
two directions:

* **detection** — `sweep` scans the argv and (as of v2) the environ of
  every same-UID process and reports matches against the wave-1
  fingerprint registry;
* **prevention** — a pre-spawn check (`check_argv` / the `check` hook)
  plus opt-in shell wrappers for `podman` and `distrobox` that inspect
  argv before the process ever starts.

Matching works on the wave-1 fingerprint store only (`secrets_boundary`,
sha256 16-hex prefixes + source labels + value lengths + record kinds +
first_seen dates, mode 0600). A value is structurally absent from every
output and every disk artifact of this package: reports carry PIDs, comm
names, argv positions, source labels and counters — never the matched
text. Match kinds:

* `literal` — a whole argv token equals a registered value;
* `key-value` — a `NAME=value` / `--opt=value` composed token whose part
  after the first `=` equals a registered value (the
  `podman run -e KEY=value` form of incident #103);
* `base64` / `hex` and `key-value-base64` / `key-value-hex` — the token
  (or the composition's value part) equals the standard-alphabet
  base64 (raw/unpadded, urlsafe) or hex (lower/upper) encoding of a
  registered value. The wave-1 build computes those fingerprints at
  registry-build time; the shield still holds no values.

All kinds are matched by hash equality against a 64-bit sha256 prefix —
negligible false-positive rate (a collision would warn, never reveal).
`base64`/`hex` strings do occur as *legitimate* argv on some workloads,
so derived matching is controllable:

* default **on** (v2): the measured false-positive rate on the clean
  corpus is 0 — 770 live `/proc` argv tokens of this machine plus 791
  synthetic benign tokens (uuids, md5/sha1/sha256 fragments, docker
  refs, base64 blobs) against 138 derived forms of 40 synthetic secrets,
  zero intersections, zero 64-bit prefix collisions;
* `GCW_ARGV_SHIELD_DERIVED=0` (or `--no-derived` on `check`/`sweep`)
  disables it; `=1` / `--derived` re-enables. A derived false hit is a
  spurious WARN (or a strict-mode refusal), never a value leak.

## v2: the environ surface

Every same-UID process exposes `/proc/<pid>/environ` (NUL-separated
`KEY=value` entries) the same way it exposes `cmdline` — a secret that
lives in the environment of any process is readable by everything of
the same UID. The sweep (on by default) matches environ entries with
the same index: a `KEY=value` entry whose part after `=` equals a
registered value is reported as a hit with `surface=environ` and match
kind `key-value` (an entry without `=` matching whole → `literal`).
Hits never carry the value; the report adds `environ_checked` /
`environ_unreadable` counters.

`--no-env` restricts the sweep to argv (the wave-2 behaviour).

Measured on the reference workstation (746 pids seen, 333 same-UID
scanned, 6308 environ entries): argv-only ~11–16 ms, argv+environ
~26–28 ms — the pinned budget is **< 250 ms** on 750 pids
(`test_sweep_environ_budget_under_250ms_on_750_pids`), with an order of
magnitude of headroom, so environ needs no stratification: it is always
on, `--no-env` is the escape hatch.

## Requirements

The shield reads; it never builds the registry implicitly. Build the
wave-1 store once (and after credential changes):

```bash
PYTHONPATH=scripts python3 -m secrets_boundary build
# or the shield's explicit rebuild (slower, also refreshes the cache):
PYTHONPATH=scripts python3 -m argv_shield rebuild
```

Without a store every command exits 2 with an explanatory message.

## Interface

Python (pinned):

```python
from argv_shield import check_argv, load_index, sweep_proc

hits = check_argv(["podman", "run", "-e", "K=v", "img"])  # -> [ArgHit(index, label, match)]
load = load_index()                                       # TTL metadata cache
report = sweep_proc(load.index)                           # argv + environ sweep
report = sweep_proc(load.index, include_environ=False)    # argv only (wave-2 mode)
```

CLI (exit codes **0** clean / **1** matches found / **2** error — cron
and wrapper friendly):

```bash
PYTHONPATH=scripts python3 -m argv_shield sweep [--json] [--no-env] [--derived|--no-derived]
PYTHONPATH=scripts python3 -m argv_shield check [--json] [--derived|--no-derived] [--] ARGS...
PYTHONPATH=scripts python3 -m argv_shield rebuild
# direct-file mode (no PYTHONPATH needed; used by the shell hook and cron):
python3 -I scripts/argv_shield/__main__.py check -- ARGS...
```

`check` prints its human report to stderr; `--json` prints JSON to
stdout. Store rotation hygiene lives in the store owner's CLI:
`python3 -m secrets_boundary purge [--older-than DAYS]` (default 30) —
see the wave-1 README.

### Registry cache (speed)

The pre-spawn hook must stay under 100 ms per call, so the registry is
served from a metadata cache at
`~/.local/state/gcw/argv-shield/fingerprints-cache.json` (mode 0600,
atomic writes, fingerprints + labels + lengths only — same sensitivity
class as the wave-1 sidecar):

* cache fresh (age ≤ `GCW_ARGV_SHIELD_TTL`, default 300 s) → served
  as-is, the source sidecar is not even stat'ed (fast path);
* cache stale/invalid/corrupt/missing → re-read the sidecar, rewrite
  the cache;
* sidecar missing → exit 2; rebuilding is explicit (`rebuild`), never an
  implicit heavy step inside a guarded command.

Measured on the reference workstation: ~40–50 ms end-to-end per guarded
call (interpreter startup dominates); the in-process check itself is
~1 ms. The pinned test budget is 100 ms.

## Opt-in shell wrappers (manual, nothing auto-installed)

No rc file is touched. To guard a shell, source the file by hand:

```bash
source /path/to/GCW/scripts/argv_shield/shell/argv_shield.sh
```

This shadows `podman` and `distrobox` with functions that pre-check
`"$@"` before running the real binary:

* default **WARN**: report the matching argv positions/labels on stderr
  and run the command anyway;
* `export GCW_ARGV_SHIELD=strict`: **refuse** to run (exit 1) until the
  secret is removed from the command line;
* hook failure (broken/missing store): WARN runs unchecked with a
  loud warning; strict refuses — strict is fail-closed on both matches
  and infrastructure errors;
* `argv_shield_sweep` / `argv_shield_rebuild` convenience functions.

## Cron example (detection)

```cron
# every 5 minutes; both exit 1 (matches) and exit 2 (errors) yield cron mail
*/5 * * * * /usr/bin/python3 -I /path/to/GCW/scripts/argv_shield/__main__.py sweep >> $HOME/.local/state/gcw/argv-shield/sweep.log 2>&1
```

The sweep only reads the store (no build), so the sparse cron
environment is fine. A cron-visible exit 2 usually means the store is
missing — run `rebuild` interactively.

## What this does NOT close

* **Already-running processes.** argv of a running process stays
  readable until it exits; the shield detects it (sweep), removing the
  exposure — restart — is on the operator.
* **Wrapper bypass.** Function shadowing guards only shells where the
  wrapper is sourced: non-interactive shells, scripts, and direct
  binary calls (`/usr/bin/podman`, `command podman`) go around it by
  construction. The sweep is the net for those.
* **Rotation/revocation of already-exposed keys** — operator duty. The
  sweep keeps flagging a process until it is restarted.
* **Root and other-UID readers.** The sweep covers the scanning UID
  only; a root process (or a kernel-level reader) sees everything
  regardless.
* **Fragments, prefixes and split forms.** Still not matched by argv
  (a fingerprint cannot confirm a fragment without storing values).
  Base64/hex encodings ARE matched as of v2 (derived records, see
  above, on by default with `GCW_ARGV_SHIELD_DERIVED=0` as the off
  switch); other derived forms remain `detect_forms` (wave-1) territory,
  on text the caller already owns.
* **Environ is exec-time and live-only.** `/proc/<pid>/environ` reflects
  the environment AT EXEC TIME: a `setenv` the process performed later
  is invisible, so a clean environ read is not proof the process holds
  no secret now. Kernel threads and zombies have an empty environ;
  processes with a dropped `dumpable` flag deny the read (counted in
  `environ_unreadable`, never fatal). The sweeper's own pid is excluded
  from both surfaces.
* **The /proc race.** A short-lived process can exit between sweeps;
  cron cadence is a control, not a guarantee.
* **Stale-cache window.** After the sidecar changes (rotation, purge),
  a fresh cache keeps serving the previous fingerprint set for up to
  `GCW_ARGV_SHIELD_TTL` (default 300 s). That only delays matching
  changes; revoking exposed keys is separate.
* **Stale fingerprints after rotation.** The store is merge-only, so a
  rotated secret's fingerprints stay until explicitly removed — run
  `python3 -m secrets_boundary purge --older-than 30` (cron-safe: it
  cuts on `last_seen`, which every `build` refreshes for still-current
  values, so live values of any age survive; see the wave-1 README).
* **Mixed v1/v2 installs on one machine.** The v2 sidecar carries
  derived (base64/hex) fingerprints; a v1 shield reading it ignores the
  kind labels and matches those fingerprints as LITERAL candidates —
  with no off switch (and it rejects/rewrites the v2 cache). Upgrade
  every shield copy on the machine in the same wave; do not mix v1
  readers with a v2 store.
* **Non-UTF-8 env values.** `/proc` bytes are canonicalized with
  `errors="replace"`; a value harvested from the process environment
  containing invalid UTF-8 fingerprints differently on the build side
  (surrogate-escape → `?`) than on the sweep side (`U+FFFD`), so such
  values are NOT detected on the argv/environ surfaces. Values sourced
  from credential files (decoded with the same `replace` handler) and
  any valid-UTF-8 value are unaffected; masking of text the caller
  already owns is unaffected.
* **Fingerprint-store sensitivity** (inherited from wave-1): a 64-bit
  sha256 prefix is dictionary-attackable for low-entropy values — and
  that now includes the derived base64/hex form fingerprints. Treat
  both the sidecar and the shield cache as sensitive: mode 0600, do not
  back them up, sync them, or copy them off-machine.

## Tests

```bash
python3 -m pytest tests/test_argv_shield.py
python3 -m pytest tests/test_secrets_boundary.py   # wave-1 stays green
```

Synthetic fixtures only — no real credential values are ever used in
tests, and the tests assert that no value reaches stdout, stderr, or
disk.

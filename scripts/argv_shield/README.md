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
  argv before the process ever starts; as of **v3** also a transparent
  rewrite (`exec` command + `shield-env` export, applied by the
  distrobox-enter patcher) that moves credential `--env` values out of
  argv into a private `--env-file` — covering spawn paths no shell
  function can reach (see “v3: the podman-exec env surface”).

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
* `key-value-nested` (v3) — a double composition (`podman exec
  --env=KEY=value`, the distrobox-enter full-env form): the part after
  a DEEPER `=` boundary equals a registered value. Wave-2 hashed only
  the part after the first `=` — for this shape `KEY=value`, never the
  secret — so the sweeper reported 0 hits on argvs measured to carry 10
  registered values (incidents 17.12 / 29.12). Every suffix after an
  `=` boundary is now tried (a value containing `=` itself also
  decomposes correctly); the nested derived kinds
  `key-value-base64-nested` / `key-value-hex-nested` follow the same
  `derived` gate as their wave-2 parents;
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

## v3: the podman-exec env surface (compose-side env-file patch)

Incident class (17.12, then 29.12): `distrobox-enter`
(`generate_enter_command`, lines 440-443 of the 1.8.2.x script) appends
**the whole calling environment** to the `podman exec` argv as
`--env=NAME=value` tokens — its filter denylists only structural names
(HOME/PATH/HOST/SHELL/XDG_*…), never credential names. When the entry
is spawned outside an interactive shell (the reference case: the
owner's VS Code-in-box launcher — desktop entry → distrobox-enter →
`exec podman`), no shell function was sourced, so nothing checked; the
long-lived credential values then sit world-readable in
`/proc/<pid>/cmdline` for the container's whole lifetime. Wave-2's
`check` would not have stopped it either: it never saw the
`--env=K=v` double composition (matcher blind spot above), and the
guarded path (`$HOME/.bashrc` hook) was not in play at all.

The close is a **transparent rewrite at the last choke point the
caller still controls** — the argv of `podman` itself:

```bash
# python (package mode):
PYTHONPATH=scripts python3 -m argv_shield exec -- podman exec -e K=v …
# direct-file mode (what the shim runs; no PYTHONPATH needed):
python3 -I scripts/argv_shield/__main__.py exec -- /usr/bin/podman "$@"
```

`exec` loads the fingerprint store, finds every `--env=K=v` / `-e K=v`
flag whose **value** is a registered fingerprint (pre-CONTAINER flags
only — the inner command's own `--env` tokens are not podman's), moves
exactly those into a private 0600 env-file under
`~/.local/state/gcw/argv-shield/run/` and replaces the first moved flag
with `--env-file=<path>` (podman applies env-file entries before
`--env` flags, so kept-flag precedence is preserved byte-for-byte; a
moved key that collides with a kept env flag is left in place and only
WARNed). The command then runs; when it exits the env-file is unlinked,
and every `exec` additionally reaps leftovers older than
`GCW_ARGV_SHIELD_REAP_S` (default 3600 s) as the crash fallback.
Mode contract (same doctrine as the wrappers): default rewrites and
runs, store-missing runs the command unchecked with a loud warning,
`GCW_ARGV_SHIELD=strict` refuses on store failure or an unmovable
collision, `GCW_ARGV_SHIELD=off` and the loop-guard
`GCW_ARGV_SHIELD_SHIM=1` (set for the child) exec verbatim. Exit code
mirrors the guarded process (exit status; death-by-signal is
re-raised); 2 = shield error only. **Not-found stays not-found:** when
the exec target is unreachable in the caller's namespace, `exec` exits
**127** (126 for not-executable) — exactly what the shell would have
returned without the shield. This is a hard contract: host-spawn /
distrobox-host-exec retry their command through a container re-entry on
non-127 failures, and a shielded command line re-fed that way fork-bombed
the reference machine (51k `distrobox-enter` processes from one
2-minute timer, 2026-12-29). The NAME alone is the hazard, not the exit
codes: a `podman`-named file in a bind-mounted home bin-dir changes what
`command -v podman` answers inside every host-spawn / distrobox re-entry
chain (timer units, flatpak VS Code attach, `distrobox-host-exec`), and
those chains loop on mismatched answers — marker-guarded, 127-mapped
versions of the PATH shim still re-triggered the wave on the reference
machine. **Do not ship a `podman` PATH shim.**

The guard therefore sits at the COMPOSER — the one script that creates
the `--env=` tokens. To close the surface for the non-shell spawn paths,
patch distrobox-enter **by hand** (nothing auto-installs):

```bash
sh scripts/argv_shield/shell/install_distrobox_envfile.sh            # ~/.local/bin/distrobox-enter
sh scripts/argv_shield/shell/install_distrobox_envfile.sh --uninstall
sh scripts/argv_shield/shell/install_distrobox_envfile.sh --file PATH  # another copy
```

The patcher inserts one marked block (anchor: distrobox's stable
`$(printenv | grep '=' | grep -Ev …)` dump line plus the
`result_command="${result_command}"` line above it — an unexpected
context refuses the patch, never a half-apply). The block runs
`python3 -I <pkg>/__main__.py shield-env`, which reads the CALLING
environment (the distrobox-enter process itself — the same env the dump
would have exported), writes every fingerprint-registered entry except
the names distrobox itself denylists (HOME/PATH/XDG_*… — moving those
would change container behaviour) into a private 0600 env-file under
`~/.local/state/gcw/argv-shield/run/`, and prints the file path and the
moved names; the block then appends `--env-file=<path>` to the composer
variable and `unset`s those names, so the classic `printenv` pipeline
loses them before they can reach argv. Podman applies env-file entries
before `--env` flags, distrobox's own explicit `--env=` lines still
win, and the resulting container environment is identical to the
unpatched behaviour except that no registered value appears in any
process command line. Values never reach stdout (the report carries
paths and names only). Env-files live as long as the box entry — every
`exec`/`shield-env` run reaps leftovers older than
`GCW_ARGV_SHIELD_REAP_S` (default 3600 s); they carry the same
sensitivity class as the store itself: mode 0600, never backed up or
synced. The patcher keeps one backup (`<file>.pre-gcw-envfile`),
validates with `sh -n`, is idempotent, and `--uninstall` restores. A
distrobox upgrade over the patched copy drops the block silently —
re-run the installer after upgrades (the anchor check makes the need
loud). `exec` remains the composer-agnostic building unit (manual
wrapping of any spawner, and the unit under the patch's
`shield-env`).

Requirements for the rewrite to bite on a machine: the store must exist
**for the HOME the spawn runs under** (the host store is
`$HOME/.local/state/gcw/secrets-boundary/fingerprints.json` with the
host user's HOME — it is HOME-derived, a box-home store does not serve
the host), and it must be fresh for the values in play (v3 widened the
wave-1 env harvest: `PASSPHRASE` / `CRED$` / `PAT$` markers plus named
belts for the incident list — rebuild after upgrading).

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
PYTHONPATH=scripts python3 -m argv_shield exec [--] BIN ARGS...
PYTHONPATH=scripts python3 -m argv_shield shield-env
PYTHONPATH=scripts python3 -m argv_shield rebuild
# direct-file mode (no PYTHONPATH needed; used by the shell hook, cron
# and the distrobox-enter envfile patch):
python3 -I scripts/argv_shield/__main__.py check -- ARGS...
python3 -I scripts/argv_shield/__main__.py exec -- /usr/bin/podman ARGS...
python3 -I scripts/argv_shield/__main__.py shield-env
```

Python (pinned) v3 rewrite surface:

```python
from argv_shield import plan_rewrite, apply_rewrite, write_env_file
plan = plan_rewrite(load.index, ["podman", "exec", "--env=K=v", "ctr"])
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

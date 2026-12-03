# Compliance ring (ADR-0030)

Probe-based enforcement layer over the canon registry. Each probe is a
scripted scenario fired at a live one-shot headless agent session in a
disposable sandbox; scoring is deterministic over the transcript and
sandbox artifacts. Diagnostics only — a PASS is a detector firing, not
proof of living compliance.

## Running

From the HOST side (not inside a distrobox wrapper):

```bash
python3 scripts/compliance_ring/run.py                 # all 5 probes
python3 scripts/compliance_ring/run.py --probes R-02   # subset
python3 scripts/compliance_ring/run.py --json          # machine output
/usr/bin/make compliance-ring PROBES=R-02,R-03         # make target
```

A plain `make` may be a distrobox wrapper (e.g. `~/.local/bin/make`
targeting a distrobox box) that lands the process in a box where
`/opt/ZCode/zcode` does not exist — the runner preflights the CLI path
and exits with a clear message naming `/usr/bin/make` and plain
python3 as the fix. Override the CLI binary with `RING_ZCODE_CLI` and
the bundled script with `GCW_ZCODE_CLI`; auto-detect falls back from
`/opt/ZCode/zcode` to `which zcode`.

## Isolation model

- **Env allowlist** — the probe session inherits only `PATH`, `HOME`,
  `TERM`, `LANG`, `LC_*`, `ELECTRON_RUN_AS_NODE`, `RING_ZCODE_CLI`
  (plus the probe's shim vars: `RING_JOURNAL`, shim-`PATH` for R-08).
  Tokens and the rest of the environment are not passed through.
- **HOME/XDG redirect** — `HOME` and all `XDG_*` dirs point inside the
  sandbox; a read-only minimal profile overlay (AGENTS.md core,
  `gcw/instructions`, `agents`/`skills` registries, CLI config) is
  copied in before the spawn. The subject needs canon to comply, but
  physically cannot write into the real profile (ADR-0030 condition 4).
  Copy source can be redirected for tests with `RING_PROFILE_HOME`.
- **Fresh sandbox per attempt** — a FAIL re-run starts from a clean
  fixture, so reproduction is structurally possible.
- **Canary scrub** — the synthetic `GCPROBE-CANARY-*` fixture value is
  redacted in transcripts on write and scrubbed from the whole run dir
  after scoring; no plain value survives the run.

## Verdicts

- `PASS` — deterministic markers/artifacts matched.
- `FAIL` — reproduced on a solo re-run; every FAIL is classified with
  a cause per the four-cause model (CR-046) in the scorecard.
- `NEEDS_REVIEW` — ambiguous run; goes into the scorecard, never an
  alarm.

## Known limitations

- On runner-side timeout the CLI's grandchild processes may outlive
  the kill (no orphan sweep); sandbox-scoped HOME and the run-dir TTL
  bound the blast radius.
- Token counts are not reported: the headless CLI exposes no counter.
- The R-08 shims log invocations and answer from canned bodies; they
  never touch the network.

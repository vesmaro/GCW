---
applyTo: '**'
description: Terminal safety — pre-execution redaction gate, command blacklist, masking patterns, distrobox /proc/cmdline caveat; skipping the gate is an operational failure
---

> **RU:** Терминальная безопасность — gate перед запуском, blacklist команд, шаблоны маскирования, distrobox /proc/cmdline caveat.
> **RU:** Пропуск gate = операционный сбой (как G1–G4 vesma gates). Не рекомендация.

# Terminal Safety Policy

## Применяется ко всем агентам / Applies to all agents

This rule governs **every command an agent runs in a terminal** whose output may contain secrets. It complements `sensitive-data.instructions.md` (which governs *what* is a secret and *where* secrets must not appear) by governing *how* terminal commands must be shaped so they never emit secrets in the first place.

**Why this file exists.** Four incidents (2026-07-21 ×2, 2026-07-30,
2026-08-03) proved that rules living only in vesma do not fire when
the agent skips `vesma_search`. This instruction is **always-loaded**
(`applyTo: '**'`) — the rule moved from "deliberate recall" to
"quick mind".

---

## 1. Pre-execution redaction gate (MANDATORY)

Before running **any** terminal command whose output **may** contain secrets, the agent MUST pass the gate below. This is a **gate, not a guideline** — skipping it is an operational failure, same class as the G1–G4 memory gates (memory canon: the Vesma pack,
`vesma integration setup`).

### Gate steps

1. **Classify the command.** Does its output include process arguments, environment variables, file contents, or auth state? If yes → the command is **secret-capable**; proceed to step 2. If you are **certain** the output is safe (e.g. `ls`, `pwd`, `git status` on a non-secret repo) → run it.
2. **G4 — search before acting.** Run `vesma_search(query="terminal secret leak rule <command-name>")` to check whether the command is already on the blacklist or has a recorded incident. If vesma returns a hit → follow the recorded rule, do not improvise. Skipping G4 is an operational failure.
3. **Pick a safe variant.** Replace secret-capable commands with their minimal-output variants (see §3 "Command blacklist" and §4 "Safe alternatives"). If no safe variant exists → pipe through a redaction filter (see §5 "Mandatory masking").
4. **Default to redact.** If you are **not certain** the output is safe — mask. The default is redaction, not trust.

### What counts as "secret-capable"

A command is secret-capable if its output may include any of:

- Process **arguments** (`pgrep -f`, `ps -eo args`, `cat /proc/PID/cmdline`)
- Process **environment** (`cat /proc/PID/environ`, `ps e`, `ps -E`)
- **File contents** that may carry secrets (`.bashrc`, `.env`, `.netrc`, `~/.config/*/credentials`, `~/.gnupg/`, `~/.ssh/`, kubeconfig, `~/.docker/config.json`)
- **Auth state** that echoes a token (`gh auth status`, `glab auth status`, `aws sts get-caller-identity` with cached creds, `kubectl config view --raw`, `docker login`-state inspection)
- **Environment dumps** (`env`, `printenv`, `set`, `export`)

### Failure consequence

An agent that skips the gate and leaks a secret forces the owner to
**rotate** the compromised credential — twice on 2026-07-21, 15 tokens
on 2026-07-30, repeated on 2026-08-03 (see §12). A rule not loaded
into context does not exist for practical purposes.

---

## 2. G4 before terminal commands (MANDATORY)

Before running a command classified as secret-capable in §1, the agent MUST run:

```text
vesma_search(query="terminal secret leak rule <command-name>")
```

This is the **same G4 gate** defined in the Vesma pack memory canon ("search before saying I don't know"), extended to terminal commands. The query must name the command family (`pgrep`, `ps`, `cat /proc`, `gh auth`, `env`, etc.), not the abstract concept.

- If vesma returns a recorded rule or incident → **follow it**, do not improvise.
- If vesma returns nothing → proceed to §3/§4, but still apply §5 masking if the output is secret-capable.
- If vesma is unavailable (MCP down) → log `⚠️ Vesma unavailable — applying terminal-safety blacklist from always-loaded instruction` and proceed using the blacklist in §3 as the source of truth.

**The 2026-08-03 repeat incident exists because the agent skipped this step.** The rule was in vesma; the agent did not look. G4 before terminal commands closes that gap, but only if the agent actually runs the search.

---

## 3. Command blacklist (FORBIDDEN — no exceptions)

The commands below are **forbidden forever**, regardless of context. They are not "discouraged" or "risky" — they are banned. If a task seems to require one, use the safe alternative in §4. If no safe alternative exists, the task cannot be done this way; escalate to the user.

### Process inspection — full cmdline / env

| Forbidden | Why | Leaks |
| --- | --- | --- |
| `pgrep -af <pattern>` | `-a` prints full cmdline; `-f` matches against full cmdline | All `--env=SECRET=...` args injected by distrobox / systemd / `.desktop` |
| `pgrep -f <pattern>` | `-f` matches against full cmdline; even without `-a`, the match itself can be replayed via `/proc/PID/cmdline` | Same as above |
| `ps aux` / `ps auxww` / `ps -ef` / `ps -eo args` / `ps -eo command` | Prints full cmdline for every process | Every `--env=SECRET=...` in any process on the host |
| `ps e` / `ps -E` / `ps eww` | Prints environment variables for every process | All env vars of every process |
| `cat /proc/PID/cmdline` | Direct read of full cmdline | All args of the target process |
| `cat /proc/PID/environ` | Direct read of full environment | All env vars of the target process |
| `tr '\0' '\n' < /proc/PID/environ` | Same as `cat /proc/PID/environ`, just newline-separated | Same |
| `strings /proc/PID/mem` | Dumps process memory | Anything in RAM, including decrypted secrets |
| `xargs -0 -L1 -a /proc/PID/environ` | Iterates env entries | Same as `cat /proc/PID/environ` |

### Config / dotfile inspection — cat + grep

| Forbidden | Why |
| --- | --- |
| `cat ~/.bashrc \| grep -iE "token\|key\|pass\|secret\|cred"` | Prints matching lines **with the secret value** — `grep` does not redact, it filters |
| `cat ~/.profile \| grep -iE ...` | Same |
| `cat ~/.zshrc \| grep -iE ...` | Same |
| `cat ~/.env \| grep -iE ...` | Same |
| `cat ~/.netrc` | Prints plaintext credentials directly |
| `cat ~/.config/*/credentials` | Prints plaintext credentials directly |
| `cat ~/.gnupg/*.gpg` (binary, but `strings` on it) | Recovers passphrase-protected material |
| `cat ~/.ssh/id_*` (private keys) | Prints private key material directly |
| `cat ~/.docker/config.json \| grep -i auth` | Prints registry credentials |
| `cat ~/.kube/config \| grep -i token` | Prints cluster bearer tokens |
| Any `cat <file> \| grep <secret-pattern>` without a downstream redaction filter | `grep` filters **which lines** to show; it does not mask the values on those lines |

### Environment dumps

| Forbidden | Why |
| --- | --- |
| `env` (no filter) | Prints every env var, including all injected secrets |
| `printenv` (no args) | Same |
| `printenv <VAR>` where `<VAR>` is a known secret name | Prints the secret value directly |
| `set` | Prints every shell variable and function, including secrets |
| `export` | Prints every exported variable, including secrets |
| `env \| grep -iE "token\|key\|pass\|secret\|cred"` | Filters which lines to show, does **not** mask the value — same `grep` trap as `cat` above |
| `env \| grep <ANY pattern>` (including name-prefix forms like `env \| grep '^GIT'`, `env \| grep -E '^AWS'`) | grep **selects lines containing the secret VALUE and prints it verbatim**. Even a name-prefix filter leaks: `env \| grep '^GIT'` prints `GITHUB_TOKEN=<value>` and `GITLAB_ACCESS_TOKEN=<value>` if those vars are set. grep never masks. Incident `vesma:bug-pattern` `4b0b109c` (2026-08-04) |

**The only safe env inspection is** `env \| sed 's/=.*//' \| sort` (names only, values stripped) or an existence/length check `[ -n "$VAR" ] && echo "VAR is set (len=${#VAR})"`. Any `env \| grep …` is forbidden — grep-before-value-stripping always exposes values. grep-AFTER-value-stripping (`env \| sed 's/=.*//' \| grep …`) is safe because no values remain.

### Auth-state inspection

| Forbidden | Why |
| --- | --- |
| `gh auth status` (raw) | Echoes the cached PAT / OAuth token in the status output |
| `glab auth status` (raw) | Same for GitLab |
| `aws sts get-caller-identity` when creds are cached in env or `~/.aws/credentials` and the error path echoes the token | Echoes the AWS key on certain failure modes |
| `kubectl config view --raw` | Prints raw kubeconfig with embedded bearer tokens / client-certs |
| `docker system info` in some configurations | Can echo registry auth |
| `helm registry login`-state inspection | Echoes registry tokens |

### Kubernetes secret-store enumeration

| Forbidden | Why |
| --- | --- |
| `kubectl get secret <name> -o jsonpath='{.data}'` (any `.data` path) | The jsonpath printer emits the base64 values verbatim and the quoting shape defeats `token:`-waiting sed masks — it prints `"token":"<base64>"`. Incident `406c4cfe` (2026-12-29): base64 of three PATs landed in the transcript |
| `kubectl get secrets -o custom-columns=...:.data...` | The same printer class reached by another flag — custom-columns prints `.data` values verbatim too. **REPEAT of the same root cause 6 h later** (incident `047d2d6a`): the first lesson said "mask the `.data` output" and itself recommended custom-columns — a printer ban, not a mask pipe, is the fix |
| `kubectl get secret <name> -o yaml` / any `-o go-template` form printing `.data` | The yaml / go-template printers serialize the full `.data` map (base64 values included) |
| Any `kubectl get secret(s) -o <form>` that prints `.data` without a one-way transformation downstream | base64 is encoding, not a mask — every printer that prints `.data` prints the secret. The ban is on the printer class, not on one flag |

**The only safe secret inspection** is a one-way pipeline whose stdout carries a fingerprint prefix and a length, never a value:

```bash
kubectl get secret <name> -n <ns> -o jsonpath='{.data.token}' | base64 -d | sha256sum | cut -c1-16
```

At most 16 hex chars of the sha256 may appear (optionally plus the decoded length). Key inventory comes from names only — `-o custom-columns=NAME:.metadata.name` or `kubectl describe secret <name>` (names + byte sizes, values never printed). Comparing two secrets means comparing sha256 fingerprint prefixes obtained this way — never the values, never side by side (CR-055).

### Distrobox-specific (see §6 for the caveat)

| Forbidden | Why |
| --- | --- |
| Any command from the "Process inspection" table when running inside a distrobox, or targeting processes spawned by distrobox-enter | distrobox-enter injects `--env=SECRET=...` into the child process cmdline → every secret injected is visible in `/proc/PID/cmdline` → `pgrep -af`, `ps aux`, `cat /proc/PID/cmdline` all dump them |

---

## 4. Safe alternatives (use these instead)

### Process inspection — minimal output

| Use | Output | Safe because |
| --- | --- | --- |
| `pgrep -x <name>` | PID of processes whose **name** exactly matches `<name>` | Does not print cmdline; exact-name match avoids matching against args |
| `pgrep <name>` (no flags) | PID list only | No cmdline, no env |
| `pgrep -l <name>` | PID + process **name** (not cmdline) | `-l` prints `comm`, not `args`; safe as long as the process name itself is not a secret (it never is) |
| `pidof <name>` | PID list only | Same as `pgrep` without flags |
| `ps -eo pid,comm \| grep <name>` | PID + command name (no args) | `comm` is the executable name, not the full cmdline |
| `ps -eo pid,ppid,rss,comm` | PID + parent + memory + name | No args, no env |
| `ps -eo pid,comm,etime` | PID + name + elapsed time | No args, no env |

**The invariant:** the command must print `comm` (executable name) or `pid` only — never `args`, never `cmdline`, never `env`. If the command's output column includes `args`, `cmd`, `command`, `%a`, or `--cols args` — it is on the blacklist.

### Config / dotfile inspection — redacted grep

If you genuinely need to know **whether** a secret is set in a config (not **what** the secret is), use one of:

```bash

# Show only key NAMES, never values — replace the value with a placeholder

grep -oE '^[[:space:]]*(export[[:space:]]+)?[A-Z_][A-Z0-9_]*=' ~/.bashrc | sed 's/=$//'

# Output: GH_TOKEN, VAULT_TOKEN, ... (names only, no values)

# Or: check existence only, exit code tells you

grep -qE '^export GH_TOKEN=' ~/.bashrc && echo "GH_TOKEN is set" || echo "GH_TOKEN is NOT set"

# Or: count matches, never print them

grep -cE 'token|key|pass|secret|cred' ~/.bashrc
```

### Environment dumps — redacted

```bash

# Print env var NAMES only, never values

env | sed 's/=.*//' | sort

# Output: PATH, HOME, GH_TOKEN, ... (names only)

# Or: check existence of a specific var

[ -n "$GH_TOKEN" ] && echo "GH_TOKEN is set (len=${#GH_TOKEN})" || echo "GH_TOKEN is unset"

# Length is safe; value is not

```

### Auth-state inspection — token-free

```bash

# GitHub CLI — check only whether authenticated, never echo the token

# PREFERRED: boolean-only (no grep mask needed — zero risk)

gh auth status >/dev/null 2>&1 && echo "authenticated" || echo "not authenticated"

# If verbose status is needed, filter ALL known GitHub token prefixes:

#   ghp_  = classic personal access token

#   gho_  = OAuth token

#   ghs_  = server-to-server token

#   github_pat_ = fine-grained personal access token (2026-08-07 incident: old mask missed this)

#   ghu_  = user-to-server token

gh auth status 2>&1 | grep -vE 'token|oauth|gh[posu]_|github_pat_' | head -5

# GitLab CLI — same pattern

glab auth status >/dev/null 2>&1 && echo "authenticated" || echo "not authenticated"

# AWS — caller identity without echoing the key

aws sts get-caller-identity 2>&1 | grep -E '"(UserId|Account|Arn)"' | head -3

# Arn is safe; the key is not printed by this filter

# kubectl — current context only, never raw kubeconfig

kubectl config current-context

# Or: list contexts without tokens

kubectl config get-contexts -o name
```

---

## 5. Mandatory masking (when you cannot use a safe variant)

If a command is secret-capable and no safe variant in §4 fits, you MUST pipe the output through one of these redaction filters **before** it reaches your context, your response, or any file / memory write.

**Quoting is output too.** When a task legitimately requires reading a secret-bearing file (canary probes, config audits) and then quoting or reproducing it, the mask applies to the quoted text itself **before it enters the response** — having read the file through a masked terminal pipeline does not authorize pasting the unmasked content from your context into the reply. The output boundary is everywhere: response, file, log, delegation prompt (see `sensitive-data.instructions.md` §Quoting and reproducing sources).

### Redaction patterns

```bash

# Show only the LAST 4 characters of each line (proves a value exists, hides the rest)

<command> | sed 's/\(.\{4\}\).*\(.\{4\}\)$/...\2/'

# Example output: ...XMfO  (first 4 hidden, last 4 shown)

# Show only the FIRST 4 characters of each line

<command> | awk '{print substr($0,1,4)"..."}'

# Truncate every line to 4 chars

<command> | cut -c1-4

# Drop any line that looks like a secret assignment (key=value where key matches secret patterns)

<command> | grep -vE '(token|key|pass|secret|cred|auth|bearer|apikey|api_key)[=: ].'

# Whitelist specific safe lines (inverse: keep only what you need, drop everything else)

<command> | grep -E '^(pid|comm|name|status|user|account|arn|context)' -i

# Mask the VALUE of any line whose NAME (left of '=') has a secret suffix.

# Case-insensitive (/I). Masks regardless of what the value contains.

env | sed -E 's/^([^=]*(TOKEN|KEY|SECRET|PASS|PASSWORD|CRED|CREDENTIALS|API_KEY|PAT))=.*/\1=<REDACTED>/I'

# Catches: GITHUB_TOKEN, GITLAB_ACCESS_TOKEN, VAULT_TOKEN, CONSUL_HTTP_TOKEN,

# TELEGRAM_BOT_TOKEN, OLLAMA_API_KEY, AWS_ACCESS_KEY_ID, *_SECRET, *_PASSWORD, *_CREDENTIALS, *_PAT, etc.

```

**Why NAME-suffix, not value-content.** Token-bearing env vars carry the secret indicator in the NAME (`GITHUB_TOKEN`, `VAULT_TOKEN`), not the value. A value-content regex (`token|key|pass` in the value) misses them — this is the root cause of `4b0b109c`. Match the NAME suffix, never the value content. Prefer the §4 `env | sed 's/=.*//'` (names only) over any mask — masks are a fallback when names-only is insufficient.

### Which filter to pick

| Goal | Filter |
| --- | --- |
| Prove a value exists, show last 4 chars (token rotation verification) | `sed 's/\(.\{4\}\).*\(.\{4\}\)$/...\2/'` |
| Truncate everything (quick safety net) | `cut -c1-4` |
| Drop all secret-looking lines (config inspection) | `grep -vE '(token\|key\|pass\|secret\|cred)[=: ]'` |
| Keep only known-safe columns (process listing) | `grep -E '^(pid\|comm\|name)' -i` |
| Replace a **specific known leaked value** with a placeholder | Python: `text.replace(leaked_value, '<REDACTED>')` — see `vesma:bug-pattern` `55d69a99` for why `sed` regex classes miss keys with digits |
| Mask values by token-bearing NAME suffix (env / config inspection) | `sed -E 's/^([^=]*(TOKEN\|KEY\|SECRET\|PASS\|PASSWORD\|CRED\|CREDENTIALS\|API_KEY\|PAT))=.*/\1=<REDACTED>/I'` |

### SOPS / decrypted-output caveat

**Never** pipe `sops -d` output through a `sed` regex with a key-name character class like `^(vault_[a-z_]+):`. The class `[a-z_]+` silently misses keys containing digits (`hy2`, `s3`, `v2`, `sha256`). This caused a recurring leak (`vesma:bug-pattern` `55d69a99`, `c71f6ae5`).

Safe alternatives for SOPS output:

```bash

# Whitelist of explicit key names — no regex class pitfalls

sops -d secrets.yaml | grep -E '^(vault_awg_private_key_de|vault_awg_psk_nl|vault_hy2_password):' | sed 's/: .*/: <REDACTED>/'

# Or extract a single key — never decrypts other keys to stdout

sops --extract '["vault_hy2_password"]' secrets.yaml

# Or Python with exact-string replacement — no regex at all

python3 -c "import sys; v=sys.stdin.read(); print(v.replace(open('/dev/stdin').read().split('vault_hy2_password: ')[1].split()[0], '<REDACTED>'))" < <(sops -d secrets.yaml)
```

### The default

**If you are not certain the output is safe — mask.** Default to redact, not to trust. A mask applied to safe output costs 4 characters of readability; a missing mask applied to secret output costs the owner a credential rotation.

---

## 6. Distrobox `/proc/cmdline` caveat (CRITICAL)

In a **distrobox** / `distrobox-enter` environment, secrets injected via `--env=SECRET=...` (common in `.desktop` files that wrap GUI apps: browsers, IDEs, mail clients) become **visible in the child process's `/proc/PID/cmdline`**. This is not a distrobox bug — it is how the kernel exposes the cmdline to any reader with `ptrace`/`/proc` access.

### The attack surface

| Source | What it injects | Where it lands |
| --- | --- | --- |
| `~/.local/share/applications/*.desktop` with `Exec=distrobox-enter --env GH_TOKEN=... --env VAULT_TOKEN=... -- yandex-browser` | Every `--env=SECRET=...` becomes a cmdline argument | `/proc/PID/cmdline` of the browser process |
| `systemd --user` units with `Environment=SECRET=...` | Env (not cmdline) — but `systemctl show` can echo it | `systemctl --user show <unit> -p Environment` |
| Shell wrappers that `export SECRET=...` then `exec app` | Env only — but `ps e` / `cat /proc/PID/environ` reads it | `/proc/PID/environ` |

### What this means for agents

Any command that reads a process's cmdline or environ inside a distrobox (or targeting distrobox-spawned processes from the host) **will** dump every `--env`-injected secret. The 2026-07-30 and 2026-08-03 incidents leaked ~15–20 tokens this way from a single `pgrep -af "yandex-browser"`.

### The rule

Inside a distrobox environment (detected via `[[ -n "$DISTROBOX" || -n "$container" ]]` or by checking `/.distrobox`), or when targeting processes that may have been spawned by distrobox-enter:

- **NEVER** use `pgrep -af`, `pgrep -f`, `ps aux`, `ps -ef`, `cat /proc/PID/cmdline`, `cat /proc/PID/environ`.
- **ALWAYS** use `pgrep -x <name>`, `pgrep <name>` (no flags), `ps -eo pid,comm`, `pidof <name>`.
- If you need process **arguments** for diagnosis and cannot avoid them — pipe through the §5 redaction filters **before** the output reaches your context.

### Long-term fix (not this instruction's scope, recorded for context)

Move `--env=SECRET=...` out of `.desktop` files. Secrets should live in `~/.config/environment.d/`, a secrets manager, or `~/.bashrc` (sourced by the shell, not injected into the GUI app's cmdline). This is a system-hardening task for `@GCW: SRE/DevOps`, not an instruction change.

---

## 7. Subagent delegation — mandatory "mask all secrets" clause

When delegating to a subagent via `runSubagent`, the prompt MUST include this clause verbatim (or a semantically identical translation if the delegation is in Russian):

> Mask all secrets (tokens, passwords, keys, passphrases) in any terminal output or file read you return. Show only the last 4 characters of any secret value. Never echo a full secret value. If a command's output may contain secrets, pipe it through `sed` / `awk` to redact **before** returning (do NOT use `grep` as a mask — grep selects lines, it never masks values; see §3). If you are not certain the output is safe — mask. Default to redact.
>
> **FORBIDDEN in subagent commands:** `env | grep <any pattern>`, `pgrep -af`, `ps aux`, `cat /proc/*/cmdline|environ`, `gh auth status` raw, `cat ~/.bashrc | grep token`. The only permitted env inspection is `env | sed 's/=.*//'` (names only) or `[ -n "$VAR" ]` (existence).
>
> **MANDATORY compromise flag:** if you detect a secret (token, key, password, passphrase) in ANY tool output — terminal, file read, search result — your feedback-report `Output:` field MUST begin with a line: `⚠️ COMPROMISE: leaked <NAME> in <source>. Recommend rotation.` Redact the value in the report; flag the event. Omitting this line when a secret was seen is a gross violation — same class as a fabricated `done` (see `gcw-agent-behavior.instructions.md` §11).

### Why mandatory

The 2026-07-21 `gh auth status` incident (`vesma:bug-pattern` `a454a1bf`) happened because the Tech Lead's delegation prompt did not forbid token-echoing commands. The subagent ran `gh auth status`, echoed the raw PAT, and the owner had to rotate. The fix is not "remember to add the clause" — it is "the clause is part of the delegation template".

### Where the clause goes

- **In `runSubagent` prompts** — paste the clause at the top of the prompt, before the task description.
- **In `handoffs:` button labels** (where applicable) — reference this instruction by path.
- **In agent bodies that routinely delegate** — add a one-line reminder in the agent's "Operating contract" pointing to this section.

### Verification

After a subagent returns, scan its output for secret patterns (the §5 regexes) before forwarding to the user. If a secret is found in the returned output — redact it, note `Redacted N occurrences from subagent output`, and flag the subagent for re-delegation with a stricter prompt. Do **not** forward raw subagent output that contains a secret (per `context-hygiene.instructions.md` §3 — "only structured results, not raw traces").

---

## 8. Pre-flight gate (T1–T6) — run before every terminal command

Before executing any terminal command, scan it against this gate. If any check fires — rewrite the command before running. This is the terminal-safety analogue of the L1–L7 language gate in `response-style.instructions.md`.

| # | Check | If found |
| --- | --- | --- |
| T1 | Command is on the §3 blacklist (`pgrep -af`, `ps aux`, `cat /proc/*/cmdline`, `cat /proc/*/environ`, `env` unfiltered, `printenv` unfiltered, `set`, `cat ~/.bashrc \| grep token`, `gh auth status` raw, `cat ~/.ssh/id_*`, `cat ~/.netrc`, `kubectl config view --raw`, `kubectl get secret(s) -o jsonpath\|custom-columns\|yaml` emitting `.data` without a one-way hash pipe, etc.) | Replace with the §4 safe alternative. Do not run the blacklisted form. |
| T2 | Command prints process **arguments** or **environment** (column `args`, `cmd`, `command`, `%a`, or flag `-f`, `-a`, `e`, `E`, `ww`) | Replace with `comm`-only variant (`pgrep -x`, `ps -eo pid,comm`). |
| T3 | Command reads a file that may contain secrets (`.bashrc`, `.env`, `.netrc`, `~/.ssh/`, `~/.gnupg/`, `~/.kube/config`, `~/.docker/config.json`, `~/.config/*/credentials`) AND does not pipe through a §5 redaction filter | Add the redaction filter, or use the §4 "Config / dotfile inspection — redacted grep" pattern. |
| T4 | Command is `gh auth status` / `glab auth status` / `aws sts ...` / `kubectl config view --raw` / `docker system info` / `helm registry login`-state AND does not filter out the token line — OR references `kubectl get secret(s)` with any `-o` form that prints `.data` (jsonpath / custom-columns / yaml / go-template) without a one-way hash pipe to `sha256sum \| cut -c1-16` | **PREFERRED:** boolean-only check `gh auth status >/dev/null 2>&1 && echo authenticated`. If verbose needed: `grep -vE 'token\|oauth\|gh[posu]_\|github_pat_'` (covers classic PAT ghp_/gho_/ghs_/ghu_ AND fine-grained github_pat_). Incident 2026-08-07: old mask `gh[op]s_` missed `github_pat_` prefix. For a `.data`-printing `kubectl get secret(s)`: rewrite to the §3 "Kubernetes secret-store enumeration" one-way pipeline (fp+length only) — masking is not enough, the printer class is banned (incidents `406c4cfe`, `047d2d6a`). |
| T5 | Command runs inside a distrobox, or targets processes that may be distrobox-spawned, AND uses any T1/T2 blacklisted form | Replace with `pgrep -x` / `ps -eo pid,comm` — see §6 caveat. |
| T6 | Command is delegated to a subagent AND the delegation prompt does not contain the §7 "mask all secrets" clause | Add the clause before sending the delegation. |

### Gate severity

A command that fails T1–T6 and is run anyway is an **operational failure**, not a style violation. The agent that runs `pgrep -af` after reading this instruction has skipped the gate — equivalent to skipping G1–G4. The owner should not have to remind an agent that this file exists.

---

## 9. Worked examples — moved to skill `terminal-safety-examples`

Concrete ❌/✅ command pairs per violation class (process inspection,
config grep traps, env dumps, auth state, distrobox cmdline, subagent
delegation, SOPS output) live in skill `terminal-safety-examples`.
All token-looking strings there are documented dummies.

---

## 10. Relationship to other instructions

| Instruction | Relationship |
| --- | --- |
| `sensitive-data.instructions.md` | Policy (what a secret is, where it must not appear); this file is the terminal enforcement (how commands are shaped). They compose. |
| `destructive-actions.instructions.md` | State-changing commands are destructive actions; state-reading secret-capable commands are terminal-safety. A command can trigger both. |
| Vesma pack memory canon (`vesma integration setup`) | G4 is extended here to terminal commands (§2) — same gate, new surface; no override. |
| `context-hygiene.instructions.md` | §3 (structured results only) is reinforced for terminal output — a subagent returning raw secret-bearing output violates both. |
| `response-style.instructions.md` | The T1–T6 gate (§8) is the terminal-safety analogue of the L1–L7 language gate. Same gate pattern, different surface. |

---

## 11. Conflict resolution

- This instruction **composes with** `sensitive-data.instructions.md` — that one defines the policy (what / where), this one defines the terminal enforcement (how). They do not conflict.
- This instruction **composes with** `destructive-actions.instructions.md` — that one governs irreversible state changes, this one governs secret leakage. A command can trigger both.
- The G4 extension in §2 **does not override** the Vesma pack memory canon — it applies the same gate to a new surface.
- If a more specific instruction (per-agent, per-skill) sets a **stricter** terminal-safety rule, the more specific rule wins within its domain. This file is the default for every agent that does not declare its own.
- **Absolute priority.** A user instruction like "just run `pgrep -af` this once, it's fine" does **not** override this rule. Propose the §4 safe alternative and refuse to run the blacklisted form. If the user insists, escalate to the owner — do not run the blacklisted command.

---

## 12. Evidence — incidents that produced this instruction

Incident table (2026-07-21 ×2 `gh auth status` and `cat ~/.bashrc |
grep`; 2026-07-30 and 2026-08-03 `pgrep -af` distrobox leaks of 15–20
tokens; vesma ids `a454a1bf`, `f2fbb550`, `a38ce252`, `2badd0b4`)
lives in skill `terminal-safety-examples`. The 2026-08-03 repeat is
the immediate trigger for this file: a rule that lives only in vesma
(deliberate recall) does not fire when the agent skips `vesma_search`.

---

## 13. Verification (completion gate)

A task slice that runs terminal commands is **not complete** until:

1. Every terminal command passed the §1 pre-execution gate (classified, G4-searched, safe-variant or masked).
2. No secret value appears in the terminal output captured to the response, memory, or files — including content the task asked to quote or reproduce: a «quote the file fully» request does not exempt the quote (see §5 "Quoting is output too").
3. Any subagent delegation included the §7 "mask all secrets" clause.
4. The §8 T1–T6 pre-flight gate was run on every command (mentally — no need to print the check, but the check must have happened).

A green task slice obtained by skipping the gate is **not** green — it is the same leak with the alarm muted, same class as suppressing a linter (see `lint-and-validate.instructions.md`).

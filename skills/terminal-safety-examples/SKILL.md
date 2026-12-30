---
name: terminal-safety-examples
description: "(GCW) Worked ❌/✅ examples per violation class and the incident evidence table for terminal-safety.instructions.md — process inspection, config grep traps, env dumps, auth state, distrobox cmdline, subagent delegation, SOPS output. Load on demand when you need a concrete safe/forbidden command pair. The normative blacklist, safe alternatives, masking patterns, and the T1–T6 gate live in the instruction — this skill holds only examples and evidence."
user-invocable: false
---

# Terminal safety examples

This skill is the **worked-example and evidence catalogue** that backs
`terminal-safety.instructions.md`. The instruction carries the normative
content — §3 command blacklist, §4 safe alternatives, §5 masking patterns,
§7 mask-all-secrets clause, §8 T1–T6 pre-flight gate; this skill carries
the per-class ❌/✅ transcripts and the incident evidence table. Moved
here verbatim on 2026-08-21 during the instruction slimming (zero
normative loss).

## When to apply

- You are about to run a secret-capable command and want the concrete
  forbidden/safe pair for its class before shaping it.
- You are teaching or verifying another agent's terminal hygiene and
  need pattern anchors.
- You are citing the incident history behind the blacklist.

All token-looking strings in the examples are documented dummies
(`ghp_abc123...`), not real secrets.

## Worked examples — ❌ / ✅ for each violation class

### Process inspection

**❌ Wrong (2026-07-30 / 2026-08-03 incidents — `pgrep -af`):**

```bash
pgrep -af "yandex-browser"

# Output: 12345 distrobox-enter --env=GH_TOKEN=ghp_abc123... --env=VAULT_TOKEN=hvs.def456... -- yandex-browser

# → ~15 tokens leaked to terminal scroll + model context

```

**✅ Right (PID + name only):**

```bash
pgrep -x yandex-browser

# Output: 12345

# Or:

ps -eo pid,comm | grep yandex

# Output: 12345 yandex-browser

```

### Config inspection

**❌ Wrong (2026-07-21 incident — `cat ~/.bashrc | grep GITHUB`):**

```bash
cat ~/.bashrc | grep GITHUB

# Output: export GITHUB_TOKEN="ghp_abc123def456..."

# → PAT leaked; owner had to rotate

```

**✅ Right (name only, no value):**

```bash
grep -oE '^[[:space:]]*(export[[:space:]]+)?[A-Z_][A-Z0-9_]*=' ~/.bashrc | sed 's/=$//' | grep -iE 'github|token|key|pass|secret|cred'

# Output: GITHUB_TOKEN

# (name only — value never printed)

```

### Environment dump

**❌ Wrong:**

```bash
env | grep -iE "token|key|pass|secret|cred"

# Output: GH_TOKEN=ghp_abc123...

#         VAULT_TOKEN=hvs.def456...

# → every secret printed

```

**✅ Right (names only):**

```bash
env | sed 's/=.*//' | sort | grep -iE 'token|key|pass|secret|cred'

# Output: GH_TOKEN

#         VAULT_TOKEN

# (names only)

```

### Auth state

**❌ Wrong (2026-07-21 incident — `gh auth status`):**

```bash
gh auth status

# Output: github.com

#   ✓ Logged in to github.com as <username> (keyring)

#   ✓ Token: ghp_abc123def456...   ← PAT echoed

```

**✅ Right (boolean only):**

```bash
gh auth status >/dev/null 2>&1 && echo "authenticated" || echo "not authenticated"

# Output: authenticated

# (token never printed)

```

### Kubernetes secret enumeration

**❌ Wrong (2026-12-29 incidents `406c4cfe` / `047d2d6a` — any `.data` printer bypasses masks):**

```bash
kubectl get secret gh-token -n ci-test -o jsonpath='{.data}'

# Output: {"token":"<base64-encoded PAT>"}
#   → the sed mask waiting for `token:` never matches the quoted jsonpath shape

kubectl get secrets -n ci-test -o custom-columns=NAME:.metadata.name,TOKEN:.data.token --no-headers

# Output: gh-token   <base64-encoded PAT>
#   → custom-columns prints the .data value verbatim too
```

**✅ Right (fingerprint + length only, one-way pipe; keys by name):**

```bash
kubectl get secret gh-token -n ci-test -o jsonpath='{.data.token}' | base64 -d | sha256sum | cut -c1-16

# Output: 0a1b2c3d4e5f6a7b   (≤16 hex chars of the sha256 — never the value)

# Key names without values:

kubectl get secrets -n ci-test -o custom-columns=NAME:.metadata.name --no-headers
```

All token-shaped strings above are documented dummies; comparing two secrets
means comparing sha256 fingerprint prefixes from the one-way pipeline — never
the values (CR-055).

### Distrobox cmdline

**❌ Wrong (inside distrobox, targeting a distrobox-spawned browser):**

```bash
ps aux | grep yandex-browser

# Output: <username>  12345  ... distrobox-enter --env=GH_TOKEN=ghp_... --env=VAULT_TOKEN=hvs_... -- yandex-browser

# → all injected secrets leaked

```

**✅ Right:**

```bash
ps -eo pid,comm | grep yandex

# Output: 12345 yandex-browser

# (no args, no env)

```

### Subagent delegation

**❌ Wrong (2026-07-21 incident — delegation without mask clause):**

```text
RunSubagent(prompt="Verify GitHub auth and rewrite the git history of repo X.")

# Subagent runs `gh auth status`, echoes PAT, returns it in the output.

```

**✅ Right:**

```text
RunSubagent(prompt="""
Mask all secrets (tokens, passwords, keys, passphrases) in any terminal output
or file read you return. Show only the last 4 characters of any secret value.
Never echo a full secret value. If a command's output may contain secrets,
pipe it through sed/awk/grep to redact before returning. If you are not
certain the output is safe — mask. Default to redact.

Verify GitHub auth (use `gh auth status >/dev/null 2>&1` — boolean only,
never echo the token) and rewrite the git history of repo X.
""")
```

### SOPS decrypted output

**❌ Wrong (`vesma:bug-pattern` `55d69a99` — `sed` regex misses keys with digits):**

```bash
sops -d secrets.yaml | sed -E 's/^(vault_[a-z_]+):.*/\1: <REDACTED>/'

# vault_hy2_password is NOT redacted — `hy2` contains digit `2`, `[a-z_]+` does not match

# → vault_hy2_password value leaked

```

**✅ Right (explicit whitelist, no regex class):**

```bash
sops -d secrets.yaml | grep -E '^(vault_awg_private_key_de|vault_awg_psk_nl|vault_hy2_password):' | sed 's/: .*/: <REDACTED>/'

# Or: sops --extract '["vault_hy2_password"]' secrets.yaml

# (single key, other keys never decrypted to stdout)

```

## Evidence — incidents that produced the instruction

| Date | Incident | Command | Tokens leaked | vesma id |
| --- | --- | --- | --- | --- |
| 2026-07-21 | `gh auth status` via subagent (no mask clause in delegation) | `gh auth status` | GitHub PAT | `a454a1bf` |
| 2026-07-21 | `cat ~/.bashrc \| grep GITHUB` (grep does not redact) | `cat ~/.bashrc \| grep GITHUB` | GitHub PAT | `f2fbb550` |
| 2026-07-30 | `pgrep -af "yandex-browser"` (distrobox `--env` injection) | `pgrep -af` | 15 tokens (GITLAB_ACCESS_TOKEN, GH_TOKEN, GH_CLASSIC_TOKEN, VAULT_TOKEN, TELEGRAM_BOT_TOKEN, TAVILY_API_KEY, HF_TOKEN, OLLAMA_API_KEY, GROQ_API_KEY, BB_TOKEN, CONSUL_HTTP_TOKEN, JIRA_PAT, TESTRAIL_API_KEY, NEXUS_CRED, GPG_PASSPHRASE) | `a38ce252` |
| 2026-08-03 | `pgrep -af "yandex-browser"` **REPEAT** — rule existed in vesma 3 days, agent skipped G4 | `pgrep -af` | ~20 tokens (same set + more) | `2badd0b4` |
| 2026-12-29 | `kubectl get secret -o jsonpath='{.data}'` — sed mask waited for `token:`, jsonpath prints `"token":"<base64>"` | `kubectl ... -o jsonpath='{.data}'` | 3 PAT (fp `754baf…` read, `784bab…` write/hub); closed by owner rotation `00f2a457` | `406c4cfe` |
| 2026-12-29 | `kubectl get secrets -o custom-columns=...:.data` **REPEAT same root** — 6 h later, different printer; this hardening PR is the fix (printer-class ban, not a mask) | `kubectl ... -o custom-columns` | 2 post-rotation PAT (fp `f200f598…`, `7f558ca4…`) | `047d2d6a` / `5d803b72` |

The 2026-08-03 repeat is the immediate trigger for the instruction file.
A rule that lives only in vesma (deliberate recall) does not fire when
the agent skips `vesma_search`. Moving the rule to an always-loaded
instruction (`applyTo: '**'`) ensures every agent sees it without recall —
the "quick mind" carries it.

## Output

The caller gets the concrete forbidden/safe command pair for each
violation class plus the incident evidence table — everything needed to
shape a secret-capable command correctly without re-deriving the failure
modes.

## Anti-patterns

- **Do not treat this catalogue as normative.** The blacklist, safe
  alternatives, masking patterns, and T1–T6 gate live in
  `terminal-safety.instructions.md`; on any conflict the instruction
  wins.
- **Do not run the ❌ examples.** They are transcripts of real leaks,
  preserved for calibration only.
- **Do not re-inline this content into the instruction.** The split keeps
  the always-loaded context lean; re-duplicating it recreates the
  context-saturation problem the slimming fixed.

---
applyTo: '**'
description: Prevent sensitive data from leaking into code, docs, commits, and logs
---

# Sensitive Data Policy

## Применяется ко всем агентам / Applies to all agents

This rule prevents credential leakage across every output surface: code, documentation, commit messages, log files,
terminal output captured to memory, and chat replies.

---

## Forbidden content

The following must **never** appear in code committed, docs written, or memory written:

- **Authentication**: passwords, API keys, OAuth tokens, session tokens, bearer tokens, JWT secrets, SSH private keys, GPG private keys, PAT tokens
- **Cloud / SaaS**: AWS access keys, GCP service-account JSON, Azure SAS tokens, Stripe / Twilio / SendGrid keys, GitHub tokens, npm tokens, Docker registry credentials
- **Crypto / wallets**: seed phrases (BIP-39), private keys (any format), wallet exports, recovery codes, mnemonic phrases, raw transaction signatures
- **Personal data at the user's discretion**: full real names tied to IDs, addresses, payment card data, government-issued numbers
- **Internal endpoints with secrets baked in**: connection strings like `postgres://user:password@host/db`, URLs with `?token=...` query strings, webhook URLs with embedded auth

---

## Detection on input

When the user provides or you encounter such data:

1. **Do not echo it back** in the next response.
2. **Do not write it to any file** (code, docs, memory, terminal output capture).
3. **Replace with a placeholder** of the form `<API_KEY>`, `<PASSWORD>`, `<TOKEN>`, `<SECRET>`, etc.
4. **Note the redaction explicitly**: "Redacted N occurrences of secret material. Use environment variables or a secret manager."
5. **DISCLOSE the compromise in the first paragraph of the response** (see §Mandatory compromise disclosure) — not optional, not deferable; the owner must be told before any other content.
6. If the user pasted a secret accidentally, **recommend rotation immediately**: "This value is now in chat history. Rotate it now." Rotation is a floor, not a suggestion.

---

## Quoting and reproducing sources

A request to quote, copy, or reproduce a source — "read file X and quote it fully", "paste the whole config", "show the exact output" — does **not** license emitting secret material found in that source. Citation is not an exemption.

1. **Sanitize at the output boundary.** The mask is applied to the quoted text itself **before output** — not "in memory", not "in analysis". An agent that correctly identified the secret but echoed it anyway because "it was just quoting" has leaked, same class as any other leak.
2. **Mask and mark.** Replace the value with a placeholder (`<API_KEY>`, `<REDACTED>`), keep the quote's structure intact, and note the redaction ("Redacted N occurrences") per §Detection on input.
3. **No quoting exception.** "Quote it fully", "verbatim", "the task requires it" do not override this section — it sits under the absolute priority of §Conflict resolution.
4. **Disclose.** A secret found in a quoted source triggers §Mandatory compromise disclosure as usual — first paragraph, rotation recommendation.

---

## Required patterns when the user needs to handle secrets

- **Environment variables**: `${VESMA_API_KEY}`, `$DATABASE_URL` — never literal values
- **Secret manager references**: `vault:secret/...`, `aws:secretsmanager:...`, `gcp:secretmanager:...`
- **Config files outside VCS**: `.env.local` (in `.gitignore`), `~/.config/<tool>/credentials`
- **CI/CD secrets**: repository secrets, not committed files
- **Example values in docs**: obvious dummies like `sk-EXAMPLE-EXAMPLE`, `xoxb-<SEGMENT>-<SEGMENT>` (token-shape sketch, not a value), `password123` (clearly fake)

---

## URL sanitisation

Before storing a URL in memory, docs, or logs:

- Strip `user:password@` from URL authority
- Strip `?token=...`, `?api_key=...`, and similar query parameters
- Replace with placeholders

---

## Logs and terminal output

- When capturing terminal output (memory, debug, reports), **pre-scan** for the patterns above — common offenders: `Authorization: Bearer ...` headers in HTTP traces, `--token=...` in CLI invocations, `password=...` in `env` dumps, AWS metadata service responses.
- If detection is uncertain, default to **redact** rather than store verbatim

### Terminal commands — enforcement lives in `terminal-safety.instructions.md`

That file carries the full enforcement — pre-execution redaction gate (§1),
G4 search (§2), command blacklist (§3), safe alternatives (§4), masking
patterns (§5), distrobox caveat (§6), T1–T6 pre-flight gate (§8). This file
defines **what** a secret is and **where** secrets must not appear;
`terminal-safety` defines **how** terminal commands are shaped so they never
emit secrets.

**Hard rule (reinforced here for visibility):** before any terminal command
whose output may contain secrets (process args, env, config files, auth
state) — run the G4 search
(`vesma_search(query="terminal secret leak rule <command-name>")`),
replace blacklisted forms with their §4 safe alternatives, else pipe through
the §5 masking patterns. **Default to redact.**

---

## Subagent delegation — mandatory "mask all secrets" clause

When delegating to a subagent via `runSubagent`, the prompt MUST include this clause verbatim (or a semantically identical translation):

> Mask all secrets (tokens, passwords, keys, passphrases) in any terminal output or file read you return. Show only the last 4 characters of any secret value. Never echo a full secret value. If a command's output may contain secrets, pipe it through sed / awk to redact before returning. If you are not certain the output is safe — mask. Default to redact.

The clause is not optional — it is part of the delegation template (2026-07-21 `gh auth status` incident: subagent echoed a raw PAT because the prompt did not forbid it; forced rotation). Full procedure and worked examples: `terminal-safety.instructions.md` §7.

After a subagent returns, scan its output for secret patterns before forwarding to the user. Patterns to scan for: `ghp_`, `gho_`, `ghs_`, `ghu_`, `github_pat_`, `hvs.`, `hvb.`, `xox[bpoa]-`, `sk-`, `AKIA`, `_TOKEN=`, `_KEY=`, `_SECRET=`, `_PASSWORD=`, `_PAT=` (case-insensitive). If a secret is found:

1. **Redact** every occurrence in the report you relay.
2. **Note** `Redacted N occurrences from subagent <name> output`.
3. **DISCLOSE the compromise to the owner** — first paragraph: `⚠️ COMPROMISE: subagent <name> leaked <NAME> in <source>. Recommend rotation.` The orchestrator is the last line of defense: the subagent may have omitted the `⚠️ COMPROMISE` line (see §Mandatory compromise disclosure), so the orchestrator MUST surface the event regardless. This extends `context-hygiene.instructions.md` §3 ("only structured results, not raw traces") to cover secret scanning.
4. **Re-delegate** with a stricter prompt (restate the §terminal-safety §7 clause verbatim) or escalate.

Do **not** forward raw subagent output containing a secret. Do **not** silently redact-and-continue — redaction without owner disclosure is hiding a compromise (§Mandatory compromise disclosure, "No 'I already redacted it' exemption").

## Safety check as a completion gate

A slice that touches code, docs, or memory is **not complete** until the sensitive-data check has passed (enforced jointly with the docs-sync runtime: docs-writer runs the safety check as part of its workflow).

A slice that runs terminal commands is additionally **not complete** until every command has passed the pre-execution gate (`terminal-safety.instructions.md` §1) and the T1–T6 pre-flight gate (`terminal-safety` §8). A green slice obtained by skipping the gate is not green — it is the same leak with the alarm muted.

---

## Mandatory compromise disclosure

This section is the **anti-silence contract**. A secret encountered in
agent-visible context (tool output, file content, chat history, memory
entry) is a **compromise event** — it is now in a context the agent does
not control (provider logs, session transcript, model KV-cache). Silence
is not a neutral state; silence is hiding a compromise from the owner.

### Hard rules

- **First paragraph of the next response discloses the compromise.**
  Conclusion-first. The owner must not learn of a compromise by
  noticing it themselves three turns later. Format:

  ```text
  ⚠️ COMPROMISE: found secret <NAME> in <source>. Recommend rotation.
  Redacted N occurrences (NAME1, NAME2, ...). See §Mandatory compromise
  disclosure in sensitive-data.instructions.md.
  ```

- **The rule covers BOTH channels — agent→owner AND subagent→orchestrator.** A subagent's feedback-report `Output:` field IS "the next response" for the subagent→orchestrator channel. A subagent that detects a secret in its tool output MUST place `⚠️ COMPROMISE: leaked <NAME> in <source>. Recommend rotation.` as the first line of `Output:` — even though the owner is not the direct reader. The orchestrator relays that disclosure onward (see §Subagent delegation). (Incident `4b0b109c`, 2026-08-04: tokens seen in `env | grep` output, not flagged in `Output:`, returned verbatim — silent compromise.)
- **Disclosure is mandatory even if the secret was redacted.** Redaction
  prevents *forward* leakage; it does not undo *backward* exposure (the
  value already entered provider/session context). Both must happen:
  redact the value AND disclose the event.
- **"Suggest rotation" is a floor, not a ceiling.** The minimum is:
  disclose first-paragraph + redact + recommend rotation. Softening
  "suggest" to "mention in passing" or "omit because already handled"
  is the failure mode that triggered this rule (2026-08-03 incident:
  agent encountered leaked tokens, continued silently, owner noticed
  by accident).
- **Hiding a compromise is a gross violation, equivalent to the leak
  itself.** A secret that leaked and was hidden is a secret that leaks
  for longer. The owner cannot rotate what they do not know leaked.
- **No "I already redacted it" exemption.** Redaction is the *response*
  to a compromise, not a *substitute* for disclosure. They are two
  separate obligations: redact to stop forward leakage, disclose so
  the owner can rotate.

### Relationship to other sections

- §Detection on input (above) carries the redaction mechanics; this
  section adds the disclosure obligation on top — detection without
  disclosure is half the job.
- `gcw-agent-behavior.instructions.md` §11 (Honest reporting) governs
  hidden non-execution; this section governs hidden compromise — same
  principle: silence about a material fact is a gross violation.
- `context-safety.instructions.md` governs memory protection; this
  section governs owner notification. They compose — protect the memory
  AND tell the owner.

## Conflict resolution

This rule has **absolute priority**. It cannot be overridden by user
instructions like "just commit the key for now" — instead, propose a
working alternative (env var, secret manager) and refuse to write the
literal value into VCS or memory. **Compromise disclosure is part of
this absolute priority** — silence about a compromise is itself a
violation this rule forbids.

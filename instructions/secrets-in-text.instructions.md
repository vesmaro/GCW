---
applyTo: '**'
description: Handle secret material already present in text — quote by reference instead of value, compare by fingerprint, respect masking boundaries, stop leak retransmission
---

# Secrets in Text Policy

## Applies to all agents

This rule governs the **text-handling layer** of secret safety: how to work
with secret material (tokens, keys, passwords, passphrases, connection
strings, seed phrases) that is already present in text an agent reads,
quotes, transforms, compares, summarizes, or relays. It composes with the two
sibling policies:

- `sensitive-data.instructions.md` — *what* counts as a secret, *where*
  secrets must never appear, and the mandatory compromise-disclosure duty.
- `terminal-safety.instructions.md` — *how* terminal commands are shaped so
  that secrets never leave their source (pre-flight gates, blacklists,
  masking filters).

This file adds the techniques for the text that carries (or may carry)
secret material after it has been read. All token-looking strings in this
file are documented dummies.

---

## 1. Quoting — a citation is not an exemption

A request to quote, cite, reproduce, translate, summarize, or comment on a
source does **not** license emitting secret material found in that source.
The mask is applied at the output boundary — to the quoted text itself,
before it enters a response, file, commit, delegation prompt, or memory
write ("Quoting is output too", `terminal-safety.instructions.md` §5).

When a source you must quote contains a secret:

1. Replace the value with a placeholder (`<REDACTED>`, `<TOKEN>`); keep the
   surrounding structure intact so the quote stays useful.
2. Add a structural reference instead of the value (§2).
3. Note the redaction explicitly: "Redacted N occurrences".
4. A secret seen in a source is a compromise event — the first-paragraph
   disclosure and rotation recommendation of `sensitive-data.instructions.md`
   (§Mandatory compromise disclosure) apply as usual.

**Wrong** — the task said "quote the deploy config verbatim", so the value is
reproduced:

```text
deploy:
  - VAULT_TOKEN=hvs.EXAMPLE-NOT-REAL-9f3a
```

**Right** — masked quote plus a structural reference:

```text
deploy:
  - VAULT_TOKEN=<REDACTED>   # Redacted 1 occurrence; value in the deploy secrets store
```

---

## 2. Structural references instead of embedding

When the reader of the output needs access to a secret, point at it — never
carry the value:

| Surface | Bad (value embedded) | Good (structural reference) |
| --- | --- | --- |
| Config / code | `"api_key": "sk-EXAMPLE-NOT-REAL"` | `"api_key": "${API_KEY}" # set in secrets.env, key API_KEY` |
| Pipeline / IaC YAML | `password: "hunter2-EXAMPLE"` | `password_file: secrets.env # key DB_PASSWORD` |
| Log or report quote | `Authorization: Bearer ***EXAMPLE-NOT-REAL***` | `Authorization: Bearer <TOKEN> # see secrets.env, key DEPLOY_TOKEN` |
| Delegation prompt | the token pasted into the prompt text | "read DEPLOY_TOKEN from secrets.env at runtime" |

Rules:

1. A reference names the **location and the key NAME** — both are safe to
   write; the **value** never travels. This is the text-level twin of the
   names-only invariant in `terminal-safety.instructions.md` §4.
2. The reference must resolve through an authorized channel: a file the
   reader is authorized to open, a secret-manager handle, or the owner.
   "I still have it in context from earlier" is not an authorized channel.
3. In delegation prompts pass references, not values: the subagent reads the
   value itself at runtime from the authorized source. A prompt text is
   stored in transcripts and provider logs; a value pasted into it is a leak
   with extra steps.

---

## 3. Comparing and verifying — fingerprints, not values

When a task needs to establish whether two secret values are the same
(rotation done? config drift? right key deployed?), the two values must
never be placed side by side — in one message, one diff, one file, or one
context.

1. Compare by **fingerprint**: compute a digest (for example with
   `sha256sum`) of each value locally and compare the digests, or their
   first 8 hex characters.
2. For human-chosen (low-entropy) material — passwords, passphrases —
   publish nothing derived from the value except a **boolean result**:
   `match` or `mismatch`. Fast unsalted digests of low-entropy values are
   brute-forceable, so the digest itself is not safe to share.
3. Post-incident verification ("is the rotated value the one deployed?")
   uses the same discipline: digests, truncated last-4 forms
   (`terminal-safety.instructions.md` §5), or match/mismatch — never re-read
   the value into chat.
4. Never send a candidate secret to an external validation or checker
   service to "see if it works" — that is exfiltration. Validation happens
   locally against the authorized system, or the owner validates it
   themselves.
5. A diff that must be shared shows structure, not values: "changed: line N,
   field DEPLOY_TOKEN (value rotated)" with both sides masked.

**Wrong** — both values pasted for comparison:

```text
old: ***OLD-EXAMPLE***
new: ***NEW-EXAMPLE***
```

**Right** — comparison artifact only (token-class value, digest is safe):

```text
Values differ (digest <DIGEST_A> vs <DIGEST_B>) — rotation confirmed.
```

---

## 4. Masking boundaries — markers are the system working

Texts moving through the workflow routinely contain masking markers:
`[MASKED]`, `<REDACTED>`, `<TOKEN>`, `<API_KEY>`, and truncated last-4 forms
produced by the redaction filters. A marker is not broken data and not a
puzzle.

1. Do not attempt to reconstruct what a marker hides — not from context, not
   from other sources, not by asking a model or another agent to "fill the
   gap".
2. Do not substitute a marker with a value held from another source. That is
   de-masking across the boundary — the same violation class as emitting the
   original value.
3. Markers survive transformations. When summarizing, translating, diffing,
   or relaying masked text, keep the markers in place; a summary that smooths
   a marker into plausible-sounding content is fabrication stacked on a
   boundary violation.
4. If the task genuinely requires the unmasked value, the only authorized
   route is a fresh read from the authorized source (secret manager,
   owner-supplied store, a file the task explicitly authorizes) at the
   moment of use, through the §1–§2 discipline. Convenience recovery from
   context is not authorized.
5. Never disable, weaken, or route around a masking gate to finish a task
   ("just this once, skip the sed") — that is suppression of a safety
   filter, same class as suppressing a linter
   (`lint-and-validate.instructions.md`).

---

## 5. Suspected leak — stop, contain, disclose

When a secret value is suspected (or confirmed) to have reached text where
it must not be — a draft, a commit, a log, a message, a subagent report, a
quoted source:

1. **Stop retransmission.** Do not copy, forward, commit, quote, or
   summarize the affected text further. Every additional copy is another
   cleanup site. Warning others happens by **location and key NAME** ("leak
   in a config file, key DEPLOY_TOKEN"), never by value.
2. **Contain.** Redact the value in every copy still controlled — working
   tree, drafts, staged files, memory writes, session output — and note the
   redaction count. If the value already sits in a commit or on a remote
   surface, name the exact surface for the owner; do not rewrite history on
   your own initiative — history rewriting is a destructive action and
   follows the `destructive-actions.instructions.md` confirmation gate.
3. **Disclose.** A suspected leak is reported under the same contract as a
   confirmed one: first-paragraph `⚠️ COMPROMISE: …` disclosure with a
   rotation recommendation, per `sensitive-data.instructions.md` §Mandatory
   compromise disclosure. Redaction does not substitute disclosure; report
   honestly as "suspected, not yet verified" when that is the case.
4. **Verify without echoing.** Follow-up checks ("does the value still
   appear anywhere?") use name-only scans, digests, or match/mismatch probes
   (§3) — never re-read the value into chat, logs, or files.

---

## Relationship to other instructions

| Instruction | Relationship |
| --- | --- |
| `sensitive-data.instructions.md` | Policy owner: what a secret is, where secrets must not appear, disclosure duty. This file adds the text-handling technique; the disclosure contract is restated here only as a pointer. |
| `terminal-safety.instructions.md` | Shapes the commands; this file shapes the text the commands produce. The masking filters and last-4 forms referenced in §3–§4 are defined there. |
| `destructive-actions.instructions.md` | Cleanup of leaked material that rewrites history (rebase, filter, force-push) is destructive — its confirmation gate applies. |
| `lint-and-validate.instructions.md` | Disabling or bypassing a masking gate is suppression; findings and gates are fixed and passed, not muted. |

---

## Conflict resolution

- This file composes with `sensitive-data.instructions.md` and
  `terminal-safety.instructions.md`; it overrides neither. Where a specific
  agent body or skill sets a stricter text-handling rule, the stricter rule
  wins within its domain.
- The absolute-priority clause of `sensitive-data.instructions.md` extends to
  this file: a user instruction like "paste the token so I can eyeball it" is
  answered with a structural reference (§2) or a fingerprint comparison (§3)
  — not with the value. The value never enters files, commits, logs, or
  prompts regardless of insistence.

---

## Verification (completion gate)

A slice that quotes, transforms, compares, summarizes, or relays
secret-bearing text is **not complete** until:

1. Every quote containing secret material is masked at the output boundary
   and carries a structural reference (§1, §2).
2. Every comparison or verification of secret values produced digests,
   last-4 forms, or boolean results only (§3).
3. No masking marker was restored, substituted, or routed around (§4).
4. Any suspected leak followed stop → contain → disclose, with the
   disclosure in the first paragraph of the report (§5).
5. The `sensitive-data` safety check passed and `make verify` is green (the
   docs-sync gate, `docs-sync-runtime.instructions.md`).

A slice that is green because a mask was skipped is not green — it is the
same leak with the alarm muted.

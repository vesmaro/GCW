---
name: secrets-hygiene
description: (GCW Security) Detect, prevent and remediate secret leakage in code, configs, logs and CI.

user-invocable: false
---

# secrets-hygiene

Used by `GCW: Senior Security Engineer` to keep credentials out of source
control, logs, and chat history.

## What counts as a secret

Passwords, API keys, OAuth/PAT tokens, JWT signing keys, SSH private keys,
GPG keys, cloud access keys, DB connection strings with credentials,
webhook URLs with embedded auth, signed-URL templates, seed phrases /
private keys, internal certificate keys, encryption keys.

## Required controls

- **Storage**: secrets in a secret manager (Vault, AWS SM, GCP SM, Azure

  KV, SOPS-encrypted file). Never in repo, env files committed, wikis,
  chat, or screenshots.

- **Distribution**: short-lived OIDC tokens for CI; instance roles for

  cloud workloads; user-bound creds for humans (no shared accounts).

- **Rotation**: defined rotation period per secret class; rotation drills

  performed.

- **Detection**: pre-commit + CI secret scanners (gitleaks, trufflehog).

  Pre-receive hook blocks pushes containing high-confidence matches.

- **Logging**: pre-scan logs for token-shaped strings; redact at ingest,

  not at view-time.

## Leak response procedure

1. Treat the secret as compromised the moment it touches an untrusted

   surface (repo, log, chat, screenshot).

1. Rotate immediately at the source of truth.
2. Revoke all sessions / tokens issued by the leaked secret.
3. Search history for downstream usage; rotate dependent secrets.
4. Purge from VCS history only after rotation (and only if policy

   allows — usually not necessary, rotation suffices).

1. Postmortem: how it got there, how to prevent.

## Hard rules

- Never commit a real secret "just for now" — use placeholders + env vars.
- Never paste a real secret into chat / PR / issue. Rotate if you do.
- `.env`example files contain only obvious dummies (`sk-EXAMPLE`).
- `--no-verify` is forbidden for hooks that include secret scanning.

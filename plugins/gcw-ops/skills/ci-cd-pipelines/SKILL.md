---
name: ci-cd-pipelines
description: (GCW Ops) Design CI/CD pipelines that are fast, deterministic, and safe to roll back.

user-invocable: false
---

# ci-cd-pipelines

Used by `GCW: SRE/DevOps` to build pipelines that protect production
without slowing teams down.

## Pipeline anatomy

1. **Lint / type-check** — sub-minute, fails fast.
2. **Unit tests** — parallelised, no external deps.
3. **Build artifact** — reproducible (pinned base images, lockfiles).
4. **Integration tests** — services on ephemeral infra (containers).
5. **Security scans** — SAST, dep scan, secret scan (block on high+).
6. **Publish artifact** — signed (cosign / sigstore), immutable tag.
7. **Deploy to staging** — automated.
8. **Acceptance / smoke tests** in staging.
9. **Deploy to prod** — progressive (canary or blue/green); automated

   rollback on SLO regression.

## Required guarantees

- **Reproducible**: same commit → same artifact (no `latest`, no

  unpinned versions).

- **Idempotent**: re-running a stage doesn't corrupt state.
- **Observable**: each stage emits structured logs + duration metric.
- **Cacheable**: deps + build layers cached by lockfile hash.
- **Secret-safe**: secrets injected via OIDC / vault; never in env dumps

  or logs.

## Progressive deploy

- Canary 1% → 10% → 50% → 100%, watching SLO + error budget.
- Automated rollback on: error-rate > baseline + N σ, latency p95 breach,

  saturation.

## Hard rules

- No deploy without passing tests.
- No deploy without a verified rollback path.
- No prod creds in PR-triggered jobs.
- Pipelines live in code, reviewed like any other change.

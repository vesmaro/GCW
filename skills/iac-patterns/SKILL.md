---
name: iac-patterns
description: (GCW Ops) Write infrastructure-as-code (Terraform / Pulumi / Helm / Kustomize) that is modular, reviewable, and safe to apply.

user-invocable: false
---

# iac-patterns

Used by `GCW: SRE/DevOps` to manage infrastructure declaratively without
becoming brittle.

## Principles

- **Declarative over imperative**: describe the desired state; let the tool

  reconcile.

- **Modular**: reusable modules / charts with explicit inputs/outputs.

  Top-level "root" composition is thin.

- **Environment-scoped state**: separate states per env (dev/stage/prod);

  no cross-env reads.

- **Drift-detectable**: `plan`must show zero diff after`apply` (otherwise

  resource is managed outside IaC — fix it).

- **Reviewable**: every change goes through PR with the `plan` posted.
- **Reversible**: prefer create-new + cutover over in-place mutation for

  high-risk resources (DBs, load balancers).

## Required hygiene

- Pin provider versions; renovate them like libraries.
- Use remote state with locking (S3+DynamoDB / GCS / Pulumi service).
- Tag every resource with: owner, env, cost-center, managed-by.
- No secrets in state — use external secret stores referenced by ID.
- `terraform validate`/`pulumi preview` runs in CI.

## Layout

```text

infra/
  modules/             reusable building blocks
  envs/
    dev/    main.tf, terragrunt.hcl
    stage/
    prod/

```

## Hard rules

- Never `terraform apply` from a laptop on prod. Pipeline only.
- Never store provider creds in code; use OIDC / instance profiles.
- Never mutate resources outside IaC (creates drift).
- Destructive changes (`destroy`, replace-by-default resources) require a

  recorded plan review.

---
name: iam-review
description: (GCW Security) Review IAM (roles, policies, bindings) for least privilege and separation of duties.

user-invocable: false
---

# iam-review

Used by `GCW: Senior Security Engineer` to keep identity & access from
becoming `*:*` over time.

## Principles

- **Least privilege**: identity has only the permissions its workload

  needs, on the resources it needs, for the time it needs.

- **Separation of duties**: critical operations require ≥ 2 distinct

  identities (e.g. prod deploy + prod secret read).

- **Workload identity over keys**: prefer OIDC / instance roles /

  workload identity over long-lived access keys.

- **Human ≠ machine**: never share creds between human and service

  identities.

- **Just-in-time elevation**: high-power roles granted on demand with

  approval + expiry.

## Review checklist

- [ ] All `*` actions / resources justified or replaced with explicit list.
- [ ] No wildcard `Principal: *` outside intentional public buckets/APIs.
- [ ] Inline policies replaced with named/managed policies (auditable).
- [ ] Cross-account / cross-project trust scoped to specific roles +

      conditions (`aws:SourceAccount`,`aud` claim).

- [ ] No access keys for human users; SSO with MFA.
- [ ] Service accounts: no token download where workload identity works.
- [ ] Periodic access review documented (quarterly typical).

## Common smells

- `Action: "*"` on production data resources.
- `iam:PassRole` without resource restriction.
- Cross-account assume-role without external-id or source-account condition.
- Long-lived keys with `last-used > 90 days`.
- Identities granted roles via groups they don't need to be in.

## Output schema

```yaml

findings:

  - identity: "role/build-deploy"

    issue: "Has s3:* on all buckets; only needs Get/Put on artifacts/*."
    severity: major
    fix: "Scope actions to s3:GetObject/PutObject; scope resource to arn:.../artifacts/*."

```

## Hard rules

- No new identity with `*:*`.
- No long-lived cloud keys without rotation policy.
- Every grant has an owner and an expiry or a review date.

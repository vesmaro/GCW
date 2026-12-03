---
name: threat-modeling
description: (GCW Security) Threat-model a system using STRIDE; produce a ranked risk list with concrete mitigations.

user-invocable: false
---

# threat-modeling

Used by `GCW: Senior Security Engineer` to surface security risks before
they ship.

## STRIDE quick reference

| Letter | Threat | Property violated | | -------- | ------------------------- | --------------------- | | S | Spoofing | Authentication | | T | Tampering | Integrity | | R | Repudiation | Non-repudiation | | I | Information disclosure | Confidentiality | | D | Denial of service | Availability | | E | Elevation of privilege | Authorisation |

## Procedure

1. **Scope** — what feature/system, what the change adds.
2. **Diagram** — data-flow diagram with trust boundaries marked. Identify

   external entities, processes, data stores, data flows.

1. **Enumerate threats** — walk each component × STRIDE letter; record

   threats that are plausible (not theoretical).

1. **Rank** — score each by likelihood × impact (1-5 each); priority =

   product.

1. **Mitigate** — for each high-rank threat list one or more controls:

   prevent / detect / respond. Mark accepted risks explicitly.

1. **Verify** — define a test or audit that proves the mitigation works.

## Output schema

```yaml

threats:

  - id: T-01

    component: "API Gateway"
    stride: S
    description: "Attacker reuses leaked JWT after logout"
    likelihood: 3
    impact: 4
    priority: 12
    mitigations:

      - "Short JWT TTL (≤15 min) + refresh-token rotation"
      - "Server-side revocation list on logout"

    verification: "test/auth/test_revocation.py"
    status: open

```

## Hard rules

- Threats must be plausible and tied to the actual diagram, not generic.
- "Accept risk" requires named owner and review date.
- Re-run after any change to trust boundaries.

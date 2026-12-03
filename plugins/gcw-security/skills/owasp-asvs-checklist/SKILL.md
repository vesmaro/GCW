---
name: owasp-asvs-checklist
description: (GCW Security) Review code or design against OWASP ASVS Level 1/2 controls and produce a gap list.

user-invocable: false
---

# owasp-asvs-checklist

Used by `GCW: Senior Security Engineer` to verify application security
controls against an industry baseline (OWASP ASVS).

## Levels

- **L1** — opportunistic attacks (default minimum for any internet-facing

  app).

- **L2** — applications that handle sensitive data (target for most

  business apps).

- **L3** — high-assurance (financial, life-safety).

## Core review areas (ASVS chapters)

1. Architecture, design, threat modelling
2. Authentication
3. Session management
4. Access control
5. Validation, sanitization, encoding
6. Stored cryptography
7. Error handling, logging
8. Data protection
9. Communication (TLS, certs)
10. Malicious code, supply chain
11. Business logic
12. Files and resources
13. API and web service
14. Configuration

## Procedure

1. Choose target level (L1 or L2 typically).
2. For each chapter relevant to the change, walk applicable requirements.
3. Mark each: **pass**/**gap**/**N/A** (with reason).
4. For each gap, record the smallest fix and severity.

## Output schema

```yaml

review:
  level: L2
  gaps:

    - asvs: "V2.1.1"

      area: "Authentication"
      finding: "Password length minimum is 6; ASVS requires 12+."
      severity: major
      fix: "Raise minimum to 12; force reset on next login for legacy users."

```

## Hard rules

- Do not claim "ASVS-compliant" without naming the level and chapters

  verified.

- N/A entries require a reason, not silence.
- Cite the ASVS requirement ID for each gap.

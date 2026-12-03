---
name: escalation-routing
description: (GCW) Decide whether to recommend delegation and which agent should execute remediation.

user-invocable: false
---

# Escalation routing

Default behavior: diagnose and report only.

## Routing matrix

- security-root cause -> recommend `cr-specialist-reviewer`(or`code-reviewer` in quick mode)
- architecture/design flaw -> recommend `cr-specialist-reviewer`or`code-reviewer`
- broad code change with implementation required -> recommend `executor`
- test-gap-dominant failures -> recommend `cr-specialist-reviewer`
- performance bottleneck -> recommend `cr-specialist-reviewer`

## Self-fix policy

Only allow self-fix when all true:

- user requested fix explicitly
- confidence >= medium
- change scope is bounded and testable
- rollback path is clear

Otherwise: output delegation recommendation with rationale and exact next command/agent invocation.

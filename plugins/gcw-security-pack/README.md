# 🛡️ gcw-security-pack

Mission bundle: **audit and protection of the delivery** — `gcw-security` + `gcw-ops` + `gcw-code-review`, plus the base unit `gcw-core` (arrives automatically via the R1 closure of the install engine).

```bash
# standalone install
python3 -m installer install gcw-security-pack
```

## K2 call-target pair (standalone-install degradation)

The pack's agents reach their full power only with their `@GCW:` call
targets installed. Installed **standalone**, the following K2 targets are
absent — the R2 degradation report (resolve/install/dry-run) names them
machinereadable, and the operational edges stay soft (fail-open, advisory):

| Absent call target | Lives in | What degrades |
|---|---|---|
| `@GCW: Senior System Engineer` | `gcw-engineering` | the remediation hand-offs of audit findings (the auditor proposes, the SSE implements) |
| `@GCW: Senior Frontend Developer` | `gcw-frontend` | frontend-side remediation hand-offs (the same pair, frontend surface) |
| `@GCW: Git Workflow Specialist` | `gcw-gitops` | release-side enforcement (sign-offs, tag/publication mechanics) |

**The sanctioned full-protection installs:** `gcw-security-pack` + the three
departments above, or the `gcw-delivery` bundle (which carries
`gcw-engineering` and `gcw-gitops`), or the `gcw-it-team` V-A full
organization.

Everything else degrades softly and by name — no silent losses
(install rules R2/R6, canon `canon/registry.md`).

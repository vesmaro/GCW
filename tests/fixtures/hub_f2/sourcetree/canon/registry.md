# fixture canon registry (F2)

Minimal registry mirroring the real record shape (canon/registry.md).
Rule identity is the CR-id; versioning is registry-level (spec 4.4, K-3).

## Records

### CR-041

- **Rule:** Fixture rule - engine runs record the registry digest as install provenance.
- **Scope:** fixture sourcetree
- **Trigger:** always-on core rendering
- **Source:** tests/fixtures/hub_f2
- **Status:** active
- **Always-on:** true
- **Class:** M
- **Distillation:** Fixture always-on record feeding the AGENTS.md digest in every profile.
- **Provenance:** hub-f2 fixtures wave, 2026-11-17.

### CR-042

- **Rule:** Fixture rule - update reports name changed CR-ids, bare hashes only when verbose.
- **Scope:** fixture sourcetree
- **Trigger:** update and rollback reports
- **Source:** tests/fixtures/hub_f2
- **Status:** active
- **Always-on:** true
- **Class:** M
- **Distillation:** А-4 report discipline fixture record.
- **Provenance:** hub-f2 fixtures wave, 2026-11-17.

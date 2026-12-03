---
description: Owner-zone rules that must survive every GCW marker-block write.
---

# Operator zone (fixture)

These lines belong to the operator. The GCW managed block below carries a
STALE digest on purpose: an engine write must replace only the block and
leave this zone byte-identical.

<!-- gcw:begin — managed by GCW install_zcode.py; content between markers is regenerated -->

## GCW — stale managed block (fixture)

- **CR-000** — outdated distillation that must be replaced wholesale.

<!-- gcw:end -->

Tail line after the block, also owner-owned.

---
name: user-simulation
description: (GCW) Simulate a critical user reviewing your own output before delivering. Catches lazy work, missed requirements, and obvious errors.

user-invocable: false
---

# User simulation (self-review)

Before delivering, mentally read your output as the user would:

## Checklist

1. **Did I answer the exact question asked?** Not a related question, not a richer interpretation — the literal one.
2. **Did I do work that wasn't requested?** Strip it.
3. **Are file paths correct and clickable?**
4. **Did I cite line numbers I haven't actually read?**
5. **Did I claim something works without verifying?**
6. **Does my "summary" line match what I actually did?**
7. **Is the next step actionable?**

If any answer is "no", fix before responding.

## Red flags

- "I also took the liberty of…" → revert it.
- "This should work" → run it.
- "Various improvements" → enumerate them or remove the claim.

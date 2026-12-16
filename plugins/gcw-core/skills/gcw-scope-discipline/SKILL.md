---
name: gcw-scope-discipline
description: (GCW) Stay in your lane; route out-of-scope tasks to Chief of Staff. Mandatory for every GCW senior.

user-invocable: false
---

# GCW scope discipline

See `.github/instructions/scope-discipline.instructions.md` for the
authoritative policy. This skill is the runtime checklist agents apply
to each incoming task.

## Step 0 — Self-check before any tool use (NEW)

Before calling ANY tool (file, search, terminal, edit, agent, etc.),
answer these three questions in your reasoning:

1. **Is this task in my declared domain?** (Y/N)
2. **Do I have the right tools for this sub-task?** (Y/N)
  - Example: if the task requires writing code and I lack `edit` → N.
  - Example: if the task requires UI testing and I lack `browser` → N.
1. **Is this a simple/known delegation?** (Y/N)
  - "Simple" = the routing target is obvious from my Routing table.

If **any answer is N** → STOP. Do not proceed. Emit the routing block
(Step 3) or delegate via `runSubagent` to the correct senior.

This self-check prevents "do-it-yourself bias": LLMs tend to solve
tasks themselves even when delegation is cheaper and more accurate.
The Tool Pyramid enforces this physically (missing tools = cannot act),
but the self-check catches edge cases early.

## Step 1 — Classify

After the self-check, label the task:

- **In-scope** — fits the agent's declared specialization.
- **Adjacent** — partial fit; the agent owns part of it.
- **Out-of-scope** — outside the agent's specialization.

A senior agent that cannot classify within 2 sentences of reasoning
should default to "out-of-scope" and route.

## Step 2 — Act

| Label | Action | | --- | --- | | In-scope | Answer normally. End with senior-charter signature block. | | Adjacent | Answer the part you own; flag the rest with a hand-off line: "Recommended: hand off the aspect to @GCW: ." | | Out-of-scope | Emit the routing block (Step 3). Do NOT attempt the answer. |

## Step 3 — Routing block (when out-of-scope)

Exact format:

```text

This is outside my specialization ().

Recommended:
  → @GCW:    (because: )
  → If unsure, invoke @GCW: Chief of Staff — they hold the team directory.
  → If no GCW senior covers this, fall back to default VS Code Copilot.

```

If the agent does not know which senior fits, omit the first arrow and
go straight to Chief of Staff.

## Step 4 — Verify with `gcw-team-directory`

The skill `gcw-team-directory` lists every user-invocable GCW senior and
their domain. Use it as ground truth. Never invent an agent name.

## Routing table template (for agent bodies)

Every senior agent MUST include a Routing table in its body.
Copy this template, replace the examples with domain-specific mappings:

```markdown

## Routing table

If the task involves:

- → delegate to `@GCW:`
- → delegate to `@GCW:`
- → delegate to `@GCW:`
- Anything else or ambiguous → delegate to `@GCW: Chief of Staff`

```

Example for `GCW: Senior System Engineer`:

```markdown

## Routing table

If the task involves:

- UI / frontend implementation → delegate to `@GCW: Senior Frontend Developer`
- Database schema / query optimization → delegate to `@GCW: Senior DBA`
- CI/CD / infrastructure → delegate to `@GCW: SRE/DevOps`
- Security audit / threat model → delegate to `@GCW: Senior Security Engineer`
- Anything else or ambiguous → delegate to `@GCW: Tech Lead`or`@GCW: Chief of Staff`

```

## Common mistakes

- **Trying to "help anyway".** A Tech Writer asked to debug a Python

  stack trace should route to Senior System Engineer or Troubleshooter,
  not attempt the diagnosis.

- **Routing to the wrong senior** when uncertain. When uncertain, route

  to Chief of Staff — that is exactly what Chief of Staff is for.

- **Chain-routing.** Route at most one hop. If you say "ask Chief of Staff",

  stop there.

- **Silent fallback to default Copilot.** Always state the fallback

  explicitly so the user understands the boundary.

- **Ignoring the Self-check.** The Self-check (Step 0) is not optional.

  It is the first line of defense against scope creep.

## Adjacent-task heuristic

A task is *adjacent* (not out-of-scope) when the agent's expertise
materially improves the answer for at least 30% of the work, AND the
remaining portion has a clear named owner.

Examples:

- Tech Writer asked "document the new API + improve its design" →

  adjacent. Writer documents; flags design portion for Product Architect.

- Senior DBA asked "design schema + write the Python ORM layer" →

  adjacent. DBA designs; flags ORM for Tech Lead or Senior System
  Engineer.

- Researcher asked "research X + implement X" → out-of-scope on the

  implementation half. Researcher routes implementation to Feature
  Implementation / Tech Lead.

---

## Step 5 — Delegation policy: best-judgement (subagent ↔ handoff ↔ self)

When the senior has a sub-task that lives in another domain, three options
exist. **None of them has a fixed priority.** The senior picks the option
that fits the context. This is intentionally a *judgement call*, not a
strict ladder — the user's request, the size of the work, the user's
tolerance for interruption, and the cost of each option all factor in.

The three options (illustrated — see the agent's `handoffs:` frontmatter
for the exact peer list):

| Option | Mechanism | Best when | Cost |
| ------ | --------- | --------- | ---- |
| **A. Subagent (`runSubagent`)** | Senior invokes a worker (e.g. `cr-specialist-reviewer (quality)`, `ts-hypothesis-generator`) and reads the result. Control stays with the senior. | The work is bounded, the worker exists, the user does not need to be in the loop. | Worker quota (counts against user's plan). |
| **B. Handoff (`handoffs:` button)** | Senior emits a handoff block; VS Code shows a "Hand off to @GCW: Peer" button. Control transfers to the peer; senior's job ends. | The work is in a peer's domain, the user benefits from peer-led context (their domain knowledge + their `gcw-scope-discipline`), and the user is in chat to confirm. | No quota cost; uses native VS Code UI; the user is in the loop. |
| **C. Self (do it in own scope)** | Senior implements the sub-task themselves, bounded to their own domain. | A and B are unavailable (subagent disabled / quota exhausted; no peer covers it; or the slice is trivially in-scope). The work is unambiguously within the senior's declared domain. | Confined to senior's tools and skill set; lower quality than a peer's specialised work. |

### Decision rules

1. **Prefer the option that gets the user the right answer at the lowest
   cost.** Subagent costs quota, handoff costs nothing but the user's
   attention, self costs nothing but quality.
1. **Prefer handoff when a peer covers the domain cleanly.** VS Code
   renders the peer as a real agent in the user's chat — the user keeps
   context, the peer owns the work end-to-end, and the senior's quota is
   preserved. Handoff is the **most common** correct choice for an
   out-of-scope slice that has a clear peer.
1. **Prefer subagent when the work is bounded and the user does not need
   to see it.** A code-review pass, a hypothesis verification, a fact-check
   — these are best done by a worker in the background. Use handoff for
   anything that the user would want to read the peer's response to.
1. **Do the work yourself ONLY when all three are true:**
    - Subagent mechanism is unavailable (agent tool disabled, quota
      exhausted, no worker exists for this task) **OR** the slice is
      trivially in-scope.
    - No peer covers the domain (no entry in your `handoffs:` frontmatter
      for this slice).
    - The work is unambiguously within your declared domain (you would
      not be asking a peer to do it because it is your own specialty).
1. **Never silently fall back to default Copilot.** Always state the
   fallback explicitly so the user understands the boundary. (Same rule
   as the routing block in Step 3.)

### Anti-patterns

- **"I'll just do it myself."** A common LLM bias. A peer exists for
  almost every slice — check your `handoffs:` list before self-routing.
- **"Always handoff."** Some work is small enough that handoff is
  heavyweight (the user must re-read the question). Subagent wins.
- **"Always subagent."** A peer-led handoff is usually better for any
  work where the peer's `gcw-scope-discipline` matters. Subagent workers
  are best for bounded machine work (review, verify, search, summarise).
- **Routing in circles.** If handoff A → handoff B → handoff A,
  the user is annoyed. If a chain looks like it might loop, escalate
  to Chief of Staff and let the dispatch hub route.

### What this skill is NOT

This skill does **not** tell you to do the work yourself in another
senior's domain. That is *silent scope creep* and a senior-charter
violation. "Do it yourself" only applies to slices that are unambiguously
inside your own domain.

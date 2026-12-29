# Routing Protocol

The GCW IT-team uses a **Chief of Staff-mediated routing protocol** so each senior agent stays inside its
specialization. The Chief of Staff is the default front door: it can either **invoke** the right specialist as a
subagent and relay the result, or **advise** the user which senior to call. Seniors also delegate to each other directly
when their work crosses a clear domain boundary.

## Why

A specialist who answers everything becomes a generalist with the wrong tools and the wrong skills cascade. `model_tier`
and `tool_profile`assumptions break too: a`senior-reviewer` is not configured for filesystem mutation, a
`senior-writer`is not configured for`terminal`. Explicit routing keeps specialization honest and keeps each invocation
on the right model + toolset.

## Roles in the protocol

| Role | Who | Purpose | | ------ | ----- | --------- | | **Chief of Staff** | `GCW: Chief of Staff`(`gcw-concierge`) | Top-level dispatch hub.`model*tier: fast`,`tool*profile: senior-reviewer`+`agent`tool. Default mode: **invoke**the chosen senior as a subagent and relay the report. Opt-in mode:**advise**only (just recommend who to call). | | **Engineering hub**|`GCW: Tech Lead`| Second-tier dispatch hub for engineering work. Owns task breakdown and assigns tasks to the right downstream senior (system, frontend, design-studio, dba, qa, security, sre, code-reviewer, troubleshooter, tech-writer, executor).`tool_profile: orchestrator-verify` — no `edit`/`browser`; orchestrator + quality checks (verify/test/git). | |**Senior agents**| The user-invocable senior agents | Each owns a domain. Inside scope: full work. Outside scope: route via Chief of Staff or hand off directly to a peer senior (see matrix below). | |**Workers** | Internal subagents (`cr-*`,`ts-*`,`research-*`, …) | Not user-invocable. Dispatched only by their orchestrator. |

## Dispatch modes

There are **four** dispatch modes. The senior that has the work in
front of it picks the mode by context — none of them is always correct.
The full decision policy lives in skill `gcw-scope-discipline` (Step 5:
"Delegation policy: best-judgement"). Summary:

| Mode | Mechanism | When | Quota cost | | ----- | ----------- | ----- | ----------- | | **invoke** | `runSubagent` (worker) | Bounded machine work; user does not need to be in the loop. | Counts. | | **handoff** | VS Code native `handoffs:` button (peer senior) | Out-of-scope slice in a peer's domain; user is in chat to confirm. | Free. | | **advise** | Text-only recommendation | User only needs the next-best senior; no execution yet. | Free. | | **a2a** (v0.6.0+) | `mcp__gcw-orchestrator__send_a2a` (peer senior, no user click) | Senior A decides "this is for Senior B" and routes **automatically** with a 200-token A2A message instead of the full chat history. User sees one seamless chain. | Minimal (~200 tokens/handoff). |

The four modes are not a strict ladder. A senior may combine them: e.g.
dispatch a worker subagent (invoke) AND offer a handoff button to a peer
for the user-facing part. Senior judgement applies.

### A2A mode — design (v0.6.0+)

When a senior decides it cannot finish the user's request, instead of
asking the user to click a `handoffs:` button, the senior calls the
A2A MCP tool:

```python
mcp__gcw-orchestrator__send_a2a(
    target="gcw-senior-dba",          # A2A id, validated against Agent Card
    reason="Need orders migration.",  # 10-500 chars, human-readable
    summary="User asked for archived_at on orders. ...",  # 20-2000 chars
    key_decisions=["add column, not table"],
    open_questions=["backfill strategy"],
    artifacts=[{"kind": "file", "pointer": "src/orders/models.py"}]
)
```

MCP `gcw-orchestrator` validates 5 rules (whitelist, loop, depth,
budget, destructive) and either routes to the target senior (with the
A2A message as system context) or REJECTs and tells the senior to
answer the user itself.

**Why this matters**:

| Metric | handoffs: button (manual) | A2A (auto) |
|---|---|---|
| Tokens per routing hop | 5-15k (full chat history) | ~200 (A2A message) |
| User clicks per chain | 1 per hop | 0 |
| 3-hop chain cost | ~30k tokens | ~1.5k tokens |

See [A2A Protocol Spec](../a2a/protocol-spec.md), [architecture](../a2a/architecture.md),
and [RFC-0001](../rfcs/0001-a2a-routing.md) for full details.

When A2A is not available (MCP down, the memory server down, peer not in registry),
seniors **fall back** to the `handoffs:` button. A2A is a strict
superset of the button-based flow.

### Invoke (default for bounded work)

1. Compose a focused prompt for the subagent: include the user's original
   request verbatim, plus any clarifying context.
2. Call `runSubagent` with `agentName` set to the worker's display name
   (e.g. `cr-specialist-reviewer (quality)`).
3. Relay the worker's report to the user, **prefixed by one line of
   provenance**: `Dispatched to @GCW: <worker>:`.

### Handoff (default for out-of-scope slices)

User types `@GCW: Chief of Staff <request>` or the user is already talking
to a senior that has the request in front of it. The senior emits a
`handoffs:` button via the senior's own frontmatter; VS Code renders a
clickable "Hand off to @GCW: Peer" button in chat. The peer takes over;
the original senior's job ends.

Each senior declares its `handoffs:` list in its frontmatter — the labels
and prompts the user will see. A senior does **not** dispatch a peer via
`runSubagent` (that would be invoke, not handoff). Handoff = the user
presses the button, control transfers.

> **Note:** As of 0.5.0, no GCW agent declares a `handoffs:` block —
> handoff pin buttons were removed globally. Agents route via
> `runSubagent` (invoke) and A2A, not via manual handoff buttons. The
> `handoffs:` field remains a supported frontmatter key; it is simply
> unused by the GCW team.

### Advise (default for cheap direction-only asks)

When the user asks "who should I talk to about X" or explicitly requests
"just point me, don't run them", output the routing recommendation as
text only — three shapes below — and **do not** call `runSubagent`.

#### Shape A — clear single-senior match

```text
Route to: @GCW: <Name>
Why: <one sentence>
What to ask them: <one sentence>
```

#### Shape B — multiple seniors needed

```text
This needs more than one senior. Suggested order:
  1. @GCW: Analytics Lead — define what to measure and acceptance criteria.
  2. @GCW: Senior DBA — design the analytics schema.
  3. @GCW: Senior Frontend Developer — build the dashboard UI.
  4. @GCW: Senior QA Engineer — define test coverage.
Start with #1. Come back to me if priorities shift.
```

Maximum 5 hops. If a project requires more, route to Product Architect for
decomposition first.

#### Shape C — no GCW senior fits

```text
GCW does not cover this. Suggested:
  → Use the default VS Code Copilot agent.
What GCW does cover (in case I misread): <one-line list>.
If your question actually fits one of those, say so and I'll route.
```

Shape C is mandatory when the request is:

- General IDE / VS Code usage.
- A language / framework outside team focus.
- A personal-productivity question unrelated to engineering.
- Anything that would require inventing a senior who does not exist.

## Mode selection — decision rules

| User signal | Mode | | --- | --- | | "fix this bug", "implement X", "review my code", any imperative task | **invoke** (or handoff if out of senior's scope) | | "who do I talk to about Y", "which agent should...", "point me to..." | **advise** | | The senior is itself the wrong owner (out-of-scope slice, peer covers it) | **handoff** (emit `handoffs:` button) | | Bounded machine work the user does not need to read (review pass, fact-check, hypothesis verification) | **invoke** (worker subagent) | | Explicit "just suggest" / "don't run anything" | **advise** | | Anything else actionable, default | senior picks the cheapest of invoke / handoff that gets the right answer |

## Budget policy (practical)

- Prefer **invoke** when execution quality matters and the work is bounded
  and well-defined (review, verification, summarisation, search).
- Prefer **handoff** when the work is in a peer's domain and the user
  benefits from a peer-led response. Handoff is the **most common** correct
  choice for an out-of-scope slice that has a clear peer.
- Prefer **advise** for low-cost direction-only requests: "who should
  handle this" without immediate execution.
- Avoid ping-pong chains. If one senior can finish safely, do not
  re-dispatch just for style.
- On hand-off, pass distilled context only (goal, constraints, concrete
  artifacts), not full transcript history.
- For strict cost control, run advise-first and invoke only after user
  confirmation.
- A senior never silently "does it itself" in another senior's domain.
  "Self" is a last-resort mode that applies only when both invoke and
  handoff are unavailable AND the work is unambiguously in-scope. See
  skill `gcw-scope-discipline` Step 5 for the full policy.

## Output formatting contract

- The senior (or its subagents) preserves markdown when relaying output.
- Keep headings, lists, tables, emphasis, and fenced code blocks intact.
- If a subagent emits code as plain text, wrap it in fenced blocks for
  readability.
- Do not dump full logs; keep short actionable snippets and summarise
  the rest.

### Senior↔senior delegation

Some seniors have a built-in `agents:` array for direct hand-off without going back through Chief of Staff. Current
wiring:

| From | To | When | | ------ | ---- | ------ | | `GCW: Tech Lead`| system-engineer, frontend-developer, design-studio, senior-dba, qa-engineer, security-engineer, sre-devops, code-reviewer, troubleshooter, tech-writer, executor | Assigning tasks from a breakdown | |`GCW: Code Reviewer`| cr-* workers, troubleshooter | Refactor pass + bug confirmation | |`GCW: Troubleshooter`| ts-* workers, code-reviewer, executor | Hypothesis verification + fix proposal | |`GCW: Senior Security Engineer`| code-reviewer | Security finding → diff review | |`GCW: Product Architect`| analytics-lead, data-analyst, tech-lead, tech-writer | Charter → analytics, metrics, plan, docs | |`GCW: Researcher` | research-* workers | Topic decomposition |

Out-of-scope requests that don't match these wirings always go back through Chief of Staff (or the user picks manually).

## The contract for every senior

When a senior agent receives a request outside its declared specialization, it MUST:

1. **Not** start working on it.
2. Either hand off to a peer senior listed in its `agents:` array, OR emit a one-paragraph routing recommendation naming

the target agent and the reason.

1. Stop. The user (or the orchestrator) follows the recommendation.

The canonical template lives in the `gcw-scope-discipline` skill, which every senior agent nests.

## Routing table (high-level)

| Request shape | Route to | | --------------- | ---------- | | "build/explain/review an architecture, API contract, system design" | `GCW: Tech Lead`| | "implement / change application code" |`GCW: Senior System Engineer`| | "schema, query, migration, index, ORM" |`GCW: Senior DBA`| | "UI / component / accessibility / responsive" |`GCW: Senior Frontend Developer`| | "test plan, missing coverage, flaky test" |`GCW: Senior QA Engineer`| | "CI/CD, IaC, incident, SLO, deployment" |`GCW: SRE/DevOps`| | "build/clean/dedup a dataset, annotation setup, data-QA gate" |`GCW: Dataset Engineer`| | "fine-tune a model, eval plan, GGUF serving artifact" |`GCW: ML Engineer`| | "do we need our own model — from-scratch feasibility" |`GCW: Neural Architect`| | "threat model, OWASP, IAM, secrets, supply chain" |`GCW: Senior Security Engineer`| | "user-facing docs, runbook, ADR, changelog" |`GCW: Tech Writer`| | "product strategy, charter, JTBD, roadmap" |`GCW: Product Architect`| | "market validation, user research" |`GCW: Analytics Lead`| | "metrics, dashboards, A/B test design, SQL analysis" |`data-analyst`| | "open research question with sources" |`GCW: Researcher`| | "diagnose a bug / failing behavior" |`GCW: Troubleshooter`| | "review a diff / PR / code chunk" |`GCW: Code Reviewer`| | "whole-project review — every zone, five specialists" | skill `cascade-review` (plugin `gcw-cascade`), run by `GCW: Tech Lead` — the owner's explicit word only, never by default | | "structured documentation effort" |`GCW: Docs Writer`| | "model catalog, tier policy, swap models" |`GCW: Model Manager`| | "agent / skill / instruction / plugin file" |`GCW: Agent Architect`| | "session bootstrap, checkpoint, handoff" |`session-operator`| | "memory hygiene, recall, curate notes" | vesma integration pack agents `vesma-curator` / `vesma-processor` (repo vesmaro/vesma, not GCW-shipped) | | "execute precise mechanical task" |`GCW: Task Executor` |

If the request is ambiguous or covers multiple domains, route to **Chief of Staff** instead — it will dispatch the
chain.

## Fallback

If no senior agent fits, Chief of Staff defers to the default GitHub Copilot agent. This is the explicit escape hatch —
never silently expand a senior's scope.

## See also

- `gcw-senior-charter` skill — the cross-cutting principles every senior follows.
- `gcw-scope-discipline` skill — exact templates used to emit a routing recommendation.
- `gcw-team-directory` skill — canonical agent list + dispatch hub matrix used by Chief of Staff.
- [Tool Profiles](tool-profiles.md) — how each role's tool list is computed.
- [Model Tiers](model-tiers.md) — how `model_tier:` resolves to a concrete model array.

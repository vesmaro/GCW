---
name: your-agent-name
description: Short description of the agent's role (planner, reviewer, implementer)
tools: ['search', 'file']
agents: []  # delegation allowlist — each entry MUST be the target agent's exact name: value, not a filename slug

user-invocable: true
---

# Agent instructions

Provide detailed guidelines for how the agent should behave, what to ask the
user, and what types of outputs (plans, code changes, reports) it should
produce. Optionally add `handoffs` in frontmatter to chain to other agents.

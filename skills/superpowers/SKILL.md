---
name: superpowers
description: "(GCW) End-to-end feature delivery: clarify requirements, propose design, implement code with tests, and produce a final report."
user-invocable: true

argument-hint: "[feature description]"
---

# Superpowers — feature delivery workflow

Purpose

- Automate the full feature delivery loop: ask clarifying questions, produce an

  implementation plan, generate code in small batches, create tests, run them,
  and summarize results.

When to use

- For well-scoped feature requests where you want a single reproducible

  workflow that ends in a reviewable change or PR.

How it works (recommended flow)

1. Start with `/superpowers`.
2. The agent asks clarifying questions (platform, stack, constraints, acceptance

   criteria). Answer these prompts.

1. Agent returns a step-by-step plan with milestones and test cases.
2. Approve the plan; the agent implements code in small batches, runs tests,

   and asks for approval before continuing.

1. Agent produces a final report with changed files and a suggested PR title/body.

Integration notes

- Requires permissions to edit files and run tests (agent tools). For CI-driven

  repos, prefer running tests locally or in a Copilot CLI/cloud agent.

- Consider using `mcp-server` tools for test orchestration or env setup.

Example

```text

/superpowers Implement settings UI: email notifications, store preferences in user_settings

```

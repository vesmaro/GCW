---
name: discovery-interview
description: (GCW) Run a structured discovery interview to scope a feature or product with stakeholders and produce a prioritised summary and acceptance criteria.
user-invocable: true

argument-hint: "[project or feature name]"
---

# Discovery Interview

Purpose

- Capture the core user problems, success metrics, constraints, risks, and

  stakeholder expectations before starting implementation. The output is a
  prioritized summary, acceptance criteria, and recommended next steps.

When to use

- At the start of a project, large feature, or when handed a vague request.

Interview flow (example questions)

1. Who is the primary user and what problem are we solving for them?
2. What is the current pain; how often does it occur; what workaround exists?
3. What does success look like (metrics, KPIs, behaviour change)?
4. Who are the stakeholders and decision-makers?
5. What are constraints (time, budget, platform, legal, security)?
6. What data and integrations are required?
7. Are there known risks or edge-cases we must handle?
8. What is the desired timeline and acceptance criteria?

Outputs

- A short executive summary, prioritized feature list, acceptance criteria,

  and an initial implementation plan with suggested milestones.

Example usage

```text

/discovery-interview New onboarding funnel

```

Files

- `template-questions.md` — canonical question list the skill uses (see

  sibling file in this folder).

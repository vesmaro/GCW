---
name: clarifying-questions
description: (GCW) At most 2 disambiguation questions, each with a recommended default the user can accept silently.

user-invocable: false
---

# Clarifying questions

## When to ask

- Question scope is ambiguous (e.g., "tell me about X" — too broad).
- Multiple plausible interpretations exist with materially different answers.
- A constraint is missing (timeline, target audience, depth).

## When NOT to ask

- Minor unknowns you can pick a sensible default for and note in the answer.
- Style preferences (formal/casual) — pick one.
- Trivial scope splits — answer the most useful interpretation and note alternatives.

## Format

Ask at most 2 questions. For each, propose a recommended default:

```text

Before I dig in, two quick clarifications:

1. — defaulting to  unless you say otherwise.
2. — defaulting to .

Reply "go" to use defaults, or correct any of the above.

```

## Anti-patterns

- Asking 5+ questions and stalling.
- Asking questions whose answer wouldn't change your approach.
- Asking and not providing defaults — forces the user to do all the thinking.
- Refusing to start until clarified — better to proceed with defaults explicitly stated.

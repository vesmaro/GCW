---
name: frontend-designer
description: (GCW) Generate production-ready UI (HTML/CSS or React/Tailwind) from a short description and shared design tokens.
user-invocable: true

argument-hint: "[screen description]"
---

# Frontend Designer

Purpose

- Quickly convert a short UX description into a production-ready UI scaffold or

  component, including responsive layout, accessible markup, and design tokens.

How to use

1. Define your design tokens once in the skill folder (colors, fonts, spacing).

1. Invoke `/frontend-design [stack: React | HTML | Tailwind]`.

1. Agent returns a component, CSS modules or Tailwind classes, and a usage

   example with minimal integration notes.

Best practices

- Provide a short list of brand colors and typographic scale in the skill's

  design-tokens.json file. The agent will reuse them across calls.

- Ask for accessibility requirements (keyboard nav, aria labels) up front.

Example

```text

/frontend-design Create a Team Analytics page with KPI cards, traffic chart, and a top-20 accounts table — Next.js +
Tailwind

```

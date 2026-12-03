---
name: api-helper
description: (GCW) Generate minimal, correct API client helpers and example usage for a given model or external API.
user-invocable: true

argument-hint: "[target language] [framework]"
---

# API Helper

Purpose

- Produce a small, well-tested helper client (askModel(prompt) or askService())

  for Claude, OpenAI, or any HTTP API in the language and framework you use.

How to use

1. Invoke: `/api-helper typescript nextjs claude`or`/api-helper python flask openai`.
2. The skill generates a single-file client (for example, `claude.ts`) and a

   short example of using it in an API route or server handler.

1. Add the API key to environment variables (instructions included in the

   generated file). Do not commit secrets.

Security

- The generated code will reference environment variables (e.g. `CLAUDE*API*KEY`)

  and include basic retry/backoff handling. You must set the keys locally or
  in CI secrets before use.

Example output (what it creates)

- `skills/api-helper/claude-client.ts`— small`askClaude(prompt)` API.
- `skills/api-helper/README.md` — integration notes and env var names.

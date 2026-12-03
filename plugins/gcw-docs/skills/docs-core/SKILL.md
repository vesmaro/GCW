---
name: docs-core
description: Umbrella workflow skill for the Documentation Writer plugin — chooses the right authoring agent (planner,
 ## repo, research, frontend, feature-implementation, docs-writer) and the right atomic skill for the task at hand

---

# Documentation workflow (umbrella)

Entry point for the `gcw-docs` plugin. This skill maps a user goal to the
correct agent + atomic skill chain.

## Mandatory invocation

This skill MUST be invoked by the orchestrating senior (Tech Lead or
equivalent) after any slice that touches instructions, skills, agents,
scripts, or models. Invocation is NOT optional — the skill contains the
docs-writer workflow that produces the doc updates. Skipping invocation
= skipping docs-sync = slice incomplete (per
`docs-sync-runtime.instructions.md` completion gate).

## Agent selection

| Goal | Agent | | --- | --- | | Plan a feature or refactor | `planner`| | Map a repository / suggest refactors |`repo`| | Gather external knowledge |`research`| | Build UI / accessible components |`frontend`| | Implement a feature end-to-end |`feature-implementation`| | Write README / docs / tutorials |`docs-writer` |

## Skill selection

- API surface description → `api-helper`
- Stakeholder discovery → `discovery-interview`
- Frontend component spec → `frontend-designer`
- Repository navigation / PR prep → `github-repo-skill`
- Launch / marketing copy → `marketing-pack`
- MCP server scaffolding → `mcp-builder`
- Jupyter notebooks → `notebook-skill`
- New skill packaging → `gcw-skill-creator`
- Long-form / superpowers feature implementation → `superpowers`
- Crawl public web for facts → `web-scraper`
- E2E web app testing → `webapp-testing`

## Quality gates

All output must satisfy the workspace's `markdown`and`docs-structure`
instructions (see `.github/instructions/`). Internal links must be relative.

---

## Docs-writer prompt template (post-slice sync)

When an agent completes an implementation slice that touches code,
configuration, or architecture, it MUST sync documentation before finishing.
This is the full prompt template for invoking `GCW: Docs Writer` via
`runSubagent`. The core rule and completion gate live in
`.github/instructions/docs-sync-runtime.instructions.md`.

### Step 1 — Determine if docs sync is needed

- Did I create, modify, or delete any code files? → YES, sync needed.
- Did I change configuration, schema, or API contracts? → YES, sync needed.
- Did I add or remove dependencies? → YES, sync needed.
- Did I only fix a typo in a comment? → NO, sync N/A.
- Did I only run tests with no code changes? → NO, sync N/A.

If sync is NOT needed, end the response with:

```text
📚 Docs sync: N/A (no documentation-relevant changes)
```

### Step 2 — Compose the docs-writer prompt

If sync IS needed, call `runSubagent` with:

- `agentName`: `"GCW: Docs Writer"`
- Prompt body (include ALL of the following):

```text
Docs sync request from @GCW:

## What changed

- Files modified:
- Nature of change:
- Acceptance criteria impacted:

## What docs need update

- README / getting-started:
- API docs / reference:
- Architecture / ADR:
- Runbooks / ops docs:
- Changelog:

## Context

- Related task ID:
- Breaking changes:
- New dependencies:
- Security implications:

Please update the relevant docs and report back what was changed.
```

### Step 3 — Handle the docs-writer response

- If docs-writer reports success → include in the final response:

  ```text
  📚 Docs sync: completed via @GCW: Docs Writer

  - Updated:
  ```

- If docs-writer reports no docs needed → include:

  ```text
  📚 Docs sync: N/A (docs-writer confirmed no relevant docs)
  ```

- If docs-writer is blocked or needs clarification → escalate to user:

  ```text
  📚 Docs sync: BLOCKED — docs-writer needs decision on
  ```

### Step 4 — Markdown lint gate

Before declaring the slice complete, ensure all Markdown files touched or
created pass basic lint checks:

1. **No duplicate headings** (MD024) — each heading in a file must be unique.
2. **Fenced code blocks must specify language** (MD040) — use ` ```python `, not bare ` ``` `.
3. **Table formatting** (MD060) — consistent pipe spacing, aligned columns.
4. **No trailing whitespace** — trim end of lines.
5. **Consistent list markers** — don't mix `-` and `*` in the same file.

If you find lint issues, fix them BEFORE finishing. Do not suppress with
inline comments unless the issue is a confirmed false positive (e.g.,
intentional duplicate heading in a changelog).

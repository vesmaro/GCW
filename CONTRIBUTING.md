# Contributing

## Workflow

1. **Create a feature branch** from `main`. Do not commit directly to `main`.
  - Naming: `feat/<slug>`, `fix/<slug>`, `docs/<slug>`, `refactor/<slug>`,
     `chore/<slug>`, `hotfix/<slug>` (kebab-case slug).
  - Example: `feat/0.5-handoff-fallback`.
2. **Keep changes focused** — one logical slice per branch. If a slice grows
   past 1-3 files, split it.
3. **Include tests** for any behavior change.
4. **Run local checks** before opening a pull request:

   ```bash
   make lint         # syntax check
   make lint-docs    # markdown lint
   make verify       # repo integrity (manifests, frontmatter, schema)
   make test         # pytest
   ```

5. **Lint/validation findings must be FIXED, not suppressed.** See
   `.github/instructions/lint-and-validate.instructions.md`.
6. **Sync with `main` before opening the PR**:
   `git fetch origin && git rebase origin/main`.
7. **Open a pull request** from the feature branch into `main`.

## Commit message format

Follow **Conventional Commits** (English only, regardless of conversation
language). See `.github/instructions/git-workflow.instructions.md` for the
full spec and examples.

```html
<type>(<scope>): <description>

[optional body]

[optional footer with BREAKING CHANGE / issue refs]
```

Allowed types: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`,
`build`, `chore`, `revert`, `hotfix`.

## Content Rules

- Skills must live under `skills/<name>/SKILL.md`.
- Skill directory name must match `name` in frontmatter.
- Agents must live under `agents/<name>.agent.md`.
- Do not introduce non-standard global install paths for Copilot skills/agents.
- **Public mirror**: what is published is decided by `public-surface.txt` — a new top-level
  directory or file needs a rule there; see [docs/en/public-mirror.md](docs/en/public-mirror.md).

## Pull Requests

- PR title MUST be a conventional commit message
  (e.g. `feat(0.5): add handoffs: to all seniors`).
- Describe the problem and the solution.
- Include **how to verify** (commands the reviewer can run) and the
  **risks** the reviewer should double-check.
- Keep documentation aligned with CLI behavior (post-slice docs sync is
  enforced by `.github/instructions/docs-sync-runtime.instructions.md`).
- **At least one approving review** before merge. The reviewer should be a
  `GCW: Senior System Engineer` (or another user-invocable senior whose
  domain covers the change). For agent-system changes, the reviewer MUST be
  `GCW: Agent Architect`.
- **Squash-merge** by default. Delete the feature branch after merge.
- **Never force-push** to `main`, `release/*`, or any shared branch.

## When in doubt

The full GCW Git workflow is documented in
`.github/instructions/git-workflow.instructions.md`. To temporarily opt
out of the rule (e.g. for a one-off experiment), rename the file to
`git-workflow.instructions.md.disabled` and revert the rename when done.

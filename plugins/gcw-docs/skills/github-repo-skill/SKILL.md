---
name: github-repo-skill
description: (GCW) Read and analyze a repository, suggest refactorings, generate summaries, and propose PRs.
user-invocable: true

argument-hint: "[task or file]"
---

# GitHub / Repo Skill

Purpose

- Enable the agent to navigate a codebase, summarize key modules, identify

  refactoring opportunities, and prepare suggested patches or PR descriptions.

Usage

1. Run `/github-repo-skill summarize` to get a high-level map of the repo.
2. Ask `/github-repo-skill review` to run a focused review and receive

   suggestions and diffs.

1. For automated PR creation in cloud or CLI agents, ensure a `GITHUB_TOKEN`

   with appropriate `repo` permissions is configured and available to the
   agent or the cloud agent harness.

Notes

- Keep the skill read-only unless you explicitly allow the agent to write or

  open PRs. Review patches before merging.

# 🌱 gcw-gitops

Git workflow & release specialist of the GCW IT team.

## Agent

| Agent | Role | Tier |
| --- | --- | --- |
| **GCW: Git Workflow Specialist** | Git workflow, branching model, SemVer versioning, PR workflow, release process (13 steps), hotfix flow (10 steps), tagging policy, branch protection, CI/CD integration, changelog management, multi-release backporting, semantic commit grouping. | `strong-coding` |

## Scope boundary

This specialist owns the **git/workflow/release** aspects of CI/CD — branch
strategy, version bumps, release cuts, hotfix branches, tags, changelog
formation, PR review gating. The **infrastructure** aspects of CI/CD
(runner provisioning, cluster deploy, secrets backend, observability of
pipelines) remain with `@GCW: SRE/DevOps`.

Per the hard routing rule in `scope-discipline.instructions.md`, all git
workflow / release / hotfix / tagging / CI/CD-integration tasks route
here. Other specialists delegate; they do not perform git workflow
operations themselves.

## Skills

Senior charter, git-workflow-detailed (full 13-step release, 10-step
hotfix, backporting procedures), clarifying questions, model routing,
feedback report.

## Status

Scaffolded 2026-07-20 per project policy — relieve other specialists of
git-workflow context load via a dedicated specialist + hard routing rule.

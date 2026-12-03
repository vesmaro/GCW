---
description: "Operate the engineering backlog through the Task Manager — status, list, create, update, close or drop tasks."
argument-hint: "[list | create | update | close | drop | status]"
---

# /gcw-tasks

Quick access to the engineering backlog without picking an agent.

The router maps the first argument to a `GCW: Task Manager` operation:

- `/gcw-tasks` → `status` summary for the current project
- `/gcw-tasks list [owner | status | priority]` → filtered list
- `/gcw-tasks create <id> "<title>" owner=<owner> acceptance="<done when …>" size=<XS|S|M|L> priority=<P0-P3>` → add a task
- `/gcw-tasks update <id> <field>=<value>` → edit one field
- `/gcw-tasks close <id>` → mark done; unblock dependents
- `/gcw-tasks drop <id> "<reason>"` → drop with reason

Hand the parsed command to `@GCW: Task Manager`. If the user needs to plan
new work (not just record it), route to `@GCW: Tech Lead` instead.

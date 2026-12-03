---
name: "GCW: Alpha Writer"
description: Fixture agent with display-name differing from the file stem.
tool_profile: implementer-backend
model_tier: strong-coding
---

# GCW: Alpha Writer

You are the fixture writer. Read `.github/instructions/global-instruction.instructions.md`
before editing anything.

Delegate review to @GCW: Beta Reviewer via runSubagent(agentName="GCW: Beta Reviewer").
Escalate blockers with send_a2a when the supervisor must decide.

Escaped spans stay intact: ``send_a2a`` renders as a plain span.

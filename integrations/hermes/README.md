# Hermes Integration — PROPOSED (not implemented)

**English** | Это предложение на русском — см. [`proposal.md`](proposal.md)

> **Status: PROPOSED.** The Hermes↔VSCode cross-session integration was accepted
> in principle by the Architectural Committee on 2026-07-19 (variant B — an MCP
> server `hermes-bridge-mcp`), but **no installer or GCW-side assets ship here
> yet.** This directory preserves the committee record so the slot exists and
> the work can be picked up without re-discovery.

## What this is

A bridge so a developer working in VS Code can steer their coding agent
sessions from a phone via Hermes (Telegram bot) — sharing one canonical
session identity (`mnemos:session` id) across channels, seeing what happened,
queuing tasks, and (Phase 1) getting real-time corrections.

## Why it is not implemented

Phase 0 was unblocked on 2026-07-30 (mnemos federation Phase 0 landed in
mnemos v2.12.1, cross-host roundtrip verified). The remaining gates live in
**other repositories**, not in GCW:

- `workflow_status` (mnemos #96) — Phase 1 gate (real-time)
- `mnemos_tags` pilot (mnemos #97) — Phase 1 optional
- P0-1 per-agent auth — Phase 1 gate (bidirectional sync), tracked in
  project-mnemos
- The MCP server itself (`hermes-bridge-mcp`) lives in the **agent-platform repo**
  repo (`services/hermes-bridge-mcp/`), not here

GCW's role in this integration is the **agent/skill canon that the bridge
consumes** — it does not own the bridge runtime. Hence this directory holds
the decision record, not a deployable installer.

## Files in this directory (committee record, gathered from sessions)

| File | Source | Purpose |
|---|---|---|
| `proposal.md` | `~/.gcw/architectural-committee/2026-07-19-hermes-vscode-integration.md` | Full ArchCom proposal + decision (RU) |
| `contract.md` | `~/.gcw/architectural-committee/2026-07-19-hermes-vscode-integration-contract.md` | Architectural contract — phases, gates, participants |
| `task-breakdown.md` | `~/.gcw/architectural-committee/2026-07-19-hermes-vscode-integration-task.md` | Task breakdown for the Tech Lead backlog |

## External references (not in this repo)

- ADR (planned — not written yet): `docs/en/adr/0016-hermes-vscode-integration.md`
- Bridge service: agent-platform repo — `services/hermes-bridge-mcp/`
- Hermes chart: agent-platform repo — `deploy/helm/hermes/`

## If you want to build it

This is **not** a `make install-hermes` target today. To make it a real GCW
integration you would: (1) confirm `hermes-bridge-mcp` exposes the Phase 0
tool surface, (2) add an `integrations/hermes/install_hermes.py` that wires
the GCW canon into the bridge's expected layout, (3) add Makefile targets
matching the zcode/pi shape (install/uninstall/list/verify), (4) lift this
README's status from PROPOSED to IMPLEMENTED. Until then, `make hermes-status`
reports the current state.
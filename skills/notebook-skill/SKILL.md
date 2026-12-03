---
name: notebook-skill
description: (GCW) Read and write structured notes in Notion, Google Docs or Obsidian and produce periodic digests.
user-invocable: true

argument-hint: "[workspace or folder]"
---

# Notebook / Docs Skill

Purpose

- Turn an LLM into a persistent researcher by connecting it to your notes

  sources (Notion, Google Docs, Obsidian). The skill can extract key ideas,
  summarize changes, and create digests.

How to use

1. Configure credentials and an MCP server or connector for the chosen service

   (Notion, Google). Avoid committing secrets; use secure input variables.

1. Ask: `/notebook-skill digest last-month "AI Research"` to create a digest.

Notes

- Use resources provided by MCP servers where possible instead of giving the

  agent direct credentials. Keep read-only defaults when running summaries.

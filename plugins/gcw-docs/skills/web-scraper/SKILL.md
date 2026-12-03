---
name: web-scraper
description: (GCW) Guided web crawling and extraction for research tasks (firecrawl). Run in a forked context for safety.
user-invocable: true
context: fork

argument-hint: "[start-URL]"
---

# Web Scraper / Firecrawl

Purpose

- Crawl a site (or a set of pages), extract clean content snippets, and produce

  a structured research summary.

Important

- This skill runs in a forked context by default (`context: fork`). Configure

  allowed domains and respect `robots.txt` and site terms of service.

How to use

1. Provide a seed URL and a goal (for example: `summarize pricing pages`).
2. The skill will crawl the site up to a configurable depth and return a set

   of cleaned excerpts and a summary of findings.

1. For large crawls, use an MCP server or external crawler and give the skill

   the resource endpoint.

Example script

- `scraper-template.py`— a minimal example crawler using`requests` and

  `BeautifulSoup` (install dependencies manually).

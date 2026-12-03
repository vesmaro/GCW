---
name: source-quality
description: (GCW) Heuristics for ranking web sources by authority and recency. Used by web-scout and fact-checker.

user-invocable: false
---

# Source quality

Rate every source on **authority**and**recency** before quoting it.

## Authority tiers

| Tier | Examples | | --- | --- | | **high**| Official docs, RFCs, standards bodies, primary research papers, recognised reference works | |**medium**| Major tech publications, well-known engineering blogs, vendor blog with author credentials, mature OSS project README | |**low**| Random blog posts, content farms, marketing pages without specifics, Stack Overflow answers without citations, AI-generated listicles | |**reject** | Known spam/SEO farms, hallucinated URLs (404), pages that contradict their own headline |

## Recency rules

- For fast-moving topics (LLMs, JS frameworks, security): prefer ≤12 months old.
- For stable topics (algorithms, math, classic CS): age irrelevant.
- If only stale sources exist, note `recency: stale (YYYY-MM)`.

## Cross-reference rule

A claim deserves "verified" status only when supported by ≥2 **independent** sources of `medium` tier or higher. Two
pages of the same site/wiki/vendor do not count as independent.

## Red flags

- Marketing page makes a quantitative claim with no methodology.
- Source cites itself or its own product as evidence.
- "10x faster" without baseline.
- URL exists but page is 404 / paywalled / login-gated — treat as unverifiable.

## Output

When citing in worker output, include the authority tier:

```json

[high] <https://example.org/spec/x> — section 3.2

```

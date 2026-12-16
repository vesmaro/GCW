---
name: diagram-authoring
description: "(GCW Docs) Author diagrams as code using Mermaid, PlantUML, or D2. Pick the right notation per diagram type; embed inline in Markdown or render to SVG/PNG for static docs."
user-invocable: false
---

# Diagram Authoring

Author diagrams as code: pick the right notation for the diagram type,
write it in a fenced code block, and either let the Markdown renderer
display it inline (Mermaid) or render to SVG/PNG for static docs (PlantUML, D2).

## When to apply

- You are about to draw an architecture, sequence, state, or flow diagram.
- A reader needs to grasp a flow, state transition, or component graph.
- Prose alone would take three paragraphs to describe what one diagram shows.

## Notation selection

Pick the notation that best fits the diagram type.

| Diagram type | Preferred | Fallback |
| --- | --- | --- |
| Flowchart / process | Mermaid `flowchart` | D2 |
| Sequence | Mermaid `sequenceDiagram` | PlantUML |
| Class / ER | Mermaid `classDiagram` / `erDiagram` | PlantUML |
| State machine | Mermaid `stateDiagram-v2` | PlantUML |
| Architecture (C4) | Mermaid `C4Context` (basic) | PlantUML C4-PlantUML |
| Gantt / timeline | Mermaid `gantt` | — |
| Mind map | Mermaid `mindmap` | — |
| Generic graph | D2 | Mermaid `flowchart` |

## Procedure

1. **Classify the diagram** by type (flowchart, sequence, state, C4, etc.).
2. **Pick the notation** from the table above. Prefer Mermaid for inline
   rendering; use PlantUML or D2 when Mermaid cannot express the diagram.
3. **Write the source** in a fenced code block with the language tag
   matching the notation (`mermaid`, `plantuml`, `d2`).
4. **Render** if needed: Mermaid renders inline in most Markdown viewers;
   PlantUML and D2 render to SVG/PNG via their CLI tools.
5. **Verify** the diagram renders before committing — a broken diagram is
   worse than no diagram.

## Output

A fenced code block containing the diagram source, with the correct
language tag, that renders in the target viewer.

## Mermaid in Markdown

Mermaid renders inline in GitHub, GitLab, VS Code, and most static-site
generators. Put the source in a fenced block tagged `mermaid`.

````markdown
```mermaid

flowchart TD
    A[Start] --> B{Decision}
    B -->|Yes| C[Action 1]
    B -->|No| D[Action 2]
    C --> E[End]
    D --> E

```
````

Rules:

1. **One diagram per code block.**
2. **Direction declared explicitly**: `TD`, `LR`, `BT`, `RL`.
3. **Labels in square brackets** for nodes, `{}` for decisions, `(())` for circles.
4. **Subgraphs** for grouping; keep nesting ≤ 2 levels.
5. **No more than ~20 nodes** per diagram — split if larger.

## PlantUML

Use when Mermaid cannot express the diagram (advanced UML, deployment,
C4 with details). Render to SVG via PlantUML server or local jar:

```bash
plantuml -tsvg diagram.puml
```

## D2

Use for generic node-edge graphs with strong layout. Render via:

```bash
d2 diagram.d2 diagram.svg
```

## Anti-patterns

- **ASCII art diagrams** — hard to maintain, do not render consistently.
  Use Mermaid instead.
- **Omitting the language tag** on a fenced block — the viewer will not
  know it is a diagram and will render it as plain code.
- **Giant diagrams** with 50+ nodes — the reader cannot follow the flow.
  Split into sub-diagrams.
- **Screenshots of diagrams** — not editable, not diff-friendly. Always
  keep the source.

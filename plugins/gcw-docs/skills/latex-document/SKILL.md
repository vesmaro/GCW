---
name: latex-document
description: (GCW Docs) Author LaTeX documents (articles, reports, theses, papers) with proper class selection, package
 ## discipline, bibliography (BibTeX/biblatex), and reproducible build instructions

---

# LaTeX Document

## When to use

Producing publication-grade documents: academic papers, technical reports, theses, formal specifications, anything that
needs precise typography, math, or citations.

## Class selection

- `article` — short pieces, papers, conference submissions.
- `report` — multi-chapter reports without front-matter ceremony.
- `book` — full books with parts/chapters/front-back-matter.
- Domain-specific (`IEEEtran`,`acmart`,`elsarticle`,`llncs`) — use the publisher's template; do not improvise.

## Package discipline

Minimal load order:

```latex

\documentclass[11pt,a4paper]{article}
\usepackage[utf8]{inputenc}      % or fontspec for XeLaTeX/LuaLaTeX
\usepackage[T1]{fontenc}
\usepackage[english,russian]{babel}  % adjust to document languages
\usepackage{graphicx}
\usepackage{amsmath,amssymb,amsthm}
\usepackage{hyperref}             % LAST among standard packages

```

Rules:

1. **Do not load packages you do not use.**
2. `hyperref`last;`cleveref`after`hyperref`.
3. For modern engines (XeLaTeX/LuaLaTeX) replace `inputenc`+`fontenc`with`fontspec` and pick a Unicode font.
4. Math: `amsmath`always. Numbered equations get labels for`\cref`.

## Bibliography

- Prefer `biblatex`+`biber` over legacy BibTeX unless the journal mandates otherwise.
- One `.bib` file per project; entries sorted alphabetically by key.
- Citation keys: `AuthorYearKeyword`, lowercase, no spaces.

## Build

Reproducible build command (document it in the README):

```bash

latexmk -pdf -interaction=nonstopmode -halt-on-error main.tex

```

For biber:

```bash

latexmk -pdf -bibtex-cond -interaction=nonstopmode main.tex

```

## Output contract

Return the `.tex` source. If multi-file (preamble + chapters + bib), list the files and their relationships clearly.
Always include a one-line build instruction.

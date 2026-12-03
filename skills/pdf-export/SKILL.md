---
name: pdf-export
description: (GCW Docs) Convert Markdown or LaTeX source to high-quality PDF using pandoc, weasyprint, or tectonic. Pick
 ## the right toolchain per source type and document expectations

---

# PDF Export

## Toolchain selection

| Source | Recommended tool | When | | -------- | ----------------- | ------ | | Markdown (simple) | `pandoc`→ wkhtmltopdf / weasyprint | Reports, READMEs, internal docs | | Markdown (complex math) |`pandoc`→ LaTeX → PDF | Technical specs with equations | | LaTeX |`latexmk`or`tectonic`| Papers, theses, books | | HTML |`weasyprint` | Marketing material, styled reports |

## Pandoc baseline (Markdown → PDF via LaTeX)

```bash

pandoc input.md \
  --from gfm \
  --pdf-engine=xelatex \
  --variable=geometry:margin=2cm \
  --variable=mainfont="DejaVu Serif" \
  --variable=monofont="DejaVu Sans Mono" \
  --toc --toc-depth=3 \
  -o output.pdf

```

For documents with Cyrillic, **use XeLaTeX or LuaLaTeX** with a Unicode-aware font (DejaVu Serif, Liberation Serif, CMU
Serif).

## Tectonic (self-contained LaTeX)

```bash

tectonic main.tex

```

No system TeX install required; downloads packages on demand.

## Hard rules

1. **Pin tool versions** when the output is reproducible-critical (CI builds, releases).
2. **No print-only colors at low contrast**. Test with greyscale preview.
3. **Embed fonts** for cross-platform consistency (default in modern toolchains).
4. **Fail loudly on missing references / undefined citations**: pass `-halt-on-error` or check the build log.
5. **Page numbers** required for any document over 4 pages.

## Output contract

Return the build command(s) + any config files (header.tex, defaults.yaml). Document where the output goes and how to
clean intermediates.

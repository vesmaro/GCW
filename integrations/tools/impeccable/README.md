# impeccable — advisory visual pre-pass (owner standalone command)

Mechanical pre-pass for frontend visual acceptance: scans HTML/files/dirs/URLs
with the [pbakaus/impeccable](https://github.com/pbakaus/impeccable) detector
(static Rust binary, no LLM, offline for file scans) and prints a findings
table (severity, rule, snippet).

```bash
# first time (or after losing /tmp): one-time provisioning, checksummed
integrations/tools/impeccable/provision.sh
# run: file / dir / URL
integrations/tools/impeccable/run.sh path/to/index.html
integrations/tools/impeccable/run.sh http://127.0.0.1:8000 --viewport 390x844
# URL scans need a real browser (host chromium is a broken snap-stub)
CHROME_PATH="$HOME/.cache/ms-playwright/chromium-1243/chrome-linux64/chrome" \
  integrations/tools/impeccable/run.sh http://127.0.0.1:8000
```

What it checks: WCAG contrast pairs, cramped insets, touch targets, AI-slop
patterns (gradients, glows, side-tab borders), copy-level nits (em-dash). The
3 style-noise rules we reject (`overused-font`, `icon-tile-stack`,
`kicker-above-heading`) are suppressed in `.impeccable/config.json` here.

Limits (from the 2026-09-30 trial, `docs/references/impeccable-cli-trial-2026-10-01/TRIAL.md`):
element-local only — no grid geometry, no line-wrap orphans, no composition.
A clean run is "no mechanical findings", **never** a quality verdict; ignore
the exit code entirely (trial: worst page exit 0, best page exit 2).
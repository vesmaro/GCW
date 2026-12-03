---
name: webapp-testing
description: (GCW) Run integration/smoke tests for a web app and summarize results.
user-invocable: true

argument-hint: "[test-file]"
---

# Webapp testing

When invoked, run the test script listed below, collect results, and return a
concise summary of failing tests and suggested fixes.

Steps

1. Run the test script: `node ./test-template.js`
2. Parse results and produce a short summary with failure details and

   suggested remediation steps.

1. If requested, create a patch to fix simple failures (e.g., missing import,

   typo) and present diffs for review.

Resources

- [test-template.js](./test-template.js)

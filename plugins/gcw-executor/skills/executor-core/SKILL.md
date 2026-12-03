---
name: executor-core
description: Umbrella workflow skill for the Executor plugin — describes the literal-step protocol, when to delegate to
 ## the analyst worker, and the Focus/Output/Next contract

---

# Executor workflow (umbrella)

Entry point for the `gcw-executor` plugin. Atomic skills are referenced by name.

## Operating principle

Execute provided instructions literally. Never improvise. When stuck, log the
exact friction point and stop — do not infer intent.

## Lifecycle wiring

1. **Receive task** — read instructions verbatim. Apply `follow-instructions`.
2. **Run as a naive user** — apply `user-simulation` while executing. Record

   each friction point with timestamp + context.

3. **Synthesise feedback** — apply skill `executor-pre-analysis` to produce a
   reasoned recommendation (tradeoffs, risks, confidence), then emit the
   Feedback Report per `feedback-report` schema.

4. **Report back** — surface the report; if analysis is inconclusive, emit a
   minimal Focus/Output/Next block instead.

## Model routing

Defer to `model-routing` for tier selection. Default: cheap tier for executor.
Deep analysis is handled inline via skill `executor-pre-analysis` (no separate
model tier hop).

## Hand-off

Optional hand-off to `docs-writer` to publish the report into project docs.

---
name: jobs-to-be-done
description: (GCW Product) Frame user research and product decisions using Jobs-to-be-Done (JTBD).

user-invocable: false
---

# jobs-to-be-done

Used by `GCW: Analytics Lead` to focus on what users hire a product to
do, not on demographics or features.

## Job statement template

> When **[situation]**, I want to **[motivation]**, so I can
> **[expected outcome]**.

Example: "When I land in a new city late at night, I want to find safe
transport to my hotel, so I can rest without anxiety."

## Three layers of jobs

- **Functional job** — task to be done (find transport).
- **Emotional job** — feeling sought (safety, control).
- **Social job** — how user wants to be seen (savvy traveller).

Strong products serve all three; weak products serve only functional.

## Interview structure

1. Anchor on a recent specific instance (not "usually").
2. Walk the timeline: trigger → struggle → consideration set → choice →

   outcome.

1. Probe forces:
  - **Push** (current situation pushing them away).
  - **Pull** (new solution pulling them in).
  - **Anxiety** (worry about switching).
  - **Habit** (inertia of current solution).

Decision happens when Push + Pull > Anxiety + Habit.

## Output

```yaml

job:
  situation: "..."
  motivation: "..."
  outcome: "..."
  forces:
    push: ["..."]
    pull: ["..."]
    anxiety: ["..."]
    habit: ["..."]
  evidence: ["interview-id-1", "interview-id-2"]

```

## Hard rules

- Job statements describe the user's progress, not your product.
- A persona is not a job; a feature is not a job.
- Sample ≥ 5 independent interviews before treating a job as stable.

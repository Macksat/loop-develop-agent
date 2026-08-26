# GitHub Conventions

Loop Engineering's Issue Agent only depends on a small, fixed set of conventions. This repository ships the minimum; extend it for your own project's taxonomy.

## Labels

Source of truth: [.github/labels.yml](../.github/labels.yml), synced by `.github/workflows/sync-labels.yml`.

| Label | Meaning |
|---|---|
| `status:needs-triage` | The only label the Issue Agent applies automatically. Low/medium-risk candidates with a goal, a next action, and no duplicate are filed with this label; a human (or a later run) upgrades it. |
| `status:in-progress` | A run has an active worktree against this Issue. |
| `status:blocked` | A run stopped in a `blocked` terminal state. |
| `status:done` | Merged and closed. |
| `type:task` / `type:bug` / `type:improvement` | Optional classification; the Issue Agent will reuse whichever of these already exist rather than invent new labels. |

The Issue Agent never creates a label that isn't already defined here. If your project needs a richer taxonomy (category, priority, ...), add it to `.github/labels.yml` and reference it from the Design Agent's delegation contract — the skill itself has no opinion beyond `status:needs-triage`.

## Required Issue fields

Every Issue that reaches `ready` (i.e., eligible for the Workspace Agent to create a worktree) needs:

- **Context** — what's true now, why this matters
- **Goal** — what "done" looks like
- **Next action** — the smallest next step; `clarify goal` if genuinely unknown
- **Acceptance criteria** — copied into `delegation_contract.json` by the Design Agent

A candidate missing these is filed with `status:needs-triage` rather than invented facts.

## Duplicate detection

The Issue Agent compares, in order: an explicit Issue number named in the input, normalized title similarity against open Issues, and the `dedupe_query` the Intake Agent derived from the candidate. A confirmed match gets an appended comment, not a new Issue.

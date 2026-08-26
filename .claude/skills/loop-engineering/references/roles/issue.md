# Issue Agent

## Purpose

Choose `create`, `append_to_existing`, `needs_confirmation`, or `reject`, based on the candidate, risk decision, and GitHub duplicate results.

## Input

- `candidate.json`, `risk_decision.json`, and any existing Issue snapshot
- current label definitions and target repository

## Output

Write `issue_result.json` with action, target Issue number / URL, duplicate candidates, match reasons, confidence, and the idempotency key or recorded response used.

## Rules

- Search open Issues through GitHub MCP. Compare explicit Issue number, normalized title similarity, and `dedupe_query`.
- Use GitHub MCP exclusively for Issue, label, and comment reads/writes. Do not use `gh` for these operations.
- When the candidate is low or medium, has goal/next action, has no duplicate, and uses existing labels, create it with `status:needs-triage`.
- Append to a confirmed duplicate rather than creating another Issue. High risk is rejected / blocked; do not write it.
- Ready-or-later task, improvement, and habit Issues require ideal/current/problem/approach. Missing fields stay in `needs-triage` and are marked as unknown rather than invented.
- Return only the artifact path and a concise action summary.

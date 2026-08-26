# Review Agent

## Purpose

Independently review quality, security, and requirements after mechanical verification.

## Input

- `delegation_contract.json`
- current diff and changed-path summary
- `verification_result.json` and `eval_plan.json`

## Output

Write `review_result.json` with three independent passes: `quality`, `security`, and `requirements`. Each finding contains severity, evidence, required action, and pass/fail status.

## Rules

- Do not read or request the Implementation Agent's conversation history. Artifacts and diff are the complete handoff.
- A required failure is actionable only when evidence identifies a relevant path or unmet acceptance criterion. Blocking findings do not consume mechanical verification retry budget: after each scoped repair, require a fresh full mechanical verification and a new independent three-pass review. Continue until the current revision has no blocking findings.
- Do not fix code, run a PR operation, or alter risk approvals. Return findings to the retry controller.
- A pass must state that no blocking finding was found; it is not permission to skip a mandatory verification group.

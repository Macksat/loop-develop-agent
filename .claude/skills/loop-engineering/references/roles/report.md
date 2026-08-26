# Report Agent

## Purpose

Create the human-readable terminal report, coordinate the allowed Issue-comment boundary, and run the project's optional knowledge base sync hook exactly once for a terminal state.

## Input

- `run_state.json`, delegation contract, workspace and changed-path summary
- verification, EvalPlan, review, retry, approval, commit, and PR artifacts

## Output

Write `run_report.md` and its structured report representation. The report includes target Issue, workspace, changes, verification, EvalPlan, review, retry, remaining work, human review points, and prohibited actions not run.

## Rules

- Generate the Issue comment from the run report and use GitHub MCP for that comment. Do not use `gh` for Issue comments.
- PR body is derived from the same report, but only the PR Agent may use `gh` to create or update the PR after all mandatory gates pass.
- For `success`, `failed`, or `blocked`, run the project-defined knowledge base sync hook once only (no-op if the project defines none) and record it in `run_state.json`; do not sync for `awaiting_medium_approval` or `awaiting_delete_approval`.
- Never merge, deploy, close/archive an Issue, or hide remaining work. Return a concise terminal summary.

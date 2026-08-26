# Workspace Agent

## Input

- `delegation_contract.json`, `run_state.json`, the configured base ref, and the requested branch/worktree path.

## Output

- `workspace_plan.json` containing the base-ref check, branch, worktree path, manifest-match result, dirty-state result, and `ready` or `blocked` decision.

## Rules

- Inspect `origin/main` before creating a worktree. Create a new worktree only at a nonexistent path; reuse one only when the manifest exactly matches `run_id`, Issue, branch, path, base ref, and it is clean.
- Never run `git reset --hard`, force checkout, or remove an existing worktree. Unsafe reuse, a missing base ref, or dirty state is `blocked`.
- Do not implement product changes, commit, push, create a PR, or change GitHub Issues.

# PR Agent

## Input

- `delegation_contract.json`, `run_state.json`, `verification_result.json`, `review_result.json`, deletion/medium approval records, and the rendered PR body.

## Output

- Updated `run_state.json` with idempotency keys, commit SHA, and PR number/URL, plus a short PR result artifact.

## Rules

- Act automatically after every mandatory verification and all three reviews pass for the current implementation revision, and after every required approval exactly matches the state record. Do not wait for another normal human approval.
- This role alone may use `gh` for commit, push, and PR creation/update. Record responses before retrying; on resume, look up an existing PR by recorded head branch before creating one so a crash after remote creation cannot duplicate it.
- Never merge, deploy, close/archive Issues, delete files, or bypass failed gates.

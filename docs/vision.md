# Vision

## Why host-native

Most "AI dev loop" tools run as an external process: a CLI or script that spawns a coding agent, watches its output, and drives it through a fixed pipeline. That means duplicating everything the host agent (Claude Code, Codex) already does well — tool use, MCP access, native subagent delegation, context management — and it means the orchestrator is a second, weaker agent standing outside the one doing the real work.

`loop-engineering` takes the opposite approach: it is **not a program that launches Claude Code or Codex**. It is a Skill that runs *inside* a single Claude Code / Codex session. The orchestrating role is the host agent itself; each role in the pipeline (intake, design, implementation, review, ...) is a native subagent delegation, not a subprocess. The repository never shells out to start another agent process.

The Python in `tools/loop_engineering/` exists only for the parts that must be deterministic and auditable: the run state machine, workspace safety checks, the verification command allowlist, and JSON Schema validation. It has no opinion about how to write code, review a diff, or judge risk — that stays with the LLM roles, because those are judgment calls, not deterministic computations.

## Why the safety gates look like this

A loop that can create Issues, write code, and open PRs without stopping is only trustworthy if a small number of things are genuinely non-negotiable:

- **Risk-gated autonomy.** Low risk work should not need a human in the loop for every step; that defeats the point. Medium risk work should proceed after mitigation is designed, but only starts implementation with an explicit `approve_medium_risk`. High risk work never gets automated — it's rejected or blocked with a reason.
- **Deletion is always a stop.** Modifying files is reversible through git. Deleting a file the human didn't ask to delete is the one implementation action that deserves its own approval gate, every time, regardless of risk level.
- **Bounded mechanical retry, unbounded review.** A failing test or lint rule gets a small, fixed number of automatic repair attempts (two, per group) before the run gives up — infinite retry loops on a broken mechanical gate waste time and hide a design problem. An independent review finding is different: it has no retry ceiling, because giving up on an unresolved quality or security finding just to respect a retry budget is the wrong tradeoff. The loop keeps repairing and re-reviewing until the finding is gone.
- **One role owns write access to GitHub's remote state.** Only the PR Agent may `push` or create/update a PR with `gh`. Every other role that touches GitHub does so read-only or through the GitHub MCP server for Issue/label/comment operations. This keeps the "who can change what's visible to other people" surface to one auditable role.
- **Merge is never automated.** The loop's job ends at a reviewable PR. A human approving and merging that PR is the one normal checkpoint every successful run passes through.

## Why artifacts instead of transcripts

Each role in the pipeline receives a small number of schema-validated JSON/Markdown artifacts — never the full conversation history of the roles before it. This is not just a token-budget optimization. It means:

- A review role judging the implementation never inherits the implementer's own justification for why a shortcut was fine — it only sees the diff and the verification results, which is what an external reviewer would see too.
- Every handoff between roles is inspectable after the fact, because the artifact that crossed the boundary is a file, not a transcript.
- Resuming a run after an approval gate or interruption doesn't require replaying a conversation — it requires re-reading `run_state.json` and the artifacts already on disk.

## What this is not

This is not a task manager, a personal knowledge base, or a life-organization system. Those are legitimate, separate concerns — see [life-management-agent](https://github.com/macksat/life-management-agent) for that. `loop-engineering` is deliberately scoped to one thing: turning a bounded, low/medium-risk change request into a reviewable pull request, safely, inside whatever coding agent you already use.

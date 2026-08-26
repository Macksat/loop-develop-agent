"""Render concise, versionable terminal reports from run state artifacts."""

from __future__ import annotations

from .run_state import LoopRunState


def render_run_report(state: LoopRunState) -> str:
    operations = ", ".join(sorted(state.operations)) or "not recorded"
    return "\n".join(
        [
            f"# Loop Engineering run {state.run_id}",
            "",
            f"- Target issue: #{state.target_issue}",
            f"- Status: {state.status}",
            f"- Workspace: {state.workspace_path or 'not created'}",
            f"- Recorded operations: {operations}",
            f"- Verification retry counts: {state.verification_retry_counts}",
            f"- Repair attempts (audit total): {state.repair_attempt_total}",
            f"- Review rounds: {state.review_round}",
        ]
    )

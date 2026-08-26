from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.loop_engineering.models import (
    DelegationContract,
    EvalCase,
    EvalPlan,
    LoopRunReport,
)
from tools.loop_engineering.run_state import (
    IdempotencyConflict,
    InvalidStateTransition,
    LoopRunState,
    ResumeMismatch,
    load_run_state,
    save_run_state,
)
from tools.loop_engineering.schema_validation import (
    SchemaValidationError,
    assert_valid_artifact,
    load_schema,
    validate_artifact,
)


class LoopEngineeringArtifactTests(unittest.TestCase):
    def test_contract_and_eval_plan_are_json_serialisable(self) -> None:
        contract = DelegationContract(
            run_id="issue-85-abc",
            target_issue=85,
            purpose="Implement one scoped contract",
            scope=["schemas/"],
            out_of_scope=["GitHub writes"],
            prohibited_actions=["push", "merge"],
            acceptance_criteria=["Schema is validated"],
            verification_groups=["pytest", "lint", "typecheck"],
            retry_limit=2,
            report_format="markdown",
            human_review_points=["Review PR"],
            allowed_paths=["schemas/"],
            base_ref="origin/main",
            workspace_path="/tmp/worktree",
        )
        plan = EvalPlan(
            run_id=contract.run_id,
            target_issue=85,
            policy="draft",
            cases=[
                EvalCase(
                    id="state-transition",
                    level="unit",
                    requirement="Invalid state transitions fail",
                    fixture="fresh state",
                    harness="pytest",
                    expected_result="ValueError",
                    exit_semantics="nonzero on a failing assertion",
                )
            ],
        )
        self.assertEqual("issue-85-abc", contract.to_dict()["run_id"])
        self.assertEqual("state-transition", plan.to_dict()["cases"][0]["id"])
        assert_valid_artifact(contract.to_dict(), "delegation_contract.schema.json")
        assert_valid_artifact(plan.to_dict(), "eval_plan.schema.json")
        with self.assertRaises(ValueError):
            DelegationContract(**{**contract.to_dict(), "retry_limit": 3})

    def test_report_requires_explicit_safety_boundary(self) -> None:
        with self.assertRaises(ValueError):
            LoopRunReport(
                run_id="issue-85-abc", target_issue=85, status="success", workspace="/tmp/worktree",
                changes=[], verification={}, eval_plan="eval_plan.json", review={},
                verification_retry_counts={}, repair_attempt_total=0, review_round=0,
                remaining_work=[], human_review_points=[], prohibited_actions_not_run=[],
            )

    def test_load_schema_blocks_path_traversal(self) -> None:
        with self.assertRaises(ValueError):
            load_schema("../issue.schema.json")

    def test_schema_validation_reports_missing_property_and_additional_property(self) -> None:
        issues = validate_artifact({"base_ref": "origin/main", "unexpected": True}, "loop_engineering_config.schema.json")
        messages = " ".join(str(issue) for issue in issues)
        self.assertIn("missing required property 'worktree_root'", messages)
        self.assertIn("additional property is not allowed", messages)
        with self.assertRaises(SchemaValidationError):
            assert_valid_artifact({"base_ref": "main"}, "loop_engineering_config.schema.json")


class LoopRunStateTests(unittest.TestCase):
    def make_state(self) -> LoopRunState:
        return LoopRunState.create(
            run_id="issue-85-abc",
            target_issue=85,
            risk_level="low",
            branch="loop-engineering/issue-85-issue-85-abc",
            workspace_path="/tmp/loop-develop-agent-worktrees/issue-85-abc",
        )

    def test_happy_path_transitions_are_recorded(self) -> None:
        state = self.make_state()
        for next_state in ("issue_created_or_appended", "design", "eval_plan", "risk_recheck", "workspace", "implementation", "verify"):
            state.transition(next_state, reason=f"entered {next_state}")
        self._pass_all_verification(state)
        state.transition("review")
        self._pass_all_reviews(state)
        state.transition("pr")
        state.record_operation("pull-request", key="pr:85:head", result={"number": 99})
        state.transition("success", reason="PR created")
        self.assertTrue(state.is_terminal)
        self.assertEqual("success", state.status)
        self.assertTrue(state.can_create_pr)

    def test_verification_retry_is_two_per_group_and_resets_on_pass(self) -> None:
        state = self.make_state()
        with self.assertRaises(InvalidStateTransition):
            state.transition("implementation")
        self._enter_verify(state)
        state.record_verification_result("pytest", "failed")
        state.schedule_verification_repair("pytest")
        self.assertEqual(1, state.verification_retry_counts["pytest"])
        state.transition("verify")
        state.record_verification_result("pytest", "passed")
        self.assertEqual(0, state.verification_retry_counts["pytest"])
        self.assertIn("retry budget reset", state.history[-1]["reason"])
        state.record_verification_result("lint", "failed")
        state.schedule_verification_repair("lint")
        state.transition("verify")
        state.record_verification_result("lint", "failed")
        state.schedule_verification_repair("lint")
        state.transition("verify")
        state.record_verification_result("lint", "failed")
        state.schedule_verification_repair("lint")
        self.assertEqual("failed", state.status)
        self.assertEqual(2, state.verification_retry_counts["lint"])

    def test_verification_repair_cannot_bypass_retry_controller(self) -> None:
        state = self.make_state()
        self._enter_verify(state)
        state.record_verification_result("pytest", "failed")
        with self.assertRaises(InvalidStateTransition):
            state.transition("implementation")

    def test_contract_retry_limit_is_persisted_and_enforced(self) -> None:
        for limit in (0, 1, 2):
            with self.subTest(limit=limit):
                state = LoopRunState.create(
                    run_id=f"issue-85-limit-{limit}", target_issue=85, risk_level="low",
                    branch=f"loop-engineering/issue-85-issue-85-limit-{limit}",
                    workspace_path="/tmp/worktree", mechanical_retry_limit=limit,
                )
                self._enter_verify(state)
                state.record_verification_result("pytest", "failed")
                state.schedule_verification_repair("pytest")
                if limit == 0:
                    self.assertEqual("failed", state.status)
                    continue
                self.assertEqual("implementation", state.status)
                for retry in range(1, limit + 1):
                    state.transition("verify")
                    state.record_verification_result("pytest", "failed")
                    state.schedule_verification_repair("pytest")
                    if retry == limit:
                        self.assertEqual("failed", state.status)
                    else:
                        self.assertEqual("implementation", state.status)

    def test_review_retries_are_unbounded_but_must_reverify_before_pr(self) -> None:
        state = self.make_state()
        self._enter_verify(state)
        self._pass_all_verification(state)
        state.transition("review")
        self._pass_all_reviews(state, requirements=["REQ-1"])
        state.transition("implementation")
        state.transition("verify")
        self._pass_all_verification(state)
        state.transition("review")
        self._pass_all_reviews(state, security=["SEC-1"])
        state.transition("implementation")
        state.transition("verify")
        self._pass_all_verification(state)
        state.transition("review")
        self._pass_all_reviews(state)
        self.assertEqual(3, state.review_round)
        self.assertTrue(state.can_create_pr)
        state.transition("pr")

    def test_completed_review_cannot_clear_blockers_without_new_revision(self) -> None:
        state = self.make_state()
        self._enter_verify(state)
        self._pass_all_verification(state)
        state.transition("review")
        self._pass_all_reviews(state, requirements=["REQ-1"])
        with self.assertRaises(InvalidStateTransition):
            state.record_review_result("requirements", [])
        with self.assertRaises(InvalidStateTransition):
            state.transition("pr")
        state.transition("implementation")
        state.transition("verify")
        self._pass_all_verification(state)
        state.transition("review")
        self._pass_all_reviews(state)
        self.assertTrue(state.can_create_pr)

    def test_pr_requires_current_gates_and_recorded_operation(self) -> None:
        state = self.make_state()
        self._enter_verify(state)
        with self.assertRaises(InvalidStateTransition):
            state.transition("review")
        self._pass_all_verification(state)
        state.transition("review")
        with self.assertRaises(InvalidStateTransition):
            state.transition("pr")
        self._pass_all_reviews(state)
        state.transition("pr")
        with self.assertRaises(InvalidStateTransition):
            state.transition("success")
        state.record_operation("pull-request", key="pr:85:head", result={"number": 99})
        state.transition("success")

    def test_medium_and_delete_approval_gates_require_explicit_matches(self) -> None:
        state = LoopRunState.create(
            run_id="issue-85-medium", target_issue=85, risk_level="medium",
            branch="loop-engineering/issue-85-issue-85-medium", workspace_path="/tmp/worktree",
        )
        for next_state in ("issue_created_or_appended", "design", "eval_plan", "risk_recheck"):
            state.transition(next_state)
        state.transition("awaiting_medium_approval")
        with self.assertRaises(InvalidStateTransition):
            state.transition("workspace")
        state.approve_medium_risk()
        state.transition("workspace")
        state.transition("implementation")
        state.require_delete_approval(["obsolete.py"])
        with self.assertRaises(InvalidStateTransition):
            state.transition("verify")
        with self.assertRaises(ValueError):
            state.approve_delete(["different.py"])
        state.approve_delete(["obsolete.py"])
        state.transition("verify")

    def test_non_low_risk_cannot_skip_approval_or_use_unbound_branch(self) -> None:
        with self.assertRaises(ValueError):
            LoopRunState.create(
                run_id="issue-85-branch", target_issue=85, risk_level="low", branch="main",
                workspace_path="/tmp/worktree",
            )
        state = LoopRunState.create(
            run_id="issue-85-high", target_issue=85, risk_level="high",
            branch="loop-engineering/issue-85-issue-85-high", workspace_path="/tmp/worktree",
        )
        for next_state in ("issue_created_or_appended", "design", "eval_plan", "risk_recheck"):
            state.transition(next_state)
        with self.assertRaises(InvalidStateTransition):
            state.transition("workspace")

    def test_wiki_sync_is_once_and_only_after_terminal_state(self) -> None:
        state = self.make_state()
        with self.assertRaises(InvalidStateTransition):
            state.mark_knowledge_synced()
        state.transition("blocked")
        state.mark_knowledge_synced()
        with self.assertRaises(IdempotencyConflict):
            state.mark_knowledge_synced()

    def test_resume_refuses_different_manifest_and_terminal_state(self) -> None:
        state = self.make_state()
        with self.assertRaises(ResumeMismatch):
            state.assert_resume_matches(target_issue=86, branch=state.branch, workspace_path=state.workspace_path)
        state.transition("issue_created_or_appended")
        state.transition("design")
        state.transition("eval_plan")
        state.transition("risk_recheck")
        state.transition("blocked")
        with self.assertRaises(ResumeMismatch):
            state.assert_resume_matches(target_issue=85, branch=state.branch, workspace_path=state.workspace_path)

    def test_operation_records_are_idempotent_and_conflicts_are_rejected(self) -> None:
        state = self.make_state()
        result = {"issue": 85}
        self.assertEqual(result, state.record_operation("issue-comment", key="comment:85:run", result=result))
        self.assertEqual(result, state.record_operation("issue-comment", key="comment:85:run", result={"ignored": True}))
        with self.assertRaises(IdempotencyConflict):
            state.record_operation("issue-comment", key="different", result=result)

    def test_state_round_trips_through_validated_atomic_json(self) -> None:
        state = self.make_state()
        state.transition("issue_created_or_appended")
        state.record_operation("issue-read", key="issue:85", result={"number": 85})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run_state.json"
            save_run_state(state, path)
            reloaded = load_run_state(path)
            self.assertEqual(state.to_dict(), reloaded.to_dict())
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual("issue-85-abc", payload["run_id"])

    def test_resume_preserves_current_retry_counter(self) -> None:
        state = self.make_state()
        self._enter_verify(state)
        state.record_verification_result("pytest", "failed")
        state.schedule_verification_repair("pytest")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run_state.json"
            save_run_state(state, path)
            reloaded = load_run_state(path)
        self.assertEqual(1, reloaded.verification_retry_counts["pytest"])
        self.assertEqual("pytest", reloaded.pending_verification_repair_group)

    def test_resume_rejects_tampered_pending_repair_marker(self) -> None:
        state = self.make_state()
        self._enter_verify(state)
        state.record_verification_result("pytest", "failed")
        state.schedule_verification_repair("pytest")
        payload = state.to_dict()
        payload["pending_verification_repair_group"] = "not-a-required-group"
        with self.assertRaises(ResumeMismatch):
            LoopRunState.from_dict(payload)

    def test_v1_state_migrates_retry_history_without_resetting_it(self) -> None:
        state = self.make_state().to_dict()
        state["version"] = 1
        state["retry_count"] = 1
        for key in (
            "required_verification_groups", "implementation_revision", "verification_results",
            "verification_retry_counts", "repair_attempt_total", "review_round", "review_results",
        ):
            state.pop(key)
        migrated = LoopRunState.from_dict(state)
        self.assertEqual(2, migrated.version)
        self.assertEqual(1, migrated.repair_attempt_total)
        self.assertEqual({"pytest": 0, "lint": 0, "typecheck": 0}, migrated.verification_retry_counts)

    def test_corrupt_state_is_rejected_before_resume(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run_state.json"
            path.write_text('{"run_id": "bad"}', encoding="utf-8")
            with self.assertRaises(SchemaValidationError):
                load_run_state(path)

    def _enter_verify(self, state: LoopRunState) -> None:
        for next_state in ("issue_created_or_appended", "design", "eval_plan", "risk_recheck", "workspace", "implementation", "verify"):
            state.transition(next_state)

    def _pass_all_verification(self, state: LoopRunState) -> None:
        for group in state.required_verification_groups:
            state.record_verification_result(group, "passed")

    def _pass_all_reviews(
        self,
        state: LoopRunState,
        *,
        quality: list[str] | None = None,
        security: list[str] | None = None,
        requirements: list[str] | None = None,
    ) -> None:
        state.record_review_result("quality", quality or [])
        state.record_review_result("security", security or [])
        state.record_review_result("requirements", requirements or [])


if __name__ == "__main__":
    unittest.main()

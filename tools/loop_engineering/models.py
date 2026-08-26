"""Portable, JSON-serialisable artifacts passed between Loop Engineering roles."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

EvalPolicy = Literal["draft", "enforced"]
EvalLevel = Literal["unit", "integration", "end-to-end", "review"]
RunTerminalStatus = Literal[
    "success", "failed", "blocked", "awaiting_medium_approval", "awaiting_delete_approval"
]


@dataclass(frozen=True)
class DelegationContract:
    """The complete, intentionally small context passed to one role."""

    run_id: str
    target_issue: int
    purpose: str
    scope: list[str]
    out_of_scope: list[str]
    prohibited_actions: list[str]
    acceptance_criteria: list[str]
    verification_groups: list[str]
    retry_limit: int
    report_format: str
    human_review_points: list[str]
    allowed_paths: list[str]
    base_ref: str
    workspace_path: str

    def __post_init__(self) -> None:
        if self.target_issue < 1:
            raise ValueError("target_issue must be positive")
        if not self.run_id or not self.purpose:
            raise ValueError("run_id and purpose are required")
        if not self.scope or not self.acceptance_criteria or not self.allowed_paths:
            raise ValueError("scope, acceptance_criteria, and allowed_paths must not be empty")
        if self.base_ref != "origin/main":
            raise ValueError("base_ref must be origin/main")
        if not 0 <= self.retry_limit <= 2:
            raise ValueError("retry_limit must be between 0 and 2")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EvalCase:
    id: str
    level: EvalLevel
    requirement: str
    fixture: str
    harness: str
    expected_result: str
    exit_semantics: str
    owner: str = "evals-agent"

    def __post_init__(self) -> None:
        if not all((self.id, self.requirement, self.harness, self.expected_result, self.exit_semantics)):
            raise ValueError("EvalCase requires id, requirement, harness, expected_result, and exit_semantics")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EvalPlan:
    run_id: str
    target_issue: int
    policy: EvalPolicy
    cases: list[EvalCase] = field(default_factory=list)
    uncovered_requirements: list[str] = field(default_factory=list)
    implementation_tasks: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.target_issue < 1 or not self.run_id:
            raise ValueError("run_id and a positive target_issue are required")
        if self.policy not in ("draft", "enforced"):
            raise ValueError("policy must be draft or enforced")
        ids = [case.id for case in self.cases]
        if len(ids) != len(set(ids)):
            raise ValueError("EvalCase ids must be unique")

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "target_issue": self.target_issue,
            "policy": self.policy,
            "cases": [case.to_dict() for case in self.cases],
            "uncovered_requirements": list(self.uncovered_requirements),
            "implementation_tasks": list(self.implementation_tasks),
        }


@dataclass(frozen=True)
class LoopRunReport:
    """Terminal or approval-gated summary, safe to turn into an Issue comment or PR body."""

    run_id: str
    target_issue: int
    status: RunTerminalStatus
    workspace: str
    changes: list[str]
    verification: dict[str, str]
    eval_plan: str
    review: dict[str, str]
    verification_retry_counts: dict[str, int]
    repair_attempt_total: int
    review_round: int
    remaining_work: list[str]
    human_review_points: list[str]
    prohibited_actions_not_run: list[str]

    def __post_init__(self) -> None:
        allowed = {"success", "failed", "blocked", "awaiting_medium_approval", "awaiting_delete_approval"}
        if self.status not in allowed:
            raise ValueError(f"unsupported report status: {self.status}")
        if self.target_issue < 1 or not self.run_id or not self.workspace or not self.eval_plan:
            raise ValueError("run_id, target_issue, workspace, and eval_plan are required")
        if any(count < 0 or count > 2 for count in self.verification_retry_counts.values()):
            raise ValueError("verification retry counts must be between 0 and 2")
        if self.repair_attempt_total < 0 or self.review_round < 0:
            raise ValueError("repair_attempt_total and review_round must not be negative")
        if not self.prohibited_actions_not_run:
            raise ValueError("prohibited_actions_not_run must document the safety boundary")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

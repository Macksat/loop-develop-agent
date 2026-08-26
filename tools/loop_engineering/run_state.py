"""Safe, resumable local state for a single Loop Engineering run."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from .schema_validation import assert_valid_artifact

RunStatus = Literal[
    "intake", "issue_created_or_appended", "design", "eval_plan", "risk_recheck",
    "awaiting_medium_approval", "workspace", "implementation", "verify", "review",
    "awaiting_delete_approval", "pr", "success", "failed", "blocked",
]

TERMINAL_STATES = frozenset({"success", "failed", "blocked"})
APPROVAL_STATES = frozenset({"awaiting_medium_approval", "awaiting_delete_approval"})
REQUIRED_REVIEW_PASSES = frozenset({"quality", "security", "requirements"})
DEFAULT_VERIFICATION_GROUPS = ("pytest", "lint", "typecheck")

_TRANSITIONS: dict[str, frozenset[str]] = {
    "intake": frozenset({"issue_created_or_appended", "blocked", "failed"}),
    "issue_created_or_appended": frozenset({"design", "blocked", "failed"}),
    "design": frozenset({"eval_plan", "blocked", "failed"}),
    "eval_plan": frozenset({"risk_recheck", "blocked", "failed"}),
    "risk_recheck": frozenset({"workspace", "awaiting_medium_approval", "blocked", "failed"}),
    "awaiting_medium_approval": frozenset({"workspace", "blocked"}),
    "workspace": frozenset({"implementation", "blocked", "failed"}),
    "implementation": frozenset({"verify", "awaiting_delete_approval", "blocked", "failed"}),
    "awaiting_delete_approval": frozenset({"verify", "blocked"}),
    "verify": frozenset({"review", "implementation", "failed", "blocked"}),
    "review": frozenset({"pr", "implementation", "failed", "blocked"}),
    "pr": frozenset({"success", "failed", "blocked"}),
    "success": frozenset(),
    "failed": frozenset(),
    "blocked": frozenset(),
}


class InvalidStateTransition(ValueError):
    pass


class ResumeMismatch(ValueError):
    pass


class IdempotencyConflict(ValueError):
    pass


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


@dataclass
class LoopRunState:
    version: int
    run_id: str
    target_issue: int
    risk_level: Literal["low", "medium", "high"]
    status: RunStatus
    base_ref: str
    branch: str
    workspace_path: str
    required_verification_groups: list[str] = field(default_factory=lambda: list(DEFAULT_VERIFICATION_GROUPS))
    mechanical_retry_limit: int = 2
    pending_verification_repair_group: str = ""
    implementation_revision: int = 0
    verification_results: dict[str, dict[str, Any]] = field(default_factory=dict)
    verification_retry_counts: dict[str, int] = field(default_factory=dict)
    repair_attempt_total: int = 0
    review_round: int = 0
    review_results: dict[str, dict[str, Any]] = field(default_factory=dict)
    history: list[dict[str, Any]] = field(default_factory=list)
    operations: dict[str, dict[str, Any]] = field(default_factory=dict)
    medium_risk_approved: bool = False
    deletion_paths: list[str] = field(default_factory=list)
    approved_delete_paths: list[str] = field(default_factory=list)
    knowledge_synced: bool = False

    @classmethod
    def create(
        cls,
        *,
        run_id: str,
        target_issue: int,
        risk_level: Literal["low", "medium", "high"],
        branch: str,
        workspace_path: str,
        base_ref: str = "origin/main",
        required_verification_groups: tuple[str, ...] = DEFAULT_VERIFICATION_GROUPS,
        mechanical_retry_limit: int = 2,
    ) -> LoopRunState:
        expected_branch = f"loop-engineering/issue-{target_issue}-{run_id}"
        if not run_id or target_issue < 1 or not workspace_path:
            raise ValueError("run_id, positive target_issue, and workspace_path are required")
        if risk_level not in ("low", "medium", "high"):
            raise ValueError("risk_level must be low, medium, or high")
        if branch != expected_branch:
            raise ValueError(f"branch must equal {expected_branch!r}")
        if base_ref != "origin/main":
            raise ValueError("base_ref must be origin/main")
        if tuple(required_verification_groups) != DEFAULT_VERIFICATION_GROUPS:
            raise ValueError("required verification groups must be pytest, lint, typecheck")
        if not 0 <= mechanical_retry_limit <= 2:
            raise ValueError("mechanical_retry_limit must be between 0 and 2")
        return cls(
            version=2,
            run_id=run_id,
            target_issue=target_issue,
            risk_level=risk_level,
            status="intake",
            base_ref=base_ref,
            branch=branch,
            workspace_path=workspace_path,
            required_verification_groups=list(required_verification_groups),
            mechanical_retry_limit=mechanical_retry_limit,
            verification_retry_counts={group: 0 for group in required_verification_groups},
            history=[{"from": None, "to": "intake", "at": _now(), "reason": "run created"}],
        )

    @property
    def is_terminal(self) -> bool:
        return self.status in TERMINAL_STATES

    @property
    def is_awaiting_approval(self) -> bool:
        return self.status in APPROVAL_STATES

    def can_transition_to(self, next_status: RunStatus) -> bool:
        return next_status in _TRANSITIONS[self.status]

    def transition(self, next_status: RunStatus, *, reason: str = "") -> None:
        if not self.can_transition_to(next_status):
            raise InvalidStateTransition(f"cannot transition from {self.status} to {next_status}")
        if self.status == "risk_recheck" and next_status == "workspace" and self.risk_level != "low":
            raise InvalidStateTransition("only low risk may proceed without medium-risk approval")
        if self.status == "awaiting_medium_approval" and not self.medium_risk_approved:
            raise InvalidStateTransition("approve_medium_risk is required before implementation")
        if self.status == "awaiting_delete_approval" and not set(self.deletion_paths).issubset(
            self.approved_delete_paths
        ):
            raise InvalidStateTransition("approve_delete must include every detected deletion path")
        if self.status == "implementation" and next_status == "verify":
            self.implementation_revision += 1
            self.verification_results = {}
            self.review_results = {}
            self.pending_verification_repair_group = ""
        if self.status == "verify" and next_status == "implementation" and not self.pending_verification_repair_group:
            raise InvalidStateTransition("verification repairs must be scheduled through the retry controller")
        if self.status == "verify" and next_status == "review" and not self.required_verification_passed:
            raise InvalidStateTransition("every required verification group must pass before review")
        if (
            self.status == "review"
            and next_status == "implementation"
            and (not self.review_complete or not self.has_blocking_review_finding)
        ):
            raise InvalidStateTransition("only a complete review with a blocking finding may request a fix")
        if self.status == "review" and next_status == "pr" and not self.can_create_pr:
            raise InvalidStateTransition("all current verification and independent review gates must pass before PR")
        if self.status == "pr" and next_status == "success" and "pull-request" not in self.operations:
            raise InvalidStateTransition("a recorded pull-request operation is required before success")
        previous = self.status
        self.status = next_status
        self.history.append({"from": previous, "to": next_status, "at": _now(), "reason": reason})

    @property
    def required_verification_passed(self) -> bool:
        return self.implementation_revision > 0 and all(
            self.verification_results.get(group) == {
                "revision": self.implementation_revision,
                "status": "passed",
            }
            for group in self.required_verification_groups
        )

    @property
    def review_complete(self) -> bool:
        return self.implementation_revision > 0 and set(self.review_results) == REQUIRED_REVIEW_PASSES and all(
            result["revision"] == self.implementation_revision for result in self.review_results.values()
        )

    @property
    def has_blocking_review_finding(self) -> bool:
        return self.review_complete and any(
            result["blocking_finding_ids"] for result in self.review_results.values()
        )

    @property
    def can_create_pr(self) -> bool:
        return self.required_verification_passed and self.review_complete and not self.has_blocking_review_finding

    def record_verification_result(self, group: str, status: Literal["passed", "failed"]) -> None:
        if self.status != "verify" or self.implementation_revision < 1:
            raise InvalidStateTransition("verification results may only be recorded during verification")
        if group not in self.required_verification_groups:
            raise ValueError("verification group is not required for this run")
        if status not in ("passed", "failed"):
            raise ValueError("verification status must be passed or failed")
        self.verification_results[group] = {"revision": self.implementation_revision, "status": status}
        if status == "passed" and self.verification_retry_counts[group]:
            self.verification_retry_counts[group] = 0
            self.history.append({"from": "verify", "to": "verify", "at": _now(), "reason": f"{group} passed; retry budget reset"})

    def schedule_verification_repair(self, group: str) -> None:
        """Spend one consecutive retry for a failed mechanical gate and return to implementation."""
        if self.status != "verify" or self.verification_results.get(group, {}).get("status") != "failed":
            raise InvalidStateTransition("a failed current verification result is required for repair")
        attempts = self.verification_retry_counts[group]
        if attempts >= self.mechanical_retry_limit:
            self.transition("failed", reason=f"{group} failed after {self.mechanical_retry_limit} repair retries")
            return
        self.verification_retry_counts[group] = attempts + 1
        self.repair_attempt_total += 1
        self.pending_verification_repair_group = group
        self.transition("implementation", reason=f"repair {group} verification failure")

    def record_review_result(self, review_pass: str, blocking_finding_ids: list[str]) -> None:
        if self.status != "review" or not self.required_verification_passed:
            raise InvalidStateTransition("reviews require current successful mechanical verification")
        if self.review_complete:
            raise InvalidStateTransition(
                "completed independent review is immutable; repair and reverify before another review round"
            )
        if review_pass not in REQUIRED_REVIEW_PASSES:
            raise ValueError("review pass must be quality, security, or requirements")
        if review_pass in self.review_results:
            raise InvalidStateTransition("each independent review pass may be recorded only once per revision")
        if any(not finding for finding in blocking_finding_ids):
            raise ValueError("blocking finding IDs must be non-empty")
        review_was_complete = self.review_complete
        self.review_results[review_pass] = {
            "revision": self.implementation_revision,
            "blocking_finding_ids": sorted(set(blocking_finding_ids)),
        }
        if not review_was_complete and self.review_complete:
            self.review_round += 1

    def approve_medium_risk(self) -> None:
        if self.status != "awaiting_medium_approval":
            raise InvalidStateTransition("medium-risk approval is only valid while awaiting it")
        self.medium_risk_approved = True

    def recheck_risk(self, risk_level: Literal["low", "medium", "high"]) -> None:
        if self.status != "risk_recheck":
            raise InvalidStateTransition("risk may only be rechecked at the risk gate")
        if risk_level not in ("low", "medium", "high"):
            raise ValueError("risk_level must be low, medium, or high")
        self.risk_level = risk_level

    def require_delete_approval(self, paths: list[str]) -> None:
        if self.status != "implementation":
            raise InvalidStateTransition("deletion approval can only be requested during implementation")
        if not paths or any(not path for path in paths):
            raise ValueError("at least one non-empty deletion path is required")
        self.deletion_paths = sorted(set(paths))
        self.transition("awaiting_delete_approval", reason="existing-file deletion detected")

    def approve_delete(self, paths: list[str]) -> None:
        if self.status != "awaiting_delete_approval":
            raise InvalidStateTransition("delete approval is only valid while awaiting it")
        requested = set(paths)
        if not requested or not requested.issubset(self.deletion_paths):
            raise ValueError("delete approval must name detected deletion paths only")
        self.approved_delete_paths = sorted(set(self.approved_delete_paths) | requested)

    def mark_knowledge_synced(self) -> None:
        if not self.is_terminal:
            raise InvalidStateTransition("Project knowledge base sync is only valid at a terminal state")
        if self.knowledge_synced:
            raise IdempotencyConflict("Project knowledge base sync was already recorded for this run")
        self.knowledge_synced = True

    def record_operation(self, name: str, *, key: str, result: Any) -> Any:
        """Record an external operation once; return prior result on an identical resume."""
        if not name or not key:
            raise ValueError("operation name and idempotency key are required")
        previous = self.operations.get(name)
        if previous is None:
            self.operations[name] = {"key": key, "result": result, "recorded_at": _now()}
            return result
        if previous["key"] != key:
            raise IdempotencyConflict(f"operation {name!r} was already recorded with another key")
        return previous["result"]

    def assert_resume_matches(
        self, *, target_issue: int, branch: str, workspace_path: str, base_ref: str = "origin/main"
    ) -> None:
        """Prevent a manifest for one run being reused for another workspace or Issue."""
        expected = (self.target_issue, self.branch, self.workspace_path, self.base_ref)
        actual = (target_issue, branch, workspace_path, base_ref)
        if expected != actual:
            raise ResumeMismatch("run manifest does not match target issue, branch, workspace path, and base ref")
        if self.is_terminal:
            raise ResumeMismatch(f"terminal run {self.run_id} cannot be resumed")

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "run_id": self.run_id,
            "target_issue": self.target_issue,
            "risk_level": self.risk_level,
            "status": self.status,
            "base_ref": self.base_ref,
            "branch": self.branch,
            "workspace_path": self.workspace_path,
            "required_verification_groups": self.required_verification_groups,
            "mechanical_retry_limit": self.mechanical_retry_limit,
            "pending_verification_repair_group": self.pending_verification_repair_group,
            "implementation_revision": self.implementation_revision,
            "verification_results": self.verification_results,
            "verification_retry_counts": self.verification_retry_counts,
            "repair_attempt_total": self.repair_attempt_total,
            "review_round": self.review_round,
            "review_results": self.review_results,
            "history": self.history,
            "operations": self.operations,
            "medium_risk_approved": self.medium_risk_approved,
            "deletion_paths": self.deletion_paths,
            "approved_delete_paths": self.approved_delete_paths,
            "knowledge_synced": self.knowledge_synced,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LoopRunState:
        if data.get("version") == 1:
            data = cls._migrate_v1(data)
        assert_valid_artifact(data, "loop_run_state.schema.json")
        state = cls(
            version=data["version"], run_id=data["run_id"], target_issue=data["target_issue"], risk_level=data["risk_level"],
            status=data["status"], base_ref=data["base_ref"], branch=data["branch"],
            workspace_path=data["workspace_path"],
            required_verification_groups=list(data["required_verification_groups"]),
            mechanical_retry_limit=data["mechanical_retry_limit"],
            pending_verification_repair_group=data["pending_verification_repair_group"],
            implementation_revision=data["implementation_revision"],
            verification_results=dict(data["verification_results"]),
            verification_retry_counts=dict(data["verification_retry_counts"]),
            repair_attempt_total=data["repair_attempt_total"], review_round=data["review_round"],
            review_results=dict(data["review_results"]),
            history=list(data["history"]), operations=dict(data["operations"]),
            medium_risk_approved=data["medium_risk_approved"],
            deletion_paths=list(data["deletion_paths"]),
            approved_delete_paths=list(data["approved_delete_paths"]),
            knowledge_synced=data["knowledge_synced"],
        )
        state._validate_internal_consistency()
        return state

    def _validate_internal_consistency(self) -> None:
        """Reject schema-valid local artifacts that would bypass the retry controller."""
        pending = self.pending_verification_repair_group
        if not pending:
            return
        expected_failure = {
            "revision": self.implementation_revision,
            "status": "failed",
        }
        if (
            self.status != "implementation"
            or pending not in self.required_verification_groups
            or self.verification_results.get(pending) != expected_failure
        ):
            raise ResumeMismatch("pending verification repair marker is inconsistent with run state")

    @staticmethod
    def _migrate_v1(data: dict[str, Any]) -> dict[str, Any]:
        """Retain v1 retry history as audit data; never reset it merely by resuming."""
        migrated = dict(data)
        prior_retry_count = migrated.pop("retry_count", 0)
        migrated.update(
            version=2,
            required_verification_groups=list(DEFAULT_VERIFICATION_GROUPS),
            mechanical_retry_limit=2,
            pending_verification_repair_group="",
            implementation_revision=0,
            verification_results={},
            verification_retry_counts={group: 0 for group in DEFAULT_VERIFICATION_GROUPS},
            repair_attempt_total=prior_retry_count,
            review_round=0,
            review_results={},
        )
        return migrated


def save_run_state(state: LoopRunState, path: Path) -> None:
    """Atomically write a validated manifest without placing run logs under version control."""
    payload = state.to_dict()
    assert_valid_artifact(payload, "loop_run_state.schema.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
    os.replace(temporary, path)


def load_run_state(path: Path) -> LoopRunState:
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise TypeError("run state must be a JSON object")
    return LoopRunState.from_dict(data)

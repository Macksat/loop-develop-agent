"""Safe, deterministic inspection helpers for isolated Loop Engineering worktrees."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path


class UnsafeWorkspace(ValueError):
    """Raised when a worktree cannot safely be reused."""


@dataclass(frozen=True)
class WorkspaceManifest:
    run_id: str
    issue_number: int
    branch: str
    workspace_path: str
    base_ref: str
    expected_dirty_fingerprint: str = ""


def expected_branch(issue_number: int, run_id: str) -> str:
    return f"loop-engineering/issue-{issue_number}-{run_id}"


def validate_manifest(
    manifest: WorkspaceManifest,
    *,
    run_id: str,
    issue_number: int,
    branch: str,
    workspace: Path,
    base_ref: str,
) -> None:
    expected = WorkspaceManifest(
        run_id, issue_number, branch, str(workspace), base_ref, manifest.expected_dirty_fingerprint
    )
    if manifest != expected:
        raise UnsafeWorkspace("Workspace manifest does not match this run exactly")


def git_output(workspace: Path, *args: str) -> str:
    completed = subprocess.run(
        ("git", *args), cwd=workspace, check=False, capture_output=True, text=True, shell=False
    )
    if completed.returncode:
        raise UnsafeWorkspace(completed.stderr.strip() or "git inspection failed")
    return completed.stdout


def workspace_fingerprint(workspace: Path) -> str:
    """Fingerprint every tracked and untracked status entry without interpreting its content."""
    status = git_output(workspace, "status", "--porcelain=v1", "--untracked-files=all")
    return sha256(status.encode("utf-8")).hexdigest()


def ensure_reusable_workspace(workspace: Path, expected_dirty_fingerprint: str = "") -> str:
    """Reject unexpected dirty state while permitting exactly the run's persisted in-progress diff."""
    fingerprint = workspace_fingerprint(workspace)
    clean_fingerprint = sha256(b"").hexdigest()
    if fingerprint == clean_fingerprint or fingerprint == expected_dirty_fingerprint:
        return fingerprint
    raise UnsafeWorkspace("Workspace dirty state differs from the persisted run manifest")


def ensure_base_ref(workspace: Path, base_ref: str) -> None:
    git_output(workspace, "rev-parse", "--verify", f"{base_ref}^{{commit}}")


def create_isolated_worktree(
    repository: Path, destination: Path, branch: str, base_ref: str
) -> None:
    """Create a new worktree from the configured base without resetting or deleting anything."""
    if destination.exists():
        raise UnsafeWorkspace("refusing to create a worktree over an existing path")
    if not branch:
        raise ValueError("branch is required")
    completed = subprocess.run(
        ("git", "worktree", "add", "-b", branch, str(destination), base_ref),
        cwd=repository,
        check=False,
        capture_output=True,
        text=True,
        shell=False,
    )
    if completed.returncode:
        raise UnsafeWorkspace(completed.stderr.strip() or "git worktree add failed")


def detect_existing_file_deletions(workspace: Path, base_ref: str) -> tuple[str, ...]:
    """Return deletion paths in the worktree diff; no file is modified by this inspection."""
    output = git_output(workspace, "diff", "--name-only", "--diff-filter=D", f"{base_ref}...")
    return tuple(path for path in output.splitlines() if path)

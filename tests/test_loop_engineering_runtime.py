from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.loop_engineering.config import LoopEngineeringConfig, load_config
from tools.loop_engineering.verification import (
    UnknownVerificationGroup,
    resolve_verification_group,
    run_required_groups,
    run_verification_group,
)
from tools.loop_engineering.workspace import (
    UnsafeWorkspace,
    WorkspaceManifest,
    create_isolated_worktree,
    detect_existing_file_deletions,
    ensure_reusable_workspace,
    expected_branch,
    validate_manifest,
)


class VerificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = LoopEngineeringConfig(
            base_ref="origin/main",
            worktree_root="../worktrees",
            artifact_root="data/loop_engineering/runs",
            eval_policy="draft",
            verification={"pytest": ("python3", "-m", "pytest")},
        )

    def test_only_allowlisted_group_resolves(self) -> None:
        self.assertEqual(("python3", "-m", "pytest"), resolve_verification_group(self.config, "pytest"))
        with self.assertRaises(UnknownVerificationGroup):
            resolve_verification_group(self.config, "rm -rf /")

    def test_repository_config_loads_and_keeps_commands_as_token_lists(self) -> None:
        config = load_config()
        self.assertEqual("origin/main", config.base_ref)
        self.assertEqual("draft", config.eval_policy)
        self.assertEqual(("uv", "run"), config.verification["pytest"][:2])
        self.assertEqual(
            ("ruff", "check", "tools/loop_engineering", "tests"),
            config.verification["lint"][-4:],
        )

    @patch("tools.loop_engineering.verification.subprocess.run")
    def test_command_is_run_as_token_list_without_shell(self, run: object) -> None:
        mock_run = run
        mock_run.return_value = subprocess.CompletedProcess([], 0, "ok", "")  # type: ignore[attr-defined]
        result = run_verification_group(self.config, "pytest", Path("."))
        self.assertTrue(result.passed)
        mock_run.assert_called_once()  # type: ignore[attr-defined]
        self.assertFalse(mock_run.call_args.kwargs["shell"])  # type: ignore[attr-defined]

    def test_required_groups_cannot_be_reduced_by_a_role(self) -> None:
        with self.assertRaises(UnknownVerificationGroup):
            run_required_groups(self.config, ("pytest",), Path("."))


class WorkspaceTests(unittest.TestCase):
    def test_expected_branch_includes_issue_and_run(self) -> None:
        self.assertEqual("loop-engineering/issue-85-run-123", expected_branch(85, "run-123"))

    def test_manifest_requires_exact_match(self) -> None:
        manifest = WorkspaceManifest("run-1", 85, "branch", "/tmp/work", "origin/main")
        validate_manifest(
            manifest,
            run_id="run-1",
            issue_number=85,
            branch="branch",
            workspace=Path("/tmp/work"),
            base_ref="origin/main",
        )
        with self.assertRaises(UnsafeWorkspace):
            validate_manifest(
                manifest,
                run_id="run-2",
                issue_number=85,
                branch="branch",
                workspace=Path("/tmp/work"),
                base_ref="origin/main",
            )

    @patch("tools.loop_engineering.workspace.git_output", return_value="removed.py\n")
    def test_deletion_detection_is_read_only(self, _: object) -> None:
        self.assertEqual(("removed.py",), detect_existing_file_deletions(Path("."), "origin/main"))

    @patch("tools.loop_engineering.workspace.subprocess.run")
    def test_worktree_creation_never_overwrites_or_uses_shell(self, run: object) -> None:
        mock_run = run
        mock_run.return_value = subprocess.CompletedProcess([], 0, "", "")  # type: ignore[attr-defined]
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "new-worktree"
            create_isolated_worktree(Path(directory), destination, "branch", "origin/main")
            self.assertFalse(mock_run.call_args.kwargs["shell"])  # type: ignore[attr-defined]
            self.assertEqual(
                ("git", "worktree", "add", "-b", "branch", str(destination), "origin/main"),
                mock_run.call_args.args[0],  # type: ignore[attr-defined]
            )
            destination.mkdir()
            with self.assertRaises(UnsafeWorkspace):
                create_isolated_worktree(Path(directory), destination, "branch", "origin/main")

    @patch("tools.loop_engineering.workspace.git_output", return_value=" M known.py\n")
    def test_reuse_accepts_only_exact_persisted_dirty_fingerprint(self, _: object) -> None:
        workspace = Path(".")
        fingerprint = __import__("tools.loop_engineering.workspace", fromlist=["workspace_fingerprint"]).workspace_fingerprint(workspace)
        self.assertEqual(fingerprint, ensure_reusable_workspace(workspace, fingerprint))
        with self.assertRaises(UnsafeWorkspace):
            ensure_reusable_workspace(workspace, "wrong")


if __name__ == "__main__":
    unittest.main()

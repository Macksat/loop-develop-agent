"""Resolve and execute only named verification groups from trusted config."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .config import LoopEngineeringConfig


class UnknownVerificationGroup(ValueError):
    """Raised when a requested group is not part of the repository allowlist."""


@dataclass(frozen=True)
class VerificationResult:
    group: str
    command: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str

    @property
    def passed(self) -> bool:
        return self.returncode == 0


def resolve_verification_group(
    config: LoopEngineeringConfig, group: str
) -> tuple[str, ...]:
    """Return a trusted token list; never interpret issue or agent text as a command."""
    try:
        return config.verification[group]
    except KeyError as exc:
        raise UnknownVerificationGroup(f"Verification group is not allowlisted: {group}") from exc


def run_verification_group(
    config: LoopEngineeringConfig, group: str, workspace: Path
) -> VerificationResult:
    command = resolve_verification_group(config, group)
    completed = subprocess.run(
        command,
        cwd=workspace,
        check=False,
        capture_output=True,
        text=True,
        shell=False,
    )
    return VerificationResult(
        group=group,
        command=command,
        returncode=completed.returncode,
        stdout=completed.stdout,
        stderr=completed.stderr,
    )


def run_required_groups(
    config: LoopEngineeringConfig, groups: Sequence[str], workspace: Path
) -> list[VerificationResult]:
    required = REQUIRED_GROUPS + (("evals",) if config.eval_policy == "enforced" else ())
    if tuple(groups) != required:
        raise UnknownVerificationGroup(
            f"Required groups must be exactly {required}; caller-supplied commands are not accepted"
        )
    return [run_verification_group(config, group, workspace) for group in groups]
REQUIRED_GROUPS = ("pytest", "lint", "typecheck")

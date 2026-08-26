"""Load the repository-owned Loop Engineering allowlist configuration."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .schema_validation import assert_valid_artifact


@dataclass(frozen=True)
class LoopEngineeringConfig:
    base_ref: str
    worktree_root: str
    artifact_root: str
    eval_policy: str
    verification: dict[str, tuple[str, ...]]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LoopEngineeringConfig:
        assert_valid_artifact(data, "loop_engineering_config.schema.json")
        artifact_root = data.get("artifact_root", "data/loop_engineering/runs")
        if not isinstance(artifact_root, str) or not artifact_root:
            raise ValueError("artifact_root must be a non-empty string")
        return cls(
            base_ref=data["base_ref"],
            worktree_root=data["worktree_root"],
            artifact_root=artifact_root,
            eval_policy=data["eval_policy"],
            verification={name: tuple(command) for name, command in data["verification"].items()},
        )


def load_config(path: Path = Path(".loop-engineering.yml")) -> LoopEngineeringConfig:
    """Parse trusted repository configuration, never an Issue or agent artifact."""
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - minimal host fallback
        raise RuntimeError("Loading .loop-engineering.yml requires PyYAML") from exc
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise TypeError("Loop Engineering config must be a YAML mapping")
    return LoopEngineeringConfig.from_dict(data)

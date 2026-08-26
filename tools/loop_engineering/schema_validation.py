"""Small dependency-free JSON Schema validator for Loop Engineering artifacts.

The repository owns these schemas and deliberately uses a narrow JSON Schema subset.
Keeping validation here avoids making the host Skill depend on a Python package being installed.
"""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_DIR = ROOT / "schemas"


@dataclass(frozen=True)
class ValidationIssue:
    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


class SchemaValidationError(ValueError):
    def __init__(self, schema_name: str, issues: list[ValidationIssue]) -> None:
        self.schema_name = schema_name
        self.issues = issues
        super().__init__(f"{schema_name} validation failed: " + "; ".join(map(str, issues)))


def _schema_path(schema_name: str) -> Path:
    candidate = Path(schema_name)
    if candidate.name != schema_name or not schema_name.endswith(".schema.json"):
        raise ValueError("schema_name must be a schema filename, not a path")
    path = SCHEMA_DIR / candidate
    if not path.is_file():
        raise FileNotFoundError(f"unknown schema: {schema_name}")
    return path


@lru_cache(maxsize=32)
def _load_schema_cached(schema_name: str) -> dict[str, Any]:
    with _schema_path(schema_name).open(encoding="utf-8") as handle:
        loaded = json.load(handle)
    if not isinstance(loaded, dict):
        raise TypeError(f"schema {schema_name} must contain a JSON object")
    return loaded


def load_schema(schema_name: str) -> dict[str, Any]:
    """Load a repository schema; callers receive a copy they may safely inspect."""
    return copy.deepcopy(_load_schema_cached(schema_name))


def validate_artifact(instance: Any, schema_name: str) -> list[ValidationIssue]:
    """Validate an artifact and return all discovered issues (never executes content)."""
    schema = _load_schema_cached(schema_name)
    issues: list[ValidationIssue] = []
    _validate(instance, schema, root=schema, path="$", issues=issues)
    return issues


def assert_valid_artifact(instance: Any, schema_name: str) -> None:
    issues = validate_artifact(instance, schema_name)
    if issues:
        raise SchemaValidationError(schema_name, issues)


def _resolve_ref(ref: str, root: dict[str, Any]) -> dict[str, Any]:
    if not ref.startswith("#/"):
        raise ValueError(f"only local JSON Pointer refs are supported: {ref}")
    node: Any = root
    for token in ref[2:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or token not in node:
            raise ValueError(f"unresolvable schema ref: {ref}")
        node = node[token]
    if not isinstance(node, dict):
        raise TypeError(f"schema ref does not point to an object: {ref}")
    return node


def _type_matches(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    raise ValueError(f"unsupported JSON Schema type: {expected}")


def _is_valid(value: Any, schema: dict[str, Any], root: dict[str, Any]) -> bool:
    scratch: list[ValidationIssue] = []
    _validate(value, schema, root=root, path="$", issues=scratch)
    return not scratch


def _validate(
    value: Any, schema: dict[str, Any], *, root: dict[str, Any], path: str, issues: list[ValidationIssue]
) -> None:
    if "$ref" in schema:
        _validate(value, _resolve_ref(str(schema["$ref"]), root), root=root, path=path, issues=issues)
        return

    if "allOf" in schema:
        for item in schema["allOf"]:
            _validate(value, item, root=root, path=path, issues=issues)
    if "if" in schema and _is_valid(value, schema["if"], root):
        branch = schema.get("then", {})
        _validate(value, branch, root=root, path=path, issues=issues)
    if "not" in schema and _is_valid(value, schema["not"], root):
        issues.append(ValidationIssue(path, "must not match prohibited schema"))
        return

    if "const" in schema and value != schema["const"]:
        issues.append(ValidationIssue(path, f"must equal {schema['const']!r}"))
    if "enum" in schema and value not in schema["enum"]:
        issues.append(ValidationIssue(path, f"must be one of {schema['enum']!r}"))

    expected = schema.get("type")
    if expected is not None:
        expected_types = expected if isinstance(expected, list) else [expected]
        if not any(_type_matches(value, kind) for kind in expected_types):
            issues.append(ValidationIssue(path, f"must be of type {expected_types!r}"))
            return

    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            issues.append(ValidationIssue(path, f"must be at least {schema['minLength']} characters"))
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            issues.append(ValidationIssue(path, "does not match required pattern"))
        if schema.get("format") == "date":
            try:
                date.fromisoformat(value)
            except ValueError:
                issues.append(ValidationIssue(path, "must be an ISO date"))
        if schema.get("format") == "date-time":
            try:
                datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                issues.append(ValidationIssue(path, "must be an ISO date-time"))

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            issues.append(ValidationIssue(path, f"must be >= {schema['minimum']}"))
        if "maximum" in schema and value > schema["maximum"]:
            issues.append(ValidationIssue(path, f"must be <= {schema['maximum']}"))

    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            issues.append(ValidationIssue(path, f"must contain at least {schema['minItems']} items"))
        if schema.get("uniqueItems") and len({json.dumps(item, sort_keys=True, ensure_ascii=False) for item in value}) != len(value):
            issues.append(ValidationIssue(path, "must contain unique items"))
        if isinstance(schema.get("items"), dict):
            for index, item in enumerate(value):
                _validate(item, schema["items"], root=root, path=f"{path}[{index}]", issues=issues)

    if isinstance(value, dict):
        for name in schema.get("required", []):
            if name not in value:
                issues.append(ValidationIssue(path, f"missing required property {name!r}"))
        properties = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for name, item in value.items():
            item_path = f"{path}.{name}"
            if name in properties:
                _validate(item, properties[name], root=root, path=item_path, issues=issues)
            elif additional is False:
                issues.append(ValidationIssue(item_path, "additional property is not allowed"))
            elif isinstance(additional, dict):
                _validate(item, additional, root=root, path=item_path, issues=issues)

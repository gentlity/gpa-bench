"""Validate a results document against ``docs/results-schema.json``.

A small validator for the subset of JSON Schema the file uses (type, enum, const, required,
properties, additionalProperties, items, minimum, maximum, allOf, ``$ref`` into ``$defs``). It
exists so that checking needs no extra dependency; the schema itself is plain JSON Schema and any
other validator reads it the same way.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "docs" / "results-schema.json"
_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "null": lambda v: v is None,
}  # fmt: skip


def load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def validate(doc: Any, schema: dict[str, Any] | None = None) -> list[str]:
    """Problems found in ``doc`` (an empty list means it is valid)."""
    root = schema or load_schema()
    errors: list[str] = []
    _check(doc, root, root, "$", errors)
    return errors


def _resolve(ref: str, root: dict[str, Any]) -> dict[str, Any]:
    node: Any = root
    for part in ref.removeprefix("#/").split("/"):
        node = node[part]
    return node


def _check(v: Any, s: dict[str, Any], root: dict[str, Any], path: str, errors: list[str]) -> None:
    if "$ref" in s:
        _check(v, _resolve(s["$ref"], root), root, path, errors)
        return
    for sub in s.get("allOf", []):
        _check(v, sub, root, path, errors)
    if "const" in s and v != s["const"]:
        errors.append(f"{path}: must be {s['const']!r}")
    if "enum" in s and v not in s["enum"]:
        errors.append(f"{path}: {v!r} is not one of {s['enum']}")
    if "type" in s:
        kinds = s["type"] if isinstance(s["type"], list) else [s["type"]]
        if not any(_TYPES[k](v) for k in kinds):
            errors.append(f"{path}: expected {'/'.join(kinds)}, got {type(v).__name__}")
            return
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if "minimum" in s and v < s["minimum"]:
            errors.append(f"{path}: {v} is below {s['minimum']}")
        if "maximum" in s and v > s["maximum"]:
            errors.append(f"{path}: {v} is above {s['maximum']}")
    if isinstance(v, dict):
        for name in s.get("required", []):
            if name not in v:
                errors.append(f"{path}: missing `{name}`")
        props = s.get("properties", {})
        extra = s.get("additionalProperties", True)
        for name, val in v.items():
            if name in props:
                _check(val, props[name], root, f"{path}.{name}", errors)
            elif extra is False:
                errors.append(f"{path}: unexpected member `{name}`")
            elif isinstance(extra, dict):
                _check(val, extra, root, f"{path}.{name}", errors)
    if isinstance(v, list) and "items" in s:
        for i, item in enumerate(v):
            _check(item, s["items"], root, f"{path}[{i}]", errors)

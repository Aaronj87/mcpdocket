"""A pragmatic JSON Schema subset validator.

MCP Docket validates tool arguments client-side before sending them, as a
fast feedback loop. This is intentionally a subset of JSON Schema
(draft-07 style, as used by MCP tool ``inputSchema`` objects):

Supported keywords: ``type`` (string, number, integer, boolean, object,
array, null), ``required``, ``properties``, ``enum``, ``minimum``,
``maximum``, ``minLength``, ``maxLength``, ``minItems``, ``items`` and
``pattern``. Anything else is ignored. The server remains the authority:
a value passing this validator can still be rejected by the server, and
that is expected and handled.
"""

from __future__ import annotations

import re


def _type_name(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _type_ok(expected: str, value) -> bool:
    actual = _type_name(value)
    if expected == "number":
        return actual in {"number", "integer"}
    return actual == expected


def validate(schema, value, path: str = "$") -> list[str]:
    """Return a list of human-readable validation errors (empty = valid)."""
    errors: list[str] = []
    if not isinstance(schema, dict):
        return errors

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} is not one of {schema['enum']!r}")

    expected = schema.get("type")
    if expected:
        types = expected if isinstance(expected, list) else [expected]
        if not any(_type_ok(t, value) for t in types):
            errors.append(f"{path}: expected type {expected}, got {_type_name(value)}")
            return errors  # Deeper checks would be noise after a type failure.

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: {value} is below minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: {value} is above maximum {schema['maximum']}")

    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: shorter than minLength {schema['minLength']}")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{path}: longer than maxLength {schema['maxLength']}")
        if "pattern" in schema:
            try:
                if not re.search(schema["pattern"], value):
                    errors.append(f"{path}: does not match pattern {schema['pattern']!r}")
            except re.error:
                pass

    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: fewer than minItems {schema['minItems']}")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(value):
                errors.extend(validate(item_schema, item, f"{path}[{idx}]"))

    if isinstance(value, dict):
        for req in schema.get("required", []) or []:
            if req not in value:
                errors.append(f"{path}: missing required property '{req}'")
        props = schema.get("properties", {}) or {}
        for key, subschema in props.items():
            if key in value and isinstance(subschema, dict):
                errors.extend(validate(subschema, value[key], f"{path}.{key}"))

    return errors


def schema_sanity(tool: dict) -> list[str]:
    """Light structural checks on a tool definition, used by the Doctor."""
    problems = []
    name = tool.get("name") or "(unnamed)"
    if not tool.get("name"):
        problems.append("tool is missing a name")
    if not (tool.get("description") or "").strip():
        problems.append(f"tool '{name}' has no description")
    schema = tool.get("inputSchema")
    if schema is None:
        problems.append(f"tool '{name}' has no inputSchema")
    elif not isinstance(schema, dict):
        problems.append(f"tool '{name}' inputSchema is not an object")
    else:
        if schema.get("type") not in (None, "object"):
            problems.append(
                f"tool '{name}' inputSchema type is {schema.get('type')!r}, expected 'object'"
            )
        props = schema.get("properties", {})
        if isinstance(props, dict):
            for prop, subschema in props.items():
                if isinstance(subschema, dict) and "type" not in subschema and "enum" not in subschema:
                    problems.append(
                        f"tool '{name}' property '{prop}' declares no type or enum"
                    )
        for req in schema.get("required", []) or []:
            if isinstance(props, dict) and req not in props:
                problems.append(
                    f"tool '{name}' requires '{req}' but does not declare it in properties"
                )
    return problems

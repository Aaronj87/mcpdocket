"""Test suite execution and regression comparison for MCP Docket.

A test case calls one tool with fixed arguments and checks the outcome:
expected status (success or error), a substring of the result, a value at
a simple dotted JSON path inside the result, and/or a maximum latency.
"""

from __future__ import annotations

import json


def result_text(result) -> str:
    """Flatten an MCP tool result into searchable text."""
    if result is None:
        return ""
    parts = []
    if isinstance(result, dict):
        for item in result.get("content", []) or []:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
        if result.get("structuredContent") is not None:
            parts.append(json.dumps(result["structuredContent"]))
    if not parts:
        return json.dumps(result)
    return "\n".join(parts)


def lookup_path(result, path: str):
    """Resolve a simple dotted path like ``content.0.text`` or ``sum``.

    The path is resolved first against the structured content / parsed
    JSON text of the result, then against the raw result object.
    """
    candidates = []
    if isinstance(result, dict) and result.get("structuredContent") is not None:
        candidates.append(result["structuredContent"])
    text = result_text(result)
    try:
        candidates.append(json.loads(text))
    except (ValueError, TypeError):
        pass
    candidates.append(result)

    parts = [p for p in path.split(".") if p != ""]
    for candidate in candidates:
        current = candidate
        ok = True
        for part in parts:
            if isinstance(current, dict) and part in current:
                current = current[part]
            elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
                current = current[int(part)]
            else:
                ok = False
                break
        if ok:
            return True, current
    return False, None


def evaluate_case(case: dict, outcome: dict) -> dict:
    """Check one executed call against a case's expectations.

    ``outcome`` is {"status": "success"|"error", "result": ..., "error": str,
    "latency_ms": float}.
    """
    failures = []
    expected = case.get("expect_status", "success")
    # "error" is satisfied by a protocol error OR a tool-level isError
    # result; "success" requires a clean, non-error result.
    is_error_outcome = outcome["status"] == "error" or bool(outcome.get("is_error"))
    if expected == "success" and is_error_outcome:
        failures.append("expected a successful result, got an error outcome")
    if expected == "error" and not is_error_outcome:
        failures.append("expected an error outcome, got a successful result")
    if outcome.get("result") is not None:
        if case.get("contains_text"):
            if case["contains_text"] not in result_text(outcome.get("result")):
                failures.append(f"result does not contain {case['contains_text']!r}")
        if case.get("jsonpath"):
            found, value = lookup_path(outcome.get("result"), case["jsonpath"])
            if not found:
                failures.append(f"JSON path {case['jsonpath']!r} not found in result")
            elif case.get("jsonpath_equals") is not None and value != case["jsonpath_equals"]:
                failures.append(
                    f"JSON path {case['jsonpath']!r} is {value!r}, "
                    f"expected {case['jsonpath_equals']!r}")
    if case.get("max_latency_ms") is not None and outcome.get("latency_ms") is not None:
        if outcome["latency_ms"] > case["max_latency_ms"]:
            failures.append(
                f"latency {outcome['latency_ms']:.0f} ms exceeds max "
                f"{case['max_latency_ms']:.0f} ms")
    return {
        "case_id": case.get("id"),
        "tool_name": case.get("tool_name"),
        "passed": not failures,
        "failures": failures,
        "status": outcome["status"],
        "latency_ms": outcome.get("latency_ms"),
        "error": outcome.get("error", ""),
    }


def compare_runs(baseline: dict, current: dict) -> dict:
    """Compare two suite runs case by case (regression view)."""
    base = {r["case_id"]: r for r in baseline.get("results", [])}
    cur = {r["case_id"]: r for r in current.get("results", [])}
    rows = []
    for case_id in sorted(set(base) | set(cur), key=lambda v: (v is None, v)):
        b, c = base.get(case_id), cur.get(case_id)
        if b is None:
            status = "added"
        elif c is None:
            status = "removed"
        elif b["passed"] and not c["passed"]:
            status = "regressed"
        elif not b["passed"] and c["passed"]:
            status = "fixed"
        elif b["passed"] != c["passed"]:
            status = "changed"
        else:
            status = "unchanged"
        latency_delta = None
        if b and c and b.get("latency_ms") is not None and c.get("latency_ms") is not None:
            latency_delta = round(c["latency_ms"] - b["latency_ms"], 1)
        rows.append({
            "case_id": case_id,
            "tool_name": (c or b or {}).get("tool_name"),
            "status": status,
            "baseline_passed": b["passed"] if b else None,
            "current_passed": c["passed"] if c else None,
            "latency_delta_ms": latency_delta,
        })
    summary = {
        "regressed": sum(1 for r in rows if r["status"] == "regressed"),
        "fixed": sum(1 for r in rows if r["status"] == "fixed"),
        "added": sum(1 for r in rows if r["status"] == "added"),
        "removed": sum(1 for r in rows if r["status"] == "removed"),
        "unchanged": sum(1 for r in rows if r["status"] == "unchanged"),
    }
    return {"rows": rows, "summary": summary}

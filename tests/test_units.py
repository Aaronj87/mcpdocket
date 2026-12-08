"""Unit tests: schema validator, suites, health, security, codegen, demo."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mcpdocket import codegen, demo
from mcpdocket.health import compute_health
from mcpdocket.schema import schema_sanity, validate
from mcpdocket.security import (check_http_target, flag_tool, is_private_host,
                                redact)
from mcpdocket.suites import compare_runs, evaluate_case, lookup_path

# --- schema validator -------------------------------------------------------

SCHEMA = {
    "type": "object",
    "properties": {
        "text": {"type": "string", "minLength": 2},
        "count": {"type": "integer", "minimum": 1, "maximum": 10},
        "mode": {"type": "string", "enum": ["fast", "slow"]},
        "tags": {"type": "array", "items": {"type": "string"}, "minItems": 1},
    },
    "required": ["text"],
}


def test_schema_valid():
    assert validate(SCHEMA, {"text": "hi", "count": 3, "mode": "fast",
                             "tags": ["a"]}) == []


def test_schema_missing_required():
    errors = validate(SCHEMA, {"count": 3})
    assert any("missing required property 'text'" in e for e in errors)


def test_schema_type_and_bounds():
    errors = validate(SCHEMA, {"text": "hi", "count": 99})
    assert any("above maximum" in e for e in errors)
    errors = validate(SCHEMA, {"text": "hi", "count": "three"})
    assert any("expected type" in e for e in errors)
    errors = validate(SCHEMA, {"text": "h"})
    assert any("minLength" in e for e in errors)
    errors = validate(SCHEMA, {"text": "hi", "mode": "medium"})
    assert any("not one of" in e for e in errors)
    errors = validate(SCHEMA, {"text": "hi", "tags": [1]})
    assert any("expected type string" in e for e in errors)


def test_schema_sanity_flags_problems():
    bad = {"name": "x", "description": "", "inputSchema": {"type": "object",
           "properties": {}, "required": ["missing"]}}
    problems = schema_sanity(bad)
    assert any("no description" in p for p in problems)
    assert any("does not declare" in p for p in problems)
    good = {"name": "echo", "description": "Echo text.",
            "inputSchema": {"type": "object",
                            "properties": {"text": {"type": "string"}},
                            "required": ["text"]}}
    assert schema_sanity(good) == []


# --- suites -----------------------------------------------------------------

def _case(**kw):
    base = {"id": 1, "tool_name": "add", "expect_status": "success",
            "contains_text": "", "jsonpath": "", "jsonpath_equals": None,
            "max_latency_ms": None}
    base.update(kw)
    return base


def test_evaluate_case_pass_and_fail():
    result = {"content": [{"type": "text", "text": '{"sum": 5}'}]}
    outcome = {"status": "success", "result": result, "latency_ms": 12, "error": ""}
    assert evaluate_case(_case(contains_text="sum"), outcome)["passed"]
    assert evaluate_case(_case(jsonpath="sum", jsonpath_equals=5), outcome)["passed"]
    assert not evaluate_case(_case(jsonpath="sum", jsonpath_equals=6), outcome)["passed"]
    assert not evaluate_case(_case(contains_text="nope"), outcome)["passed"]
    assert not evaluate_case(_case(max_latency_ms=5), outcome)["passed"]
    err = {"status": "error", "result": None, "latency_ms": None, "error": "boom"}
    assert evaluate_case(_case(expect_status="error"), err)["passed"]


def test_lookup_path():
    result = {"content": [{"type": "text", "text": '{"a": {"b": [10, 20]}}'}]}
    found, value = lookup_path(result, "a.b.1")
    assert found and value == 20
    found, _ = lookup_path(result, "a.zzz")
    assert not found


def test_compare_runs_regression():
    baseline = {"results": [
        {"case_id": 1, "tool_name": "a", "passed": True, "latency_ms": 100},
        {"case_id": 2, "tool_name": "b", "passed": False, "latency_ms": 50},
    ]}
    current = {"results": [
        {"case_id": 1, "tool_name": "a", "passed": False, "latency_ms": 260},
        {"case_id": 2, "tool_name": "b", "passed": True, "latency_ms": 40},
        {"case_id": 3, "tool_name": "c", "passed": True, "latency_ms": 10},
    ]}
    out = compare_runs(baseline, current)
    assert out["summary"] == {"regressed": 1, "fixed": 1, "added": 1,
                              "removed": 0, "unchanged": 0}
    row1 = next(r for r in out["rows"] if r["case_id"] == 1)
    assert row1["latency_delta_ms"] == 160


# --- health -------------------------------------------------------------------

def test_health_score_math():
    events = [
        {"kind": "connect", "method": "", "latency_ms": None},
        {"kind": "connect", "method": "", "latency_ms": None},
        {"kind": "initialized", "method": "", "latency_ms": None},
        {"kind": "response", "method": "tools/call", "latency_ms": 50},
        {"kind": "response", "method": "tools/call", "latency_ms": 50},
        {"kind": "error", "method": "tools/call", "latency_ms": 50},
    ]
    runs = [{"passed": 3, "failed": 1}]
    discovery = {"tools": [
        {"name": "echo", "description": "Echo.",
         "inputSchema": {"type": "object",
                         "properties": {"text": {"type": "string"}},
                         "required": ["text"]}},
    ]}
    out = compute_health(events, runs, discovery)
    # connection 50 (w30), request success 66.7 (w25), latency 100 (w20),
    # tests 75 (w15), schema 100 (w10) -> weighted mean over 100.
    expected = (50 * 30 + (200 / 3) * 25 + 100 * 20 + 75 * 15 + 100 * 10) / 100
    assert out["score"] == round(expected, 1)
    assert set(out["components"]) == {"connection_reliability", "request_success",
                                      "latency", "test_pass_rate", "schema_sanity"}


def test_health_no_data():
    out = compute_health([], [], None)
    assert out["score"] is None


# --- security -----------------------------------------------------------------

def test_redact_hides_secrets():
    secret = "sk-test-1234567890abcdef"
    payload = {"headers": {"Authorization": f"Bearer {secret}"},
               "api_key": "whatever", "note": f"the key is {secret} ok"}
    cleaned = redact(payload, extra_secrets=[secret])
    text = str(cleaned)
    assert secret not in text
    assert cleaned["api_key"] == "***"


def test_ssrf_guard():
    assert is_private_host("http://127.0.0.1:8000/mcp")
    assert is_private_host("http://localhost:8000/mcp")
    assert is_private_host("http://192.168.1.10/mcp")
    assert check_http_target("http://127.0.0.1:8000/mcp", allow_local=False) is not None
    assert check_http_target("http://127.0.0.1:8000/mcp", allow_local=True) is None
    assert check_http_target("ftp://example.com/mcp", allow_local=True) is not None


def test_flag_tool_heuristics():
    write_tool = {"name": "sandbox_write", "description": "Write a file."}
    flags = flag_tool(write_tool)
    assert any(f["category"] == "file_write" for f in flags)
    assert all(f["advisory"] for f in flags)
    assert flag_tool({"name": "echo", "description": "Return text."}) == []
    mail = flag_tool({"name": "send_email", "description": "Send an email."})
    assert any(f["category"] == "network_send" for f in mail)


# --- codegen --------------------------------------------------------------------

def test_codegen_outputs():
    config = {"name": "demo", "transport": "stdio", "command": "python3",
              "args": ["server.py"]}
    out = codegen.generate(config, "echo")
    assert '"mcpServers"' in out["client_config_json"]
    assert "initialize" in out["python"]
    assert "initialize" in out["javascript"]
    http_config = {"name": "remote", "transport": "streamable_http",
                   "url": "https://example.com/mcp"}
    out2 = codegen.generate(http_config, "echo")
    assert "https://example.com/mcp" in out2["client_config_json"]


# --- demo -----------------------------------------------------------------------

def test_demo_is_labeled_simulated():
    payload = demo.demo_payload()
    assert payload["simulated"] is True
    assert "SIMULATED" in payload["label"]
    assert payload["discovery"]["simulated"] is True
    assert payload["suite_run"]["simulated"] is True

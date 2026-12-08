"""Simulated demonstration data for MCP Docket.

This module is the visitor demo: a completely fake MCP server presented
from built-in data. Nothing here touches a real process or network, and
every payload carries ``simulated: true`` so the UI can badge it. Real
connections never use this data.
"""

from __future__ import annotations

SIMULATED = True

DEMO_SERVER = {
    "name": "Acme Docs Server (Demo)",
    "transport": "stdio",
    "simulated": True,
    "serverInfo": {"name": "acme-docs-demo", "version": "2.1.0"},
    "protocolVersion": "2025-06-18",
    "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
}

DEMO_DISCOVERY = {
    "simulated": True,
    "tools": [
        {
            "name": "search_docs",
            "description": "Search the Acme documentation index.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "minLength": 1},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                },
                "required": ["query"],
            },
        },
        {
            "name": "get_page",
            "description": "Fetch one documentation page by slug.",
            "inputSchema": {
                "type": "object",
                "properties": {"slug": {"type": "string"}},
                "required": ["slug"],
            },
        },
        {
            "name": "slow_report",
            "description": "Generate a usage report. Known to be slow.",
            "inputSchema": {"type": "object", "properties": {}},
        },
        {
            "name": "send_email",
            "description": "Send an email to a customer on behalf of support.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "to": {"type": "string"},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["to", "subject", "body"],
            },
        },
    ],
    "resources": [
        {"uri": "acme://docs/index", "name": "Docs Index",
         "description": "Table of contents for the Acme docs.", "mimeType": "application/json"},
    ],
    "resourceTemplates": [
        {"uriTemplate": "acme://docs/{slug}", "name": "Doc Page",
         "description": "One documentation page.", "mimeType": "text/markdown"},
    ],
    "prompts": [
        {"name": "draft_reply", "description": "Draft a support reply.",
         "arguments": [{"name": "ticket", "description": "Ticket text", "required": True}]},
    ],
    "errors": {},
}

DEMO_CALLS = {
    "simulated": True,
    "calls": [
        {
            "tool": "search_docs",
            "arguments": {"query": "refund policy", "limit": 3},
            "status": "success",
            "latency_ms": 84,
            "request": {"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                        "params": {"name": "search_docs",
                                   "arguments": {"query": "refund policy", "limit": 3}}},
            "response": {"jsonrpc": "2.0", "id": 7, "result": {
                "content": [{"type": "text",
                             "text": "3 results: refunds, billing/refunds, plans"}]}},
        },
        {
            "tool": "search_docs",
            "arguments": {"limit": 3},
            "status": "error",
            "latency_ms": 12,
            "note": "Invalid arguments: the required 'query' property is missing. "
                    "MCP Docket's client-side schema validation catches this before sending.",
            "request": {"jsonrpc": "2.0", "id": 8, "method": "tools/call",
                        "params": {"name": "search_docs", "arguments": {"limit": 3}}},
            "response": {"jsonrpc": "2.0", "id": 8,
                         "error": {"code": -32602,
                                   "message": "missing required property 'query'"}},
        },
        {
            "tool": "get_page",
            "arguments": {"slug": "does-not-exist"},
            "status": "error",
            "latency_ms": 41,
            "note": "Tool-level error: the call succeeded at the protocol level "
                    "but the tool returned isError.",
            "request": {"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                        "params": {"name": "get_page",
                                   "arguments": {"slug": "does-not-exist"}}},
            "response": {"jsonrpc": "2.0", "id": 9, "result": {
                "content": [{"type": "text", "text": "Error: page not found"}],
                "isError": True}},
        },
        {
            "tool": "slow_report",
            "arguments": {},
            "status": "success",
            "latency_ms": 4200,
            "note": "Slow tool: 4.2 s. Latency this high drags the Health "
                    "Score's latency component down.",
            "request": {"jsonrpc": "2.0", "id": 10, "method": "tools/call",
                        "params": {"name": "slow_report", "arguments": {}}},
            "response": {"jsonrpc": "2.0", "id": 10, "result": {
                "content": [{"type": "text", "text": "Report generated."}]}},
        },
    ],
    "connection_failure": {
        "scenario": "Connecting with a wrong port / stopped server",
        "evidence": "initialize request timed out after 10 s; no response received",
        "doctor_recommendation": "Verify the server process is running and the "
                                 "URL or command is correct, then re-run the Doctor.",
    },
}

DEMO_DOCTOR = {
    "simulated": True,
    "connected": True,
    "findings": [
        {"severity": "ok", "check": "handshake",
         "evidence": "Initialize succeeded. Negotiated protocol version 2025-06-18; server acme-docs-demo 2.1.0.",
         "recommendation": ""},
        {"severity": "warning", "check": "schema_sanity",
         "evidence": "tool 'slow_report' declares no properties and an empty description of its cost.",
         "recommendation": "Document slow or expensive tools so client developers can set timeouts."},
        {"severity": "warning", "check": "latency",
         "evidence": "slow_report took 4200 ms in the demo call set.",
         "recommendation": "Consider pagination or async patterns for report generation."},
    ],
}

DEMO_SUITE_RUN = {
    "simulated": True,
    "suite_name": "Acme Docs regression suite (Demo)",
    "passed": 3,
    "failed": 1,
    "results": [
        {"tool_name": "search_docs", "passed": True, "failures": [], "latency_ms": 84},
        {"tool_name": "get_page", "passed": True, "failures": [], "latency_ms": 38},
        {"tool_name": "slow_report", "passed": False,
         "failures": ["latency 4200 ms exceeds max 2000 ms"], "latency_ms": 4200},
        {"tool_name": "send_email", "passed": True, "failures": [], "latency_ms": 120},
    ],
    "regression_note": "Compared with the previous demo run, slow_report "
                       "regressed (was 1500 ms, now 4200 ms) and now fails "
                       "its latency expectation.",
}


def demo_payload() -> dict:
    return {
        "simulated": True,
        "label": "SIMULATED DEMO DATA: nothing here came from a real MCP server.",
        "server": DEMO_SERVER,
        "discovery": DEMO_DISCOVERY,
        "calls": DEMO_CALLS,
        "doctor": DEMO_DOCTOR,
        "suite_run": DEMO_SUITE_RUN,
    }

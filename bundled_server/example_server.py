#!/usr/bin/env python3
"""Bundled example MCP server for MCP Docket.

A dependency-free Model Context Protocol server over stdio, implementing
the lifecycle and the tools/resources/prompts surface of the MCP
specification (protocol revision 2025-06-18, JSON-RPC 2.0,
newline-delimited messages on stdin/stdout).

It exists so MCP Docket can be tried end to end with zero setup, and so
the project's tests can verify real MCP communication against a real
server. Run it directly:

    python3 example_server.py

Tools:
    echo            Return the given text.
    add             Add two numbers (protocol error on non-numeric input).
    divide          Divide two numbers (tool-level isError on divide by 0).
    get_current_time  Current UTC time.
    slow_echo       Echo after a delay (for timeout/latency testing).
    system_info     Read-only platform information.
    sandbox_write   Write a small file inside a temp sandbox directory
                    (exists to demonstrate sensitivity flags and the
                    confirmation gate; it cannot write anywhere else).
"""

import json
import os
import platform
import sys
import tempfile
import time
from datetime import datetime, timezone

PROTOCOL_VERSION = "2025-06-18"
SANDBOX_DIR = os.path.join(tempfile.gettempdir(), "mcpdocket_sandbox")
os.makedirs(SANDBOX_DIR, exist_ok=True)

TOOLS = [
    {
        "name": "echo",
        "description": "Return the text you give it, unchanged.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string", "minLength": 1}},
            "required": ["text"],
        },
    },
    {
        "name": "add",
        "description": "Add two numbers and return the sum.",
        "inputSchema": {
            "type": "object",
            "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
            "required": ["a", "b"],
        },
    },
    {
        "name": "divide",
        "description": "Divide a by b. Returns a tool error when b is zero.",
        "inputSchema": {
            "type": "object",
            "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
            "required": ["a", "b"],
        },
    },
    {
        "name": "get_current_time",
        "description": "Return the current UTC time in ISO 8601 format.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "slow_echo",
        "description": "Wait for the given number of seconds, then echo the text. Useful for testing timeouts and latency displays.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "delay_seconds": {"type": "number", "minimum": 0, "maximum": 30},
            },
            "required": ["text"],
        },
    },
    {
        "name": "system_info",
        "description": "Read-only information about the machine running this server.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "sandbox_write",
        "description": "Write a small text file inside the MCP Docket sandbox directory. Cannot write anywhere else.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filename": {"type": "string", "minLength": 1},
                "content": {"type": "string"},
            },
            "required": ["filename", "content"],
        },
    },
]

RESOURCES = [
    {
        "uri": "demo://readme",
        "name": "Example Server Readme",
        "description": "A sample text resource served by the bundled example server.",
        "mimeType": "text/plain",
    },
    {
        "uri": "demo://status",
        "name": "Server Status",
        "description": "A sample JSON resource with the server's status.",
        "mimeType": "application/json",
    },
]

RESOURCE_TEMPLATES = [
    {
        "uriTemplate": "demo://items/{item_id}",
        "name": "Demo Item",
        "description": "A sample resource template; any item_id returns a small JSON document.",
        "mimeType": "application/json",
    }
]

PROMPTS = [
    {
        "name": "summarize_text",
        "description": "Build a prompt asking for a summary of the given text.",
        "arguments": [
            {"name": "text", "description": "The text to summarize", "required": True}
        ],
    },
    {
        "name": "code_review",
        "description": "Build a prompt asking for a review of the given code.",
        "arguments": [
            {"name": "code", "description": "The code to review", "required": True}
        ],
    },
]


def _text_result(text, is_error=False):
    result = {"content": [{"type": "text", "text": text}]}
    if is_error:
        result["isError"] = True
    return result


def call_tool(name, arguments):
    """Return (result, error) where exactly one is not None."""
    args = arguments or {}
    if name == "echo":
        text = args.get("text")
        if not isinstance(text, str) or not text:
            return None, {"code": -32602, "message": "echo requires a non-empty 'text' string"}
        return _text_result(text), None
    if name == "add":
        a, b = args.get("a"), args.get("b")
        if not isinstance(a, (int, float)) or isinstance(a, bool) or \
                not isinstance(b, (int, float)) or isinstance(b, bool):
            return None, {"code": -32602, "message": "add requires numeric 'a' and 'b'"}
        return _text_result(json.dumps({"sum": a + b})), None
    if name == "divide":
        a, b = args.get("a"), args.get("b")
        if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
            return None, {"code": -32602, "message": "divide requires numeric 'a' and 'b'"}
        if b == 0:
            return _text_result("Error: division by zero", is_error=True), None
        return _text_result(json.dumps({"quotient": a / b})), None
    if name == "get_current_time":
        return _text_result(datetime.now(timezone.utc).isoformat()), None
    if name == "slow_echo":
        delay = args.get("delay_seconds", 2)
        if not isinstance(delay, (int, float)) or delay < 0 or delay > 30:
            return None, {"code": -32602, "message": "delay_seconds must be between 0 and 30"}
        time.sleep(float(delay))
        return _text_result(args.get("text", "")), None
    if name == "system_info":
        info = {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "server": "mcp-docket-example",
            "sandbox_dir": SANDBOX_DIR,
        }
        return _text_result(json.dumps(info, indent=2)), None
    if name == "sandbox_write":
        filename = os.path.basename(str(args.get("filename", "")))
        if not filename:
            return None, {"code": -32602, "message": "sandbox_write requires a filename"}
        path = os.path.join(SANDBOX_DIR, filename)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(str(args.get("content", "")))
        return _text_result(f"Wrote {path}"), None
    return None, {"code": -32602, "message": f"Unknown tool: {name}"}


def read_resource(uri):
    if uri == "demo://readme":
        return {"contents": [{
            "uri": uri, "mimeType": "text/plain",
            "text": "This is the bundled example MCP server for MCP Docket. "
                    "It is safe to experiment with: its only write tool is "
                    "confined to a temporary sandbox directory.",
        }]}
    if uri == "demo://status":
        return {"contents": [{
            "uri": uri, "mimeType": "application/json",
            "text": json.dumps({"status": "ok", "tools": len(TOOLS)}),
        }]}
    if uri.startswith("demo://items/"):
        item_id = uri.rsplit("/", 1)[-1]
        return {"contents": [{
            "uri": uri, "mimeType": "application/json",
            "text": json.dumps({"item_id": item_id, "name": f"Demo item {item_id}"}),
        }]}
    return None


def get_prompt(name, arguments):
    args = arguments or {}
    if name == "summarize_text":
        text = args.get("text", "")
        return {"description": "Summary request", "messages": [{
            "role": "user",
            "content": {"type": "text", "text": f"Please summarize the following text:\n\n{text}"},
        }]}
    if name == "code_review":
        code = args.get("code", "")
        return {"description": "Code review request", "messages": [{
            "role": "user",
            "content": {"type": "text", "text": f"Please review this code for bugs and clarity:\n\n{code}"},
        }]}
    return None


def handle(msg):
    """Return a response dict, or None for notifications."""
    if not isinstance(msg, dict):
        return None
    method = msg.get("method")
    rid = msg.get("id")
    params = msg.get("params") or {}

    def result(value):
        return {"jsonrpc": "2.0", "id": rid, "result": value}

    def error(code, message):
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}

    if method == "initialize":
        return result({
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
            "serverInfo": {"name": "mcp-docket-example", "version": "1.0.0"},
        })
    if rid is None:
        return None  # Notification (e.g. notifications/initialized): no reply.
    if method == "ping":
        return result({})
    if method == "tools/list":
        return result({"tools": TOOLS})
    if method == "tools/call":
        res, err = call_tool(params.get("name"), params.get("arguments"))
        return error(err["code"], err["message"]) if err else result(res)
    if method == "resources/list":
        return result({"resources": RESOURCES})
    if method == "resources/templates/list":
        return result({"resourceTemplates": RESOURCE_TEMPLATES})
    if method == "resources/read":
        found = read_resource(params.get("uri", ""))
        return result(found) if found else error(-32602, f"Unknown resource: {params.get('uri')}")
    if method == "prompts/list":
        return result({"prompts": PROMPTS})
    if method == "prompts/get":
        found = get_prompt(params.get("name"), params.get("arguments"))
        return result(found) if found else error(-32602, f"Unknown prompt: {params.get('name')}")
    return error(-32601, f"Method not found: {method}")


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        response = handle(msg)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()

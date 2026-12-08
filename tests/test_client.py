"""Integration tests: the real MCP client against the real bundled server."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mcpdocket.client import (JsonRpcError, McpClient, McpTimeout,
                              StdioTransport)

SERVER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "bundled_server", "example_server.py")


@pytest.fixture()
def client():
    c = McpClient(StdioTransport(sys.executable, [SERVER]))
    c.connect(timeout=10)
    yield c
    c.close()


def test_handshake_negotiates_version(client):
    assert client.protocol_version == "2025-06-18"
    assert client.server_info["name"] == "mcp-docket-example"
    assert "tools" in client.capabilities


def test_tools_discovery(client):
    tools, _ = client.list_tools()
    names = {t["name"] for t in tools}
    assert {"echo", "add", "divide", "get_current_time", "slow_echo",
            "system_info", "sandbox_write"} <= names
    echo = next(t for t in tools if t["name"] == "echo")
    assert echo["inputSchema"]["required"] == ["text"]


def test_call_echo_and_add(client):
    result, raw = client.call_tool("echo", {"text": "hello"})
    assert result["content"][0]["text"] == "hello"
    assert raw["latency_ms"] >= 0
    result, _ = client.call_tool("add", {"a": 2, "b": 3})
    assert '"sum": 5' in result["content"][0]["text"]


def test_invalid_arguments_protocol_error(client):
    with pytest.raises(JsonRpcError) as excinfo:
        client.call_tool("add", {"a": "not-a-number", "b": 1})
    assert excinfo.value.error["code"] == -32602


def test_tool_level_error_result(client):
    result, _ = client.call_tool("divide", {"a": 1, "b": 0})
    assert result["isError"] is True


def test_slow_tool_timeout(client):
    with pytest.raises(McpTimeout):
        client.call_tool("slow_echo", {"text": "x", "delay_seconds": 3}, timeout=0.5)


def test_resources_and_prompts_discovery(client):
    resources, _ = client.list_resources()
    assert {r["uri"] for r in resources} == {"demo://readme", "demo://status"}
    templates, _ = client.list_resource_templates()
    assert templates[0]["uriTemplate"] == "demo://items/{item_id}"
    result, _ = client.read_resource("demo://items/7")
    assert '"item_id": "7"' in result["contents"][0]["text"]
    prompts, _ = client.list_prompts()
    assert {p["name"] for p in prompts} == {"summarize_text", "code_review"}
    got, _ = client.get_prompt("summarize_text", {"text": "abc"})
    assert "abc" in got["messages"][0]["content"]["text"]


def test_discover_tolerates_everything(client):
    disc = client.discover(timeout=10)
    assert len(disc["tools"]) == 7
    assert len(disc["resources"]) == 2
    assert len(disc["prompts"]) == 2
    assert disc["errors"] == {}

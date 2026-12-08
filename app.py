#!/usr/bin/env python3
"""MCP Docket: a visual development, testing, debugging, and monitoring
environment for Model Context Protocol (MCP) servers.

Run with:  python3 app.py   (or bash run.sh)
Then open http://127.0.0.1:5000

Nothing connects anywhere on startup. Server processes are spawned only
when you explicitly connect to a saved configuration, and tools are
executed only when you explicitly call them (with an extra confirmation
for tools the Security Inspector flags).
"""

import json
import os
import sys
import threading
import uuid

from flask import Flask, jsonify, render_template, request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mcpdocket import codegen, demo, doctor as doctor_mod, health as health_mod
from mcpdocket import suites as suites_mod
from mcpdocket.client import (HttpTransport, JsonRpcError, McpClient,
                              McpError, StdioTransport)
from mcpdocket.schema import validate
from mcpdocket.security import (check_http_target, flag_tool, redact,
                                resolve_secret_ref)
from mcpdocket.store import Store

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
EXAMPLE_SERVER = os.path.join(BASE_DIR, "bundled_server", "example_server.py")

app = Flask(__name__)
store = Store()
connections: dict[int, dict] = {}  # server_id -> {"client": McpClient, "session_id": str, "secrets": [...]}
_lock = threading.Lock()


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _secrets_for(config) -> list[str]:
    """Resolved secret values for a config, used only for redaction."""
    values = []
    token = resolve_secret_ref(config.get("auth_token_ref"))
    if token:
        values.append(token)
    for raw in (config.get("headers") or {}).values():
        resolved = resolve_secret_ref(raw)
        if resolved:
            values.append(resolved)
    return values


def _log(server_id, session_id, kind, **kw):
    store.log_event(server_id, session_id, kind, **kw)


def _event_logger(server_id, session_id, secrets):
    def on_event(kind, data):
        method = data.get("method", "")
        req = redact(data["request"], secrets) if data.get("request") is not None else None
        resp = redact(data["response"], secrets) if data.get("response") is not None else None
        if kind == "response":
            _log(server_id, session_id, "response", method=method, status="ok",
                 latency_ms=data.get("latency_ms"), request=req, response=resp)
        elif kind == "error":
            _log(server_id, session_id, "error", method=method, status="error",
                 latency_ms=data.get("latency_ms"), request=req, response=resp,
                 error=redact(str(data.get("error", "")), secrets))
        else:
            _log(server_id, session_id, kind, method=method,
                 error=redact(str(data.get("error", "")), secrets) if data.get("error") else "")
    return on_event


def _build_client(config, server_id, session_id):
    secrets = _secrets_for(config)
    timeout = float(config.get("timeout_s", 30) or 30)
    if config.get("transport") == "streamable_http":
        block = check_http_target(config.get("url", ""), bool(config.get("allow_local")))
        if block:
            raise McpError(block)
        headers = {}
        for key, value in (config.get("headers") or {}).items():
            resolved = resolve_secret_ref(value)
            headers[key] = resolved if resolved is not None else value
        token = resolve_secret_ref(config.get("auth_token_ref"))
        if token:
            headers.setdefault("Authorization", f"Bearer {token}")
        transport = HttpTransport(config.get("url", ""), headers=headers, timeout=timeout)
    else:
        env = {}
        transport = StdioTransport(config.get("command", ""), config.get("args", []),
                                   env=env, cwd=config.get("cwd") or None)
    client = McpClient(transport, on_event=_event_logger(server_id, session_id, secrets))
    return client, secrets


def _connect(server_id: int):
    """Connect (explicit user action) and run discovery. Returns (conn, discovery)."""
    config = store.get_server(server_id)
    if config is None:
        raise McpError("Server not found")
    with _lock:
        existing = connections.get(server_id)
        if existing and existing["client"].connected:
            return existing, config.get("last_discovery")
    session_id = uuid.uuid4().hex[:12]
    client, secrets = _build_client(config, server_id, session_id)
    _log(server_id, session_id, "connect",
         method="initialize", status="attempt")
    info = client.connect(timeout=float(config.get("timeout_s", 30) or 30))
    discovery = client.discover(timeout=float(config.get("timeout_s", 30) or 30))
    for tool in discovery.get("tools", []):
        tool["security_flags"] = flag_tool(tool)
    store.set_discovery(server_id, discovery)
    conn = {"client": client, "session_id": session_id, "secrets": secrets, "info": info}
    with _lock:
        connections[server_id] = conn
    return conn, discovery


def _get_conn(server_id: int):
    conn = connections.get(server_id)
    if conn is None or not conn["client"].connected:
        raise McpError("Server is not connected. Connect first (connections are never automatic).")
    return conn


def seed_examples():
    """Create the bundled-server config and starter suite on first run.

    Creating a configuration never starts anything; the server process is
    spawned only when the user clicks Connect.
    """
    servers = store.list_servers()
    bundled = next((s for s in servers if s["name"] == "Bundled Example Server"), None)
    if bundled is None:
        sid = store.save_server({
            "name": "Bundled Example Server",
            "transport": "stdio",
            "command": sys.executable,
            "args": [EXAMPLE_SERVER],
            "timeout_s": 30,
        })
        bundled = store.get_server(sid)
    suites = store.list_suites()
    if not any(s["name"] == "Bundled server starter suite" for s in suites):
        suite_id = store.save_suite("Bundled server starter suite", bundled["id"])
        store.add_case(suite_id, {
            "tool_name": "echo", "arguments": {"text": "hello mcp"},
            "expect_status": "success", "contains_text": "hello mcp"})
        store.add_case(suite_id, {
            "tool_name": "add", "arguments": {"a": 2, "b": 3},
            "expect_status": "success", "jsonpath": "sum", "jsonpath_equals": 5})
        store.add_case(suite_id, {
            "tool_name": "divide", "arguments": {"a": 1, "b": 0},
            "expect_status": "error", "contains_text": "division by zero"})
        store.add_case(suite_id, {
            "tool_name": "slow_echo", "arguments": {"text": "slow", "delay_seconds": 1},
            "expect_status": "success", "contains_text": "slow", "max_latency_ms": 5000})


# ---------------------------------------------------------------------------
# pages
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html")


# ---------------------------------------------------------------------------
# server configs
# ---------------------------------------------------------------------------

@app.route("/api/servers", methods=["GET"])
def api_servers():
    out = []
    for server in store.list_servers():
        item = dict(server)
        item["connected"] = bool(connections.get(server["id"]) and
                                 connections[server["id"]]["client"].connected)
        item.pop("last_discovery", None)
        out.append(item)
    return jsonify(out)


@app.route("/api/servers", methods=["POST"])
def api_create_server():
    data = request.get_json(force=True)
    sid = store.save_server(data)
    return jsonify({"id": sid}), 201


@app.route("/api/servers/<int:server_id>", methods=["PUT"])
def api_update_server(server_id):
    data = request.get_json(force=True)
    store.save_server(data, server_id)
    return jsonify({"ok": True})


@app.route("/api/servers/<int:server_id>", methods=["DELETE"])
def api_delete_server(server_id):
    conn = connections.pop(server_id, None)
    if conn:
        conn["client"].close()
    store.delete_server(server_id)
    return jsonify({"ok": True})


@app.route("/api/servers/<int:server_id>", methods=["GET"])
def api_get_server(server_id):
    server = store.get_server(server_id)
    if server is None:
        return jsonify({"error": "not found"}), 404
    server["connected"] = bool(connections.get(server_id) and
                               connections[server_id]["client"].connected)
    return jsonify(server)


# ---------------------------------------------------------------------------
# connections and calls
# ---------------------------------------------------------------------------

@app.route("/api/servers/<int:server_id>/connect", methods=["POST"])
def api_connect(server_id):
    try:
        conn, discovery = _connect(server_id)
        return jsonify({
            "connected": True,
            "session_id": conn["session_id"],
            "info": conn["info"],
            "discovery": discovery,
        })
    except McpError as exc:
        config = store.get_server(server_id)
        secrets = _secrets_for(config) if config else []
        _log(server_id, "", "error", method="initialize", status="error",
             error=redact(str(exc), secrets))
        return jsonify({"connected": False, "error": str(exc)}), 400


@app.route("/api/servers/<int:server_id>/disconnect", methods=["POST"])
def api_disconnect(server_id):
    conn = connections.pop(server_id, None)
    if conn:
        conn["client"].close()
        _log(server_id, conn["session_id"], "disconnect")
    return jsonify({"connected": False})


@app.route("/api/call", methods=["POST"])
def api_call():
    data = request.get_json(force=True)
    server_id = data.get("server_id")
    tool_name = data.get("tool")
    arguments = data.get("arguments") or {}
    try:
        conn = _get_conn(server_id)
    except McpError as exc:
        return jsonify({"error": str(exc)}), 400
    config = store.get_server(server_id)
    discovery = config.get("last_discovery") or {}
    tool = next((t for t in discovery.get("tools", []) if t.get("name") == tool_name), None)
    if tool is None:
        return jsonify({"error": f"Tool '{tool_name}' was not discovered on this server"}), 400

    # Client-side schema validation (fast feedback; server is the authority).
    errors = validate(tool.get("inputSchema") or {}, arguments)
    if errors:
        return jsonify({"error": "Argument validation failed", "validation_errors": errors}), 400

    # Confirmation gate for heuristically sensitive tools.
    flags = flag_tool(tool)
    if flags and not data.get("confirmed"):
        return jsonify({
            "error": "confirmation_required",
            "message": "This tool is flagged by the Security Inspector and "
                       "needs explicit confirmation before execution.",
            "flags": flags,
        }), 409

    secrets = conn["secrets"]
    try:
        result, raw = conn["client"].call_tool(tool_name, arguments)
        store.log_event(server_id, conn["session_id"], "tool_call",
                        method="tools/call", tool_name=tool_name, status="ok",
                        latency_ms=raw["latency_ms"],
                        request=redact(raw["request"], secrets),
                        response=redact(raw["response"], secrets))
        return jsonify({
            "status": "success",
            "is_error": bool(result.get("isError")) if isinstance(result, dict) else False,
            "result": redact(result, secrets),
            "request": redact(raw["request"], secrets),
            "response": redact(raw["response"], secrets),
            "latency_ms": raw["latency_ms"],
        })
    except JsonRpcError as exc:
        return jsonify({
            "status": "error",
            "error": redact(str(exc), secrets),
            "rpc_error": redact(exc.error, secrets),
        }), 200
    except McpError as exc:
        return jsonify({"status": "error", "error": redact(str(exc), secrets)}), 200


@app.route("/api/read_resource", methods=["POST"])
def api_read_resource():
    data = request.get_json(force=True)
    try:
        conn = _get_conn(data.get("server_id"))
        result, raw = conn["client"].read_resource(data.get("uri", ""))
        store.log_event(data["server_id"], conn["session_id"], "resource_read",
                        method="resources/read", status="ok",
                        latency_ms=raw["latency_ms"],
                        request=redact(raw["request"], conn["secrets"]),
                        response=redact(raw["response"], conn["secrets"]))
        return jsonify({"status": "success", "result": redact(result, conn["secrets"]),
                        "latency_ms": raw["latency_ms"]})
    except McpError as exc:
        return jsonify({"status": "error", "error": str(exc)}), 200


@app.route("/api/get_prompt", methods=["POST"])
def api_get_prompt():
    data = request.get_json(force=True)
    try:
        conn = _get_conn(data.get("server_id"))
        result, raw = conn["client"].get_prompt(data.get("name", ""), data.get("arguments") or {})
        return jsonify({"status": "success", "result": redact(result, conn["secrets"]),
                        "latency_ms": raw["latency_ms"]})
    except McpError as exc:
        return jsonify({"status": "error", "error": str(exc)}), 200


# ---------------------------------------------------------------------------
# doctor, health, compare, codegen
# ---------------------------------------------------------------------------

@app.route("/api/servers/<int:server_id>/doctor", methods=["POST"])
def api_doctor(server_id):
    config = store.get_server(server_id)
    if config is None:
        return jsonify({"error": "not found"}), 404
    timeout = float((request.get_json(silent=True) or {}).get("timeout", 10))
    report = doctor_mod.diagnose(config, timeout=timeout)
    secrets = _secrets_for(config)
    _log(server_id, "", "doctor", status="ok" if report["connected"] else "error",
         response=redact({"findings": report["findings"]}, secrets))
    if report.get("discovery"):
        for tool in report["discovery"].get("tools", []):
            tool["security_flags"] = flag_tool(tool)
        store.set_discovery(server_id, report["discovery"])
    return jsonify(report)


@app.route("/api/servers/<int:server_id>/health", methods=["GET"])
def api_health(server_id):
    config = store.get_server(server_id)
    if config is None:
        return jsonify({"error": "not found"}), 404
    events = store.list_events(server_id=server_id, limit=1000)
    runs = []
    for suite in store.list_suites():
        if suite.get("server_id") == server_id:
            runs.extend(store.list_runs(suite["id"]))
    return jsonify(health_mod.compute_health(events, runs, config.get("last_discovery")))


@app.route("/api/compare", methods=["GET"])
def api_compare():
    ids = [int(x) for x in (request.args.get("ids") or "").split(",") if x.strip()]
    out = []
    for server_id in ids:
        config = store.get_server(server_id)
        if config is None:
            continue
        events = store.list_events(server_id=server_id, limit=1000)
        runs = []
        for suite in store.list_suites():
            if suite.get("server_id") == server_id:
                runs.extend(store.list_runs(suite["id"]))
        health = health_mod.compute_health(events, runs, config.get("last_discovery"))
        latencies = [e["latency_ms"] for e in events
                     if e["kind"] == "response" and e.get("latency_ms") is not None]
        import statistics
        disc = config.get("last_discovery") or {}
        out.append({
            "id": server_id,
            "name": config["name"],
            "transport": config["transport"],
            "tools": [t.get("name") for t in disc.get("tools", [])],
            "resources": len(disc.get("resources", [])),
            "prompts": len(disc.get("prompts", [])),
            "health": health.get("score"),
            "median_latency_ms": round(statistics.median(latencies), 1) if latencies else None,
            "test_runs": len(runs),
            "test_pass_rate": (
                round(100.0 * sum(r["passed"] for r in runs) /
                      max(sum(r["passed"] + r["failed"] for r in runs), 1), 1)
                if runs else None),
        })
    return jsonify(out)


@app.route("/api/servers/<int:server_id>/codegen", methods=["GET"])
def api_codegen(server_id):
    config = store.get_server(server_id)
    if config is None:
        return jsonify({"error": "not found"}), 404
    tool = request.args.get("tool", "echo")
    return jsonify(codegen.generate(config, tool))


# ---------------------------------------------------------------------------
# history
# ---------------------------------------------------------------------------

@app.route("/api/history", methods=["GET"])
def api_history():
    server_id = request.args.get("server_id", type=int)
    session_id = request.args.get("session_id") or None
    kind = request.args.get("kind") or None
    events = store.list_events(server_id=server_id, session_id=session_id, kind=kind)
    return jsonify(events)


@app.route("/api/history/export", methods=["GET"])
def api_history_export():
    server_id = request.args.get("server_id", type=int)
    events = store.list_events(server_id=server_id, limit=2000)
    payload = json.dumps({"exported_by": "MCP Docket", "events": events}, indent=2)
    return app.response_class(payload, mimetype="application/json", headers={
        "Content-Disposition": "attachment; filename=mcpdocket-history.json"})


# ---------------------------------------------------------------------------
# test suites
# ---------------------------------------------------------------------------

@app.route("/api/suites", methods=["GET"])
def api_suites():
    return jsonify(store.list_suites())


@app.route("/api/suites", methods=["POST"])
def api_create_suite():
    data = request.get_json(force=True)
    sid = store.save_suite(data.get("name", "Untitled suite"), data.get("server_id"))
    return jsonify({"id": sid}), 201


@app.route("/api/suites/<int:suite_id>", methods=["DELETE"])
def api_delete_suite(suite_id):
    store.delete_suite(suite_id)
    return jsonify({"ok": True})


@app.route("/api/suites/<int:suite_id>/cases", methods=["POST"])
def api_add_case(suite_id):
    data = request.get_json(force=True)
    cid = store.add_case(suite_id, data)
    return jsonify({"id": cid}), 201


@app.route("/api/cases/<int:case_id>", methods=["DELETE"])
def api_delete_case(case_id):
    store.delete_case(case_id)
    return jsonify({"ok": True})


@app.route("/api/suites/<int:suite_id>/run", methods=["POST"])
def api_run_suite(suite_id):
    suite = store.get_suite(suite_id)
    if suite is None:
        return jsonify({"error": "suite not found"}), 404
    server_id = suite.get("server_id")
    try:
        conn, _disc = _connect(server_id)
    except McpError as exc:
        return jsonify({"error": f"could not connect: {exc}"}), 400
    client = conn["client"]
    results = []
    for case in suite["cases"]:
        try:
            result, raw = client.call_tool(case["tool_name"], case["arguments"])
            outcome = {"status": "success", "result": result,
                       "is_error": bool(isinstance(result, dict) and result.get("isError")),
                       "latency_ms": raw["latency_ms"], "error": ""}
        except McpError as exc:
            outcome = {"status": "error", "result": None,
                       "latency_ms": None, "error": str(exc)}
        results.append(suites_mod.evaluate_case(case, outcome))
    run_id = store.save_run(suite_id, server_id, results)
    run = store.get_run(run_id)
    return jsonify(run)


@app.route("/api/suites/<int:suite_id>/runs", methods=["GET"])
def api_suite_runs(suite_id):
    return jsonify(store.list_runs(suite_id))


@app.route("/api/compare_runs", methods=["GET"])
def api_compare_runs():
    a = store.get_run(request.args.get("a", type=int))
    b = store.get_run(request.args.get("b", type=int))
    if a is None or b is None:
        return jsonify({"error": "run not found"}), 404
    return jsonify(suites_mod.compare_runs(a, b))


# ---------------------------------------------------------------------------
# demo (simulated)
# ---------------------------------------------------------------------------

@app.route("/api/demo", methods=["GET"])
def api_demo():
    return jsonify(demo.demo_payload())


seed_examples()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")))

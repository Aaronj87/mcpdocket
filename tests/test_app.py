"""App-level tests: API flows through Flask's test client with a temp DB.

Covers the Doctor (good and broken configs), the confirmation gate,
secret redaction in stored history, the SSRF guard over HTTP configs,
suite runs, and the demo endpoint.
"""

import importlib
import json
import os
import sys

import pytest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

SECRET = "sk-live-abcdef1234567890"


@pytest.fixture()
def flask_app(tmp_path, monkeypatch):
    monkeypatch.setenv("MCPDOCKET_TEST_TOKEN", SECRET)
    import mcpdocket.store as store_mod
    test_db = str(tmp_path / "test.db")
    original = store_mod.Store
    monkeypatch.setattr(store_mod, "Store", lambda: original(test_db))
    import app as app_mod
    importlib.reload(app_mod)
    app_mod.app.config.update(TESTING=True)
    yield app_mod
    for conn in list(app_mod.connections.values()):
        conn["client"].close()
    app_mod.connections.clear()


@pytest.fixture()
def http(flask_app):
    return flask_app.app.test_client()


def _bundled_id(http):
    servers = http.get("/api/servers").get_json()
    return next(s["id"] for s in servers if s["name"] == "Bundled Example Server")


def test_home_page(http):
    assert http.get("/").status_code == 200


def test_connect_and_discovery_via_api(http):
    sid = _bundled_id(http)
    resp = http.post(f"/api/servers/{sid}/connect")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["connected"] is True
    assert data["info"]["protocolVersion"] == "2025-06-18"
    names = {t["name"] for t in data["discovery"]["tools"]}
    assert "echo" in names and "sandbox_write" in names
    write_tool = next(t for t in data["discovery"]["tools"] if t["name"] == "sandbox_write")
    assert write_tool["security_flags"]


def test_call_flow_and_validation(http):
    sid = _bundled_id(http)
    http.post(f"/api/servers/{sid}/connect")
    ok = http.post("/api/call", json={"server_id": sid, "tool": "add",
                                      "arguments": {"a": 4, "b": 6}})
    assert ok.status_code == 200
    assert ok.get_json()["status"] == "success"
    bad = http.post("/api/call", json={"server_id": sid, "tool": "add",
                                       "arguments": {"a": "x"}})
    assert bad.status_code == 400
    assert bad.get_json()["validation_errors"]


def test_confirmation_gate_for_flagged_tool(http):
    sid = _bundled_id(http)
    http.post(f"/api/servers/{sid}/connect")
    blocked = http.post("/api/call", json={
        "server_id": sid, "tool": "sandbox_write",
        "arguments": {"filename": "gate.txt", "content": "hi"}})
    assert blocked.status_code == 409
    assert blocked.get_json()["error"] == "confirmation_required"
    allowed = http.post("/api/call", json={
        "server_id": sid, "tool": "sandbox_write",
        "arguments": {"filename": "gate.txt", "content": "hi"}, "confirmed": True})
    assert allowed.status_code == 200
    assert allowed.get_json()["status"] == "success"


def test_history_recorded_and_redacted(http):
    sid = _bundled_id(http)
    http.post(f"/api/servers/{sid}/connect")
    http.post("/api/call", json={"server_id": sid, "tool": "echo",
                                 "arguments": {"text": f"key is {SECRET}"}})
    history = http.get(f"/api/history?server_id={sid}").get_json()
    assert any(e["kind"] == "tool_call" for e in history)
    assert SECRET not in json.dumps(history)
    export = http.get("/api/history/export").data.decode()
    assert SECRET not in export


def test_doctor_good_and_broken(http, flask_app):
    sid = _bundled_id(http)
    report = http.post(f"/api/servers/{sid}/doctor", json={}).get_json()
    assert report["connected"] is True
    assert any(f["check"] == "handshake" and f["severity"] == "ok"
               for f in report["findings"])

    broken_id = flask_app.store.save_server({
        "name": "Broken", "transport": "stdio",
        "command": "definitely-not-a-real-command-xyz", "args": []})
    report = http.post(f"/api/servers/{broken_id}/doctor", json={}).get_json()
    assert report["connected"] is False
    assert any(f["severity"] == "error" for f in report["findings"])

    dead_id = flask_app.store.save_server({
        "name": "Dead HTTP", "transport": "streamable_http",
        "url": "http://127.0.0.1:9/mcp", "allow_local": True, "timeout_s": 3})
    report = http.post(f"/api/servers/{dead_id}/doctor", json={"timeout": 3}).get_json()
    assert report["connected"] is False
    assert any(f["severity"] == "error" for f in report["findings"])


def test_ssrf_guard_blocks_private_http(http, flask_app):
    sid = flask_app.store.save_server({
        "name": "Private HTTP", "transport": "streamable_http",
        "url": "http://127.0.0.1:8000/mcp", "allow_local": False})
    resp = http.post(f"/api/servers/{sid}/connect")
    assert resp.status_code == 400
    assert "SSRF" in resp.get_json()["error"]


def test_starter_suite_run_and_compare(http):
    sid = _bundled_id(http)
    suites = http.get("/api/suites").get_json()
    suite = next(s for s in suites if s["name"] == "Bundled server starter suite")
    run1 = http.post(f"/api/suites/{suite['id']}/run", json={}).get_json()
    assert run1["passed"] == 4 and run1["failed"] == 0
    run2 = http.post(f"/api/suites/{suite['id']}/run", json={}).get_json()
    cmp_out = http.get(f"/api/compare_runs?a={run1['id']}&b={run2['id']}").get_json()
    assert cmp_out["summary"]["regressed"] == 0
    assert cmp_out["summary"]["unchanged"] == 4


def test_health_endpoint_after_activity(http):
    sid = _bundled_id(http)
    http.post(f"/api/servers/{sid}/connect")
    http.post("/api/call", json={"server_id": sid, "tool": "echo",
                                 "arguments": {"text": "hi"}})
    health = http.get(f"/api/servers/{sid}/health").get_json()
    assert health["score"] is not None
    assert "operational health" in health["note"].lower()


def test_demo_endpoint_labeled(http):
    payload = http.get("/api/demo").get_json()
    assert payload["simulated"] is True
    assert "SIMULATED" in payload["label"]


def test_codegen_endpoint(http):
    sid = _bundled_id(http)
    out = http.get(f"/api/servers/{sid}/codegen?tool=echo").get_json()
    assert "mcpServers" in out["client_config_json"]
    assert "Bundled Example Server" in out["client_config_json"]

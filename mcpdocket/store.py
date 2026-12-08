"""SQLite storage for MCP Docket: server configs, event history, test suites.

Server configurations store credential *references* only (``env:NAME`` or
``secret:NAME``), never resolved secret values. Event payloads are stored
already redacted by the application layer.

A short-lived connection is opened per operation, so the store is safe to
use from Flask's request threads.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import closing

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "mcpdocket.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS servers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    transport TEXT NOT NULL DEFAULT 'stdio',
    command TEXT DEFAULT '',
    args_json TEXT DEFAULT '[]',
    cwd TEXT DEFAULT '',
    url TEXT DEFAULT '',
    auth_token_ref TEXT DEFAULT '',
    headers_json TEXT DEFAULT '{}',
    timeout_s REAL DEFAULT 30,
    allow_local INTEGER DEFAULT 0,
    created_at REAL,
    last_discovery_json TEXT DEFAULT '',
    last_connected_at REAL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    server_id INTEGER,
    session_id TEXT DEFAULT '',
    ts REAL,
    kind TEXT DEFAULT '',
    method TEXT DEFAULT '',
    tool_name TEXT DEFAULT '',
    status TEXT DEFAULT '',
    latency_ms REAL,
    request_json TEXT DEFAULT '',
    response_json TEXT DEFAULT '',
    error TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS suites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    server_id INTEGER,
    created_at REAL
);
CREATE TABLE IF NOT EXISTS cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    suite_id INTEGER NOT NULL,
    tool_name TEXT NOT NULL,
    arguments_json TEXT DEFAULT '{}',
    expect_status TEXT DEFAULT 'success',
    contains_text TEXT DEFAULT '',
    jsonpath TEXT DEFAULT '',
    jsonpath_equals_json TEXT DEFAULT '',
    max_latency_ms REAL
);
CREATE TABLE IF NOT EXISTS suite_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    suite_id INTEGER NOT NULL,
    server_id INTEGER,
    ts REAL,
    passed INTEGER DEFAULT 0,
    failed INTEGER DEFAULT 0,
    results_json TEXT DEFAULT '[]'
);
"""


def _connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def _server_row(row) -> dict | None:
    if row is None:
        return None
    data = dict(row)
    data["args"] = json.loads(data.pop("args_json") or "[]")
    data["headers"] = json.loads(data.pop("headers_json") or "{}")
    data["allow_local"] = bool(data["allow_local"])
    disc = data.pop("last_discovery_json") or ""
    data["last_discovery"] = json.loads(disc) if disc else None
    return data


class Store:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        with closing(_connect(db_path)):
            pass  # Ensure the schema exists.

    # -- servers -----------------------------------------------------------
    def list_servers(self) -> list[dict]:
        with closing(_connect(self.db_path)) as conn:
            rows = conn.execute("SELECT * FROM servers ORDER BY id").fetchall()
        return [_server_row(r) for r in rows]

    def get_server(self, server_id: int) -> dict | None:
        with closing(_connect(self.db_path)) as conn:
            row = conn.execute("SELECT * FROM servers WHERE id=?", (server_id,)).fetchone()
        return _server_row(row)

    def save_server(self, data: dict, server_id: int | None = None) -> int:
        values = (
            data.get("name", "Untitled server"),
            data.get("transport", "stdio"),
            data.get("command", ""),
            json.dumps(data.get("args", [])),
            data.get("cwd", ""),
            data.get("url", ""),
            data.get("auth_token_ref", ""),
            json.dumps(data.get("headers", {})),
            float(data.get("timeout_s", 30) or 30),
            1 if data.get("allow_local") else 0,
        )
        with closing(_connect(self.db_path)) as conn:
            if server_id:
                conn.execute(
                    """UPDATE servers SET name=?, transport=?, command=?, args_json=?,
                       cwd=?, url=?, auth_token_ref=?, headers_json=?, timeout_s=?,
                       allow_local=? WHERE id=?""",
                    values + (server_id,),
                )
                conn.commit()
                return server_id
            cur = conn.execute(
                """INSERT INTO servers (name, transport, command, args_json, cwd, url,
                   auth_token_ref, headers_json, timeout_s, allow_local, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                values + (time.time(),),
            )
            conn.commit()
            return cur.lastrowid

    def delete_server(self, server_id: int):
        with closing(_connect(self.db_path)) as conn:
            conn.execute("DELETE FROM servers WHERE id=?", (server_id,))
            conn.commit()

    def set_discovery(self, server_id: int, discovery: dict):
        with closing(_connect(self.db_path)) as conn:
            conn.execute(
                "UPDATE servers SET last_discovery_json=?, last_connected_at=? WHERE id=?",
                (json.dumps(discovery), time.time(), server_id),
            )
            conn.commit()

    # -- events --------------------------------------------------------------
    def log_event(self, server_id, session_id, kind, method="", tool_name="",
                  status="", latency_ms=None, request=None, response=None, error=""):
        with closing(_connect(self.db_path)) as conn:
            conn.execute(
                """INSERT INTO events (server_id, session_id, ts, kind, method, tool_name,
                   status, latency_ms, request_json, response_json, error)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    server_id, session_id, time.time(), kind, method, tool_name, status,
                    latency_ms,
                    json.dumps(request) if request is not None else "",
                    json.dumps(response) if response is not None else "",
                    error,
                ),
            )
            conn.commit()

    def list_events(self, server_id=None, session_id=None, kind=None, limit=300) -> list[dict]:
        sql = "SELECT * FROM events WHERE 1=1"
        params: list = []
        if server_id is not None:
            sql += " AND server_id=?"
            params.append(server_id)
        if session_id:
            sql += " AND session_id=?"
            params.append(session_id)
        if kind:
            sql += " AND kind=?"
            params.append(kind)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with closing(_connect(self.db_path)) as conn:
            rows = conn.execute(sql, params).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            for field in ("request_json", "response_json"):
                raw = item.pop(field)
                item[field[:-5]] = json.loads(raw) if raw else None
            out.append(item)
        return out

    # -- suites ----------------------------------------------------------------
    def list_suites(self) -> list[dict]:
        with closing(_connect(self.db_path)) as conn:
            rows = conn.execute("SELECT * FROM suites ORDER BY id").fetchall()
        suites = []
        for row in rows:
            suite = dict(row)
            suite["cases"] = self.list_cases(suite["id"])
            suites.append(suite)
        return suites

    def get_suite(self, suite_id: int) -> dict | None:
        with closing(_connect(self.db_path)) as conn:
            row = conn.execute("SELECT * FROM suites WHERE id=?", (suite_id,)).fetchone()
        if row is None:
            return None
        suite = dict(row)
        suite["cases"] = self.list_cases(suite_id)
        return suite

    def save_suite(self, name: str, server_id) -> int:
        with closing(_connect(self.db_path)) as conn:
            cur = conn.execute(
                "INSERT INTO suites (name, server_id, created_at) VALUES (?,?,?)",
                (name, server_id, time.time()),
            )
            conn.commit()
            return cur.lastrowid

    def delete_suite(self, suite_id: int):
        with closing(_connect(self.db_path)) as conn:
            conn.execute("DELETE FROM suites WHERE id=?", (suite_id,))
            conn.execute("DELETE FROM cases WHERE suite_id=?", (suite_id,))
            conn.commit()

    def list_cases(self, suite_id: int) -> list[dict]:
        with closing(_connect(self.db_path)) as conn:
            rows = conn.execute(
                "SELECT * FROM cases WHERE suite_id=? ORDER BY id", (suite_id,)).fetchall()
        cases = []
        for row in rows:
            case = dict(row)
            case["arguments"] = json.loads(case.pop("arguments_json") or "{}")
            raw = case.pop("jsonpath_equals_json")
            case["jsonpath_equals"] = json.loads(raw) if raw else None
            cases.append(case)
        return cases

    def add_case(self, suite_id: int, data: dict) -> int:
        with closing(_connect(self.db_path)) as conn:
            cur = conn.execute(
                """INSERT INTO cases (suite_id, tool_name, arguments_json, expect_status,
                   contains_text, jsonpath, jsonpath_equals_json, max_latency_ms)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    suite_id,
                    data.get("tool_name", ""),
                    json.dumps(data.get("arguments", {})),
                    data.get("expect_status", "success"),
                    data.get("contains_text", ""),
                    data.get("jsonpath", ""),
                    json.dumps(data["jsonpath_equals"]) if data.get("jsonpath_equals") is not None else "",
                    data.get("max_latency_ms"),
                ),
            )
            conn.commit()
            return cur.lastrowid

    def delete_case(self, case_id: int):
        with closing(_connect(self.db_path)) as conn:
            conn.execute("DELETE FROM cases WHERE id=?", (case_id,))
            conn.commit()

    def save_run(self, suite_id: int, server_id, results: list[dict]) -> int:
        passed = sum(1 for r in results if r["passed"])
        with closing(_connect(self.db_path)) as conn:
            cur = conn.execute(
                """INSERT INTO suite_runs (suite_id, server_id, ts, passed, failed, results_json)
                   VALUES (?,?,?,?,?,?)""",
                (suite_id, server_id, time.time(), passed, len(results) - passed,
                 json.dumps(results)),
            )
            conn.commit()
            return cur.lastrowid

    def list_runs(self, suite_id: int) -> list[dict]:
        with closing(_connect(self.db_path)) as conn:
            rows = conn.execute(
                "SELECT * FROM suite_runs WHERE suite_id=? ORDER BY id DESC",
                (suite_id,)).fetchall()
        runs = []
        for row in rows:
            run = dict(row)
            run["results"] = json.loads(run.pop("results_json") or "[]")
            runs.append(run)
        return runs

    def get_run(self, run_id: int) -> dict | None:
        with closing(_connect(self.db_path)) as conn:
            row = conn.execute("SELECT * FROM suite_runs WHERE id=?", (run_id,)).fetchone()
        if row is None:
            return None
        run = dict(row)
        run["results"] = json.loads(run.pop("results_json") or "[]")
        return run

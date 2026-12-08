"""A real MCP client for MCP Docket.

Implements the Model Context Protocol lifecycle over JSON-RPC 2.0 as
described by the MCP specification (modelcontextprotocol.io), protocol
revision 2025-06-18 with negotiation: the client offers 2025-06-18 and
accepts whatever version the server selects, recording it.

Transports:
- ``stdio``: spawns the configured server process and speaks
  newline-delimited JSON over stdin/stdout.
- ``streamable_http``: POSTs JSON-RPC messages to the configured URL,
  tracks the ``Mcp-Session-Id`` header, and accepts both plain JSON and
  ``text/event-stream`` responses.

The client never connects or executes anything on its own: every action
is driven explicitly by the application layer.
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
import urllib.error
import urllib.request

PROTOCOL_VERSION = "2025-06-18"
CLIENT_INFO = {"name": "mcp-docket", "version": "0.1.0"}


class McpError(Exception):
    """Base error for MCP client failures."""


class McpTimeout(McpError):
    pass


class McpConnectionError(McpError):
    pass


class JsonRpcError(McpError):
    def __init__(self, error: dict):
        self.error = error or {}
        super().__init__(f"JSON-RPC error {self.error.get('code')}: {self.error.get('message')}")


# --------------------------------------------------------------------------
# stdio transport
# --------------------------------------------------------------------------

class StdioTransport:
    def __init__(self, command: str, args=None, env=None, cwd=None):
        self.command = command
        self.args = list(args or [])
        self.env = env or {}
        self.cwd = cwd
        self.proc = None
        self._queue: "queue.Queue" = queue.Queue()
        self._pending: dict[int, dict] = {}
        self._lock = threading.Lock()
        self._next_id = 0
        self._reader = None
        self._stderr_lines: list[str] = []

    # -- lifecycle ---------------------------------------------------------
    def start(self):
        full_env = dict(os.environ)
        full_env.update(self.env)
        try:
            self.proc = subprocess.Popen(
                [self.command, *self.args],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                env=full_env,
                cwd=self.cwd or None,
            )
        except FileNotFoundError:
            raise McpConnectionError(f"Command not found: {self.command}")
        except OSError as exc:
            raise McpConnectionError(f"Could not start '{self.command}': {exc}")
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()
        threading.Thread(target=self._stderr_loop, daemon=True).start()

    def _stderr_loop(self):
        try:
            for line in self.proc.stderr:
                self._stderr_lines.append(line.rstrip())
                del self._stderr_lines[:-50]
        except Exception:
            pass

    def _read_loop(self):
        try:
            for line in self.proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue  # Malformed line: ignore, never crash.
                if isinstance(msg, dict) and "id" in msg and ("result" in msg or "error" in msg):
                    with self._lock:
                        slot = self._pending.get(msg["id"])
                    if slot is not None:
                        slot["message"] = msg
                        slot["event"].set()
                elif isinstance(msg, dict) and "method" in msg and "id" in msg:
                    # Server-initiated request: MCP Docket supports none.
                    self._send({
                        "jsonrpc": "2.0", "id": msg["id"],
                        "error": {"code": -32601, "message": "Method not supported by MCP Docket"},
                    })
                # Server notifications are ignored.
        except Exception:
            pass
        finally:
            with self._lock:
                pending = list(self._pending.values())
            for slot in pending:
                slot["event"].set()

    def _send(self, msg: dict):
        if self.proc is None or self.proc.poll() is not None:
            raise McpConnectionError("Server process is not running")
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    # -- JSON-RPC ----------------------------------------------------------
    def request(self, method: str, params=None, timeout: float = 30.0) -> dict:
        with self._lock:
            self._next_id += 1
            rid = self._next_id
            slot = {"event": threading.Event(), "message": None}
            self._pending[rid] = slot
        msg = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            msg["params"] = params
        try:
            self._send(msg)
        except Exception:
            with self._lock:
                self._pending.pop(rid, None)
            raise
        if not slot["event"].wait(timeout):
            with self._lock:
                self._pending.pop(rid, None)
            raise McpTimeout(f"Request '{method}' timed out after {timeout}s")
        with self._lock:
            self._pending.pop(rid, None)
        resp = slot["message"]
        if resp is None:
            raise McpConnectionError(
                "Server closed the connection without responding"
                + (f". stderr: {'; '.join(self._stderr_lines[-3:])}" if self._stderr_lines else "")
            )
        return resp

    def notify(self, method: str, params=None):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self._send(msg)

    def close(self):
        try:
            if self.proc and self.proc.poll() is None:
                try:
                    self.proc.stdin.close()
                except Exception:
                    pass
                try:
                    self.proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.proc.terminate()
                    try:
                        self.proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        self.proc.kill()
        except Exception:
            pass


# --------------------------------------------------------------------------
# Streamable HTTP transport
# --------------------------------------------------------------------------

class HttpTransport:
    def __init__(self, url: str, headers=None, timeout: float = 30.0):
        self.url = url
        self.headers = dict(headers or {})
        self.default_timeout = timeout
        self.session_id = None
        self._next_id = 0
        self._lock = threading.Lock()

    def _post(self, msg: dict, timeout: float):
        body = json.dumps(msg).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        headers.update(self.headers)
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(self.url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                sid = resp.headers.get("Mcp-Session-Id")
                if sid:
                    self.session_id = sid
                raw = resp.read().decode("utf-8", "replace")
                ctype = resp.headers.get("Content-Type", "")
                return resp.status, ctype, raw
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", "replace") if exc.fp else ""
            err = McpConnectionError(f"HTTP {exc.code} from MCP server")
            err.http_status = exc.code
            err.body = raw
            raise err
        except urllib.error.URLError as exc:
            raise McpConnectionError(f"Could not reach MCP server: {exc.reason}")
        except (TimeoutError, OSError) as exc:
            raise McpTimeout(f"HTTP request timed out: {exc}")

    @staticmethod
    def _parse_body(ctype: str, raw: str, want_id):
        if not raw.strip():
            return None
        if "text/event-stream" in ctype:
            found = None
            for line in raw.splitlines():
                if line.startswith("data:"):
                    try:
                        msg = json.loads(line[5:].strip())
                    except ValueError:
                        continue
                    if isinstance(msg, dict) and msg.get("id") == want_id:
                        found = msg
            return found
        try:
            msg = json.loads(raw)
        except ValueError:
            raise McpConnectionError("Server returned a non-JSON response")
        return msg if isinstance(msg, dict) else None

    def request(self, method: str, params=None, timeout: float = None) -> dict:
        timeout = timeout if timeout is not None else self.default_timeout
        with self._lock:
            self._next_id += 1
            rid = self._next_id
        msg = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            msg["params"] = params
        status, ctype, raw = self._post(msg, timeout)
        resp = self._parse_body(ctype, raw, rid)
        if resp is None:
            raise McpConnectionError("Server returned no JSON-RPC response")
        return resp

    def notify(self, method: str, params=None):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        try:
            self._post(msg, self.default_timeout)
        except McpError:
            pass  # Notifications are fire-and-forget (servers answer 202).

    def close(self):
        self.session_id = None


# --------------------------------------------------------------------------
# Client
# --------------------------------------------------------------------------

class McpClient:
    """High-level MCP client driving one transport through the lifecycle."""

    def __init__(self, transport, on_event=None):
        self.transport = transport
        self.on_event = on_event or (lambda kind, data: None)
        self.protocol_version = None
        self.server_info = {}
        self.capabilities = {}
        self.connected = False

    # -- internal ----------------------------------------------------------
    def _emit(self, kind, **data):
        try:
            self.on_event(kind, data)
        except Exception:
            pass

    def _request(self, method, params=None, timeout=None):
        started = time.monotonic()
        kwargs = {}
        if timeout is not None:
            kwargs["timeout"] = timeout
        try:
            resp = self.transport.request(method, params, **kwargs)
        except McpError as exc:
            latency = (time.monotonic() - started) * 1000
            self._emit("error", method=method, error=str(exc), latency_ms=latency)
            raise
        latency = (time.monotonic() - started) * 1000
        request_msg = {"jsonrpc": "2.0", "method": method, "params": params}
        if "error" in resp:
            self._emit("error", method=method, error=str(resp["error"]),
                       latency_ms=latency, request=request_msg, response=resp)
            raise JsonRpcError(resp["error"])
        result = resp.get("result")
        self._emit("response", method=method, latency_ms=latency,
                   request=request_msg, response=resp)
        return result, {"request": request_msg, "response": resp, "latency_ms": latency}

    # -- lifecycle ---------------------------------------------------------
    def connect(self, timeout: float = 30.0) -> dict:
        if isinstance(self.transport, StdioTransport):
            self.transport.start()
        self._emit("connect", transport=type(self.transport).__name__)
        result, _raw = self._request("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": CLIENT_INFO,
        }, timeout=timeout)
        result = result or {}
        self.protocol_version = result.get("protocolVersion")
        self.server_info = result.get("serverInfo") or {}
        self.capabilities = result.get("capabilities") or {}
        self.transport.notify("notifications/initialized")
        self.connected = True
        self._emit("initialized", protocol_version=self.protocol_version,
                   server_info=self.server_info, capabilities=self.capabilities)
        return {
            "protocolVersion": self.protocol_version,
            "serverInfo": self.server_info,
            "capabilities": self.capabilities,
        }

    def close(self):
        if self.connected:
            self._emit("disconnect")
        self.connected = False
        self.transport.close()

    # -- protocol methods ----------------------------------------------------
    def ping(self, timeout=None):
        result, _ = self._request("ping", {}, timeout=timeout)
        return result

    def list_tools(self, timeout=None):
        result, raw = self._request("tools/list", {}, timeout=timeout)
        return (result or {}).get("tools", []), raw

    def call_tool(self, name: str, arguments=None, timeout=None):
        result, raw = self._request(
            "tools/call", {"name": name, "arguments": arguments or {}}, timeout=timeout)
        return result, raw

    def list_resources(self, timeout=None):
        result, raw = self._request("resources/list", {}, timeout=timeout)
        return (result or {}).get("resources", []), raw

    def list_resource_templates(self, timeout=None):
        result, raw = self._request("resources/templates/list", {}, timeout=timeout)
        return (result or {}).get("resourceTemplates", []), raw

    def read_resource(self, uri: str, timeout=None):
        result, raw = self._request("resources/read", {"uri": uri}, timeout=timeout)
        return result, raw

    def list_prompts(self, timeout=None):
        result, raw = self._request("prompts/list", {}, timeout=timeout)
        return (result or {}).get("prompts", []), raw

    def get_prompt(self, name: str, arguments=None, timeout=None):
        result, raw = self._request(
            "prompts/get", {"name": name, "arguments": arguments or {}}, timeout=timeout)
        return result, raw

    def discover(self, timeout=None) -> dict:
        """Run all discovery calls, tolerating unsupported capabilities."""
        out = {"tools": [], "resources": [], "resourceTemplates": [], "prompts": [],
               "errors": {}}
        for key, fn in [
            ("tools", self.list_tools),
            ("resources", self.list_resources),
            ("resourceTemplates", self.list_resource_templates),
            ("prompts", self.list_prompts),
        ]:
            try:
                items, _raw = fn(timeout=timeout)
                out[key] = items
            except McpError as exc:
                out[key] = []
                out["errors"][key] = str(exc)
        return out

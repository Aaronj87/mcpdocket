"""MCP Connection Doctor: evidence-based diagnostics for a server config.

Every finding is tied to something observable: a config value, a PATH
lookup, an HTTP status, a handshake result, or a discovered schema. The
Doctor never guesses; when it cannot observe something it says so.
"""

from __future__ import annotations

import shutil

from .client import HttpTransport, McpClient, McpConnectionError, McpError, StdioTransport
from .schema import schema_sanity
from .security import check_http_target


def _finding(severity, check, evidence, recommendation):
    return {
        "severity": severity,  # error | warning | ok | info
        "check": check,
        "evidence": evidence,
        "recommendation": recommendation,
    }


def build_transport(config: dict, secrets: dict):
    """Create a transport from a server config. ``secrets`` maps resolved
    secret values by reference name (used for redaction by the caller)."""
    timeout = float(config.get("timeout_s", 30) or 30)
    if config.get("transport") == "streamable_http":
        from .security import resolve_secret_ref

        headers = {}
        for key, value in (config.get("headers") or {}).items():
            resolved = resolve_secret_ref(value)
            headers[key] = resolved if resolved is not None else value
            if resolved:
                secrets[value] = resolved
        token = resolve_secret_ref(config.get("auth_token_ref"))
        if token:
            headers.setdefault("Authorization", f"Bearer {token}")
            secrets[config.get("auth_token_ref")] = token
        return HttpTransport(config.get("url", ""), headers=headers, timeout=timeout)
    env = {}
    return StdioTransport(
        config.get("command", ""), config.get("args", []), env=env,
        cwd=config.get("cwd") or None,
    )


def diagnose(config: dict, timeout: float = 10.0) -> dict:
    """Run diagnostics against a server configuration.

    Returns {"findings": [...], "connected": bool, "discovery": dict|None}.
    Connects only because the caller explicitly asked for diagnostics.
    """
    findings: list[dict] = []
    transport_kind = config.get("transport", "stdio")

    # --- config sanity (no connection yet) ---------------------------------
    if transport_kind == "stdio":
        command = (config.get("command") or "").strip()
        if not command:
            findings.append(_finding(
                "error", "configuration",
                "No command is configured for this stdio server.",
                "Set the command (and arguments) that start the MCP server."))
            return {"findings": findings, "connected": False, "discovery": None}
        import os
        if os.sep not in command:
            if shutil.which(command) is None:
                findings.append(_finding(
                    "error", "configuration",
                    f"Command '{command}' was not found on PATH.",
                    "Install the server, or use an absolute path to its executable."))
                return {"findings": findings, "connected": False, "discovery": None}
            findings.append(_finding(
                "ok", "configuration",
                f"Command '{command}' found at {shutil.which(command)}.",
                ""))
        else:
            if not os.path.exists(command):
                findings.append(_finding(
                    "error", "configuration",
                    f"Command path '{command}' does not exist.",
                    "Check the path, or use a command name that is on PATH."))
                return {"findings": findings, "connected": False, "discovery": None}
            findings.append(_finding(
                "ok", "configuration", f"Command path '{command}' exists.", ""))
    else:
        url = (config.get("url") or "").strip()
        if not url:
            findings.append(_finding(
                "error", "configuration", "No URL is configured.",
                "Set the Streamable HTTP endpoint URL for this server."))
            return {"findings": findings, "connected": False, "discovery": None}
        block = check_http_target(url, bool(config.get("allow_local")))
        if block:
            findings.append(_finding(
                "error", "ssrf_guard", block,
                "Only enable local network access for servers you trust and run yourself."))
            return {"findings": findings, "connected": False, "discovery": None}
        findings.append(_finding(
            "ok", "configuration", f"URL {url} passes the SSRF guard.", ""))

    # --- live handshake ------------------------------------------------------
    secrets: dict = {}
    try:
        transport = build_transport(config, secrets)
    except Exception as exc:  # defensive: transport construction should not crash the Doctor
        findings.append(_finding(
            "error", "transport", f"Could not build the transport: {exc}",
            "Review the server configuration."))
        return {"findings": findings, "connected": False, "discovery": None}

    client = McpClient(transport)
    try:
        info = client.connect(timeout=timeout)
        findings.append(_finding(
            "ok", "handshake",
            f"Initialize succeeded. Negotiated protocol version "
            f"{info.get('protocolVersion')}; server "
            f"{(info.get('serverInfo') or {}).get('name', 'unknown')} "
            f"{(info.get('serverInfo') or {}).get('version', '')}.",
            ""))
    except McpConnectionError as exc:
        status = getattr(exc, "http_status", None)
        if status in (401, 403):
            findings.append(_finding(
                "error", "authentication",
                f"The server answered HTTP {status} during the handshake: {exc}",
                "Check the bearer token or headers configured for this server. "
                "MCP Docket reads them from the env:/secret: reference at connect time."))
        elif "timed out" in str(exc).lower() or "timeout" in str(exc).lower():
            findings.append(_finding(
                "error", "timeout",
                f"The handshake did not complete within {timeout}s: {exc}",
                "Check that the server is running and reachable, or raise the timeout."))
        else:
            findings.append(_finding(
                "error", "transport",
                f"The connection failed: {exc}",
                "Verify the command or URL starts a real MCP server speaking JSON-RPC 2.0."))
        return {"findings": findings, "connected": False, "discovery": None}
    except McpError as exc:
        findings.append(_finding(
            "error", "handshake",
            f"The initialize handshake failed: {exc}",
            "The server may not implement the MCP lifecycle, or returned a "
            "protocol error. Check the raw history for the exact JSON-RPC error."))
        return {"findings": findings, "connected": False, "discovery": None}

    # --- discovery and schema sanity -----------------------------------------
    try:
        discovery = client.discover(timeout=timeout)
    finally:
        client.close()
    counts = {k: len(discovery.get(k, [])) for k in ("tools", "resources", "prompts")}
    findings.append(_finding(
        "ok", "discovery",
        f"Discovered {counts['tools']} tools, {counts['resources']} resources, "
        f"{counts['prompts']} prompts.",
        "" if counts["tools"] else "A server with no tools is unusual; check that "
        "the server enables its tools capability."))
    for kind, err in (discovery.get("errors") or {}).items():
        findings.append(_finding(
            "warning", "discovery",
            f"{kind} discovery returned an error: {err}",
            "The server may not implement this capability; that is valid MCP, "
            "but clients that expect it will fail."))
    problems = []
    for tool in discovery.get("tools", []):
        problems.extend(schema_sanity(tool))
    if problems:
        findings.append(_finding(
            "warning", "schema_sanity",
            "; ".join(problems[:8]),
            "Tighten the tool schemas: descriptions and typed, declared "
            "properties help both humans and models use the tools correctly."))
    else:
        findings.append(_finding(
            "ok", "schema_sanity",
            "All discovered tool schemas passed the sanity checks "
            "(names, descriptions, object input schemas, declared properties).",
            ""))
    return {"findings": findings, "connected": True, "discovery": discovery}

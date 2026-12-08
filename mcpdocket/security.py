"""Security helpers for MCP Docket.

Covers three things:

1. Secret handling: server configurations never store raw credential
   values. They store references: ``env:VAR_NAME`` (read from the process
   environment at connect time) or ``secret:NAME`` (read from a gitignored
   local secrets file). Resolved values are redacted from everything that
   gets persisted or exported.
2. Redaction of credential-looking data in payloads before storage.
3. An SSRF guard for Streamable HTTP servers, plus heuristic sensitivity
   flags for tools (advisory only).
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
from urllib.parse import urlparse

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECRETS_FILE = os.path.join(BASE_DIR, "mcpdocket-local-secrets.json")

SENSITIVE_KEYS = {
    "authorization", "api_key", "apikey", "api-key", "token", "access_token",
    "refresh_token", "password", "passwd", "secret", "client_secret",
    "auth", "bearer", "credential", "credentials", "private_key",
}

_PATTERNS = [
    re.compile(r"Bearer\s+[A-Za-z0-9._\-+/=]+", re.IGNORECASE),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{10,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{12,}\b"),
]


def load_local_secrets() -> dict:
    try:
        with open(SECRETS_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def resolve_secret_ref(ref: str | None) -> str | None:
    """Resolve an ``env:NAME`` or ``secret:NAME`` reference to a value.

    Plain values are returned unchanged (callers are expected to store
    references, but a literal is tolerated for local-only use and will be
    redacted from storage by :func:`redact`).
    """
    if not ref:
        return None
    if ref.startswith("env:"):
        return os.environ.get(ref[4:]) or None
    if ref.startswith("secret:"):
        return load_local_secrets().get(ref[7:]) or None
    return ref


def redact(obj, extra_secrets=()):
    """Deep-copy ``obj`` replacing credential-looking values with ``***``."""
    secrets = [s for s in extra_secrets if s and len(str(s)) >= 4]

    def scrub_str(text: str) -> str:
        out = text
        for secret in secrets:
            out = out.replace(str(secret), "***")
        for pat in _PATTERNS:
            out = pat.sub("***", out)
        return out

    def walk(value, key_hint=None):
        if isinstance(key_hint, str) and key_hint.lower() in SENSITIVE_KEYS:
            return "***"
        if isinstance(value, dict):
            return {k: walk(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [walk(v) for v in value]
        if isinstance(value, str):
            return scrub_str(value)
        return value

    return walk(obj)


def is_private_host(url: str) -> bool:
    """True when the URL host is loopback, private, link-local, or reserved."""
    host = urlparse(url).hostname
    if not host:
        return True
    if host.lower() in {"localhost"}:
        return True
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError):
        return True  # Unresolvable hosts are treated cautiously by the Doctor.
    for info in infos:
        ip_str = info[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return True
    return False


def check_http_target(url: str, allow_local: bool) -> str | None:
    """Return an error string when the SSRF guard blocks ``url``, else None."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return f"Unsupported URL scheme: {parsed.scheme or '(none)'}"
    if not parsed.hostname:
        return "URL has no host"
    if not allow_local and is_private_host(url):
        return (
            "Blocked by the SSRF guard: this URL resolves to a loopback, "
            "private, or link-local address. Enable 'allow local network "
            "servers' on this server configuration if it is intentional."
        )
    return None


# --- Heuristic sensitivity flags (ADVISORY ONLY) ---------------------------

_FLAG_RULES = [
    ("file_write", "May create, modify, or write files",
     ["write", "create_file", "save", "upload_file", "append"]),
    ("file_delete", "May delete or move files",
     ["delete", "remove", "unlink", "rmdir", "move_file", "rename"]),
    ("shell", "May execute shell commands or code",
     ["exec", "shell", "command", "run_code", "bash", "subprocess", "eval", "script"]),
    ("network_send", "May send data to external services or people",
     ["send", "post_to", "publish", "email", "message", "webhook", "notify", "tweet"]),
    ("credentials", "May access credentials or secrets",
     ["secret", "token", "password", "credential", "api_key", "apikey", "vault"]),
    ("payments", "May perform financial transactions",
     ["payment", "pay", "charge", "transfer", "purchase", "refund", "invoice", "checkout"]),
    ("database_write", "May modify database contents",
     ["insert", "update_record", "drop_table", "truncate", "sql"]),
]


def flag_tool(tool: dict) -> list[dict]:
    """Return advisory sensitivity flags for a discovered tool.

    These are keyword heuristics over the tool name and description. They
    are NOT a security guarantee in either direction: an unflagged tool can
    still be dangerous and a flagged tool can be harmless.
    """
    name = (tool.get("name") or "").lower()
    desc = (tool.get("description") or "").lower()
    flags = []
    for category, reason, keywords in _FLAG_RULES:
        hits = [kw for kw in keywords if kw in name or kw in desc]
        if hits:
            flags.append({
                "category": category,
                "reason": reason,
                "matched": sorted(set(hits)),
                "advisory": True,
            })
    return flags

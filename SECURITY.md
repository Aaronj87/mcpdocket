# Security and Privacy: MCP Docket

MCP Docket is a local developer tool. It runs on your machine, binds to
127.0.0.1 by default, and has no account system and no telemetry. This
document describes its security model honestly, including its limits.

## What MCP Docket does

- **Explicit execution only.** A stdio server process is spawned only
  when you click Connect on a server configuration you created. A tool
  is executed only when you submit it in the Playground or run a test
  suite you created. Discovery never calls tools.
- **No downloads.** MCP Docket never downloads server code or runs
  commands from the network. If a configuration says `npx some-server`,
  that is your configuration doing what you told it to; review commands
  before connecting, exactly as you would in a terminal.
- **SSRF guard.** Streamable HTTP configurations are checked before
  connecting: URLs resolving to loopback, private, link-local, or
  reserved addresses are refused unless that configuration has "allow
  local network servers" enabled. The guard resolves the hostname at
  check time; it cannot defend against a hostile DNS server rebinding
  between check and connect, so only enable local access for servers
  you run and trust.
- **Credential handling.** Configurations store references, not values:
  `env:VAR_NAME` reads from the environment at connect time, and
  `secret:NAME` reads from `mcpdocket-local-secrets.json`, a gitignored
  file you manage. Resolved secret values, bearer tokens, and
  credential-shaped strings (common key formats and sensitive field
  names) are redacted before payloads are written to the SQLite
  history, shown in exports, or returned by the API.
- **Confirmation gate.** Tools flagged by the Security Inspector
  require an explicit per-call confirmation in the UI, and the API
  refuses unconfirmed calls to flagged tools with HTTP 409.
- **Untrusted content.** Tool descriptions, results, and server
  metadata are treated as untrusted data. The frontend renders them as
  text, never as HTML.

## What the Security Inspector is, and is not

The inspector flags tools by keyword heuristics over names and
descriptions (file writes, deletes, shell execution, network sends,
credentials, payments, database writes). It is an advisory tripwire to
slow you down before running something sensitive. It is **not** a
security classification: a tool named `get_report` can still delete
your files, and a tool named `delete_cache` can be harmless. The
confirmation gate reduces accidental execution; it does not make a
malicious server safe.

## Known limitations

- MCP Docket runs with your user's privileges, and so does every stdio
  server you connect. There is no sandbox. Only connect servers you
  would run in a terminal yourself.
- Redaction is pattern-based. A secret in an unusual format, or split
  across fields, can slip through. Review history exports before
  sharing them.
- The app itself has no authentication; anyone who can reach the port
  can use it. It binds to 127.0.0.1 by default. Do not expose it to a
  network without putting your own access controls in front of it.
- The simulated demo contains no real data and cannot connect anywhere.

## Reporting a vulnerability

This is a pre-release local project. Report issues to the repository
owner through the GitHub repository's security advisory flow once the
project is published; before publication, contact the owner directly.
Please include reproduction steps and the MCP Docket version.

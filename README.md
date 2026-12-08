# MCP Docket

A visual development, testing, debugging, and monitoring environment for
[Model Context Protocol](https://modelcontextprotocol.io) (MCP) servers.
Connect to a server, discover what it offers, test its tools from
schema-generated forms, save regression test suites, diagnose connection
problems, and keep a full history of everything that happened, all in one
local app with no account and no cloud component.

> **Name note:** This project was renamed from "MCP Studio" to
> **MCP Docket** on 2026-12-08. The name check
> ([NAME-CHECK-2026-12-08.md](NAME-CHECK-2026-12-08.md)) found "MCP
> Studio" is AVOID (Nexla and DigitalAPI sell exact-name products in the
> MCP space). Two screening rounds found no fully collision-free name in
> this crowded namespace; MCP Docket was the closest match with no
> exact-name competitor, and its CAUTION status and residual risks are
> documented in the name check.

![MCP Docket dashboard](docs/screenshots/dashboard.png)
*(Screenshot placeholder: capture the Servers view after connecting to the bundled example server.)*

![Tool playground](docs/screenshots/playground.png)
*(Screenshot placeholder: capture the Playground with the `add` tool result and raw JSON panes.)*

## Why

The official MCP Inspector is excellent for poking one server by hand,
but it stops there: nothing is saved, there are no reusable tests, and a
failed connection is just an error message. MCP Docket keeps the
inspector experience and adds the workflow around it: persistent
history, a Connection Doctor that explains failures, regression suites
that catch server changes, a transparent health score, side-by-side
capability comparison, and generated starter integration code.

## Features

- **Real MCP client** speaking JSON-RPC 2.0 per the specification:
  `initialize` handshake with protocol version negotiation (offers
  2025-06-18), `notifications/initialized`, tools, resources, resource
  templates, and prompts, over **stdio** and **Streamable HTTP**
  (plain JSON or SSE responses, `Mcp-Session-Id` session handling).
- **Server configurations**: save many servers (stdio command/args or
  HTTP URL), each with its own timeout and security settings. Nothing is
  ever started automatically: a server process runs only when you click
  Connect on a configuration you saved.
- **Visual Tool Playground**: forms generated from each tool's
  `inputSchema`, client-side validation (a documented JSON Schema
  subset), a raw JSON mode, and side-by-side raw request/response panes
  with latency.
- **Connection Doctor**: diagnostics for config mistakes, commands not
  on PATH, unreachable endpoints, auth failures (HTTP 401/403), timeouts,
  handshake/protocol failures, and tool schema sanity, each finding tied
  to observable evidence with a concrete recommendation.
- **Test Suite Builder**: reusable cases with expectations (success or
  error, result contains, JSON path equals, max latency), saved runs,
  and a regression comparison between any two runs of a suite.
- **Health Score**: a transparent 0-100 score computed only from measured
  data (connection reliability, request success, median latency, test
  pass rate, schema sanity). Formula documented below. It measures
  operational health only, not security, correctness, or production
  readiness.
- **Capability Comparison**: side-by-side tools, resources, prompts,
  transport, health, latency, and test pass rates for multiple servers.
- **Execution Timeline and History**: every connection event, discovery,
  call, and error recorded in SQLite with redacted payloads; filterable
  and exportable as JSON.
- **Security and Permission Inspector**: heuristic flags on tools that
  look like they write or delete files, run commands, send data, touch
  credentials, or move money. Flags are advisory (see Security), and
  flagged tools require an explicit confirmation before each execution.
- **Integration Code Generator**: an `mcpServers` client config plus
  minimal Python and JavaScript client examples for a server and tool.
- **Bundled example MCP server**: a dependency-free Python stdio server
  (echo, add, divide, time, a slow tool, system info, and a
  sandbox-confined write tool) with resources, templates, and prompts,
  plus a starter test suite. Real execution, zero setup.
- **Simulated demo**: a clearly labeled fake server for visitors who
  cannot run local processes. Every demo screen is badged SIMULATED and
  demo data never mixes with real history.

## Quickstart

```sh
./run.sh
```

This creates a virtualenv, installs Flask and pytest, and starts the app
on http://127.0.0.1:5000. Then:

1. Open the **Servers** view. A "Bundled Example Server" configuration is
   already there (creating it started nothing).
2. Click **Connect**. MCP Docket spawns the bundled server, runs the
   handshake, and discovers its 7 tools, 2 resources, and 2 prompts.
3. Open the **Playground**, pick `add`, enter two numbers, and execute.
4. Open **Test Suites** and run the "Bundled server starter suite".
5. Run the **Connection Doctor** on the server to see a clean report,
   then add a server with a nonsense command and run it again to see a
   useful failure.

To try the bundled server standalone:

```sh
python3 bundled_server/example_server.py
```

(it speaks MCP on stdin/stdout, so it will sit quietly waiting for
JSON-RPC input).

## Architecture

```
Browser UI (vanilla JS)
        |  HTTP/JSON
Flask app (app.py) ---- SQLite (servers, events, suites, runs)
        |
MCP client (mcpdocket/client.py)
   |                    |
stdio transport     Streamable HTTP transport
(spawned process)   (POST + Mcp-Session-Id, SSRF-guarded)
   |                    |
Your MCP servers    Your MCP servers
```

See [docs/architecture.svg](docs/architecture.svg). Modules:
`client.py` (protocol + transports), `schema.py` (JSON Schema subset
validator and schema sanity checks), `security.py` (secret references,
redaction, SSRF guard, sensitivity heuristics), `doctor.py`
(diagnostics), `health.py` (health score), `suites.py` (case evaluation
and regression comparison), `codegen.py` (integration code generator),
`demo.py` (simulated demo data), `store.py` (SQLite).

## Health Score formula

Components (weights renormalize when a component has no data):
connection reliability 30, request success 25, latency 20 (median
request latency: 100 ms or less scores 100, 5000 ms or more scores 0,
linear between), test pass rate 15, schema sanity 10. The score is
computed only from events MCP Docket recorded itself. No data, no
score.

## Protocol support, stated exactly

Implemented and verified against the bundled server: lifecycle
(`initialize`, `notifications/initialized`, `ping`), `tools/list`,
`tools/call`, `resources/list`, `resources/templates/list`,
`resources/read`, `prompts/list`, `prompts/get`; stdio transport;
Streamable HTTP transport with JSON and SSE responses and session ID
handling. Client offers protocol revision 2025-06-18 and accepts the
server's negotiated version.

Not implemented: the legacy HTTP+SSE transport, OAuth flows, sampling,
elicitation, roots, logging messages from servers, pagination cursors
(first page only), and server-initiated requests (answered with a
JSON-RPC method-not-supported error). See [SECURITY.md](SECURITY.md)
for the security model and [PUBLISHING.md](PUBLISHING.md) for release
prep.

## Security highlights

- stdio commands run only from configurations you saved and explicitly
  connect to. MCP Docket never downloads or auto-runs server commands.
- HTTP targets are checked by an SSRF guard: loopback, private, and
  link-local addresses are blocked unless you explicitly enable local
  network servers on that configuration.
- Credentials are stored as references (`env:NAME`, or `secret:NAME`
  resolved from the gitignored `mcpdocket-local-secrets.json`), never as
  values in the database, history, or exports. Resolved values and
  credential-shaped strings are redacted before anything is stored.
- Tool arguments are validated client-side before sending; flagged
  tools need a per-call confirmation; no tool is ever executed
  automatically.
- All server-provided content is treated as untrusted and escaped in
  the UI.

## Tests

```sh
.venv/bin/python -m pytest tests/ -q
```

33 tests cover the real client against the real bundled server
(handshake, discovery, calls, protocol errors, tool errors, timeouts),
the schema validator, suite evaluation and regression comparison, the
health score math, redaction, the SSRF guard, the Doctor on good and
broken configurations, the confirmation gate, history recording, and
the demo labeling.

## License

MIT. See [LICENSE](LICENSE).

# MCP Studio: Research Notes

> **Rename note (2026-12-08):** This project was renamed from "MCP
> Studio" to **MCP Docket** (folder and package `mcpdocket`). The
> research below was written under the original working name and is kept
> as history; see NAME-CHECK-2026-12-08.md for the screening and the
> decision.

Date: 2026-12-08. Research was kept brief by design; the priority was a
working, verified initial release.

## Protocol basis

The client and the bundled server are implemented from the Model Context
Protocol specification published at modelcontextprotocol.io:

- JSON-RPC 2.0 message format for all requests, responses, and
  notifications.
- Lifecycle: the client sends `initialize` with its protocol version,
  capabilities, and client info; the server replies with the protocol
  version it selects; the client then sends `notifications/initialized`
  before normal operation. MCP Studio offers protocol revision
  **2025-06-18** and accepts and records whatever version the server
  negotiates (2025-03-26, 2025-06-18, and 2025-11-25 servers all complete
  this same handshake shape).
- Methods used: `ping`, `tools/list`, `tools/call`, `resources/list`,
  `resources/templates/list`, `resources/read`, `prompts/list`,
  `prompts/get`.
- Transports: **stdio** (newline-delimited JSON over the server process's
  stdin/stdout) and **Streamable HTTP** (POST JSON-RPC to one endpoint,
  `Mcp-Session-Id` header for session continuity, responses as plain JSON
  or `text/event-stream`). The legacy HTTP+SSE transport is not
  implemented (see README limitations).

## Competitor scan

- **Official MCP Inspector** (the MCP project, MIT): the reference
  debugging tool. Connects over stdio and HTTP, lists and calls tools,
  resources, and prompts from a web UI, CLI, or TUI. It is deliberately a
  manual, single-session tool: no persistent history, no test suites, no
  health scoring, no diagnostics beyond raw messages.
- **MCPJam** (Apache 2.0): a broader development platform with a hosted
  app, an OAuth debugger (its standout), client emulation, LLM-in-the-loop
  playground, and evals. Much of its value depends on hosted services and
  real models.
- **MCP Workbench** (Conductor/Orkes, MIT): browser visual debugger for
  Streamable HTTP servers, with JSON-RPC traffic inspection and
  schema-generated forms. No stdio, no test suites, no persistence.
- **mcp-testbench** (PyPI): CLI/pytest conformance and contract testing
  with schema snapshots and replay. Powerful for CI, no interactive UI.
- **mcp-probe** (npm): CLI diagnostics and health scorecard for MCP
  servers. No UI, no playground, no persistent history.
- **MCP Lens / mcp-scope / mcpscope**: traffic capture and proxy tools;
  passive observation rather than an interactive dev environment.

## Where MCP Studio differentiates (only what is actually built)

1. **Everything in one local app**: connection management, discovery,
   playground, diagnostics, test suites with regression comparison,
   health scoring, capability comparison, code generation, and persistent
   history, with no account, no hosted component, and no LLM required.
2. **Connection Doctor**: evidence-based diagnostics that classify
   failures (config, PATH, transport, auth status, timeout, handshake,
   schema sanity) and give a concrete next step for each.
3. **Regression test suites**: saved cases rerun after server changes,
   with a run-vs-run comparison (regressed / fixed / latency deltas),
   which the interactive inspectors do not offer.
4. **Security posture by default**: an SSRF guard on HTTP targets,
   credential references instead of stored secrets, redaction before
   anything is persisted, and a confirmation gate for heuristically
   sensitive tools. Nothing connects or executes automatically.
5. **A real bundled server**: the demo is a genuine MCP server the app
   connects to over stdio, plus a clearly labeled simulated demo for
   visitors who cannot run local processes.

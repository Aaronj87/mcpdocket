# MCP Docket

A local development console for Model Context Protocol (MCP) servers: connect, discover tools, resources, and prompts, call them from schema-generated forms, save regression suites, and keep a full history, with no account and no cloud component.

![Python](https://img.shields.io/badge/python-3.12-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Language](https://img.shields.io/badge/language-Python-yellow)
[![CI](https://github.com/Aaronj87/mcpdocket/actions/workflows/ci.yml/badge.svg)](https://github.com/Aaronj87/mcpdocket/actions/workflows/ci.yml)

![MCP Docket playground calling the add tool on the bundled example server](docs/screenshots/02-playground.png)

## Overview

MCP servers are usually debugged with raw JSON-RPC in a terminal or ad hoc client scripts. MCP Docket gives a server under development the same treatment a REST API gets from its tooling: a registry of server configurations, one-click connect and capability discovery, a playground that builds a form from each tool's input schema and shows the exact request and response JSON, a doctor that diagnoses connection problems, and test suites that re-run tool calls with assertions so a server change that breaks a tool shows up as a failing case instead of a surprise.

It speaks to real servers over stdio and Streamable HTTP. A working example MCP server is bundled, so the full loop (connect, discover, call, test) runs out of the box with nothing to install and nothing to pay for.

## Key features

- **Server registry** for stdio and Streamable HTTP servers, with per-server timeout and an explicit opt-in for local-network HTTP targets.
- **Connect and discovery**: initialize handshake, protocol negotiation, and listing of tools, resources, resource templates, and prompts.
- **Tool playground**: schema-generated argument forms, raw JSON mode, latency display, and the literal JSON-RPC request and response for every call.
- **Doctor**: a diagnostic pass that reports whether a server connects, what discovery found, and where it fails.
- **Health scoring** per server from its connection and call history.
- **Test suites**: saved cases with assertions on status, contained text, JSONPath equality, and maximum latency. Runs are recorded and can be compared over time to spot regressions.
- **History**: every call, read, prompt fetch, doctor run, and suite run is logged with secrets redacted, and can be exported.
- **Code generation**: copy-ready client configuration JSON and JavaScript and Python starter snippets for a configured server.
- **Security built for the job**: credential references instead of stored secrets, redaction in logs and exports, an SSRF guard on HTTP targets, and advisory flags on tools that look sensitive. See Security.
- **Simulated demo view**: a clearly labeled fake server walkthrough for visitors who do not have an MCP server handy. It is presentation only and never mixed with real results.

## Installation and Quick Start

Requirements: Python 3.12 (CI uses 3.12) and Git. Runtime dependency: Flask. No API key or external account is needed.

### Linux and macOS

```bash
git clone https://github.com/Aaronj87/mcpdocket.git
cd mcpdocket
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Or the launcher, which creates the virtualenv on first run:

```bash
bash run.sh
```

### Windows PowerShell

```powershell
git clone https://github.com/Aaronj87/mcpdocket.git
cd mcpdocket
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Or simply:

```powershell
.\run.ps1
```

Then open **http://127.0.0.1:5000**. On first run the app creates a "Bundled Example Server" configuration and a starter test suite for it.

### Environment variables

| Variable | Required | Purpose |
| --- | --- | --- |
| `PORT` | No | Port to bind (default 5000). |

State is kept in a SQLite file, `mcpdocket.db`, in the project directory. Delete it to start fresh.

Server credentials are never stored as values. A configuration can reference `env:VAR_NAME` to read a token from the environment at connect time, or `secret:NAME` to read it from the gitignored `mcpdocket-local-secrets.json` file.

## Using MCP Docket

**Try the bundled server.** Open the Playground, pick "Bundled Example Server", click Connect, and call the `add` or `echo` tool. The request and response panes show the exact JSON-RPC that crossed the wire.

**Add your own server.** In Servers, create a configuration: for stdio, the command and arguments you would run in a terminal; for Streamable HTTP, the server URL. Connect, review the discovered tools, resources, and prompts, then call tools from the Playground.

**Build a regression suite.** In Test Suites, add cases against a server: pick a tool, set arguments, and assert on status, response text, a JSONPath value, or latency. Run the suite after each server change; Compare shows how runs differ over time.

**Diagnose a broken server.** Run the Doctor from the server detail view. It separates "cannot start or connect" from "connected but discovery failed" and records its findings in History.

## Screenshots

Server registry and configuration:

![Server registry](docs/screenshots/01-servers.png)

Test suites with the bundled starter suite:

![Test suites](docs/screenshots/03-test-suites.png)

The simulated visitor demo, clearly labeled as simulated:

![Simulated demo view](docs/screenshots/04-demo.png)

## Technology stack

- Python 3.12, Flask 3
- Hand-rolled MCP client (JSON-RPC over stdio subprocess and Streamable HTTP), no MCP SDK dependency
- SQLite for configurations, discovery snapshots, suites, and history
- Vanilla HTML, CSS, and JavaScript frontend
- pytest for tests, GitHub Actions for CI

## Architecture

- `app.py` is the Flask application and REST API.
- `mcpdocket/client.py` is the MCP client: stdio and HTTP transports, the initialize handshake, and tool, resource, and prompt calls.
- `mcpdocket/doctor.py` runs connection diagnostics. `mcpdocket/health.py` computes per-server health scores.
- `mcpdocket/suites.py` executes saved test cases and evaluates assertions.
- `mcpdocket/security.py` holds credential reference resolution, redaction, the SSRF guard, and tool sensitivity flagging.
- `mcpdocket/schema.py` validates tool arguments against JSON Schema before a call is sent.
- `mcpdocket/codegen.py` generates client configuration and starter code.
- `mcpdocket/store.py` is the SQLite persistence layer. `bundled_server/example_server.py` is a small, complete MCP server used for the out-of-box demo and the test suite.

## API summary

| Endpoint | Purpose |
| --- | --- |
| `GET/POST /api/servers`, `GET/PUT/DELETE /api/servers/<id>` | Manage server configurations |
| `POST /api/servers/<id>/connect` / `disconnect` | Connect and run discovery |
| `POST /api/call` | Call a tool on a connected server |
| `POST /api/read_resource`, `POST /api/get_prompt` | Read a resource / fetch a prompt |
| `POST /api/servers/<id>/doctor` | Run diagnostics |
| `GET /api/servers/<id>/health` | Health score for a server |
| `GET /api/servers/<id>/codegen` | Client config and starter snippets |
| `GET/POST /api/suites`, `POST /api/suites/<id>/cases` | Manage suites and cases |
| `POST /api/suites/<id>/run`, `GET /api/suites/<id>/runs` | Run a suite and view past runs |
| `GET /api/compare_runs`, `GET /api/compare` | Compare runs and servers |
| `GET /api/history`, `GET /api/history/export` | Call history and export |
| `GET /api/demo` | The simulated visitor demo payload |

## Running the tests

```bash
python -m pytest -q
```

The suite (33 tests) covers the MCP client against the bundled server, schema validation, security helpers, suites, and the HTTP API.

## Security and privacy

MCP Docket is a local developer tool. It binds to 127.0.0.1, has no account system, and sends no telemetry. The full model is in [SECURITY.md](SECURITY.md). The short version:

- **Explicit execution only.** A stdio process is spawned only when you click Connect on a configuration you created. A tool runs only when you submit it or run a suite you created. Treat server commands with the same care you would in a terminal, because that is what they are.
- **Credentials stay references.** Configurations store `env:` or `secret:` references, never values. Resolved values are kept out of the database, history, and exports, and known secrets are redacted from logged payloads.
- **SSRF guard.** HTTP configurations that resolve to loopback, private, link-local, or reserved addresses are refused unless that configuration explicitly allows local network servers.
- **No downloads.** MCP Docket never fetches server code. If a configuration says `npx some-server`, that is your configuration's command, shown to you before you connect.

## Current limitations

- Single-user local tool; no authentication. Do not expose it beyond your machine without your own access control.
- The SSRF guard resolves the hostname at check time and cannot defend against DNS rebinding between check and connect.
- Health scores are simple heuristics over recent history, useful for spotting change, not a monitoring system.
- The bundled example server is a teaching tool with a small tool set, not a reference MCP implementation.

## License

MIT. See [LICENSE](LICENSE).

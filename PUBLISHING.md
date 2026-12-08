# Publishing Checklist: MCP Docket

Status: NOT published. Awaiting Aaron's approval. Do not publish
publicly before that approval.

## Before publishing

- [x] **Rename the project.** Done 2026-12-08: "MCP Studio" renamed to
      **MCP Docket** after name screening found other MCP products using
      the old name. Folder, package name, README title, UI branding, DB
      filename, and secrets filename all renamed.
- [ ] Suggested repository name at publication: `mcpdocket`.
- [ ] Add real screenshots to README.md (Servers view connected to the
      bundled server, Playground with a result, Doctor report, suite
      regression view).
- [ ] Record a short demo GIF: connect to the bundled server, run the
      `add` tool, run the starter suite, run the Doctor on a broken
      config.
- [ ] Confirm the test suite passes from a clean checkout:
      `bash run.sh` once, then `.venv/bin/python -m pytest tests/ -q`
      (33 tests at initial release).
- [ ] Decide on the hosted demo: the simulated Demo view works in the
      local app; a public hosted demo would need the app deployed
      somewhere free with stdio connections disabled or sandboxed,
      because hosted visitors must not spawn arbitrary local processes.
      Do not deploy the app publicly with stdio enabled.

## Repository settings (suggested)

- **Description:** "A local visual dev console for MCP servers: connect,
  discover, test tools from generated forms, run regression suites,
  diagnose connection problems, and keep a full execution history."
- **Topics:** model-context-protocol, mcp, mcp-client, developer-tools,
  debugging, testing, json-rpc, observability, python, flask
- **License:** MIT (included).
- **Default branch:** main.

## Post-publish

- [ ] Watch for issues about protocol compatibility; test against one
      or two popular real servers and note results in RESEARCH.md
      (claims only for what was actually verified).
- [ ] Consider legacy HTTP+SSE transport and pagination support as the
      first roadmap items (both are documented limitations in README).

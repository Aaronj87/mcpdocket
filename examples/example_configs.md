# Example Server Configurations

These are examples to copy into MCP Docket's Servers view. Creating a
configuration never starts anything; a server runs only when you click
Connect.

## Bundled example server (stdio)

Created automatically on first run as "Bundled Example Server":

- Transport: stdio
- Command: your Python 3 interpreter
- Args: `/path/to/mcpdocket/bundled_server/example_server.py`
- Timeout: 30

## A local Streamable HTTP server

- Transport: Streamable HTTP
- URL: `http://localhost:8000/mcp`
- Allow local network servers: **on** (required for localhost URLs;
  only do this for servers you run yourself)
- Auth token reference: `env:MY_MCP_TOKEN` (the token is read from the
  environment variable at connect time and never stored)

## A remote Streamable HTTP server

- Transport: Streamable HTTP
- URL: `https://mcp.example.com/mcp`
- Allow local network servers: off (the SSRF guard also blocks the URL
  if it ever resolves to a private address)
- Auth token reference: `secret:prod-token`, with the value kept in
  `mcpdocket-local-secrets.json` (gitignored):

```json
{ "prod-token": "paste-the-real-token-here" }
```

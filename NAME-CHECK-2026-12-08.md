# Name Check: "MCP Studio"

Date: 2026-12-08
Screening only. The project was built under the working name "MCP Studio"
as instructed. Nothing was renamed and nothing was published.

## Method and limits

Candidates were checked with web searches for the exact name plus MCP,
Model Context Protocol, software, GitHub, npm, and PyPI terms. Checks
covered live products and companies, established GitHub projects in the
same space, package registries, and obvious trademark-style conflicts
visible through web search. This is a web screen, not certified legal
clearance.

## Verdict for "MCP Studio": AVOID

The exact name is already used by multiple live products in the MCP
space itself:

- **MCP Studio by Nexla** (express.dev, documented at docs.nexla.com): a
  commercial product that builds task-specific MCP servers from a prompt.
  Same name, same protocol, actively marketed.
- **MCP Studio by DigitalAPI** (digitalapi.ai): a commercial product that
  converts APIs into MCP servers, with hosting and governance.
- **MCP Studio (OpenAPI to MCP converter)** listed on EveryDev.ai: a free
  browser tool generating MCP servers and client configs from OpenAPI
  specs.
- **@vicnail/mcp-studio** on npm: a CLI tool to scaffold and test MCP
  servers, distributed through MCP server directories.

Publishing an open-source MCP dev tool under this exact name would be
confusing at best and a trademark problem at worst. A rename before
publication is strongly recommended.

## Alternatives screened in the same pass

| Name | Verdict | Note |
|---|---|---|
| MCP Workbench | AVOID | Open-source visual MCP debugger from Conductor/Orkes (mcp-workbench.ai), nearly the same feature set. |
| MCP Probe | AVOID | mcp-probe on npm (diagnostics/health CLI) and mcpgauge-style graders occupy the diagnostics name space. |
| MCP Lens | AVOID | Multiple live projects: a VS Code extension, a stdio traffic sniffer on LobeHub, and a Devpost project. |
| MCP Scope / mcpscope | AVOID | mcp-scope (Go capture tool) and mcpscope (npm workbench) both exist. |
| MCP Deck | AVOID | mcpdeck is a published MCP router/server. |
| MCP Gauge | AVOID | mcpgauge on PyPI grades MCP tool definitions; Gauge (withgauge.com) tests MCP and CLI tools commercially. |
| MCP Testbench | AVOID | mcp-testbench on PyPI is an MCP conformance/contract testing toolkit; MCP App Testbench also exists. |
| MCP Console | AVOID | posit-dev/mcp-console is an established GitHub project. |
| **MCP Docket** | **CAUTION** | No product, GitHub project, package, or live site using this exact name appeared in this screen. "Docket" fits a tool that records and reviews server activity. Needs a deeper trademark and domain check before adoption, and it is less instantly descriptive than the taken names. |

## Recommendation

Rename before publication. **MCP Docket** is the only candidate from this
screen with no collisions found, subject to a fuller check. If a more
descriptive name matters more than uniqueness, expect to coin a compound
name (for example a non-MCP-prefix brand) and screen it the same way.

## Round 2 (2026-12-08): deep check on MCP Docket plus a fresh batch

Aaron authorized picking the best sounding name that matches the project
closest and is safe to use; CAUTION is not good enough if a fully CLEAR
name can be found. Method: same web screen as round 1 (exact name plus
MCP, Model Context Protocol, software, GitHub, npm, and PyPI terms).

### MCP Docket deep check: CAUTION (downgraded from round 1)

No product, package, or site uses the exact name "MCP Docket" as an MCP
development tool. However, the deeper check shows "Docket" is a crowded
brand inside the MCP space itself, so the name cannot honestly be called
fully CLEAR:

- **Docket (docket.rocks)** is a commercial project-management SaaS with
  its own official MCP server (38 tools, listed in the Claude and
  ChatGPT directories).
- **Docket by pasichDev** (@pasichdev/docket on npm) is a popular
  local-first MCP todo server with a web dashboard; a second, unrelated
  "Docket MCP" (meeting transcripts to Notion) also ships an MCP server.
- **GitDocket** (@gitdocket/mcp on npm) and a "Docket" iOS app for AI
  documents add further same-root noise in the agent tooling space.

### Fresh batch screened in round 2

| Name | Verdict | Note |
|---|---|---|
| MCP Ledger | AVOID | Multiple live Ledger MCP servers (ledger-mcp on GitHub and Glama, @eternal-roman/ledger-mcp on npm). |
| MCP Register | CAUTION | No exact-name product found, but it sits directly on the official "MCP Registry" concept; generic and confusable. |
| MCP Anvil | AVOID | mcp-anvil on PyPI is a local MCP toolbox with a browser dashboard and 64 built-in tools; near-identical positioning. |
| MCP Foundry | AVOID | Commercial platform named MCP Foundry (build, test, and publish MCP servers) plus Bud Ecosystem's enterprise MCP Foundry. |
| MCP Tally | AVOID | mcp-tally-api (npm) and tally-mcp (PyPI) already use the Tally root in the MCP space. |
| MCP Slate | CAUTION | "Slate MCP" products exist (Slate Builder, Slate HQ connector); reversed word order is still confusable. |
| MCP Harness | AVOID | mcp-test-harness on PyPI is an established MCP server testing framework (~195k downloads). |
| MCP Verdict | AVOID | mcp-verdict on PyPI is an MCP server testing CLI; the exact niche. |
| MCP Steward | AVOID | mcpsteward on npm grades and inspects MCP servers; the exact niche. |
| MCP Kiln | CAUTION | No exact-name use, but Kiln is a prominent MCP server brand (3D printing, kiln3d.com). |
| MCP Corral | CAUTION | Corral MCP servers exist (corralctl, withcorral analytics); root is occupied in the MCP space. |
| MCP Almanac | CAUTION | Almanac (almanac.io) runs an official MCP server and almanac-mcp is on PyPI; root is occupied. |
| MCP Atelier | AVOID | Multiple Atelier MCP servers (frontend design, game art, pixel art). |
| MCP Fieldkit | CAUTION | Fieldkit is a tool suite served over MCP (Gorilla.Fieldkit); root is occupied. |
| ToolDocket | AVOID | ToolDocket (tooldocket.com) is a live tools product, and the Docket root is crowded (see above). |
| MCP Daybook | CAUTION | daybook-mcp is an existing MCP server; exact "MCP Daybook" not found. |
| MCP Casebook | CAUTION | Casebook MCP (AgentPostmortem) is an existing MCP server; exact "MCP Casebook" not found. |
| MCP Gauntlet | AVOID | mcp-gauntlet on PyPI is an evaluation harness for MCP servers; the exact niche. |
| MCP Triage | AVOID | mcp-triage exists on npm and PyPI, including an MCP configuration triage tool. |
| MCPwright | AVOID | mcpwright is on PyPI (Playwright MCP wrapper). |
| MCP Foreman | CAUTION | Foreman MCP servers exist (field service, Foreman infra); root is occupied. |
| MCP Testbed | AVOID | mcp-testbed projects exist (workspace grading server, malicious-behavior test server). |
| Protokit | CAUTION | ProtoKit (Powerduck) is a protocol debugger library with an MCP adapter; near-name Prototype Kit MCP server also exists. |

### Round 2 tally

24 names screened in round 2 (MCP Docket deep check plus 23 fresh
candidates): **0 fully CLEAR, 11 CAUTION, 13 AVOID.** The MCP tooling
namespace is exceptionally crowded; every descriptive compound and every
obvious root word in it is already occupied by at least an MCP server.

### Decision (2026-12-08)

No fully CLEAR name was found despite the deep check and the fresh
batch, so the project falls back to **MCP Docket**, the round 1 survivor
and the closest match to what the project does (a docket: the record of
cases, calls, and findings a developer reviews). This is stated plainly:
MCP Docket is CAUTION, not CLEAR. The residual risk is confusion with
the unrelated "Docket" MCP servers and the Docket SaaS, all of which are
MCP *servers* in other domains, while this project is a development and
testing environment *for* MCP servers; no exact-name competitor exists.
The project was renamed to MCP Docket on 2026-12-08 (folder and package
`mcpdocket`).

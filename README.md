# sailpoint-proof-of-concept

A proof-of-concept exploring AI-first developer experience for SailPoint
Identity Security Cloud (ISC).

Three artifacts, built in order:

1. **Eval harness** — measures how accurately AI coding tools (Claude,
   Cursor, Copilot) complete common ISC API tasks from a given docs source.
2. **Auth golden path** — a quickstart designed for two readers at once:
   a README that teaches the developer why, and a CLAUDE.md that gives an
   AI assistant everything it needs to get it right on the first try.
3. **MCP server** — serves ISC API context to AI tools, built on the
   official public OpenAPI specifications. See [`mcp-server/`](mcp-server/).

**Status:** eval harness built and run (`no-context` and `public-docs`
baselines committed under `eval/results/`); MCP server built
([`mcp-server/`](mcp-server/), read-only, derived from the pinned spec). Next:
the `mcp` eval condition — the before/after that measures the fix.

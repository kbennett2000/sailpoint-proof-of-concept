# ADR-0001: Repository purpose and structure

## Status
Accepted

## Context
A public proof-of-concept for AI-first developer experience against SailPoint Identity
Security Cloud (ISC). It exists to show — with runnable, measurable artifacts — how well AI
coding tools perform against a real enterprise API when given good context. A working
demonstration, not a toy.

## Decision
Three artifacts, built in order:
1. **Eval harness** (`eval/`) — ~10 common ISC API tasks with ground truth from the official
   specs; measures AI task accuracy from a given docs source. Docs/specs only, no live tenant.
2. **Auth golden path** (`golden-paths/`) — a quickstart for "authenticate and list identities,"
   written for two readers: `README.md` (human: why) and `CLAUDE.md` (AI: how). Needs a live
   tenant to validate.
3. **MCP server** (`mcp-server/`) — serves ISC API context to AI tools, over the official
   public OpenAPI specs.

Structure:
- **Monorepo now, extract later.** All three live here for now; the golden path may later be
  extracted to a standalone clone-and-run repo, so it is built self-contained.
- **Private material stays out.** `docs/private/` holds business/strategy material, is
  gitignored, and is never committed, quoted, or referenced in any tracked file, ADR, commit,
  or comment.
- **ADR-first, sequential numbering.** Load-bearing decisions get a numbered ADR in
  `docs/adr/` before or with implementation.
- **Stack deferred.** No language/framework chosen yet; the first cycle that needs one records
  it in an ADR.

## Consequences
- Contributors and AI tools can grasp scope and order from this ADR + `CLAUDE.md` without a
  live tenant.
- The privacy rule requires a pre-push check: `git ls-files | grep -i private` returns nothing.
- Deferring the stack keeps early cycles on task definitions and ground truth, not tooling.

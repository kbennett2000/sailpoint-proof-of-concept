# sailpoint-proof-of-concept

A proof-of-concept demonstrating AI-first developer experience for SailPoint
Identity Security Cloud (ISC). Built as a working demonstration, not a toy:
every artifact here is meant to be run, measured, and handed to a skeptical
engineer.

## Artifacts (build order)

1. **Eval harness** (`eval/`) — defines ~10 common ISC API tasks with
   ground-truth answers derived from the official API specs, then measures
   how accurately AI coding tools complete those tasks when given a docs
   source. Runs against docs + specs only; no live tenant required.
2. **Auth golden path** (`golden-paths/`) — a quickstart for "authenticate
   and list the identities in your org," written for two readers: README.md
   teaches the human WHY, CLAUDE.md teaches the AI HOW. Requires a live ISC
   tenant to validate (none available yet).
3. **MCP server** (`mcp-server/`) — serves ISC API context to AI tools,
   built over the official public OpenAPI specs.

The golden path may be extracted to its own standalone repo later for a
clean clone-and-run experience. Build it self-contained.

## Working agreements

- **ADR-first.** Every load-bearing decision gets a numbered ADR in
  `docs/adr/` before or with the implementation. Sequential numbering.
- **Vertical slices.** Each cycle ships the smallest reviewable,
  load-bearing unit — working end-to-end, however narrow.
- **Plan, then execute.** Present a plan at the start of each cycle before
  writing code.
- **Test-heavy.** Every functional unit ships with tests.
- **Stack decisions are ADRs.** No language/framework is chosen yet; the
  first cycle that needs one records it.

## Privacy rule (hard requirement)

`docs/private/` holds business material and is gitignored. Never commit it,
never quote or reference its contents in any committed file, ADR, commit
message, or code comment. Before every push, verify with
`git ls-files | grep -i private` (must return nothing).

## Secrets discipline

- Credentials live in `.env` only; commit `.env.example` with placeholder
  keys.
- OAuth token requests send `client_id`/`client_secret` in the POST body —
  never in a URL query string.
- Never log or echo secrets.

## SailPoint ISC facts (for later cycles)

- Base URL pattern: `https://{tenant}.api.identitynow.com`
- Auth: OAuth2 client-credentials using a Personal Access Token's
  Client ID + Secret; PATs are capped at 10 per user.
- Rate limit: 100 requests per access token per 10 seconds (V3 APIs);
  429 responses include a `Retry-After` header.
- Official OpenAPI specs are published under `github.com/sailpoint-oss`
  (locate the exact spec repo during eval groundwork; do not hand-write
  endpoint definitions).
- No public sandbox tenant is confirmed to exist. Nothing before
  golden-path validation requires a live tenant.

## Status

- Cycle 1 (scaffold + public repo): complete.
- Cycle 2 (eval task definitions + ground truth): complete. 11 tasks in
  `eval/tasks/` with spec-traceable ground truth pinned to `sailpoint-oss/api-specs`;
  Python validator (`eval/validate.py`); methodology in ADR-0002, stack in ADR-0003.
- Cycle 3 (eval harness + baseline): complete. `eval/harness/` runs a model
  (Anthropic API, `EVAL_MODEL`, temp 0, N=3) against the tasks, parses a structured
  `answer-summary` block, and scores it deterministically against ground truth
  (no LLM judge); `format_failure` is a distinct outcome. One command
  (`python -m eval.harness run --condition no-context`); pluggable conditions
  (`no-context` shipped = the floor, not the headline; `public-docs`/`mcp` planned);
  tests in `eval/tests/` (`python -m pytest eval/tests`); design in ADR-0004. The
  live `no-context` baseline is BLOCKED pending `ANTHROPIC_API_KEY` — everything
  else is done and proven on the mock runner.
- Next: `public-docs` condition + MCP server groundwork (the headline comparison).

Update this section at the end of every cycle.

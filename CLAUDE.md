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
- Cycle 3 (eval harness + baseline): complete. `eval/harness/` runs a model against
  the tasks, parses a structured `answer-summary` block, and scores it deterministically
  against ground truth (no LLM judge); `format_failure` is a distinct outcome. Pluggable
  conditions; tests in `eval/tests/`; design in ADR-0004.
- Cycle 4 (live baseline + public-docs condition): complete. Model driven via the Claude
  subscription through the Claude Code CLI (`--provider cli`, no API key/SDK; ADR-0006,
  temperature caveat noted). Live `no-context` and `public-docs` baselines run and committed
  under `eval/results/` with a side-by-side `compare` report. `public-docs` injects a cached
  snapshot of SailPoint's own docs; page list + hashes committed in
  `eval/conditions/public-docs-manifest.yaml`, page text gitignored under `eval/docs-cache/`
  (ADR-0005). Spec-stuffing infeasibility measured (`spec-size`: idn/ spec ~5M tokens).
  New commands: `ping`, `fetch-docs`, `compare`, `invented`, `spec-size`.
- Cycle 5 (MCP server — the fix): complete. `mcp-server/` — a read-only, zero-live-call MCP server
  (Python + official MCP SDK / FastMCP) that serves ISC operations, scopes, canonical version, and the
  auth flow, derived from the pinned spec (never from `eval/tasks/`) plus a small labeled curated layer
  (the spec-absent `/oauth/token` grant, etc.). Four tools: `search_operations`, `get_operation`,
  `get_scopes`, `get_auth_guide`. Spec **vendored** under `mcp-server/vendored-spec/` (SailPoint's
  MIT-licensed spec, byte-for-byte at the pinned SHA, LICENSE + PROVENANCE committed; evidence `spec_ref`s
  stay remote-by-SHA). Pure core has no MCP dependency, so tests + CLI run without the SDK. Tests: 64
  pass incl. a ground-truth consistency check for all 11 tasks (which surfaced 3 spec-vs-ground-truth
  findings — a transform path error + params the eval marks required that the spec marks optional) and an
  independence guard. Design in ADR-0007.
- Cycle 6 (tri-condition run — the headline): complete. The `mcp` eval condition plus the full
  `no-context` vs `public-docs` vs `mcp` run — one model (`claude-sonnet-4-6`), one transport, one
  config, N=5, 11 tasks = 165 runs. **All conditions run through the Claude Code CLI on the
  subscription** — the cycle-5 `ANTHROPIC_API_KEY` requirement is retired (a temp-0 API run stays an
  optional "round two"); ADR-0008. Tool policy is locked **per condition** and **proven per run from the
  stream-json transcript** (no tools in no-context/public-docs; only `mcp__sailpoint__*` in mcp): a
  violating run is discarded, logged, and re-run — 165/165 asserted, 0 violations. Runner is resumable
  per `(task, condition, run_index)`. **Headline: no-context 72%, public-docs 67%, mcp 91%** (scopes
  26%→10%→88%; docs made scopes and version *worse* than cold). Answer-key transform-path correction
  applied and cycle-4 archives re-scored from spec (delta zero, disclosed — not silently rewritten).
  Report `eval/results/comparison-tri-2026-07-23.md`; project `.mcp.json` registers the server as
  `sailpoint`. **Superseded by cycle 7 (contaminated-floor) — see below; archived, not deleted.**
- Cycle 7 (sterile re-run — the headline, cleaned): complete. Cycle-6 launched every `claude -p` from
  the repo root, so Claude Code auto-loaded this `CLAUDE.md` into all three conditions (incl.
  `no-context`) — the floor was model-plus-notes, not cold. Found via the demo-kit dry runs. Cycle 7
  re-runs the full grid **sterile**: each call from a fresh empty temp cwd (no ambient `CLAUDE.md`),
  deny-all built-ins (init reports `tools: []`), mcp server via an absolute-path config; hard-gated on
  committed canaries (sterile=ignorant, repo-root control=recites) + MCP server health; same pinned
  model (`claude-sonnet-4-6`), transport, scorer, N=5, 165 runs, 165/165 asserted, **0 violations**;
  ADR-0009. **Headline (true-cold): no-context 73%, public-docs 68%, mcp 93%** — barely moved from
  72/67/91, so the crib sheet was worth ~+1 pt to each condition and the original before/after holds.
  **"docs worse than nothing" survived and got starker** (scopes 22%→2% cold→docs; docs also worse on
  version). **The cycle-6 "the model often doesn't ask" finding was a contamination artifact** — sterile
  mcp consults the server on **100% of runs (0% skip)**, incl. auth-token (was 80% skip) and
  find-identity (was 40%). Also added a **model-pin guard** (a cli run refuses to start unpinned) after
  a first attempt accidentally ran on the session-default `claude-opus-4-8`. Report
  `eval/results/comparison-sterile-2026-07-23.md` (with a cycle-6 delta table).
- Cycle 8 (repo docs — final): complete. Docs-only cycle; no code, eval, or runs changed. The repo is
  now the audited artifact, so its own docs practice the assessment's standards (lab-notebook tone,
  every claim linked to an artifact). Full README rewrite (finding-first: sterile 73/68/93 table above
  the fold, the four mechanisms each evidence-linked, method-and-integrity section listing the three
  self-caught flaws); new `AUDIT.md` (copy-pasteable reproduction path — test suites, `rebuild-report`
  from committed transcripts, canary inspection, `fetch-spec` byte-for-byte spec-pin check, optional
  live re-run); `eval/results/README.md` and `docs/adr/README.md` signposts (canonical-vs-superseded
  unmistakable; ADR index reads as the decision story); `LICENSE` added (MIT, Twelve Rocks LLC; vendored
  spec stays under SailPoint's own MIT/PROVENANCE). AUDIT.md commands all verified to reproduce
  (eval/tests 82, mcp-server 64, validate exit 0, `fetch-spec` clean vendored diff; `rebuild-report`
  reproduces every score exactly, dropping only run-provenance metadata). No new claims introduced.

**Assessment complete (v1).** No further build cycles are planned; packaging/distribution is external
to this repo. The auth golden path remains blocked on a live ISC tenant and is not scheduled. Update
this section if work resumes.

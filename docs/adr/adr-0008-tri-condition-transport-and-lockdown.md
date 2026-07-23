# ADR-0008: Tri-condition transport, per-condition tool lockdown, and transcript auditing

## Status
Accepted

## Context
This is the headline cycle: measure `no-context` vs `public-docs` vs `mcp` on one model, one
transport, one config, and produce the before/after that the whole project is built toward.
[ADR-0004](adr-0004-eval-harness-and-scoring.md) originally specified the Anthropic API at
temperature 0; [ADR-0006](adr-0006-model-transport-claude-cli.md) added the Claude Code CLI
(subscription) transport for cycle 4 when no API key was available. Cycle 5's HANDOFF flagged that
cycle 6 would need an API key. **That plan changed** — this ADR records the change and why.

## Decision

### All result-grade runs use the Claude Code CLI on the subscription (supersedes the API plan)
Every condition runs through `claude -p` on the operator's subscription — **no Anthropic API, no
key.** The rationale is that this measures **the tool developers actually use, in its actual
configuration**: a developer with the SailPoint MCP server installed experiences exactly the `mcp`
condition. The *only* variable between conditions is the context layer, and — crucially — that
variable is **enforced per run by CLI tool-permission lockdown and proven per run from the
transcript** (below). This retires the cycle-5 API-key flag; a bare-model **Anthropic API run at
temperature 0 remains a documented optional "round two"** for anyone who wants the API comparison.

**Honest caveat (unchanged from ADR-0006):** the CLI cannot pin temperature, so runs use default
sampling. Mitigation: **N=5** (up from 3) and every raw transcript archived, so run-to-run spread is
visible rather than hidden.

### Per-condition tool lockdown — the load-bearing control
Tool policy is now **per condition** (`Condition.cli_policy()`), not a global constant. The exact,
verified `claude` (v2.1.204) invocations:

- **no-context / public-docs (no tools of any kind):**
  ```
  claude -p --output-format stream-json --verbose --model claude-sonnet-4-6 \
    --disallowedTools Bash,Edit,Write,Read,Grep,Glob,Task,WebSearch,WebFetch,NotebookEdit,\
    TodoWrite,ToolSearch \
    --strict-mcp-config
  ```
  `--strict-mcp-config` **with no `--mcp-config`** is load-bearing: because the repo ships a project
  `.mcp.json` (for the mcp condition), a plain `claude` run in the repo would **ambient-auto-load**
  the SailPoint server and expose its tools even here — which a pilot caught (the model called
  `mcp__sailpoint__search_operations` under public-docs). `--strict-mcp-config` makes the CLI ignore
  all ambient MCP config, so no server loads and the condition is genuinely tool-free. `ToolSearch`
  is denied too — it is how Claude Code *discovers* deferred MCP tools. The **transcript assertion**
  (zero tools) is the final backstop; a violating run is discarded and re-run. Only names this CLI
  version recognises are passed — an unknown `--disallowedTools` name is a fatal error.

- **mcp (only the SailPoint server's tools):**
  ```
  claude -p --output-format stream-json --verbose --model claude-sonnet-4-6 \
    --disallowedTools <all built-ins EXCEPT ToolSearch> \
    --allowedTools mcp__sailpoint__*,ToolSearch \
    --mcp-config .mcp.json --strict-mcp-config --permission-mode bypassPermissions
  ```
  `ToolSearch` is *allowed* here as the discovery plumbing that surfaces the four deferred
  `mcp__sailpoint__*` tools; `--strict-mcp-config` means no other MCP server can leak in;
  `--permission-mode bypassPermissions` clears the first-use trust prompt that would otherwise
  silently drop the server in headless mode (an unapproved `.mcp.json` server shows as "⏸ Pending
  approval" and is not connected).

The MCP server is registered in the committed repo-root **`.mcp.json`** as `sailpoint`, launched via
`uv run --with mcp --with PyYAML --directory mcp-server python -m isc_spec_context.server` (portable:
no committed venv; `uv` resolves `mcp`+`PyYAML` per spawn). Tool names are therefore
`mcp__sailpoint__<tool>`.

Everything else is identical across conditions: same pinned model (**`claude-sonnet-4-6`**, verified
to resolve; the answering model is captured from each transcript's `message.model` and recorded),
same answer-block contract, same deterministic scorer, N=5.

### Transcript assertion (audit-grade)
Runs use `--output-format stream-json --verbose`, which emits per-turn assistant events whose
`content[]` carries `tool_use` blocks (`--output-format json` returns only the final result and
would not reveal tool use). The harness parses the stream, collects every tool the model actually
invoked, and asserts discipline **per run**:

- no-context / public-docs → **zero** tool invocations;
- mcp → **only** `mcp__sailpoint__*` (plus the `ToolSearch` discovery meta-tool). Zero sailpoint
  calls is *allowed* (the model chose to answer from memory — a finding, not a violation) but is
  recorded.

A run that violates its policy is **discarded, logged, and re-run** (retry cap 3); the violation is
recorded in metadata regardless. Each run archives its `tool_uses`, a compact `transcript`, and the
`tool_discipline` verdict; each condition's metadata carries the exact `cli_policy` and a
`tool_discipline_summary`. This is what makes the subscription transport audit-grade: a skeptic can
verify from the committed transcripts that no-context truly saw no tools and mcp used only ours.

### The mcp condition uses no docs and no nudge
The `mcp` condition sends the **same prompt as no-context** — no injected docs, no "use the tools"
instruction. The four tools are advertised by the CLI exactly as they are for a developer who has the
server installed, and the model decides whether to consult them. The cycle-6 pilot confirmed the
model does so spontaneously (it called `search_operations` then `get_operation` unprompted), so no
nudge was added. If a model *under*-uses the tools, that is a first-class finding, not something to
engineer away.

### Resumability
165 sequential CLI calls take hours, so the runner is **idempotent per `(task, condition,
run_index)`**: a run whose archived JSON exists and passed its discipline assertion is reused on
restart; only missing or violating runs re-execute. `--overwrite` forces a fresh run.

## Consequences
- The headline before/after is produced on the real tool in its real configuration, with the context
  layer as the only enforced-and-audited variable.
- Every run is transcript-verified for tool discipline; violations are visible, not silent.
- The temperature caveat persists (subscription transport); N=5 + archived transcripts mitigate it,
  and the temp-0 API round-two remains open with no code change (`--provider api`).
- The cycle-5 API-key requirement is retired; HANDOFF updated so it stops resurfacing.
- The runner survives timeouts, so a multi-hour grid completes across restarts without re-paying for
  finished runs.

### Operational note (running the grid)
The 165-call grid is long enough that the executing agent/session can be killed under it. Run it
**detached** (`setsid nohup … &`, stdout to a log) so it is not in the session's process group and a
kill of the driving session cannot reap it; monitor by tailing the log. Combined with the resumable
runner, an interrupted grid is restarted with the same command and only the missing runs execute.
The ambient-`.mcp.json` isolation above was found and fixed during the first grid attempt; the
affected partial runs were discarded and the grid restarted clean.

### Outcome (2026-07-23 run)
The clean grid completed all **165 runs (11 tasks × 3 conditions × N=5)**. Tool discipline held on
every run: **165/165 asserted, 0 violations** (no tools in no-context/public-docs; only
`mcp__sailpoint__*` + `ToolSearch` in mcp). Headline accuracy: **no-context 72%, public-docs 67%,
mcp 91%**; the scopes dimension moved 26% → 10% → 88%. The only operational friction was intermittent
CLI `exit 1` transport errors (empty stderr, ~1 run in 20 — subscription-side throttling under
sustained load); the resumable runner skipped each and refilled it on a later pass without re-running
the ~50 good no-context runs, which confirmed the skip-on-resume path end to end. Report:
`eval/results/comparison-tri-2026-07-23.md`.
